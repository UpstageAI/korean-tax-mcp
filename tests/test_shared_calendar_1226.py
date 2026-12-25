"""기한 말일이 쉬는 날일 때의 달력은 periods 한 곳 — 계산 MCP와 같은 규칙(표 2016~2027, 표 밖은 고정 공휴일과 그 대체공휴일)."""
import hashlib
from datetime import date as D, timedelta

import pytest

from korean_tax_mcp import one_house_exemption as OH, periods
from korean_tax_mcp.correction_claim import assess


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
    assert r["판정"] == "미충족" and "제154조제1항" in r["사유"] and "제154조제8항" in r["사유"] and r["사유"].startswith("보유기간 중 거주 2020-01-01 ~ 2020-06-01") and "첫날을 넣어 셈" in r["사유"]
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
    # 양도일 뒤까지 이어진 거주는 양도일까지만 센다
    base = dict(acquisition_date="2020-01-01", adjusted_area_at_acquisition=True)
    r = J(OH.guide("2021-12-30", residence_periods=[{"from": "2020-01-01", "to": "2023-01-01"}], **base))["거주기간 2년"]
    assert r["판정"] == "미충족"


def test_calendar_is_the_same_as_the_calculation_server_day_by_day():
    # 2008-01-01~2035-12-31 날마다 "날짜 <국세기본법 제5조 기준 쉬는 날 1/0> <민법 제161조 기준 1/0>" — 계산 MCP의 같은 시험과 같은 해시
    lines, day = [], D(2008, 1, 1)
    while day <= D(2035, 12, 31):
        lines.append(f"{day.isoformat()} {int(bool(periods.closed_reason(day, True)))} {int(bool(periods.closed_reason(day, False)))}")
        day += timedelta(days=1)
    assert len(lines) == 10227
    assert hashlib.sha256("\n".join(lines).encode()).hexdigest() == "0f824105ebdfdb167d9db602a3218a528e87a38edbf8b762a8300d4028b8e755"


@pytest.mark.parametrize(("sold", "verdict"), [("2024-05-01", "충족"), ("2024-05-02", "미충족")])
def test_disposal_deadline_on_workers_day_2024_does_not_move(sold, verdict):
    # 말일 2024.5.1.(수)은 근로자의 날 — 국세기본법 제5조의 기한 특례일이지만 민법 제161조의 공휴일이 아니다
    r = J(OH.guide(sold, acquisition_date="2015-01-01", new_house_acquisition_date="2021-05-01", both_adjusted_at_new_acquisition=False))
    assert r["일시적 2주택 — 처분기한"]["판정"] == verdict


def test_substitute_days_cover_labor_day_and_constitution_day_but_not_memorial_day():
    assert periods.roll_deadline(D(2033, 4, 30))[0] == D(2033, 5, 3)          # 2033.5.1.(일) 노동절 → 5.2.(월) 대체공휴일
    assert periods.roll_deadline(D(2032, 7, 17))[0] == D(2032, 7, 20)         # 2032.7.17.(토) 제헌절 → 7.19.(월) 대체공휴일
    assert periods.roll_deadline(D(2032, 6, 6))[0] == D(2032, 6, 7)           # 현충일은 대체공휴일 대상이 아님


def test_workers_day_before_2026_still_moves_a_tax_deadline():
    r = assess("종합소득세", D(2024, 5, 1), "기한 내", "과다 신고", as_of=D(2026, 12, 1))
    assert "2024-05-02" in str(r)


def test_undecided_days_outside_the_table_carry_the_note():
    r = J(OH.guide("2028-05-03", acquisition_date="2015-01-01", new_house_acquisition_date="2025-05-01", both_adjusted_at_new_acquisition=False))
    row = r["일시적 2주택 — 처분기한"]
    assert row["판정"] == "확인 필요" and "설·추석" in row["사유"] and "확인하지 못했습니다" in row["사유"]
    row = J(OH.guide("2029-02-13", acquisition_date="2010-01-01", new_house_acquisition_date="2026-02-12", both_adjusted_at_new_acquisition=False))["일시적 2주택 — 처분기한"]
    assert row["판정"] == "확인 필요" and "확인하지 못했습니다" in row["사유"]


def test_rules_the_tool_does_not_decide_are_listed():
    r = OH.guide("2026-12-01", acquisition_date="2020-01-01", new_house_acquisition_date="2026-09-01", both_adjusted_at_new_acquisition=True)
    row = J(r)["일시적 2주택 — 처분기한"]
    assert "공고가 있은 날 이전" in str(row) and "3년" in str(row)
    items = {x["항목"]: x for x in r["함께 확인"]}
    assert "제154조제5항 단서" in items["주택이 아닌 건물을 주거용으로 쓴 경우의 보유기간"]["근거"]
    assert "동일세대" in items["거주·보유기간 통산"]["내용"] and "가장 긴 사람" in items["공동상속주택의 거주기간"]["내용"]
    assert "제18항" in items["처분기한 안에 양도하지 못한 사유"]["근거"] and "5년 이내" in items["협의매수·수용 뒤 잔존주택"]["내용"]
    # 전입일부터 그대로 센 구간은 '전입일을 넣어 셈'
    base = dict(acquisition_date="2020-01-01", adjusted_area_at_acquisition=True)
    assert "전입일을 넣어 셈" in J(OH.guide("2023-06-01", residence_periods=[{"from": "2020-03-01", "to": "2022-12-31"}], **base))["거주기간 2년"]["사유"]
