import asyncio
import json
from concurrent.futures import as_completed, wait
from itertools import islice
from threading import Event

import pytest

from korean_tax_mcp import law, net, ntis, server, timeline


@pytest.fixture
def research(drf, law_today, monkeypatch):
    law_today("20250201")
    monkeypatch.setattr(ntis, "basic_rules", lambda *args: {"통칙": [{"본문": "통칙 원문"}]})
    monkeypatch.setattr(ntis, "exec_standards", lambda *args: {"항목": [{"본문": "집행기준 원문"}]})
    monkeypatch.setattr(ntis, "search", lambda *args: [{"문서번호": "예시-1"}])
    drf.statute("예시법", "제1조", "현행 본문", mst="2", effective="20250101")
    monkeypatch.setattr(server.solar, "available", lambda: False)

    def call(lang):
        args = {"law_name": "예시법", "article": "제1조 제1항", "period": "2024", "lang": lang}
        response = asyncio.run(server.mcp.call_tool("research_issue", args))
        result = json.loads(response.content[0].text)
        assert result["요청 항" if lang == "ko" else "requested_paragraph"] == "제1항"
        return result

    return call


def _run_to_deadline(drf, research, lang, error, clock, monkeypatch):
    """기준일 요청만 대기시킨 채 다른 작업이 끝나면 45초 시한을 넘긴다."""
    drf.edition("예시법", "1", "20240101")
    started, release = Event(), Event()
    jobs = []

    def article(mst, effective, jo):
        if mst == "1":
            started.set()
            assert release.wait(timeout=10)
            raise error
        return {"법령": {"조문": {"조문단위": drf.articles[mst, "제1조"]}}}

    def wait_for_jobs(futures, timeout=None):
        if isinstance(futures, tuple):  # 같은 캐시 항목을 기다리는 단일 요청
            return wait(futures, timeout=timeout)
        jobs.extend(futures)
        assert started.wait(timeout=5)
        # 기준일 요청은 release까지 끝날 수 없다. 다른 모든 실제 Future의 완료를 기다린다.
        list(islice(as_completed(futures, timeout=5), len(futures) - 1))
        clock.sleep(error.seconds)
        return wait(futures, timeout=max(0, net.remaining()))

    drf.article_response = article
    monkeypatch.setattr(net, "wait", wait_for_jobs)
    try:
        return research(lang)
    finally:
        release.set()
        _, pending = wait(jobs, timeout=5)
        assert not pending


@pytest.mark.parametrize("lang", ["ko", "en"])
@pytest.mark.parametrize("error", [net.BudgetExceeded(45), law.NoKey("법제처 키 미설정")],
                         ids=["lookup-failure", "missing-key"])
def test_statute_error_keeps_independent_sources(drf, research, lang, error, network_clock, monkeypatch):
    if isinstance(error, law.NoKey):
        key = drf.key("lawSearch.do", "target=eflaw&display=100&page=1&nw=1,2,3&query=예시법")
        drf.responses[key] = error
        result = research(lang)
    else:
        result = _run_to_deadline(drf, research, lang, error, network_clock, monkeypatch)

    assert "error" not in result, result
    if lang == "ko":
        statutes, partial = "그 해 조문(3단)", "부분 결과"
        assert result["기준일"] == "20241231"
        assert result["기본통칙"] == [{"본문": "통칙 원문"}]
        assert result["집행기준"] == [{"본문": "집행기준 원문"}]
        assert result["해석·판례"] == [{"문서번호": "예시-1"}]
    else:
        statutes, partial = "statutes_at_base_date", "partial_result"
        assert result["base_date"] == "20241231"
        assert result["basic_rules"] == [{"text": "통칙 원문"}]
        assert result["execution_standards"] == [{"text": "집행기준 원문"}]
        assert result["rulings_and_decisions"] == [{"doc_no": "예시-1"}]
    assert result[statutes] == {"error": str(error)}
    if isinstance(error, law.NoKey):
        assert partial not in result
    else:
        assert result[partial] == {statutes: str(error)}


def test_base_article_budget_keeps_current_article_and_reports_failed_tier(drf, research):
    drf.edition("예시법", "1", "20240101")
    request = ("lawService.do", "target=eflaw&MST=1&efYd=20240101&JO=000100")
    error = net.BudgetExceeded(45)
    drf.responses[drf.key(*request)] = error
    result = research("ko")
    assert request in drf.calls
    row, = result["그 해 조문(3단)"]
    assert row == {"단계": "법률", "법령": "예시법", "조": "제1조", "error": str(error)}
    assert result["부분 결과"] == {"그 해 조문(3단)": "위임체계: 예시법 제1조"}
    assert result["현행과 비교"]["확인"] == {"기준일 시행본": "조회 실패", "현행 시행본": "확인"}


def test_ruling_search_error_keeps_statute_and_other_ntis_sources(drf, research, monkeypatch):
    error = net.Unreachable("nts", "timeout", 1)

    def unavailable(*args):
        raise error

    monkeypatch.setattr(ntis, "search", unavailable)
    drf.statute("예시법", "제1조", "기준일 본문", effective="20240101")
    result = research("ko")
    assert result["해석·판례"] == []
    assert result["부분 결과"] == {"해석·판례": str(error)}
    assert result["그 해 조문(3단)"][0]["본문"] == "기준일 본문"
    assert result["기본통칙"] == [{"본문": "통칙 원문"}]
    assert result["집행기준"] == [{"본문": "집행기준 원문"}]


@pytest.mark.parametrize("lang", ["ko", "en"])
@pytest.mark.parametrize("empty", [False, True], ids=["article", "empty"])
def test_statute_list_preserves_reading_notes_or_empty_list(drf, research, lang, empty):
    body = "제1조(대상) ① 대상이다. 다만, 예외가 있다."
    if not empty:
        drf.statute("예시법", "제1조", body, effective="20240101")
    result = research(lang)
    row, = result["그 해 조문(3단)" if lang == "ko" else "statutes_at_base_date"]
    if empty:
        # 현행 조회기는 기준일에 시행본이 없어도 요청 조문을 한 행 남긴다.
        assert "20241231 이전 시행본이 없음" in row["error"]
        assert ("본문" if lang == "ko" else "text") not in row
        assert ("읽기 주의" if lang == "ko" else "reading_notes") not in row
    else:
        assert row["본문" if lang == "ko" else "text"] == body
        notes = row["읽기 주의" if lang == "ko" else "reading_notes"]
        assert notes[0]["원문" if lang == "ko" else "original_text"] == "다만, 예외가 있다."


@pytest.mark.parametrize("lang", ["ko", "en"])
def test_archived_empty_statute_list_survives_server_postprocessing(research, monkeypatch, lang):
    # 이전 조회기가 반환한 빈 목록도 서버에서 그대로 읽고 두 언어로 내보낼 수 있어야 한다.
    def archived(name, article, period, *args):
        day, why = timeline.base_date(period)
        completed = {"그 해 조문(3단)": ([], None), "현행과 비교": ({}, None),
                     "기본통칙": ({}, None), "집행기준": ({}, None), "해석·판례": ([], None)}
        return timeline._research_result(name, article, day, why, completed, [], lambda dates: [])

    monkeypatch.setattr(timeline, "research", archived)
    result = research(lang)
    assert result["그 해 조문(3단)" if lang == "ko" else "statutes_at_base_date"] == []
