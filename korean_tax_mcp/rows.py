"""판정 도구가 함께 쓰는 결과 줄과 금액 표기."""


def row(item, verdict, reason, basis, **extra):
    """판정 한 줄 — 항목·판정·사유·근거에 도구별 덧붙임 칸(extra)을 뒤에 붙인다."""
    return {"항목": item, "판정": verdict, "사유": reason, "근거": basis, **extra}


def won(x):
    """원 단위로 반올림한 금액 표기(예: 1,234,500원)."""
    return f"{int(round(x)):,}원"
