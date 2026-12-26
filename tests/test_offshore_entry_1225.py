"""역외 입구 세 도구 — 조문 문언 대조 시험(2026-12-25). 외부 호출 없음.
대조 시행본: 법인세법 제1조(2018.11.1.)·제2조(2019.1.1.·2026.7.1.), 시행령 제1조제2항(2018)·제2조제2항(2026.12.3.),
법인세법 제93조·소득세법 제119조(2016·2018·2019·2020·2022·2024 연말·2026.7.1.), 법인세법 제91조·제98조, 소득세법 제121조·제156조(2026.7.1.),
국세기본법 제14조(2016.7.1.·2026.10.2.), 국제조세조정에 관한 법률 제2조의2(2020.6.9.)·제3조(2021.1.1.·2026.1.2.), 시행령 제3조(2021.2.17.·2026.2.27.)."""
import asyncio

from korean_tax_mcp import corporate_residence as C
from korean_tax_mcp import domestic_source_income as D
from korean_tax_mcp import substance_attribution as S
from korean_tax_mcp.server import mcp
from korean_tax_mcp.tool_groups import GROUPS

# 계산 MCP에 실제로 있는 도구 이름(korean-tax-calc-mcp 0.82.x)
CALC_TOOLS = {"corporate_tax", "income_tax", "foreign_tax_credit", "nonresident_withholding", "nonresident_capital_gains_withholding",
              "cfc_deemed_dividend", "assessment_limitation", "nominee_gift_tax"}
ABROAD = dict(head_office_in_korea=False, main_office_in_korea=False)
ALL_IN = dict(board_meeting_place="국내", executive_work_place="국내", senior_management_place="국내", accounting_records_place="국내")
ALL_OUT = {k: "국외" for k in ALL_IN}


def J(r):
    return {p["항목"]: p for p in r["판정"]}


def _calc_names(r):
    names = [s["도구"].removeprefix("계산 MCP ") for s in r["계산 다음 단계"]]
    assert all(s["도구"].startswith("계산 MCP ") and s["용도"] for s in r["계산 다음 단계"])
    assert set(names) <= CALC_TOOLS, set(names) - CALC_TOOLS
    return names


# ── 내국법인 판정 ──
def test_residence_overview_and_errors():
    r = C.guide()
    assert "실질적 관리장소" in r["요소"] and len(r["연도별로 달라지는 것"]) == 2
    assert "error" in C.guide(2015) and "error" in C.guide(2027) and "error" in C.guide("x")
    assert "error" in C.guide(2024, board_meeting_place="서울") and "error" in C.guide(2024, foreign_entity_criteria=["주식회사"])


def test_residence_head_office_decides():
    r = C.guide(2024, head_office_in_korea=True)
    assert r["결론"].startswith("내국법인") and J(r)["본점·주사무소"]["근거"] == "법인세법 제2조제1호"
    assert "실질적 관리장소" not in J(r) and _calc_names(r) == ["corporate_tax", "foreign_tax_credit"]
    assert C.guide(2024, main_office_in_korea=True)["결론"].startswith("내국법인")


def test_residence_article_moves_in_2019():
    assert J(C.guide(2018, head_office_in_korea=True))["본점·주사무소"]["근거"] == "법인세법 제1조제1호"
    assert J(C.guide(2019, head_office_in_korea=True))["본점·주사무소"]["근거"] == "법인세법 제2조제1호"
    assert "제1조제2항" in C.guide(2018)["요소"]["외국법인 기준"] and "제2조제2항" in C.guide(2019)["요소"]["외국법인 기준"]


def test_residence_scope_articles_by_year():
    # 2018년까지 납세의무 제2조·과세소득의 범위 제3조, 2019년부터 제3조·제4조
    assert "제2조제1항제1호, 제3조제1항" in C.guide(2018, head_office_in_korea=True)["효과"]
    assert "제3조제1항제1호, 제4조제1항" in C.guide(2019, head_office_in_korea=True)["효과"]
    kw = dict(**ABROAD, **ALL_OUT, foreign_entity_criteria=["설립지 법상 법인격"])
    assert "제2조제1항제2호, 제3조제1항·제4항" in C.guide(2018, **kw)["효과"] and "제3조제1항제2호, 제4조제4항" in C.guide(2024, **kw)["효과"]
    assert "제3조제1항·제4항" in C.guide(2017, head_office_in_korea=True)["요소"]["과세 범위"]


def test_residence_effective_management():
    r = C.guide(2024, **ABROAD, **ALL_IN)
    assert r["결론"].startswith("내국법인") and J(r)["실질적 관리장소"]["판정"] == "국내(입력 사실 기준)" and "전부" in r["효과"]
    r = C.guide(2024, **ABROAD, **ALL_OUT, foreign_entity_criteria=["설립지 법상 법인격"])
    assert r["결론"].startswith("외국법인") and "국내원천소득" in r["효과"]
    assert any("domestic_source_income_guide" in s for s in r["다음 단계"]) and "cfc_deemed_dividend" in _calc_names(r)
    mixed = dict(ALL_OUT, executive_work_place="국내")
    r = C.guide(2024, **ABROAD, **mixed, foreign_entity_criteria=["설립지 법상 법인격"])
    assert r["결론"].startswith("확인 필요") and J(r)["실질적 관리장소"]["판정"] == "확인 필요" and "국내 1·국외 3" in J(r)["실질적 관리장소"]["사유"]
    r = C.guide(2024, **ABROAD, board_meeting_place="국외")
    assert r["결론"].startswith("확인 필요") and any("executive_work_place" in c for c in r["확인 필요"])


def test_residence_unknown_formal_seat():
    r = C.guide(2024)
    assert r["결론"].startswith("확인 필요") and J(r)["본점·주사무소"]["판정"] == "확인 필요"


def test_residence_foreign_entity_criteria_by_year():
    kw = dict(**ABROAD, **ALL_OUT, foreign_entity_criteria=["독립한 권리·의무 주체"])
    assert C.guide(2018, **kw)["결론"].startswith("외국법인")              # 2018 시행령 제1조제2항제3호
    r = C.guide(2019, **kw)                                                  # 제3호 삭제는 2020.1.1. 시행(대통령령 제29529호 부칙 제1조 단서)
    assert J(r)["외국법인 기준"]["판정"] == "충족" and any("2020년에 걸치면" in c for c in r["확인 필요"])
    r = C.guide(2020, **kw)
    assert J(r)["외국법인 기준"]["판정"] == "해당 없음" and "외국법인 기준 미충족" in r["결론"]
    r = C.guide(2020, **dict(kw, foreign_entity_criteria=["독립한 권리·의무 주체", "유한책임사원만으로 구성"]))
    assert r["결론"].startswith("외국법인") and "독립한" not in J(r)["외국법인 기준"]["사유"]
    r = C.guide(2024, **dict(kw, foreign_entity_criteria=[]))
    assert "외국법인 기준 미충족" in r["결론"] and r["계산 다음 단계"] == [] and "어느 쪽도 아님" in r["효과"]
    assert not any("다시 호출" in s for s in r["다음 단계"])
    # 삭제된 기준을 겹쳐 넣어도 유효 기준이 없으면 충족이 아님
    twice = dict(kw, foreign_entity_criteria=["독립한 권리·의무 주체", "독립한 권리·의무 주체"])
    assert J(C.guide(2020, **twice))["외국법인 기준"]["판정"] == "해당 없음" and J(C.guide(2019, **twice))["외국법인 기준"]["판정"] == "충족"
    assert C.guide(2018, **twice)["결론"].startswith("외국법인")
    assert any("부칙 제14조" in c for c in C.guide(2020, **kw)["확인 필요"])        # 삭제 뒤 사업자등록 다시(경과조치)
    assert any("foreign_entity_criteria" in c for c in C.guide(2024, **ABROAD, **ALL_OUT)["확인 필요"])


# ── 국내원천소득 구분 ──
def test_source_table():
    corp, person = D.guide(), D.guide(recipient="비거주자")
    assert [x["소득"] for x in corp["구분"]] == ["이자", "배당", "부동산소득", "선박등임대", "사업", "인적용역", "부동산등양도", "사용료", "유가증권양도", "기타"]
    assert len(person["구분"]) == 13 and {x["소득"]: x["근거"] for x in person["구분"]}["연금"] == "소득세법 제119조제8호의2"
    by = {x["소득"]: x["근거"] for x in corp["구분"]}
    assert by["사용료"] == "법인세법 제93조제8호" and by["기타"] == "법인세법 제93조제10호"
    assert {x["소득"]: x["근거"] for x in person["구분"]}["사용료"] == "소득세법 제119조제10호"


def test_source_errors():
    assert "error" in D.guide(2015, income_kind="이자") and "error" in D.guide(2024, income_kind="임대") and "error" in D.guide(2024, recipient="법인", income_kind="이자")
    assert "비거주자" in D.guide(2024, "외국법인", "근로")["error"]


def test_source_royalty_withholding():
    r = D.guide(2025, "외국법인", "사용료", used_in_korea=True, has_pe=False, treaty_country="일본")
    j = J(r)
    assert j["국내원천 해당"]["판정"] == "국내원천소득" and j["과세방식"]["판정"] == "원천징수" and "20%" in j["과세방식"]["사유"]
    assert j["과세방식"]["근거"] == "법인세법 제98조제1항제6호, 제91조제2항(국내원천 부동산소득이 있는 외국법인이면 제3항)"
    step = r["계산 다음 단계"][0]
    assert step["인자"] == {"income_kind": "사용료", "recipient_type": "법인", "year": 2025} and _calc_names(r) == ["nonresident_withholding"]
    assert r["다음 단계"][0].startswith("royalty_withholding_guide") and any("일본" in s for s in r["다음 단계"])
    assert "다목" in D.guide(2020, "외국법인", "사용료", used_in_korea=True)["확인 필요"][0]
    assert "단서" in D.guide(2019, "외국법인", "사용료", used_in_korea=True)["확인 필요"][0]
    assert J(D.guide(2024, "외국법인", "사용료", used_in_korea=False, paid_in_korea=True))["국내원천 해당"]["판정"] == "국내원천소득"
    assert J(D.guide(2024, "외국법인", "사용료", used_in_korea=False, paid_in_korea=False))["국내원천 해당"]["판정"] == "해당 없음"


def test_source_pe_attribution_switches_method():
    kw = dict(income_kind="이자", payer_in_korea=True)
    assert J(D.guide(2024, "외국법인", has_pe=True, attributable_to_pe=True, **kw))["과세방식"]["판정"] == "신고납부"
    assert J(D.guide(2024, "외국법인", has_pe=True, attributable_to_pe=False, **kw))["과세방식"]["판정"] == "원천징수"
    assert J(D.guide(2024, "외국법인", **kw))["과세방식"]["판정"] == "확인 필요"
    r = D.guide(2024, "비거주자", has_pe=True, attributable_to_pe=True, **kw)
    assert J(r)["과세방식"]["판정"] == "종합과세" and "income_tax" in _calc_names(r)
    assert J(D.guide(2024, "비거주자", has_pe=False, **kw))["과세방식"]["근거"] == "소득세법 제121조제3항·제4항, 제156조제1항제1호"


def test_source_withholding_items_by_year():
    # 2018년까지 제1호~제5호(이자·배당·사용료·기타 제3호, 인적용역 제2호, 선박등임대·사업 제1호, 부동산등양도 제4호, 유가증권양도 제5호), 2019년부터 소득별 제1호~제8호
    def basis(year, recipient, kind, **kw):
        return J(D.guide(year, recipient, kind, has_pe=False, **kw))["과세방식"]["근거"]
    assert basis(2018, "외국법인", "사용료", used_in_korea=True) == "법인세법 제98조제1항제3호, 제91조제2항(국내원천 부동산소득이 있는 외국법인이면 제3항)"
    assert basis(2019, "외국법인", "사용료", used_in_korea=True) == "법인세법 제98조제1항제6호, 제91조제2항(국내원천 부동산소득이 있는 외국법인이면 제3항)"
    assert basis(2016, "외국법인", "이자", payer_in_korea=True).startswith("법인세법 제98조제1항제3호")
    assert basis(2018, "외국법인", "선박등임대", payer_in_korea=True).startswith("법인세법 제98조제1항제1호")
    assert basis(2018, "비거주자", "인적용역", performed_in_korea=True) == "소득세법 제121조제3항·제4항·제5항, 제156조제1항제2호"
    assert basis(2019, "비거주자", "인적용역", performed_in_korea=True) == "소득세법 제121조제3항·제4항·제5항, 제156조제1항제4호"
    assert "제156조제1항제4호" in basis(2018, "비거주자", "부동산등양도", asset_in_korea=True, payer_is_individual=False)
    assert "제98조제1항제5호" in basis(2018, "외국법인", "유가증권양도", asset_in_korea=True)
    assert "제98조제1항제7호" in basis(2024, "외국법인", "유가증권양도", asset_in_korea=True)
    why = lambda y, k, **kw: J(D.guide(y, "외국법인", k, has_pe=False, **kw))["과세방식"]["사유"]
    assert "3%" not in why(2016, "인적용역", performed_in_korea=True) and "3%" in why(2017, "인적용역", performed_in_korea=True)   # 3%는 2017.1.1. 시행본부터
    assert "15%" not in why(2019, "기타") and "15%" in why(2020, "기타")
    assert J(D.guide(2017, "외국법인", "인적용역", performed_in_korea=False))["국내원천 해당"]["판정"] == "확인 필요"
    # 국내사업장이 있으나 귀속되지 않으면 제91조제3항, 국내사업장이 없으면 제2항
    assert basis(2024, "외국법인", "사용료", used_in_korea=True).endswith("제91조제2항(국내원천 부동산소득이 있는 외국법인이면 제3항)")
    assert J(D.guide(2024, "외국법인", "사용료", used_in_korea=True, has_pe=True, attributable_to_pe=False))["과세방식"]["근거"].endswith("제91조제3항")


def test_source_services_withheld_even_with_pe():
    # 인적용역·건설 등 용역은 국내사업장에 귀속돼도 사업자등록이 없으면 지급 때 원천징수(법인세법 제98조제8항·소득세법 제156조제7항)
    r = D.guide(2024, "외국법인", "인적용역", performed_in_korea=True, has_pe=True, attributable_to_pe=True)
    assert J(r)["과세방식"]["판정"] == "신고납부" and J(r)["국내사업장 귀속분의 원천징수"]["근거"] == "법인세법 제98조제8항"
    assert _calc_names(r) == ["nonresident_withholding", "corporate_tax"] and "사업자등록" in r["계산 다음 단계"][0]["용도"]
    assert any("사업자등록" in c for c in r["확인 필요"])
    r = D.guide(2024, "비거주자", "인적용역", performed_in_korea=True, has_pe=True, attributable_to_pe=True)
    assert J(r)["국내사업장 귀속분의 원천징수"]["근거"] == "소득세법 제156조제7항"
    assert "국내사업장 귀속분의 원천징수" in J(D.guide(2024, "외국법인", "사업", has_pe=True, attributable_to_pe=True))
    assert "국내사업장 귀속분의 원천징수" not in J(D.guide(2024, "외국법인", "사용료", used_in_korea=True, has_pe=True, attributable_to_pe=True))


def test_source_calc_waits_for_open_source_verdict():
    r = D.guide(2024, "외국법인", "기타", has_pe=False)                      # 국내원천 해당이 확인 필요
    assert J(r)["국내원천 해당"]["판정"] == "확인 필요" and "국내원천소득으로 정해지면" in r["계산 다음 단계"][0]["용도"]
    r = D.guide(2025, "비거주자", "부동산등양도", asset_in_korea=True, payer_is_individual=False)   # 국내사업장 미입력
    assert "정해지면" in r["계산 다음 단계"][0]["용도"]
    r = D.guide(2025, "비거주자", "부동산등양도", asset_in_korea=True, has_pe=False, payer_is_individual=False)
    assert "정해지면" not in r["계산 다음 단계"][0]["용도"]


def test_source_calc_follows_method():
    kw = dict(income_kind="사용료", used_in_korea=True)
    assert _calc_names(D.guide(2024, "외국법인", has_pe=True, attributable_to_pe=True, **kw)) == ["corporate_tax"]
    assert _calc_names(D.guide(2024, "외국법인", has_pe=False, **kw)) == ["nonresident_withholding"]
    r = D.guide(2024, "외국법인", **kw)                         # 국내사업장 미입력 — 정해지면 쓰라고 안내
    assert _calc_names(r) == ["nonresident_withholding"] and "정해지면" in r["계산 다음 단계"][0]["용도"]
    assert _calc_names(D.guide(2024, "비거주자", has_pe=True, attributable_to_pe=True, **kw)) == ["income_tax"]


def test_source_interest_from_foreign_payer():
    assert J(D.guide(2024, "외국법인", "이자", payer_in_korea=False))["국내원천 해당"]["판정"] == "확인 필요"
    assert J(D.guide(2024, "외국법인", "배당", payer_in_korea=False))["국내원천 해당"]["판정"] == "해당 없음"


def test_source_personal_services_by_year():
    assert J(D.guide(2016, "외국법인", "인적용역", performed_in_korea=False))["국내원천 해당"]["판정"] == "해당 없음"
    r = D.guide(2018, "외국법인", "인적용역", performed_in_korea=False)
    assert J(r)["국내원천 해당"]["판정"] == "확인 필요" and "조세조약" in J(r)["국내원천 해당"]["사유"]
    r = D.guide(2024, "비거주자", "인적용역", performed_in_korea=True, has_pe=False)
    assert J(r)["과세방식"]["판정"] == "분리과세(원천징수)" and r["계산 다음 단계"][0]["인자"]["recipient_type"] == "개인"


def test_source_real_estate():
    assert J(D.guide(2024, "외국법인", "부동산소득", asset_in_korea=True))["과세방식"]["판정"] == "신고납부"
    assert J(D.guide(2024, "비거주자", "부동산소득", asset_in_korea=True))["과세방식"]["판정"] == "종합과세"
    r = D.guide(2025, "비거주자", "부동산등양도", asset_in_korea=True, has_pe=False)
    assert J(r)["과세방식"]["판정"] == "거주자와 같은 방법으로 분류과세" and "제156조제1항제5호" in J(r)["과세방식"]["근거"]
    assert "확인 필요" in J(r)["과세방식"]["사유"]                                   # 양수자를 모르면 원천징수를 단정하지 않는다
    assert r["계산 다음 단계"][0]["인자"]["asset_kind"] == "부동산등" and "정해지면" in r["계산 다음 단계"][0]["용도"]
    assert any("payer_is_individual" in c for c in r["확인 필요"])
    r = D.guide(2025, "비거주자", "부동산등양도", asset_in_korea=True, has_pe=False, payer_is_individual=False)
    assert "법인이라 지급할 때" in J(r)["과세방식"]["사유"] and _calc_names(r) == ["nonresident_capital_gains_withholding"]
    r = D.guide(2025, "비거주자", "부동산등양도", asset_in_korea=True, has_pe=False, payer_is_individual=True)
    assert J(r)["과세방식"]["근거"] == "소득세법 제121조제2항" and r["계산 다음 단계"] == []
    r = D.guide(2025, "비거주자", "부동산등양도", asset_in_korea=True, payer_is_individual=False)     # 국내사업장 미입력
    assert any("has_pe" in c for c in r["확인 필요"])
    r = D.guide(2025, "비거주자", "부동산등양도", asset_in_korea=True, has_pe=True, attributable_to_pe=True, payer_is_individual=False)
    assert "제156조" not in J(r)["과세방식"]["근거"] and r["계산 다음 단계"] == []
    r = D.guide(2025, "외국법인", "부동산등양도", asset_in_korea=True, has_pe=False, payer_is_individual=True)
    assert J(r)["과세방식"]["판정"] == "원천징수 제외" and r["계산 다음 단계"] == []
    r = D.guide(2025, "외국법인", "부동산등양도", asset_in_korea=True, has_pe=False)                  # 양수자 미입력
    assert J(r)["과세방식"]["판정"] == "확인 필요" and r["결론"].endswith("과세방식: 확인 필요")
    assert J(D.guide(2025, "외국법인", "부동산등양도", asset_in_korea=True, has_pe=False, payer_is_individual=False))["과세방식"]["판정"] == "원천징수"
    assert D.guide(2024, "외국법인", "부동산등양도", asset_in_korea=False)["계산 다음 단계"] == []


def test_source_employment_only_for_individuals():
    r = D.guide(2024, "비거주자", "근로", performed_in_korea=True, has_pe=False)
    assert J(r)["국내원천 해당"]["근거"] == "소득세법 제119조제7호" and J(r)["과세방식"]["판정"] == "분리과세" and r["계산 다음 단계"] == []
    # 근로·연금은 제156조제1항 원천징수 대상 호가 아니라 국내사업장이 있으면 귀속 여부와 관계없이 종합과세
    for att in (True, False, None):
        for kind, kw in (("근로", {"performed_in_korea": True}), ("연금", {"paid_in_korea": True})):
            m = J(D.guide(2024, "비거주자", kind, has_pe=True, attributable_to_pe=att, **kw))["과세방식"]
            assert m["판정"] == "종합과세" and m["근거"] == "소득세법 제121조제2항", (kind, att)
    assert J(D.guide(2024, "비거주자", "퇴직", performed_in_korea=False))["국내원천 해당"]["판정"] == "해당 없음"
    assert J(D.guide(2024, "비거주자", "근로", performed_in_korea=False))["국내원천 해당"]["판정"] == "확인 필요"
    assert J(D.guide(2024, "비거주자", "연금", paid_in_korea=True))["국내원천 해당"]["판정"] == "국내원천소득"


def test_source_decree_scoped_items_stay_open():
    for kind in ("사업", "기타"):
        assert J(D.guide(2024, "외국법인", kind))["국내원천 해당"]["판정"] == "확인 필요"
    assert J(D.guide(2024, "외국법인", "유가증권양도", asset_in_korea=True))["국내원천 해당"]["판정"] == "확인 필요"
    assert any("permanent_establishment_guide" in s for s in D.guide(2024, "외국법인", "사업")["다음 단계"])


# ── 실질과세·명의 귀속 ──
ALL3 = dict(nominee_lacks_control=True, real_controller_exists=True, avoidance_purpose=True)


def test_substance_overview_and_errors():
    r = S.guide()
    assert r["시나리오"] == list(S.SCENARIOS) and "50%" in r["요소"]["우회거래 추정(제4항)"]
    assert "error" in S.guide(2015, "기지회사") and "error" in S.guide(2024, "페이퍼컴퍼니")
    assert "error" in S.guide(2024, "우회거래", tax_burden_ratio=-0.1) and "error" in S.guide(2024, "우회거래", transaction_amount=-1)


def test_substance_three_prongs():
    r = S.guide(2024, "기지회사", **ALL3)
    assert r["결론"].startswith("실질 지배·관리자에게 귀속") and r["국제거래"] is True and "조세조약" in r["결론"]
    assert J(r)["귀속"]["근거"] == "국세기본법 제14조제1항, 국제조세조정에 관한 법률 제3조제1항"
    assert _calc_names(r) == ["cfc_deemed_dividend", "assessment_limitation"]
    r = S.guide(2024, "기지회사", **dict(ALL3, avoidance_purpose=False))
    assert r["결론"].startswith("명의자에게 귀속") and J(r)["조세회피 목적"]["판정"] == "미충족"
    r = S.guide(2024, "차명재산", nominee_lacks_control=True)
    assert r["결론"].startswith("확인 필요") and len(r["확인 필요"]) == 2 and r["국제거래"] is False
    assert J(r)["귀속"]["근거"] == "국세기본법 제14조제1항"


def test_substance_international_article_by_year():
    assert "제2조의2제1항" in J(S.guide(2020, "도관회사", **ALL3))["귀속"]["근거"]
    assert "제3조제1항" in J(S.guide(2021, "도관회사", **ALL3))["귀속"]["근거"]
    assert "2019년까지 없음" in S.guide(2019, "우회거래")["요소"]["우회거래 추정(제4항)"]


def test_substance_bypass_presumption():
    kw = dict(multi_step=True, tax_burden_ratio=0.3, transaction_amount=5_000_000_000, tax_reduction=400_000_000)
    r = S.guide(2024, "우회거래", business_purpose_proven=False, **kw)
    assert J(r)["우회거래 추정"]["판정"] == "추정됨" and J(r)["정당한 사업 목적"]["판정"] == "미입증" and r["결론"].startswith("우회거래로 추정")
    r = S.guide(2024, "우회거래", business_purpose_proven=True, **kw)
    assert J(r)["정당한 사업 목적"]["판정"] == "추정 번복" and r["결론"].startswith("우회거래 추정 번복")
    assert J(S.guide(2024, "우회거래", **kw))["정당한 사업 목적"]["판정"] == "확인 필요"
    # 경계: 정확히 50%는 추정 대상, 50% 초과는 아님
    assert J(S.guide(2024, "우회거래", **dict(kw, tax_burden_ratio=0.5)))["우회거래 추정"]["판정"] == "추정됨"
    assert J(S.guide(2024, "우회거래", **dict(kw, tax_burden_ratio=0.51)))["우회거래 추정"]["판정"] == "해당 없음"
    # 소액 제외: 10억원 이하이고 1억원 이하 — 둘 다여야 제외
    assert J(S.guide(2024, "우회거래", **dict(kw, transaction_amount=1_000_000_000, tax_reduction=100_000_000)))["우회거래 추정"]["판정"] == "해당 없음"
    assert J(S.guide(2024, "우회거래", **dict(kw, transaction_amount=1_000_000_000, tax_reduction=100_000_001)))["우회거래 추정"]["판정"] == "추정됨"
    assert J(S.guide(2024, "우회거래", **dict(kw, transaction_amount=1_000_000_001, tax_reduction=100_000_000)))["우회거래 추정"]["판정"] == "추정됨"
    assert J(S.guide(2024, "우회거래", multi_step=True, tax_burden_ratio=0.3))["우회거래 추정"]["판정"] == "확인 필요"


def test_substance_presumption_by_year():
    kw = dict(multi_step=True, tax_burden_ratio=0.3, transaction_amount=5_000_000_000, tax_reduction=400_000_000)
    assert J(S.guide(2019, "우회거래", **kw))["우회거래 추정"]["판정"] == "해당 없음"
    assert J(S.guide(2020, "우회거래", **kw))["우회거래 추정"]["판정"] == "추정됨"      # 2020년은 시행령 제3조의2의 같은 기준
    assert J(S.guide(2021, "우회거래", **kw))["우회거래 추정"]["판정"] == "추정됨"
    assert J(S.guide(2024, "우회거래", multi_step=False))["우회·다단계 거래"]["판정"] == "해당 없음"


def test_substance_domestic_bypass_has_no_presumption():
    kw = dict(multi_step=True, tax_burden_ratio=0.3, transaction_amount=5_000_000_000, tax_reduction=400_000_000, business_purpose_proven=False)
    r = S.guide(2024, "우회거래", cross_border=False, **kw)
    assert r["국제거래"] is False and J(r)["우회거래 추정"]["판정"] == "해당 없음" and J(r)["우회거래 추정"]["근거"] == "국세기본법 제14조제3항"
    assert r["결론"].startswith("확인 필요") and "조세조약" not in r["결론"] and _calc_names(r) == ["assessment_limitation"]
    assert [x["근거"] for x in r["함께 걸리는 규정"]] == ["국세기본법 제14조제3항"] and not any("국제조세조정" in s for s in r["다음 단계"])
    # 차명재산(국내)에 우회거래 입력을 넣어도 국제거래 추정을 적용하지 않는다
    r = S.guide(2024, "차명재산", **kw)
    assert J(r)["우회거래 추정"]["판정"] == "해당 없음" and "정당한 사업 목적" not in J(r)
    # 우회거래는 생략하면 국제거래
    assert S.guide(2024, "우회거래")["국제거래"] is True


def test_substance_bypass_needs_multi_step_first():
    kw = dict(tax_burden_ratio=0.3, transaction_amount=5_000_000_000, tax_reduction=400_000_000, business_purpose_proven=False)
    r = S.guide(2024, "우회거래", **kw)                        # multi_step 미입력 — 전제가 정해지지 않으면 추정까지 가지 않는다
    assert J(r)["우회·다단계 거래"]["판정"] == "확인 필요" and "우회거래 추정" not in J(r) and r["결론"].startswith("확인 필요")
    r = S.guide(2024, "우회거래", multi_step=False)
    assert r["결론"].startswith("우회·다단계 거래 아님") and r["확인 필요"] == []


def test_substance_nominee_attribution_with_open_bypass():
    no = dict(nominee_lacks_control=False, real_controller_exists=True, avoidance_purpose=True)
    kw = dict(multi_step=True, tax_burden_ratio=0.3, transaction_amount=5_000_000_000, tax_reduction=400_000_000)
    r = S.guide(2024, "도관회사", **no, **kw)                  # 귀속은 명의자, 우회거래는 추정 상태로 열려 있음
    assert r["결론"].startswith("명의자에게 귀속(귀속 사정 기준)이나") and "확인 필요" in r["결론"]
    r = S.guide(2024, "도관회사", business_purpose_proven=False, **no, **kw)
    assert r["결론"].startswith("우회거래로 추정되고 사업 목적 미입증")
    r = S.guide(2024, "도관회사", business_purpose_proven=True, **no, **kw)
    assert r["결론"].startswith("명의자에게 귀속(입력 사실 기준)") and "추정은 번복" in r["결론"]
    r = S.guide(2024, "도관회사", **no, **dict(kw, tax_burden_ratio=0.8))
    assert "추정 대상도 아님" in r["결론"]
    assert S.guide(2024, "우회거래", **dict(kw, tax_burden_ratio=0.8))["결론"].startswith("우회거래 추정 대상 아님")


def test_substance_cfc_article_and_ratio_display():
    cfc = lambda y: [x for x in S.guide(y, "기지회사")["함께 걸리는 규정"] if x["규정"].startswith("특정외국법인")][0]
    assert cfc(2020)["근거"].endswith("제17조") and "15% 이하" in cfc(2020)["내용"]
    assert cfc(2021)["근거"].endswith("제27조") and "15% 이하" in cfc(2021)["내용"]
    assert cfc(2022)["근거"].endswith("제27조") and "70%" in cfc(2022)["내용"]
    r = S.guide(2024, "우회거래", multi_step=True, tax_burden_ratio=0.501)
    assert "50.1%" in J(r)["우회거래 추정"]["사유"] and J(r)["우회거래 추정"]["판정"] == "해당 없음"
    assert S.guide(2020, "우회거래")["함께 걸리는 규정"][0]["근거"].endswith("제2조의2제4항")


def test_residence_nonprofit_scope_and_poem_without_head_office():
    r = C.guide(2024, main_office_in_korea=True)
    assert "비영리법인이면 수익사업" in r["효과"] and "제4조제1항·제3항" in r["효과"]
    assert "제3조제1항·제3항" in C.guide(2018, head_office_in_korea=True)["효과"]
    kw = dict(board_meeting_place="국내", executive_work_place="국내", senior_management_place="국내", accounting_records_place="국내")
    r = C.guide(2024, **kw)                                   # 본점 미입력이어도 실질적 관리장소가 국내면 내국법인
    assert r["결론"].startswith("내국법인") and not any("본점 또는 주사무소" in c for c in r["확인 필요"])
    assert r["판정"][0]["판정"] == "미입력"
    r = C.guide(2024, head_office_in_korea=False, main_office_in_korea=False, foreign_entity_criteria=["설립지 법상 법인격"],
                **{k: "국외" for k in kw})
    assert "비영리외국법인" in r["효과"]


def test_round2_boundaries():
    # 본점 미입력 + 네 사정 모두 국외 → 외국법인으로 단정하지 않는다
    out = dict(board_meeting_place="국외", executive_work_place="국외", senior_management_place="국외", accounting_records_place="국외")
    assert C.guide(2024, foreign_entity_criteria=["설립지 법상 법인격"], **out)["결론"].startswith("확인 필요")
    # 외국법인 부동산등양도: 양수자가 개인이면 국내사업장 유무와 관계없이 원천징수 제외
    kw = dict(asset_in_korea=True, payer_is_individual=True)
    r = D.guide(2025, "외국법인", "부동산등양도", **kw)
    assert J(r)["과세방식"]["판정"] == "원천징수 제외" and r["계산 다음 단계"] == [] and J(r)["과세방식"]["근거"].endswith("제91조")
    assert J(D.guide(2025, "외국법인", "부동산등양도", has_pe=True, **kw))["과세방식"]["판정"] == "원천징수 제외"
    assert J(D.guide(2025, "외국법인", "부동산등양도", has_pe=True, attributable_to_pe=False, **kw))["과세방식"]["근거"].endswith("제91조제1항")
    assert J(D.guide(2025, "외국법인", "부동산등양도", has_pe=False, **kw))["과세방식"]["근거"].endswith("제91조제2항(국내원천 부동산소득이 있는 외국법인이면 제1항)")
    assert J(D.guide(2025, "외국법인", "부동산등양도", has_pe=True, attributable_to_pe=True, **kw))["과세방식"]["판정"] == "신고납부"
    # 사용료: 2019년까지는 국내 지급이어도 사용지 기준 조약이면 국내원천이 아니라는 단서 → 확인 필요, 2020년부터 국내원천
    assert J(D.guide(2019, "외국법인", "사용료", used_in_korea=False, paid_in_korea=True))["국내원천 해당"]["판정"] == "확인 필요"
    assert J(D.guide(2020, "외국법인", "사용료", used_in_korea=False, paid_in_korea=True))["국내원천 해당"]["판정"] == "국내원천소득"
    assert J(D.guide(2019, "외국법인", "사용료", used_in_korea=True))["국내원천 해당"]["판정"] == "국내원천소득"
    # 2020년 우회거래 추정: 시행령 제3조의2(2020.2.11. 시행)의 같은 기준
    kw = dict(multi_step=True, tax_burden_ratio=0.3, transaction_amount=5_000_000_000, tax_reduction=400_000_000)
    r = S.guide(2020, "우회거래", **kw)
    assert J(r)["우회거래 추정"]["판정"] == "추정됨" and "제2조의2제4항, 시행령 제3조의2제1항·제2항" in J(r)["우회거래 추정"]["근거"]
    assert any("2020.2.11." in c for c in r["확인 필요"])
    assert "시행령 제3조제1항·제2항" in J(S.guide(2021, "우회거래", **kw))["우회거래 추정"]["근거"]
    assert "시행령 제3조의2" in S.guide(2020, "우회거래")["요소"]["우회·다단계 거래(제3항)"] or "시행령 제3조의2" in str(S.guide(2020, "우회거래")["요소"])
    # 기지회사·도관회사는 국제거래 구조
    assert "error" in S.guide(2024, "기지회사", cross_border=False) and "error" in S.guide(2024, "도관회사", cross_border=False)
    # 귀속이 실질 귀속자로 정해져도 우회거래 판단이 열려 있으면 결론에 남긴다
    yes = dict(nominee_lacks_control=True, real_controller_exists=True, avoidance_purpose=True)
    r = S.guide(2024, "도관회사", multi_step=True, tax_burden_ratio=0.3, **yes)
    assert r["결론"].startswith("실질 지배·관리자에게 귀속") and "우회·다단계 거래 판단은 남아" in r["결론"]
    # 한 사정이 미충족이면 귀속은 정해짐 — 나머지 사정 질문을 확인 필요에 남기지 않는다
    r = S.guide(2024, "차명재산", nominee_lacks_control=False)
    assert r["결론"].startswith("명의자에게 귀속") and not any("real_controller_exists" in c or "avoidance_purpose" in c for c in r["확인 필요"])


def test_round3_open_judgments():
    # 귀속 사정을 넣지 않았으면 우회거래가 적용돼도 결론에 귀속 판단이 남았다고 적는다
    kw = dict(multi_step=True, tax_burden_ratio=0.3, transaction_amount=5_000_000_000, tax_reduction=400_000_000, business_purpose_proven=False)
    r = S.guide(2024, "도관회사", **kw)
    assert "귀속되는지의 판단은 남아 있음(확인 필요)" in r["결론"] and r["계산 다음 단계"][0]["용도"].startswith("실질귀속자가 정해지면")
    assert "남아 있음" not in S.guide(2024, "우회거래", **kw)["결론"]
    # 다단계 거래가 아니라고 답하면 직접 거래로 다시 본 세액을 계산하라고 하지 않는다
    r = S.guide(2024, "우회거래", multi_step=False)
    assert _calc_names(r) == ["assessment_limitation"] and "다시 호출" not in r["함께 걸리는 규정"][0]["도구"]
    assert not any(x["규정"] == "국내원천소득 구분과 원천징수" for x in r["함께 걸리는 규정"])
    assert "다시 호출" in S.guide(2024, "우회거래")["함께 걸리는 규정"][0]["도구"]
    # 명의신탁 증여의제 계산은 요건 안내 도구에서 요건이 충족될 때로 조건을 붙인다(함께 걸리는 규정 칸과 같은 안내)
    for r in (S.guide(2024, "차명재산", nominee_lacks_control=False), S.guide(2024, "차명재산")):
        assert _calc_names(r)[0] == "nominee_gift_tax" and r["계산 다음 단계"][0]["용도"].startswith("nominee_trust_guide에서 증여의제 요건이 충족되면")
        assert "nominee_trust_guide" in r["함께 걸리는 규정"][0]["도구"]
    # 국내사업장 미입력: 부동산소득 괄호는 근로·연금에만
    why = lambda k, **kw: J(D.guide(2025, "비거주자", k, **kw))["과세방식"]["사유"]
    assert "부동산소득" in why("근로", performed_in_korea=True) and "부동산소득" not in why("이자", payer_in_korea=True)


def test_round3_real_estate_income_holder():
    # 국내사업장이 없어도 국내원천 부동산소득이 있는 비거주자는 근로·연금소득이 종합과세(소득세법 제121조제2항)
    r = D.guide(2025, "비거주자", "근로", performed_in_korea=True, has_pe=False)
    assert J(r)["과세방식"]["판정"] == "분리과세" and "부동산소득이 있는 비거주자이면" in J(r)["과세방식"]["사유"]
    assert any("국내원천 부동산소득이 있는 비거주자인지" in c for c in r["확인 필요"])
    assert not any("부동산소득이 있는 비거주자인지" in c for c in D.guide(2025, "비거주자", "근로", performed_in_korea=True, has_pe=True)["확인 필요"])
    assert "제3항" in J(D.guide(2025, "외국법인", "이자", payer_in_korea=True, has_pe=False))["과세방식"]["근거"]


def test_substance_linked_rules_by_year():
    old = S.guide(2019, "우회거래")["함께 걸리는 규정"][0]
    assert old["근거"] == "국제조세조정에 관한 법률 제2조의2제3항" and "신설 전" in old["규정"]
    assert S.guide(2020, "우회거래")["함께 걸리는 규정"][0]["근거"] == "국제조세조정에 관한 법률 제2조의2제4항"
    assert S.guide(2021, "우회거래")["함께 걸리는 규정"][0]["근거"] == "국제조세조정에 관한 법률 제3조제4항"
    assert S.guide(2018, "기지회사")["함께 걸리는 규정"][1]["근거"] == "법인세법 제1조제1호"


def test_substance_linked_rules():
    by = {s: [x["근거"] for x in S.guide(2024, s)["함께 걸리는 규정"]] for s in S.SCENARIOS}
    assert "상속세 및 증여세법 제45조의2" in by["차명재산"] and "조세범 처벌법 제11조" in by["명의위장 사업자"]
    assert "국제조세조정에 관한 법률 제27조" in by["기지회사"] and "법인세법 제2조제1호" in by["기지회사"]
    assert by["도관회사"][0] == "국제조세조정에 관한 법률 제3조제1항"
    for s in S.SCENARIOS:
        _calc_names(S.guide(2024, s))


# ── 등록 ──
def test_tools_registered_in_international_group():
    names = {t.name for t in asyncio.run(mcp.list_tools())}
    new = {"corporate_residence_guide", "domestic_source_income_guide", "substance_attribution_guide"}
    assert new <= names and new <= set(GROUPS["international"][1])
