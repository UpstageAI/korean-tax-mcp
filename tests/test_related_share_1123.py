"""특수관계 거래 비중 — 근거 없는 관행값(20%·25%)을 빼고 법령으로 거슬러 올라가는 신호로(2026-11-23).

2026-12-26 결정으로 바뀜: 판정은 특수관계 수익·비용 합산 ÷ 매출 25%(해외 통례 — 법령 기준 아님, related_share.json '합산 기준'),
한쪽 50%(의존 신호)는 실질 지배 신호로 표시(검토 도구는 사람 확인). 합산을 다 못 보면 아는 것만 더한 값이 25% 이상일 때만 다름, 아니면 불명.

- 숫자는 data/related_share.json 한 곳: 의존 신호 50%(국조법 시행령 제2조②3호 다목 준용, 사람 확인), 참고선 30%·중견 40%·중소 50%(상증법 제45조의3 — 목적이 다른 규정, 표시만).
- transfer_pricing_guide(계산 MCP로 넘기는 control_dependence)와 tp_comparability_review(R5)가 같은 값을 읽는다.
- 모델 호출 없음(숫자만 주는 후보 — 문장 신호는 judgments=[]로 비움).
"""
import json
import os

from korean_tax_mcp import related_share as RS
from korean_tax_mcp import tp_review as TR
from korean_tax_mcp import transfer_pricing as T

TESTED = {"role": "판매", "products": "화학 기초제품", "channel": "국내 수요처에 1차 도매"}


def _review(cands, rules=None):
    return TR.review(TESTED, cands, judgments={"판정": []}, rules=rules)


def _by(out):
    return {r["후보"]: r for r in out["후보별 권고"]}


def _r5(r):
    return next((s for s in r["신호"] if s["신호"] == "R5"), None)


def test_one_place_two_tools_same_value():
    h = T.selection_criteria("재화")["넘길 값"]["kr_comparable_profile_compare"]["rules"]
    assert h["control_dependence"] == RS.DEPENDENCE == 0.5 and h["related_total_max"] == RS.TOTAL == 0.25
    scr = T.selection_criteria("재화")["넘길 값"]["tp_comparable_screen"]["screens"]
    assert scr["related_total_max"] == RS.TOTAL and "related_max" not in scr and "related_purchase_max" not in scr   # 50%를 선별 판정선으로 넘기지 않음
    assert TR.DEFAULT_RULES["related_total_max"] == RS.TOTAL
    raw = json.load(open(os.path.join(os.path.dirname(RS.__file__), "data", "related_share.json"), encoding="utf-8"))
    assert raw["의존 신호"]["값"] == RS.DEPENDENCE and raw["참고선"]["값"] == {"일반": 0.3, "중견": 0.4, "중소": 0.5}
    out = _review([{"name": "가", "related_sales": 0.5}])
    assert _r5(_by(out)["가"])["특수관계 거래 비중"]["의존 신호"]["기준"] == h["control_dependence"]
    assert out["기준값"]["특수관계 거래 비중"]["의존 신호"]["값"] == h["control_dependence"]


def test_no_practice_default_left():
    assert TR.DEFAULT_RULES["related_review"] is None
    for rows in (T.selection_criteria("재화")["kr_comparable_profile_compare"], T.selection_criteria("재화")["tp_comparable_screen"]):
        assert not any(isinstance(r["값"], float) and r["값"] in (0.2, 0.25) and "related" in r["키"] and r["키"] != "related_total_max" for r in rows)
        tot = next(r for r in rows if r["키"] == "related_total_max")                 # 25%는 합산 기준 하나뿐 — 해외 통례이고 법령 기준 아님을 적음
        assert tot["값"] == 0.25 and "해외 통례" in tot["성격"] and "법령 기준이 아님" in tot["출처"] and "국내 관행은 확인하지 못함" in tot["출처"] and "숫자 문턱이 없고" in tot["출처"]
    sig = json.load(open(os.path.join(os.path.dirname(RS.__file__), "data", "tp_review_signals.json"), encoding="utf-8"))
    txt = json.dumps(sig["숫자 기준"]["related_review"], ensure_ascii=False)
    assert "2007누29392" not in txt and "2019-0179" not in txt and "숫자 기준 없음" in txt


def test_combined_25_and_control_signal_50():
    out = _by(_review([{"name": "매출24", "related_sales": 0.24}, {"name": "매출25", "related_sales": 0.25},
                       {"name": "매입60", "related_sales": 0.05, "related_purchase": 0.6}, {"name": "매입30", "related_purchase": 0.3}]))
    assert _r5(out["매출24"])["판정"] == "불명" and "빠진 갈래" in _r5(out["매출24"])["이유"]      # 매입·그 밖의 비용을 몰라 독립성 확인 못 함
    assert _r5(out["매출25"])["판정"] == "다름" and "합산 25.0%" in _r5(out["매출25"])["이유"] and "해외 통례" in _r5(out["매출25"])["선별에서"]
    assert _r5(out["매입60"])["판정"] == "다름" and "실질 지배 신호" in _r5(out["매입60"])["이유"] and "선별에서" not in _r5(out["매입60"])   # 한쪽 50%는 표시(선별 판정선 아님)
    assert _r5(out["매입30"])["판정"] == "불명"
    for n in ("매출25", "매입60"):
        assert out[n]["권고"] == "사람 확인" and "특수관계 거래 비중" in out[n]["이유"]   # 사람 확인 — 자동 제외 아님
        assert "다목" in _r5(out[n])["기준"] and "합산 기준 25%" in _r5(out[n])["기준"]
    assert out["매출24"]["권고"] != "제외 후보" and out["매입30"]["권고"] != "제외 후보"
    r = _review([{"name": "매출24", "related_sales": 0.24}])
    assert any("합산(수익+비용 ÷ 매출)을 다 못 본 후보 1곳" in x for x in r["못 한 검사"])


def test_combined_with_amounts_and_service_fees():
    """계산 MCP 프로필의 금액(related_amounts)과 모델이 읽은 외주비·수수료로 합산 — 매출 쪽·비용 쪽·합산을 함께 보임."""
    note = "특수관계자 거래 (단위: 천원)\n특수관계자 | 매출 | 매입 | 외주비 | 판매수수료\n가상모회사 | 10,000 | 20,000 | 150,000 | 30,000"
    c = {"name": "가", "related_sales": 0.01, "related_amounts": {"매출액": 1_000_000_000, "특수관계 매출": 10_000_000, "특수관계 매입": 20_000_000},
         "related_note": {"text": note, "need": ["그 밖의 수익·비용"]}}
    q = "가상모회사 | 10,000 | 20,000 | 150,000 | 30,000"
    f = lambda n, v, d: {"후보": "가", "항목": "특수관계 그 밖의 거래", "이름": n, "값": v, "단위": "천원", "인용문": q, "단위 인용문": "(단위: 천원)", "방향": d}
    first = TR.review(TESTED, [c], judgments={"판정": []})
    assert _r5(_by(first)["가"])["판정"] == "불명" and first["특수관계 사실 요청"]["후보별"]["가"]["뽑을 항목"] == ["특수관계 그 밖의 거래"]
    out = TR.review(TESTED, [c], judgments={"판정": []}, facts={"사실": [f("외주비", "150,000", "비용"), f("판매수수료", "30,000", "모름")]})
    r = _by(out)["가"]
    comb = r["특수관계 거래 비중"]["합산 기준"]
    assert comb["매출 쪽"] == 0.01 and comb["비용 쪽"] == 0.17 and comb["방향 모름"] == 0.03 and comb["합산"] == 0.21 and comb["빠진 갈래"] == [] and comb["해당"] is False
    assert _r5(r)["판정"] == "가까움" and "합산 21.0%" in _r5(r)["이유"]
    handed = r["선별에 넘길 특수관계 값"]
    assert handed["related_party_other_expense"] == 150_000_000 and handed["related_party_other"] == 30_000_000 and "related_party_revenue" not in handed
    assert handed["특수관계 거래 비중(미리 보기)"]["합산"] == 0.21
    out = TR.review(TESTED, [c], judgments={"판정": []}, facts={"사실": [f("외주비", "150,000", "비용"), f("판매수수료", "30,000", "비용")]}, rules={"related_total_max": 0.15})
    assert _r5(_by(out)["가"])["판정"] == "다름" and "사용자 입력" in _r5(_by(out)["가"])["기준"]   # 사용자가 선을 바꿈
    assert "error" in TR.review(TESTED, [c], judgments={"판정": []}, rules={"related_total_max": 3})
    off = TR.review(TESTED, [{"name": "가", "related_sales": 0.4}], judgments={"판정": []}, rules={"related_total_max": None})
    assert _r5(_by(off)["가"])["판정"] == "가까움" and "꺼짐" in _r5(_by(off)["가"])["이유"]


def test_shares_always_shown_as_numbers():
    out = _by(_review([{"name": "낮음", "related_sales": 0.05, "related_purchase": 0.1}, {"name": "없음"}]))
    rel = out["낮음"]["특수관계 거래 비중"]
    assert rel["특수관계 매출 비중"] == 0.05 and rel["특수관계 매입 비중"] == 0.1 and rel["의존 신호"]["해당"] is False
    assert rel["합산 기준"]["합산"] == 0.05 and rel["합산 기준"]["해당"] is None and "그 밖의 수익·비용" in rel["합산 기준"]["빠진 갈래"]
    assert "5.0%" in _r5(out["낮음"])["이유"]
    none = out["없음"]["특수관계 거래 비중"]
    assert none["특수관계 매출 비중"] == "자료 없음" and none["의존 신호"]["해당"] is None and none["참고선"]["초과"] is None and none["합산 기준"]["합산"] is None


def test_reference_line_by_size():
    def ref(size, x=0.35):
        c = {"name": "가", "related_sales": x, **({"company_size": size} if size else {})}
        return _by(_review([c]))["가"]["특수관계 거래 비중"]["참고선"]
    r = ref(None)
    assert r["선"] == 0.3 and r["초과"] is True and "규모 모름" in r["규모"]
    assert "목적이 다른 증여의제 규정(상증법 제45조의3, 시행령 제34조의3 제7항) — 참고선, 비교대상 독립성 기준 아님" in r["출처"]
    assert ref("중견")["선"] == 0.4 and ref("중견")["초과"] is False
    assert ref("중소", 0.5)["선"] == 0.5 and ref("중소", 0.5)["초과"] is False      # '넘는' 경우만(초과)
    assert ref("중소", 0.51)["초과"] is True
    big = ref("대")
    assert big["선"] == 0.3 and "3분의 2" in big["규모"] and "1천억원" in big["규모"]
    assert ref("일반", 0.3)["초과"] is False
    # 참고선은 판정·권고에 쓰지 않음 — 20%는 참고선을 넘지 않고 합산 기준 아래라 다름이 아님(매입을 몰라 불명)
    assert _r5(_by(_review([{"name": "가", "related_sales": 0.2}]))["가"])["판정"] == "불명"
    assert "error" in _review([{"name": "가", "company_size": "소기업"}])


def test_user_threshold_optional():
    out = _by(_review([{"name": "가", "related_sales": 0.3}], rules={"related_review": 0.25}))
    r5 = _r5(out["가"])
    assert r5["판정"] == "다름" and "사용자 입력" in r5["기준"]
    dep = out["가"]["특수관계 거래 비중"]["의존 신호"]
    assert dep["성격"] == "사용자 입력" and dep["법정 준용 기준(참고)"] == 0.5
    assert "error" in _review([{"name": "가"}], rules={"related_review": 25})


def test_remand_case_number_filled():
    from korean_tax_mcp import tp_report as R
    v = R.cases("비교대상 독립성")["쟁점"]["비교대상 독립성"]
    c = next(x for x in v["사례"] if x["문서번호"] == "대법원-2009-두-24122")
    note = c["관련 문서"][0]["비고"]
    assert "2008두14364" in note and "2008.12.11." in note and "미확인" not in note


def test_total_off_with_user_review_line_no_crash():
    # 합산 기준을 끄고(null) 한쪽 사용자 검토선만 둔 조합 — 문구를 만들다 죽지 않고, 검토선 아래면 가까움·위면 다름
    R = {**TR.DEFAULT_RULES, "related_total_max": None, "related_review": 0.6}
    r = TR._r5(0.1, 0.2, None, R, None)
    assert r["판정"] == "가까움" and "꺼짐" in r["이유"] and "60%" in r["이유"] and "선별에서" not in r
    r = TR._r5(0.7, None, None, R, None)
    assert r["판정"] == "다름" and "사용자 검토선" in r["이유"] and "선별에서" not in r
    r = TR._r5(0.1, None, None, {**TR.DEFAULT_RULES, "related_total_max": None}, None)
    assert r["판정"] == "가까움" and "꺼짐" in r["이유"]



def test_india_case_named_and_unknown_sales_side_not_zero():
    # 인도 판례 대표 사건(재판소·연도)을 결과에 — 실무자가 바로 찾게. 수익·비용 양쪽 합산의 대표 사건은 미확인이라고 적음
    tot = RS.DATA["합산 기준"]
    case = tot["예로 확인한 사건"]
    assert case["사건"].startswith("U.L. India") and case["수록 연도"] == 2022 and "ITAT" in case["재판소"] and "96 ITR 191" in case["인용"] and "없음" in case["결정일"]
    assert "원문은 보지 못함" in case["확인"] and "미확인" in case["수익·비용 양쪽 합산"]
    assert "확인하지 못함" in case["원문 위치(미열람)"] and "651" in case["원문 위치(미열람)"]       # 원문을 찾은 곳은 적되 열어 보지 못했다고
    for txt in (tot["출처"], TR.REL_REVIVE):                    # 결과 문구에도: 사건은 15%/25% 문턱의 예, 원문 미확인, 합산은 2차 요약뿐
        assert "U.L. India" in txt and "필터 문턱 15%" in txt and "결정문 원문은 보지 못함" in txt and "2차 요약에서만" in txt and "합산 15%" not in txt
    a = RS.assess(0.3, None, None, None, None)
    assert a["합산 기준"]["예로 확인한 사건"]["수록 연도"] == 2022
    g = T.selection_criteria("재화", {"role": "판매", "limited_risk": True})
    assert "U.L. India" in json.dumps(g, ensure_ascii=False)
    # 특수관계 매출을 모르고 그 밖의 수익이 0이면 '매출 쪽 0.0%'로 보이지 않게 모름
    c = {"name": "가", "related_amounts": {"매출액": 1_000_000, "특수관계 매입": 300_000}}
    rf = {"특수관계 그 밖의 거래": {"금액": {"비용": 10_000}, "상태": "금액", "근거": []}}
    t = TR._rel_total(c, rf)
    assert t["매출 쪽"] is None and "특수관계 매출" in t["빠진 갈래"] and abs(t["합산"] - 0.31) < 1e-9
    rf = {"특수관계 그 밖의 거래": {"금액": {"수익": 20_000, "비용": 10_000}, "상태": "금액", "근거": []}}
    assert abs(TR._rel_total(c, rf)["매출 쪽"] - 0.02) < 1e-9          # 0보다 크면 아는 것만 더한 값
