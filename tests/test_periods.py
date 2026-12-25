"""기간 셈 공통 모듈 — 첫날을 넣어 세는 기간과 빼고 세는 기간의 말일."""
from datetime import date

import pytest

from korean_tax_mcp import one_house_exemption, periods, tax_appeal


@pytest.mark.parametrize("start, n, same_day, counted", [
    (date(2023, 5, 10), 2, date(2025, 5, 10), date(2025, 5, 9)),
    (date(2024, 2, 29), 1, date(2025, 2, 28), date(2025, 2, 28)),     # 해당일이 없으면 그 달 말일
    (date(2024, 2, 29), 4, date(2028, 2, 29), date(2028, 2, 28)),
    (date(2022, 1, 1), 3, date(2025, 1, 1), date(2024, 12, 31)),
])
def test_last_day_with_and_without_first_day(start, n, same_day, counted):
    assert periods.add_years(start, n) == same_day
    assert periods.last_day_counting_first_day(start, n) == counted
    assert periods.reached_counting_first_day(start, counted, n)
    if counted.day != start.day or counted != same_day:
        before = date.fromordinal(counted.toordinal() - 1)
        assert not periods.reached_counting_first_day(start, before, n)


def test_one_holiday_table_is_shared():
    assert tax_appeal._HOLIDAYS is periods.HOLIDAYS is one_house_exemption._HOLIDAYS
    assert all(isinstance(d, date) for days in periods.HOLIDAYS.values() for d in days)
