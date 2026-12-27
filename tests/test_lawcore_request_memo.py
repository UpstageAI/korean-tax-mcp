"""도구 호출의 경계, 동시 조회와 실패 뒤 재시도를 가짜 DRF로 확인한다."""
import asyncio
import json
from threading import Event

import pytest

from korean_tax_mcp import net, server
from korean_tax_mcp.lawcore import calls, edition, memo, runtime, source

PATH = "lawService.do"
FULL = "target=eflaw&MST=123&efYd=20260101"
DOCUMENT = {"법령": {"조문": {"조문단위": [{"조문번호": "12", "조문내용": "제12조(범위)"}]}}}


def test_jobs_share_pending_response_and_receive_independent_json():
    started, waiting = Event(), Event()

    def fetch(path, query):
        started.set()
        assert waiting.wait(5)
        return DOCUMENT

    def wait(future):
        waiting.set()
        return future.result(timeout=5)

    drf = source.RecordedSource(handler=fetch)
    with source.use(source=drf), memo.request_scope(wait=wait), runtime.active.job_scope(1):
        first = runtime.active.start_job(lambda: edition.get(PATH, FULL))
        assert started.wait(5)
        (second, error), = runtime.active.batch(lambda q: edition.get(PATH, q), ["efYd=20260101&MST=123&target=eflaw"])
        assert error is None
        original = runtime.job_result(first)
        assert second == original
        second["법령"].clear()
        assert original == DOCUMENT and edition.get(PATH, FULL) == DOCUMENT
    assert len(drf.calls) == 1


@pytest.mark.parametrize("failure", [RuntimeError("전송 실패"), calls.CallBudgetExceeded(1, 1),
                                     net.BudgetExceeded(1), {"error": "확인 불가"},
                                     {"법령": {"error": "조회 실패", "조문": {}}},
                                     {"LawSearch": {"totalCnt": 0, "resultCode": "E01"}}])
def test_only_success_survives_until_next_lookup(failure):
    drf = source.RecordedSource(handler=lambda *args: failure if len(drf.calls) == 1 else DOCUMENT)
    with source.use(source=drf), memo.request_scope():
        if isinstance(failure, Exception):
            with pytest.raises(type(failure)):
                edition.get(PATH, FULL)
        else:
            assert edition.get(PATH, FULL) == failure
        assert edition.get(PATH, FULL) == edition.get(PATH, FULL) == DOCUMENT
    assert len(drf.calls) == 2


@pytest.mark.parametrize("reply", [OSError("전송 실패"), {"법령": {"오류": "실패", "기본정보": {}}}])
def test_failed_entry_notifies_after_removal(reply, monkeypatch):
    notifications = []
    condition = memo.Condition

    class CheckedCondition(condition):
        def notify_all(self):
            notifications.append(len(memo._active.get().entries))
            super().notify_all()

    monkeypatch.setattr(memo, "Condition", CheckedCondition)
    reader = source.RecordedSource(handler=lambda *_: reply)
    with source.use(source=reader), memo.request_scope():
        if isinstance(reply, Exception):
            with pytest.raises(OSError):
                edition.get(PATH, FULL)
        else:
            assert edition.get(PATH, FULL) == reply
    assert notifications == [0]


def test_distinct_requests_keep_arguments_and_article_response_shape():
    from drf_fake import fixture

    # DRF 조 단건에는 같은 번호의 장·절 머리와 시행본 식별 정보도 들어 있다.
    single = fixture("ita_12.json")
    full_query = FULL.replace("20260101", single["법령"]["기본정보"]["시행일자"])
    single_query = full_query + "&JO=001200"
    units = single["법령"]["조문"]["조문단위"]
    body_only = {"법령": {"조문": {"조문단위": [u for u in units if u["조문여부"] == "조문"]}}}
    queries = [full_query, single_query, FULL, full_query.replace("123", "124"),
               full_query + "&extra=", full_query.replace("eflaw", "elaw")]
    drf = source.RecordedSource(handler=lambda path, query: single if query == single_query else body_only)
    with source.use(source=drf), memo.request_scope():
        for query in queries:
            expected = single if query == single_query else body_only
            assert edition.get(PATH, query) == expected
            assert edition.get(PATH, query) == expected
        assert edition.get("lawSearch.do", FULL) == body_only
    assert drf.calls == [(PATH, query) for query in queries] + [("lawSearch.do", FULL)]


def test_tool_calls_get_separate_memos_even_when_started_together(drf):
    from test_admrul_asof_1111 import NAME, _fake_get

    drf.fallback = _fake_get
    args = {"law_name": NAME, "article": "제9-5조", "when": {"date": "20171231"}}

    async def pair():
        return await asyncio.gather(*(server.mcp.call_tool("law_article", args) for _ in range(2)))

    responses = asyncio.run(pair())
    assert all("2016. 10. 5." in json.loads(r.content[0].text)["인용"] for r in responses)
    # 각 호출의 본문과 부칙이 같은 발령본을 읽는다. 이 상세 조회에는 프로세스 캐시가 없다.
    detail = (PATH, "target=admrul&ID=100")
    assert drf.calls.count(detail) == len(responses)
    asyncio.run(server.mcp.call_tool("law_article", args))
    assert drf.calls.count(detail) == len(responses) + 1


def test_timed_out_waiter_leaves_owner_and_other_waiters_running():
    started, release = Event(), Event()

    def fetch(path, query):
        started.set()
        assert release.wait(5)
        return DOCUMENT

    drf = source.RecordedSource(handler=fetch)
    with source.use(source=drf), memo.request_scope(wait=net.wait_for_response), runtime.active.job_scope(1):
        first = runtime.active.start_job(lambda: edition.get(PATH, FULL))
        try:
            assert started.wait(5)
            with net.budget(0), pytest.raises(net.BudgetExceeded):
                edition.get(PATH, FULL)
        finally:
            release.set()
        assert runtime.job_result(first) == edition.get(PATH, FULL) == DOCUMENT
    assert drf.calls == [(PATH, FULL)]


def test_unserializable_success_is_returned_but_not_shared():
    from datetime import date

    body = {"법령": {"조문": {"조문단위": []}, "기본정보": {"공포일": date(2026, 1, 1)}}}
    drf = source.RecordedSource(handler=lambda path, query: body)
    with source.use(source=drf), memo.request_scope():
        assert edition.get(PATH, FULL) is body
        assert edition.get(PATH, FULL) is body
    assert len(drf.calls) == 2


def test_invalid_utf8_queries_do_not_share_a_key():
    seen = []

    def fetch(path, query):
        seen.append(query)
        return {"LawSearch": {"totalCnt": "0", "law": []}}

    drf = source.RecordedSource(handler=fetch)
    with source.use(source=drf), memo.request_scope():
        edition.get("lawSearch.do", "query=%ff")
        edition.get("lawSearch.do", "query=%fe")
        edition.get("lawSearch.do", "query=%ff")
    assert seen == ["query=%ff", "query=%fe"]


def test_decoding_one_response_does_not_lock_unrelated_requests(monkeypatch):
    decoding, release = Event(), Event()
    loads = json.loads

    def slow_decode(snapshot):
        decoding.set()
        assert release.wait(2)
        return loads(snapshot)

    drf = source.RecordedSource(handler=lambda *_: DOCUMENT)
    with source.use(source=drf), memo.request_scope(), runtime.active.job_scope(2):
        edition.get(PATH, FULL)
        monkeypatch.setattr(memo.json, "loads", slow_decode)
        first = runtime.active.start_job(lambda: memo.received(drf, PATH, FULL))
        assert decoding.wait(2)
        try:
            assert edition.get(PATH, FULL + "&JO=001200") == DOCUMENT
        finally:
            release.set()
        shared = runtime.job_result(first)
        assert shared == DOCUMENT
        assert shared is memo.received(drf, PATH, FULL)
