"""판정 줄·금액 표기 공통 모듈."""
from korean_tax_mcp import other_income, pension_income, permanent_establishment, rows, seeding, sponsorship, vat_exempt_zero_rate


def test_row_keeps_key_order_and_extras():
    r = rows.row("항목1", "충족", "사유1", "근거1", 세액=10)
    assert list(r) == ["항목", "판정", "사유", "근거", "세액"]
    assert rows.row("a", "b", "c", "d") == {"항목": "a", "판정": "b", "사유": "c", "근거": "d"}


def test_won_rounds_to_whole_won():
    assert rows.won(1234567.4) == "1,234,567원" and rows.won(0) == "0원"


def test_tools_share_the_helpers():
    for m in (pension_income, permanent_establishment, vat_exempt_zero_rate, seeding, sponsorship):
        assert m._j is rows.row
    for m in (pension_income, seeding, sponsorship, other_income):
        assert m._won is rows.won
