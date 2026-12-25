"""사후 검토 지적 반영 — 조약 혜택(국외투자기구), 역외 사건 안내."""
from datetime import date

from korean_tax_mcp import offshore_case as O
from korean_tax_mcp import treaty_benefit as T

OK = dict(treaty_in_force=True, resident_of_treaty_country=True, through_fund=True, application_received=True, treaty_shopping_suspected=False, income_kind="배당")


def _row(r, name):
    return [x for x in r["판정"] if x["항목"] == name][0]


def test_partial_proof_blocks_only_that_part():
    r = T.guide("2025-03-10", "외국법인", fund_case="투자자 미입증", **OK)
    assert r["결론"].startswith("투자자를 입증하지 못한 부분은") and "투자자 입증" in r["결론"]
    assert "입증하지 못한 부분만" in r["계산 다음 단계"][0]["용도"]
    # 혜택 전체를 막는 사유는 그대로 일괄 차단
    r = T.guide("2025-03-10", "외국법인", treaty_in_force=True, resident_of_treaty_country=False)
    assert r["결론"].startswith("조약 혜택 적용 안 됨")


def test_fund_owner_conflict_is_asked():
    r = T.guide("2025-03-10", "외국법인", fund_case="조약상 납세의무자", beneficial_owner=False, **OK)
    assert _row(r, "실질귀속자")["판정"] == "확인 필요" and r["결론"].startswith("확인 필요")
    r = T.guide("2025-03-10", "외국법인", fund_case="조약상 납세의무자", **OK)
    assert _row(r, "실질귀속자")["판정"] == "충족"


def test_before_fund_rule_owner_input_is_used():
    # 2020.1.1. 전에는 특례가 없어 받는 자가 실질귀속자인지로 판정
    r = T.guide("2019-06-10", "외국법인", beneficial_owner=False, **OK)
    assert _row(r, "실질귀속자")["판정"] == "미충족" and r["결론"].startswith("조약 혜택 적용 안 됨")
    r = T.guide("2019-06-10", "외국법인", **OK)
    assert _row(r, "실질귀속자")["판정"] == "확인 필요"


def test_fund_procedure_paragraph():
    own = T.guide("2025-03-10", "외국법인", fund_case="조약상 납세의무자", **OK)["절차"]
    assert any("제1항)" in x and "국가별 현황" in x for x in own) and not any("제2항)" in x for x in own)
    inv = T.guide("2025-03-10", "외국법인", fund_case="투자자 입증", **OK)["절차"]
    assert any("제2항)" in x for x in inv)
    # 비거주자(소득세법)에는 제1항 후단이 없다
    own = T.guide("2025-03-10", "비거주자", fund_case="조약상 납세의무자", **OK)["절차"]
    assert not any("국가별 현황" in x for x in own)


def test_offshore_exposure_follows_year():
    r = O.guide(2023, "개인", status="거주자·내국법인", holdings=["해외신탁", "해외금융계좌"], structures=["차명재산"])
    e = {x["대상"]: x for x in r["드러날 가능성"]}
    assert e["해외신탁"]["등급"] == "해당 없음"
    assert "각각 그 계좌를 보유한 것으로 보아(제53조제2항제1호)" in e["해외금융계좌"]["이유"] and "모두 신고의무자" not in e["해외금융계좌"]["이유"]
    r = O.guide(2019, "개인", status="거주자·내국법인", holdings=["해외금융계좌"], structures=["차명재산"])
    why = r["드러날 가능성"][0]["이유"]
    assert "제34조제4항" in why and "제53조" not in why
    r = O.guide(2025, "개인", status="거주자·내국법인", holdings=["해외신탁"])
    assert r["드러날 가능성"][0]["등급"] == "중간"


def test_offshore_wording():
    d = O.guide()["신고·자료 제출"]
    for k in ("해외부동산", "해외신탁"):
        assert "소득세법 제3조제1항 단서의 외국인 거주자는 제외" in d[k]["의무"]
    r = O.guide(2025, "법인", status="비거주자·외국법인")
    assert "부동산소득" in r["고리"][1]["효과"] and "법인세법 제91조" in r["고리"][1]["효과"]


def test_2021_overseas_real_estate_before_due():
    kw = dict(status="거주자·내국법인", holdings=["해외부동산"], unreported=["해외부동산"])
    r = O.guide(2021, "개인", today=date(2022, 6, 1), **kw)
    assert [x for x in r["신고·자료 제출 판정"] if x["항목"] == "해외부동산"][0]["판정"] == "확인 필요"
    r = O.guide(2021, "개인", today=date(2022, 7, 5), **kw)
    assert [x for x in r["신고·자료 제출 판정"] if x["항목"] == "해외부동산"][0]["판정"] == "미이행"


def test_review_notes_1226y():
    from korean_tax_mcp import retirement_income as RI
    r = RI.guide("2025-03-31")
    row = [x for x in r["요건"] if x["항목"] == "과세이연"][0]
    assert "원천징수영수증" in row["내용"] and "제3항" in row["근거"]
    # 외국법인: 부동산등양도소득을 개인이 지급하면 원천징수 대상이 아님
    assert "제98조제1항 괄호" in O.guide(2025, "법인", status="비거주자·외국법인")["고리"][1]["효과"]
    # 2024년분까지 해외신탁: 분류 대상이 아니라는 뜻임을 밝힘
    e = O.guide(2024, "개인", status="거주자·내국법인", holdings=["해외신탁"])["드러날 가능성"][0]
    assert e["등급"] == "해당 없음" and "드러나지 않는다는 뜻은 아님" in e["이유"]
    # 조문 번호의 2020/2021 경계 — 옛 번호로 바뀌는 것은 보유 간주 조항뿐
    kw = dict(status="거주자·내국법인", holdings=["해외금융계좌"], structures=["차명재산"])
    assert "전부개정 전 제34조제4항" in O.guide(2020, "개인", **kw)["드러날 가능성"][0]["이유"]
    assert "제53조제2항제1호" in O.guide(2021, "개인", **kw)["드러날 가능성"][0]["이유"]


def test_fund_conflict_edges():
    for day in ("2020-06-10", "2021-06-10"):       # 그 지급일의 시행본 문언이 달라 원래 '확인 필요'
        r = T.guide(day, "외국법인", fund_case="조약상 납세의무자", beneficial_owner=False, **OK)
        assert _row(r, "실질귀속자")["판정"] == "확인 필요"
    r = T.guide("2025-03-10", "외국법인", fund_case="조약상 수익적 소유자", beneficial_owner=False, **OK)
    assert _row(r, "실질귀속자")["판정"] == "확인 필요" and "제2호" in _row(r, "실질귀속자")["사유"]
    # 비과세·면제도 기구가 실질귀속자면 제1항, 투자자면 제2항
    own = T.guide("2025-03-10", "외국법인", benefit="비과세·면제", fund_case="조약상 납세의무자", **OK)["절차"]
    assert any("제98조의4제1항)" in x for x in own) and not any("제98조의4제2항)" in x for x in own)
    inv = T.guide("2025-03-10", "외국법인", benefit="비과세·면제", fund_case="투자자 입증", **OK)["절차"]
    assert any("제98조의4제2항)" in x for x in inv)
