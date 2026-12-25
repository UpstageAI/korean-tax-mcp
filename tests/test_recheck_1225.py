"""조문 원문과 다시 대조해 고친 것 — 조문에 있는데 판정에 빠져 있던 요건·예외."""
from korean_tax_mcp import corporate_residence as cr

IN = dict(board_meeting_place="국내", executive_work_place="국내", senior_management_place="국내", accounting_records_place="국내")
OUT = {k: "국외" for k in IN}


def test_place_of_management_alone_does_not_make_a_non_corporation_domestic():
    r = cr.guide(2024, False, False, **IN, foreign_entity_criteria=[])
    assert r["결론"].startswith("확인 필요") and "법인인지" in r["결론"]
    assert any(j["항목"] == "법인 여부" and j["판정"] == "확인 필요" for j in r["판정"])
    r = cr.guide(2024, False, False, **IN, foreign_entity_criteria=["독립한 권리·의무 주체"])      # 2019.2.12. 삭제된 기준만
    assert r["결론"].startswith("확인 필요")
    r = cr.guide(2018, False, False, **IN, foreign_entity_criteria=["독립한 권리·의무 주체"])
    assert r["결론"].startswith("내국법인")
    r = cr.guide(2024, False, False, **IN, foreign_entity_criteria=["설립지 법상 법인격"])
    assert r["결론"].startswith("내국법인")
    r = cr.guide(2024, False, False, **IN)
    assert r["결론"].startswith("내국법인") and any(j["항목"] == "법인 여부" and j["판정"] == "전제" for j in r["판정"])


def test_head_office_in_korea_needs_no_entity_line():
    r = cr.guide(2024, True)
    assert r["결론"].startswith("내국법인") and not any(j["항목"] == "법인 여부" for j in r["판정"])
    assert "국가·지방자치단체" in r["효과"] and "제3조제2항" in r["효과"]
    assert "제2조제3항" in cr.guide(2018, True)["효과"]


def test_nonprofit_foreign_corporation_keeps_land_gain_tax():
    r = cr.guide(2024, False, False, **OUT, foreign_entity_criteria=["설립지 법상 법인격"])
    assert r["결론"].startswith("외국법인") and "토지등 양도소득은 그대로 과세" in r["효과"] and "수익사업에서 생기는 소득만" not in r["효과"]


def test_entity_outside_both_definitions_still_leaves_withholding_duty():
    r = cr.guide(2024, False, False, **OUT, foreign_entity_criteria=[])
    assert "납세의무자가 아니고" not in r["효과"] and "원천징수하는 자의 납부의무(법인세법 제3조제4항)" in r["효과"]
    assert "법인세법 제2조제5항" in cr.guide(2018, False, False, **OUT, foreign_entity_criteria=[])["효과"]


from korean_tax_mcp import domestic_source_income as ds


def _row(r, name):
    return next(j for j in r["판정"] if j["항목"] == name)


def test_nonresident_property_gain_withholding_exemption_and_proviso():
    r = ds.guide(2026, "비거주자", "부동산등양도", asset_in_korea=True, has_pe=False, payer_is_individual=False)
    m = _row(r, "과세방식")
    assert "제156조제15항" in m["사유"] and "제15항" in m["근거"] and "제121조제2항 단서" in m["사유"]
    assert any("미리 납부" in c for c in r["확인 필요"]) and any("사업연도 개시일" in c for c in r["확인 필요"])
    assert any("상호합의" in c for c in r["확인 필요"])
    assert not any("상호합의" in c for c in ds.guide(2019, "비거주자", "부동산등양도", asset_in_korea=True, has_pe=False, payer_is_individual=False)["확인 필요"])


def test_nonresident_personal_service_can_elect_aggregate_taxation():
    r = ds.guide(2026, "비거주자", "인적용역", performed_in_korea=True, has_pe=False)
    assert "제121조제5항" in _row(r, "과세방식")["사유"]
    assert "제121조제5항" not in _row(ds.guide(2026, "비거주자", "이자", payer_in_korea=True, has_pe=False), "과세방식")["사유"]


def test_equipment_lease_may_be_royalty_under_treaty_from_2022():
    r = ds.guide(2026, "외국법인", "선박등임대", payer_in_korea=True, has_pe=False)
    assert any("사용료소득으로 구분" in c for c in r["확인 필요"])
    # 사용료 호 후단은 2021.1.1. 시행이지만 부칙(법률 제17652호 제12조·제17757호 제21조)이 2013.1.1. 이후 지급분부터 적용
    for y in (2016, 2020, 2021):
        assert any("사용료소득으로 구분" in c and "2013.1.1. 이후 지급분부터" in c for c in ds.guide(y, "외국법인", "선박등임대", payer_in_korea=True, has_pe=False)["확인 필요"]), y
    assert not any("사용료소득으로 구분" in c for c in ds.guide(2026, "외국법인", "배당", payer_in_korea=True, has_pe=False)["확인 필요"])


def test_withholding_base_exceptions_and_deemed_domestic_payment():
    r = ds.guide(2026, "외국법인", "유가증권양도", asset_in_korea=True, has_pe=False)
    assert any("정상가격" in c and "제92조제2항제2호" in c for c in r["확인 필요"])
    r = ds.guide(2026, "비거주자", "기타", has_pe=False)
    assert any("제84조" in c for c in r["확인 필요"]) and any("제126조제1항제2호" in c for c in r["확인 필요"]) and any("제156조제3항" in c for c in r["확인 필요"])
    r = ds.guide(2026, "외국법인", "이자", payer_in_korea=True, has_pe=False)
    assert any("법인세법 제98조제9항" in c for c in r["확인 필요"])
    assert "제한세율 적용신청서" in r["계산 다음 단계"][0]["용도"] and "제98조의6" in r["계산 다음 단계"][0]["용도"]
    r = ds.guide(2026, "외국법인", "이자", payer_in_korea=True, has_pe=True, attributable_to_pe=True)       # 신고납부면 원천징수 안내를 붙이지 않는다
    assert not any("제98조제9항" in c for c in r["확인 필요"])


def test_old_royalty_proviso_second_sentence_and_registration_basis():
    r = ds.guide(2019, "외국법인", "사용료", paid_in_korea=True, has_pe=False)
    assert any("국외에서 등록된 특허권등" in c for c in r["확인 필요"])
    r = ds.guide(2026, "외국법인", "인적용역", performed_in_korea=True, has_pe=True, attributable_to_pe=True)
    assert "제111조" in _row(r, "국내사업장 귀속분의 원천징수")["사유"] and "사업소득으로 구분하는 경우 포함" in _row(r, "국내사업장 귀속분의 원천징수")["사유"]
    r = ds.guide(2026, "비거주자", "인적용역", performed_in_korea=True, has_pe=True, attributable_to_pe=True)
    assert "제168조" in _row(r, "국내사업장 귀속분의 원천징수")["사유"]
    assert "부동산소득소득" not in ds.guide(2026, "외국법인", "부동산소득", asset_in_korea=True)["결론"]


from korean_tax_mcp import global_minimum_tax as gmt

GMT = dict(prior_revenues_eur=[8e8, 8e8, 8e8, 8e8], multinational=True, located_in_korea=True, excluded_entity="해당 없음")


def test_gmt_investment_entity_and_partially_owned_parent_exceptions():
    r = gmt.guide("2026-01-01", role="부분소유모기업", holds_low_taxed_entity=True, **GMT)
    notes = " ".join(r["역할별 과세"])
    assert "제6항" in notes and "투자구성기업" in notes and "국외 저율과세구성기업" in notes
    assert any("모두 보유한 다른 부분소유모기업" in c for c in r["확인 필요"])
    r = gmt.guide("2025-01-01", role="그 밖의 구성기업", **GMT)
    assert "투자구성기업 제외 — 제73조제5항" in " ".join(r["역할별 과세"]) and any("투자구성기업인지" in c for c in r["확인 필요"])
    r = gmt.guide("2026-01-01", role="중간모기업", holds_low_taxed_entity=True, **GMT)
    assert "지배지분을 직접 또는 간접으로 보유하는 다른 중간모기업" in " ".join(r["역할별 과세"])
    r = gmt.guide("2026-01-01", role="최종모기업", holds_low_taxed_entity=True, **GMT)
    assert not any("투자구성기업인지" in c for c in r["확인 필요"])


def test_gmt_filing_duty_remains_and_revenue_is_annualised():
    r = gmt.guide("2025-01-01", fiscal_year_end="2025-12-31", first_year=False, role="그 밖의 구성기업", **GMT)
    assert "제4항" in r["신고"]["안내"] and "대통령령으로 정하는 경우" in r["신고"]["안내"]
    assert "12개월로 환산" in next(j["사유"] for j in r["판정"] if j["항목"] == "연결매출액")


from korean_tax_mcp import treaty_benefit as tb


def test_treaty_unincorporated_fund_cannot_use_item_one():
    r = tb.guide("2024-05-01", recipient="외국법인", through_fund=True, fund_case="조약상 납세의무자", treaty_shopping_suspected=False, application_received=True)
    row = next(j for j in r["판정"] if j["항목"] == "실질귀속자")
    assert "법인 아닌 단체" in row["사유"] and any("제2호·제3호" in c for c in r["확인 필요"])
    r = tb.guide("2024-05-01", recipient="외국법인", through_fund=True, fund_case="조약상 수익적 소유자", treaty_shopping_suspected=False, application_received=True)
    assert "법인 아닌 단체" not in next(j for j in r["판정"] if j["항목"] == "실질귀속자")["사유"]


def test_treaty_filing_deadline_exception_and_presumption():
    r = tb.guide("2026-03-02", recipient="외국법인", beneficial_owner=True, treaty_shopping_suspected=True, application_received=True)
    text = " ".join(map(str, r.values()))
    assert "휴업일·폐업일이 속하는 달의 다음다음 달 말일" in text and "제한세율에 오류" in text
    assert any("50% 이하" in c and "10억원" in c for c in r["확인 필요"])
    r = tb.guide("2026-03-02", recipient="외국법인", beneficial_owner=False, application_received=True)
    assert "제3조제1항" in next(j for j in r["판정"] if j["항목"] == "실질귀속자")["근거"]
    r = tb.guide("2019-03-02", recipient="외국법인", beneficial_owner=False, application_received=True)
    assert "제2조의2제1항" in next(j for j in r["판정"] if j["항목"] == "실질귀속자")["근거"]


def test_timing_table_rows_follow_the_decree_text():
    from korean_tax_mcp import timing_rules as T
    rows = {r["항목"]: r for r in T._DATA["규칙"]}
    assert any(r["근거"] == "소득세법 시행령 제162조제1항제10호" and "100분의 50 이상이 양도되는 날" in r["시기"] for r in rows.values())
    assert "취득시기만" in rows["상속·증여로 취득한 자산"]["여기서 기산"] and "순서 규칙" in rows["양도한 자산의 취득시기가 분명하지 않은 경우"]["여기서 기산"]
    assert "과세표준이 되는 금액이 발생한 달" in rows["원칙"]["여기서 기산"]
    late = rows["가산세(납부지연·원천징수 등 납부지연, 법정납부기한 후 1일마다 경과분)"]
    assert "제47조의5제1항제2호" in late["시기"] and "가산세(무신고·과소신고·초과환급신고)" in rows
    assert any("증여할 목적으로" in k for k in rows) and any("지하수" in r["시기"] for r in rows.values())
    assert all("환급·공제·감면" in r["여기서 기산"] for r in rows.values() if r["세목"] == "지방" and r["구분"] == "부과제척기간 기산일" and "10년" in r.get("여기서 기산", ""))


def test_review_fixes_follow_the_year_and_the_text():
    from korean_tax_mcp import corporate_residence as cr, domestic_source_income as ds, treaty_benefit as tb
    s = str(ds.guide(2026, "외국법인", "기타", has_pe=False))
    assert "제93조제10호다목의 소득(국내에 있는 자산을 증여받아 생기는 소득)" in s and "제98조제1항제8호 괄호" in s
    assert "제98조제1항제3호 괄호" in str(ds.guide(2018, "외국법인", "기타", has_pe=False))
    s = str(ds.guide(2018, "비거주자", "유가증권양도", asset_in_korea=True, has_pe=False))
    assert "제156조제1항제5호 괄호, 제126조제3항" in s and "제7호 괄호" not in s
    assert "증명하는 서류" not in str(ds.guide(2018, "외국법인", "이자", payer_in_korea=True, has_pe=False))
    assert "증명하는 서류" in str(ds.guide(2023, "외국법인", "이자", payer_in_korea=True, has_pe=False))
    s = str(ds.guide(2026, "비거주자", "부동산등양도", asset_in_korea=True, has_pe=False, payer_is_individual=True))
    assert "제156조제15항" not in s and "제121조제2항 단서" in s
    assert "제156조제15항" not in str(ds.guide(2026, "비거주자", "부동산등양도", asset_in_korea=True, has_pe=True, attributable_to_pe=True, payer_is_individual=False))
    assert "제156조제15항" in str(ds.guide(2026, "비거주자", "부동산등양도", asset_in_korea=True, has_pe=False, payer_is_individual=False))
    s = str(ds.guide(2021, "외국법인", "선박등임대", payer_in_korea=True, has_pe=False))
    assert "2021 시행본은 이 도구가 대조하지 않음" not in s and "부칙 제12조" in s and "2022.12.31." not in s
    r = tb.guide("2019-03-02", recipient="외국법인", beneficial_owner=True, treaty_shopping_suspected=False, application_received=True)
    assert "오류가 있는 경우" not in str(r)
    r = tb.guide("2024-03-02", recipient="외국법인", beneficial_owner=True, treaty_shopping_suspected=False, application_received=True)
    assert "오류가 있는 경우" in str(r)
