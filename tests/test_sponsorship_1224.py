"""sponsorship_payment_guide — 협찬비(현금) 지급 행 판정. 기존 판정 도구 결과를 조립하는지, 해석이 없는 형태를 판정하지 않는지 본다.

조문 값은 법제처 2026.1.1.·2026.12.24.·2027.1.1. 시행본 대조(2026-12-24). 외부 호출 없음(연혁 행은 고정 응답).
"""
import asyncio
import json

import pytest

from korean_tax_mcp import law, other_income, royalty_withholding, sponsorship, verified_window
from korean_tax_mcp.server import mcp

D = "2026-11-10"


def _rows(spec):
    return [{"시행일자": e, "공포일자": p, "공포번호": n} for e, p, n in spec]


# 2026-12-24 법제처 연혁의 공포번호·공포일·시행일(이 도구와 조립하는 두 도구가 보는 법령).
ROWS = {
    "소득세법": _rows([("20260701", "20251223", "21221"), ("20270101", "20201229", "17757"), ("20270101", "20221231", "19196"),
                    ("20270101", "20241231", "20615"), ("20270101", "20251223", "21221"), ("20270101", "20261222", "22151"),
                    ("20280101", "20261222", "22151")]),
    "소득세법 시행령": _rows([("20261203", "20261201", "36878"), ("20270101", "20220308", "32516"), ("20270101", "20221231", "33207"),
                       ("20270101", "20241231", "35121"), ("20270101", "20250228", "35349"), ("20270101", "20251230", "35947"),
                       ("20270101", "20260227", "36129")]),
    "소득세법 시행규칙": _rows([("20260701", "20260320", "00022"), ("20270101", "20220318", "00907"), ("20270101", "20221231", "00952"),
                        ("20270101", "20230320", "00966"), ("20270101", "20241231", "01098"), ("20270101", "20260320", "00022")]),
    "부가가치세법": _rows([("20260102", "20260102", "21296"), ("20270101", "20261222", "22149")]),
    "부가가치세법 시행령": _rows([("20260401", "20260331", "36230")]),
    "법인세법": _rows([("20260701", "20251223", "21217"), ("20270101", "20201222", "17652"), ("20270101", "20261222", "22148")]),
    "법인세법 시행령": _rows([("20261001", "20260930", "36738"), ("20261203", "20261201", "36878"), ("20270101", "20220308", "32517"),
                       ("20270101", "20250228", "35350"), ("20270101", "20260227", "36130")]),
}


@pytest.fixture
def history(monkeypatch):
    monkeypatch.undo()   # conftest가 꺼 둔 연혁 재확인을 이 시험에서는 켠다
    monkeypatch.setattr(law, "_versions", lambda name: [dict(r) for r in ROWS.get(name, [])])
    monkeypatch.setattr(law, "today", lambda: "20261224")


def _one(day=D, **row):
    r = sponsorship.guide(day, [row])
    assert "error" not in r, r
    return r, r["행"][0]


def _basis(row, item):
    return next(p for p in row["판정"] if p["항목"] == item)


def test_overview_without_arguments():
    r = sponsorship.guide()
    assert set(r["입력"]["rows"]) == set(sponsorship.ROW_KEYS)
    assert set(r["판정하지 않는 것"]) == {"제품", "게시 의무 없음", "판매연동수수료", "해외 무상 발송", "약정 없이 준 현금"}


def test_one_off_individual_is_the_other_income_tool_result():
    r, row = _one(받는_사람="국내개인", 금액=500_000, 게시_의무=True, 계속_반복=False)
    base = other_income.guide(D, "일시적인적용역", 500_000, {})
    assert row["상태"] == "판정함" and row["판정"][:len(base["판정"])] == base["판정"]          # 판정 줄을 바꾸지 않고 그대로 싣는다
    assert row["원천징수세액(소득세)"] == base["원천징수세액(소득세)"] and row["원천징수세액(소득세)"]["금액"] == "40,000원"
    assert row["넘길 값"] == base["계산 다음 단계"]
    assert row["넘길 값"]["도구"] == "계산 MCP other_income_aggregate" and row["넘길 값"]["인자"]["items"] == [{"kind": "일시적인적용역", "amount": 500_000}]
    assert row["판정"][-1]["근거"] == "소득세법 제164조제1항제6호" and len(row["판정"]) == len(base["판정"]) + 1
    assert r["질문 목록"] == []


def test_recurring_individual_is_withheld_business_income():
    r, row = _one(받는_사람="국내개인", 금액=500_000, 게시_의무=True, 계속_반복=True, 물적시설_고용=False)
    assert row["상태"] == "판정함" and row["결론"] == "사업소득 — 지급액의 3% 원천징수"
    looked = other_income.guide(D, "일시적인적용역", 500_000, {"recurring": True})
    assert row["판정"][0] == next(p for p in looked["판정"] if p["판정"] == "사업소득 검토")   # 계속·반복 판단 기준과 해석은 기존 도구의 것
    w = _basis(row, "원천징수")
    for cite in ("소득세법 제127조제1항제3호", "소득세법 시행령 제184조제1항", "부가가치세법 제26조제1항제15호", "부가가치세법 시행령 제42조제1호", "제129조제1항제3호(100분의 3"):
        assert cite in w["근거"], cite
    assert row["원천징수세액(소득세)"]["금액"] == "15,000원"
    assert row["넘길 값"] == {"도구": "계산 MCP withholding_tax", "주의": row["넘길 값"]["주의"],
                           "인자": {"kind": "사업", "year": 2026, "paid_date": D, "continuous_personal_service": True, "amount": 500_000}}
    assert _basis(row, "증빙")["근거"] == "소득세법 제164조제1항제3호"


def test_recurring_individual_with_facility_or_staff_is_not_withheld():
    r, row = _one(받는_사람="국내개인", 금액=500_000, 게시_의무=True, 계속_반복=True, 물적시설_고용=True)
    assert row["상태"] == "판정함" and row["결론"].startswith("원천징수 대상 아님") and row["넘길 값"] is None
    assert "법인세법 제116조제2항제3호" in _basis(row, "증빙·부가가치세")["근거"]
    r, row = _one(받는_사람="국내개인", 금액=500_000, 게시_의무=True, 계속_반복=True)             # 시설·고용을 모르면 전제로 밝히고 묻는다
    assert row["상태"] == "확인 필요" and "전제" in row["결론"]
    assert [q["질문"] for q in row["확인할 사실"]] == [sponsorship.Q_FACILITY[0]]


def test_unknown_facts_become_questions_with_what_changes():
    r, row = _one(받는_사람="국내개인", 금액=500_000)
    assert row["상태"] == "확인 필요" and row["넘길 값"] is None and "결론" in row and "판정" not in row
    assert [c["전제"] for c in row["가능한 결과"]] == ["계속·반복", "일시적"]
    assert [q["질문"] for q in r["질문 목록"]] == [sponsorship.Q_OBLIGATION[0], sponsorship.Q_RECURRING[0], sponsorship.Q_FACILITY[0]]
    for q in r["질문 목록"]:
        assert q["답에 따라 바뀌는 것"] and q["행"] == ["1행"] and "{" not in q["답에 따라 바뀌는 것"]
    one_off = row["가능한 결과"][1]["판정"]
    assert one_off[-1]["근거"] == "소득세법 제164조제1항제6호"                                    # 모를 때의 '일시적' 쪽도 확정 때와 같은 줄


def test_question_does_not_contradict_a_given_facility_answer():
    r, row = _one(받는_사람="국내개인", 금액=500_000, 게시_의무=True, 물적시설_고용=True)
    assert row["가능한 결과"][0]["결론"].startswith("원천징수 대상 아님") and row["가능한 결과"][0]["넘길 값"] is None
    (q,) = row["확인할 사실"]
    assert q["질문"] == sponsorship.Q_RECURRING[0] and "원천징수 대상이 아니고" in q["답에 따라 바뀌는 것"] and "3%" not in q["답에 따라 바뀌는 것"]


def test_cash_without_a_posting_promise_is_out_of_scope_not_a_goods_question():
    r, row = _one(받는_사람="국내과세사업자", 게시_의무=False, 금액=100_000)
    assert row["상태"] == "판정하지 않음" and row["결론"] == "판정하지 않음 — 대조하지 않음" and "해석 미확보" not in row
    text = json.dumps(row, ensure_ascii=False)
    assert "견본품" not in text and "물품" not in text and "%" not in text and not row.get("판정") and row["넘길 값"] is None
    r, row = _one(받는_사람="국내과세사업자", 형태="제품", 게시_의무=False)                      # 사업자라고 준 행에 사업자인지 되묻지 않는다
    assert sponsorship.Q_IS_BUSINESS[0] not in [q["질문"] for q in row["확인할 사실"]] and row["확인할 사실"]
    r, row = _one(받는_사람="국내개인", 형태="제품", 게시_의무=False)
    assert sponsorship.Q_IS_BUSINESS[0] in [q["질문"] for q in row["확인할 사실"]]
    assert "2026.12.24. 시행본" in row["해석 미확보"]["문언 확인"]


def test_domestic_vat_business_gets_tax_invoice_not_withholding():
    r, row = _one(받는_사람="국내과세사업자", 금액=3_000_000, 게시_의무=True)
    assert row["상태"] == "판정함" and row["넘길 값"] is None and row["쓴 도구"] == []
    assert _basis(row, "원천징수")["판정"] == "대상 아님" and "시행령 제184조제1항" in _basis(row, "원천징수")["근거"]
    ev = _basis(row, "증빙·부가가치세")
    assert ev["근거"] == "법인세법 제116조제2항제3호, 제75조의5제1항" and ev["가산세(받지 않았을 때)"]["금액"] == "60,000원"
    assert "제76조" not in json.dumps(row, ensure_ascii=False)                                  # 가산세 조는 제75조의5


@pytest.mark.parametrize(("place", "expect"), [("국외", "0%"), ("국내", "20%"), (None, "확인 필요")])
def test_overseas_company_is_the_royalty_tool_result(place, expect):
    kw = {} if place is None else {"용역_제공_장소": place}
    r, row = _one(받는_사람="해외법인", 국가="미국", 금액=2_800_000, 게시_의무=True, 콘텐츠_이용허락=False, **kw)
    base = royalty_withholding.guide(payment_date=D, recipient_country="미국", recipient_type="법인", licensed=["용역"],
                                     services_performed_in_korea=None if place is None else place == "국내", amount_krw=2_800_000)
    assert row["결론"] == "용역 대가로 볼 때: " + base["결정"]["결론"] and base["결정"]["구분"] == expect
    for p in row["판정"]:
        assert p in base["판정"]                                                               # 판정 줄은 기존 도구에서 고른 것뿐
    assert {"국내원천(용역)", "부가가치세 대리납부"} <= {p["항목"] for p in row["판정"]}
    args = row["넘길 값"]["인자"]
    assert row["넘길 값"]["도구"] == "계산 MCP nonresident_withholding"
    assert args == {"income_kind": "인적용역", "recipient_type": "법인", "residence_country": "미국", "year": 2026, "amount": 2_800_000,
                    **({"service_location": place} if place else {})}
    assert (row["상태"] == "확인 필요") == (place is None)
    if place is None:
        assert [q["질문"] for q in row["확인할 사실"]] == [sponsorship.Q_PLACE[0]]


def test_overseas_individual_stays_unconfirmed_and_license_goes_to_royalty():
    r, row = _one(받는_사람="해외개인", 국가="미국", 금액=1_000_000, 게시_의무=True, 용역_제공_장소="국외", 콘텐츠_이용허락=False)
    assert row["상태"] == "확인 필요" and "확인 필요" in row["결론"] and row["가능한 결과"]          # 기존 도구가 돌린 '확인 필요'를 판정으로 바꾸지 않는다
    assert row["넘길 값"]["인자"]["recipient_type"] == "개인"
    r, row = _one(받는_사람="해외법인", 국가="미국", 금액=1_000_000, 게시_의무=True, 용역_제공_장소="국외", 콘텐츠_이용허락=True)
    assert row["쓴 도구"] == ["royalty_withholding_guide(licensed=['용역', '저작권'])"] and "구성요소" in row
    r, row = _one(받는_사람="해외법인", 국가="미국", 게시_의무=True, 용역_제공_장소="국외")
    assert sponsorship.Q_LICENSE[0] in [q["질문"] for q in row["확인할 사실"]] and "amount" not in row["넘길 값"]["인자"]


@pytest.mark.parametrize(("row", "kind"), [
    ({"받는_사람": "국내개인", "형태": "제품", "게시_의무": True, "금액": 80_000}, "제품"),
    ({"받는_사람": "국내개인", "형태": "제품", "금액": 80_000}, "제품"),
    ({"받는_사람": "국내개인", "형태": "제품", "게시_의무": False}, "게시 의무 없음"),
    ({"받는_사람": "국내과세사업자", "형태": "제품", "게시_의무": False, "금액": 100_000}, "게시 의무 없음"),
    ({"받는_사람": "국내개인", "형태": "판매연동수수료", "계속_반복": True, "금액": 100_000}, "판매연동수수료"),
    ({"받는_사람": "해외개인", "형태": "제품", "국가": "미국"}, "해외 무상 발송"),
    ({"받는_사람": "해외법인", "형태": "제품", "국가": "미국", "게시_의무": True}, "제품"),
])
def test_unresolved_forms_are_not_decided(row, kind):
    r, out = _one(**row)
    assert out["상태"] == "판정하지 않음" and out["결론"] == "판정하지 않음 — 해석 미확보" and out["해석 미확보"]["구분"] == kind
    for key in ("판정", "넘길 값", "원천징수세액(소득세)", "가능한 결과", "쓴 도구"):
        assert not out.get(key), key                                                           # 세율·세액·넘길 값이 하나도 없다
    assert out["해석 미확보"]["사유"] and out["확인할 사실"] and r["요약"] == {"판정함": 0, "확인 필요": 0, "판정하지 않음": 1}
    assert "%" not in json.dumps({k: v for k, v in out.items() if k != "해석 미확보"}, ensure_ascii=False)


def test_question_list_groups_rows_and_never_asks_what_was_given():
    r = sponsorship.guide(D, [
        {"이름": "가", "받는_사람": "국내개인", "게시_의무": True},
        {"이름": "나", "받는_사람": "국내개인", "게시_의무": True},
        {"이름": "다", "받는_사람": "국내개인", "게시_의무": True, "계속_반복": False},
    ])
    assert r["요약"] == {"판정함": 1, "확인 필요": 2, "판정하지 않음": 0}
    by = {q["질문"]: q["행"] for q in r["질문 목록"]}
    assert by == {sponsorship.Q_RECURRING[0]: ["가", "나"], sponsorship.Q_FACILITY[0]: ["가", "나"]}


def test_input_errors():
    bad = lambda **row: sponsorship.guide(D, [row])["error"]
    assert "받는_사람" in bad(받는_사람="국내법인")
    assert "형태" in bad(받는_사람="국내개인", 형태="상품권")
    assert "알 수 없는 키" in bad(받는_사람="국내개인", 계속반복=True)
    assert "true | false" in bad(받는_사람="국내개인", 계속_반복="예")
    assert "금액" in bad(받는_사람="국내개인", 금액=-1)
    assert "용역_제공_장소" in bad(받는_사람="해외법인", 국가="미국", 용역_제공_장소="미국")
    assert "rows" in sponsorship.guide(D)["error"] and "payment_date" in sponsorship.guide(None, [{"받는_사람": "국내개인"}])["error"]
    assert "YYYY-MM-DD" in sponsorship.guide("2026/11/10", [{"받는_사람": "국내개인"}])["error"]
    assert "50행" in sponsorship.guide(D, [{"받는_사람": "국내개인"}] * 51)["error"]
    r = sponsorship.guide(D, [{"받는_사람": "해외법인", "게시_의무": True}])
    assert r["행"][0]["상태"] == "판정하지 않음" and "국가" in r["행"][0]["오류"]


def test_dates_outside_the_checked_window_are_refused():
    row = [{"받는_사람": "국내개인", "게시_의무": True, "계속_반복": True, "물적시설_고용": False, "금액": 500_000}]
    assert "2025.12.31. 이전" in sponsorship.guide("2025-12-31", row)["error"]
    assert "error" not in sponsorship.guide("2026-01-01", row)
    assert "확인되지 않았습니다" in sponsorship.guide("2027-01-01", row)["error"]                  # 연혁을 확인하지 못하면(시험 기본값) 답하지 않는다


def test_rate_changes_for_payments_from_2027(history):
    row = [{"받는_사람": "국내개인", "게시_의무": True, "계속_반복": True, "물적시설_고용": False, "금액": 500_000}]
    last = sponsorship.guide("2026-12-31", row)
    assert last["행"][0]["결론"] == "사업소득 — 지급액의 3% 원천징수" and "연혁 재확인" not in last
    first = sponsorship.guide("2027-01-01", row)
    out = first["행"][0]
    assert out["결론"] == "사업소득 — 지급액의 2% 원천징수" and out["원천징수세액(소득세)"]["금액"] == "10,000원"
    assert "법률 제22151호 부칙 제16조" in _basis(out, "원천징수")["근거"]
    assert out["넘길 값"]["인자"] == {"kind": "사업", "year": 2027, "paid_date": "2027-01-01", "continuous_personal_service": True, "amount": 500_000}
    applied = {e["법령"]: e["판단"] for e in first["연혁 재확인"]["반영한 개정"]}
    assert "100분의 2" in applied["소득세법"] and set(applied) == {"소득세법", "소득세법 시행령", "부가가치세법", "법인세법", "법인세법 시행령"}
    assert "error" in sponsorship.guide("2028-01-01", row)                                      # 대조를 마치지 않은 해


def test_unreviewed_amendment_blocks(history, monkeypatch):
    rows = {**ROWS, "부가가치세법 시행령": ROWS["부가가치세법 시행령"] + _rows([("20270215", "20270215", "37100")])}
    monkeypatch.setattr(law, "_versions", lambda name: [dict(r) for r in rows.get(name, [])])
    monkeypatch.setattr(law, "today", lambda: "20270301")
    row = [{"받는_사람": "국내과세사업자", "게시_의무": True}]
    # 대조하지 않은 개정이 공포되면 그 시행일 전 지급일도 답하지 않는다(부칙·경과조치를 보지 않았으므로)
    assert "확인되지 않았습니다" in sponsorship.guide("2027-02-14", row)["error"]
    assert "확인되지 않았습니다" in sponsorship.guide("2027-02-15", row)["error"]


def test_scope_is_recorded_for_every_reviewed_amendment_it_passes():
    for name in ("소득세법", "소득세법 시행령", "부가가치세법", "법인세법", "법인세법 시행령"):
        parts = [p for rec in verified_window.REVIEWED[name].values() for day, p in rec["시행"].items() if day == "20270101"]
        assert parts and all("협찬" in p["영향 없음"] or "협찬" in p.get("반영", {}) for p in parts), name


def test_registered_in_group_not_in_first_list():
    from korean_tax_mcp import tool_groups
    assert "sponsorship_payment_guide" in json.dumps(tool_groups.GROUPS["income"], ensure_ascii=False)
    assert "sponsorship_payment_guide" not in tool_groups.CORE and len(tool_groups.CORE) == 5
    tool = mcp._tool_manager.get_tool("sponsorship_payment_guide")
    assert tool.annotations.read_only_hint is True and len(tool.description) < 1100
    assert {"payment_date", "rows", "payer_vat_exempt_business", "lang"} <= set(tool.parameters["properties"])


def test_small_one_off_payment_follows_the_floor_verdict_of_the_base_tool():
    r, row = _one(받는_사람="국내개인", 금액=125_000, 게시_의무=True, 계속_반복=False)
    base = other_income.guide(D, "일시적인적용역", 125_000, {})
    floor = next(p["판정"] for p in base["판정"] if p["항목"] == "과세최저한")
    assert "과세 안 함" in floor and row["결론"] == f"기타소득(일시적 인적용역) — {floor}, 원천징수할 세액 없음"
    assert "원천징수세액(소득세)" not in row and "제출 예외" in row["판정"][-1]["사유"]
    r, row = _one(받는_사람="국내개인", 금액=125_001, 게시_의무=True, 계속_반복=False)
    assert row["결론"].endswith("20%, 필요경비를 뺀 금액에 적용") and row["원천징수세액(소득세)"]["금액"] == "10,000원"
    r, row = _one(받는_사람="국내개인", 금액=100_000, 게시_의무=True)                           # 모를 때의 '일시적' 쪽도 같은 결론
    assert "과세 안 함" in row["가능한 결과"][1]["결론"]


def test_rulings_of_the_recurring_call_are_carried():
    looked = other_income.guide(D, "일시적인적용역", 500_000, {"recurring": True})
    plain = other_income.guide(D, "일시적인적용역", 500_000, {})
    numbers = lambda items: [i["문서번호"] for i in items]
    r, row = _one(받는_사람="국내개인", 금액=500_000, 게시_의무=True, 계속_반복=True, 물적시설_고용=False)
    assert set(numbers(looked["관련 해석"])) | set(numbers(plain["관련 해석"])) == set(numbers(row["관련 해석"]))
    assert len(numbers(row["관련 해석"])) == len(set(numbers(row["관련 해석"])))
    r, row = _one(받는_사람="국내개인", 금액=500_000, 게시_의무=True, 계속_반복=False)
    assert row["관련 해석"] == plain["관련 해석"]


def test_same_question_with_different_consequences_is_listed_separately():
    r = sponsorship.guide(D, [
        {"이름": "가", "받는_사람": "국내개인", "게시_의무": True, "물적시설_고용": True},
        {"이름": "나", "받는_사람": "국내개인", "게시_의무": True, "물적시설_고용": False},
    ])
    asked = [(q["행"], q["답에 따라 바뀌는 것"]) for q in r["질문 목록"] if q["질문"] == sponsorship.Q_RECURRING[0]]
    assert [rows for rows, _ in asked] == [["가"], ["나"]]
    assert "원천징수 대상이 아니고" in asked[0][1] and "3% 원천징수" in asked[1][1]


def test_mixed_license_fee_is_not_passed_as_a_service_amount():
    r, row = _one(받는_사람="해외법인", 국가="미국", 금액=1_000_000, 게시_의무=True, 용역_제공_장소="국외", 콘텐츠_이용허락=True)
    assert row["결론"].startswith("용역과 콘텐츠 이용허락이 섞인 대가: ") and "amount" not in row["넘길 값"]["인자"]
    assert "나눈 뒤" in row["넘길 값"]["주의"] and "이용허락 부분은 사용료" in row["전제"][-1]


# ── 국내 면세사업자(2026-12-25) — 소득세법 제163조·제144조, 시행령 제211조제5항, 법인세법 시행령 제158조제2항제3호 ──
def test_exempt_business_is_withheld_and_the_receipt_replaces_the_invoice():
    r, row = _one(받는_사람="국내면세사업자", 금액=1_000_000, 게시_의무=True, 물적시설_고용=False)
    assert row["상태"] == "판정함" and row["결론"] == "사업소득 — 지급액의 3% 원천징수" and row["원천징수세액(소득세)"]["금액"] == "30,000원"
    bill = _basis(row, "계산서")
    assert "시행령 제211조제5항" in bill["근거"] and "법인세법 시행령 제158조제2항제3호" in bill["근거"] and "원천징수를 하지 않았으면" in bill["사유"]
    assert row["넘길 값"]["인자"]["kind"] == "사업" and any("면세 인적용역으로 사업자등록" in x for x in row["전제"]) and row["쓴 도구"] == []
    same = _one(받는_사람="국내개인", 금액=1_000_000, 게시_의무=True, 계속_반복=True, 물적시설_고용=False)[1]
    assert _basis(row, "원천징수") == _basis(same, "원천징수")                                   # 원천징수 판정은 등록하지 않은 계속·반복 개인과 같다


def test_exempt_business_with_facility_or_unknown():
    r, row = _one(받는_사람="국내면세사업자", 금액=1_000_000, 게시_의무=True, 물적시설_고용=True)
    assert row["상태"] == "확인 필요" and row["결론"].startswith("원천징수 대상 아님") and row["넘길 값"] is None
    assert [q["질문"] for q in row["확인할 사실"]] == [sponsorship.Q_EXEMPT_REGISTRATION[0]] and "원천징수세액(소득세)" not in row
    assert not [p for p in row["판정"] if p["항목"] == "계산서"]                                 # 원천징수하지 않는 행에는 '영수증으로 갈음'이 없다
    r, row = _one(받는_사람="국내면세사업자", 게시_의무=True)
    assert row["상태"] == "확인 필요" and "면세사업자 등록" in row["확인할 사실"][0]["답에 따라 바뀌는 것"]
    assert "원천징수한 경우" in _basis(row, "계산서")["판정"]                                    # 시설·고용을 모르면 갈음을 단정하지 않는다
    assert "계속_반복을 받지 않습니다" in sponsorship.guide(D, [{"받는_사람": "국내면세사업자", "계속_반복": True}])["error"]


def test_exempt_business_rate_from_2027(history):
    out = sponsorship.guide("2027-01-05", [{"받는_사람": "국내면세사업자", "금액": 1_000_000, "게시_의무": True, "물적시설_고용": False}])["행"][0]
    assert out["결론"] == "사업소득 — 지급액의 2% 원천징수" and out["원천징수세액(소득세)"]["금액"] == "20,000원"


@pytest.mark.parametrize("row", [{"받는_사람": "국내개인", "미화_금액": 100}, {"받는_사람": "해외개인", "국가": "미국", "미화_금액": -1},
                                 {"받는_사람": "해외개인", "국가": "미국", "미화_금액": True}])
def test_usd_amount_is_checked(row):
    assert "미화_금액" in sponsorship.guide(D, [row])["error"]


def test_usd_amount_does_not_change_the_verdict():
    base = dict(받는_사람="해외법인", 국가="미국", 금액=20_000_000, 게시_의무=True, 용역_제공_장소="국외", 콘텐츠_이용허락=False)
    assert _one(**base)[1] == _one(**base, 미화_금액=15_000)[1]
