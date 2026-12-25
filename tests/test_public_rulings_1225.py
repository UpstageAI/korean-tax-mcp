"""도구를 만들 때 쓰지 않은 공개 회신·판례 사례로 판정을 다시 대조한 시험(2026-12-25). 정답은 각 회신의 결론이고, 외부 호출 없음."""
import pytest

from korean_tax_mcp import dividend_income as DV
from korean_tax_mcp import nominee_trust as NT
from korean_tax_mcp import one_house_exemption as OH
from korean_tax_mcp import vat_exempt_zero_rate as VZ
from korean_tax_mcp import wage_income as WG


def J(r):
    assert "error" not in r, r
    return {p["항목"]: p for p in r["판정"]}


# ── 1세대 1주택: 기간 계산 ──
@pytest.mark.parametrize(("acquired", "sold", "ok"), [
    ("2023-05-10", "2025-05-08", False), ("2023-05-10", "2025-05-09", True),      # 사전-2020-법령해석재산-0604: 초일 산입
    ("2020-02-29", "2022-02-27", False), ("2020-02-29", "2022-02-28", True),      # 해당일이 없으면 그 달 말일
])
def test_holding_period_counts_the_acquisition_day(acquired, sold, ok):
    assert (J(OH.guide(sold, acquisition_date=acquired))["보유기간 2년"]["판정"] == "충족") is ok


def test_residence_period_counts_the_move_in_day():
    # 서면인터넷방문상담4팀-82의 날짜: 2001.11.9. 전입, 2003.11.8. 전출 → 2년
    def live(end):
        return OH._residence([(OH.D(2001, 11, 9), end)], None, OH.D(2017, 8, 3), "")["판정"]
    assert live(OH.D(2003, 11, 8)) == "충족" and live(OH.D(2003, 11, 7)) == "미충족"


def test_split_residence_near_the_boundary_is_not_decided():
    d = OH.D
    # 365일 + 364일: 전입일을 넣으면 731일, 빼면 729일
    assert OH._residence([(d(2018, 1, 1), d(2019, 1, 1)), (d(2020, 1, 1), d(2020, 12, 30))], None, d(2024, 1, 1), "")["판정"] == "확인 필요"
    assert OH._residence([(d(2018, 1, 1), d(2019, 1, 1)), (d(2020, 1, 1), d(2020, 12, 1))], None, d(2024, 1, 1), "")["판정"] == "미충족"
    assert OH._residence([(d(2018, 1, 1), d(2019, 1, 1)), (d(2020, 1, 1), d(2021, 1, 2))], None, d(2024, 1, 1), "")["판정"] == "충족"


@pytest.mark.parametrize(("new", "ok"), [("2015-12-30", False), ("2015-12-31", True)])
def test_one_year_before_the_new_house_excludes_the_first_day(new, ok):
    # 기준-2017-법령해석재산-0273: 2014.12.30. 취득이면 2015.12.31.부터
    r = J(OH.guide("2017-01-10", acquisition_date="2014-12-30", new_house_acquisition_date=new))
    assert (r["일시적 2주택 — 종전 주택 취득 후 1년"]["판정"] == "충족") is ok


@pytest.mark.parametrize(("new", "sold", "ok"), [
    ("2021-06-16", "2024-06-17", True), ("2021-06-16", "2024-06-18", False),      # 말일 2024.6.16. 일요일
    ("2021-06-18", "2024-06-18", True), ("2021-06-18", "2024-06-19", False),      # 말일이 평일
    ("2023-02-14", "2026-02-19", True), ("2023-02-14", "2026-02-20", False),      # 말일 토요일 + 설 연휴(2.16.~18.)
])
def test_disposal_deadline_moves_past_a_holiday(new, sold, ok):
    # 사전-2021-법령해석재산-1190, 서울고등법원 2009누15717
    r = J(OH.guide(sold, acquisition_date="2015-01-01", new_house_acquisition_date=new))["일시적 2주택 — 처분기한"]
    assert (r["판정"] == "충족") is ok
    if ok and sold != "2024-06-18": assert "제161조" in r["사유"]


@pytest.mark.parametrize(("sold", "verdict"), [("2021-08-16", "충족"), ("2021-08-17", "충족"), ("2021-08-18", "미충족"), ("2021-08-30", "미충족")])
def test_a_table_year_follows_the_substitute_holiday(sold, verdict):
    # 말일 2021.8.15.은 일요일·광복절, 8.16.은 대체공휴일 — 공휴일표(2016~2027)로 8.17.까지
    r = J(OH.guide(sold, acquisition_date="2010-01-01", new_house_acquisition_date="2018-08-15", both_adjusted_at_new_acquisition=False))
    assert r["일시적 2주택 — 처분기한"]["판정"] == verdict


@pytest.mark.parametrize(("sold", "verdict"), [("2029-02-12", "충족"), ("2029-02-13", "확인 필요"), ("2029-02-19", "확인 필요"), ("2029-02-28", "미충족")])
def test_a_year_without_a_holiday_table_is_not_decided_near_a_holiday(sold, verdict):
    # 말일 2029.2.12.(월)은 표 밖의 해 — 설 연휴였는지 알 수 없어 그 뒤 7일은 정하지 않는다
    r = J(OH.guide(sold, acquisition_date="2010-01-01", new_house_acquisition_date="2026-02-12", both_adjusted_at_new_acquisition=False))
    assert r["일시적 2주택 — 처분기한"]["판정"] == verdict


def test_move_in_row_does_not_carry_the_disposal_deadline_note():
    # 처분기한 말일 2021.6.27.은 일요일, 양도 6.28.
    base = dict(acquisition_date="2015-01-01", new_house_acquisition_date="2020-06-27", both_adjusted_at_new_acquisition=True)
    r = J(OH.guide("2021-06-28", **base))
    assert "제161조" in r["일시적 2주택 — 처분기한"]["사유"]
    move = r["일시적 2주택 — 신규 주택 전입"]["사유"]
    assert "제161조" not in move and "existing_tenant_lease_end" in move
    assert "제161조" not in J(OH.guide("2021-06-28", moved_in_date="2021-06-01", **base))["일시적 2주택 — 신규 주택 전입"]["사유"]
    # 임대차 종료일로 늘어난 기한이 휴일이면 두 사유를 모두 적는다(사전-2021-법령해석재산-1190의 구조). 2021.10.9.는 토요일·한글날
    r = J(OH.guide("2021-10-11", moved_in_date="2021-10-11", existing_tenant_lease_end="2021-10-09", **base))["일시적 2주택 — 신규 주택 전입"]
    assert r["판정"] == "충족" and "임대차 종료일" in r["사유"] and "제161조" in r["사유"]


# ── 배당: 자본준비금 감액 ──
def premium(day, **facts):
    return DV.guide(day, "이익배당", {"reserve_reduction": "주식발행초과금", **facts})


@pytest.mark.parametrize(("day", "facts", "verdict"), [
    ("2025-12-31", {"shareholder": "비상장법인 주주", "reserve_dividend": 100, "stock_book_value": 10}, "해당 없음"),   # 금융세제과-549
    ("2026-01-01", {"shareholder": "상장법인 대주주", "reserve_dividend": 100, "stock_book_value": 10}, "일부 해당"),   # 사전-2026-법규소득-0804
    ("2026-01-01", {"shareholder": "비상장법인 주주", "reserve_dividend": 10, "stock_book_value": 10}, "해당 없음"),
    ("2026-01-01", {"shareholder": "상장법인 소액주주", "reserve_dividend": 100, "stock_book_value": 10}, "해당 없음"),
    ("2026-01-01", {"reserve_dividend": 100, "stock_book_value": 10}, "확인 필요"),
    ("2026-01-01", {"shareholder": "상장법인 대주주"}, "확인 필요"),
])
def test_share_premium_dividend(day, facts, verdict):
    r = J(premium(day, **facts))
    assert r["배당소득 해당"]["판정"] == verdict
    if verdict == "일부 해당": assert r["배당소득 해당"]["배당소득(원)"] == 90
    assert ("원천징수세율" in r) is (verdict != "해당 없음")       # 배당소득이 아니면 세율을 내지 않는다


def test_unspecified_capital_reserve_mentions_the_book_value_cap_only_from_2026():
    def why(day): return J(DV.guide(day, "이익배당", {"reserve_reduction": "자본준비금"}))["배당소득 해당"]["사유"]
    assert "장부가액" in why("2026-01-01") and "장부가액" not in why("2025-12-31")
    assert "error" in premium("2026-01-01", shareholder="대주주") and "error" in premium("2026-01-01", reserve_dividend=-1)


# ── 부가가치세: 겸용주택 부수토지 ──
def test_mixed_use_land_limit_uses_the_housing_share_of_the_footprint():
    # 서삼46015-10546: 정착면적 × (주택 연면적 ÷ 전체 연면적)
    f = {"residential": True, "house_floor_area": 100, "business_floor_area": 100, "building_footprint": 80, "land_area": 500}
    r = J(VZ.guide("2026-06-01", "주택 임대", f))["부수토지"]
    assert r["판정"] == "일부 과세" and "한도 200㎡" in r["사유"] and "넘는 50㎡" in r["사유"]
    assert J(VZ.guide("2026-06-01", "주택 임대", {**f, "land_area": 400}))["부수토지"]["판정"] == "면세"
    # 재소비46015-259: 주택이 더 크면 건물 전체 정착면적
    r = J(VZ.guide("2026-06-01", "주택 임대", {**f, "business_floor_area": 99}))["부수토지"]
    assert "한도 400㎡" in r["사유"] and "넘는 100㎡" in r["사유"]


# ── 명의신탁 무상주, 공동명의 차량 ──
def test_bonus_shares_on_nominee_shares_are_not_deemed_again():
    r = J(NT.guide(trust_type="타인명의", asset_type="비상장주식", registration_date="2024-05-01", agreement="합의", origin="무상주"))
    assert r["적용 제외·불성립"]["판정"].startswith("해당 없음") and "비례" in r["적용 제외·불성립"]["사유"]


def test_spouse_co_owned_car_is_pointed_back_to_own_car():
    r = WG.guide(2026, items=[{"항목": "자가운전보조금", "월금액": 200_000, "차량": "기타", "업무사용": True}])
    assert "부부 공동명의는 예외" in r["판정"][0]["사유"]


def test_co_ceo_period_counts_in_family_business_guide():
    """상속증여세과-77, 서울고등법원-2022-누-53015."""
    from korean_tax_mcp import server
    fn = getattr(server.family_business_succession_guide, "fn", server.family_business_succession_guide)
    text = str(fn(inheritance_date="2026-05-01"))
    assert "공동대표이사·각자대표이사로 재직한 기간을 포함" in text and "2022누53015" in text
