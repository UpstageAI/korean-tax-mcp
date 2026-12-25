"""0.53.0 검토 참고 반영 — 상속주택·제155조제18항·제19항, 퇴직소득공제 제48조제2항, 취득세 무상취득 가족 범위 연혁."""
from korean_tax_mcp import acquisition_surcharge as A
from korean_tax_mcp import one_house_exemption as H
from korean_tax_mcp import retirement_income as R


def test_inherited_house_gifted_right_excluded():
    r = H.guide(transfer_date="2026-12-01", acquisition_date="2024-05-01", special="상속주택", special_date="2023-01-01")
    row = [x for x in r["판정"] if x["항목"] == "상속주택 특례"][0]
    assert "증여받은 조합원입주권·분양권" in row["사유"]


def test_also_check_has_para_18_and_19():
    items = {x["항목"]: x for x in H.ALSO_CHECK}
    assert "한국자산관리공사" in items["처분기한 안에 양도하지 못한 사유"]["내용"]
    row = items["상속주택을 협의분할 등기하지 않은 경우"]
    assert "2개월 이내" in row["내용"] and "제155조제19항" in row["근거"]


def test_2017_table_names_hwaseong_ri():
    assert "금곡리" in H.AREA_TABLE and "청계리" in H.AREA_TABLE


def test_retirement_deduction_para_2_and_public_pension_years():
    text = str(R.guide(retirement_date="2026-06-30"))
    assert "그 퇴직소득금액을 공제액으로 함(제48조제2항)" in text and "총납입월수 ÷ 12" in text


def _gift(d, **kw):
    return A.guide(acquisition_date=d, case="주택 무상취득", adjusted_area=True, official_price=500_000_000, **kw)


def test_gift_family_scope_by_date():
    old, new = str(_gift("2025-12-31", donor_one_home_family=True)), str(_gift("2026-01-01", donor_one_home_family=True))
    assert "배우자 또는 직계존비속" in old and "부칙 제1조·제6조" in old
    assert "사실혼 배우자는 아님" in new and "부칙 제1조·제6조" not in new
    old, new = str(_gift("2025-12-31")), str(_gift("2026-01-01"))
    assert "그 배우자 또는 직계존비속이 받는 것인지" in old and "배우자(사실혼 제외)" not in old
    assert "배우자(사실혼 제외)" in new
