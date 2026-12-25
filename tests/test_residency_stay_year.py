"""거주자 판정의 체류일수 — 소득세법 시행령 제4조제1항·제3항, 제2조의2제1항제3호, 대통령령 제35349호 부칙 제2조제2항."""
import datetime as dt

import pytest

from korean_tax_mcp.residency.judgment import calc_stay_days, day_183, stage1
from korean_tax_mcp.residency.models import ResidencyInput


def _s1(year, entry=None, exit=None, **kw):
    return stage1(ResidencyInput(judgment_year=year, entry_dates=entry, exit_dates=exit, **kw))


def test_only_the_judgment_year_counts():
    """2024년에만 머문 사람은 2025년 거주자가 아니다."""
    assert _s1(2024, ["2024-01-10"], ["2024-08-30"]).overall == "거주자"
    assert _s1(2025, ["2024-01-10"], ["2024-08-30"]).overall == "비거주자"


def test_boundary_183_days_in_one_period():
    # 2025-01-01 입국 → 1월 2일부터 센다. 183일째는 7월 3일
    assert calc_stay_days(["2025-01-01"], ["2025-07-03"], 0, 2025) == 183
    assert _s1(2025, ["2025-01-01"], ["2025-07-03"]).overall == "거주자"
    assert _s1(2025, ["2025-01-01"], ["2025-07-02"]).overall == "비거주자"
    assert day_183(["2025-01-01"], ["2025-12-31"], 2025)[0] == dt.date(2025, 7, 3)


def test_split_stays_add_up_within_the_year():
    e, x = ["2025-01-01", "2025-09-01"], ["2025-04-11", "2025-12-31"]
    assert calc_stay_days(e, x, 0, 2025) == 100 + 121
    assert day_183(e, x, 2025)[0] == dt.date(2025, 9, 1) + dt.timedelta(days=83)


@pytest.mark.parametrize("year,overall", [(2025, "비거주자"), (2026, "거주자")])
def test_two_period_rule_starts_in_2026(year, overall):
    """앞 해 10월부터 다음 해 5월까지 계속 — 2과세기간에 걸친 183일은 2026년 과세기간부터."""
    r = _s1(year, [f"{year - 1}-10-01"], [f"{year}-05-31"])
    assert r.overall == overall
    if year == 2026:
        assert "2026-04-02" in r.residence_reason and any("2026-04-02부터 거주자" in p for p in r.pending_items)


def test_two_period_rule_needs_an_unbroken_stay():
    assert _s1(2026, ["2025-10-01", "2026-02-10"], ["2026-01-31", "2026-05-31"]).overall == "비거주자"


def test_already_resident_from_the_year_before():
    """앞 해에 이미 183일을 넘겨 계속 머물다 3월에 떠남 — 그 해 첫날부터 거주자."""
    r = _s1(2026, ["2025-03-01"], ["2026-03-31"])
    assert r.overall == "거주자" and "2026-01-01부터" in r.residence_reason
    assert not any("비거주자로 과세" in p for p in r.pending_items)


def test_stay_running_past_year_end_is_flagged():
    r = _s1(2026, ["2026-09-01"], ["2027-06-30"])
    assert r.overall == "비거주자" and any("2027년이면" in p for p in r.pending_items)


def test_assets_alone_do_not_settle_domicile():
    """국내 자산만 있는 사람 — 거주기간·직업·가족과 함께 본다(사전-2018-법령해석소득-0460)."""
    r = _s1(2025, domestic_stay_days=10, domestic_assets=True)
    assert r.addr_judgment == "판단 보류" and r.overall == "판단 보류"
    assert _s1(2025, domestic_stay_days=10, domestic_assets=True, family_in_korea=True).overall == "거주자"
    assert _s1(2025, domestic_stay_days=200, domestic_assets=True).overall == "거주자"


@pytest.mark.parametrize("year,days,overall", [(2014, 200, "판단 보류"), (2016, 150, "판단 보류"), (2016, 183, "거주자"), (2018, 150, "비거주자")])
def test_older_years_use_their_own_test(year, days, overall):
    """2014년 이전은 1년 이상 거소, 2015~2017년은 2과세기간에 걸쳐 183일(구 시행령 제4조③)."""
    assert _s1(year, domestic_stay_days=days).overall == overall


def test_older_years_still_settle_on_domicile():
    assert _s1(2014, domestic_stay_days=10, family_in_korea=True).overall == "거주자"


def test_2016_does_not_name_a_day_from_one_year_alone():
    """2015-10-01~2016-10-01 — 2016년 일수만으로는 183일이 되는 날을 말하지 않는다."""
    r = _s1(2016, ["2015-10-01"], ["2016-10-01"])
    assert r.overall == "거주자" and "2016-07" not in r.residence_reason and "앞 해부터 이어진 거소 일수를 더해" in r.residence_reason


@pytest.mark.parametrize("entry,exit,flagged", [
    (["2026-09-01"], ["2026-12-31"], False),                               # 12월 31일에 떠남
    (["2026-09-01", "2027-02-01"], ["2026-11-30", "2027-02-10"], False),   # 다음 해의 따로 떨어진 체류
    (["2026-09-01"], ["2027-01-01"], True),
])
def test_year_end_flag_needs_a_stay_crossing_the_year_end(entry, exit, flagged):
    assert any("말에도 국내에 머물고 있음" in p for p in _s1(2026, entry, exit).pending_items) is flagged


@pytest.mark.parametrize("year", [2014, 2016, 2020])
def test_no_stay_information_is_said_as_such(year):
    r = _s1(year)
    assert "체류일수 정보 없음" in r.residence_reason and "0일" not in r.residence_reason
