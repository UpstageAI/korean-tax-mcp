"""Offline wire tests for discovery, selection, and startup configuration."""

import asyncio
import json
import sys

import pytest
from mcp import Client, ClientSession, StdioServerParameters
from mcp.client.stdio import stdio_client

from korean_tax_mcp.server import mcp
from korean_tax_mcp.tool_catalog import selection, startup_selection
from korean_tax_mcp.tool_groups import CORE, GROUPS


def test_every_domain_tool_in_groups():
    registered = {t.name for t in mcp._tool_manager.list_tools()}
    grouped = {name for _, tools in GROUPS.values() for name in tools}
    assert registered == grouped | {"find_tool"}
    assert {tool.name for tool in asyncio.run(mcp.list_tools())} == grouped
    assert CORE <= registered


@pytest.mark.parametrize("mode", ["legacy", "auto"])
def test_connection_catalog(mode):
    async def names(client):
        return {t.name for t in (await client.session.list_tools()).tools}

    async def find(client, **arguments):
        result = await client.session.call_tool("find_tool", arguments)
        assert not result.is_error
        return json.loads(result.content[0].text)

    async def exercise():
        async with Client(mcp, mode=mode) as first, Client(mcp, mode=mode) as second:
            assert await names(first) == await names(second) == CORE
            assert (await find(first))["groups"].keys() == GROUPS.keys()
            for argument in ("query", "keyword"):
                matches = (await find(first, **{argument: "article_addenda", "n": 1}))["matches"]
                assert [(m["name"], m["groups"]) for m in matches] == [("article_addenda", ["history"])]
            assert await names(first) == CORE
            hidden = await first.session.call_tool("casebook_search", {"query": "가지급금", "k": 1})
            assert not hidden.is_error and json.loads(hidden.content[0].text)["결과"]
            for group in ("history", "local_tax", "history"):
                await find(first, group=group)
            assert await names(first) == CORE.union(GROUPS["local_tax"][1], GROUPS["history"][1])
            assert await names(second) == CORE
            invalid = await first.session.call_tool("find_tool", {"group": "missing"})
            assert invalid.is_error
            assert await names(first) == selection("local_tax,history")
            await find(first, group="full")
            assert await names(first) == {t.name for t in await mcp.list_tools()} | {"find_tool"}
            await find(first, group="default")
            assert await names(first) == CORE

    asyncio.run(exercise())


@pytest.mark.parametrize(("env", "args", "expected"), [
    ({}, [], "default"),
    ({"KOREAN_TAX_MCP_TOOL_PROFILE": "full"}, [], "full"),
    ({"KOREAN_TAX_MCP_TOOL_PROFILE": "full", "KOREAN_TAX_MCP_TOOL_GROUPS": "history, local_tax"}, [], "history,local_tax"),
    ({"KOREAN_TAX_MCP_TOOL_GROUPS": "history"}, ["--tool-profile", "full"], "full"),
])
def test_startup_catalog(env, args, expected):
    async def exercise():
        params = StdioServerParameters(command=sys.executable, args=["-m", "korean_tax_mcp", *args], env=env)
        async with stdio_client(params) as streams, ClientSession(*streams) as client:
            assert (await client.initialize()).capabilities.tools.list_changed
            tools = (await client.list_tools()).tools
            wanted = ({t.name for t in await mcp.list_tools()} | {"find_tool"} if expected == "full"
                      else selection(expected))
            assert {t.name for t in tools} == wanted

    asyncio.run(exercise())


@pytest.mark.parametrize("route", ["connection", "env", "argument"])
def test_full_catalog_keeps_find_tool(route):
    # A client that only calls listed tools must still be able to return to default.
    async def listed(session):
        return [t.name for t in (await session.list_tools()).tools]

    async def exercise():
        if route == "connection":
            async with Client(mcp) as client:
                assert not (await client.session.call_tool("find_tool", {"group": "full"})).is_error
                return await listed(client.session)
        env, args = ({"KOREAN_TAX_MCP_TOOL_PROFILE": "full"}, []) if route == "env" else ({}, ["--tool-profile", "full"])
        params = StdioServerParameters(command=sys.executable, args=["-m", "korean_tax_mcp", *args], env=env)
        async with stdio_client(params) as streams, ClientSession(*streams) as client:
            await client.initialize()
            return await listed(client)

    assert asyncio.run(exercise()).count("find_tool") == 1


def test_invalid_startup_group(monkeypatch):
    monkeypatch.setenv("KOREAN_TAX_MCP_TOOL_GROUPS", "history,missing")
    with pytest.raises(ValueError, match="Choose"):
        startup_selection(None)


def test_http_connections_and_stateless_fallback(monkeypatch):
    from mcp_types import CLIENT_CAPABILITIES_META_KEY, PROTOCOL_VERSION_META_KEY
    from mcp_types.version import LATEST_MODERN_VERSION
    from starlette.testclient import TestClient

    app = mcp.streamable_http_app(json_response=True)
    headers = {"accept": "application/json, text/event-stream"}
    with TestClient(app, base_url="http://localhost:8000") as client:
        def post(method, params, extra):
            response = client.post("/mcp", headers={**headers, **extra}, json={
                "jsonrpc": "2.0", "id": 1, "method": method, "params": params,
            })
            assert response.status_code == 200
            return response

        def connect():
            response = post("initialize", {"protocolVersion": "2025-11-25", "capabilities": {},
                            "clientInfo": {"name": "catalog-test", "version": "1"}}, {})
            extra = {"mcp-session-id": response.headers["mcp-session-id"]}
            assert client.post("/mcp", headers={**headers, **extra}, json={
                "jsonrpc": "2.0", "method": "notifications/initialized",
            }).status_code == 202
            return extra

        def names(extra, params):
            tools = post("tools/list", params, extra).json()["result"]["tools"]
            return {tool["name"] for tool in tools}

        first, second = connect(), connect()
        result = post("tools/call", {"name": "find_tool", "arguments": {"group": "procedure"}}, first)
        assert not result.json()["result"].get("isError")
        assert names(first, {}) == selection("procedure")
        assert names(second, {}) == CORE

        version = LATEST_MODERN_VERSION
        modern = {"mcp-protocol-version": version, "mcp-method": "tools/list"}
        params = {"_meta": {PROTOCOL_VERSION_META_KEY: version, CLIENT_CAPABILITIES_META_KEY: {}}}
        assert names(modern, params) == {t.name for t in asyncio.run(mcp.list_tools())} | {"find_tool"}
        monkeypatch.setattr(mcp, "initial_selection", selection("history"))
        assert names(modern, params) == selection("history")


def test_default_response_reduction():
    from mcp.types import ListToolsResult
    from scripts.measure_tool_catalog import measure

    def tokens(names):
        tools = asyncio.run(mcp.tools_for(names))
        return measure(ListToolsResult(tools=tools))["response_approx_tokens"]

    assert tokens(CORE) <= tokens(None) * 0.30
