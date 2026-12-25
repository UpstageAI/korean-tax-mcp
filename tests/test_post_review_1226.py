"""사후 검토에서 나온 것(2026-12-26) — 국제조세조정에 관한 법률 시행령 제3조제2항, 법 제27조제2항."""
from korean_tax_mcp import substance_attribution as S


def J(r):
    return {p["항목"]: p for p in r["판정"]}


def test_small_amount_exclusion_needs_both_amounts():
    g = lambda **k: J(S.guide(2025, "우회거래", multi_step=True, tax_burden_ratio=0.3, **k))["우회거래 추정"]
    assert g(transaction_amount=5_000_000_000)["판정"] == "추정됨"                 # 거래금액만으로 제외가 아님이 확정
    assert g(tax_reduction=400_000_000)["판정"] == "추정됨"
    assert g(transaction_amount=900_000_000)["판정"] == "확인 필요"               # 감소액을 모르면 제외인지 알 수 없음
    assert g(tax_reduction=100_000_000)["판정"] == "확인 필요"
    assert g(transaction_amount=1_000_000_000, tax_reduction=100_000_000)["판정"] == "해당 없음"
    assert g(transaction_amount=1_000_000_000, tax_reduction=100_000_001)["판정"] == "추정됨"
    r = J(S.guide(2025, "우회거래", multi_step=True, tax_burden_ratio=0.3, transaction_amount=5_000_000_000, business_purpose_proven=True))
    assert r["정당한 사업 목적"]["판정"] == "추정 번복"


def test_cfc_ten_percent_counts_related_parties():
    assert "특수관계인이 직접 보유한 지분을 포함" in str(S.guide(2025, "기지회사")["함께 걸리는 규정"])
    assert "그 해 조문으로 확인" in str(S.guide(2019, "기지회사")["함께 걸리는 규정"])
