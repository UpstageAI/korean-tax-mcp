"""역외 안내표의 행 경계와 도구가 실제로 보여 주는 개정 전후 값."""
from datetime import date, timedelta

import pytest

from korean_tax_mcp import offshore_rules as rules
from korean_tax_mcp.effective_dates import EffectiveRow, row_on
from korean_tax_mcp.tools.international import offshore_case_guide

DAY = timedelta(days=1)
TABLES = {
    name: table for name, table in vars(rules).items()
    if name.isupper() and isinstance(table, (tuple, list)) and not hasattr(table, "_fields")
}

ACCOUNT = "해외금융계좌"
TRUST = "해외신탁"
PROPERTY = "해외부동산"
SUBSIDIARY = "해외현지법인"
DUTIES = "신고·자료 제출"
ACCOUNT_DUTY = (DUTIES, ACCOUNT, "의무")
ACCOUNT_MISS = (DUTIES, ACCOUNT, "미이행")
EXEMPT = (DUTIES, ACCOUNT, "면제")
EFFECT = ("고리", 3, "효과")
JUDGMENT = ("신고·자료 제출 판정", 0)
FACTS = ("고리", 3, "확인할 사실")
HOLD_ACCOUNT = {"holdings": [ACCOUNT]}
FRAUD = {**HOLD_ACCOUNT, "fraud": True}

# 경계일과 기대 문구는 표에서 뽑지 않는다. 양쪽 문구 중 None은 반대편 문구의 부재를 본다.
# 연도 입력만 받는 안내이므로 전날·당일이 속한 연도로 도구를 호출한다.
CASES = [
    ("LIMITATION", 2019, EFFECT, "부과제척기간 5년(", "부과제척기간 7년(", HOLD_ACCOUNT),
    ("LIMITATION", 2019, EFFECT, "부과제척기간 7년(", "부과제척기간 10년(", {**HOLD_ACCOUNT, "no_return": True}),
    ("LIMITATION", 2019, EFFECT, "부과제척기간 국제거래에서 발생한 부정행위면 15년", "부과제척기간 15년(", FRAUD),
    ("LIMITATION", 2019, FACTS, "부과제척기간 15년·가산세 60%", None, FRAUD),
    ("PENALTY", 2020, EFFECT, "가산세 국제거래에서 발생한 부정행위면 60%", "가산세 60%(", FRAUD),
    ("PENALTY", 2020, FACTS, "가산세 60%, 거주자끼리", None, FRAUD),
    ("FISCAL_YEAR_NOTICE", 2018, EFFECT, None, "사업연도가 역년과 다르면 연도가 아니라 날짜로", {**FRAUD, "actor": "법인"}),
    ("FISCAL_YEAR_NOTICE", 2021, EFFECT, "사업연도가 역년과 다르면 연도가 아니라 날짜로", None, {**FRAUD, "actor": "법인"}),
    ("ACCOUNT_REPORTING", 2021, ACCOUNT_DUTY, "대통령령으로 정하는 금액", "잔액 합계가 5억원", HOLD_ACCOUNT),
    ("ACCOUNT_REPORTING", 2021, FACTS, "제34조제5항제1호", "잔액 합계의 최고액이 5억원", HOLD_ACCOUNT),
    ("ACCOUNT_REPORTING", 2021, ("드러날 가능성", 0, "이유"), "전부개정 전 제34조제4항", "제53조제2항제1호", {**HOLD_ACCOUNT, "structures": ["차명재산"]}),
    ("ACCOUNT_CRIME_LIMIT", 2021, (*JUDGMENT, "사유"), "처벌 대상인지는 그해 시행본으로 확인", "50억원 이하라 형사처벌 대상 아님", {"unreported_account_amount": 5_000_000_000}),
    ("ACCOUNT_CRIME_LIMIT", 2021, (*JUDGMENT, "사유"), "처벌 대상인지는 그해 시행본으로 확인", "50억원 초과라 형사처벌 대상", {"unreported_account_amount": 5_000_000_001}),
    ("TRUST_FILING", 2025, (*JUDGMENT, "판정"), "해당 없음", "의무 확인", {"holdings": [TRUST]}),
    ("TRUST_FILING", 2025, ("드러날 가능성", 0, "등급"), "해당 없음", "중간", {"holdings": [TRUST]}),
    ("TRUST_CAP", 2026, (DUTIES, TRUST, "미이행"), None, "기한 경과 위반에는 10억원 한도", {"holdings": [TRUST]}),
    ("TRUST_CFC", 2022, ("고리", 2, "확인할 사실"), None, "해외신탁의 수익권을 누가 보유", {"holdings": [TRUST]}),
    ("STATEMENT_CHECKED", 2020, (*JUDGMENT, "판정"), "확인 필요", "의무 확인", {"holdings": [SUBSIDIARY]}),
    ("STATEMENT_CHECKED", 2021, (*JUDGMENT, "근거"), "소득세법 제165조의2", "국제조세조정에 관한 법률 제58조제1항", {"holdings": [SUBSIDIARY]}),
    ("PROPERTY_STATEMENT", 2021, (*JUDGMENT, "사유"), "해외현지법인 명세서등", "보유현황은 2022.1.1. 전에", {"holdings": [PROPERTY]}),
    ("PROPERTY_STATEMENT", 2022, (*JUDGMENT, "사유"), "보유현황은 2022.1.1. 전에", "취득·투자운용(임대 포함)·처분 명세", {"holdings": [PROPERTY]}),
    ("OLD_ACCOUNT_CRIME", 2018, ACCOUNT_MISS, "의 벌칙은 구 국제조세조정", "벌칙은 조세범 처벌법 제16조", HOLD_ACCOUNT),
    ("OLD_ACCOUNT_CRIME", 2018, ACCOUNT_MISS, "전 위반행위에 적용되는지는 대조하지 않음", "통고처분을 받고 그대로 이행", HOLD_ACCOUNT),
    ("OLD_ACCOUNT_SOURCE", 2019, ACCOUNT_MISS, "개정 전 문언이라 그해 시행본으로 확인", "2019.1.1. 전부터 보유한 계좌", HOLD_ACCOUNT),
    ("OLD_ACCOUNT_DEADLINE", 2020, ACCOUNT_MISS, None, "다만 2020년분의 미신고는", HOLD_ACCOUNT),
    ("SUBMISSION_REQUEST", 2022, (DUTIES, SUBSIDIARY, "미이행"), "'시행 당시'를 어느 날로 보느냐", "기한 다음 날부터 2년이 지나지 않았으면", {"holdings": [SUBSIDIARY]}),
    ("SUBMISSION_REQUEST", 2025, (DUTIES, PROPERTY, "미이행"), "기한 다음 날부터 2년이 지나지 않았으면", "60일 이내 제출(제58조제5항·제6항).", {"holdings": [PROPERTY]}),
    ("VIRTUAL_ACCOUNT", 2022, ACCOUNT_DUTY, None, "가상자산 거래 계좌도 해외금융계좌", HOLD_ACCOUNT),
    ("ACCOUNT_DECREE_NOTE", 2027, (DUTIES, ACCOUNT, "근거"), None, "2027년 개정 여부 확인 필요", HOLD_ACCOUNT),
    ("INTERNATIONAL_STAFF", 2023, EXEMPT, None, "대통령령으로 정하는 국제기관 근무자", HOLD_ACCOUNT),
    ("INTERNATIONAL_ORG_NOTE", 2024, EXEMPT, "이 연도에 있었는지는 그해 조문으로 확인", None, HOLD_ACCOUNT),
    ("ACCOUNT_EXEMPTION", 2025, EXEMPT, "183일 이하인 재외국민", "182일 이하인 재외국민", HOLD_ACCOUNT),
    ("ACCOUNT_EXEMPTION", 2025, EXEMPT, "동시 제출·조약상 체약상대국 거주자 면제는 없음", "함께 낸 자(제6호)", HOLD_ACCOUNT),
    ("SUBSIDIARY_DISPOSAL", 2023, (DUTIES, SUBSIDIARY, "의무"), None, "주식을 양도하거나 청산해", {"holdings": [SUBSIDIARY]}),
]


def test_every_table_and_amendment_has_a_guide_case():
    assert {name for name, *_ in CASES} == set(TABLES)
    for name, table in TABLES.items():
        boundaries = {date(year, 1, 1) for case_name, year, *_ in CASES if case_name == name}
        starts = {row.start for row in table}
        assert {row.start for row in table[1:]} <= boundaries <= starts, name


@pytest.mark.parametrize(("name", "row"), [
    pytest.param(name, row, id=f"{name}-{row.start}")
    for name, table in TABLES.items() for row in table
])
def test_each_row_and_previous_day(name, row):
    table = TABLES[name]
    assert isinstance(row, EffectiveRow) and row.date_basis.strip()
    assert row_on(row.start, table) is row
    if row is table[0]:
        with pytest.raises(ValueError):
            row_on(row.start - DAY, table)
    else:
        assert row_on(row.start - DAY, table).end == row.start
    if row.end is not None:
        assert row_on(row.end - DAY, table) is row
    else:
        assert row_on(date.max, table) is row


# 구법에만 쓰는 표와 전부개정 이후에만 쓰는 표의 양 끝도 고정한다.
OLD_ONLY = {"OLD_ACCOUNT_CRIME", "OLD_ACCOUNT_SOURCE", "OLD_ACCOUNT_DEADLINE"}
AFTER_REFORM = {"ACCOUNT_CRIME_LIMIT", "TRUST_CAP", "SUBMISSION_REQUEST", "VIRTUAL_ACCOUNT",
                "ACCOUNT_DECREE_NOTE", "INTERNATIONAL_STAFF", "INTERNATIONAL_ORG_NOTE",
                "ACCOUNT_EXEMPTION", "SUBSIDIARY_DISPOSAL"}


@pytest.mark.parametrize("name", TABLES)
def test_no_gap_or_overlap(name):
    table = TABLES[name]
    start = date(2021, 1, 1) if name in AFTER_REFORM else date(2016, 1, 1)
    end = date(2021, 1, 1) if name in OLD_ONLY else None
    assert table[0].start == start and table[-1].end == end
    for previous, current in zip(table, table[1:]):
        assert previous.start < current.start and previous.end == current.start
    if end:
        with pytest.raises(ValueError):
            row_on(end, table)


def test_rows_without_article_or_addendum():
    def missing(field):
        return {(name, row.start) for name, table in TABLES.items()
                for row in table if not getattr(row, field).strip()}

    empty_articles = {
        ("FISCAL_YEAR_NOTICE", 2016), ("FISCAL_YEAR_NOTICE", 2021),
        ("TRUST_FILING", 2016), ("TRUST_CFC", 2016), ("STATEMENT_CHECKED", 2016),
        ("OLD_ACCOUNT_DEADLINE", 2016),
        ("VIRTUAL_ACCOUNT", 2021), ("INTERNATIONAL_STAFF", 2021),
    }
    empty_addenda = {
        ("FISCAL_YEAR_NOTICE", 2016), ("FISCAL_YEAR_NOTICE", 2021),
        ("ACCOUNT_CRIME_LIMIT", 2021), ("TRUST_CFC", 2016), ("TRUST_CFC", 2022), ("STATEMENT_CHECKED", 2016),
        ("PROPERTY_STATEMENT", 2016), ("OLD_ACCOUNT_SOURCE", 2016), ("OLD_ACCOUNT_DEADLINE", 2016),
        ("SUBMISSION_REQUEST", 2025),
        ("VIRTUAL_ACCOUNT", 2021), ("INTERNATIONAL_STAFF", 2021), ("SUBSIDIARY_DISPOSAL", 2021), ("SUBSIDIARY_DISPOSAL", 2023),
        ("ACCOUNT_DECREE_NOTE", 2021), ("ACCOUNT_DECREE_NOTE", 2027),
        ("INTERNATIONAL_ORG_NOTE", 2021), ("INTERNATIONAL_ORG_NOTE", 2024),
    }

    assert missing("article") == {(name, date(year, 1, 1)) for name, year in empty_articles}
    assert missing("addendum") == {(name, date(year, 1, 1)) for name, year in empty_addenda}


def test_trust_cap_uses_year_of_missed_deadline():
    assert rules.NEW_TRUST_CAP.start == date(2026, 1, 1)
    assert rules.TRUST_CAP_CHANGE == date(2027, 1, 1)
    for year in (2026, 2027):
        deadline = date(year + 1, 6, 30)
        assert deadline > rules.TRUST_CAP_CHANGE
        result = offshore_case_guide(year=year, actor="개인", holdings=[TRUST])
        wording = result[DUTIES][TRUST]["미이행"]
        assert "2027.1.1. 전의 위반행위" in wording
        assert "제출기한(다음 해 6.30.)이 2027.1.1. 이후라 기한 경과 위반에는 10억원 한도" in wording


def test_reporting_handoff_first_year():
    for year in (2021, 2022):
        result = offshore_case_guide(year=year, actor="개인", holdings=[ACCOUNT])
        tools = [step["도구"] for step in result["계산 다음 단계"]]
        assert ("계산 MCP overseas_reporting_obligations" in tools) == (year == 2022)


@pytest.mark.parametrize("case", CASES, ids=[f"{name}-{year}" for name, year, *_ in CASES])
def test_guide_effective_year(law_today, case):
    law_today("20300101")
    _, year, path, old, new, facts = case
    start = date(year, 1, 1)

    def field(day):
        args = {"actor": "개인", "status": "거주자·내국법인", **facts}
        result = offshore_case_guide(year=day.year, accrued_on=day.isoformat(), traded_on=day.isoformat(), **args)
        for key in path:
            result = result[key]
        return "\n".join(result) if isinstance(result, list) else result

    before, after = field(start - DAY), field(start)
    if old:
        assert old in before and old not in after
    if new:
        assert new not in before and new in after


@pytest.mark.parametrize(("year", "date_input", "boundary", "expected"), [
    (2018, "accrued_on", date(2019, 1, 1), "부과제척기간 국제거래에서 발생한 부정행위면 15년"),
    (2020, "traded_on", date(2020, 1, 1), "부정 무신고·과소신고 가산세 60%("),
])
def test_effect_uses_input_year_even_when_event_date_crosses_boundary(year, date_input, boundary, expected):
    # 실제 성립일·거래일은 판정 근거 칸에 쓰고, 넷째 고리의 설명은 입력 연도로 고른다.
    def effect(day):
        result = offshore_case_guide(year=year, actor="법인", **FRAUD, **{date_input: day.isoformat()})
        return result["고리"][3]["효과"]

    before, after = effect(boundary - DAY), effect(boundary)
    assert before == after and expected in after
