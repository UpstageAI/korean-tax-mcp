"""도구 호출의 경계, 동시 조회와 실패 뒤 재시도를 가짜 DRF로 확인한다.

시간 예산이 걸린 시험은 budget_clock(0초에서 멈춘 시계)을 쓴다. 남은 시간이 벽시계에 따라
달라지지 않고, 순서는 Event로만 정한다.
"""
import asyncio
import json
import math
from threading import Event

import pytest

from korean_tax_mcp import net, server
from korean_tax_mcp.lawcore import calls, edition, memo, runtime, source

PATH = "lawService.do"
FULL = "target=eflaw&MST=123&efYd=20260101"
DOCUMENT = {"법령": {"조문": {"조문단위": [{"조문번호": "12", "조문내용": "제12조(범위)"}]}}}
# 순서를 맞추는 Event 대기의 상한. 정상 경로에서는 바로 풀리고, 멈춘 경우에만 이 시간 뒤 실패한다.
GUARD = 30


def test_jobs_share_pending_response_and_receive_independent_json():
    started, waiting = Event(), Event()

    def fetch(path, query):
        started.set()
        assert waiting.wait(GUARD)
        return DOCUMENT

    def wait(future):
        waiting.set()
        return future.result(timeout=GUARD)

    drf = source.RecordedSource(handler=fetch)
    with source.use(source=drf), memo.request_scope(wait=wait), runtime.active.job_scope(1):
        first = runtime.active.start_job(lambda: edition.get(PATH, FULL))
        assert started.wait(GUARD)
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


def test_timed_out_waiter_leaves_owner_and_other_waiters_running(budget_clock):
    started, release = Event(), Event()

    def fetch(path, query):
        started.set()
        assert release.wait(GUARD)
        return DOCUMENT

    drf = source.RecordedSource(handler=fetch)
    with source.use(source=drf), memo.request_scope(wait=net.wait_for_response), runtime.active.job_scope(1):
        first = runtime.active.start_job(lambda: edition.get(PATH, FULL))
        try:
            assert started.wait(GUARD)
            with net.budget(0), pytest.raises(net.BudgetExceeded):
                edition.get(PATH, FULL)
        finally:
            release.set()
        assert runtime.job_result(first) == edition.get(PATH, FULL) == DOCUMENT
    assert drf.calls == [(PATH, FULL)]


# 대기자가 재시도를 판정할 때 남은 시간(left). 규칙은 left가 없거나 소유자가 쓴 예산보다 클 때만 재시도다.
# 같은 예산(3초)은 재시도하지 않고, 3초보다 조금이라도 크면 재시도한다.
# 이전 시험은 실제 시작값 t에서 net.budget(3)을 열어 left = (t + 3) - t를 비교했다. BLOCK_NET 시험의 시계는
# sleep 전까지 멈춰 있어 이 값이 부동소수 반올림으로 3보다 커지는 t(예: 1.028, 61.001)가 있었고,
# 그때 '같은 예산' 경우가 재시도해 DID NOT RAISE로 가끔 실패했다. 지금은 0초에서 시작해 left가 정확하다.
@pytest.mark.parametrize(("failure", "left", "retry"), [
    (net.BudgetExceeded(3), 30, True),
    (net.BudgetExceeded(3), None, True),
    (net.BudgetExceeded(3), 3, False),
    (net.BudgetExceeded(3), math.nextafter(3, math.inf), True),
    (net.BudgetExceeded(3), 2, False),
    (calls.CallBudgetExceeded(3, 3), 30, False),
    (OSError("전송 실패"), 30, False),
], ids=["longer", "unbounded", "equal", "just-above", "shorter", "call-cap", "transport"])
def test_waiter_retries_only_with_a_larger_time_budget(budget_clock, failure, left, retry):
    from contextlib import nullcontext

    started, waiting = Event(), Event()

    def fetch(path, query):
        if not started.is_set():
            started.set()
            assert waiting.wait(GUARD), "대기자가 소유자의 응답을 기다리기 전에 소유자가 끝나면 안 된다"
            raise failure
        return DOCUMENT

    def wait(future):
        waiting.set()
        return net.wait_for_response(future)

    reader = source.RecordedSource(handler=fetch)
    with source.use(source=reader), memo.request_scope(wait=wait), runtime.active.job_scope(1):
        owner = runtime.active.start_job(lambda: edition.get(PATH, FULL))
        assert started.wait(GUARD)
        with net.budget(left) if left is not None else nullcontext():
            # 멈춘 시계라 판정 시점에도 남은 시간이 연 예산과 정확히 같다.
            assert runtime.active.remaining() == left
            if retry:
                assert edition.get(PATH, FULL) == DOCUMENT
            else:
                with pytest.raises(type(failure)) as waiter_error:
                    edition.get(PATH, FULL)
                assert waiter_error.value is failure
        assert owner()[1] is failure
    assert reader.calls == [(PATH, FULL)] * (2 if retry else 1)


@pytest.mark.parametrize("second_failure", [False, True])
def test_waiters_share_one_retry_after_owner_budget_failure(budget_clock, second_failure):
    from threading import Lock

    failure, again = net.BudgetExceeded(3), net.BudgetExceeded(3)
    release, rejoined, lock, waiting = Event(), Event(), Lock(), []
    attempts = []

    def fetch(path, query):
        attempts.append(query)
        assert release.wait(GUARD)
        if len(attempts) == 1:
            raise failure
        assert rejoined.wait(GUARD)  # 다른 대기자가 다시 받는 요청을 기다리는 중이다.
        if second_failure:
            raise again
        return DOCUMENT

    def wait(future):
        with lock:
            waiting.append(future)
            if len(waiting) == 2:
                release.set()
            if len(waiting) == 3:
                rejoined.set()
        return net.wait_for_response(future)

    def waiter():
        with net.budget(30):
            return edition.get(PATH, FULL)

    reader = source.RecordedSource(handler=fetch)
    with source.use(source=reader), memo.request_scope(wait=wait), runtime.active.job_scope(3):
        owner = runtime.active.start_job(lambda: edition.get(PATH, FULL))
        waiters = [runtime.active.start_job(waiter) for _ in range(2)]
        results = [job() for job in waiters]
        assert owner()[1] is failure
    # 실패한 소유자 뒤에는 대기자 하나만 다시 받고, 다른 대기자는 그 응답을 함께 쓴다.
    assert reader.calls == [(PATH, FULL)] * 2
    if second_failure:
        # 다시 받은 대기자도 예산 오류로 실패하면 나머지 대기자는 한 번 더 재시도하지 않는다.
        assert sorted(error is again for _, error in results) == [True, True]
    else:
        assert results == [(DOCUMENT, None)] * 2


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
        assert release.wait(GUARD)
        return loads(snapshot)

    drf = source.RecordedSource(handler=lambda *_: DOCUMENT)
    with source.use(source=drf), memo.request_scope(), runtime.active.job_scope(2):
        edition.get(PATH, FULL)
        monkeypatch.setattr(memo.json, "loads", slow_decode)
        first = runtime.active.start_job(lambda: memo.received(drf, PATH, FULL))
        assert decoding.wait(GUARD)
        try:
            assert edition.get(PATH, FULL + "&JO=001200") == DOCUMENT
        finally:
            release.set()
        shared = runtime.job_result(first)
        assert shared == DOCUMENT
        assert shared is memo.received(drf, PATH, FULL)
