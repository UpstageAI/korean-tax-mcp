"""기한 말일이 쉬는 날일 때의 달력은 periods 한 곳 — 계산 MCP와 같은 규칙(표 2016~2027, 표 밖은 고정 공휴일과 그 대체공휴일)."""
from datetime import date as D

import pytest

from korean_tax_mcp import one_house_exemption as OH, periods


def J(r):
    return {x["항목"]: x for x in r["판정"]}


def test_labor_day_is_a_tax_deadline_holiday_every_year_but_a_public_holiday_only_from_2026():
    # 국세기본법 제5조제1항제3호(노동절) / 민법 제161조는 공휴일만 — 노동절은 2026.5.1.부터 공휴일(관공서의 공휴일에 관한 규정 제2조제6호)
    assert periods.closed_reason(D(2024, 5, 1), True) == "근로자의 날" and periods.closed_reason(D(2024, 5, 1), False) is None
    assert periods.closed_reason(D(2026, 5, 1), False) and periods.closed_reason(D(2029, 5, 1), False) == "노동절(공휴일)"
    assert periods.closed_reason(D(2025, 7, 17), True) is None and periods.closed_reason(D(2026, 7, 17), True) and periods.closed_reason(D(2030, 7, 17), False)
    assert periods.closed_reason(D(2012, 10, 9), True) is None and periods.closed_reason(D(2013, 10, 9), True)       # 한글날은 2013년부터


def test_outside_the_table_fixed_holidays_get_their_substitute_day():
    # 2028.10.3.(화) 개천절, 2028.10.9.(월) 한글날, 2029.5.5.(토) 어린이날 → 5.7.(월) 대체공휴일, 2028.1.1.(토)은 대체공휴일 없음
    assert periods.roll_deadline(D(2029, 5, 5))[0] == D(2029, 5, 8)
    assert periods.closed_reason(D(2029, 5, 7)) == "어린이날 대체공휴일(대체공휴일)"
    assert periods.roll_deadline(D(2028, 1, 1))[0] == D(2028, 1, 3)
    assert periods.roll_deadline(D(2029, 5, 5))[2] == [2029] and periods.roll_deadline(D(2027, 5, 1))[2] == []
    assert periods.roll_deadline(D(2023, 9, 30))[0] == D(2023, 10, 4)                 # 표 안 — 추석·임시공휴일·개천절
    assert periods.roll_deadline(D(2021, 6, 30), True, [D(2021, 6, 30)])[0] == D(2021, 7, 1)


@pytest.mark.parametrize(("sold", "verdict"), [("2028-05-01", "충족"), ("2028-05-02", "충족"), ("2028-05-03", "확인 필요"), ("2028-05-10", "미충족")])
def test_disposal_deadline_on_labor_day_2028_moves_to_the_next_day(sold, verdict):
    # 신규 주택 2025.5.1. 취득 → 3년 말일 2028.5.1.(월, 노동절 — 공휴일) → 5.2.까지(민법 제161조)
    r = J(OH.guide(sold, acquisition_date="2015-01-01", new_house_acquisition_date="2025-05-01", both_adjusted_at_new_acquisition=False))
    assert r["일시적 2주택 — 처분기한"]["판정"] == verdict


def test_residence_counts_only_while_owned():
    # 사기 전 임차로 산 기간은 보유기간 중의 거주가 아니다(소득세법 시행령 제154조제1항)
    base = dict(acquisition_date="2020-01-01", adjusted_area_at_acquisition=True)
    r = J(OH.guide("2022-06-01", residence_periods=[{"from": "2018-06-01", "to": "2020-06-01"}], **base))["거주기간 2년"]
    assert r["판정"] == "미충족" and "보유기간 중" in r["사유"]
    r = J(OH.guide("2023-06-01", residence_periods=[{"from": "2018-06-01", "to": "2021-12-31"}], **base))["거주기간 2년"]
    assert r["판정"] == "충족" and "2021-12-31" in r["사유"]                      # 취득일부터 2년이 되는 날
    r = J(OH.guide("2023-06-01", residence_periods=[{"from": "2018-06-01", "to": "2021-12-30"}], **base))["거주기간 2년"]
    assert r["판정"] == "미충족"
    # 양도일 뒤에 시작하는 거주 구간은 빼고 센다(전에는 마이너스 날수로 합산)
    base = dict(acquisition_date="2019-01-01", adjusted_area_at_acquisition=True)
    r = J(OH.guide("2022-06-01", residence_periods=[{"from": "2019-01-01", "to": "2020-12-31"}, {"from": "2023-01-01", "to": "2023-06-01"}], **base))["거주기간 2년"]
    assert r["판정"] == "충족"
    r = J(OH.guide("2022-06-01", residence_periods=[{"from": "2017-01-01", "to": "2018-12-31"}], **base))["거주기간 2년"]
    assert r["판정"] == "미충족" and "거주한 기간이 없음" in r["사유"]
