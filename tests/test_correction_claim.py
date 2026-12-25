import asyncio
import json

import pytest

from korean_tax_mcp.server import mcp


def assess(**facts):
    args = {
        "tax": "종합소득세",
        "filing_deadline": "2021-05-31",
        "filing": "기한 내",
        "reason": "과다 신고",
        "as_of": "2026-05-31",
        **facts,
    }
    response = asyncio.run(mcp.call_tool("correction_claim_deadline", args))
    return json.loads(response.content[0].text)


@pytest.mark.parametrize(("as_of", "expired"), [("2026-06-01", False), ("2026-06-02", True)])
def test_five_year_boundary_and_weekend(as_of, expired):
    result = assess(as_of=as_of)
    assert result["구분"] == "통상"  # 제45조의2제1항 본문
    assert result["달력상 말일"] == "2026-05-31"  # 제45조의2제1항 본문
    assert result["청구 마감일"] == "2026-06-01"  # 제5조제1항제1호
    assert result["기한 경과"] is expired  # 제5조제1항제1호 보정 후 비교


def test_fixed_and_supplied_holidays():
    result = assess(
        filing_deadline="2021-05-05", as_of="2026-05-07",
        additional_holidays=["2026-05-06"],
    )
    assert result["청구 마감일"] == "2026-05-07"  # 제5조제1항제2호, 어린이날 및 입력 공휴일 가정


@pytest.mark.parametrize(("reason", "article"), [
    ("판결 등 확정", "국세기본법 제45조의2 제2항제1호"),
    ("불복 결정 확정", "국세기본법 제45조의2 제2항제1호"),
    ("제3자 귀속 변경", "국세기본법 제45조의2 제2항제2호"),
    ("조세조약 상호합의", "국세기본법 제45조의2 제2항제3호"),
    ("다른 과세기간 연동", "국세기본법 제45조의2 제2항제4호"),
    ("다른 세목 연동", "국세기본법 제45조의2 제2항제4호"),
    ("관청 처분 취소", "국세기본법 시행령 제25조의2 제1호"),
    ("계약 해제·취소", "국세기본법 시행령 제25조의2 제2호"),
    ("계산 불능 사유 소멸", "국세기본법 시행령 제25조의2 제3호"),
    ("시행령상 유사 사유", "국세기본법 시행령 제25조의2 제4호"),
])
def test_later_grounds(reason, article):
    result = assess(reason=reason, event_on="2026-07-30", known_on="2026-07-31", as_of="2026-11-02")
    assert result["구분"] == "후발적"  # 제45조의2제2항 각 호 및 시행령 제25조의2
    assert result["근거"][-1]["조문"] == article  # 위 매개변수의 대응 항·호
    assert result["근거"][-1]["원문"]  # 같은 항·호의 원문 제공
    assert result["달력상 말일"] == "2026-10-31"  # 제45조의2제2항, 제4조 및 민법 제160조
    assert result["청구 마감일"] == "2026-11-02"  # 제5조제1항제1호
    assert result["기한 경과"] is False  # 제2항 기간은 제1항 5년에도 불구하고 적용


def test_late_filer():
    result = assess(filing="기한후", reason="결손금·환급 과소")
    assert result["근거"][-1]["조문"].endswith("제1항제2호")  # 제45조의2제1항제2호
    assert result["달력상 말일"] == "2026-05-31"  # 제1항은 기한후신고일 대신 법정신고기한 기준
    assert any("제45조의3제1항" in message for message in result["확인 필요"])  # 같은 항의 제출 요건


def test_late_filer_without_determination():
    result = assess(filing="기한후", reason="판결 등 확정", known_on="2026-05-01", tax_determined=False)
    assert result["청구 마감일"] is None  # 제45조의2제2항 본문의 청구인 요건


def test_decreed_event_must_follow_filing_deadline():
    result = assess(reason="계약 해제·취소", event_on="2021-05-31", known_on="2021-06-01")
    assert result["청구 마감일"] is None  # 제45조의2제2항제5호의 사유 발생일 요건


@pytest.mark.parametrize(("filing_deadline", "expected"), [
    ("2011-12-29", "2014-12-29"), ("2012-01-02", "2017-01-02"),
])
def test_transition_to_five_years(filing_deadline, expected):
    result = assess(filing_deadline=filing_deadline, as_of="2015-01-01")
    assert result["달력상 말일"] == expected  # 법률 제12848호 부칙 제7조


@pytest.mark.parametrize(("known_on", "expected"), [
    ("2015-10-15", "2015-12-15"), ("2015-11-15", "2016-02-15"),
])
def test_transition_to_three_months(known_on, expected):
    result = assess(
        filing_deadline="2014-05-31", as_of="2016-01-01",
        reason="판결 등 확정", known_on=known_on,
    )
    assert result["달력상 말일"] == expected  # 법률 제13552호 부칙 제2조


def test_increased_assessment_cap():
    result = assess(increased_assessment=True, known_on="2026-05-01")
    assert result["달력상 말일"] == "2026-05-31"  # 제45조의2제1항 단서의 5년 상한
    assert result["청구 마감일"] == "2026-06-01"  # 제5조제1항제1호


def test_later_ground_uses_event_date_for_addendum():
    result = assess(reason="다른 세목 연동", event_on="2022-12-31", known_on="2023-01-02")
    assert result["청구 마감일"] is None  # 법률 제19189호 부칙 제5조제2항


def test_local_tax_article_only():
    result = assess(tax="지방소득세")
    assert result["세목"] == "지방소득세" and result["근거"] == [{"조문": "지방세기본법 제50조"}] and "청구 마감일" not in result


def test_credit_addendum():
    result = assess(
        filing_deadline="2018-05-31", as_of="2025-12-31",
        reason="부칙 제6조제3항 이월세액공제 과소",
    )
    assert result["청구 마감일"] == "2025-12-31"  # 법률 제20611호 부칙 제6조제3항
    assert result["기한 경과"] is False  # 같은 항 한시기한 당일


@pytest.mark.parametrize(("as_of", "expected"), [
    ("2024-12-31", "2025-01-30"), ("2025-01-01", "2025-02-01"),
])
def test_increase_transition_from_ninety_days(as_of, expected):
    result = assess(increased_assessment=True, known_on="2024-11-01", as_of=as_of)
    assert result["달력상 말일"] == expected  # 법률 제20611호 부칙 제6조제1항
