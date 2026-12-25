"""제품 제공(시딩) 행과 정답 시나리오 S1~S7 — sponsorship.guide·build_tax_memo.

정답은 원문에서 정했다(2026-12-25 대조): 부가가치세법 제9조·제10조제5항·제29조제3항·제32조·제33조, 시행령 제20조·제62조·제71조,
부가46015-2085(1997.9.9.), 부가46015-2902(1997.12.26.), 부가46015-1456(1999.5.21.), 심사부가99-0480(1999.9.3.). 외부 호출 없음.
"""
import itertools
import json
import re

import pytest

from korean_tax_mcp import payment_memo, seeding, sponsorship
from test_sponsorship_1224 import history  # noqa: F401

D = "2026-11-10"


def _rows(rows, day=D):
    r = sponsorship.guide(day, rows)
    assert "error" not in r, r
    return r["행"]


def _one(**row):
    return _rows([{"형태": "제품", **row}])[0]


def _vat(row):
    p = next(p for p in row["판정"] if p["항목"] == "부가가치세(제품을 준 쪽)")
    return p["판정"], (p.get("부가가치세(판정 확인용)") or {}).get("금액"), p["근거"]


# ── 판정 ──
@pytest.mark.parametrize("who", seeding.RECIPIENTS)
def test_product_given_for_a_posting_promise_is_a_supply_at_market_price(who):
    row = _one(받는_사람=who, 게시_의무=True, 금액=100_000)
    verdict, vat, basis = _vat(row)
    assert verdict.startswith("재화의 공급") and vat == "10,000원" and "세금계산서 발급" in row["결론"]
    for cite in ("제9조제1항", "제29조제3항제2호", "제32조제1항", "부가46015-2085"): assert cite in basis
    assert row["넘길 값"]["인자"] == {"period": "2026-2", "items": [{"항목": "1행", "거래": "판매", "매입세액공제": True, "금액": 100_000}]}


@pytest.mark.parametrize("who", seeding.RECIPIENTS)
def test_free_product_to_a_chosen_person_is_a_taxable_gift_without_a_tax_invoice(who):
    row = _one(받는_사람=who, 게시_의무=False, 견본품=False, 금액=100_000)
    verdict, vat, basis = _vat(row)
    assert verdict.startswith("재화의 공급으로 봄") and vat == "10,000원" and "세금계산서 발급의무 없음" in row["결론"]
    for cite in ("제10조제5항", "제29조제3항제4호", "제71조제1항제3호", "부가46015-2902"): assert cite in basis
    assert row["넘길 값"]["인자"]["items"][0]["거래"] == "사업상증여" and "특정인" in row["전제"][0] and "매입세액" in row["전제"][0]
    assert row["확인할 사실"] == []


def test_a_sample_is_not_a_supply_only_when_given_free_to_another_business():
    for who in ("국내과세사업자", "국내면세사업자"):
        row = _one(받는_사람=who, 게시_의무=False, 견본품=True, 금액=100_000)
        assert _vat(row)[0] == "재화의 공급 아님" and _vat(row)[1] is None and row["넘길 값"] is None and "시행령 제20조제1호" in _vat(row)[2]
    row = _one(받는_사람="국내개인", 게시_의무=False, 견본품=True, 금액=100_000)          # 문언은 '다른 사업자' — 사업자가 아닌 사람이면 견본품이라도 이 예외가 아니다
    assert _vat(row)[1] == "10,000원" and [q["질문"] for q in row["확인할 사실"]] == [seeding.Q_RECIPIENT[0]]
    row = _one(받는_사람="국내과세사업자", 게시_의무=True, 견본품=True, 금액=100_000)      # 대가로 준 것은 '대가를 받지 않고' 준 견본품이 아니다
    assert _vat(row)[0].startswith("재화의 공급 —")


def test_unknown_facts_become_questions_and_both_outcomes_are_shown():
    row = _one(받는_사람="국내과세사업자", 금액=100_000)
    assert row["상태"] == "확인 필요" and [c["전제"] for c in row["가능한 결과"]] == ["게시 약정 있음", "게시 약정 없음"] and row["넘길 값"] is None
    assert [q["질문"] for q in row["확인할 사실"]] == [seeding.Q_AGREED[0], seeding.Q_SAMPLE[0]]
    row = _one(받는_사람="국내과세사업자", 게시_의무=True)                                 # 시가를 모르면 묻고 세액을 적지 않는다
    assert [q["질문"] for q in row["확인할 사실"]] == [seeding.Q_PRICE[0]] and "금액" not in row["넘길 값"]["인자"]["items"][0]


def test_income_side_is_left_undecided_except_for_a_vat_business_paid_in_kind():
    for who, agreed in [*itertools.product(("국내개인", "국내면세사업자"), (True, False, None)), ("국내과세사업자", False), ("국내과세사업자", None)]:
        row = _one(받는_사람=who, 게시_의무=agreed, 견본품=False, 금액=100_000)
        assert row["상태"] == "확인 필요" and row["판정하지 않은 부분"]["구분"] == "받는 사람의 소득과 원천징수"      # '판정함'으로 세지 않는다
        text = json.dumps({k: v for k, v in row.items() if k != "판정하지 않은 부분"}, ensure_ascii=False)
        if who != "국내과세사업자":
            assert "원천징수" not in text and "사업소득" not in text and "기타소득" not in text
    row = _one(받는_사람="국내과세사업자", 게시_의무=True, 금액=100_000)
    assert row["상태"] == "판정함" and "판정하지 않은 부분" not in row and any(p["항목"] == "원천징수" and p["판정"] == "대상 아님" for p in row["판정"])


def test_individual_with_a_sample_is_asked_whether_a_business():
    for agreed in (False, None):                                                        # 견본품 예외는 '다른 사업자'에게 준 경우 — 약정을 몰라도 묻는다
        row = _one(받는_사람="국내개인", 게시_의무=agreed, 견본품=True, 금액=100_000)
        assert seeding.Q_RECIPIENT[0] in [q["질문"] for q in row["확인할 사실"]]


def test_memo_does_not_state_one_vat_amount_when_the_outcomes_differ():
    """사업자에게 준 견본품이고 게시 약정을 모르면 — 약정이 있으면 10%, 없으면 세액 없음."""
    rows = [{"이름": "가", "받는_사람": "국내과세사업자", "형태": "제품", "견본품": True, "금액": 100_000},
            {"이름": "나", "받는_사람": "국내과세사업자", "형태": "제품", "견본품": False, "금액": 100_000}]
    r = payment_memo.two_versions(D, rows)
    todo = {t["대상"]: t for t in r["대표용"]["지금 할 일"]}
    assert [a["항목"] for a in todo["가"]["금액"]] == ["제품 시가", "낼 부가가치세 — 게시 약정 있음일 때(판정 확인용)"]
    assert "내지 않습니다" in todo["가"]["할 일"] and [a["항목"] for a in todo["나"]["금액"]] == ["제품 시가", "낼 부가가치세(판정 확인용)"]
    assert todo["가"]["드러날 가능성"] == todo["나"]["드러날 가능성"] == "높음" and r["대조"]["일치"]       # 약정이 있을 때 걸리는 세금계산서 대조를 빼지 않는다


def test_rulings_carry_the_old_law_warning():
    row = _one(받는_사람="국내개인", 게시_의무=False, 금액=1)
    assert [x["문서번호"] for x in row["관련 해석"]] == ["부가46015-2902", "부가46015-1456"] and "구 부가가치세법 제6조제3항" in row["해석 주의"]


def test_sample_flag_is_only_for_products():
    assert "견본품" in sponsorship.guide(D, [{"받는_사람": "국내개인", "견본품": True}])["error"]
    assert "true | false" in sponsorship.guide(D, [{"받는_사람": "국내개인", "형태": "제품", "견본품": "예"}])["error"]


def test_products_after_2026_need_the_history_check(history):  # noqa: F811
    row = _rows([{"받는_사람": "국내과세사업자", "형태": "제품", "게시_의무": True, "금액": 100_000}], "2027-03-02")[0]
    assert row["넘길 값"]["인자"]["period"] == "2027-1" and _vat(row)[1] == "10,000원"


# ── 메모 두 벌 ──
def test_memo_shows_the_partial_verdict_in_both_versions():
    rows = [{"이름": "가", "받는_사람": "국내개인", "형태": "제품", "게시_의무": False, "견본품": False, "금액": 80_000},
            {"이름": "나", "받는_사람": "국내과세사업자", "형태": "제품", "게시_의무": True, "금액": 200_000}]
    r = payment_memo.two_versions(D, rows)
    assert r["대조"] == {"일치": True, "어긋남": []}
    todo = {t["대상"]: t for t in r["대표용"]["지금 할 일"]}
    assert {"항목": "제품 시가", "금액": "80,000원"} in todo["가"]["금액"] and {"항목": "낼 부가가치세(판정 확인용)", "금액": "8,000원"} in todo["가"]["금액"]
    assert "이번에 판단하지 않았습니다" in todo["가"]["할 일"] and "판단하지 않았습니다" not in todo["나"]["할 일"]
    assert todo["가"]["드러날 가능성"] == "낮음" and todo["나"]["드러날 가능성"] == "높음"
    assert [u["행"] for u in r["세무사용"]["5. 판정하지 않은 것"]] == ["가"]


# ── 정답 시나리오(설계 때 정한 일곱 가지) ──
def test_s1_cash_and_product_to_a_recurring_individual():
    cash, goods = _rows([{"이름": "S1 현금", "받는_사람": "국내개인", "게시_의무": True, "계속_반복": True, "물적시설_고용": False, "금액": 500_000},
                         {"이름": "S1 제품", "받는_사람": "국내개인", "형태": "제품", "게시_의무": True, "금액": 100_000}])
    assert cash["결론"] == "사업소득 — 지급액의 3% 원천징수" and cash["원천징수세액(소득세)"]["금액"] == "15,000원"
    assert _vat(goods)[1] == "10,000원" and goods["판정하지 않은 부분"]


def test_s2_product_only_without_a_promise():
    row = _one(받는_사람="국내개인", 게시_의무=False, 금액=80_000)
    assert _vat(row)[1] == "8,000원" and "세금계산서 발급의무 없음" in row["결론"] and row["판정하지 않은 부분"]


def test_s3_vat_business():
    row = _rows([{"받는_사람": "국내과세사업자", "게시_의무": True, "금액": 3_000_000}])[0]
    assert row["결론"] == "원천징수 없음 — 세금계산서 수취"
    assert next(p for p in row["판정"] if p["항목"] == "증빙·부가가치세")["가산세(받지 않았을 때)"]["금액"] == "60,000원"


def test_s4_us_creator_filming_in_the_us():
    row = _rows([{"받는_사람": "해외개인", "국가": "미국", "용역_제공_장소": "국외", "콘텐츠_이용허락": False, "게시_의무": True, "금액": 2_800_000}])[0]
    source = next(p for p in row["판정"] if p["항목"] == "국내원천(용역)")
    assert "아님" in source["판정"] and row["넘길 값"]["인자"]["service_location"] == "국외"


def test_s5_overseas_agency_company():
    row = _rows([{"받는_사람": "해외법인", "국가": "미국", "용역_제공_장소": "국외", "콘텐츠_이용허락": False, "게시_의무": True, "금액": 10_000_000}])[0]
    assert row["상태"] == "판정함" and re.search(r"(?<!\d)0%", row["결론"])


def test_s6_thirty_individuals_for_a_year():
    rows = _rows([{"받는_사람": "국내개인", "게시_의무": True, "계속_반복": True, "물적시설_고용": False, "금액": 1_000_000}] * 30)
    assert sum(int(r["원천징수세액(소득세)"]["금액"].replace(",", "")[:-1]) for r in rows) == 900_000


def test_s7_free_product_sent_abroad_stays_undecided():
    row = _one(받는_사람="해외개인", 국가="미국", 게시_의무=False, 금액=100_000)
    assert row["상태"] == "판정하지 않음" and row["해석 미확보"]["구분"] == "해외 무상 발송" and row["넘길 값"] is None
