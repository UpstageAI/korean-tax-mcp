"""Connection-scoped discovery for the MCP tools/list endpoint."""

from contextlib import asynccontextmanager
from functools import partial
from typing import Annotated, Literal
from weakref import WeakKeyDictionary

from mcp.server.lowlevel.server import NotificationOptions
from mcp.server.mcpserver import Context, MCPServer
from mcp.server.mcpserver.exceptions import ToolError
from mcp.types import ListToolsResult, ToolAnnotations
from mcp_types.version import MODERN_PROTOCOL_VERSIONS
from pydantic import Field

from .issue_guide import with_guide
from .settings import get_setting
from .tool_groups import CORE, GROUPS


def selection(value):
    """Return visible names, or None for the complete pre-discovery list."""
    value = value.strip()
    if value == "full":
        return None
    if value == "default":
        return CORE
    names = set(CORE)
    for group in value.split(","):
        group = group.strip()
        if group not in GROUPS:
            raise ValueError("Choose default, full or groups: " + ", ".join(GROUPS))
        names.update(GROUPS[group][1])
    return frozenset(names)


def startup_selection(argument):
    return selection(argument or get_setting("KOREAN_TAX_MCP_TOOL_GROUPS") or get_setting("KOREAN_TAX_MCP_TOOL_PROFILE") or "default")


class StreamScope:
    """Identity shared by all requests on one stdio stream."""


@asynccontextmanager
async def stream_scope(server):
    yield StreamScope()


def connection_for(request):
    if request.request is None:
        return request.lifespan_context
    # HTTP lifespan is shared by all clients. Only handshake HTTP has a
    # persistent SDK connection. Its session proxy is recreated per request.
    if request.protocol_version in MODERN_PROTOCOL_VERSIONS:
        return None
    return request.session._connection


class CatalogServer(MCPServer):
    def __init__(self, *args, **kwargs):
        super().__init__(*args, lifespan=stream_scope, **kwargs)
        self.initial_selection = CORE
        self._selections = WeakKeyDictionary()
        server = self._lowlevel_server
        server.create_initialization_options = partial(
            server.create_initialization_options, notification_options=NotificationOptions(tools_changed=True),
        )
        self.add_tool(self.find_tool, annotations=ToolAnnotations(
            read_only_hint=True, destructive_hint=False, idempotent_hint=True, open_world_hint=False,
        ))

    async def tools_for(self, names):
        tools = await super().list_tools()
        if names is None:
            # Keep find_tool so a full-list client can still return to default.
            return tools
        return [tool for tool in tools if tool.name in names]

    async def list_tools(self):
        """All domain tools for in-process catalog consumers and documentation."""
        return [tool for tool in await self.tools_for(None) if tool.name != "find_tool"]

    async def _handle_list_tools(self, ctx, params):
        connection = connection_for(ctx)
        # A stateless HTTP caller cannot carry a group choice to its next request,
        # so it always sees the startup selection.
        names = (self.initial_selection if connection is None
                 else self._selections.get(connection, self.initial_selection))
        return ListToolsResult(tools=await self.tools_for(names))

    async def find_tool(
        self, ctx: Context,
        query: Annotated[str | None, Field(description="도구 이름이나 한글·영문 검색어")] = None,
        n: Annotated[int, Field(description="최대 검색 결과 수", ge=1, le=10)] = 5,
        keyword: Annotated[str | None, Field(description="query의 별칭")] = None,
        group: Annotated[str, Field(description="추가할 묶음 이름. default는 초기화, full은 전체 목록")] = "",
        lang: Annotated[Literal["ko", "en"], Field(description="응답 언어 / Response language")] = "ko",
    ) -> dict:
        """Find tax law tools by topic or name. 도구 찾기. 언제: 도구 이름을 모르거나 분야별 도구를 열 때.
        Call without arguments for groups. Call with group, then refresh tools/list.
        """
        if group:
            # The SDK sends only ToolError text to the client.
            try:
                chosen = selection(group)
            except ValueError as error:
                raise ToolError(str(error)) from None
            request = ctx.request_context
            connection = connection_for(request)
            if connection is None:
                raise ToolError("Stateless HTTP: set --tool-profile or KOREAN_TAX_MCP_TOOL_GROUPS at startup.")
            current = self._selections.get(connection, self.initial_selection)
            if group.strip() not in {"full", "default"}:
                chosen = None if current is None else current | chosen
            if chosen != current:
                self._selections[connection] = chosen
                if request.protocol_version in MODERN_PROTOCOL_VERSIONS:
                    await ctx.notify_tools_changed()
                else:
                    await request.session.send_tool_list_changed()
            return {"group": group, "tools": [t.name for t in await self.tools_for(chosen)],
                    "next": "Refresh tools/list." if lang == "en" else "도구 목록을 새로 고치세요."}

        terms = (query or keyword or "").casefold().split()
        if not terms:
            titles = {key: key.replace("_", " ") if lang == "en" else title
                     for key, (title, _) in GROUPS.items()}
            # protocol_version is None when called in-process, outside a request.
            if ctx.protocol_version is not None and connection_for(ctx.request_context) is None:
                return {"groups": titles,
                        "next": "Groups cannot be opened during this connection. Tools missing from the list can still be "
                                "called by name. To change the list, set --tool-profile or KOREAN_TAX_MCP_TOOL_GROUPS "
                                "when starting the server." if lang == "en"
                        else "이 연결에서는 대화 중에 묶음을 켤 수 없습니다. 목록에 없는 도구도 이름으로 부를 수 있습니다. "
                             "목록을 바꾸려면 서버를 띄울 때 --tool-profile이나 KOREAN_TAX_MCP_TOOL_GROUPS로 정하세요."}
            return {"groups": titles,
                    "next": "Call find_tool(group=...) to open a group." if lang == "en"
                    else "find_tool(group=묶음 이름)으로 목록에 추가하세요."}

        matches = []
        for tool in await self.list_tools():
            groups = [key for key, (_, names) in GROUPS.items() if tool.name in names]
            heading = tool.description.splitlines()[0]
            labels = " ".join(key + " " + GROUPS[key][0] for key in groups)
            fields = [tool.name, heading.casefold(), labels.casefold(), tool.description.casefold()]
            score = sum(max((weight for weight, field in zip((8, 4, 2, 1), fields)
                             if term in field), default=0) for term in terms)
            if score:
                matches.append((score, tool.name, heading, groups))
        if not matches:
            return with_guide({"matches": []}, lang)
        matches.sort(key=lambda row: (-row[0], row[1]))
        return {"matches": [{"name": name, "description": heading, "groups": groups}
                            for _, name, heading, groups in matches[:n]]}
