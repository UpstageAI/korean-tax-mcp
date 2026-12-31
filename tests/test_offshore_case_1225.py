"""역외 사안 네 고리 안내 — 조문 문언 대조 시험(2026-12-25). 외부 호출 없음.
대조: 국제조세조정에 관한 법률 제36조·제53조·제58조·제59조·제90조·제91조(2026.1.2. 시행본), 부칙 제18588호 제5조·제6조·제19928호 제1조·제3조,
조세범 처벌법 제16조(2021.1.1.), 국세기본법 제26조의2·제47조의2·제47조의3(2026.10.2.)."""
import asyncio

from korean_tax_mcp import offshore_case as O
from korean_tax_mcp.server import mcp
from korean_tax_mcp.tool_groups import GROUPS

# 이 서버의 도구와 계산 MCP(korean-tax-calc-mcp 0.82.x)에 실제로 있는 도구 이름
CALC_TOOLS = {"foreign_tax_credit", "individual_foreign_tax_credit", "cfc_deemed_dividend", "overseas_account_reporting", "overseas_subsidiary_statement", "assessment_limitation"}


def J(r):
    return {p["항목"]: p for p in r["신고·자료 제출 판정"]}


def _tools(r):
    return [t["도구"] for link in r["고리"] for t in link["부를 도구"]]


def test_overview_and_errors():
    r = O.guide()
    assert len(r["고리"]) == 4 and set(r["신고·자료 제출"]) == set(O.HOLDINGS)
    assert "error" in O.guide(2015, "개인") and "error" in O.guide(2024, "단체") and "error" in O.guide(2024, "개인", status="거주자")
    assert "error" in O.guide(2024, "개인", holdings=["해외주식"]) and "error" in O.guide(2024, "개인", structures=["페이퍼컴퍼니"])
    assert "error" in O.guide(2024, "개인", unreported_account_amount=-1)


def test_every_named_tool_exists():
    here = {t.name for t in asyncio.run(mcp.list_tools())}
    for actor in O.ACTORS:
        for status in (None, *O.STATUSES):
            for year in (2016, 2019, 2020, 2021, 2025):
                r = O.guide(year, actor, status, structures=list(O.STRUCTURES), holdings=list(O.HOLDINGS), unreported=list(O.HOLDINGS), fraud=True)
                for name in _tools(r):
                    if name.startswith("계산 MCP "):
                        assert name.removeprefix("계산 MCP ") in CALC_TOOLS, name
                    else:
                        assert name.split("(")[0] in here, (year, name)


def test_link1_by_actor_and_status():
    r = O.guide(2024, "개인")
    assert r["고리"][0]["부를 도구"][0]["도구"] == "residency_check" and r["고리"][0]["상태"] == "확인 필요" and r["고리"][0]["확인할 사실"]
    r = O.guide(2024, "법인")
    assert r["고리"][0]["부를 도구"][0] == {"도구": "corporate_residence_guide", "인자": {"year": 2024}, "용도": "본점·주사무소·실질적 관리장소로 내국법인인지"}
    r = O.guide(2024, "법인", "거주자·내국법인")
    assert "국내외 모든 소득" in r["고리"][0]["효과"] and r["고리"][0]["확인할 사실"] == []


def test_link2_follows_status():
    inside = O.guide(2024, "법인", "거주자·내국법인")["고리"][1]
    assert inside["부를 도구"][0]["도구"] == "계산 MCP foreign_tax_credit"
    assert O.guide(2024, "개인", "거주자·내국법인")["고리"][1]["부를 도구"][0]["도구"] == "계산 MCP individual_foreign_tax_credit"
    outside = O.guide(2024, "개인", "비거주자·외국법인", treaty_country="일본")["고리"][1]
    assert outside["부를 도구"][0]["인자"] == {"year": 2024, "recipient": "비거주자"} and outside["부를 도구"][2]["인자"] == {"country": "일본"}
    assert O.guide(2024, "법인", "비거주자·외국법인")["고리"][1]["부를 도구"][1]["인자"]["taxpayer"] == "외국법인"
    assert O.guide(2024, "개인")["고리"][1]["상태"] == "확인 필요"


def test_link3_structures():
    r = O.guide(2024, "개인", structures=["기지회사", "특수관계 거래", "차명재산"])
    names = [t["도구"] for t in r["고리"][2]["부를 도구"]]
    assert names.count("substance_attribution_guide") == 2 and "transfer_pricing_guide" in names and "nominee_trust_guide" in names
    assert "계산 MCP cfc_deemed_dividend" in names and "corporate_residence_guide" in names
    assert O.guide(2024, "개인")["고리"][2]["상태"] == "해당 구조 입력 없음" and O.guide(2024, "개인")["고리"][2]["부를 도구"] == []
    # 해외현지법인을 보유하면 구조를 넣지 않아도 특정외국법인 확인을 붙인다
    assert "계산 MCP cfc_deemed_dividend" in [t["도구"] for t in O.guide(2024, "법인", holdings=["해외현지법인"])["고리"][2]["부를 도구"]]


def test_account_criminal_threshold():
    kw = dict(holdings=["해외금융계좌"], unreported=["해외금융계좌"])
    j = J(O.guide(2024, "개인", "거주자·내국법인", unreported_account_amount=5_000_000_001, **kw))["해외금융계좌"]
    assert j["판정"] == "미이행" and "50억원 초과라 형사처벌 대상" in j["사유"] and "조세범 처벌법 제16조" in j["근거"]
    j = J(O.guide(2024, "개인", "거주자·내국법인", unreported_account_amount=5_000_000_000, **kw))["해외금융계좌"]
    assert "50억원 이하라 형사처벌 대상 아님" in j["사유"]
    assert O.guide(2024, "개인", "거주자·내국법인", **kw)["고리"][3]["상태"] == "미이행 있음"
    # unreported에만 넣어도 보유로 본다 — 거주자인지 정해지지 않았으면 미이행·처벌을 단정하지 않는다
    r = O.guide(2024, "개인", unreported=["해외부동산"])
    assert J(r)["해외부동산"]["판정"] == "확인 필요" and "고리 1이 정해져야" in J(r)["해외부동산"]["사유"] and r["고리"][3]["상태"] == "확인 필요"
    assert J(O.guide(2024, "개인", "거주자·내국법인", unreported=["해외부동산"]))["해외부동산"]["판정"] == "미이행"
    j = J(O.guide(2024, "개인", unreported_account_amount=6_000_000_000, **kw))["해외금융계좌"]
    assert j["판정"] == "확인 필요" and "거주자·내국법인이면 형사처벌 대상" in j["사유"]
    # 금액만 넣어도 계좌 미신고로 본다
    r = O.guide(2024, "개인", "거주자·내국법인", unreported_account_amount=6_000_000_000)
    assert J(r)["해외금융계좌"]["판정"] == "미이행" and "정당한 사유" in J(r)["해외금융계좌"]["사유"]
    crime = [t for t in r["고리"][3]["부를 도구"] if t["도구"] == "tax_crime_guide"][0]
    assert crime["인자"] == {"act_date": "2025-07-01", "offense": "해외금융계좌 신고의무 불이행", "unreported_amount": 6_000_000_000}
    from korean_tax_mcp import tax_crime
    assert "error" not in tax_crime.guide(**crime["인자"])          # 넘길 인자 그대로 부르면 답이 나온다
    r = O.guide(2024, "개인", "거주자·내국법인", unreported_account_amount=5_000_000_000)
    assert "tax_crime_guide" not in [t["도구"] for t in r["고리"][3]["부를 도구"]]
    # 같은 항목을 두 번 넣어도 판정 줄은 하나
    assert len(O.guide(2024, "개인", holdings=["해외금융계좌", "해외금융계좌"], unreported=["해외금융계좌"])["신고·자료 제출 판정"]) == 1


def test_trust_statement_starts_2025():
    assert J(O.guide(2024, "개인", holdings=["해외신탁"]))["해외신탁"]["판정"] == "해당 없음"
    j = J(O.guide(2025, "개인", holdings=["해외신탁"]))["해외신탁"]
    assert j["판정"] == "의무 확인" and j["근거"].startswith("국제조세조정에 관한 법률 제58조제3항")
    assert "2025.1.1." in O.guide(2025, "개인", holdings=["해외신탁"])["신고·자료 제출"]["해외신탁"]["적용 시기"]


def test_nonresident_has_no_reporting_duty():
    r = O.guide(2024, "개인", "비거주자·외국법인", holdings=["해외금융계좌", "해외현지법인"])
    assert all(x["판정"] == "해당 없음" for x in r["신고·자료 제출 판정"]) and r["고리"][3]["상태"] == "해당 없음"
    assert O.guide(2024, "개인")["고리"][3]["상태"] == "보유 입력 없음"


def test_real_estate_statement_before_2022():
    # 2019년분까지: 그해 조문은 대조하지 않아 확인 필요, 2020년분: 소득세법 제165조의2·법인세법 제121조의2(전부개정 전)
    j = J(O.guide(2019, "개인", "거주자·내국법인", unreported=["해외부동산"]))["해외부동산"]
    assert j["판정"] == "확인 필요" and "소득세법 제165조의2" in j["근거"]
    j = J(O.guide(2020, "개인", "거주자·내국법인", unreported=["해외부동산"]))["해외부동산"]
    assert j["판정"] == "미이행" and j["근거"] == "소득세법 제165조의2제1항(2021.1.1. 전부개정 전), 국제조세조정에 관한 법률 부칙 제17651호 제17조"
    assert J(O.guide(2020, "법인", "거주자·내국법인", holdings=["해외현지법인"]))["해외현지법인"]["근거"].startswith("법인세법 제121조의2제1항")
    # 2021년분: 취득·처분 명세(2021.1.1. 시행본 제58조제1항) + 보유현황은 부칙 제5조
    j = J(O.guide(2021, "개인", "거주자·내국법인", unreported=["해외부동산"]))["해외부동산"]
    assert j["판정"] == "미이행" and "2023.1.1. 이후 위반부터" in j["사유"] and "2021.1.1. 시행본" in j["근거"]
    assert J(O.guide(2021, "개인", holdings=["해외부동산"]))["해외부동산"]["판정"] == "의무 확인"
    assert J(O.guide(2021, "개인", unreported=["해외부동산"]))["해외부동산"]["판정"] == "확인 필요"
    assert J(O.guide(2022, "개인", holdings=["해외부동산"]))["해외부동산"]["판정"] == "의무 확인"


def test_limitation_and_penalty_by_facts():
    eff = lambda **kw: O.guide(kw.pop("year", 2024), "개인", "거주자·내국법인", **kw)["고리"][3]["효과"]
    assert "15년" in eff(holdings=["해외금융계좌"], fraud=True) and "60%" in eff(holdings=["해외금융계좌"], fraud=True)
    assert "10년" in eff(fraud=True) and "40%" in eff(fraud=True)                      # 역외 아님
    assert "부과제척기간 10년" in eff(holdings=["해외부동산"], no_return=True) and "20%" in eff(holdings=["해외부동산"], no_return=True)
    assert "부과제척기간 7년" in eff(no_return=True)
    assert "부과제척기간 7년" in eff(holdings=["해외부동산"]) and "부과제척기간 5년" in eff()
    # 2018년까지 성립분은 역외거래여도 5년·7년
    assert "부과제척기간 7년" in eff(year=2019, holdings=["해외부동산"]) and "부과제척기간 10년" in eff(year=2019, holdings=["해외부동산"], no_return=True)   # 2019년 성립분부터
    assert "부과제척기간 5년" in eff(year=2018, holdings=["해외부동산"]) and "부과제척기간 7년" in eff(year=2018, holdings=["해외부동산"], no_return=True)
    assert "15년" in eff(year=2018, holdings=["해외부동산"], fraud=True)
    r = O.guide(2024, "개인", structures=["도관회사"], fraud=True)
    step = [t for t in r["고리"][3]["부를 도구"] if t["도구"] == "계산 MCP assessment_limitation"][0]
    assert step["인자"] == {"offshore": True, "case": "부정행위"} and "tax_crime_guide" in _tools(r)


def test_exposure_grades():
    by = lambda **kw: {x["대상"]: x for x in O.guide(2025, "개인", **kw)["드러날 가능성"]}
    plain = by(holdings=list(O.HOLDINGS))
    assert [plain[h]["등급"] for h in O.HOLDINGS] == ["높음", "높음", "높음", "중간"]
    hidden = by(holdings=list(O.HOLDINGS), structures=["차명재산"])
    assert hidden["해외금융계좌"]["등급"] == "높음" and "제53조제2항제1호" in hidden["해외금융계좌"]["이유"]
    assert hidden["해외현지법인"]["등급"] == "중간" and hidden["해외부동산"]["등급"] == "중간"
    assert "법정 기준이 아니라" in O.guide(2025, "개인")["드러날 가능성 안내"]
    # 비거주자·외국법인은 의무자가 아니므로 등급을 매기지 않는다
    out = O.guide(2025, "개인", "비거주자·외국법인", holdings=["해외금융계좌"])["드러날 가능성"][0]
    assert out["등급"] == "해당 없음"
    # 상대국을 넣지 않으면 조약 도구 인자에 자리표시 글자를 내보내지 않는다
    assert O.guide(2024, "개인", "비거주자·외국법인")["고리"][1]["부를 도구"][2]["인자"] == {}
    assert any("외국인 거주자" in f for f in O.guide(2025, "개인", holdings=["해외부동산"])["고리"][3]["확인할 사실"])


def test_pre_2021_articles_and_args():
    # 2020년분까지 해외금융계좌는 제34조(전부개정 전), 제재 조문은 붙이지 않는다
    r = O.guide(2018, "개인", "거주자·내국법인", unreported_account_amount=6_000_000_000)
    j = J(r)["해외금융계좌"]
    assert j["판정"] == "미이행" and j["근거"] == "국제조세조정에 관한 법률 제34조제1항·제4항(2021.1.1. 전부개정 전)" and "그해 시행본으로 확인" in j["사유"]
    assert J(O.guide(2021, "개인", "거주자·내국법인", holdings=["해외금융계좌"]))["해외금융계좌"]["근거"].startswith("국제조세조정에 관한 법률 제52조·제53조")
    assert J(O.guide(2018, "법인", "거주자·내국법인", holdings=["해외현지법인"]))["해외현지법인"]["판정"] == "확인 필요"
    assert J(O.guide(2021, "법인", "거주자·내국법인", holdings=["해외현지법인"]))["해외현지법인"]["근거"].endswith("제58조제1항")
    # 첫 고리가 정해지지 않은 개인에게도 개인용 도구·인자
    link = O.guide(2024, "개인")["고리"]
    assert link[0]["부를 도구"][0]["인자"] == {"judgment_year": 2024}
    assert link[1]["부를 도구"][0]["인자"] == {"year": 2024, "recipient": "비거주자"} and link[1]["부를 도구"][1]["도구"] == "계산 MCP individual_foreign_tax_credit"
    assert O.guide(2024, "법인")["고리"][1]["부를 도구"][1]["도구"] == "계산 MCP foreign_tax_credit"
    # 필수 인자가 빠지는 곳은 '추가로 넣을 인자'로 알린다
    t = O.guide(2024, "개인", "비거주자·외국법인")["고리"][1]["부를 도구"][2]
    assert t["인자"] == {} and t["추가로 넣을 인자"][0].startswith("country")
    assert "추가로 넣을 인자" not in O.guide(2024, "개인", "비거주자·외국법인", treaty_country="일본")["고리"][1]["부를 도구"][2]
    four = O.guide(2024, "개인", "거주자·내국법인", fraud=True)["고리"][3]
    by = {x["도구"]: x for x in four["부를 도구"]}
    assert by["계산 MCP assessment_limitation"]["추가로 넣을 인자"][0].startswith("due_date") and by["tax_crime_guide"]["추가로 넣을 인자"][0].startswith("act_date")
    # 상속세·증여세 제척기간은 따로
    assert "제26조의2제4항" in four["효과"] and "안 날부터 1년" in four["효과"]


def test_round3_due_dates_and_args():
    from datetime import date
    from korean_tax_mcp import tax_crime
    # 기한(다음 연도 6.30.)이 지나지 않았으면 미이행·처벌로 단정하지 않고 처벌 안내도 붙이지 않는다
    r = O.guide(2026, "개인", "거주자·내국법인", unreported_account_amount=6_000_000_000, today=date(2026, 12, 25))
    assert J(r)["해외금융계좌"]["판정"] == "확인 필요" and "2027.6.30." in J(r)["해외금융계좌"]["사유"] and "tax_crime_guide" not in _tools(r)
    assert r["고리"][3]["상태"] == "확인 필요"
    r = O.guide(2026, "개인", "거주자·내국법인", unreported_account_amount=6_000_000_000, today=date(2027, 7, 1))
    crime = [t for t in r["고리"][3]["부를 도구"] if t["도구"] == "tax_crime_guide"][0]
    assert J(r)["해외금융계좌"]["판정"] == "미이행" and crime["인자"]["act_date"] == "2027-07-01"
    # 지난 연도는 넘길 인자 그대로 처벌 안내가 열린다
    for year in (2017, 2020, 2021, 2025):
        r = O.guide(year, "개인", "거주자·내국법인", unreported_account_amount=6_000_000_000, today=date(2026, 12, 25))
        crime = [t for t in r["고리"][3]["부를 도구"] if t["도구"] == "tax_crime_guide"][0]
        assert "error" not in tax_crime.guide(**crime["인자"]), year
    # 필수 인자가 있는 도구는 '추가로 넣을 인자'로 알린다
    tp = [t for t in O.guide(2024, "법인", structures=["특수관계 거래"])["고리"][2]["부를 도구"] if t["도구"] == "transfer_pricing_guide"][0]
    assert tp["추가로 넣을 인자"][0].startswith("transaction")
    # 비거주자·외국법인으로 정해지면 특정외국법인 배당간주 계산을 붙이지 않는다
    assert "계산 MCP cfc_deemed_dividend" not in _tools(O.guide(2024, "법인", "비거주자·외국법인", holdings=["해외현지법인"]))
    assert "계산 MCP cfc_deemed_dividend" in _tools(O.guide(2024, "법인", holdings=["해외현지법인"]))
    # 해외현지법인: 요구 조항과 양도·청산 문구는 연도별
    d = lambda y: O.guide(y, "법인", "거주자·내국법인", holdings=["해외현지법인"])["신고·자료 제출"]["해외현지법인"]
    assert "제58조제2항·제3항" in d(2021)["미이행"] and "양도하거나 청산" not in d(2021)["의무"]
    assert "2년 이내에만 요구" in d(2021)["미이행"] and "확인 필요" in d(2021)["미이행"]
    # 2022년분부터는 2025.1.1. 당시 2년이 지나지 않아 2년 제한 없는 현행 제5항(부칙 제19928호 제3조의2)
    assert "제58조제5항·제6항" in d(2022)["미이행"] and "요구할 수 없음" not in d(2022)["미이행"] and "제3조의2" in d(2022)["미이행"]
    assert "양도하거나 청산" not in d(2022)["의무"]
    assert "양도하거나 청산" in d(2023)["의무"] and d(2026)["미이행"].count("제58조제5항·제6항") == 1
    assert "부칙 제17651호 제17조" in d(2020)["근거"] and "2021.6.30." in d(2020)["의무"]


def test_readme_table_is_clean():
    import re
    from pathlib import Path
    root = Path(__file__).resolve().parents[1]
    total = len(asyncio.run(mcp.list_tools()))
    for name in ("README.md", "README-EN.md", "docs/tools.md", "docs/tools-en.md"):
        text = (root / name).read_text(encoding="utf-8")
        assert not re.search(r"^(<<<<<<< |=======$|>>>>>>> )", text, re.M), name          # 병합 충돌 표시가 남지 않게
        if name.startswith("README"):
            continue
        heads = [int(n) for n in re.findall(r"^\| [^|`]+ \((\d+)\) \| `", text, re.M)]
        assert sum(heads) == total, (name, heads)                                          # 묶음 개수의 합 = 도구 수


def test_registered():
    names = {t.name for t in asyncio.run(mcp.list_tools())}
    assert "offshore_case_guide" in names and "offshore_case_guide" in GROUPS["international"][1]


def test_reporting_requirements_from_text_1225():
    """해외 자산 신고 요건 — 조문 원문(제53·54·56·58·59·91조, 시행령 제92조, 부칙 제19928호)과 맞춘 문언."""
    d = O.guide(2026, "개인", "거주자·내국법인", holdings=list(O.HOLDINGS))["신고·자료 제출"]
    acc, sub, re_, tr = (d[h] for h in O.HOLDINGS)
    assert "5억원을 넘는" in acc["의무"] and "종료일 기준" in acc["의무"] and "시행령 제92조" in acc["근거"]
    assert "외국인 거주자" in acc["면제"] and "182일" in acc["면제"] and "해외신탁명세" in acc["면제"]
    assert "수정신고·기한 후 신고" in acc["미이행"] and "90일" in acc["미이행"] and "80% 소명 간주 규정은 없음" in acc["미이행"]
    assert "제1호 자료(해외직접투자의 명세)" in sub["미이행"] and "제5호·제6호" in sub["미이행"] and "80%" in sub["미이행"]
    assert "제1호 또는 제2호" in re_["미이행"] and "처분 명세만" in re_["미이행"]
    assert "제59조제1항제3호" in tr["미이행"] and "10억원" in tr["미이행"] and "제54조제6호" in tr["의무"]
    assert "천재지변" in acc["미이행"] and "천재지변" in re_["미이행"] and "가목" in sub["미이행"]
    assert "2027.1.1. 이후" in O.guide(2025, "개인", holdings=["해외신탁"])["신고·자료 제출"]["해외신탁"]["미이행"]


def test_year_2027_and_calc_handoff_1225():
    from datetime import date
    r = O.guide(2027, "법인", "거주자·내국법인", structures=["기지회사"], holdings=["해외금융계좌", "해외현지법인"], unreported=["해외현지법인"], today=date(2028, 8, 1))
    assert "error" not in r and "2027년 개정 여부" in J(r)["해외금융계좌"]["근거"]
    t3 = r["고리"][2]["부를 도구"][0]
    assert t3["인자"]["year"] == 2026 and "2027년 개정 여부 확인 필요" in t3["안내"]
    c = r["계산 다음 단계"][0]
    assert c["도구"] == "계산 MCP overseas_reporting_obligations" and c["인자"] == {}
    assert any(x.startswith("fiscal_end") for x in c["채울 인자"]) and any("해외금융계좌 신고" in x and "해외직접투자명세등(내지 않았다고 입력)" in x for x in c["채울 인자"])
    # 미이행으로 나와도 금액·면제 기준은 확인 전이므로 filings를 확정값으로 넘기지 않는다
    c = O.guide(2022, "개인", "거주자·내국법인", unreported_account_amount=1, today=date(2024, 1, 1))["계산 다음 단계"][0]
    assert "filings" not in c["인자"] and c["채울 인자"]
    c = O.guide(2026, "개인", "거주자·내국법인", holdings=["해외신탁"])["계산 다음 단계"][0]
    assert "1억원으로 계산" in c["안내"]
    # 개인은 종료일을 채워 주고, 대상이 확정되지 않은 것은 filings에 넣지 않는다
    c = O.guide(2026, "개인", holdings=["해외금융계좌", "해외부동산"])["계산 다음 단계"][0]
    assert c["인자"] == {"fiscal_end": "2026-12-31"} and "해외부동산등명세" in c["채울 인자"][0]
    # 계산 도구가 받지 않는 연도(2021년 이전)와 의무자가 아닌 경우에는 넘기지 않는다
    assert O.guide(2020, "개인", holdings=["해외금융계좌"])["계산 다음 단계"] == []
    assert O.guide(2026, "개인", "비거주자·외국법인", holdings=["해외금융계좌"])["계산 다음 단계"] == []
    assert O.guide(2024, "개인", "거주자·내국법인", holdings=["해외신탁"])["계산 다음 단계"] == []
    assert "error" in O.guide(2028, "개인")
