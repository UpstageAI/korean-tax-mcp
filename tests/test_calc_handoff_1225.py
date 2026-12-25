"""계산 MCP로 넘길 값 — 필수 인자가 빠지거나 이름이 틀리지 않는지.

받는 쪽 인자 이름은 korean-tax-calc-mcp 0.81.0의 other_income_aggregate·arm_length_range·nonresident_withholding에 실제로 넣어 확인했다(2026-12-25, 넘길 값 346개).
"""
import pytest

from korean_tax_mcp import interest_withholding as iw, other_income as o

ALLOWED = {   # 0.81.0 other_income_aggregate의 종류별 (필수, 허용)
    "산업재산권대여": ({"amount"}, {"actual_cost", "actual_expense", "receipt_date"}), "공익사업지상권대여": ({"amount"}, {"actual_cost", "actual_expense", "receipt_date"}),
    "일시적인적용역": ({"amount"}, {"actual_cost", "actual_expense", "receipt_date"}), "뇌물": ({"amount"}, {"forfeited"}), "위약금·배상금": ({"amount"}, {"deposit_substituted"}),
    "주택입주지체상금": ({"amount"}, set()), "연금외수령": ({"amount"}, set()), "직무발명보상금_퇴직후": ({"amount", "employment_exempt_used"}, {"related_party", "paid_date"}),
    "알선수재": ({"amount"}, set()), "복권당첨금": ({"amount"}, {"actual_cost"}), "승마투표권환급금": ({"amount"}, {"occurred_on", "unit_bet", "ticket_total", "per_bet_refund"}),
    "슬롯머신당첨금": ({"amount"}, {"occurred_on", "stake"}), "서화골동품양도": ({"amount"}, {"actual_cost", "held_years", "museum", "living_domestic_artist", "business_setup"}),
}


def _step(day, item, amount=10_000_000, **facts):
    r = o.guide(day, item, amount, facts)
    assert "error" not in r, r
    return r.get("계산 다음 단계")


@pytest.mark.parametrize("item", list(o.ITEMS))
@pytest.mark.parametrize("day", ["2016-06-01", "2018-06-01", "2026-06-01"])
@pytest.mark.parametrize("facts", [{}, {"actual_expense": 9_000_000}])
@pytest.mark.parametrize("amount", [10_000_000, None])
def test_every_item_passes_only_known_names_and_says_what_is_missing(item, day, facts, amount):
    step = _step(day, item, amount, **facts)
    if not step or not step["도구"].endswith("other_income_aggregate"):
        return
    it = step["인자"]["items"][0]
    need, may = ALLOWED[it["kind"]]
    given = set(it) - {"kind"}
    missing = {k.split(".")[1] for k in step.get("채울 인자", {})}
    assert given <= need | may and need - given == missing                          # 모르는 필수 값은 추측해 넣지 않고 '채울 인자'로 알린다


@pytest.mark.parametrize("item", ["투표권환급금", "슬롯머신"])
def test_2016_prizes_carry_the_day(item):
    assert _step("2016-06-30", item)["인자"]["items"][0]["occurred_on"] == "2016-06-30"      # 과세최저한이 2016.7.1.에 바뀜
    assert "occurred_on" not in _step("2017-06-30", item)["인자"]["items"][0]


def test_given_facts_are_not_dropped():
    it = _step("2026-06-01", "직무발명보상금", retired=True, employment_exempt_used=2_000_000)["인자"]["items"][0]
    assert it["employment_exempt_used"] == 2_000_000 and it["paid_date"] == "2026-06-01"
    assert _step("2026-06-01", "일시적인적용역", actual_expense=9_000_000)["인자"]["items"][0]["actual_expense"] == 9_000_000
    assert _step("2026-06-01", "슬롯머신", actual_expense=3_000_000)["인자"]["items"][0]["stake"] == 3_000_000
    it = _step("2026-06-01", "투표권환급금", actual_expense=1_000, ticket_total=50_000, refund_per_vote=250_000)["인자"]["items"][0]
    assert (it["unit_bet"], it["ticket_total"], it["per_bet_refund"]) == (1_000, 50_000, 250_000)


def test_multiple_is_derived_from_the_refund_and_the_unit_bet():
    given = o.guide("2016-06-01", "투표권환급금", 90_000, {"ticket_total": 50_000, "refund_multiple": 90})
    derived = o.guide("2016-06-01", "투표권환급금", 90_000, {"ticket_total": 50_000, "refund_per_vote": 90_000, "actual_expense": 1_000})
    floor = lambda r: next(p["판정"] for p in r["판정"] if p["항목"] == "과세최저한")
    assert floor(given) == floor(derived) and floor(derived).startswith("과세최저한")


def _loan(kind, payer, day="2026-06-01"):
    r = iw.guide(payment_date=day, recipient_country="미국", recipient_type="법인", payment_kind=kind, payer_type=payer, related_party=True)
    return {s["도구"].split()[-1]: s for s in r["계산 다음 단계"]}


def test_arm_length_step_names_every_required_argument():
    step = _loan("차입금 이자", iw.PAYERS[0])["arm_length_range"]
    assert step["인자"] == {"tested_is_resident": True, "higher_is_more_income": False, "year": 2026}       # 이자를 내는 쪽이 분석대상
    assert {"comparables", "tested_value"} <= set(step["채울 인자"]) and "tested_is_resident" not in step["채울 인자"]
    other = _loan("차입금 이자", iw.PAYERS[1])["arm_length_range"]
    assert "tested_is_resident" in other["채울 인자"] and "tested_is_resident" not in other["인자"]


def test_guarantee_fee_does_not_pass_a_sentence_as_the_income_kind():
    step = _loan("지급보증수수료", iw.PAYERS[0])["nonresident_withholding"]
    assert "income_kind" not in step["인자"] and "기타" in step["채울 인자"]["income_kind"] and "사업소득" in step["채울 인자"]["income_kind"]
