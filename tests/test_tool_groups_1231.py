"""처음 보이는 도구 다섯과 README의 묶음 안내를 고정한다.

처음 목록은 코드의 CORE가 아니라 글자로 적은 이름과 견준다. CORE가 바뀌면 이 시험이 실패해야 한다.
"""

import asyncio
import json
import re
import sys
from pathlib import Path

import pytest
from mcp import Client, StdioServerParameters

from korean_tax_mcp.server import mcp
from korean_tax_mcp.tool_catalog import startup_selection
from korean_tax_mcp.tool_groups import GROUPS

FIRST_FIVE = ["find_article", "find_tool", "get_tax_ruling", "law_article", "search_tax_rulings"]
HISTORY = ["article_addenda", "article_history"]
ROOT = Path(__file__).resolve().parents[1]


@pytest.mark.parametrize(("mode", "version"), [("legacy", "2025-11-25"), ("auto", "2026-07-28")])
def test_stdio_first_list(mode, version):
    """실제 stdio 서버: 옛 규약과 새 규약 모두 다섯 개로 시작하고 default로 돌아온다."""
    async def names(client):
        return sorted(t.name for t in (await client.session.list_tools()).tools)

    async def exercise():
        params = StdioServerParameters(command=sys.executable, args=["-m", "korean_tax_mcp"], cwd=ROOT)
        async with Client(params, mode=mode) as client:
            assert client.session.protocol_version == version
            assert await names(client) == FIRST_FIVE
            assert not (await client.session.call_tool("find_tool", {"group": "history"})).is_error
            assert await names(client) == sorted(FIRST_FIVE + HISTORY)
            assert not (await client.session.call_tool("find_tool", {"group": "default"})).is_error
            assert await names(client) == FIRST_FIVE

    asyncio.run(exercise())


@pytest.fixture
def http_post():
    from starlette.testclient import TestClient

    app = mcp.streamable_http_app(json_response=True)
    with TestClient(app, base_url="http://localhost:8000") as client:
        def post(method, params, headers):
            message = {"jsonrpc": "2.0", "method": method, "params": params}
            notification = method.startswith("notifications/")
            response = client.post("/mcp", headers={"accept": "application/json, text/event-stream", **headers},
                                   json=message if notification else {**message, "id": 1})
            assert response.status_code == (202 if notification else 200), response.text
            return response
        yield post


def _names(response):
    return sorted(tool["name"] for tool in response.json()["result"]["tools"])


def test_http_handshake_first_list(http_post):
    """HTTP 옛 규약: 연결이 남으므로 stdio와 같이 다섯 개로 시작한다."""
    opened = http_post("initialize", {
        "protocolVersion": "2025-11-25", "capabilities": {}, "clientInfo": {"name": "groups-test", "version": "1"},
    }, {})
    assert opened.json()["result"]["protocolVersion"] == "2025-11-25"
    session = {"mcp-session-id": opened.headers["mcp-session-id"]}
    http_post("notifications/initialized", {}, session)
    assert _names(http_post("tools/list", {}, session)) == FIRST_FIVE


@pytest.fixture
def stateless(http_post):
    """HTTP 새 규약: 요청 사이에 연결 상태가 남지 않는다."""
    from mcp_types import CLIENT_CAPABILITIES_META_KEY as META_CAPABILITIES
    from mcp_types import PROTOCOL_VERSION_META_KEY as META_VERSION
    from mcp_types.version import LATEST_MODERN_VERSION

    meta = {"_meta": {META_VERSION: LATEST_MODERN_VERSION, META_CAPABILITIES: {}}}
    version = {"mcp-protocol-version": LATEST_MODERN_VERSION}

    class Stateless:
        def names(self):
            return _names(http_post("tools/list", meta, {**version, "mcp-method": "tools/list"}))

        def call(self, name, **arguments):
            result = http_post("tools/call", {"name": name, "arguments": arguments, **meta},
                               {**version, "mcp-method": "tools/call", "mcp-name": name}).json()["result"]
            return bool(result.get("isError")), result["content"][0]["text"]

    return Stateless()


def test_http_stateless_first_list(stateless):
    assert stateless.names() == FIRST_FIVE


@pytest.mark.parametrize("group", ["history", "full", "default"])
def test_http_stateless_group_error_reaches_client(stateless, group):
    failed, text = stateless.call("find_tool", group=group)
    assert failed
    assert "KOREAN_TAX_MCP_TOOL_GROUPS" in text and "--tool-profile" in text
    assert stateless.names() == FIRST_FIVE


@pytest.mark.parametrize("value", ["history", "full"])
def test_http_stateless_startup_selection(stateless, monkeypatch, value):
    monkeypatch.setattr(mcp, "initial_selection", startup_selection(value))
    everything = sorted([t.name for t in asyncio.run(mcp.list_tools())] + ["find_tool"])
    assert stateless.names() == (everything if value == "full" else sorted(FIRST_FIVE + HISTORY))


@pytest.mark.parametrize("lang", ["ko", "en"])
def test_http_stateless_next_points_to_startup(stateless, lang):
    failed, text = stateless.call("find_tool", lang=lang)
    answer = json.loads(text)
    assert not failed and list(answer) == ["groups", "next"]
    assert "KOREAN_TAX_MCP_TOOL_GROUPS" in answer["next"] and "--tool-profile" in answer["next"]
    assert "find_tool(group" not in answer["next"]


def test_http_stateless_calls_unlisted_tool(stateless):
    """목록에 없는 도구를 find_tool로 찾아 이름으로 부른다. casebook_search는 바깥 조회가 없다."""
    failed, text = stateless.call("find_tool", query="casebook_search", n=1)
    assert not failed and json.loads(text)["matches"][0]["name"] == "casebook_search"
    assert "casebook_search" not in stateless.names()
    failed, text = stateless.call("casebook_search", query="가지급금", k=1)
    assert not failed and json.loads(text)["결과"]


def test_unknown_group_error_lists_names(stateless):
    async def connected(mode):
        async with Client(mcp, mode=mode) as client:
            result = await client.session.call_tool("find_tool", {"group": "missing"})
            return result.is_error, result.content[0].text

    for failed, text in (stateless.call("find_tool", group="missing"),
                         asyncio.run(connected("legacy")), asyncio.run(connected("auto"))):
        assert failed
        assert all(name in text for name in GROUPS)


def test_find_tool_in_process_without_request():
    """요청 밖에서 부르면 연결을 보지 않고 있던 안내를 그대로 준다."""
    result = asyncio.run(mcp.call_tool("find_tool", {}))
    assert "find_tool(group=묶음 이름)" in str(result)


@pytest.mark.parametrize(("name", "start", "end"), [
    ("README.md", "\n### 도구 묶음", "\n## 작동 방식\n"),
    ("README-EN.md", "\n### Tool groups", "\n## How it works\n"),
])
def test_readme_lists_every_group(name, start, end):
    text = (ROOT / name).read_text(encoding="utf-8")
    section = text.split(start, 1)[1].split(end, 1)[0]
    assert re.findall(r"^\| `(\w+)` \|", section, re.M) == list(GROUPS)
    for word in ('find_tool(group="default")', "--tool-profile", "KOREAN_TAX_MCP_TOOL_GROUPS", "256"):
        assert word in section
