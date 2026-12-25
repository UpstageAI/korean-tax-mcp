"""고정사업장 안내 — 세분화 방지 두 호, 연락사무소 시정명령."""
from korean_tax_mcp import permanent_establishment as pe

BASE = dict(fixed_place=True, specific_activities=["판매 목적 아닌 저장·보관"], preparatory_or_auxiliary=True, agent_contract_authority=False, agent_principal_role=False)


def _place(r):
    return [x for x in r["판정"] if x["항목"] == "고정된 장소"][0]


def test_one_limb_unknown_is_not_excluded():
    r = pe.guide(2024, **BASE, related_pe_complementary=False)
    assert _place(r)["판정"] == "확인 필요" and "제2호" in _place(r)["사유"] and "제1호" not in _place(r)["사유"]
    assert r["결론"].startswith("확인 필요")
    r = pe.guide(2024, **BASE, combined_not_preparatory=False)
    assert _place(r)["판정"] == "확인 필요" and "제1호" in _place(r)["사유"]
    r = pe.guide(2024, **BASE)
    assert _place(r)["판정"] == "확인 필요" and r["결론"].startswith("확인 필요")


def test_both_limbs_answered():
    r = pe.guide(2024, **BASE, related_pe_complementary=False, combined_not_preparatory=False)
    assert _place(r)["판정"] == "해당 없음" and r["결론"].startswith("국내법상 국내사업장 없음")
    r = pe.guide(2024, **BASE, related_pe_complementary=True)
    assert _place(r)["판정"] == "국내사업장 있음"
    r = pe.guide(2024, **BASE, related_pe_complementary=False, combined_not_preparatory=True)
    assert _place(r)["판정"] == "국내사업장 있음"


def test_2018_has_no_fragmentation_rule():
    r = pe.guide(2018, **BASE)
    assert _place(r)["판정"] == "해당 없음"


def test_liaison_office_correction_order_from_2025_materials():
    # 부칙 제12조: 2026.1.1. 이후 내지 않거나 거짓으로 내는 경우부터 — 2025년분 자료의 기한이 2026.2.10.
    for y in (2025, 2026):
        assert "30일" in pe.guide(y)["요소"]["연락사무소"] and "2025년분" in pe.guide(y)["요소"]["연락사무소"]
    assert "30일" not in pe.guide(2024)["요소"]["연락사무소"]
    assert any("시정명령" in x for x in pe.guide()["연도별로 달라지는 것"])


def test_second_limb_yes_first_unknown():
    r = pe.guide(2024, **BASE, combined_not_preparatory=True)
    assert _place(r)["판정"] == "국내사업장 있음" and "제2호" in _place(r)["사유"]


def test_nonresident_side():
    r = pe.guide(2024, taxpayer="비거주자", **BASE, related_pe_complementary=False)
    assert _place(r)["판정"] == "확인 필요" and "소득세법 제120조" in _place(r)["근거"]
    r = pe.guide(2024, taxpayer="비거주자", **BASE, related_pe_complementary=False, combined_not_preparatory=False)
    assert _place(r)["판정"] == "해당 없음"
