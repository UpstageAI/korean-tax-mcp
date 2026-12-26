"""판정 도구가 함께 쓰는 결과 줄과 금액 표기."""


def row(item, verdict, reason, basis, **extra):
    """판정 한 줄 — 항목·판정·사유·근거에 도구별 덧붙임 칸(extra)을 뒤에 붙인다."""
    return {"항목": item, "판정": verdict, "사유": reason, "근거": basis, **extra}


def won(x):
    """원 단위로 반올림한 금액 표기(예: 1,234,500원)."""
    return f"{int(round(x)):,}원"


def won_fixed(x):
    """금액을 고정소수점 형식의 소수 0자리로 표시한다."""
    return f"{x:,.0f}원"


def percent(x):
    """비율을 백분율로 표시한다(유효숫자 10자리) — 반올림으로 경계가 뒤집혀 보이지 않게 소수 자리를 그대로 둔다(0.501 → 50.1%)."""
    return f"{x * 100:.10g}%"
