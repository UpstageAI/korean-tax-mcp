"""법제처·국세청 전송과 도구 응답에 같은 프로세스 상한이 적용된다."""
import asyncio
import json
import os
import subprocess
import sys
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime, timedelta
from io import BytesIO
from urllib.parse import parse_qs, urlencode, urlsplit
from urllib.request import Request

import pytest

from korean_tax_mcp import law, net, ntis, server
from korean_tax_mcp.lawcore import calls
from korean_tax_mcp.lawcore.source import DrfSource

BASE = "https://example.invalid/DRF"
FAKE_OC = "example-law-credential"


@pytest.fixture
def settings(monkeypatch):
    net.reset()
    law.clear_caches()
    with monkeypatch.context() as patch:
        def configure(*, budget=None, log=None):
            for name, value in (("LAWCORE_CALL_BUDGET", budget), ("LAWCORE_CALL_LOG", log)):
                if value is None:
                    patch.delenv(name, raising=False)
                else:
                    patch.setenv(name, str(value))
            calls.reset_for_tests()
        yield configure
    calls.reset_for_tests()
    net.reset()
    law.clear_caches()


def records(path):
    return [json.loads(line) for line in path.read_text(encoding="utf-8").splitlines()]


def test_retry_law_and_cached_nts_log_once(settings, monkeypatch, tmp_path, network_clock):
    log = tmp_path / "calls.jsonl"
    log.write_text('{"previous":true}\n', encoding="utf-8")
    settings(log=log)
    sent = []

    def open_request(req, **kwargs):
        sent.append(req)
        if len(sent) == 1:
            raise TimeoutError()
        if req.data:
            action = parse_qs(req.data.decode())["actionId"][0]
            return BytesIO(json.dumps({"status": "SUCCESS", "data": {action: {}}}).encode())
        return BytesIO(b"{}")

    monkeypatch.setattr(net.urllib.request, "urlopen", open_request)
    monkeypatch.setattr(ntis, "CACHE", tmp_path / "nts")
    source = DrfSource(oc=FAKE_OC, base=BASE)
    fields = {"target": "eflaw", "MST": "123", "efYd": "20260101", "JO": "000100"}
    assert source.get("lawService.do", urlencode(fields)) == {}
    private = "example-private-value"
    params = {"dcmDVO": {"ntstDcmId": "123456789012"}, "access_token": private}
    for _ in range(2):
        assert ntis._act("ASIQTB002PR01", params) == {}
    # 인증값이 식별 칸에 되풀이되거나 헤더·쿼리에 다른 키가 있어도 로그에서 제외한다.
    query = urlencode({"target": "eflaw", "query": f"예시법 {FAKE_OC} {private}", "OC": FAKE_OC, "api_key": private})
    req = Request(f"{BASE}/lawSearch.do?{query}", headers={"Authorization": "Bearer " + private})
    assert net.request(req, site="law") == b"{}"

    previous, *rows = records(log)
    assert previous == {"previous": True}
    assert len(rows) == len(sent) == 4
    assert [row["attempt"] for row in rows] == [1, 2, 3, 4]
    assert [row["site"] for row in rows] == ["law", "law", "nts", "law"]
    for row in rows[:2]:
        assert row["endpoint"] == "lawService.do"
        assert {key: row[key] for key in fields} == fields
    assert rows[2]["target"] == "ASIQTB002PR01" and rows[2]["ntstDcmId"] == "123456789012"
    assert rows[3]["endpoint"] == "lawSearch.do" and rows[3]["query"] == "예시법 *** ***"
    assert all(not row["blocked"] and datetime.fromisoformat(row["time"]).utcoffset() == timedelta(hours=9)
               for row in rows)
    raw = log.read_text(encoding="utf-8")
    assert not any(key in raw for key in (FAKE_OC, private, "Authorization", "access_token", "api_key"))


def test_mixed_concurrent_limit(settings, monkeypatch, tmp_path):
    log = tmp_path / "calls.jsonl"
    limit = 5
    settings(budget=limit, log=log)
    sent = []

    def open_request(req, **kwargs):
        sent.append(req)
        return BytesIO(b"{}")

    monkeypatch.setattr(net.urllib.request, "urlopen", open_request)

    def send(site):
        try:
            net.request(Request(BASE), site=site)
        except calls.CallBudgetExceeded as error:
            assert (error.limit, error.used) == (limit, limit)
            return False
        return True

    sites = ["law", "nts"] * 16
    with ThreadPoolExecutor(8) as pool:
        results = list(pool.map(send, sites))
    rows = records(log)
    assert len(sent) == sum(results) == limit
    assert [row["attempt"] for row in rows] == list(range(1, len(sites) + 1))
    assert [row["blocked"] for row in rows] == [False] * limit + [True] * (len(sites) - limit)


def test_retry_stops_before_second_urlopen(settings, monkeypatch, tmp_path, network_clock):
    log = tmp_path / "calls.jsonl"
    settings(log=log, budget=1)
    sent = []

    def timeout(req, **kwargs):
        sent.append(req)
        raise TimeoutError()

    monkeypatch.setattr(net.urllib.request, "urlopen", timeout)
    source = DrfSource(request=net.request, oc=FAKE_OC, base=BASE)
    with pytest.raises(calls.CallBudgetExceeded, match="상한 1회, 사용 1회"):
        source.get("lawSearch.do", "target=eflaw")
    assert len(sent) == 1
    assert [r["blocked"] for r in records(log)] == [False, True]
    assert FAKE_OC not in log.read_text(encoding="utf-8")


def test_zero_budget_and_other_sites(settings, monkeypatch, tmp_path):
    log = tmp_path / "calls.jsonl"
    settings(budget=0, log=log)
    sent = []

    def open_request(req, **kwargs):
        sent.append(req)
        return BytesIO(b"ok")

    monkeypatch.setattr(net.urllib.request, "urlopen", open_request)
    req = Request(BASE)
    for site in ("law", "nts"):
        with pytest.raises(calls.CallBudgetExceeded, match="상한 0회, 사용 0회"):
            net.request(req, site=site)
    assert not sent
    assert net.request(req, site="solar") == b"ok"
    assert sent == [req]
    assert [row["blocked"] for row in records(log)] == [True, True]


def test_unwritable_log_warns_once_and_enforces_limit(settings, monkeypatch, tmp_path, capsys):
    settings(budget=2, log=tmp_path)
    monkeypatch.setattr(net.urllib.request, "urlopen", lambda *a, **k: BytesIO(b"ok"))
    req = Request(BASE + "?" + urlencode({"OC": FAKE_OC}))
    for _ in range(2):
        assert net.request(req, site="law") == b"ok"
    with pytest.raises(calls.CallBudgetExceeded):
        net.request(req, site="law")
    lines = capsys.readouterr().err.splitlines()
    assert len(lines) == 1 and "LAWCORE_CALL_LOG" in lines[0] and FAKE_OC not in lines[0]


def test_disabled(settings, monkeypatch, tmp_path):
    settings()
    monkeypatch.chdir(tmp_path)
    monkeypatch.setattr(net.urllib.request, "urlopen", lambda *a, **k: BytesIO(b"ok"))
    for _ in range(20):
        assert net.request(Request(BASE), site="law") == b"ok"
    assert not list(tmp_path.iterdir())


@pytest.mark.parametrize("invalid", ["", "-1", "1.5", "example-invalid-budget"])
def test_invalid_budget_stops_startup(invalid):
    process = subprocess.run([sys.executable, "-c", "import korean_tax_mcp.server"],
                             env={**os.environ, "LAWCORE_CALL_BUDGET": invalid},
                             capture_output=True, text=True, timeout=30, check=False)
    assert process.returncode != 0
    assert "LAWCORE_CALL_BUDGET에는 0 이상의 정수" in process.stderr
    assert "example-invalid-budget" not in process.stderr


@pytest.mark.parametrize(("name", "args"), [
    ("law_article", {"law_name": "소득세법", "article": "제1조", "as_of": "20261201"}),
    ("article_addenda", {"law_name": "소득세법", "article": "제1조"}),
    ("verify_citations", {"text": "소득세법 제1조", "as_of": "20261201"}),
    ("search_tax_rulings", {"query": "사업용 토지 양도소득세 과세", "sort": "정확도"}),
    ("tax_appeal_path", {"disposition": "고지", "as_of": "2026-12-24",
                         "received_on": "2026-12-22"}),
])
def test_tool_reports_blocked_lookup(name, args, settings, monkeypatch, tmp_path, network_clock):
    settings(budget=1)
    monkeypatch.setenv("LAW_OC", FAKE_OC)
    monkeypatch.setattr(ntis, "CACHE", tmp_path / "nts")
    sent = []

    def open_request(req, **kwargs):
        sent.append(req)
        if req.data:
            action = parse_qs(req.data.decode())["actionId"][0]
            payload = {"status": "SUCCESS", "data": {action: {"searchResultVO": {"collectionList": []}}}}
        else:
            law_name = parse_qs(urlsplit(req.full_url).query)["query"][0]
            row = {"법령명한글": law_name, "법령일련번호": "101", "시행일자": "20260101", "공포일자": "20251231"}
            # 불복 연혁 재확인은 다음 쪽에서, 나머지 법령 도구는 다음 본문 요청에서 끊긴다.
            if name == "tax_appeal_path":
                payload = {"LawSearch": {"law": [row] * 100, "totalCnt": 101}}
            else:
                payload = {"LawSearch": {"law": [row], "totalCnt": 1}}
        return BytesIO(json.dumps(payload).encode())

    monkeypatch.setattr(net.urllib.request, "urlopen", open_request)
    response = asyncio.run(server.mcp.call_tool(name, args))
    result = json.loads(response.content[0].text)
    assert len(sent) == 1
    if name == "verify_citations":
        row, = result["조문"]
        assert row["결과"] == "조회 실패"
        message = row["이유"]
    elif name == "search_tax_rulings":
        message = str(result["부분 결과"])
    else:
        message = result["error"]
        assert result["오류 종류"] == "조회 상한"
        assert result["오류 안내"] == "다시 시도해도 같음, 승인된 상한을 올려야 함"
    assert "조회 상한 도달" in message and "상한 1회, 사용 1회" in message
    assert "승인된 상한" in message
    assert "없음" not in message and "확인" not in message


def test_one_budget_slot_completes_both_edition_searches(settings, tmp_path):
    from korean_tax_mcp.lawcore import edition, memo, source

    log = tmp_path / "calls.jsonl"
    row = {"법령명한글": "예시법", "법령일련번호": "5", "시행일자": "20260101"}
    remote = source.DrfSource(oc="", base=BASE, request=lambda *a, **k: json.dumps(
        {"LawSearch": {"law": [row], "totalCnt": 1}}).encode())

    with source.use(source=remote):
        settings(budget=1)
        assert edition.versions("예시법") == [row]
        with pytest.raises(calls.CallBudgetExceeded):
            edition.versions("예시법", by_identity=True)

        settings(budget=1, log=log)
        law.clear_caches()
        with memo.request_scope():
            assert edition.versions("예시법") == [row]
            assert edition.versions("예시법", by_identity=True) == [row]
            with pytest.raises(calls.CallBudgetExceeded):
                edition.get("lawSearch.do", "target=eflaw&page=2")
    assert [r["blocked"] for r in records(log)] == [False, True]


def test_addenda_budget_reason_reaches_tool_result(drf):
    drf.edition("예시법", "9", "20260101", 공포일자="20251201", 공포번호="9")
    drf.article("9", "제1조", "제1조(목적) 적용 범위를 정한다.")
    blocked = calls.CallBudgetExceeded(1, 1)
    drf.documents["9"] = blocked
    args = {"law_name": "예시법", "article": "제1조", "as_of": "20260101", "with_addenda": True}
    response = asyncio.run(server.mcp.call_tool("law_article", args))
    body = json.loads(response.content[0].text)
    assert "적용 범위를 정한다." in body["본문"]
    assert str(blocked) in body["부분 결과"]
    assert body["부칙 적용례"]["안내"] == str(blocked)


def test_identifier_failure_only_affects_log(settings, monkeypatch, tmp_path, capsys):
    settings(budget=1, log=tmp_path / "calls.jsonl")

    def failed(*args):
        raise ValueError("malformed identifier")

    monkeypatch.setattr(calls, "_identifiers", failed)
    calls.attempt("law", BASE)
    with pytest.raises(calls.CallBudgetExceeded):
        calls.attempt("law", BASE)
    assert capsys.readouterr().err.count("LAWCORE_CALL_LOG") == 1
