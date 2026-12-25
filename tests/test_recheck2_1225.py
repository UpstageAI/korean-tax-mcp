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


from korean_tax_mcp import substance_attribution as sa


def _linked(r, name):
    return next(x for x in r["함께 걸리는 규정"] if x["규정"] == name)


def _limit(r):
    return next(x["용도"] for x in r["계산 다음 단계"] if x["도구"].endswith("assessment_limitation"))


def test_substance_limitation_period_follows_scenario():
    r = sa.guide(2024, "명의위장 사업자", cross_border=False, nominee_lacks_control=True, real_controller_exists=True, avoidance_purpose=True)
    assert "국내 거래는 5년" in _limit(r) and "15년" not in _limit(r)
    assert "제60조제3항제3호·제4호" in _linked(r, "타인 명의 세금계산서 가산세")["근거"] and "제2항제3호다목" in _linked(r, "부과제척기간")["내용"]
    r = sa.guide(2024, "차명재산", cross_border=False)
    assert "10년·15년" in _limit(r) and "제5호" in _linked(r, "부과제척기간 특례")["근거"] and "사망한 경우" in _linked(r, "부과제척기간 특례")["내용"]
    r = sa.guide(2024, "기지회사", cross_border=True)
    assert "역외거래는 7년" in _limit(r) and "60%" in _linked(r, "역외거래 부정행위 가산세")["내용"]


def test_conduit_links_beneficial_owner_rule_and_purpose_only_wording():
    r = sa.guide(2022, "도관회사", cross_border=True, nominee_lacks_control=True, real_controller_exists=True, avoidance_purpose=False)
    assert "제93조의2제1항" in _linked(r, "실질귀속자와 제한세율 절차")["근거"]
    assert "괴리는 있으나 조세회피 목적이 없다고 입력" in r["결론"]
    assert "제93조의2" not in _linked(sa.guide(2019, "도관회사", cross_border=True), "실질귀속자와 제한세율 절차")["근거"].split(",")[0]
    r = sa.guide(2022, "도관회사", cross_border=True, nominee_lacks_control=False)
    assert "괴리가 인정되지 않음" in r["결론"]
