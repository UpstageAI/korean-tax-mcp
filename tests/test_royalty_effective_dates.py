"""사용료 적용표의 모든 행과 도구가 보여 주는 개정 전후의 값."""
from dataclasses import replace
from datetime import date, timedelta
from runpy import run_path

import pytest

from korean_tax_mcp import interest_withholding, ntis, royalty_rules as rules, royalty_withholding, treaty_benefit
from korean_tax_mcp.effective_dates import EffectiveRow, row_on
from korean_tax_mcp.tools.international import royalty_withholding_guide

DAY = timedelta(days=1)
TABLES = {
    name: table for name, table in vars(rules).items()
    if name.isupper() and not name.startswith("_") and isinstance(table, tuple)
}


@pytest.mark.parametrize("table", TABLES.values(), ids=TABLES.keys())
def test_periods_cover_the_domain_without_gaps_or_overlap(table):
    assert table[0].start in (date.min, rules.FIRST_PAYMENT)
    assert table[-1].end is None
    for row in table:
        assert isinstance(row, EffectiveRow)
        assert row.date_basis.strip()
        assert isinstance(row.article, str) and isinstance(row.addendum, str)
        assert row.end is None or row.start < row.end
    for previous, current in zip(table, table[1:]):
        assert previous.end == current.start


@pytest.mark.parametrize(("table", "index"), [
    pytest.param(table, index, id=f"{name}-{row.start.isoformat()}")
    for name, table in TABLES.items() for index, row in enumerate(table)
])
def test_each_effective_day_and_previous_day(table, index):
    row = table[index]
    assert row_on(row.start, table) is row
    if index:
        assert row_on(row.start - DAY, table) is table[index - 1]
    elif row.start != date.min:
        with pytest.raises(ValueError):
            row_on(row.start - DAY, table)
    if row.end is None:
        assert row_on(date.max, table) is row


def test_rows_without_article():
    missing = {(name, row.start) for name, table in TABLES.items() for row in table if not row.article.strip()}
    assert missing == {
        ("CLAIM_START", date(2024, 1, 1)),
        ("INTANGIBLE_METHOD", date(2016, 1, 1)),
        ("EDITION_WARNING", date(2016, 1, 1)),
        ("EDITION_WARNING", date(2026, 1, 1)),
    }


@pytest.fixture
def prefixed_boundaries(monkeypatch):
    boundaries = [
        ("WITHHOLDING_ITEMS", "HO_RENUMBER_FROM", date(2019, 1, 1)),
        ("FILING_DUTY", "FILING_DUTY_FROM", date(2026, 1, 1)),
        ("LOCAL_RATE_SPECIAL", "RATE_SPECIAL_FROM", date(2021, 1, 1)),
        ("PROOF_DOCUMENTS", "PROOF_DOC_FROM", date(2023, 1, 1)),
        ("TRANSFER_PRICING_REFORM", "ICTCA_NEW_FROM", date(2021, 1, 1)),
        ("CLAIM_START", "CLAIM_11TH_FROM", date(2018, 12, 1)),
        ("CLAIM_LATE_CAUSE", "CLAIM_LATE_CAUSE_FROM", date(2020, 1, 1)),
        ("SERVICE_EXEMPT_APPLICATION", "EXEMPT_APP_SERVICE_FROM", date(2026, 1, 1)),
    ]
    for table_name, _, _ in boundaries:
        first, *rest = TABLES[table_name]
        split = first.start + DAY
        prefixed = (replace(first, end=split), replace(first, start=split), *rest)
        monkeypatch.setattr(rules, table_name, prefixed)
    return boundaries


def test_shared_boundaries_with_an_extra_first_row(prefixed_boundaries):
    # 모듈을 따로 읽어 이미 계산해 둔 상수가 행 번호 의존을 가리지 않게 한다.
    consumer = run_path(royalty_withholding.__file__, run_name=royalty_withholding.__name__)
    interest = run_path(interest_withholding.__file__, run_name=interest_withholding.__name__)
    interest_boundaries = {"HO_RENUMBER_FROM", "FILING_DUTY_FROM", "RATE_SPECIAL_FROM", "PROOF_DOC_FROM", "ICTCA_NEW_FROM"}
    for table_name, name, expected in prefixed_boundaries:
        assert consumer[name] == expected
        assert row_on(expected, getattr(rules, table_name)).start == expected
        if name in interest_boundaries:
            assert interest[name] == expected


@pytest.mark.parametrize(("start", "item", "marker", "facts"), [
    (date(2018, 12, 1), None, "다음 달 11일부터", {}),
    (date(2020, 1, 1), None, "그 사유를 안 날부터 3개월", {}),
    (date(2023, 1, 1), "신청 절차", "실질귀속자임을 증명하는 서류", {}),
    (date(2026, 1, 1), None, "지급일이 속하는 연도의 다음 연도 2월 말일", {}),
    (date(2026, 1, 1), "신청 절차 대상 소득", "지급일·소득 발생일 모두",
     {"benefit": "비과세·면제", "income_kind": "인적용역", "accrual_date": "2026-01-01"}),
])
def test_treaty_boundaries_with_an_extra_first_row(prefixed_boundaries, start, item, marker, facts):
    # 조약 안내는 공유 상수를 함수를 호출할 때 읽으므로 전날·당일 응답으로 확인한다.
    module = run_path(treaty_benefit.__file__, run_name=treaty_benefit.__name__)
    for day in (start - DAY, start):
        result = module["guide"](day.isoformat(), "외국법인", today="2026-12-31", **facts)
        wording = "\n".join(result["절차"]) if item is None else judgment(result, item)["사유"]
        assert (marker in wording) == (day == start)


@pytest.mark.parametrize("name", ["DOMESTIC_RATE", "US_GENERAL", "US_COPYRIGHT"])
def test_undated_decision_tree_has_one_value_in_supported_range(name):
    first, last = royalty_withholding.DATE_MIN, royalty_withholding.DATE_MAX
    table = TABLES[name]
    overview_value = row_on(last, table).value
    for row in table:
        if row.start <= last and (row.end is None or row.end > first):
            assert row.value == overview_value, (
                f"{name}의 지급일별 값이 달라졌습니다. royalty_withholding._decision_tree의 "
                "지급일 없는 개요에 기준일 문구를 넣거나 적용 행을 나열하세요."
            )


def test_statement_rate_cites_the_articles_for_each_payment_period():
    for table in (rules.STATEMENT_RATE, rules.CORP_STATEMENT_ARTICLE, rules.PERSONAL_STATEMENT_ARTICLE):
        for row in table:
            day = row.start
            corp = row_on(day, rules.CORP_STATEMENT_ARTICLE).article
            personal = row_on(day, rules.PERSONAL_STATEMENT_ARTICLE).article
            assert row_on(day, rules.STATEMENT_RATE).article == f"{corp}·{personal}"
    assert row_on(date.min, rules.STATEMENT_EXEMPT_LIMIT).article == "구 국제조세조정에 관한 법률 제11조제1항"


def test_statement_exemption_before_amount_limit():
    old = row_on(date(2020, 12, 31), rules.STATEMENT_EXEMPT_LIMIT)
    new = row_on(date(2021, 1, 1), rules.STATEMENT_EXEMPT_LIMIT)
    assert old.article == "구 국제조세조정에 관한 법률 제11조제1항"
    assert new.article == "법 제16조제2항"
    assert row_on(date(2022, 12, 31), rules.STATEMENT_EXEMPT_LIMIT) is new
    assert old.value is None and new.value is None


def ask(day, **facts):
    return royalty_withholding_guide(payment_date=day.isoformat(), **facts)


def judgment(result, item):
    return next(j for j in result["판정"] if j["항목"] == item)


# 지급일만으로 드러나는 변화. 각 날짜와 기대 문구를 표와 독립적으로 고정한다.
STATEMENT = "절차 — 지급명세서"
PENALTY = "절차 — 미이행 가산세"
CLAIM = "절차 — 경정청구"
TP = "이전가격"
CASES = [
    ("SERVICE_RATE", "2017-01-01", "국내 세율", "사유", "이 지급일에는 없음", "소득이면 100분의 3", {"licensed": ["용역"]}),
    ("WITHHOLDING_ITEMS", "2019-01-01", "국내 세율", "근거", "제98조제1항제3호", "제98조제1항제6호", {}),
    ("SOURCE_ITEM_C", "2020-01-01", "국내원천", "근거", "단서 후문", "다목", {"licensed": ["특허"]}),
    ("LOCAL_RATE_SPECIAL", "2021-01-01", "지방소득세", "근거", "구 국제조세조정에 관한 법률 제29조제1항", "법인세법 제98조의7제1항", {}),
    ("SUBSTANCE_ARTICLE", "2021-01-01", "절차 — 실질귀속자", "근거", "구 국제조세조정에 관한 법률 제2조의2", "국제조세조정에 관한 법률 제3조", {}),
    ("PROOF_DOCUMENTS", "2023-01-01", "절차 — 제한세율 적용신청서", "사유", "제한세율 적용신청서(실질귀속자", "제한세율 적용신청서와 실질귀속자", {}),
    ("FILING_DUTY", "2026-01-01", "절차 — 신청서 세무서 제출", "판정", "해당 없음", "확인 필요", {}),
    ("SERVICE_EXEMPT_APPLICATION", "2026-01-01", "국내원천(용역)", "사유", "인적용역소득을 비과세·면제신청 대상에서 제외", "인적용역소득은 비과세·면제신청서 대상", {"licensed": ["용역"], "services_performed_in_korea": True}),
    ("CLAIM_START", "2018-12-01", CLAIM, "사유", "늦어도 2023.11.30.", "2023.12.31.까지 시행본 문언", {}),
    ("CLAIM_START", "2024-01-01", CLAIM, "사유", "2023.12.31.까지 시행본 문언", "다음 달 11일부터 5년 이내.", {}),
    ("CLAIM_LATE_CAUSE", "2020-01-01", CLAIM, "사유", "세율 오류 정정·후발적 사유 청구", "후발적 사유는 안 날부터 3개월", {}),
    ("STATEMENT_RATE", "2017-01-01", STATEMENT, "사유", "지급금액의 2%(기한 후 3개월 이내 제출 1%)", "지급금액의 1%(기한 후 3개월 이내 제출 0.5%)", {}),
    ("STATEMENT_RATE", "2018-01-01", STATEMENT, "근거", "법률 제14386호 부칙 제1조 단서·제6조", None, {}),
    ("CORP_STATEMENT_ARTICLE", "2018-01-01", STATEMENT, "근거", "법인세법 제76조제7항제1호(2018.12.31.", "법인세법 제75조의7제1항제1호가목(", {}),
    ("CORP_STATEMENT_ARTICLE", "2019-01-01", STATEMENT, "근거", "2019.1.1. 전에 개시한 사업연도에는", None, {}),
    ("PERSONAL_STATEMENT_ARTICLE", "2019-01-01", STATEMENT, "근거", "소득세법 제81조제1항제1호(2019.12.31.", "소득세법 제81조의11제1항제1호가목(", {"recipient_type": "개인"}),
    ("PERSONAL_STATEMENT_ARTICLE", "2020-01-01", STATEMENT, "근거", "2019년 발생 소득분은", None, {"recipient_type": "개인"}),
    ("PENALTY_NAME", "2021-01-01", PENALTY, "사유", "원천징수납부 등 불성실가산세(", "원천징수 등 납부지연가산세: 미납", {}),
    ("PENALTY_CAP", "2020-01-01", PENALTY, "사유", "10% 한도(2019.12.31.", "전체는 50% 한도", {}),
    ("PENALTY_PERIOD", "2026-12-01", PENALTY, "사유", None, "납부고지일의 전날(납부고지일 전에 납부했으면 그 납부일)까지", {}),
    ("LOCAL_PENALTY", "2017-01-01", PENALTY, "사유", None, "2017.1.1.~3.27. 지급분의 납부기한", {}),
    ("LOCAL_PENALTY", "2017-03-01", PENALTY, "사유", None, "2017.3.1.~3.27. 지급분은 납부기한", {}),
    ("LOCAL_PENALTY", "2017-03-28", PENALTY, "근거", "지방세기본법 제53조의5", "지방세기본법 제56조", {}),
    ("CUSTOMS_MIXED_ROYALTIES", "2021-01-01", "관세 과세가격", "사유", "권리사용료의 산출에 필요한 세부사항", "관련된 권리사용료만큼만 가산", {}),
    ("TRANSFER_PRICING_REFORM", "2021-01-01", TP, "근거", "구 국제조세조정에 관한 법률 제4조·제9조·제11조", "국제조세조정에 관한 법률 제7조·제13조·제16조", {}),
    ("INTANGIBLE_METHOD", "2019-02-12", TP, "사유", "그 전 시행본에는 없음", "이익분할방법을 우선 적용", {}),
    ("STATEMENT_EXEMPT_LIMIT", "2023-01-01", TP, "사유", None, "1억원 이하 기준은 충족(경계값 포함)", {"amount_krw": 100_000_000}),
    ("EDITION_WARNING", "2026-01-01", None, "기준일 주의", "시행본으로 대조해 나눈 것", None, {}),
]


def test_every_table_has_boundary_cases():
    # 한 행이라 개정 경계가 없는 표는 첫 지급일의 값으로 확인한다.
    single_row_tests = {
        "DOMESTIC_RATE": test_domestic_rate_and_local_share_at_first_payment,
        "US_GENERAL": test_guide_treaty_caps_at_first_payment,
        "US_COPYRIGHT": test_guide_treaty_caps_at_first_payment,
    }
    for name in single_row_tests:
        assert len(TABLES[name]) == 1, f"{name} 개정 행의 경계를 CASES에 추가하세요."
    separately_tested = {
        **single_row_tests,
        # 지급일에 관계없이 모든 경과기간을 함께 보여 준다.
        "PENALTY_DAILY_INTEREST": test_guide_shows_all_overdue_interest_periods_regardless_of_payment,
    }
    assert all(callable(test) and test.__name__.startswith("test_") for test in separately_tested.values())
    covered = {case[0] for case in CASES}
    assert covered == TABLES.keys() - separately_tested.keys()
    assert separately_tested.keys() <= TABLES.keys()


@pytest.mark.parametrize("case", CASES, ids=[f"{c[0]}-{c[1]}" for c in CASES])
def test_guide_payment_boundary(case):
    _, start, item, field, old, new, facts = case
    day = date.fromisoformat(start)
    results = (ask(d, **facts) for d in (day - DAY, day))
    before, after = (result.get(field, "") if item is None else judgment(result, item)[field] for result in results)
    if old is not None:
        assert old in before and old not in after
    if new is not None:
        assert new not in before and new in after


def test_guide_service_date_and_advance_payment():
    facts = {"licensed": ["용역"], "services_performed_in_korea": False}
    before, after = date(2016, 12, 31), date(2017, 1, 1)
    for paid in (before, after):
        old, new = (ask(paid, services_provided_on=d.isoformat(), **facts)["결정"] for d in (before, after))
        assert old["구분"] == "0%" and "조약이 국내 발생으로 봄: 3%" in new["가능한 결과"][1]
        assert any("선급(지급일" in premise for premise in new["전제"]) == (paid == before)
    assert ask(before, **facts)["결정"]["구분"] == "0%"
    assert ask(after, **facts)["결정"]["구분"] == "확인 필요"


def test_guide_application_date_with_same_payment():
    def duty(received):
        return judgment(ask(date(2026, 1, 2), application_date=received), "절차 — 신청서 세무서 제출")["판정"]

    assert duty("2025-12-31") == "의무 없음으로 읽힘"
    assert duty("2026-01-01") == "제출 의무"


@pytest.mark.parametrize(("year", "field", "marker"), [
    (2021, "근거", "국제조세조정에 관한 법률 제7조·제13조·제16조"),
    (2023, "사유", "1억원 이하 기준은 충족(경계값 포함)"),
])
def test_guide_non_calendar_fiscal_start(year, field, marker):
    # 4월 개시 사업연도는 개정 연도의 3월 31일과 4월 1일 사이에 바뀐다.
    facts = {"fiscal_start_month": 4, "amount_krw": 100_000_000}
    assert marker not in judgment(ask(date(year, 3, 31), **facts), TP)[field]
    assert marker in judgment(ask(date(year, 4, 1), **facts), TP)[field]


def test_guide_edition_warning():
    assert "기준일 주의" in ask(date(2025, 12, 31))
    assert "기준일 주의" not in ask(date(2026, 1, 1))


@pytest.mark.parametrize(("kind", "rate", "article"), [("특허", 15.0, "제14조(1)"), ("저작권", 10.0, "제14조(2)")])
def test_guide_treaty_caps_at_first_payment(monkeypatch, kind, rate, article):
    monkeypatch.setattr(ntis, "withholding_rates", lambda *_: {})
    facts = dict(recipient_country="미국", licensed=[kind], used_in_korea=True, beneficial_owner_confirmed=True,
                 application_before_payment=True, attributable_to_korean_pe=False)
    assert ask(date(2015, 12, 31), **facts)["오류 종류"] == "범위 밖"
    result = ask(date(2016, 1, 1), **facts)["결정"]
    assert result["법인세율(%)"] == rate
    assert any(f"Q5 한미 조세조약 {article}:" in step for step in result["경로"])


@pytest.mark.parametrize("day", [date(2019, 2, 12), date(2022, 2, 15)])
def test_guide_shows_all_overdue_interest_periods_regardless_of_payment(day):
    schedule = "1일 1만분의 3(2019.2.11.까지의 기간) → 1일 10만분의 25(2019.2.12.~2022.2.14.) → 1일 10만분의 22(2022.2.15. 이후)"
    for payment in (day - DAY, day):
        assert schedule in judgment(ask(payment), PENALTY)["사유"]


def test_domestic_rate_and_local_share_at_first_payment():
    facts = {"licensed": ["용역"], "services_performed_in_korea": True}
    assert ask(date(2015, 12, 31), **facts)["오류 종류"] == "범위 밖"
    decision = ask(date(2016, 1, 1), **facts)["결정"]
    assert (decision["법인세율(%)"], decision["지방소득세율(%)"], decision["합계(%)"]) == (20, 2, 22)


def test_domestic_rate_text_uses_the_row_for_the_payment(monkeypatch):
    day = date(2025, 1, 1)
    original = row_on(day, rules.DOMESTIC_RATE)
    amended = replace(original, start=day, value=rules.DomesticRate(18, 0.15))
    monkeypatch.setattr(rules, "DOMESTIC_RATE", (replace(original, end=day), amended))
    for payment, expected in ((day - DAY, "20% + 지방 2%"), (day, "18% + 지방 2.7%")):
        result = ask(payment, licensed=["용역"])
        assert f"국내 수행: 국내법 {expected}" in result["결정"]["가능한 결과"]
        assert any(expected in step for step in result["결정 트리"])
