"""기준일 시행본, 요건의 경계, 계산 인계를 보관 원문과 대조한다."""
import asyncio
import hashlib
import json
import re
from bisect import bisect_right
from datetime import date, timedelta
from pathlib import Path

import pytest

from korean_tax_mcp import local_business_tax as local, majority_shareholder
from korean_tax_mcp.server import mcp
from scripts.pack_local_business_tax import build

FIX = Path(__file__).parent / "fixtures"
ORIGINALS = json.loads((FIX / "local_business_tax_law_articles.json").read_text())
CALENDARS = json.loads((FIX / "editions.json").read_text())
CALC = json.loads((FIX / "calc_tool_inputs.json").read_text())["tools"]
START, END = date(2016, 1, 1), date(2027, 12, 31)


def days():
    for offset in range((END - START).days + 1):
        yield (START + timedelta(days=offset)).isoformat()


def findings(result):
    return {r["요건"]: r for r in result["요건별 판정"]}


def payroll(month, **facts):
    return local.guide("종업원분", pay_month=month, **facts)


def business(day, **facts):
    return local.guide("사업소분", base_date=day, **facts)


def wording(text):
    return re.sub(r"[\s\u2500-\u257f]+", "", text)


def test_all_dates_select_the_calendar_edition_and_quote_received_text():
    assert build() == local._archive()
    by_article = {}
    for r in ORIGINALS:
        name = r["법령"] + " " + r["조"]
        by_article.setdefault(name, {})[r["판 시행일"]] = r
    calendars = {name: sorted({r[0] for r in rows}) for name, rows in CALENDARS.items()}
    received = {name: sorted(rows) for name, rows in by_article.items()}
    for day in days():
        compact = day.replace("-", "")
        cases = [(business(day), {local.PLACE, local.PAYER}),
                 (payroll(day[:7], pay_date=day), {local.PLACE, local.PAYER, local.STAFF, local.PAY,
                                                  local.EXEMPT, local.AVERAGE, local.SME, local.COUNT}),
                 (local.guide("법인지방소득세 안분", fiscal_start=day), {local.SITES})]
        for result, expected in cases:
            basis = result["판정 근거(행위시점)"]
            assert [r["기준 날짜"] for r in basis] == [day] * len(expected)
            assert {r["근거"] for r in basis} == expected
            for row in basis + result["요건별 판정"]:
                article = re.match(r".*? 제\d+조(?:의\d+)?", row["근거"]).group()
                archive = by_article[article]
                calendar = calendars[article.rsplit(" ", 1)[0]]
                edition = calendar[bisect_right(calendar, compact) - 1]
                assert row["적용 시행본"].replace("-", "") == edition
                if edition in archive:
                    reference = archive[edition]
                    assert row["확인 방법"] == "기준일 시행본 원문 확인"
                else:
                    dates = received[article]
                    split = bisect_right(dates, edition)
                    before, after = archive[dates[split - 1]], archive[dates[split]]
                    assert wording(before["본문"]) == wording(after["본문"])
                    assert row["확인 방법"].startswith("이분 탐색")
                    reference = before
                assert "대조 범위" not in row
                assert reference["판 시행일"] == row["같은 문언 판"].replace("-", "")
                assert reference["원문 위치"] == row["원문 위치"]
                assert row["원문 발췌"] and all(q and q in reference["본문"] for q in row["원문 발췌"])
            assert all(r["판정"] in {"충족", "미충족", "확인 필요"} for r in result["요건별 판정"])


def test_different_nonadjacent_sources_leave_findings_open(monkeypatch):
    archive = build()
    data = archive["조문"][local.AVERAGE]
    data["시행본"] = [data["시행본"][0], data["시행본"][-1]]
    data["시행본"][0]["다음 판과 같은 문언"] = False
    monkeypatch.setattr(local, "_archive", lambda: archive)
    result = payroll("2025-11", avg_monthly_payroll=1)
    source, = [r for r in result["판정 근거(행위시점)"] if r["근거"] == local.AVERAGE]
    assert source["적용 시행본"] is None and source["대조 시행본"] == "2016-01-01"
    assert all(s in source["대조 범위"] for s in ("2016-01-01", "2025-11-01", "2026-12-03"))
    assert findings(result)["종업원분 면세점"]["판정"] == "확인 필요"


def test_reform_and_individual_business_size():
    facts = dict(has_business_place=True, owner="법인", suspended_year=False)
    before, after = [business(d, **facts) for d in ("2020-12-31", "2021-01-01")]
    old = findings(before)
    assert {"구 균등분의 사업주 요건", "구 재산분 납세의무자"} <= old.keys()
    assert "재산분" in old["구 재산분 납세의무자"]["원문 발췌"][0] and "계산 다음 단계" not in before
    new = findings(after)["사업소분 납세의무자"]
    assert new["판정"] == "충족" and new["적용 시행본"] == "2021-01-01" and "② 사업소분" in new["원문 발췌"][0]
    assert before["판정 근거(행위시점)"][0]["원문 발췌"][1].startswith('2. "재산분"')
    assert after["계산 다음 단계"]["인자"] == {"kind": "사업소분", "year": 2021, "owner": "법인"}
    for size, outcome in ((True, "충족"), (False, "미충족"), (None, "확인 필요")):
        assert findings(business("2026-07-01", **{**facts, "owner": "개인"}, individual_scale_met=size))["사업소분 납세의무자"]["판정"] == outcome
    assert findings(business("2026-07-01", **{**facts, "suspended_year": True}))["사업소분 납세의무자"]["판정"] == "미충족"
    assert findings(business("2018-07-01", **facts))["구 재산분 납세의무자"]["판정"] == "확인 필요"
    assert findings(business("2019-07-01", **facts))["구 재산분 납세의무자"]["판정"] == "충족"


@pytest.mark.parametrize("month,ceiling", [("2016-01", 135_000_000), ("2019-12", 135_000_000),
                                           ("2020-01", 150_000_000), ("2024-12", 150_000_000),
                                           ("2025-01", 180_000_000), ("2027-12", 180_000_000)])
def test_exemption_at_threshold_and_one_won_above(month, ceiling):
    for average, outcome in ((ceiling, "충족"), (ceiling + 1, "미충족"), (None, "확인 필요")):
        assert findings(payroll(month, avg_monthly_payroll=average))["종업원분 면세점"]["판정"] == outcome


def test_sme_changes_and_box_drawing():
    before, after = [findings(payroll(m, sme=True, employees=50, special_start_month="2024-09"))
                     for m in ("2024-12", "2025-01")]
    special = "중소기업 신설·추가 고용 특례"
    assert (before[special]["판정"], after[special]["판정"]) == ("충족", "미충족")
    old_special = findings(payroll("2016-12", sme=True, hired_more=True, employees=50, special_start_month="2016-09"))
    assert old_special[special]["판정"] == "미충족"
    assert "50명을 초과하는 달만" not in before[special]["원문 발췌"][0]
    assert "50명을 초과하는 달만" in after[special]["원문 발췌"][0]
    assert all(r["중소기업 추가 고용"]["판정"] == "미충족" for r in (before, after))
    facts = dict(sme=True, hired_more=True, employees=51, prior_avg_employees=49)
    assert findings(payroll("2025-01", **facts))["중소기업 추가 고용"]["판정"] == "충족"
    assert findings(payroll("2025-01", **{**facts, "sme": None}))["중소기업 추가 고용"]["판정"] == "확인 필요"
    assert findings(payroll("2025-09", **facts, special_start_month="2024-09"))[special]["판정"] == "미충족"
    old, new = [findings(payroll(m))["중소기업 추가 고용"] for m in ("2016-12", "2017-01")]
    assert "직전 사업연도" in old["원문 발췌"][0] and "직전 연도" in new["원문 발췌"][0]
    articles = {r["판 시행일"]: r["본문"] for r in ORIGINALS if r["조"] == "제84조의5"}
    assert articles["20201229"] != articles["20210101"]
    assert wording(articles["20201229"]) == wording(articles["20210101"])


def test_employees_and_pay_exclusions_are_independent():
    facts = dict(has_business_place=True, pays_wages=True, employee_types=[
        "국외근무자", "임원", "일용", "국내 고용계약 종사자", "비과세 급여", "제외 항목 없는 근로소득 급여"])
    rows = findings(payroll("2025-12", **facts))
    assert rows["종업원분 납세의무자"]["판정"] == rows["종업원 범위(국내 고용계약 종사자)"]["판정"] == "충족"
    assert rows["종업원 범위(국외근무자)"]["판정"] == rows["급여총액 산입(비과세 급여)"]["판정"] == "미충족"
    assert rows["종업원 범위(일용)"]["판정"] == rows["종업원 범위(임원)"]["판정"] == "확인 필요"
    assert rows["급여총액 산입(제외 항목 없는 근로소득 급여)"]["판정"] == "충족"
    category = {"employee_types": ["출산전후휴가 급여"]}
    assert findings(payroll("2020-12", **category))["급여총액 산입(출산전후휴가 급여)"]["판정"] == "확인 필요"
    assert findings(payroll("2021-01", **category))["급여총액 산입(출산전후휴가 급여)"]["판정"] == "미충족"


def test_midmonth_amendment_can_be_resolved_with_actual_pay_date():
    result = payroll("2026-12")
    refs = [r for r in result["판정 근거(행위시점)"] if r["근거"] == local.PAY]
    assert [r["기준 날짜"] for r in refs] == ["2026-12-01", "2026-12-03"]
    assert "지역균형발전" in refs[0]["원문 발췌"][0] and "균형성장" in refs[1]["원문 발췌"][0]
    exact = payroll("2026-12", pay_date="2026-12-03")
    assert [r["적용 시행본"] for r in exact["판정 근거(행위시점)"] if r["근거"] == local.PAY] == ["2026-12-03"]


@pytest.mark.parametrize("kind,key,before,first,last", [
    ("사업소분", "base_date", "2020-12-31", "2021-01-01", "2027-12-31"),
    ("종업원분", "pay_month", "2024-12", "2025-01", "2027-12"),
    ("법인지방소득세 안분", "fiscal_start", "2022-12-31", "2023-01-01", "2027-12-31"),
])
def test_calculator_windows_and_required_arguments(kind, key, before, first, last):
    outside = local.guide(kind, **{key: before})
    assert "계산 다음 단계" not in outside and "지원 기간 밖" in str(outside["주의·한계"])
    for value in (first, last):
        result = local.guide(kind, **{key: value})
        step = result["계산 다음 단계"]
        args, fill = result["계산 MCP 입력"], result["채울 인자"]
        contract = CALC[step["도구"].split()[-1]]
        assert args == step["인자"] and fill == step["채울 인자"]
        assert set(args).isdisjoint(fill) and set(contract["required"]) <= set(args) | set(fill) <= set(contract["properties"])
        if key == "fiscal_start":
            assert {"small_sincere", "tax_base", "fiscal_end", "sites"} <= set(fill)
        else:
            assert args["kind"] in contract["properties"]["kind"]["enum"]


def test_site_facts_and_missing_facts():
    def allocate(**facts):
        return local.guide("법인지방소득세 안분", fiscal_start="2025-01-01", **facts)

    sites = [dict(name="본점", employees=2, floor_area=40), dict(name="지점", employees=1, floor_area=15)]
    for confirmed, verdict in ((True, "충족"), (False, "미충족"), (None, "확인 필요")):
        r = allocate(sites=sites, sites_confirmed=confirmed)
        assert findings(r)["안분 대상 사업장"]["판정"] == verdict
        assert "small_sincere" not in r["계산 MCP 입력"] and "영 제88조" in str(r["주의·한계"])
    assert allocate(sites=sites)["계산 MCP 입력"]["sites"] == sites
    for incomplete in ([], [dict(name="본점")]):
        assert "sites" in allocate(sites=incomplete)["채울 인자"]


@pytest.mark.parametrize("case", [
    {"kind": "종업원분", "pay_month": "2025-00"}, {"kind": "종업원분", "pay_month": "2025-1"},
    {"kind": "종업원분", "pay_month": "2025-01", "pay_date": "2025-02-01"},
    {"kind": "사업소분", "base_date": "2023-02-29"}, {"kind": "법인지방소득세 안분"},
    {"kind": "사업소분", "pay_month": "2025-01"},
])
def test_date_errors(case):
    assert local.guide(**case)["오류 종류"] == "입력"


def test_default_and_coverage(monkeypatch):
    monkeypatch.setattr(local.law, "today_date", lambda: date(2025, 12, 31))
    assert local.guide("사업소분")["기준일"] == "2025-07-01"
    for day in ("2015-12-31", "2028-01-01"):
        assert business(day)["오류 종류"] == "범위 밖"


def test_no_case_conclusions_outside_excerpts():
    def prose(obj):
        if isinstance(obj, str):
            yield obj
        elif isinstance(obj, dict):
            for key, value in obj.items():
                if key != "원문 발췌":
                    yield from prose(value)
        elif isinstance(obj, list):
            for item in obj:
                yield from prose(item)

    forbidden = re.compile(r"(?:과세|면세|감면|부과)(?:됩니다|합니다|된다|한다|하지 아니한다)|납세의무가 (?:있|없)다")
    for r in (business("2020-12-31"), business("2021-01-01"), payroll("2025-01", avg_monthly_payroll=0),
              local.guide("법인지방소득세 안분", fiscal_start="2025-01-01")):
        assert all(not forbidden.search(s) for s in prose(r))


@pytest.mark.parametrize("args", [
    dict(kind="사업소분", base_date="2026-07-01", owner="법인"),
    dict(kind="종업원분", pay_month="2026-07", employee_types=["비과세 급여"]),
    dict(kind="법인지방소득세 안분", fiscal_start="2026-01-01", sites=[dict(name="소득", employees=0, floor_area=10)]),
])
def test_english_wire_preserves_calc_arguments_and_quotes(args):
    response = asyncio.run(mcp.call_tool("local_business_tax_guide", {**args, "lang": "en"}))
    en = json.loads(response.content[0].text)
    ko = local.guide(**args)
    assert en["calculation_inputs"] == en["next_calculation"]["arguments"] == ko["계산 MCP 입력"]
    assert {r["verdict"] for r in en["requirement_findings"]} <= {"met", "not met", "needs confirmation"}
    for row, original in zip(en["local_tax_basis_at_event"], ko["판정 근거(행위시점)"]):
        assert row["source_excerpt"] == original["원문 발췌"]
        assert row["edition_with_matching_excerpt"] == original["같은 문언 판"]


def test_majority_shareholder_output_bytes_match_before_extraction():
    digest = hashlib.sha256()
    known = dict(listed=False, ratio_after=0.7, exercises_rights=True, related_parties=[], at_incorporation=False,
                 prior_majority=False, status_before="그 밖의 주주·유한책임사원")
    for day in days():
        for facts in ({}, known):
            result = majority_shareholder.guide(day, **facts)
            digest.update(json.dumps(result, ensure_ascii=False).encode())
    assert digest.hexdigest() == "b18e0085e8004d5f67fba51ca6af86e4fb0623983644e43bd1fda5429d086dde"


def test_calculator_field_lists_match_contract_and_reject_invalid_facts():
    resident = CALC["resident_tax_business"]["properties"]
    assert set(local.BUSINESS_FIELDS) | set(local.EMPLOYEE_FIELDS) == set(resident)
    assert set(local.CORPORATE_FIELDS) == set(CALC["corporate_local_income_tax"]["properties"])
    assert list(local.get_args(local.Owner)) == resident["owner"]["anyOf"][0]["enum"]
    for facts in ({"employees": -1}, {"avg_monthly_payroll": 0.5}, {"prior_avg_employees": float("nan")},
                  {"employee_types": ["확인 전"]}):
        assert payroll("2025-01", **facts)["오류 종류"] == "입력"
    for site in ({"name": ""}, {"name": "지점", "employees": -1}, {"name": "지점", "other": 0}):
        result = local.guide("법인지방소득세 안분", fiscal_start="2026-01-01", sites=[site])
        assert result["오류 종류"] == "입력"
