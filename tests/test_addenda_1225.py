"""부칙 원문으로 채운 적용 시기 — 해외신탁 과태료 한도, 계좌 신고 면제의 연도 경계, 조세정보 요청 특례."""
from datetime import date

from korean_tax_mcp import offshore_case as oc

TODAY = date(2026, 12, 25)


def _acct(year):
    return oc._duties(year)["해외금융계좌"]["면제"]


def test_account_exemption_follows_the_year():
    assert "183일 이하" in _acct(2024) and "제7호" not in _acct(2024).split(" — 2024년분까지")[0]
    assert "182일 이하" in _acct(2025) and "제6호" in _acct(2025) and "부칙 제20612호 제5조" in _acct(2025)
    assert "국제기관 근무자" not in _acct(2022) and "국제기관 근무자" in _acct(2023)


def test_trust_penalty_cap_transition():
    cap = oc._duties(2026)["해외신탁"]["미이행"]
    assert "부칙 제22146호 제4조" in cap and "한도 1억원" in cap and "거짓 제출" in cap and "찾지 못" not in cap
    assert not any("찾지 못" in x for x in oc.LIMITS)


def test_information_request_rule_has_its_start():
    r = oc.guide(2024, "법인", status="거주자·내국법인", holdings=["해외현지법인"], fraud=True, today=TODAY)
    e = next(x for x in r["고리"] if x["고리"].startswith("4"))["효과"]
    assert "부칙 제16097호 제4조제1항" in e and "부칙 제20611호 제4조" in e


def test_comprehensive_real_estate_tax_claim_transition():
    from korean_tax_mcp import correction_claim as cc
    r = cc.assess("종합부동산세", date(2024, 12, 16), "기한 내", "과다 신고", as_of=date(2025, 6, 1), increased_assessment=False, additional_holidays=[])
    assert any("부칙 제5조제3항제1호·제2호" in c and "2023.1.1. 이후 그 사유가 발생" in c for c in r["확인 필요"])
