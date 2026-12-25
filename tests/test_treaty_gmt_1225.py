"""조약 혜택 적용 판정·글로벌최저한세 대상 판정 — 조문 문언 대조 시험(2026-12-25). 외부 호출 없음.
대조: 법인세법 제93조의2·제98조의4·제98조의6, 소득세법 제119조의2·제156조의2·제156조의6,
국제조세조정에 관한 법률 제61조~제64조·제72조·제73조·제73조의7·제83조와 부칙 제19191호·제19928호·제21215호."""
from datetime import date
import asyncio
import datetime as dt

from korean_tax_mcp import global_minimum_tax as G
from korean_tax_mcp import treaty_benefit as T
from korean_tax_mcp.server import mcp
from korean_tax_mcp.tool_groups import GROUPS


def J(r):
    return {p["항목"]: p for p in r["판정"]}


OK = dict(treaty_in_force=True, resident_of_treaty_country=True, beneficial_owner=True, application_received=True, treaty_shopping_suspected=False)


# ── 조약 혜택 ──
def test_treaty_overview_and_errors():
    assert len(T.guide()["순서"]) == 5
    assert "error" in T.guide("2015-12-31", "외국법인") and "error" in T.guide("2027-01-01", "외국법인") and "error" in T.guide("2025/01/01", "외국법인")
    assert "error" in T.guide("2025-01-01", "내국법인") and "error" in T.guide("2025-01-01", "외국법인", benefit="감면")
    assert "error" in T.guide("2025-01-01", "외국법인", income_kind="근로") and "error" in T.guide("2025-01-01", "외국법인", fund_case="펀드")
    assert "error" in T.guide("2025-01-01", "외국법인", through_fund=False, fund_case="투자자 입증")


def test_treaty_all_met_and_each_blocker():
    r = T.guide("2025-03-10", "외국법인", income_kind="배당", treaty_country="일본", **OK)
    assert r["결론"] == "제한세율 적용 가능(입력 사실 기준)" and r["확인 필요"] == []
    assert r["계산 다음 단계"][0]["채울 인자"] == ["amount", "residence_country", "treaty_rate"]
    for key in ("treaty_in_force", "resident_of_treaty_country", "beneficial_owner"):
        r = T.guide("2025-03-10", "외국법인", income_kind="배당", **dict(OK, **{key: False}))
        assert r["결론"].startswith("조약 혜택 적용 안 됨") and "법인세법 제98조제1항" in r["결론"], key
        assert "treaty_rate" not in r["계산 다음 단계"][0]["채울 인자"] and "국내세율" in r["계산 다음 단계"][0]["용도"]
    assert "소득세법 제156조제1항" in T.guide("2025-03-10", "비거주자", **dict(OK, beneficial_owner=False))["결론"]


def test_treaty_unknowns_stay_open():
    for key in ("treaty_in_force", "resident_of_treaty_country", "beneficial_owner", "application_received", "treaty_shopping_suspected"):
        r = T.guide("2025-03-10", "외국법인", income_kind="이자", **dict(OK, **{key: None}))
        assert r["결론"].startswith("확인 필요") and r["확인 필요"], key
        assert "정해지면" in r["계산 다음 단계"][0]["용도"], key
    r = T.guide("2025-03-10", "외국법인", **dict(OK, treaty_shopping_suspected=True))
    assert J(r)["조약 남용(우회거래)"]["판정"] == "확인 필요" and r["결론"].startswith("확인 필요") and any("substance_attribution_guide" in s for s in r["다음 단계"])


def test_treaty_application_missing_and_claim_by_date():
    r = T.guide("2025-03-10", "외국법인", **dict(OK, application_received=False))
    assert r["결론"].startswith("지급 때는 제한세율 적용 안 됨") and "실체 요건은 입력 사실 기준 충족" in r["결론"] and "다음 달 11일부터 5년" in r["결론"]
    # 근거 항은 청구하는 때의 현행 제5항 — 지급 당시 번호(제4항)는 괄호로만
    assert J(r)["신청 절차"]["근거"] == "법인세법 제98조의6제3항, 법인세법 제98조의6제5항(지금 청구하면 현행 제5항 — 지급 당시 시행본에서는 제4항)"
    r = T.guide("2026-01-02", "외국법인", **dict(OK, application_received=False))          # 2026.1.1.부터 경정청구는 제5항
    assert J(r)["신청 절차"]["근거"].endswith("제98조의6제5항") and "다음 연도 2월 말일" in r["절차"][0]
    # 우회거래 여부를 넣지 않았으면 '실체 요건 충족'이라고 하지 않는다
    r = T.guide("2025-03-10", "외국법인", **dict(OK, application_received=False, treaty_shopping_suspected=None))
    assert "확인할 것이 남아" in r["결론"] and r["확인 필요"]
    # 기간이 이미 지난 지급분은 '경정청구 가능'이라고 하지 않는다(2019.6. 원천징수분 → 다음 달 11일을 넣어 세어 5년, 2024.7.10.에 끝남)
    r = T.guide("2019-06-20", "외국법인", today=date(2026, 12, 25), **dict(OK, application_received=False))
    assert "2024-07-10" in r["결론"] and "경정청구 가능" not in r["결론"]
    assert "경정청구 가능" in T.guide("2019-06-20", "외국법인", today=date(2024, 7, 10), **dict(OK, application_received=False))["결론"]
    assert "경정청구 가능" not in T.guide("2019-06-20", "외국법인", today=date(2024, 7, 11), **dict(OK, application_received=False))["결론"]
    # 말일이 쉬는 날이면 다음 날 — 2020.7. 원천징수분은 2025.8.10.(일) → 8.11.
    assert T._claim_deadline(date(2020, 7, 15))[0] == date(2025, 8, 11)
    # 2018.11. 이전 원천징수분은 그 달 말일부터 5년, 2018.12.분부터는 부칙으로 '다음 달 11일부터 5년'(2019.1.11.~2024.1.10.)
    assert T._claim_deadline(date(2018, 12, 5))[0] == date(2024, 1, 10) and T._claim_deadline(date(2018, 6, 5))[0] == date(2023, 6, 30)
    assert T._claim_deadline(date(2018, 11, 30))[0] == date(2023, 11, 30) and T._claim_deadline(date(2018, 12, 1))[0] == date(2024, 1, 10)
    assert "경정청구 가능" in T.guide("2019-06-20", "외국법인", today="2024-07-01", **dict(OK, application_received=False))["결론"]     # 문자열 기준일
    assert "경정청구 가능" in T.guide("2025-03-10", "외국법인", today=date(2026, 12, 25), **dict(OK, application_received=False))["결론"]
    # 혜택이 막힌 결론이면 경정청구로 돌려받는다는 안내를 붙이지 않는다
    r = T.guide("2025-03-10", "외국법인", **dict(OK, application_received=False, treaty_in_force=False))
    assert "경정청구" not in J(r)["신청 절차"]["사유"] and not any("경정청구" in s for s in r["절차"])
    assert "2026.1.1. 이후 신청분부터" in T.guide("2025-12-31", "외국법인", **OK)["절차"][0]
    r = T.guide("2018-11-30", "외국법인", **dict(OK, application_received=False))          # 2018.11. 이전 원천징수분은 '말일부터 5년'
    assert "말일부터 5년" in r["결론"] and "2023-11-30에 끝나" in r["결론"] and "2020.1.1. 이후 지급분부터라 이 지급분에는 없음" in r["결론"]
    # 후발적 사유 3개월 단서는 2020.1.1. 이후 지급분부터
    late = T.guide("2020-01-02", "외국법인", today=date(2026, 12, 25), **dict(OK, application_received=False))["결론"]
    assert "2025-02-10에 끝나" in late and "안 날부터 3개월 이내에는 청구 가능" in late
    # 2018.12. 원천징수분은 2024.1.10.까지 가능, 1.11.부터 지남
    old = lambda t: T.guide("2018-12-05", "외국법인", today=t, **dict(OK, application_received=False))["결론"]
    assert "경정청구 가능" in old(date(2024, 1, 10)) and "경정청구 가능" not in old(date(2024, 1, 11))
    old11 = lambda t: T.guide("2018-11-05", "외국법인", today=t, **dict(OK, application_received=False))["결론"]
    assert "경정청구 가능" in old11(date(2023, 11, 30)) and "경정청구 가능" not in old11(date(2023, 12, 1))
    # 12월 원천징수분은 해를 넘긴다 — 2019.12.분은 2025.1.10.까지
    assert T._claim_deadline(date(2019, 12, 20))[0] == date(2025, 1, 10)
    assert "경정청구 가능" in T.guide("2025-03-10", "외국법인", today="", **dict(OK, application_received=False))["결론"]     # 빈 기준일은 오늘
    # 쉬는 날이 이어지면 끝까지 넘긴다 — 2019.1.분: 2024.2.10.(토) → 설 대체공휴일 2.12. → 2.13.
    assert T._claim_deadline(date(2019, 1, 15))[0] == date(2024, 2, 13)
    # 후발적 사유 단서의 경계: 2019-12-31 지급분에는 없고 2020-01-01 지급분부터
    g = lambda d, **k: T.guide(d, k.pop("recipient", "외국법인"), today=date(2026, 12, 25), **dict(OK, application_received=False, **k))["결론"]
    assert "이 지급분에는 없음" in g("2019-12-31") and "안 날부터 3개월 이내에는 청구 가능" in g("2020-01-01")
    # 비과세·면제와 비거주자 경로도 같은 기한
    assert "2024-07-10에 끝나" in g("2019-06-20", benefit="비과세·면제") and "2024-07-10에 끝나" in g("2019-06-20", recipient="비거주자")
    assert "2024-01-10에 끝나" in g("2018-12-05") and "다음 달 11일부터 5년" in g("2018-12-05")
    # 형식이 틀린 기준일은 오류 안내
    assert "error" in T.guide("2025-03-10", "외국법인", today="2024/07/01", **dict(OK, application_received=False))
    # 공휴일표(2016~2027) 밖의 해에 끝나면 그렇다고 알린다
    late = T.guide("2024-01-15", "외국법인", today=date(2029, 3, 1), **dict(OK, application_received=False))["결론"]
    assert "공휴일표" in late
    assert "다음 달 11일부터" in T.guide("2019-01-01", "외국법인", **dict(OK, application_received=False))["결론"]
    r = T.guide("2025-03-10", "외국법인", **dict(OK, application_received=False, beneficial_owner=None))
    assert "확인할 것이 남아" in r["결론"]
    assert "소득세법 제156조의6제3항" in J(T.guide("2025-03-10", "비거주자", **dict(OK, application_received=False)))["신청 절차"]["근거"]


def test_treaty_proof_document_from_2023():
    assert "증명하는 서류" not in J(T.guide("2022-12-31", "외국법인", **OK))["신청 절차"]["사유"]
    assert "증명하는 서류" in J(T.guide("2023-01-01", "외국법인", **OK))["신청 절차"]["사유"]


def test_treaty_fund_cases():
    kw = dict(OK, beneficial_owner=None)
    r = T.guide("2025-03-10", "외국법인", fund_case="투자자 미입증", **kw)
    assert J(r)["실질귀속자"]["근거"] == "법인세법 제93조의2제1항제3호·제2항" and r["결론"].startswith("투자자를 입증하지 못한 부분은 조약 혜택 적용 안 됨")
    r = T.guide("2025-03-10", "비거주자", fund_case="투자자 입증", **kw)
    assert J(r)["실질귀속자"]["판정"] == "충족" and J(r)["실질귀속자"]["근거"] == "소득세법 제119조의2제1항 본문" and r["결론"].startswith("제한세율 적용 가능")
    r = T.guide("2025-03-10", "외국법인", fund_case="조약상 납세의무자", **kw)
    assert J(r)["실질귀속자"]["근거"].endswith("제1호") and any("국가별 현황" in s for s in r["절차"])
    assert J(T.guide("2025-03-10", "외국법인", fund_case="조약상 수익적 소유자", **kw))["실질귀속자"]["근거"].endswith("제2호")
    assert J(T.guide("2025-03-10", "외국법인", through_fund=True, **kw))["실질귀속자"]["판정"] == "확인 필요"
    # 2020.1.1. 전에는 특례가 없고, 2020~2021은 문언이 달라 확인 필요
    r = T.guide("2019-12-31", "외국법인", fund_case="투자자 미입증", **kw)
    assert J(r)["실질귀속자"]["판정"] == "확인 필요" and J(r)["실질귀속자"]["근거"] == "국세기본법 제14조제1항"
    # 국외투자기구 신고서 절차(제98조의6제2항)는 2019.1.1. 시행본에도 있다 — 특례(2020.1.1.)와 경계가 다름
    assert any("국외투자기구 신고서" in s and "대조하지 않음" not in s for s in r["절차"])
    assert any("대조하지 않음" in s for s in T.guide("2018-06-30", "외국법인", through_fund=True, **kw)["절차"])
    assert J(T.guide("2021-06-30", "외국법인", fund_case="조약상 납세의무자", **kw))["실질귀속자"]["판정"] == "확인 필요"
    assert J(T.guide("2021-06-30", "외국법인", fund_case="투자자 미입증", **kw))["실질귀속자"]["판정"] == "미충족"


def test_treaty_exemption_procedure_scope():
    r = T.guide("2025-03-10", "외국법인", "비과세·면제", "사업", **OK)
    assert r["결론"].startswith("비과세·면제 신청 절차의 대상 소득이 아님") and "신청 절차" not in J(r) and r["계산 다음 단계"] == []
    assert len(r["절차"]) == 1 and "대상이 아님" in r["절차"][0]
    assert T.guide("2025-12-31", "외국법인", "비과세·면제", "인적용역", **OK)["결론"].startswith("비과세·면제 신청 절차의 대상 소득이 아님")
    r = T.guide("2026-01-01", "외국법인", "비과세·면제", "인적용역", **OK, accrual_date="2026-01-01")
    assert r["결론"] == "비과세·면제 적용 가능(입력 사실 기준)" and J(r)["신청 절차 대상 소득"]["판정"] == "충족"
    # 발생일을 모르면 2026년 지급분이라도 단정하지 않음(부칙: 시행 전에 발생한 소득은 종전)
    r = T.guide("2026-01-01", "외국법인", "비과세·면제", "인적용역", **OK)
    assert r["결론"].startswith("확인 필요") and J(r)["신청 절차 대상 소득"]["판정"] == "확인 필요"
    # 경정청구 항: 지금 청구하면 제5항(2022년까지 지급 당시 번호는 제4항 — 2023년 세무서장 징수 규정이 제4항으로 신설)
    r = T.guide("2022-12-31", "외국법인", "비과세·면제", "유가증권양도", **dict(OK, application_received=False))
    assert "법인세법 제98조의4제5항(지금 청구하면 현행 제5항" in J(r)["신청 절차"]["근거"] and not any("세무서장이 요건" in s for s in r["절차"])
    r = T.guide("2023-01-01", "비거주자", "비과세·면제", "유가증권양도", **dict(OK, application_received=False))
    assert J(r)["신청 절차"]["근거"].endswith("소득세법 제156조의2제5항") and any("세무서장이 요건" in s for s in r["절차"])
    assert T.guide("2025-03-10", "외국법인", "비과세·면제", "유가증권양도", **dict(OK, treaty_in_force=False))["결론"].startswith("조약 혜택 적용 안 됨")


def test_treaty_abuse_article_by_year():
    assert J(T.guide("2020-06-30", "외국법인", **dict(OK, treaty_shopping_suspected=True)))["조약 남용(우회거래)"]["근거"] == "국제조세조정에 관한 법률 제2조의2제3항·제4항"
    assert J(T.guide("2019-06-30", "외국법인", **dict(OK, treaty_shopping_suspected=True)))["조약 남용(우회거래)"]["근거"] == "국제조세조정에 관한 법률 제2조의2제3항"
    assert J(T.guide("2021-01-01", "외국법인", **dict(OK, treaty_shopping_suspected=True)))["조약 남용(우회거래)"]["근거"] == "국제조세조정에 관한 법률 제3조제3항·제4항"


# ── 글로벌최저한세 ──
BIG = [900_000_000, 800_000_000, 600_000_000, 500_000_000]
IN = dict(multinational=True, located_in_korea=True, excluded_entity="해당 없음")


def test_gmt_overview_and_errors():
    assert len(G.guide()["요건"]) == 4 and G.guide()["최저한세율"] == "15%"
    assert "error" in G.guide("2025") and "error" in G.guide("2027-01-01") and "error" in G.guide("2025-01-01", [1, 2, 3, 4, 5])
    assert "error" in G.guide("2025-01-01", [-1]) and "error" in G.guide("2025-01-01", excluded_entity="은행") and "error" in G.guide("2025-01-01", role="자회사")
    assert "error" in G.guide("2025-01-01", fiscal_year_end="2024-12-31")


def test_gmt_effective_dates():
    r = G.guide("2023-12-31", BIG, **IN)
    assert r["결론"].startswith("적용 대상 아님") and "2024.1.1." in r["결론"] and len(r["판정"]) == 1
    rules = lambda s: [x["적용"] for x in G.guide(s, BIG, **IN)["적용 규칙"]]
    assert rules("2024-01-01") == [True, False, False] and rules("2024-12-31") == [True, False, False]
    assert rules("2025-01-01") == [True, True, False] and rules("2026-01-01") == [True, True, True]


def test_gmt_revenue_two_of_four():
    rev = lambda v: J(G.guide("2025-01-01", v, **IN))["연결매출액"]["판정"]
    assert rev([750_000_000, 750_000_000, 0, 0]) == "충족" and rev([750_000_000, 749_999_999, 749_999_999, 0]) == "미충족"
    assert rev([750_000_000, 750_000_000]) == "충족"                      # 두 개만 넣어도 이미 2개
    assert rev([750_000_000, 0, 0]) == "확인 필요" and rev([0, 0, 0]) == "미충족" and rev([]) == "확인 필요"
    assert rev(None) == "확인 필요"
    # 조정사항은 2025.1.1. 이후 신고분부터(부칙 제20612호 제6조제1호) — 2024년 개시 사업연도분도 포함
    assert all("조정사항" in J(G.guide(st, BIG, **IN))["연결매출액"]["사유"] for st in ("2025-01-01", "2024-12-31", "2024-01-01"))


def test_gmt_conclusions():
    assert G.guide("2025-01-01", BIG, **IN)["결론"].startswith("적용 대상(입력 사실 기준)")
    assert "다국적기업그룹이 아님" in G.guide("2025-01-01", BIG, **dict(IN, multinational=False))["결론"]
    assert "연결매출액 기준 미충족" in G.guide("2025-01-01", [1, 1, 1, 1], **IN)["결론"]
    r = G.guide("2025-01-01", BIG, **dict(IN, excluded_entity="연금펀드"))
    assert r["결론"].endswith("연금펀드는 제외기업") and r["신고"] is None and r["역할별 과세"] == []
    r = G.guide("2025-01-01", BIG, **dict(IN, excluded_entity="제외기업이 소유한 기업"))
    assert r["결론"].startswith("확인 필요") and J(r)["제외기업"]["근거"].endswith("제62조제3항제7호·제4항")
    r = G.guide("2025-01-01", BIG, **dict(IN, located_in_korea=False))
    assert r["결론"].startswith("그룹은 적용 대상이나 이 기업은 한국의 납세의무자가 아님")
    for key in ("multinational", "located_in_korea", "excluded_entity"):
        assert G.guide("2025-01-01", BIG, **dict(IN, **{key: None}))["결론"].startswith("확인 필요"), key
    assert G.guide("2025-01-01", None, **IN)["결론"].startswith("확인 필요")


def test_gmt_roles():
    r = G.guide("2025-01-01", BIG, role="중간모기업", holds_low_taxed_entity=True, **IN)
    assert "제72조제4항" in r["역할별 과세"][0] and "단서" in r["역할별 과세"][0]
    r = G.guide("2025-01-01", BIG, role="최종모기업", **IN)
    assert "제72조제3항" in r["역할별 과세"][0] and any("holds_low_taxed_entity" in c for c in r["확인 필요"])
    r = G.guide("2025-01-01", BIG, role="부분소유모기업", holds_low_taxed_entity=False, **IN)
    assert "배분받을 추가세액이 없음" in r["역할별 과세"][0] and "제72조제5항" in r["역할별 과세"][0]
    assert "제73조" in G.guide("2025-01-01", BIG, role="그 밖의 구성기업", **IN)["역할별 과세"][-1]
    assert any("role" in c for c in G.guide("2025-01-01", BIG, **IN)["확인 필요"])


def test_gmt_return_deadline():
    # 종료일부터 15개월(최초적용연도 18개월)이 되는 날과 2026.6.30. 중 늦은 날
    due = lambda end, first: G.guide("2024-01-01", BIG, fiscal_year_end=end, first_year=first, **IN)["신고"]["기한"]
    assert due("2024-12-31", True) == "2026-06-30" and due("2024-12-31", False) == "2026-06-30"      # 15개월은 2026-03-31 → 2026.6.30.
    r = G.guide("2025-01-01", BIG, fiscal_year_end="2025-12-31", first_year=False, **IN)
    assert r["신고"]["기한"] == "2027-03-31" and "늦어" in r["신고"]["계산"]
    assert G.guide("2025-01-01", BIG, fiscal_year_end="2025-12-31", first_year=True, **IN)["신고"]["기한"] == "2027-06-30"
    assert G._add_months(dt.date(2025, 2, 28), 15) == dt.date(2026, 5, 31)       # 초일 불산입: 3.1. 기산 → 5.31.
    assert G._add_months(dt.date(2025, 3, 15), 15) == dt.date(2026, 6, 15)
    assert G._add_months(dt.date(2024, 11, 29), 15) == dt.date(2026, 2, 28)      # 11.30. 기산, 2월에 해당일 없음 → 말일
    r = G.guide("2025-01-01", BIG, fiscal_year_end="2025-12-31", **IN)
    assert "2027-06-30" in r["신고"]["기한"] and "2027-03-31" in r["신고"]["기한"] and any("first_year" in c for c in r["확인 필요"])
    assert "15개월" in G.guide("2025-01-01", BIG, **IN)["신고"]["기한"]


def test_blocked_benefit_leaves_no_open_questions():
    r = T.guide("2025-03-10", "외국법인", resident_of_treaty_country=False)
    assert r["결론"].startswith("조약 혜택 적용 안 됨") and r["확인 필요"] == []
    r = T.guide("2025-03-10", "외국법인", treaty_in_force=True, resident_of_treaty_country=True, through_fund=True, fund_case="투자자 미입증")
    assert r["결론"].startswith("투자자를 입증하지 못한 부분은 조약 혜택 적용 안 됨") and r["확인 필요"]


def test_registered():
    names = {t.name for t in asyncio.run(mcp.list_tools())}
    for n in ("treaty_benefit_guide", "global_minimum_tax_scope"):
        assert n in names and n in GROUPS["international"][1]


def test_gmt_review_fixes():
    # 결론이 '대상 아님'이면 확인 필요를 남기지 않는다
    for kw in (dict(multinational=False), dict(located_in_korea=False), dict(multinational=True, excluded_entity="연금펀드")):
        r = G.guide("2025-01-01", **kw)
        assert ("아님" in r["결론"]) and r["확인 필요"] == [], kw
    # 그 밖의 구성기업: 2024 개시분은 배분받을 규칙이 아직 없음, 2025는 소득산입보완규칙만, 2026은 둘 다
    n = lambda y: " ".join(G.guide(f"{y}-01-01", BIG, role="그 밖의 구성기업", **IN)["역할별 과세"])
    # 두 규칙의 배분은 역할과 관계없이 국내구성기업 공통(제63조) — 최종모기업에도 붙는다
    p26 = G.guide("2026-01-01", BIG, role="최종모기업", holds_low_taxed_entity=False, **IN)["역할별 과세"]
    assert "배분받을 추가세액이 없음" in p26[0] and "내국추가세액(제73조의7" in p26[-1] and "소득산입보완규칙(제73조" in p26[-1]
    p25 = G.guide("2025-01-01", BIG, role="최종모기업", **IN)["역할별 과세"]
    assert "소득산입보완규칙(제73조" in p25[-1] and "아직 적용되지 않음" in p25[-1]
    assert "국내구성기업 공통" in G.guide("2026-01-01", BIG, **IN)["역할별 과세"][-1]
    assert "아직 적용되지 않아" in n(2024) and "제83조" in n(2024)
    assert "소득산입보완규칙(제73조" in n(2025) and "내국추가세액은 2026.1.1. 이후 개시분부터라 아직" in n(2025)
    assert "내국추가세액(제73조의7" in n(2026) and "아직" not in n(2026)
    assert "소득산입규칙" in G.guide("2024-01-01", BIG, **IN)["결론"] and "소득산입보완규칙" not in G.guide("2024-01-01", BIG, **IN)["결론"]
    # 15개월·18개월이 되는 날이 2026.6.30.과 같은 날이면 '늦어'라고 쓰지 않는다
    r = G.guide("2024-01-01", BIG, fiscal_year_end="2024-12-31", first_year=True, **IN)
    assert r["신고"]["기한"] == "2026-06-30" and "같은 날" in r["신고"]["계산"]
