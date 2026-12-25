"""국가법령정보센터 원문과 대조하는 세무조사 절차의 오프라인 판정."""

import asyncio
import json
from datetime import date, timedelta

import pytest

from korean_tax_mcp.server import mcp
from korean_tax_mcp.tax_audit_procedure import AuditFacts, check

AS_OF = date(2026, 12, 3)
PERIOD = {"tax": "법인세", "start": "2023-01-01", "end": "2023-12-31"}
RESULT_FACTS = {
    "audit_end": "2026-11-02", "result_stage": "전체", "result_exception": False,
    "public_service_case": False, "result_deadline_nonbusiness_days": [],
}


def evaluate(issue, facts, day=AS_OF):
    return check([issue], AuditFacts.model_validate(facts), day)["판정"][0]


@pytest.mark.parametrize(("issue", "facts", "changed"), [
    ("중복조사", {
        "audit_periods": [PERIOD],
        "prior_audits": [dict(PERIOD, exception="주문 범위 내 재조사 결정")],
    }, {"prior_audits": [dict(PERIOD, exception="없음")]}),
    ("사전통지", {
        "audit_start": "2026-12-03", "advance_notice": "2026-11-13",
        "ordered_reaudit": False, "advance_notice_document": True,
    }, {"advance_notice": "2026-11-14"}),
    ("연기", {
        "advance_notice": "2026-11-12", "delay_reason": "현저한 사업 손실 또는 부도·도산 우려",
        "audit_difficult": True, "delay_document": True,
    }, {"delay_reason": "없음"}),
    ("기간연장", {
        "max_revenue_or_transfer_value": 9_999_999_999, "initial_days": 20,
        "minimum_duration": True, "duration_limit_exception": False,
        "extension_number": 2, "extension_days": 20, "extension_approver": "관할 상급",
        "extension_reason": "명백한 조사 기피", "extension_written_notice": True,
    }, {"extension_approver": "관할"}),
    ("범위확대", {
        "expansion_during_audit": True, "expansion_reason": "다른 기간·세목·항목의 구체적 탈루 증거",
        "expansion_investigation_needed": True, "expansion_written_notice": True,
    }, {"expansion_written_notice": False}),
    ("결과통지", dict(RESULT_FACTS, result_notice="2026-11-23"), {"result_notice": "2026-11-24"}),
])
def test_each_issue_has_three_outcomes(issue, facts, changed):
    positive = evaluate(issue, facts)
    assert positive["판정"] == "요건 충족"
    assert positive["기준일 시행 원문 확인"]
    assert all(row["원문"] and row["기준일 시행 중"] for row in positive["근거"])
    assert evaluate(issue, facts | changed)["판정"] == "요건 불충족"
    unknown = evaluate(issue, {})
    assert unknown["판정"] == "판단 불가"
    assert unknown["추가 필요 사실"]


def test_notice_uses_2024_text_and_transition_by_notice_date():
    facts = {
        "audit_start": "2025-01-13", "advance_notice": "2024-12-29",
        "ordered_reaudit": False, "advance_notice_document": True,
    }
    old = evaluate("사전통지", facts, date(2024, 12, 31))
    assert old["판정"] == "요건 충족"
    assert old["법정 통지 간격(일)"] == 15
    assert "조사를 시작하기 15일 전에" in old["근거"][0]["원문"]
    transition = evaluate("사전통지", facts, date(2025, 1, 13))
    assert transition["법정 통지 간격(일)"] == 15
    assert any(not row["기준일 시행 중"] and "15일" in row["원문"] for row in transition["근거"])
    new = evaluate("사전통지", facts | {"advance_notice": "2025-01-02"}, date(2025, 1, 13))
    assert new["법정 통지 간격(일)"] == 20
    assert new["판정"] == "요건 불충족"


def test_reaudit_notice_and_omitted_advance_notice():
    facts = {"audit_start": "2026-12-03", "advance_notice": "2026-11-26", "advance_notice_document": True}
    assert evaluate("사전통지", facts)["판정"] == "판단 불가"
    assert evaluate("사전통지", facts | {"ordered_reaudit": True})["법정 통지 간격(일)"] == 7
    omitted = {"advance_notice": "없음", "omission_necessary": True, "opening_notice": False}
    assert evaluate("사전통지", omitted)["판정"] == "판단 불가"
    assert evaluate("사전통지", omitted | {"opening_notice_exception": True})["판정"] == "요건 충족"
    assert evaluate("사전통지", omitted | {"opening_notice_exception": False})["판정"] == "요건 불충족"


def test_prior_tax_period_overlap_and_committee_resolution():
    prior = dict(PERIOD, exception="명백한 조세범칙 자료")
    facts = {"audit_periods": [PERIOD], "prior_audits": [prior]}
    assert evaluate("중복조사", facts)["판정"] == "판단 불가"
    assert evaluate("중복조사", facts | {"prior_audits": [prior | {"start": "2022-01-01"}]})["판정"] == "판단 불가"
    assert evaluate("중복조사", facts | {"prior_audits": [prior | {"no_offense_resolution": True}]})["판정"] == "요건 불충족"
    assert evaluate("중복조사", facts | {"prior_audits": [prior | {"tax": "부가가치세"}]})["판정"] == "요건 충족"


def test_postponement_amendment_and_unverified_date():
    facts = {"advance_notice": "2026-07-24", "delay_reason": "천재지변", "audit_difficult": True, "delay_document": True}
    assert evaluate("연기", facts, date(2026, 8, 10))["판정"] == "요건 충족"
    assert evaluate("연기", facts, date(2026, 8, 11))["판정"] == "판단 불가"
    outside = evaluate("연기", facts, date(2026, 6, 30))
    assert outside["판정"] == "판단 불가"
    assert outside["사유"] == "원문 확인 필요"
    assert outside["기준일 시행 원문 확인"] is False


def test_initial_duration_threshold_and_exception():
    facts = {
        "max_revenue_or_transfer_value": 9_999_999_999, "initial_days": 21,
        "minimum_duration": True, "duration_limit_exception": False, "extension_number": 0,
    }
    assert evaluate("기간연장", facts)["판정"] == "요건 불충족"
    assert evaluate("기간연장", facts | {"duration_limit_exception": True})["판정"] == "요건 충족"
    assert evaluate("기간연장", facts | {"max_revenue_or_transfer_value": 10_000_000_000})["판정"] == "요건 충족"


def test_result_remainder_public_service_and_holiday():
    facts = RESULT_FACTS | {
        "audit_end": "2026-08-21", "result_stage": "나머지", "partial_grounds": True,
        "taxpayer_consented": True, "partial_reason_end": "2026-08-30",
        "public_service_case": True, "result_notice": "2026-10-12",
        "result_deadline_nonbusiness_days": ["2026-10-09"],
    }
    result = evaluate("결과통지", facts)
    assert result["판정"] == "요건 충족"
    assert result["기간(일)"] == 40
    assert result["기산 사건일"] == "2026-08-30"
    # 한글날(2026-10-09)은 공휴일표에 있어 입력하지 않아도 넘긴다
    assert evaluate("결과통지", facts | {"result_deadline_nonbusiness_days": []})["판정"] == "요건 충족"
    assert evaluate("결과통지", facts | {"result_deadline_nonbusiness_days": None})["판정"] == "요건 충족"
    # 기한(10-12) 뒤 통지 — 임시공휴일 등 추가 휴일을 확인하지 않았으면 단정하지 않는다
    late = facts | {"result_notice": "2026-10-13"}
    assert evaluate("결과통지", late | {"result_deadline_nonbusiness_days": None})["판정"] == "판단 불가"
    assert evaluate("결과통지", late | {"result_deadline_nonbusiness_days": []})["판정"] == "요건 불충족"


def test_registered_tool_accepts_multiple_issues():
    async def call():
        return await mcp.call_tool("tax_audit_procedure_check", {
            "issues": ["중복조사", "사전통지"],
            "facts": {"prior_audits": []},
            "as_of": AS_OF.isoformat(),
        })

    result = asyncio.run(call())
    assert not result.is_error
    assert [row["판정"] for row in json.loads(result.content[0].text)["판정"]] == ["요건 충족", "판단 불가"]


def audit_on(day):
    response = asyncio.run(mcp.call_tool("tax_audit_procedure_check", {
        "issues": ["중복조사"], "facts": {"prior_audits": []}, "as_of": day,
    }))
    assert not response.is_error
    return json.loads(response.content[0].text)


@pytest.mark.parametrize("day", ["2026-12-02", "2026-12-03", "2026-12-04", "2026-12-21"])
def test_verified_audit_editions(day):
    result = audit_on(day)
    row, = result["판정"]
    assert result["확인 기준일"] >= "2026-12-21"
    assert row["판정"] == "요건 충족"
    assert row["기준일 시행 원문 확인"]
    assert [(entry["법령"], entry["시행일"]) for entry in row["근거"]] == [
        ("국세기본법", "2026-10-02"), ("국세기본법 시행령", "2026-07-01"),
    ]


def test_audit_after_verification_explains_how_to_check():
    verified = audit_on("2026-12-21")["확인 기준일"]
    day = (date.fromisoformat(verified) + timedelta(days=1)).isoformat()
    result = audit_on(day)
    row, = result["판정"]
    assert result["확인 기준일"] == verified
    assert row["판정"] == "판단 불가"
    assert not row["기준일 시행 원문 확인"] and not row["근거"]
    assert "확인 기준일 이후" in row["사유"]
    assert all(word in result["다시 조회"] for word in (day, "국세기본법", "시행령", "부칙"))
