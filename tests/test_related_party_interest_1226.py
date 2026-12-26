"""related_party_interest_guide — 사업연도별 조문(전부개정 전후)·적용례 경계·적용 순서. 네트워크 호출 없음."""
from korean_tax_mcp import related_party_interest as R


def _row(r, item):
    return next(x for x in r["판정"] if x["항목"] == item)


ALL_IN = dict(from_controlling_shareholder=True, from_foreign_related=True, financial=False, arm_length_proven=False,
              hybrid_instrument=True, taxed_by_counterpart=False)


def test_summary_and_input_errors():
    r = R.guide()
    assert len(r["순서"]) == 5 and "한계" in r
    assert "error" in R.guide(year=2015) and "error" in R.guide(year=2027) and "error" in R.guide(year="x")
    assert "error" in R.guide(year=2024, borrower="개인")


def test_articles_switch_at_2021_fiscal_year_start():
    old, new = R.guide(year=2020, **ALL_IN), R.guide(year=2021, **ALL_IN)
    assert _row(old, "과소자본")["근거"].startswith("구 국제조세조정에 관한 법률 제14조제1항")
    assert _row(old, "소득 대비 과다이자")["근거"].startswith("구 국제조세조정에 관한 법률 제15조의2제1항")
    assert _row(old, "혼성금융상품")["근거"] == "구 국제조세조정에 관한 법률 제15조의3제1항"
    assert _row(new, "과소자본")["근거"] == "국제조세조정에 관한 법률 제22조제2항"
    assert _row(new, "소득 대비 과다이자")["근거"].startswith("국제조세조정에 관한 법률 제24조제2항")
    assert _row(new, "혼성금융상품")["근거"] == "국제조세조정에 관한 법률 제25조제2항"
    # 혼성: 2020년까지는 지급한 사업연도 손금불산입, 2021년부터는 적정기간 종료 사업연도 익금산입 + 2021.1.1. 전 지급분 경과조치
    assert "손금불산입하고 기타사외유출" in _row(old, "혼성금융상품")["사유"]
    s = _row(new, "혼성금융상품")["사유"]
    assert "적정기간 종료일이 속하는 사업연도에 익금산입" in s and "부칙 제17651호 제24조" in s
    # 과소자본 항 번호: 증명·상계·이자율
    assert "상계(제4항)" in _row(old, "과소자본")["사유"] and "상계(제5항)" in _row(new, "과소자본")["사유"]
    assert _row(R.guide(year=2020, from_controlling_shareholder=True, arm_length_proven=True), "과소자본")["근거"].endswith("제14조제3항")
    assert _row(R.guide(year=2021, from_controlling_shareholder=True, arm_length_proven=True), "과소자본")["근거"].endswith("제22조제4항")
    assert "손금불산입(제5항" in _row(old, "과소자본")["사유"] and "손금불산입(제6항" in _row(new, "과소자본")["사유"]


def test_excess_interest_from_2019_fiscal_year_start():
    assert _row(R.guide(year=2018, **ALL_IN), "소득 대비 과다이자")["판정"] == "해당 없음"
    assert "제17651호 부칙 제6조" in _row(R.guide(year=2018, **ALL_IN), "소득 대비 과다이자")["근거"]
    assert _row(R.guide(year=2019, **ALL_IN), "소득 대비 과다이자")["판정"] == "적용 대상"
    # 금융·보험업은 배제, 업종을 모르면 확인 필요
    assert _row(R.guide(year=2024, from_foreign_related=True, financial=True), "소득 대비 과다이자")["판정"] == "해당 없음"
    assert _row(R.guide(year=2024, from_foreign_related=True), "소득 대비 과다이자")["판정"] == "확인 필요"


def test_order_rule_by_year():
    o19, o20 = R.guide(year=2019, **ALL_IN)["적용 순서"], R.guide(year=2020, **ALL_IN)["적용 순서"]
    assert o19["판정"] == o20["판정"] == "적용" and "구 제16조제1항" in o19["내용"] and "같으면 제14조" in o20["내용"]
    assert "제4조의2" not in o19["내용"] and "제4조의2" in o20["내용"]                 # 2019.12.31. 개정으로 추가
    for y in (2016, 2017):                                                            # 구 제16조 2016.1.1.·2017.3.28. 시행본: 제14조 우선, 높은 이자율부터
        o = R.guide(year=y, **ALL_IN)["적용 순서"]
        assert o["판정"] == "적용" and "구 제16조제1항" in o["내용"] and "같은 조 제2항" in o["내용"] and "제15조의3" not in o["근거"]
    o = R.guide(year=2018, **ALL_IN)["적용 순서"]                                      # 법률 제15221호 개정규정: 2018.1.1. 이후 개시 과세연도분부터
    assert o["판정"] == "적용" and "제15조의2에 관한 부분" in o["내용"] and "제16조제2항·제3항" in o["내용"] and "제15221호 부칙 제1조·제2조" in o["근거"]
    assert "제16843호" in o20["내용"] and "대조하지 않" not in o20["내용"]
    o24, o25 = R.guide(year=2024, **ALL_IN)["적용 순서"]["내용"], R.guide(year=2025, **ALL_IN)["적용 순서"]["내용"]
    assert "크게 계산되는 것 하나만" in o24 and "같으면 제22조" in o24
    assert "제40조" not in o24 and "2024.7.19. 시행본" in o24
    assert "제40조" in o25 and "부칙 제20612호 제4조" in o25


def test_hybrid_filing_and_early_years():
    for y in (2016, 2017):        # 구 제15조의3은 법률 제15221호(2018.1.1. 시행) — 시행 이후 개시하는 과세연도분부터(부칙 제2조)
        r = _row(R.guide(year=y, **ALL_IN), "혼성금융상품")
        assert r["판정"] == "해당 없음" and "제15221호 부칙 제1조·제2조" in r["근거"]
    r = _row(R.guide(year=2018, **ALL_IN), "혼성금융상품")
    assert r["판정"] != "해당 없음" and "부칙 제2조" in r["사유"] and "대조하지 못" not in r["사유"]
    for y in (2021, 2022):        # 제출 의무는 별도 적용례가 없어 확인 필요, 과태료는 없음
        s = _row(R.guide(year=y, **ALL_IN), "혼성금융상품")["사유"]
        assert "제25조제3항" in s and "확인 필요" in s and "이 사업연도 지급분에는 없음" in s
    s = _row(R.guide(year=2023, **ALL_IN), "혼성금융상품")["사유"]
    assert "제25조제3항" in s and "제출하지 않으면 과태료" in s
    # 금융·보험업 법인이 발행한 상품은 제외(시행령 제57조 단서) — 전부개정 전은 그해 시행령 확인
    assert _row(R.guide(year=2024, **(ALL_IN | {"financial": True})), "혼성금융상품")["판정"] == "해당 없음"
    assert _row(R.guide(year=2020, **(ALL_IN | {"financial": True})), "혼성금융상품")["판정"] == "확인 필요"
    assert _row(R.guide(year=2024, hybrid_instrument=True, taxed_by_counterpart=True), "혼성금융상품")["판정"] == "해당 없음"


def test_thin_cap_facts_and_calc_handoff():
    r = R.guide(year=2024, from_controlling_shareholder=False, from_shareholder_related=False, guaranteed_by_controlling_shareholder=False)
    assert _row(r, "과소자본")["판정"] == "해당 없음"
    assert _row(R.guide(year=2024, guaranteed_by_controlling_shareholder=True, arm_length_proven=True), "과소자본")["판정"] == "해당 없음"
    r = R.guide(year=2024, **ALL_IN)
    assert _row(r, "과소자본")["판정"] == "적용 대상" and r["결론"].startswith("적용 대상")
    tools = {c["도구"].split()[2].split("(")[0]: c for c in r["계산 다음 단계"]}
    assert set(tools) == {"thin_capitalization", "excess_interest_limits"}       # 계산 MCP의 실제 도구 이름
    assert tools["thin_capitalization"]["인자"] == {"year": 2024, "ratio": 2}
    assert tools["excess_interest_limits"]["인자"] == {"year": 2024, "financial": False}
    assert R.guide(year=2024, **(ALL_IN | {"financial": True}))["계산 다음 단계"][0]["인자"]["ratio"] == 6
    # 계산 MCP가 받지 않는 연도는 알림
    r = R.guide(year=2021, **ALL_IN)
    assert "2022~2027" in next(c for c in r["계산 다음 단계"] if "excess_interest_limits" in c["도구"])["안내"]
    # 모르는 사실은 확인 필요로 남김
    r = R.guide(year=2024)
    assert r["결론"].startswith("확인 필요") and len(r["확인 필요"]) >= 4


def test_old_law_permanent_establishment_scope_flagged():
    s = _row(R.guide(year=2020, borrower="외국법인 국내사업장", **ALL_IN), "소득 대비 과다이자")
    assert s["판정"] == "확인 필요" and "이 장에서 같다" in s["사유"]
    assert _row(R.guide(year=2020, borrower="외국법인 국내사업장", **ALL_IN), "혼성금융상품")["판정"] == "확인 필요"
    assert _row(R.guide(year=2021, borrower="외국법인 국내사업장", **ALL_IN), "소득 대비 과다이자")["판정"] == "적용 대상"
