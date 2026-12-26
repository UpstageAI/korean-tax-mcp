"""같은 (법령, 기준일)의 법제처 전문(eflaw) 응답은 한 번만 받는다 — 네트워크 없이 돈다.

law_article(목차·연결) → find_article → verify_citations를 같은 법령·기준일로 이어 부르면
전문 payload·조문(JO) 응답이 도구마다 다시 내려오던 것을 잡는다: _get 호출 수 ≤ 서로 다른 URL 수.
"""
import asyncio
import json
import urllib.error
import urllib.parse

import pytest

from korean_tax_mcp import law, net, ntis, timeline
from korean_tax_mcp.server import mcp

AS_OF = "20250101"
UNITS = [
    {"조문번호": "12", "조문가지번호": "00", "조문여부": "조문", "조문제목": "비과세소득",
     "조문내용": "제12조(비과세소득) 다음 각 호의 소득에 대해서는 소득세를 과세하지 아니한다.",
     "항": [{"항번호": "①", "항내용": "① 공익신탁의 이익", "호": [{"호번호": "1.", "호내용": "1. 공익신탁법에 따른 공익신탁의 이익"}]}]},
    {"조문번호": "13", "조문가지번호": "00", "조문여부": "조문", "조문제목": "비거주자", "조문내용": "제13조(비거주자) 비거주자의 소득."},
]


class FakeDRF:
    """법제처 DRF 대역 — 어떤 법령명이든 시행본 1건(20240101), 조문·전문·3단비교는 고정 응답."""

    def __init__(self): self.calls = []

    def __call__(self, path, query):
        self.calls.append((path, query))
        q = dict(kv.split("=", 1) for kv in query.split("&"))
        if path == "lawSearch.do":
            name = urllib.parse.unquote(q.get("query", ""))
            return {"LawSearch": {"law": [{"법령명한글": name, "법령일련번호": str(sum(map(ord, name)) % 10**6),
                                           "시행일자": "20240101", "현행연혁코드": "현행"}], "totalCnt": "1"}}
        if path == "lawService.do" and q.get("target") == "thdCmp":
            return {"LspttnThdCmpLawXService": {"위임조문삼단비교": {"법률조문": []}}}
        if path == "lawService.do" and "JO" in q:
            u = next((u for u in UNITS if law.jo6(law._jo_str(u["조문번호"], u["조문가지번호"])) == q["JO"]), None)
            return {"법령": {"조문": {"조문단위": [u] if u else []}}}
        if path == "lawService.do":
            return {"법령": {"조문": {"조문단위": UNITS}, "부칙": {"부칙단위": []}}}
        raise AssertionError(f"예상 못 한 호출 {path}?{query}")


@pytest.fixture
def drf(recorded_drf, monkeypatch):
    monkeypatch.setenv("LAW_OC", "test")
    law.clear_caches()
    f = FakeDRF()
    recorded_drf.fallback = f
    yield f
    law.clear_caches()


def _call(name, args):
    r = asyncio.run(mcp.call_tool(name, args))
    return json.loads(r.content[0].text)


def test_same_law_same_as_of_downloads_each_url_once(drf):
    a = _call("law_article", {"law_name": "소득세법", "article": "제12조", "as_of": AS_OF})
    assert "비과세소득" in a.get("본문", ""), a
    assert "error" not in a.get("목차", {}), a.get("목차")
    f = _call("find_article", {"keyword": "비과세소득", "law_name": "소득세법", "as_of": AS_OF, "n": 3})
    assert f.get("결과") and f["결과"][0]["조"] == "제12조", f
    v = _call("verify_citations", {"text": "소득세법 제12조에 따라 비과세.", "as_of": AS_OF})
    assert v["조문"] and v["조문"][0]["결과"] == "확인", v
    distinct = set(drf.calls)
    print(f"\n_get 호출 {len(drf.calls)}회, 서로 다른 URL {len(distinct)}개")
    dup = [c for c in distinct if drf.calls.count(c) > 1]
    assert len(drf.calls) <= len(distinct), f"같은 URL을 다시 받음: {dup}"


def test_concurrent_same_key_downloads_once(recorded_drf, drf, monkeypatch):
    """verify_citations처럼 여러 스레드가 같은 (법령, 기준일)을 동시에 부르면 전문·연혁은 한 번만 받는다(_ttl_cache 잠금)."""
    from concurrent.futures import ThreadPoolExecutor
    from threading import Barrier
    from korean_tax_mcp import net

    # 첫 조회와 같은 응답을 기다리는 세 스레드가 모두 도착해야 가짜 응답을 보낸다.
    concurrent = Barrier(4, timeout=5)
    wait = net.wait

    def wait_for_response(*args, **kwargs):
        concurrent.wait()
        return wait(*args, **kwargs)

    def fetch(path, query):
        if path == "lawSearch.do":
            concurrent.wait()
        return drf(path, query)

    monkeypatch.setattr(net, "wait", wait_for_response)
    recorded_drf.fallback = fetch
    with ThreadPoolExecutor(4) as ex:
        rows = [f.result() for f in [net.submit(ex, law._full_units, "소득세법", AS_OF) for _ in range(4)]]
    assert all(r == rows[0] for r in rows) and rows[0]
    assert len(drf.calls) == len(set(drf.calls)) == 2, drf.calls   # lawSearch 1 + eflaw 전문 1


@pytest.fixture
def _saved_tool_responses(recorded_drf, law_today):
    def replay(monkeypatch, tmp_path):
        """고정 DRF/NTIS 응답을 재생해 도구 결과 전체를 비교한다."""
        from korean_tax_mcp import ntis, server

        doc_id = "990000000001"
        row = {"DOC_ID": doc_id, "TTL": "공익신탁 비과세 소득", "NTST_DCM_DSCM_CNTN": "재생-1",
               "GIST_CNTN": "공익신탁 비과세 요건", "NTST_DCM_RGT_DT": "20240201"}
        rule = {"lawClCd": "5", "ntstTextNm": "12-1", "ntstTextUqno1": "0012005", "ntstTextCntn": "공익신탁의 이익"}
        name = {"ntstNm": "소득세법", "ntstBscId": "1"}
        responses = {
            "ASISTZ001MR01": [name],
            "ASISTD001MR03": {"bscExrDVOList": [{"rgtYr": "2026"}]},
            "ASISTD001MR02": {"bscExrDVOList": [rule]},
            "ASISTE001MR01": {"exeBaseDVOList": [name]},
            "ASISTE001MR02": {"exeBaseDVOList": [{**rule, "srtOrdr": 12}]},
            "ASEISA001MR01": {"searchResultVO": {"collectionList": [
                {"nameKr": "해석", "totalCount": 1, "resultList": [row]}]}},
            "ASIQTB002PR01": {"dcmDVO": {"ntstDcmDscmCntn": "재생-1", "ntstDcmTtl": row["TTL"],
                                         "ntstDcmRgtDt": "20240201", "ntstDcmCntn": "재생용 문서 본문"}},
        }

        def drf(path, query):
            data = fake(path, query)
            if "부칙" in data.get("법령", {}):
                data["법령"]["부칙"]["부칙단위"] = [{"부칙공포일자": "20240101",
                                                    "부칙내용": "부칙 <제1호,2024.1.1>\n제12조 개정규정은 즉시 적용한다."}]
            return data

        fake = FakeDRF()
        recorded_drf.fallback = drf
        law_today(AS_OF)
        monkeypatch.setattr(ntis, "CACHE", tmp_path)
        monkeypatch.setattr(ntis, "_fetch", lambda action, param, timeout: responses[action])
        monkeypatch.setenv("LAW_OC", "test")
        common = {"law_name": "소득세법", "as_of": AS_OF}
        statement = "공익신탁의 이익에 대해서는 소득세를 과세하지 아니한다."
        calls = {
            "law_article": dict(common, article="제12조"),
            "find_article": dict(common, keyword="비과세소득"),
            "research_issue": {"law_name": "소득세법", "article": "제12조", "period": "2024"},
            "article_addenda": {"law_name": "소득세법", "article": "제12조"},
            "search_tax_rulings": {"query": "공익신탁 비과세 요건"},
            "get_tax_ruling": {"id": doc_id},
            "verify_statement": dict(common, article="제12조", statement=statement),
            "judge_options": dict(common, articles=["제12조", "제13조"], statements=[statement]),
            "timing_rules": {"tax": "소득"},
            "interest_income_guide": {"year": 2025, "income_type": "예금 이자"},
        }
        return {name: getattr(server, name)(**kwargs) for name, kwargs in calls.items()}
    return replay


def test_saved_tool_responses_match_baseline(monkeypatch, tmp_path, network_clock, _saved_tool_responses):
    from pathlib import Path

    from korean_tax_mcp import ntis

    expected = json.loads((Path(__file__).parent / "fixtures" / "perf_tool_outputs.json").read_text())
    caches = (ntis.laws, ntis._rules, ntis._standards)
    law.clear_caches()
    for cache in caches:
        cache.cache_clear()
    try:
        for _ in range(2):
            assert _saved_tool_responses(monkeypatch, tmp_path) == expected
    finally:
        law.clear_caches()
        for cache in caches:
            cache.cache_clear()


@pytest.fixture(params=[
    net.BudgetExceeded(45),
    net.Unreachable("law", "reset", 1),
    urllib.error.HTTPError("https://example.invalid", 503, "Unavailable", None, None),
], ids=["budget", "connection", "http"])
def request_error(request):
    return request.param


def test_find_article_keeps_results_when_one_request_fails(recorded_drf, drf, monkeypatch, request_error):
    from korean_tax_mcp import server

    def get(path, query):
        if urllib.parse.unquote(query).endswith("법인세법"):
            raise request_error
        return drf(path, query)

    recorded_drf.fallback = get
    result = server.find_article("비과세소득", as_of=AS_OF)
    assert result["결과"]
    assert result["부분 결과"]["법인세법"] == str(request_error)


def test_find_article_propagates_unexpected_error(recorded_drf, drf, monkeypatch):
    error = ValueError("조문 처리 오류")

    def get(path, query):
        if urllib.parse.unquote(query).endswith("법인세법"):
            raise error
        return drf(path, query)

    recorded_drf.fallback = get
    with pytest.raises(ValueError) as raised:
        law.find_article("비과세소득", ["소득세법", "법인세법"], AS_OF)
    assert raised.value is error


def test_research_keeps_statutes_when_rulings_request_fails(drf, monkeypatch, request_error):
    from korean_tax_mcp import server

    def offline(*args):
        raise request_error

    monkeypatch.setattr(ntis, "search", offline)
    monkeypatch.setattr(ntis, "basic_rules", lambda *args: {})
    monkeypatch.setattr(ntis, "exec_standards", lambda *args: {})
    result = server.research_issue("소득세법", "제12조", "2025")
    assert result["그 해 조문(3단)"][0]["본문"]
    assert result["해석·판례"] == []
    assert result["부분 결과"]["해석·판례"] == str(request_error)


@pytest.mark.parametrize("source, error_type", [
    ("search", ValueError),
    ("basic_rules", law.NoKey),
    ("exec_standards", law.NoKey),
    ("registration_date", ValueError),
])
def test_research_propagates_unexpected_error(drf, monkeypatch, source, error_type):
    error = error_type("조회 처리 오류")
    registration_date = "20250101"
    article = law.article

    def fail(*args):
        raise error

    def lookup(law_name, article_no, as_of):
        if as_of == registration_date:
            raise error
        return article(law_name, article_no, as_of)

    monkeypatch.setattr(ntis, "basic_rules", lambda *args: {})
    monkeypatch.setattr(ntis, "exec_standards", lambda *args: {})
    monkeypatch.setattr(ntis, "search", lambda *args: [{"일자": registration_date}])
    if source == "registration_date":
        monkeypatch.setattr(law, "article", lookup)
    else:
        monkeypatch.setattr(ntis, source, fail)

    with pytest.raises(error_type) as raised:
        timeline.research("소득세법", "제12조", "2025")
    assert raised.value is error
