"""확인 기준일 뒤의 기준일 — 법령 연혁에 새 시행본이 없을 때만 답한다."""
import asyncio
import json
from datetime import date

import pytest

from korean_tax_mcp import law, verified_window
from korean_tax_mcp.server import mcp

VERIFIED = date(2026, 12, 21)
ROWS = {
    "국세기본법": [{"시행일자": "20260811", "공포일자": "20260811"}, {"시행일자": "20261002", "공포일자": "20260922"}],
    "국세기본법 시행령": [{"시행일자": "20260701", "공포일자": "20260630"}],
    "지방세기본법": [{"시행일자": "20261002", "공포일자": "20260922"}],
}


@pytest.fixture
def history(monkeypatch):
    rows = {name: [dict(row) for row in editions] for name, editions in ROWS.items()}
    monkeypatch.setattr(law, "_versions", lambda name: rows.get(name, []))
    monkeypatch.setattr(law, "today", lambda: "20261224")
    return rows


def _tool(name, args):
    response = asyncio.run(mcp.call_tool(name, args))
    assert not response.is_error
    return json.loads(response.content[0].text)


def test_no_new_edition_extends_to_as_of(history):
    result = verified_window.recheck(("국세기본법", "국세기본법 시행령"), VERIFIED, date(2026, 12, 24))
    assert result["기준일 시행본"] == [
        {"법령": "국세기본법", "시행일": "2026-10-02"}, {"법령": "국세기본법 시행령", "시행일": "2026-07-01"},
    ]
    assert "2026-12-21" in result["내용"] and "2026-12-24" in result["내용"]


@pytest.mark.parametrize("row", [
    {"시행일자": "20261223", "공포일자": "20261201"},   # 확인 기준일 뒤 시행
    {"시행일자": "20261101", "공포일자": "20261222"},   # 확인 기준일 뒤 공포, 소급 시행
    {"시행일자": "20270101", "공포일자": "20261223"},   # 확인 기준일 뒤 공포, 기준일 뒤 시행 — 부칙 미대조
    {"시행일자": "20261002", "공포일자": ""},           # 공포일을 읽지 못함
    {"시행일자": "2026-10-02", "공포일자": "20260922"},  # 날짜 형식이 다름
])
def test_new_edition_blocks(history, row):
    history["국세기본법"].append(row)
    assert verified_window.recheck(("국세기본법",), VERIFIED, date(2026, 12, 24)) is None


def test_scheduled_edition_after_as_of_does_not_block(history):
    history["국세기본법"].append({"시행일자": "20270101", "공포일자": "20261201"})
    assert verified_window.recheck(("국세기본법",), VERIFIED, date(2026, 12, 24))


def test_inside_window_is_not_rechecked(history, monkeypatch):
    called = []
    monkeypatch.setattr(law, "_versions", lambda name: called.append(name) or [])
    assert verified_window.recheck(("국세기본법",), VERIFIED, date(2026, 12, 21)) is None
    assert not called


FUTURE_NOTE = "2026-12-24 현재 공포된 개정 기준 — 이후 공포되는 개정(특히 2월쯤 시행령)은 반영 안 됨"


def test_future_day_in_the_same_year_answers_with_a_future_note(history):
    today = verified_window.recheck(("국세기본법",), VERIFIED, date(2026, 12, 24))
    assert "앞날 기준일" not in today                       # 오늘까지는 표시가 없다
    ahead = verified_window.recheck(("국세기본법",), VERIFIED, date(2026, 12, 31))
    assert ahead["앞날 기준일"] == FUTURE_NOTE and ahead["확인한 날"] == "2026-12-24" and ahead["확인 끝일"] == "2026-12-31"
    assert "2026-12-24 현재 공포된 것은 없음" in ahead["내용"]


@pytest.mark.parametrize("row", [
    {"시행일자": "20261228", "공포일자": "20261201"},   # 기준일 전에 시행되는 미대조 개정
    {"시행일자": "20270101", "공포일자": "20261223"},   # 확인 기준일 뒤 공포 — 부칙 미대조
])
def test_future_day_with_unreviewed_amendment_blocks(history, row):
    history["국세기본법"].append(row)
    assert verified_window.recheck(("국세기본법",), VERIFIED, date(2026, 12, 31)) is None


def test_future_day_in_a_later_year_needs_a_reviewed_amendment_of_that_year(history, monkeypatch):
    # 다음 해에 시행되는 개정을 대조한 기록이 없으면 연혁이 조용해도 넓히지 않는다(연말 개정을 아직 보지 못한 해)
    assert verified_window.recheck(("국세기본법",), VERIFIED, date(2027, 1, 1)) is None
    assert verified_window.recheck(("지방세기본법",), VERIFIED, date(2027, 1, 1)) is None
    history["국세기본법"] += [{"시행일자": day, "공포일자": "20261222", "공포번호": "22143"}
                          for day in ("20270101", "20270401", "20270623")]
    for scope, last, first_blocked in (("불복", date(2027, 12, 31), date(2028, 1, 1)),
                                       ("세무조사", date(2027, 12, 31), date(2028, 1, 1))):
        answered = verified_window.recheck(("국세기본법",), VERIFIED, last, scope)
        assert answered["앞날 기준일"] == FUTURE_NOTE and answered["반영한 개정"][0]["시행일"] == "2027-01-01"
        assert verified_window.recheck(("국세기본법",), VERIFIED, first_blocked, scope) is None
    assert verified_window.recheck(("국세기본법",), VERIFIED, date(2027, 1, 1), "기타소득") is None   # 대조 기록에 없는 도구
    # 날이 지나 기준일이 과거가 되면 앞날 표시 없이 기존 길로 답한다
    monkeypatch.setattr(law, "today", lambda: "20270102")
    past = verified_window.recheck(("국세기본법",), VERIFIED, date(2027, 1, 1), "불복")
    assert past and "앞날 기준일" not in past and past["확인한 날"] == "2027-01-02"


def test_future_tools_carry_the_note(history):
    history["국세기본법"] += [{"시행일자": "20270101", "공포일자": "20261222", "공포번호": "22143"}]
    appeal = _tool("tax_appeal_path", {
        "disposition": "고지", "as_of": "2027-01-04", "received_on": "2026-12-10", "extra_holidays": [],
    })
    assert "상태" not in appeal and appeal["연혁 재확인"]["앞날 기준일"] == FUTURE_NOTE
    audit = _tool("tax_audit_procedure_check", {
        "issues": ["중복조사"], "facts": {"prior_audits": []}, "as_of": "2027-01-04",
    })
    assert audit["연혁 재확인"]["앞날 기준일"] == FUTURE_NOTE and audit["판정"][0]["판정"] != "판단 불가"
    english = _tool("tax_audit_procedure_check", {
        "issues": ["중복조사"], "facts": {"prior_audits": []}, "as_of": "2027-01-04", "lang": "en",
    })
    assert "future_as_of" in english["edition_history_recheck"]


def test_inside_window_tools_make_no_history_call(history, monkeypatch):
    def called(name):
        raise AssertionError("확인 기준일 이내에는 연혁을 조회하지 않는다")

    monkeypatch.setattr(law, "_versions", called)
    audit = _tool("tax_audit_procedure_check", {
        "issues": ["중복조사"], "facts": {"prior_audits": []}, "as_of": "2026-12-21",
    })
    appeal = _tool("tax_appeal_path", {
        "disposition": "고지", "as_of": "2026-12-21", "received_on": "2026-10-05", "extra_holidays": [],
    })
    assert "연혁 재확인" not in audit and "연혁 재확인" not in appeal


@pytest.mark.parametrize(("verified", "rechecked", "expected"), [
    (date(2026, 12, 21), (date(2026, 12, 21), date(2026, 12, 24)), date(2026, 12, 24)),
    (date(2026, 12, 22), (date(2026, 12, 21), date(2026, 12, 24)), date(2026, 12, 24)),
    (date(2026, 12, 18), (date(2026, 12, 21), date(2026, 12, 24)), date(2026, 12, 18)),   # 12/19~21이 비어 넓히지 않음
    (date(2026, 12, 21), None, date(2026, 12, 21)),
])
def test_recheck_extends_only_without_a_gap(verified, rechecked, expected):
    from korean_tax_mcp import tax_appeal

    assert tax_appeal._extended(verified, rechecked) == expected


def test_earlier_verified_route_is_not_extended_across_a_gap(history, monkeypatch):
    from korean_tax_mcp import tax_appeal

    monkeypatch.setattr(tax_appeal, "TRIBUNAL_VERIFIED_THROUGH", date(2026, 12, 18))
    result = _tool("tax_appeal_path", {
        "disposition": "고지", "as_of": "2026-12-24", "received_on": "2026-09-25", "extra_holidays": [],
    })
    assert result["상태"] == "판단 불가" and "연혁 재확인" not in result


def test_lookup_failure_or_missing_law_blocks(history, monkeypatch):
    assert verified_window.recheck(("없는법",), VERIFIED, date(2026, 12, 24)) is None

    def fail(name):
        raise law.NoKey("no key")

    monkeypatch.setattr(law, "_versions", fail)
    assert verified_window.recheck(("국세기본법",), VERIFIED, date(2026, 12, 24)) is None


def test_audit_answers_after_verified_date_when_history_is_unchanged(history):
    result = _tool("tax_audit_procedure_check", {
        "issues": ["중복조사"], "facts": {"prior_audits": []}, "as_of": "2026-12-24",
    })
    row, = result["판정"]
    assert row["판정"] == "요건 충족" and row["기준일 시행 원문 확인"]
    assert result["확인 기준일"] == "2026-12-21"
    assert result["연혁 재확인"]["확인한 날"] == "2026-12-24"
    assert "다시 조회" not in result


def test_audit_stays_blocked_when_a_new_edition_exists(history):
    history["국세기본법 시행령"].append({"시행일자": "20261223", "공포일자": "20261223"})
    result = _tool("tax_audit_procedure_check", {
        "issues": ["중복조사"], "facts": {"prior_audits": []}, "as_of": "2026-12-24",
    })
    assert result["판정"][0]["판정"] == "판단 불가" and "연혁 재확인" not in result


def test_national_appeal_answers_after_verified_date(history):
    result = _tool("tax_appeal_path", {
        "disposition": "고지", "as_of": "2026-12-24", "received_on": "2026-10-05", "extra_holidays": [],
    })
    assert "상태" not in result
    assert {row["경로"] for row in result["경로"] if row["상태"] == "기한 내"} == {"이의신청", "심사청구", "심판청구"}
    assert result["연혁 재확인"]["기준일 시행본"] == [{"법령": "국세기본법", "시행일": "2026-10-02"}]
    history["국세기본법"].append({"시행일자": "20261223", "공포일자": "20261223"})
    changed = _tool("tax_appeal_path", {
        "disposition": "고지", "as_of": "2026-12-24", "received_on": "2026-10-05", "extra_holidays": [],
    })
    assert changed["상태"] == "판단 불가" and "연혁 재확인" not in changed
    del history["국세기본법"][-1]
    ahead = _tool("tax_appeal_path", {
        "disposition": "고지", "as_of": "2026-12-25", "received_on": "2026-10-05", "extra_holidays": [],
    })
    assert "상태" not in ahead and ahead["연혁 재확인"]["앞날 기준일"].startswith("2026-12-24 현재 공포된 개정 기준")
    blocked = _tool("tax_appeal_path", {
        "disposition": "고지", "as_of": "2027-01-01", "received_on": "2026-10-05", "extra_holidays": [],
    })
    assert blocked["상태"] == "판단 불가" and "연혁 재확인" not in blocked   # 2027년 시행 개정의 대조 기록이 연혁에 없다


def test_local_objection_answers_after_verified_date(history):
    args = {"disposition": "고지", "tax_system": "지방세", "local_jurisdiction": "서울특별시",
            "local_tax_item": "취득세", "received_on": "2026-10-03", "extra_holidays": [], "as_of": "2026-12-24"}
    result = _tool("tax_appeal_path", args)
    assert (result["상태"], result["접수처"], result["마지막 날"]) == ("기한 내", "서울특별시장", "2027-01-04")
    assert result["연혁 재확인"]["확인한 날"] == "2026-12-24"
    history["지방세기본법"].append({"시행일자": "20261222", "공포일자": "20261222"})
    assert _tool("tax_appeal_path", args)["상태"] == "미지원 시행본"


def test_prior_edition_notice_answers_after_verified_date(history):
    args = {"disposition": "고지", "received_on": "2026-09-25", "extra_holidays": []}
    before = _tool("tax_appeal_path", {**args, "as_of": "2026-12-21"})
    after = _tool("tax_appeal_path", {**args, "as_of": "2026-12-24"})
    assert after.get("상태") != "판단 불가"
    assert (after["법령 시행본"], after["마지막 날"]) == (before["법령 시행본"], before["마지막 날"])
    assert after["연혁 재확인"]["확인 끝일"] == "2026-12-24"


def test_english_result_translates_recheck_keys(history):
    result = _tool("tax_audit_procedure_check", {
        "issues": ["중복조사"], "facts": {"prior_audits": []}, "as_of": "2026-12-24", "lang": "en",
    })
    record = result["edition_history_recheck"]
    assert {"checked_on", "recheck_from", "recheck_through", "content", "version_at_base_date"} <= set(record)
    assert record["version_at_base_date"][0] == {"law": "국세기본법", "effective": "2026-10-02"}


def test_english_result_translates_scheduled_amendment_keys(history):
    history["국세기본법"].append({"시행일자": "20270101", "공포일자": "20261222", "공포번호": "22143"})
    result = _tool("tax_audit_procedure_check", {
        "issues": ["중복조사"], "facts": {"prior_audits": []}, "as_of": "2026-12-24", "lang": "en",
    })
    record = result["edition_history_recheck"]
    assert record["scheduled_amendments"] == [
        {"law": "국세기본법", "promulgation_no": "22143", "promulgated": "2026-12-22", "effective": "2027-01-01"},
    ]
    assert not [key for key in list(record) + list(record["scheduled_amendments"][0]) if not key.isascii()]


def test_reviewed_scheduled_amendment_does_not_block_before_it_takes_effect(history):
    # 확인 기준일 뒤 공포, 부칙 시행일(2027-01-01)을 원문으로 대조해 둔 개정
    history["국세기본법"] += [
        {"시행일자": "20270101", "공포일자": "20261222", "공포번호": "22143"},
        {"시행일자": "20270401", "공포일자": "20261222", "공포번호": "22143"},
    ]
    record = verified_window.recheck(("국세기본법",), VERIFIED, date(2026, 12, 24))
    assert record["시행 예정 개정"] == [
        {"법령": "국세기본법", "공포번호": "22143", "공포일": "2026-12-22", "시행일": "2027-01-01"},
    ]
    assert record["기준일 시행본"] == [{"법령": "국세기본법", "시행일": "2026-10-02"}]
    # 대조하지 않은 다른 개정이 같이 있으면 막는다
    history["국세기본법"].append({"시행일자": "20270101", "공포일자": "20261223", "공포번호": "22999"})
    assert verified_window.recheck(("국세기본법",), VERIFIED, date(2026, 12, 24)) is None


AMENDMENT_22143 = [
    {"시행일자": day, "공포일자": "20261222", "공포번호": "22143"}
    for day in ("20270101", "20270401", "20270623", "20280101")
]


def test_reviewed_amendment_needs_a_tool_scope_once_in_force(history, monkeypatch):
    history["국세기본법"] += AMENDMENT_22143
    monkeypatch.setattr(law, "today", lambda: "20270102")
    # 어느 도구인지 밝히지 않으면 시행일부터 막는다
    assert verified_window.recheck(("국세기본법",), VERIFIED, date(2027, 1, 1)) is None
    assert verified_window.recheck(("국세기본법",), VERIFIED, date(2026, 12, 31))
    record = verified_window.recheck(("국세기본법",), VERIFIED, date(2027, 1, 1), "불복")
    assert record["기준일 시행본"] == [{"법령": "국세기본법", "시행일": "2027-01-01"}]
    applied, = record["반영한 개정"]
    assert (applied["공포번호"], applied["시행일"], applied["원문 대조일"]) == ("22143", "2027-01-01", "2026-12-24")
    assert "제47조의4" in applied["개정 조문"] and "제61조" not in applied["개정 조문"]
    assert record["시행 예정 개정"] == [
        {"법령": "국세기본법", "공포번호": "22143", "공포일": "2026-12-22", "시행일": "2027-04-01"},
    ]
    assert "원문 대조를 마친 개정" in record["내용"]


@pytest.mark.parametrize(("scope", "as_of", "answers"), [
    ("불복", "2026-12-31", True), ("불복", "2027-01-01", True), ("불복", "2027-03-31", True),
    ("불복", "2027-04-01", True), ("불복", "2027-06-23", True), ("불복", "2027-12-31", True),
    ("불복", "2028-01-01", False),      # 2028-01-01 시행분은 대조하지 않았다
    ("세무조사", "2026-12-31", True), ("세무조사", "2027-01-01", True), ("세무조사", "2027-03-31", True),
    ("세무조사", "2027-04-01", True),   # 근거로 싣는 제11조 새 원문을 넣었다
    ("세무조사", "2027-06-23", True), ("세무조사", "2028-01-01", False),
])
def test_reviewed_amendment_boundaries_by_tool(history, monkeypatch, scope, as_of, answers):
    history["국세기본법"] += AMENDMENT_22143
    monkeypatch.setattr(law, "today", lambda: "20280102")
    record = verified_window.recheck(("국세기본법",), VERIFIED, date.fromisoformat(as_of), scope)
    assert bool(record) is answers


def test_reviewed_amendment_with_another_promulgation_date_or_unreviewed_law_blocks(history, monkeypatch):
    monkeypatch.setattr(law, "today", lambda: "20270102")
    history["국세기본법"].append({"시행일자": "20270101", "공포일자": "20261223", "공포번호": "22143"})
    assert verified_window.recheck(("국세기본법",), VERIFIED, date(2027, 1, 1), "불복") is None
    del history["국세기본법"][-1]
    history["국세기본법"] += AMENDMENT_22143
    # 같은 번호의 시행령 개정은 대조 기록이 없다
    history["국세기본법 시행령"].append({"시행일자": "20270101", "공포일자": "20261230", "공포번호": "22143"})
    assert verified_window.recheck(("국세기본법", "국세기본법 시행령"), VERIFIED, date(2027, 1, 1), "세무조사") is None
    # 대조하지 않은 다른 개정이 새해에 같이 시행되면 막는다
    del history["국세기본법 시행령"][-1]
    history["국세기본법"].append({"시행일자": "20270101", "공포일자": "20261229", "공포번호": "22200"})
    assert verified_window.recheck(("국세기본법",), VERIFIED, date(2027, 1, 1), "불복") is None


def test_reviewed_amendment_already_inside_a_later_verified_date_is_skipped(history, monkeypatch):
    # 확인 기준일을 개정 시행일 뒤로 옮긴 뒤에는 그 시행분을 다시 따지지 않는다
    history["국세기본법"] += AMENDMENT_22143
    monkeypatch.setattr(law, "today", lambda: "20280105")
    record = verified_window.recheck(("국세기본법",), date(2027, 1, 10), date(2027, 1, 20))
    assert record and "반영한 개정" not in record
    assert verified_window.recheck(("국세기본법",), date(2027, 4, 2), date(2027, 4, 9), "세무조사")
    later = verified_window.recheck(("국세기본법",), date(2027, 1, 10), date(2027, 4, 1), "불복")
    assert [row["시행일"] for row in later["반영한 개정"]] == ["2027-04-01"]
    assert verified_window.recheck(("국세기본법",), date(2028, 1, 2), date(2028, 1, 4))


def test_tools_answer_on_new_year_day_with_reviewed_amendment(history, monkeypatch):
    history["국세기본법"] += AMENDMENT_22143
    args = {"disposition": "고지", "received_on": "2026-12-28", "extra_holidays": []}
    monkeypatch.setattr(law, "today", lambda: "20261231")
    before = _tool("tax_appeal_path", {**args, "as_of": "2026-12-31"})
    monkeypatch.setattr(law, "today", lambda: "20270101")
    after = _tool("tax_appeal_path", {**args, "as_of": "2027-01-01"})
    assert "상태" not in before and "상태" not in after
    assert [row["마지막 날"] for row in after["경로"]] == [row["마지막 날"] for row in before["경로"]]
    assert "반영한 개정" not in before["연혁 재확인"]
    assert after["연혁 재확인"]["반영한 개정"][0]["시행일"] == "2027-01-01"

    audit = _tool("tax_audit_procedure_check", {
        "issues": ["중복조사"], "facts": {"prior_audits": []}, "as_of": "2027-01-01",
    })
    row, = audit["판정"]
    assert row["판정"] == "요건 충족" and row["기준일 시행 원문 확인"]
    law_basis = [item for item in row["근거"] if item["법령"] == "국세기본법"]
    assert law_basis and all(item["시행일"] == "2027-01-01" and "lsiSeq=292967" in item["링크"] for item in law_basis)
    assert audit["연혁 재확인"]["반영한 개정"][0]["공포번호"] == "22143"

    monkeypatch.setattr(law, "today", lambda: "20270401")
    # 제11조(공시송달)는 2027-04-01부터 새 원문을 싣는다 — 20일·40일을 가르는 각 호와 판정은 그대로
    facts = {"audit_end": "2027-03-10", "result_notice": "2027-04-12", "result_stage": "전체", "result_exception": False, "public_service_case": True, "result_deadline_nonbusiness_days": []}
    texts = {}
    for day in ("2027-03-31", "2027-04-20", "2027-06-23"):
        monkeypatch.setattr(law, "today", lambda: "20270701")
        row, = _tool("tax_audit_procedure_check", {"issues": ["결과통지"], "facts": facts, "as_of": day})["판정"]
        basis = {b["조문"]: b for b in row["근거"]}
        texts[day] = basis["제11조"]
        assert ("법률 제22143호 부칙 제2조" in basis) == (day >= "2027-04-01")
        if day != "2027-03-31": assert row["판정"] == "요건 충족" and row["기간(일)"] == 40
    assert "모두 완료된 날" not in texts["2027-03-31"]["원문"] and texts["2027-03-31"]["시행일"] == "2027-01-01"
    assert all("모두 완료된 날" in texts[d]["원문"] for d in ("2027-04-20", "2027-06-23"))
    assert [texts[d]["시행일"] for d in ("2027-04-20", "2027-06-23")] == ["2027-04-01", "2027-06-23"]
    assert [line for line in texts["2027-03-31"]["원문"].splitlines()[1:]] == texts["2027-04-20"]["원문"].splitlines()[1:]
    monkeypatch.setattr(law, "today", lambda: "20270401")
    still = _tool("tax_appeal_path", {**args, "as_of": "2027-04-01"})
    assert still.get("상태") != "판단 불가" and len(still["연혁 재확인"]["반영한 개정"]) == 2


def test_english_result_translates_reviewed_amendment_keys(history, monkeypatch):
    history["국세기본법"] += AMENDMENT_22143
    monkeypatch.setattr(law, "today", lambda: "20270101")
    result = _tool("tax_audit_procedure_check", {
        "issues": ["중복조사"], "facts": {"prior_audits": []}, "as_of": "2027-01-01", "lang": "en",
    })
    applied, = result["edition_history_recheck"]["reviewed_amendments"]
    assert {"promulgation_no", "effective", "amended_articles", "assessment", "text_checked_on"} <= set(applied)
    assert not [key for key in applied if not key.isascii()]
