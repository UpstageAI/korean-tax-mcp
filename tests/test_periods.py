"""기간 셈 공통 모듈 — 첫날을 넣어 세는 기간과 빼고 세는 기간의 말일."""
from datetime import date

import pytest

import inspect

from korean_tax_mcp import correction_claim, nominee_trust, one_house_exemption, periods, tax_appeal, tax_audit_procedure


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
    # 불복 경로와 세무조사 절차도 같은 달력에서 읽는다
    assert "periods.closed_reason" in inspect.getsource(tax_appeal) and "_HOLIDAYS" not in inspect.getsource(tax_appeal)
    assert "roll_deadline" in inspect.getsource(tax_audit_procedure) and "weekday()" not in inspect.getsource(tax_audit_procedure)
    # 불복 달력(2026~2027)과 기한 달력(2016~2027)은 겹치는 해에 같은 날을 쉬는 날로 본다
    for year, days in periods.HOLIDAYS.items():
        assert days == {d for d in periods.KR_HOLIDAYS if d.year == year}, year
    # 판정 도구는 따로 달력을 갖지 않고 periods에서 읽는다
    for module in (one_house_exemption, nominee_trust, correction_claim):
        src = inspect.getsource(module)
        assert "roll_deadline" in src and "_FIXED" not in src and "weekday()" not in src, module.__name__
    assert all(isinstance(d, date) for days in periods.HOLIDAYS.values() for d in days)


def test_next_open_day_moves_past_closed_days_only():
    sat = date(2026, 12, 26)
    weekend = lambda d: d.weekday() >= 5
    assert periods.next_open_day(sat, weekend) == date(2026, 12, 28)
    assert periods.next_open_day(date(2026, 12, 24), weekend) == date(2026, 12, 24)


def test_date_readers_report_problems_in_their_own_wording():
    problems = []
    assert periods.iso_date_or_problem(None, "a", problems) is None and problems == []
    assert periods.iso_date_or_problem("2026-02-30", "a", problems) is None
    assert periods.iso_text_or_problem(20260101, "b", problems) is None
    assert problems == ["a='2026-02-30' — YYYY-MM-DD", "b — YYYY-MM-DD"]
    assert periods.iso_date_or_problem("2026-12-25", "a", problems) == date(2026, 12, 25)
    assert periods.dotted_date("2024.3.1.") == periods.dotted_date(date(2024, 3, 1)) == date(2024, 3, 1)
    with pytest.raises(ValueError):
        periods.dotted_date("2024-13-01")
