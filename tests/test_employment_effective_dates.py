"""고용 세액공제 적용표의 구간과 공개 도구에서 보이는 경계 전후 값."""
from datetime import date, timedelta
from typing import NamedTuple

import pytest

from korean_tax_mcp import employment_rules as rules
from korean_tax_mcp.effective_dates import EffectiveRow, row_on
from korean_tax_mcp.tools.business import employment_credit_requirements_guide as guide


DAY = timedelta(days=1)
TABLES = {
    name: rows for name, rows in vars(rules).items()
    if isinstance(rows, (tuple, list)) and (not rows or any(isinstance(row, EffectiveRow) for row in rows))
}


@pytest.mark.parametrize("rows", TABLES.values(), ids=TABLES.keys())
def test_intervals_and_sources(rows):
    assert rows and rows[-1].end is None
    for row in rows:
        assert row.end is None or row.start < row.end
        assert row.date_basis.strip()
        assert isinstance(row.article, str) and isinstance(row.addendum, str)
    for earlier, later in zip(rows, rows[1:]):
        assert earlier.end == later.start


@pytest.mark.parametrize(("rows", "row", "previous"), [
    pytest.param(rows, row, previous, id=f"{name}-{row.start}")
    for name, rows in TABLES.items()
    for previous, row in zip((None, *rows), rows)
])
def test_day_before_and_effective_day(rows, row, previous):
    assert row_on(row.start, rows) is row
    if previous is not None:
        assert row_on(row.start - DAY, rows) is previous
    elif row.start != date.min:
        with pytest.raises(ValueError):
            row_on(row.start - DAY, rows)
    if row.end is None:
        assert row_on(date.max, rows) is row


def test_empty_sources():
    assert not {(name, r.start) for name, rows in TABLES.items() for r in rows if not r.article.strip()}
    missing = {
        name: {r.start.year for r in rows if not r.addendum.strip()}
        for name, rows in TABLES.items() if any(not r.addendum.strip() for r in rows)
    }
    assert missing == {
        "SCHEMES": {2018, 2025}, "EXECUTIVE": {2018, 2019}, "GROWTH_YOUTH": {2018},
        "INTEGRATED_YOUTH": {2023, 2026}, "CONTRACT_RETENTION": {2026}, "MINIMUM_GROWTH": {2023, 2026},
        "INTEGRATED_COUNT": {2023}, "INTEGRATED_DOCUMENTS": {2023, 2025},
        "GROWTH_FOLLOW_UP": {2019, 2023}, "INTEGRATED_FOLLOW_UP": {2023, 2025}, "OVERLAP": {2018, 2023},
        "STARTUP": {date.min.year}, "CARRY_FORWARD": {date.min.year}, "REGULAR_EMPLOYMENT": {2023, 2026},
        "FUTURE_GUIDANCE": {2029},
    }


class Case(NamedTuple):
    table: str
    year: int  # 경계일은 1월 1일. 입력의 날짜 기준은 아래 ask에서 구별한다.
    path: tuple[str, ...]
    before: str | None
    after: str | None
    facts: dict


SCHEME = ("그 해에 쓸 수 있는 제도",)
YOUTH = ("요건", "청년등상시근로자 범위", "해당")
YOUTH_BASIS = ("요건", "청년등상시근로자 범위", "근거")
REGULAR = ("요건", "상시근로자 범위", "제외")
COUNT = ("요건", "인원 계산", "내용")
FOLLOW = ("요건", "공제 기간과 사후관리", "내용")
FOLLOW_BASIS = ("요건", "공제 기간과 사후관리", "근거")
OVERLAP = ("요건", "다른 감면·공제와의 관계", "내용")
DOCUMENTS = ("요건", "신청", "내용")
WORKER = ("판정", "직원 — 직원 1", "사유")
JUDGMENT = ("판정", "직원 — 직원 1", "판정")
MINIMUM = ("판정", "최소고용증가인원수", "사유")
STARTUP = ("판정", "창업감면과의 관계", "사유")
CARRY = ("요건", "이월공제", "내용")
FUTURE = ("2027.1.1. 시행 개정",)
GROWTH = {"credit": "고용증대"}
INTEGRATED = {"credit": "통합고용"}
FOUNDED = {"startup_reduction": True, "extra_reduction_for_employment": False}
CONTRACT = {"age": 40, "age_at_contract": 34, "service_months": 12}
# 날짜와 문구는 적용표에서 읽지 않는다. 한 표를 여러 출력 칸이 쓰면 각각 확인한다.
CASES = [
    Case("SCHEMES", 2018, SCHEME, None, "고용증대(제29조의7)만", {}),
    Case("SCHEMES", 2023, SCHEME, "고용증대(제29조의7)만", "중 선택", {}),
    Case("SCHEMES", 2023, ("제도",), "고용증대", "통합고용", {}),
    Case("SCHEMES", 2023, ("문제",), "통합고용세액공제는 2023", None, INTEGRATED),
    Case("SCHEMES", 2023, ("판정", "제도 선택", "판정"), None, "확인 필요", {}),
    Case("SCHEMES", 2025, SCHEME, "중 선택", "통합고용(제29조의8)만", {}),
    Case("SCHEMES", 2025, ("판정", "제도 선택", "판정"), "확인 필요", None, {}),
    Case("SCHEMES", 2025, ("판정", "새로 늘어난 인원", "판정"), None, "대상 아님", GROWTH),
    Case("SCHEMES", 2026, SCHEME, "고용증대는 2023·2024", "직전 3개 과세연도", {}),
    Case("EXECUTIVE", 2018, REGULAR, None, "제42조제1항", {}),
    Case("EXECUTIVE", 2019, REGULAR, "제42조제1항", "제40조제1항", {}),
    Case("GROWTH_YOUTH", 2018, YOUTH, None, "15세 이상 29세", GROWTH),
    Case("GROWTH_YOUTH", 2019, YOUTH, None, "5·18민주화운동부상자", GROWTH),
    Case("GROWTH_YOUTH", 2019, JUDGMENT, "상시근로자 — 청년등 외", "상시근로자 — 청년등", {"workers": [{"age": 40, "disabled_kind": "고엽제후유의증환자"}]}),
    Case("GROWTH_YOUTH", 2021, YOUTH, None, "현재 60세 이상", GROWTH),
    Case("GROWTH_YOUTH", 2021, WORKER, "근로계약 체결일 현재 60세 이상은 2021년 시행본부터", "근로계약 체결일 현재 60세 이상", {"workers": [{"age": 60, "age_at_contract": 60}]}),
    Case("INTEGRATED_YOUTH", 2023, YOUTH, None, "경력단절 여성", INTEGRATED),
    Case("INTEGRATED_YOUTH", 2025, YOUTH, "경력단절 여성", "경력단절 근로자", INTEGRATED),
    Case("INTEGRATED_YOUTH", 2025, YOUTH, None, "체결일부터 4년간", INTEGRATED),
    Case("INTEGRATED_YOUTH", 2025, WORKER, "2025년 통합고용부터", "개정 부칙 제9조", {"workers": [{"age": 40, "defector": True}]}),
    Case("INTEGRATED_YOUTH", 2025, WORKER, "경력단절 여성", "경력단절 근로자", {"workers": [{"age": 40, "career_break": True}]}),
    Case("INTEGRATED_YOUTH", 2025, WORKER, None, "3년간", {"workers": [{**CONTRACT, "contract_date": "2025-01-01"}], "size": "중소기업"}),
    Case("INTEGRATED_YOUTH", 2025, YOUTH_BASIS, None, "제11조제1항·제2항", INTEGRATED),
    Case("INTEGRATED_YOUTH", 2026, YOUTH_BASIS, "제3항(청년", "제26조의8제4항", INTEGRATED),
    Case("CONTRACT_RETENTION", 2025, WORKER, "적용하지 않음", "3년간(2028-01-01", {"size": "중견기업"}),
    Case("CONTRACT_RETENTION", 2026, WORKER, "3년간(2028-12-31", "4년간(2030-01-01", {"size": "중소기업"}),
    Case("CONTRACT_RETENTION", 2026, WORKER, "2년간(2027-12-31", "3년간(2029-01-01", {"size": "일반"}),
    Case("MINIMUM_GROWTH", 2023, ("요건", "상시근로자 수 증가", "내용"), None, "직전 과세연도보다 늘 것", INTEGRATED),
    Case("MINIMUM_GROWTH", 2026, MINIMUM, None, "5명을 넘어야 공제(같으면 넘은 것이 아님)", {"size": "중견기업", "increase": 5}),
    Case("MINIMUM_GROWTH", 2026, MINIMUM, None, "10명을 넘어야 공제", {"size": "일반", "increase": 10.5}),
    Case("MINIMUM_GROWTH", 2026, MINIMUM, None, "중견기업 5명, 그 밖 10명", {"increase": 4}),
    Case("INTEGRATED_COUNT", 2023, COUNT, None, "매월 말 현재 상시근로자 수의 합", INTEGRATED),
    Case("INTEGRATED_COUNT", 2025, COUNT, "매월 말 현재 상시근로자 수의 합", "사람별로 버린 뒤 합함", INTEGRATED),
    Case("INTEGRATED_COUNT", 2026, COUNT, "사람별로 버린 뒤 합함", "100분의 1 미만은 합계에서 버림", INTEGRATED),
    Case("INTEGRATED_COUNT", 2025, ("한계",), None, "2025 과세연도는 상시근로자 범위", INTEGRATED),
    Case("INTEGRATED_COUNT", 2026, ("한계",), "2025 과세연도는 상시근로자 범위", None, INTEGRATED),
    Case("INTEGRATED_DOCUMENTS", 2023, DOCUMENTS, None, "세액공제신청서와 공제세액계산서 제출", INTEGRATED),
    Case("INTEGRATED_DOCUMENTS", 2025, DOCUMENTS, "세액계산서 제출", "상시근로자 명세서", INTEGRATED),
    Case("GROWTH_FOLLOW_UP", 2018, FOLLOW, None, "그 뒤 1년(중소·중견기업은 2년)", GROWTH),
    Case("GROWTH_FOLLOW_UP", 2019, FOLLOW, "공제받은 직전 과세연도보다", "최초로 공제받은 과세연도보다", GROWTH),
    Case("GROWTH_FOLLOW_UP", 2019, FOLLOW_BASIS, "부칙 제13조", None, GROWTH),
    Case("GROWTH_FOLLOW_UP", 2020, FOLLOW, None, "사후관리 유예 특례", GROWTH),
    Case("GROWTH_FOLLOW_UP", 2023, FOLLOW, "사후관리 유예 특례", None, GROWTH),
    Case("INTEGRATED_FOLLOW_UP", 2023, FOLLOW, None, "그 뒤 1년(중소·중견기업은 2년)", INTEGRATED),
    Case("INTEGRATED_FOLLOW_UP", 2025, FOLLOW_BASIS, "제1항·제2항", "제1항·제3항", INTEGRATED),
    Case("INTEGRATED_FOLLOW_UP", 2026, FOLLOW, "그 뒤 1년", "해당 과세연도에 공제.", INTEGRATED),
    Case("OVERLAP", 2018, OVERLAP, None, "창업중소기업 감면", {}),
    Case("OVERLAP", 2023, OVERLAP, "창업중소기업 감면", "제30조의4 공제", {}),
    Case("OVERLAP", 2025, OVERLAP, "제6조제7항 감면을 받는 경우", "2025.1.1. 이후 창업분부터", {}),
    Case("SCHEMES", 2023, STARTUP, "고용증대을", "고용증대와 통합고용", {"startup_reduction": True, "extra_reduction_for_employment": True}),
    Case("STARTUP", 2025, STARTUP, "2024.12.31.까지 창업한 기업", "2025.1.1. 이후 창업분", FOUNDED),
    Case("CARRY_FORWARD", 2021, CARRY, "5년 이내", "10년 이내", {}),
    Case("REGULAR_EMPLOYMENT", 2023, REGULAR, None, "근로계약기간이 1년 미만", INTEGRATED),
    Case("REGULAR_EMPLOYMENT", 2026, REGULAR, "근로계약기간이 1년 미만", "근로기간이 1년 미만", INTEGRATED),
    Case("REGULAR_EMPLOYMENT", 2026, WORKER, "근로계약기간이 1년 미만", "15세 이상 34세 이하", {"workers": [{"age": 28, "contract_months": 6, "service_months": 15}]}),
    Case("REGULAR_EMPLOYMENT", 2026, ("다음 단계",), "제23조제10항", None, INTEGRATED),
    Case("FUTURE_GUIDANCE", 2027, ("문제",), None, "이 도구는 2018~2026 과세연도만 대조함", {}),
    Case("FUTURE_GUIDANCE", 2029, FUTURE, None, "2028.12.31.이 속하는 과세연도까지", {}),
]


def test_cases_cover_every_table_and_boundary():
    assert {c.table for c in CASES} == set(TABLES)
    for name, rows in TABLES.items():
        starts = {r.start for r in rows if r.start != date.min}
        assert {date(c.year, 1, 1) for c in CASES if c.table == name} == starts


def ask(case, day):
    facts = case.facts
    if case.table == "CONTRACT_RETENTION":
        return guide(year=2026, workers=[{**CONTRACT, "contract_date": day.isoformat()}], **facts)
    if case.table == "STARTUP":
        return guide(year=2025, founded=day.isoformat(), **facts)
    if case.table == "CARRY_FORWARD":
        # 역년 입력은 신고일 대신 다음 해에 개시하는 신고 구간을 선택한다.
        return guide(year=day.year - 1, **facts)
    return guide(year=day.year, **facts)


def field(result, path):
    value = result.get(path[0], "")
    if len(path) == 3:
        section, item, key = path
        label = "요건" if section == "요건" else "항목"
        value = next((row[key] for row in value if row[label] == item), "")
    return "\n".join(value) if isinstance(value, list) else value


@pytest.mark.parametrize("case", CASES, ids=[f"{c.table}-{c.year}-{'-'.join(c.path)}" for c in CASES])
def test_guide_boundary(case):
    day = date(case.year, 1, 1)
    before, after = (field(ask(case, d), case.path) for d in (day - DAY, day))
    assert before != after
    if case.before is not None:
        assert case.before in before
    if case.after is not None:
        assert case.after in after
    if case.after and (not case.before or case.after not in case.before):
        assert case.after not in before
    if case.before and (not case.after or case.before not in case.after):
        assert case.before not in after


def test_non_calendar_opening_year_and_startup_date():
    old = guide(year=2023, fiscal_start_month=12, credit="통합고용")
    assert "2022-12-01~2023-11-30" in old["문제"][0]
    assert guide(year=2023, fiscal_start_month=1)["제도"] == "통합고용"
    for month, has_note in [(1, False), (2, True), (12, True)]:
        result = guide(year=2025, fiscal_start_month=month, **FOUNDED)
        assert ("이 사업연도 중 2025.1.1." in field(result, OVERLAP)) == has_note
        assert "창업일(founded) 확인" in field(result, STARTUP)
    before = guide(year=2024, fiscal_start_month=1, **FOUNDED)
    assert "창업일(founded) 확인" not in field(before, STARTUP)
    # 종료일만 개정일을 지난 사업연도에는 창업일을 따로 대조한다.
    for founded, phrase in [("2024-12-31", "함께 적용"), ("2025-01-01", "함께 적용하지 않음")]:
        result = guide(year=2025, fiscal_start_month=4, founded=founded, **FOUNDED)
        assert field(result, ("판정", "창업감면과의 관계", "판정")) == phrase


@pytest.mark.parametrize(("year", "month", "part"), [
    (2020, 10, "5년(법정신고기한 2020-12-31"),
    (2020, 11, "신고일이 2021.1.1. 이후면 10년, 그 전이면 5년"),
    (2020, 12, "신고일이 2021.1.1. 이후면 10년, 그 전이면 5년"),
    (2020, 1, "10년 이내"),
    (2021, 2, "10년 이내"),
])
def test_carryforward_at_earliest_filing_and_at_deadline(year, month, part):
    assert part in field(guide(year=year, fiscal_start_month=month), CARRY)
