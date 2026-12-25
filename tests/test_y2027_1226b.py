"""2027.1.1. 시행 조세특례제한법 개정(법률 제22152호) — 외국인근로자 단일세율 21%, 성실신고 확인비용 세액공제 추징 사유."""
from korean_tax_mcp import business_income as B
from korean_tax_mcp import sme_incentives as S
from korean_tax_mcp import wage_income as W


def test_foreign_flat_rate_2027_note():
    r = W.guide(year=2027)
    assert "error" in r and "100분의 21" in r["2027.1.1. 시행 개정"] and "부칙 제1조·제43조" in r["2027.1.1. 시행 개정"]
    assert "2027.1.1. 시행 개정" not in W.guide(year=2015)
    emp = {"외국인": True, "최초근로일": "2025-03-01"}
    r = W._foreign(emp, 2026, False, [])
    assert r["세율"] == "19%" and "100분의 21" in r["2027.1.1. 시행 개정"]
    assert "2027.1.1. 시행 개정" not in W._foreign(emp, 2025, False, [])


def test_compliance_cost_credit_recapture_2027():
    assert "부칙 제31조" in str(B.guide(year=2026))


def test_calc_next_step_says_calc_tool_stops_for_2027():
    r = S.guide(founded_on="20270102", region="수도권과밀억제권역", youth=True, industry="제조업")
    assert any("계산하지 않음" in x["용도"] for x in r["계산 다음 단계"])
    r = S.guide(founded_on="20261231", region="수도권 밖", industry="제조업")
    assert not any("계산하지 않음" in x["용도"] for x in r["계산 다음 단계"])


def test_withholding_recheck_fixes():
    from korean_tax_mcp import interest_withholding as I
    from korean_tax_mcp import royalty_withholding as R
    ind = str(I.guide(payment_date="2026-03-31", payment_kind="차입금 이자", recipient_type="개인"))
    assert "제16조제1항에서 규정하는 이자(같은 항 제7호의 소득은 제외)" in ind and "그 밖의 대금의 이자 및 신탁의 이익" not in ind
    corp = str(I.guide(payment_date="2026-03-31", payment_kind="차입금 이자", recipient_type="법인"))
    assert "그 밖의 대금의 이자 및 신탁의 이익" in corp
    assert any("제8호가목" in x for x in R.DECISION_TREE)
    old, new = R.substance_article(I._dt.date(2020, 12, 31)), R.substance_article(I._dt.date(2021, 1, 1))
    assert "제2조의2" in old and new == "국제조세조정에 관한 법률 제3조"
    assert "제2조의2" in str(I.guide(payment_date="2019-06-30", payment_kind="차입금 이자", recipient_type="법인", recipient_country="미국"))


def test_review_followups_1226():
    r = W._foreign({"외국인": True}, 2026, False, [])
    assert r["판정"] == "확인 필요" and "100분의 21" in r["2027.1.1. 시행 개정"]
    assert "2027.1.1. 시행 개정" not in W._foreign({"외국인": True}, 2025, False, [])
    assert "100분의 21" in str(W.guide(year=2026, employee={"외국인": True, "최초근로일": "2025-03-01"}))
    r = S.guide(founded_on="20250301", region="수도권과밀억제권역", industry="제조업", venture_confirmed_on="20270201")
    assert any("계산하지 않음" in x["용도"] for x in r["계산 다음 단계"])
    r = S.guide(founded_on="20250301", region="수도권과밀억제권역", industry="제조업", venture_confirmed_on="20261231")
    assert not any("계산하지 않음" in x["용도"] for x in r["계산 다음 단계"])
    from korean_tax_mcp import interest_withholding as I
    assert "직장공제회 초과반환금(제9호 단서)" in str(I.guide(payment_date="2026-03-31", payment_kind="차입금 이자"))
    assert "제2항을 호로 나누며" in str(B.guide(year=2026)) and "제2항제2호 신설" not in str(B.guide(year=2026))
