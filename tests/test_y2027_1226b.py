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
