"""foreign_gift_requirements_guide — 증여일별 조문(제35조·구 제21조), 요건·면제, 다른 경로, 계산 MCP 인자(기계 대조)."""
import asyncio

import pytest

from korean_tax_mcp import foreign_gift_requirements as F
from korean_tax_mcp.server import mcp

# 계산 MCP foreign_gift_tax·nonresident_inheritance_gift 서명(이름·형)을 옮긴 표
FG_TYPES = {"gift_date": str, "gift_value": int, "relation": str, "exempt": bool, "recipient_minor": bool, "generation_skip": bool,
            "prior_gifts_same_donor": int, "prior_gift_tax_paid": int, "prior_tax_base_same_donor": int, "prior_deduction_same_donor": int,
            "assumed_debt": int, "appraisal_fee": int, "foreign_tax_paid": int, "foreign_tax_base": int, "filed": bool}
NRG_KEYS = {"kind", "event_date", "value", "relation", "recipient_minor", "generation_skip", "prior_gifts_same_donor", "assumed_debt",
            "prior_gift_tax_paid", "prior_tax_base_same_donor", "appraisal_fee", "other_credits", "filed"}
BASE = dict(donor_resident=True, recipient_resident=False, property_abroad=True, effective_on_death=False)


def _row(r, head):
    return next(x for x in r["판정"] if x["항목"].startswith(head))


@pytest.mark.parametrize("day,article,verified", [
    ("2017-01-01", "구 국제조세조정에 관한 법률 제21조", False),
    ("2019-12-31", "구 국제조세조정에 관한 법률 제21조", False),
    ("2020-06-01", "구 국제조세조정에 관한 법률 제21조", True),
    ("2021-01-01", "국제조세조정에 관한 법률 제35조", True),
    ("2023-01-01", "국제조세조정에 관한 법률 제35조", True),
    ("2027-12-31", "국제조세조정에 관한 법률 제35조", True),
])
def test_article_by_gift_date(day, article, verified):
    r = F.guide(day, **BASE, related_party=True)
    assert _row(r, "적용 조문")["근거"] == article
    assert r["결론"].startswith("증여자에게 증여세 납부의무 있음")
    assert ("제2항" in r["결론"]) == day.startswith(("2021", "2023", "2027"))
    assert any("추정" in c for c in r["확인 필요"]) is not verified
    # 계산 MCP는 2023년 증여분부터 — 그 전에는 인자를 넘기지 않음
    assert ("계산 다음 단계" in r) == (day >= "2023-01-01")


def test_out_of_range_dates():
    assert F.guide("2016-12-31")["error"] == "입력 확인 필요"
    assert F.guide("2028-01-01")["error"] == "입력 확인 필요"
    assert F.guide("2025-13-01")["error"] == "입력 확인 필요"
    assert "relation" in F.guide("2025-06-01", relation="자녀")["문제"][0]


def test_exemption_both_conditions():
    r = F.guide("2025-06-01", **BASE, related_party=False, foreign_gift_tax_imposed=True)
    assert r["결론"].startswith("납세의무 면제") and "계산 다음 단계" not in r
    for rp, imposed in ((True, True), (False, False), (True, False)):
        r = F.guide("2025-06-01", **BASE, related_party=rp, foreign_gift_tax_imposed=imposed)
        assert "면제 요건 미충족" in r["결론"] and r["계산 다음 단계"]["인자"]["exempt"] is False
    r = F.guide("2025-06-01", **BASE, related_party=False)            # 하나만 알면 면제 여부를 단정하지 않음
    assert "면제(" in r["결론"] and "exempt" not in r["계산 다음 단계"]["인자"]
    assert any("exempt=false" in c for c in r["확인 필요"])
    old = F.guide("2020-06-01", **BASE, related_party=False, foreign_gift_tax_imposed=True)
    assert "제1항 단서" in old["결론"]


def test_routes_to_other_laws():
    r = F.guide("2025-06-01", donor_resident=True, recipient_resident=True, property_abroad=True)
    assert "제4조의2제1항제1호" in r["결론"] and r["계산 다음 단계"]["도구"] == "계산 MCP gift_tax"
    r = F.guide("2025-06-01", donor_resident=True, recipient_resident=False, property_abroad=False, relation="직계비속", gift_value=10)
    assert "제4조의2제1항제2호" in r["결론"]
    a = r["계산 다음 단계"]["인자"]
    assert r["계산 다음 단계"]["도구"] == "계산 MCP nonresident_inheritance_gift" and set(a) <= NRG_KEYS
    assert a == {"kind": "증여", "event_date": "2025-06-01", "relation": "직계비속", "value": 10}
    assert F.guide("2025-06-01", donor_resident=False, recipient_resident=False, property_abroad=True)["결론"].startswith("이 특례 대상 아님 — 증여자가 비거주자")
    assert "사인증여" in F.guide("2025-06-01", donor_resident=True, recipient_resident=False, property_abroad=True, effective_on_death=True)["결론"]


@pytest.mark.parametrize("resident,abroad", [(True, True), (False, False), (False, True)])
def test_death_effective_gift_is_inheritance_first(resident, abroad):
    # 사인증여는 상속(상증법 제2조제1호나목) — 수증자 거주 여부·재산 소재지와 상관없이 증여세 경로·인자를 내지 않음
    r = F.guide("2025-06-01", donor_resident=True, recipient_resident=resident, property_abroad=abroad, effective_on_death=True)
    assert r["결론"].startswith("이 특례 대상 아님 — 사인증여") and "상속세" in r["결론"] and "계산 다음 단계" not in r


def test_gift_routes_note_edition_and_death_gift():
    r = F.guide("2018-06-01", donor_resident=True, recipient_resident=True, property_abroad=True)
    assert any("제4조의2는 2026.12.24. 시행본" in c and "as_of='20180601'" in c for c in r["확인 필요"])
    assert any("사인증여" in c and "상속세" in c for c in r["확인 필요"])


def test_article_boundary_2020_12_31():
    assert _row(F.guide("2020-12-31", **BASE, related_party=True), "적용 조문")["근거"].startswith("구 ")
    assert _row(F.guide("2021-01-01", **BASE, related_party=True), "적용 조문")["근거"].startswith("국제조세조정")


def test_missing_facts_are_not_concluded():
    r = F.guide("2025-06-01", donor_resident=True)
    assert r["결론"].startswith("확인 필요") and "계산 다음 단계" not in r
    assert sum("확인 필요" == x["판정"] for x in r["판정"]) >= 3


def test_calc_args_names_and_types():
    r = F.guide("2025-06-01", **BASE, related_party=True, foreign_gift_tax_imposed=True, relation="직계비속", recipient_minor=False,
                generation_skip=True, gift_value=300_000_000, foreign_tax_paid=1_000_000, foreign_tax_base=200_000_000)
    n = r["계산 다음 단계"]
    assert n["도구"] == "계산 MCP foreign_gift_tax" and set(n["인자"]) <= set(FG_TYPES)
    assert all(type(v) is FG_TYPES[k] for k, v in n["인자"].items()), n["인자"]
    assert n["인자"]["exempt"] is False and n["채울 인자"] == [] and n["기본값으로 계산되는 칸"] == []
    r = F.guide("2025-06-01", **BASE, related_party=True, foreign_gift_tax_imposed=True, foreign_tax_paid=1)
    assert any(f.startswith("gift_value") for f in r["계산 다음 단계"]["채울 인자"]) and any(f.startswith("foreign_tax_base") for f in r["계산 다음 단계"]["채울 인자"])
    r = F.guide("2025-06-01", **BASE, related_party=True, foreign_gift_tax_imposed=True)
    assert any(f.startswith("foreign_tax_paid") for f in r["계산 다음 단계"]["채울 인자"])


def test_overview_and_registration():
    r = F.guide()
    assert {"요건", "다른 경로", "부칙별 적용 시점", "다음 단계", "한계", "확인 시행본"} <= set(r)
    t = {t.name: t for t in asyncio.run(mcp.list_tools())}["foreign_gift_requirements_guide"]
    assert "언제" in t.description and len(" ".join(t.description.split())) < 900
    assert set(t.input_schema["properties"]) - {"lang"} == {
        "gift_date", "donor_resident", "recipient_resident", "property_abroad", "effective_on_death", "related_party", "foreign_gift_tax_imposed",
        "relation", "recipient_minor", "generation_skip", "gift_value", "foreign_tax_paid", "foreign_tax_base"}
