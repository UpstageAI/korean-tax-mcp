"""조세범칙 절차 기한의 말일이 쉬는 날일 때, 취득세 동시 적용 판정 줄 문구."""
from korean_tax_mcp import acquisition_surcharge as a
from korean_tax_mcp import tax_crime_procedure as t


def _row(r, name):
    return [x for x in r["판정"] if x["항목"] == name][0]


def test_fifteen_days_end_on_saturday_rolls_to_monday():
    # 2026-05-15 송달 → 15일째 5.30.(토) → 6.1.(월)
    r = t.guide(decision_date="2026-06-01", notice_served_date="2026-05-15", paid_date="2026-06-01")
    row = _row(r, "통고 불이행 고발")
    assert row["판정"] == "고발하지 않음"
    assert "2026-06-01 안" in row["사유"] and "토요일" in row["사유"]
    assert "국세기본법 제5조①" in row["근거"]


def test_accusation_on_rolled_last_day_is_not_yet_default():
    r = t.guide(decision_date="2026-06-10", notice_served_date="2026-05-15", accused_date="2026-06-01")
    assert _row(r, "통고 불이행 고발")["판정"] == "확인 필요"
    r = t.guide(decision_date="2026-06-10", notice_served_date="2026-05-15", accused_date="2026-06-02")
    assert _row(r, "통고 불이행 고발")["판정"] == "고발 의무"


def test_weekday_last_day_unchanged():
    # 2026-05-12 송달 → 5.27.(수)
    r = t.guide(decision_date="2026-06-10", notice_served_date="2026-05-12", accused_date="2026-05-28")
    row = _row(r, "통고 불이행 고발")
    assert row["판정"] == "고발 의무" and "2026-05-27" in row["사유"] and "넘김" not in row["사유"]
    assert "국세기본법" not in row["근거"]


def test_notice_deadline_rolls():
    r = t.guide(decision_date="2026-06-10", investigation_end_date="2026-05-20")
    row = _row(r, "통고 기한")
    assert row["판정"] == "2026-06-01까지" and "토요일" in row["사유"]


def test_outside_holiday_table_says_so():
    r = t.guide(decision_date="2029-06-10", notice_served_date="2029-05-10")
    assert "공휴일표" in _row(r, "통고 불이행 고발")["사유"]


def test_gmt_return_due_rolls_over_weekend():
    from korean_tax_mcp import global_minimum_tax as G
    from tests.test_treaty_gmt_1225 import BIG, IN
    # 2025-11-01~2026-10-31 사업연도 → 15개월이 되는 날 2028-01-31(월)은 그대로, 2025-10-31 종료 → 2027-01-31(일) → 2027-02-01
    r = G.guide("2024-11-01", BIG, fiscal_year_end="2025-10-31", first_year=False, **IN)["신고"]
    assert r["기한"] == "2027-02-01" and "일요일" in r["계산"] and "국세기본법 제5조제1항" in r["계산"]
    r = G.guide("2025-01-01", BIG, fiscal_year_end="2025-12-31", first_year=False, **IN)["신고"]
    assert r["기한"] == "2027-03-31" and "그 다음 날" not in r["계산"]
    r = G.guide("2024-11-01", BIG, fiscal_year_end="2025-10-31", **IN)["신고"]
    assert "2027-02-01" in r["기한"]
