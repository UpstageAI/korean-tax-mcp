"""법인 거주지 적용표의 날짜 경계와 같은 사업연도의 실제 안내를 대조한다."""
from datetime import date, timedelta
from typing import NamedTuple

import pytest

from korean_tax_mcp import corporate_residence_rules as rules
from korean_tax_mcp.effective_dates import EffectiveRow, row_on
from korean_tax_mcp.tools.international import corporate_residence_guide

DAY = timedelta(days=1)
TABLES = {
    name: value for name, value in vars(rules).items()
    if isinstance(value, (tuple, list)) and (not value or any(isinstance(row, EffectiveRow) for row in value))
}


@pytest.mark.parametrize("table", TABLES.values(), ids=TABLES.keys())
def test_no_gaps_or_overlaps(table):
    assert table[0].start == date(2016, 1, 1)
    assert table[-1].end == date(2027, 1, 1)
    for row in table:
        assert isinstance(row, EffectiveRow)
        assert row.start < row.end
        assert row.date_basis.strip()
        assert isinstance(row.article, str) and isinstance(row.addendum, str)
    for previous, current in zip(table, table[1:]):
        assert previous.end == current.start
    with pytest.raises(ValueError):
        row_on(table[-1].end, table)


@pytest.mark.parametrize(("table", "row", "previous"), [
    pytest.param(table, row, previous, id=f"{name}-{row.start}")
    for name, table in TABLES.items() for row, previous in zip(table, (None, *table))
])
def test_each_row_starts_on_its_effective_day(table, row, previous):
    assert row_on(row.start, table) is row
    assert row_on(row.end - DAY, table) is row
    if previous is None:
        with pytest.raises(ValueError):
            row_on(row.start - DAY, table)
    else:
        assert row_on(row.start - DAY, table) is previous


def test_blank_sources():
    rows = [(name, row) for name, table in TABLES.items() for row in table]
    assert {(name, row.start) for name, row in rows if not row.article.strip()} == set()
    assert {(name, row.start) for name, row in rows if not row.addendum.strip()} == {
        ("RESIDENCE_ARTICLES", date(2016, 1, 1)), ("RESIDENCE_ARTICLES", date(2019, 1, 1)),
        ("THIRD_CRITERION", date(2016, 1, 1)),
    }


DOMESTIC = {"head_office_in_korea": True}
ABROAD = {"head_office_in_korea": False, "main_office_in_korea": False}
PLACES = ("board_meeting_place", "executive_work_place", "senior_management_place", "accounting_records_place")
FOREIGN = {**ABROAD, **dict.fromkeys(PLACES, "국외"), "foreign_entity_criteria": ["설립지 법상 법인격"]}
NONCORPORATE = {**FOREIGN, "foreign_entity_criteria": []}
THIRD_ONLY = {**FOREIGN, "foreign_entity_criteria": ["독립한 권리·의무 주체"]}
MANAGED_IN_KOREA = {**THIRD_ONLY, **dict.fromkeys(PLACES, "국내")}


class Case(NamedTuple):
    table: str
    day: date
    facts: dict
    path: tuple[str, ...]
    before: str | None
    after: str | None


# 시행일과 기대 문구는 표에서 가져오지 않는다. 도구에는 두 날짜의 연도만 넣는다.
ARTICLES = "RESIDENCE_ARTICLES"
THIRD = "THIRD_CRITERION"
RENUMBERED = date(2019, 1, 1)
REPEALED = date(2020, 1, 1)
CASES = [
    Case(ARTICLES, date(2016, 1, 1), DOMESTIC, ("요소", "내국법인"), "범위 밖", "법인세법 제1조제1호"),
    Case(ARTICLES, RENUMBERED, DOMESTIC, ("요소", "내국법인"), "법인세법 제1조제1호", "법인세법 제2조제1호"),
    Case(ARTICLES, RENUMBERED, FOREIGN, ("요소", "외국법인"), "법인세법 제1조제3호", "법인세법 제2조제3호"),
    Case(ARTICLES, RENUMBERED, FOREIGN, ("요소", "외국법인 기준"), "시행령 제1조제2항", "시행령 제2조제2항"),
    Case(ARTICLES, RENUMBERED, DOMESTIC, ("효과",), "법인세법 제2조제1항제1호, 제3조제1항·제3항",
         "법인세법 제3조제1항제1호, 제4조제1항·제3항"),
    Case(ARTICLES, RENUMBERED, FOREIGN, ("효과",), "법인세법 제2조제1항제2호, 제3조제1항·제4항",
         "법인세법 제3조제1항제2호, 제4조제4항·제5항"),
    Case(ARTICLES, RENUMBERED, DOMESTIC, ("효과",), "법인세법 제2조제3항", "법인세법 제3조제2항"),
    Case(ARTICLES, RENUMBERED, NONCORPORATE, ("효과",), "법인세법 제2조제5항", "법인세법 제3조제4항"),
    Case(THIRD, date(2016, 1, 1), THIRD_ONLY, ("결론",), "범위 밖", "외국법인(입력 사실 기준)"),
    Case(THIRD, RENUMBERED, THIRD_ONLY, ("확인 필요",), None, "제3호만으로 충족"),
    Case(THIRD, REPEALED, THIRD_ONLY, ("확인 필요",), "제3호만으로 충족", "사업연도가 2019년에 시작해 2020년에 걸치면"),
    Case(THIRD, REPEALED, THIRD_ONLY, ("확인 필요",), None, "소득세법 제168조에 따른 사업자등록"),
    Case(THIRD, REPEALED, THIRD_ONLY, ("요소", "외국법인 기준"), "제3호 구성원과 독립하여", "2020.1.1. 시행"),
    Case(THIRD, REPEALED, THIRD_ONLY, ("결론",), "외국법인(입력 사실 기준)", "외국법인 기준 미충족"),
    Case(THIRD, REPEALED, MANAGED_IN_KOREA, ("결론",), "내국법인(입력 사실 기준)", "그 단체가 법인인지 확인"),
    Case(THIRD, date(2021, 1, 1), THIRD_ONLY, ("확인 필요",), "사업연도가 2019년에 시작해 2020년에 걸치면", None),
]


def test_every_table_and_change_has_a_guide_case():
    assert set(TABLES) == {case.table for case in CASES}
    for name, table in TABLES.items():
        assert {row.start for row in table} == {case.day for case in CASES if case.table == name}


def guide_field(day, case):
    value = corporate_residence_guide(year=day.year, **case.facts)
    if "오류 종류" in value:
        return value["오류 종류"]
    for key in case.path:
        value = value[key]
    return "\n".join(value) if isinstance(value, list) else value


@pytest.mark.parametrize("case", CASES)
def test_guide_on_both_sides(case):
    before = guide_field(case.day - DAY, case)
    after = guide_field(case.day, case)
    if case.before is not None:
        assert case.before in before and case.before not in after
    if case.after is not None:
        assert case.after in after and case.after not in before


@pytest.mark.parametrize(("day", "before", "after"), [
    (date(2016, 1, 1), "범위 밖", 2016),
    (date(2027, 1, 1), 2026, "범위 밖"),
])
def test_guide_year_range(day, before, after):
    for when, expected in ((day - DAY, before), (day, after)):
        result = corporate_residence_guide(year=when.year)
        assert result.get("기준 연도", result.get("오류 종류")) == expected
