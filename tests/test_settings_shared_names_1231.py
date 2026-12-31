"""계산 서버와 이름이 같은 옛 환경변수: 계속 읽고, 어느 이름에서 온 값인지와 새 이름을 stderr에 알린다."""
import asyncio
import os
import subprocess
import sys
from pathlib import Path

import pytest
from mcp import Client, StdioServerParameters

from korean_tax_mcp.server import mcp
from korean_tax_mcp.settings import SETTINGS, get_setting
from korean_tax_mcp.tool_catalog import selection, startup_selection

ROOT = Path(__file__).resolve().parents[1]
GROUPS_NAME, PROFILE_NAME = "KOREAN_TAX_MCP_TOOL_GROUPS", "KOREAN_TAX_MCP_TOOL_PROFILE"
SHARED = [(name, alias) for name, setting in SETTINGS.items() for alias in setting.aliases if alias.startswith("KTCM_")]
OLD_GROUPS = dict(SHARED)[GROUPS_NAME]


@pytest.fixture(autouse=True)
def no_tool_settings(monkeypatch):
    for name, alias in SHARED:
        monkeypatch.delenv(name, raising=False)
        monkeypatch.delenv(alias, raising=False)


def start(*args, **env):
    """실제 서버를 띄운다. stdin이 바로 닫히므로 시작에 성공하면 0으로 끝난다."""
    return subprocess.run([sys.executable, "-m", "korean_tax_mcp", *args], cwd=ROOT, env={**os.environ, **env},
                          stdin=subprocess.DEVNULL, capture_output=True, text=True, encoding="utf-8", timeout=120)


def test_shared_names_are_the_two_tool_settings():
    assert [name for name, _ in SHARED] == [GROUPS_NAME, PROFILE_NAME]


@pytest.mark.parametrize(("name", "alias"), SHARED)
def test_old_name_is_read_and_announced(monkeypatch, capsys, name, alias):
    monkeypatch.setenv(alias, "history")
    assert startup_selection(None) == selection("history")
    captured = capsys.readouterr()
    assert alias in captured.err and name in captured.err and captured.out == ""


@pytest.mark.parametrize(("name", "alias"), SHARED)
def test_no_notice_when_new_name_wins_or_value_is_empty(monkeypatch, capsys, name, alias):
    monkeypatch.setenv(alias, "")
    assert get_setting(name) == ""
    monkeypatch.setenv(alias, "corporate")
    monkeypatch.setenv(name, "history")
    assert get_setting(name) == "history"
    assert capsys.readouterr().err == ""


def test_calculator_groups_stop_startup_with_the_source_named():
    # corporate는 계산 서버에만 있는 묶음 이름이다.
    result = start(**{OLD_GROUPS: "corporate"})
    assert result.returncode == 2 and result.stdout == ""
    assert OLD_GROUPS in result.stderr and GROUPS_NAME in result.stderr
    assert "Choose default, full or groups" in result.stderr


def test_new_name_lets_both_servers_have_their_own_groups():
    result = start(**{OLD_GROUPS: "corporate", GROUPS_NAME: "history"})
    assert result.returncode == 0 and OLD_GROUPS not in result.stderr


def test_stateless_http_instructions_point_to_startup():
    """HTTP 새 규약의 안내 글만 시작 설정을 알린다. 묶음 문장 뒤의 글은 같다."""
    from mcp_types import CLIENT_CAPABILITIES_META_KEY, PROTOCOL_VERSION_META_KEY
    from mcp_types.version import LATEST_MODERN_VERSION
    from starlette.testclient import TestClient

    headers = {"accept": "application/json, text/event-stream", "mcp-protocol-version": LATEST_MODERN_VERSION,
               "mcp-method": "server/discover"}
    params = {"_meta": {PROTOCOL_VERSION_META_KEY: LATEST_MODERN_VERSION, CLIENT_CAPABILITIES_META_KEY: {}}}
    with TestClient(mcp.streamable_http_app(json_response=True), base_url="http://localhost:8000") as client:
        response = client.post("/mcp", headers=headers, json={
            "jsonrpc": "2.0", "id": 1, "method": "server/discover", "params": params})
    text = response.json()["result"]["instructions"]
    assert "find_tool(group=" not in text and "대화 중에 묶음을 켤 수 없다" in text
    assert "--tool-profile" in text and GROUPS_NAME in text
    rest = "조문 번호를 모르면"
    assert text.split(rest, 1)[1] == mcp.instructions.split(rest, 1)[1]


@pytest.mark.parametrize("mode", ["legacy", "auto"])
def test_connected_instructions_still_open_groups(mode):
    async def instructions():
        params = StdioServerParameters(command=sys.executable, args=["-m", "korean_tax_mcp"], cwd=ROOT)
        async with Client(params, mode=mode) as client:
            return client.instructions

    text = asyncio.run(instructions())
    assert text == mcp.instructions and "find_tool(group=묶음 이름)" in text
