"""cfc_requirements_guide — 부칙 6개 × 사업연도·신고일 대조표(기계 대조).

부칙(저장 원문·법제처 조회로 확인):
- 법률 제17651호 부칙 제25조: 2021.1.1. 전에 개시한 사업연도분 수동소득은 종전 제17조의3제2항
- 법률 제18588호 부칙 제4조: 제27조제1항·제3항 개정규정은 2022.1.1. 이후 개시하는 과세연도분부터(최고세율 70% 이하)
- 대통령령 제32423호 부칙 제2조: 이 영은 2022.1.1. 이후 개시하는 과세연도부터(시행령 제61조 3개 사업연도 연평균)
- 법률 제19191호 부칙 제3조·제4조: 제28조제3호·제29조제2항제2호 개정규정은 2023.1.1. 이후 신고분부터
- 대통령령 제34264호 부칙 제2조: 시행령 제64조제5항은 2024.2.29.이 속하는 과세연도부터
- 법률 제22146호 부칙 제2조: 제27조제1항제1호(15% 미만)는 2027.1.1. 이후 신고분부터
제31조: 배당간주금액은 사업연도 종료일 다음 날부터 60일이 되는 날이 속하는 내국인 과세연도의 익금 — 신고일을 넣지 않으면 year+2년 신고로 본다.
"""
import asyncio

import pytest

from korean_tax_mcp import cfc_requirements as C

BASE = dict(related_party=True, ownership_with_related_ratio=0.5)
FIXED = dict(has_fixed_facility=True, self_managed=True, mainly_local_business=True)


def _v(r, item):
    return next((x["판정"] for x in r["판정"] if x["항목"] == item), None)


def _why(r, item):
    return next(x["사유"] for x in r["판정"] if x["항목"] == item)


# (사업연도 개시연도, 신고일, 저세율 기준) — 법률 제18588호 부칙 제4조 × 법률 제22146호 부칙 제2조
LOW_TAX_TABLE = [
    (2019, None, "15% 이하"),
    (2021, "2022-03-31", "15% 이하"),
    (2021, "2027-02-01", "15% 미만"),          # 기한후신고 — 신고일로 가름
    (2022, "2024-03-31", "70%"),
    (2024, None, "70%"),                       # 역년이면 2026 신고
    (2024, "2027-01-01", "15% 미만"),
    (2025, "2026-12-31", "70%"),
    (2025, None, "15% 미만"),                  # 역년이면 2026 과세연도분, 2027 신고
    (2026, None, "15% 미만"),
    (2027, None, "15% 미만"),
]


@pytest.mark.parametrize("year,filed,rule", LOW_TAX_TABLE)
def test_low_tax_rule_by_year_and_filing(year, filed, rule):
    r = C.guide(year, filing_date=filed, burden_ratio=0.149, **BASE)
    why = _why(r, "저세율")
    assert rule in why
    if rule == "15% 미만":
        assert _v(r, "저세율") == "해당" and "제22146호 부칙 제2조" in why
    elif rule == "70%":
        assert _v(r, "저세율") == "확인 필요" and "제18588호 부칙 제4조" in why and "cfc_deemed_dividend" in why
    else:
        assert _v(r, "저세율") == "해당"
    if filed is None:
        assert any("신고일(filing_date)을 넣지 않아" in c and f"신고 {year + 2}년" in c for c in r["확인 필요"])


def test_low_tax_boundaries():
    assert _v(C.guide(2027, burden_ratio=0.15, **BASE), "저세율") == "해당 없음"     # 15% 미만
    assert _v(C.guide(2021, burden_ratio=0.15, filing_date="2022-03-31", **BASE), "저세율") == "해당"   # 15% 이하
    assert _v(C.guide(2021, burden_ratio=0.1501, filing_date="2022-03-31", **BASE), "저세율") == "해당 없음"


# 대통령령 제32423호 부칙 제2조 — 실제발생소득 산정 기간
@pytest.mark.parametrize("year,how", [(2021, "해당 사업연도"), (2022, "최근 3개 사업연도 연평균"), (2026, "최근 3개 사업연도 연평균")])
def test_small_income_by_year(year, how):
    r = C.guide(year, actual_income=200_000_000, **BASE)
    assert _v(r, "소액 배제") == "해당" and how in _why(r, "소액 배제")
    assert _v(C.guide(year, actual_income=200_000_001, **BASE), "소액 배제") == "해당 없음"
    assert ("current_year_income" in r["계산 다음 단계"]["인자"]) == (year <= 2021)
    assert "배당간주 적용 배제" in r["결론"]


def test_small_income_short_year_and_old_years():
    r = C.guide(2024, actual_income=100_000_000, months=6, **BASE)
    assert _v(r, "소액 배제") == "해당" and "1년 미만" in _why(r, "소액 배제")
    assert _v(C.guide(2024, actual_income=100_000_001, months=6, **BASE), "소액 배제") == "해당 없음"
    assert _v(C.guide(2020, actual_income=1, **BASE), "소액 배제") == "확인 필요"     # 구 제18조는 대조 안 함


# 법률 제19191호 부칙 제3조 × 대통령령 제34264호 — 해외지주회사
HOLD = dict(holding_main_business=True, subsidiaries_held_6_months=True, subsidiary_requirements_met=True)


@pytest.mark.parametrize("year,filed,ratio,verdict,old_rule", [
    (2021, "2022-03-31", 0.95, "확인 필요", True),     # 2023 전 신고 — 개정 전 제28조제3호, 비율은 그때 시행령
    (2021, None, 0.95, "확인 필요", False),            # 역년이면 2023 신고 — 개정 후, 다만 90%는 2024.2.29. 시행
    (2022, None, 0.95, "해당", False),                 # 2024.3. 신고
    (2024, "2026-03-31", 0.89, "해당 없음", False),
    (2024, "2026-03-31", 0.90, "해당", False),
])
def test_holding_company(year, filed, ratio, verdict, old_rule):
    r = C.guide(year, filing_date=filed, holding_income_ratio=ratio, **HOLD, **BASE)
    assert _v(r, "해외지주회사") == verdict
    assert any("2023.1.1. 전 신고분은 개정 전 제28조제3호" in c for c in r["확인 필요"]) == old_rule
    if verdict != "확인 필요":
        assert r["계산 다음 단계"]["인자"]["holding_company_exemption"] is (verdict == "해당")
    assert any("제34264호 부칙 제2조" in c for c in r["확인 필요"]) == (year >= 2023)


def test_holding_missing_element():
    r = C.guide(2024, holding_main_business=True, subsidiaries_held_6_months=False, **BASE)
    assert _v(r, "해외지주회사") == "해당 없음" and r["계산 다음 단계"]["인자"]["holding_company_exemption"] is False


# 제28조제2호·제29조 — 고정시설 배제와 예외적 적용
def test_fixed_facility_and_reapplication():
    r = C.guide(2024, **FIXED, **BASE)
    assert _v(r, "고정시설·실제 사업") == "해당" and r["계산 다음 단계"]["인자"]["fixed_facility_active_business"] is True
    r = C.guide(2024, has_fixed_facility=False, self_managed=True, mainly_local_business=True, **BASE)
    assert _v(r, "고정시설·실제 사업") == "해당 없음" and r["계산 다음 단계"]["인자"]["fixed_facility_active_business"] is False
    r = C.guide(2026, burden_ratio=0.1, actual_income=10**9, **FIXED, **BASE, passive_main_business=True)
    assert _v(r, "예외적 적용(주된 사업)") == "해당" and r["결론"].startswith("배당간주 대상")
    r = C.guide(2026, burden_ratio=0.1, actual_income=10**9, **FIXED, **BASE, listed_industry="도매업", listed_industry_share=0.8,
                listed_industry_related_share=0.9, same_country_unrelated_sales_share=0.6)
    assert _v(r, "예외적 적용(업종)") == "해당 없음"                       # 제29조제1항 단서
    r = C.guide(2026, burden_ratio=0.1, actual_income=10**9, **FIXED, **BASE, listed_industry="부동산업", listed_industry_share=0.51, listed_industry_related_share=0.5)
    assert _v(r, "예외적 적용(업종)") == "해당 없음"                       # 둘 다 50% 초과여야
    args = r["계산 다음 단계"]["인자"]
    assert args["listed_industry"] == "부동산업" and args["listed_industry_share"] == 0.51


# 제29조제2항 × 법률 제19191호 부칙 제4조·제17651호 부칙 제25조 — 수동소득
@pytest.mark.parametrize("year,filed,new", [(2021, "2022-03-31", False), (2021, None, True), (2024, None, True)])
def test_passive_income(year, filed, new):
    r = C.guide(year, filing_date=filed, burden_ratio=0.1, actual_income=10**9, **FIXED, **BASE, passive_main_business=False,
                passive_income=60, total_revenue=1000, passive_excluded_dividends=10)
    assert _v(r, "수동소득") == "해당 없음"                               # (60-10)/1000 = 5% — 초과가 아님
    joined = " ".join(r["확인 필요"])
    assert ("금융·보험업 법인이 그 업으로 보유한" in joined) == new and ("사업에 직접 쓰는 임대 자산만 뺌" in joined) == (not new)
    r = C.guide(year, filing_date=filed, burden_ratio=0.1, actual_income=10**9, **FIXED, **BASE, passive_main_business=False,
                passive_income=61, total_revenue=1000, passive_excluded_dividends=10)
    assert _v(r, "수동소득") == "해당"


def test_old_years_point_to_old_articles():
    r = C.guide(2020, burden_ratio=0.1, **BASE)
    joined = " ".join(r["확인 필요"])
    assert "구 제17조~제18조의2" in joined and "제17651호 부칙 제25조" in joined
    assert _v(r, "고정시설·실제 사업") is None


def test_requirements_fail_and_pass():
    assert C.guide(2027, burden_ratio=0.1, related_party=False, ownership_with_related_ratio=0.5)["결론"].startswith("배당간주 대상 아님")
    assert C.guide(2027, burden_ratio=0.1, related_party=True, ownership_with_related_ratio=0.0999)["결론"].startswith("배당간주 대상 아님")
    r = C.guide(2027, burden_ratio=0.1, actual_income=10**9, has_fixed_facility=False, self_managed=True, mainly_local_business=True, **BASE)
    assert r["결론"].startswith("배당간주 대상") and r["계산 다음 단계"]["도구"] == "계산 MCP cfc_deemed_dividend"


def test_overview_and_errors():
    o = C.guide()
    assert len(o["부칙별 적용 시점"]) == 6 and "확인 시행본" in o
    assert "error" in C.guide(2015) and "error" in C.guide(2028)
    assert "error" in C.guide(2024, filing_date="2024-13-01")
    assert "error" in C.guide(2024, listed_industry="제조업")


def test_calc_argument_names_match_calc_tool():
    # 계산 MCP cfc_deemed_dividend의 인자 이름(0.102.x)과 같은 이름만 넘긴다
    calc_params = {"year", "pretax_incomes", "taxes_paid", "ownership_chains", "ownership_with_related_ratio", "related_party", "months", "fy_end",
                   "distributable", "fixed_facility_active_business", "holding_company_exemption", "listed_industry", "listed_industry_share",
                   "listed_industry_related_share", "same_country_unrelated_sales_share", "passive_main_business", "passive_income",
                   "passive_excluded_dividends", "total_revenue", "current_year_income", "filing_date"}
    r = C.guide(2021, filing_date="2022-03-31", burden_ratio=0.1, actual_income=10**9, months=11, **FIXED, **BASE, **HOLD, holding_income_ratio=0.5,
                listed_industry="도매업", listed_industry_share=0.6, listed_industry_related_share=0.6, same_country_unrelated_sales_share=0.1,
                passive_main_business=False, passive_income=1, total_revenue=10, passive_excluded_dividends=0)
    nxt = r["계산 다음 단계"]
    assert set(nxt["인자"]) <= calc_params and set(nxt["채울 인자"]) <= calc_params
    assert set(C.CALC_DEFAULTS) <= calc_params
    assert nxt["기본값으로 계산되는 칸"] == ["holding_company_exemption=False"]   # 2022 신고분 소득금액비율은 그때 시행령 미대조 → 판정 보류
    # 판정하지 못한 요건 칸은 계산 MCP 기본값으로 계산된다는 것을 알린다
    bare = C.guide(2024)["계산 다음 단계"]["기본값으로 계산되는 칸"]
    assert bare == ["related_party=True", "fixed_facility_active_business=False", "holding_company_exemption=False", "passive_main_business=False"]


def test_conclusion_does_not_run_ahead_of_rows():
    full = dict(burden_ratio=0.1, actual_income=10**9, **FIXED, **BASE)
    # 제29조제1항이 미판정이면 수동소득만 '해당'이어도 '수동소득에만'으로 단정하지 않음
    r = C.guide(2026, **full, passive_income=100, total_revenue=1000)
    assert _v(r, "수동소득") == "해당" and r["결론"].startswith("확인 필요")
    r = C.guide(2026, **full, passive_main_business=False, listed_industry="해당 없음", passive_income=100, total_revenue=1000)
    assert r["결론"].startswith("수동소득에만")
    # 제28조제1호·제3호 배제는 제29조로 되살아나지 않음 — 미판정이면 확인 필요
    r = C.guide(2026, burden_ratio=0.1, **FIXED, **BASE, passive_main_business=True)
    assert _v(r, "예외적 적용(주된 사업)") == "해당" and r["결론"].startswith("확인 필요")
    r = C.guide(2026, **full, passive_main_business=True, holding_main_business=True)
    assert _v(r, "해외지주회사") == "확인 필요" and r["결론"].startswith("확인 필요")
    # 업종만 넣고 주된 사업을 안 넣으면 제29조제1항제2호를 아직 안 본 것 — 배제로 끝내지 않음
    r = C.guide(2026, **full, listed_industry="부동산업", listed_industry_share=0.4, listed_industry_related_share=0.9, passive_income=0, total_revenue=10)
    assert r["결론"].startswith("확인 필요") and any("passive_main_business" in c for c in r["확인 필요"])
    r = C.guide(2026, **full, passive_main_business=False, listed_industry="부동산업", listed_industry_share=0.4, listed_industry_related_share=0.9, passive_income=0, total_revenue=10)
    assert r["결론"].startswith("배당간주 적용 배제") and "제28조제2호" in r["결론"]
    assert "listed_industry" not in C.guide(2026, **full, listed_industry="해당 없음")["계산 다음 단계"]["인자"]


def test_professional_services_exclusion_text():
    r = C.guide(2026, burden_ratio=0.1, actual_income=10**9, **FIXED, **BASE, listed_industry="전문·과학·기술 서비스업", listed_industry_share=0.6, listed_industry_related_share=0.6)
    assert "건축 기술, 엔지니어링 및 관련 기술 서비스업은 제외" in _why(r, "예외적 적용(업종)")


def test_old_years_do_not_conclude_from_unverified_rows():
    r = C.guide(2019, burden_ratio=0.1, related_party=False, ownership_with_related_ratio=0.05)
    assert _v(r, "특수관계") == "확인 필요" and _v(r, "10% 보유") == "확인 필요" and r["결론"].startswith("확인 필요")
    assert C.guide(2019, burden_ratio=0.2, **BASE)["결론"].startswith("배당간주 대상 아님")      # 15% 이하 문구는 대조함


def test_more_boundaries():
    assert _v(C.guide(2024, related_party=True, ownership_with_related_ratio=0.10), "10% 보유") == "해당"
    # 해외지주회사 개정 문언: 2023.1.1. 이후 신고분
    old = lambda d: any("2023.1.1. 전 신고분은 개정 전 제28조제3호" in c for c in C.guide(2021, filing_date=d, holding_income_ratio=0.95, **HOLD, **BASE)["확인 필요"])
    assert old("2022-12-31") and not old("2023-01-01")
    # 소득금액비율 90%: 2024.2.29. 시행
    hv = lambda d: _v(C.guide(2022, filing_date=d, holding_income_ratio=0.95, **HOLD, **BASE), "해외지주회사")
    assert hv("2024-02-28") == "확인 필요" and hv("2024-02-29") == "해당"
    # 도매업 단서: 50% 초과여야
    w = lambda x: _v(C.guide(2026, burden_ratio=0.1, actual_income=10**9, **FIXED, **BASE, listed_industry="도매업", listed_industry_share=0.8,
                             listed_industry_related_share=0.9, same_country_unrelated_sales_share=x), "예외적 적용(업종)")
    assert w(0.5) == "해당" and w(0.5001) == "해당 없음"


def test_listed_industry_values_match_calc_engine():
    # 계산 MCP engine은 가운뎃점(·) 글자만 받는다 — 쉼표 표기는 '허용값 밖' 오류
    assert C.INDUSTRIES == ("도매업", "금융 및 보험업", "부동산업", "전문·과학·기술 서비스업", "사업시설관리·사업지원·임대서비스업")
    assert all("," not in x for x in C.INDUSTRIES)


def test_tool_registered():
    from korean_tax_mcp.server import mcp
    tools = {t.name: t for t in asyncio.run(mcp.list_tools())}
    assert "cfc_requirements_guide" in tools
    assert len(" ".join(tools["cfc_requirements_guide"].description.split())) < 700     # 파이썬 판마다 설명 들여쓰기 처리가 달라 공백을 접어 잼
