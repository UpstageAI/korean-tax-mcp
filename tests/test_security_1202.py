from io import BytesIO

import pytest
from starlette.testclient import TestClient

from korean_tax_mcp import security, server


def initialize(client, headers):
    headers = {**headers, "accept": "application/json, text/event-stream"}
    response = client.post("/mcp", headers=headers, json={
        "jsonrpc": "2.0", "id": 1, "method": "initialize",
        "params": {"protocolVersion": "2025-03-26", "capabilities": {},
                   "clientInfo": {"name": "security-test", "version": "1"}},
    })
    assert response.status_code == 200, response.text
    headers["mcp-session-id"] = response.headers["mcp-session-id"]
    assert client.post("/mcp", headers=headers, json={
        "jsonrpc": "2.0", "method": "notifications/initialized",
    }).status_code == 202
    return headers


def test_sec_01_auth_and_host_origin_policy(monkeypatch, clear_setting):
    clear_setting("KOREAN_TAX_MCP_HTTP_TOKEN")
    clear_setting("KOREAN_TAX_MCP_HTTP_HOSTS")
    with pytest.raises(ValueError):
        security.http_app(server.mcp, "0.0.0.0")

    monkeypatch.setenv("KOREAN_TAX_MCP_HTTP_TOKEN", "test-token")
    monkeypatch.setenv("KOREAN_TAX_MCP_HTTP_HOSTS", "testserver")
    monkeypatch.setenv("KOREAN_TAX_MCP_HTTP_ORIGINS", "https://client.example")
    with TestClient(security.http_app(server.mcp, "0.0.0.0")) as client:
        assert client.post("/mcp").status_code == 401
        headers = {"authorization": "Bearer test-token", "accept": "application/json, text/event-stream"}
        assert client.post("/mcp", headers={**headers, "host": "unexpected.example"}, json={}).status_code == 421
        assert client.post("/mcp", headers={**headers, "origin": "https://unexpected.example"}, json={}).status_code == 403
        initialize(client, {**headers, "origin": "https://client.example"})


def test_sec_03_memo_never_overwrites(tmp_path, monkeypatch):
    from korean_tax_mcp import tax_memo

    work = tmp_path / "work"
    work.mkdir()
    monkeypatch.setenv("KOREAN_TAX_MCP_WORK_DIR", str(work))
    with pytest.raises(ValueError):
        tax_memo._target({}, tmp_path, "memo.docx")
    original = work / "memo.docx"
    original.write_bytes(b"original")
    data = server.tax_memo_guide()["example"]
    result = tax_memo.build(data, work, "memo.docx")
    assert original.read_bytes() == b"original"
    assert result["path"].endswith("memo (2).docx")


def test_sec_07_transport_error_masks_key(monkeypatch):
    from urllib.error import URLError
    from korean_tax_mcp import law, net

    monkeypatch.setenv("LAW_OC", "private-law-token")

    def fail(*args, **kwargs):
        raise URLError("upstream failure: private-law-token")

    monkeypatch.setattr(net, "request", fail)
    with pytest.raises(URLError) as error:
        law._get("lawService.do", "target=law")
    assert "private-law-token" not in str(error.value)
    assert error.value.__suppress_context__


def test_sec_09_tribunal_query(monkeypatch):
    from urllib.parse import parse_qs
    from korean_tax_mcp import law, tribunal

    queries = []
    monkeypatch.setattr(law, "_get", lambda _, query: queries.append(parse_qs(query)) or {})
    with pytest.raises(ValueError):
        tribunal.detail("not-a-number")
    assert not queries
    tribunal.detail("tt:123")
    assert queries == [{"target": ["ttSpecialDecc"], "ID": ["123"]}]


def test_sec_10_dependency_floors():
    from importlib.metadata import PackageNotFoundError, version
    from packaging.version import Version

    try:
        assert Version(version("pypdf")) >= Version("7.0.1")
    except PackageNotFoundError:
        pass  # pypdf는 선택 의존성 — 설치된 경우에만 하한 확인
    assert Version(version("mcp")) >= Version("2.3.0")


def test_sec_11_response_and_memo_limits(monkeypatch):
    from korean_tax_mcp import net, tax_memo

    monkeypatch.setattr(security, "MAX_RESPONSE_BYTES", 8)
    assert net._read(BytesIO(b"x" * 8)) == b"x" * 8
    with pytest.raises(ValueError):
        net._read(BytesIO(b"x" * 9))
    with pytest.raises(ValueError):
        tax_memo._as_structure({"oversize": "x" * 2_000_000})
