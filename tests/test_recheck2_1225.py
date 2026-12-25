"""조문 원문과 다시 대조해 고친 것(2) — 경정청구, 실질과세, 역외 안내."""
from datetime import date

from korean_tax_mcp import correction_claim as cc


def test_later_reason_window_does_not_close_the_ordinary_five_years():
    r = cc.assess("종합소득세", date(2024, 5, 31), "기한 내", "판결 등 확정", date(2025, 1, 10), as_of=date(2025, 6, 1), event_on=date(2025, 1, 5), additional_holidays=[])
    assert r["청구 마감일"] == "2025-04-10" and r["기한 경과"] is True
    assert "2029-05-31" in r["제1항 통상 청구"] and "제1항에서 규정하는 기간에도 불구하고" in r["제1항 통상 청구"]
    r = cc.assess("종합소득세", date(2024, 5, 31), "미신고", "판결 등 확정", date(2025, 1, 10), as_of=date(2025, 6, 1), event_on=date(2025, 1, 5), tax_determined=True, additional_holidays=[])
    assert "제1항 통상 청구" not in r       # 미신고자는 제1항 청구권자가 아니다
    r = cc.assess("종합소득세", date(2024, 5, 31), "기한 내", "과다 신고", as_of=date(2025, 6, 1), increased_assessment=False, additional_holidays=[])
    assert "제1항 통상 청구" not in r and "민법 제157조" in r["기간 계산 근거"]


def test_objection_decision_and_deemed_claimants():
    r = cc.assess("법인세", date(2024, 3, 31), "기한 내", "불복 결정 확정", date(2025, 2, 3), as_of=date(2025, 3, 1), event_on=date(2025, 2, 1), additional_holidays=[])
    assert any("이의신청에 대한 결정은 열거되어 있지 않음" in c for c in r["확인 필요"])
    r = cc.assess("법인세(원천징수)", date(2024, 2, 13), "기한 내", "과다 신고", as_of=date(2026, 1, 1), increased_assessment=False, additional_holidays=[])
    assert any("제5항 준용" in c and "외국법인은 제외" in c and "납부기한이 지난 후" in c for c in r["확인 필요"])
    r = cc.assess("종합부동산세", date(2024, 12, 16), "미신고", "판결 등 확정", date(2025, 3, 4), as_of=date(2025, 4, 1), event_on=date(2025, 3, 1), additional_holidays=[])
    assert any("제6항 준용" in c for c in r["확인 필요"])
    r = cc.assess("법인세", date(2024, 3, 31), "기한 내", "과다 신고", as_of=date(2025, 3, 1), increased_assessment=False, additional_holidays=[])
    assert not any("제5항 준용" in c or "제6항 준용" in c for c in r["확인 필요"]) and any("제5조제3항" in c for c in r["확인 필요"])


def test_local_tax_returns_the_ninety_day_rule():
    r = cc.assess("취득세", date(2024, 5, 31), "기한 내", "판결 등 확정", date(2025, 1, 10), as_of=date(2025, 6, 1))
    assert "90일 이내" in r["기간 규칙"]["후발적 사유(제2항)"] and "90일 이내(법정신고기한이 지난 후 5년 이내로 한정)" in r["기간 규칙"]["통상 청구(제1항)"]
    assert any("3개월이 아니라 90일" in x for x in r["국세와 다른 점"]) and "청구 마감일" not in r
