"""배당소득 도구의 2027년 지급분 — 소득세법 법률 제22151호, 조세특례제한법 법률 제22152호(2026-12-22 공포) 원문 대조.

연혁 행은 2026-12-25 법제처 연혁을 옮긴 고정 응답이다(실네트워크 없음).
"""
import pytest

from korean_tax_mcp import dividend_income as G
from korean_tax_mcp import law
from test_judgment_window_2027_royalty import ROWS, _rows

MORE = {
    "조세특례제한법": _rows([("20260918", "20260317", "21467"), ("20270101", "20221231", "19199"), ("20270101", "20231231", "19936"), ("20270101", "20251223", "21223"),
                     ("20270101", "20261222", "22152"), ("20270101", "20261222", "22158"), ("20270101", "20261222", "22159"), ("20270316", "20260915", "21927"),
                     ("20270617", "20260616", "21796"), ("20270701", "20261222", "22152"), ("20270909", "20260908", "21901"), ("20280101", "20261222", "22152")]),
    "금융실명거래 및 비밀보장에 관한 법률": _rows([("20250401", "20240213", "20267")]),
    "자산재평가법": _rows([("20200828", "20190827", "16568")]),
}


@pytest.fixture
def history(monkeypatch):
    rows = {name: [dict(row) for row in editions] for name, editions in {**ROWS, **MORE}.items()}
    monkeypatch.setattr(law, "_versions", lambda name: rows.get(name, []))
    monkeypatch.setattr(law, "today", lambda: "20261225")
    return rows


def judged(date, kind, **facts):
    r = G.guide(date, kind, facts)
    assert "error" not in r, r
    return {j["항목"]: j for j in r["판정"]}


@pytest.mark.parametrize("day,rate", [("2026-12-31", 10), ("2027-01-01", 11), ("2027-12-31", 11)])
def test_gross_up_rate_by_payment_date(history, day, rate):
    assert judged(day, "이익배당")["배당가산(Gross-up)"]["가산율(%)"] == rate


def test_treasury_share_purchase_is_a_deemed_dividend_from_2027(history):
    """제17조제2항제1호의2 — 시장 밖에서 회사가 산 자기주식."""
    j = judged("2027-03-02", "의제배당_자기주식취득", market_purchase=False)
    assert j["배당소득 해당"]["판정"] == "해당" and j["수입시기"]["판정"] == "확인 필요" and j["원천징수세율"]["판정"] == "14%"
    assert "지급일 2027-03-02로 봄" in j["배당소득 해당"]["사유"]
    assert list(judged("2027-03-02", "의제배당_자기주식취득", market_purchase=True)) == ["배당소득 해당"]
    assert judged("2027-03-02", "의제배당_자기주식취득")["배당소득 해당"]["판정"] == "확인 필요"
    # 부칙 제4조제1항 — 시행 전 취득분은 종전 규정
    assert judged("2027-01-05", "의제배당_자기주식취득", market_purchase=False, treasury_acquired_on="2026-12-30")["배당소득 해당"]["판정"] == "확인 필요"


def test_retiring_treasury_shares_is_not_taxed_twice(history):
    """제17조제2항제1호 단서와 부칙 제4조제1항."""
    assert judged("2027-06-01", "의제배당_감자", treasury_acquired_on="2027-02-01")["배당소득 해당"]["판정"] == "해당 없음"
    assert judged("2027-06-01", "의제배당_감자", treasury_acquired_on="2026-11-01", corp_tax_paid=True)["배당소득 해당"]["판정"] == "해당"
    assert "treasury_acquired_on" in judged("2027-06-01", "의제배당_감자")["배당소득 해당"]["사유"]


@pytest.mark.parametrize("facts,expected", [
    (dict(corp_tax_paid=False, retire_from_earnings=False), "대상 아님"),
    (dict(corp_tax_paid=False, retire_from_earnings=True), "대상"),
    (dict(corp_tax_paid=True), "대상"),
    (dict(corp_tax_paid=False), "확인 필요"),
    (dict(), "확인 필요"),
])
def test_treasury_gross_up_needs_both_conditions(history, facts, expected):
    """제17조제3항제1호의2 — 가목과 나목을 모두 충족해야 가산에서 빠진다."""
    assert judged("2027-03-02", "의제배당_자기주식취득", market_purchase=False, **facts)["배당가산(Gross-up)"]["판정"] == expected


def test_reserve_cap_moves_to_the_act(history):
    facts = dict(reserve_reduction="주식발행초과금", shareholder="비상장법인 주주", reserve_dividend=150, stock_book_value=100)
    new, old = judged("2027-01-01", "이익배당", **facts)["배당소득 해당"], judged("2026-12-31", "이익배당", **facts)["배당소득 해당"]
    assert new["배당소득(원)"] == old["배당소득(원)"] == 50
    assert "제17조제4항" in new["근거"] and "제26조의3제6항" in old["근거"]


def test_high_dividend_rule_adds_shareholder_return_tests(history):
    new, old = (judged(d, "이익배당")["고배당기업 배당 특례"]["사유"] for d in ("2027-04-01", "2026-04-01"))
    assert "주주환원율" in new and "주주환원율" not in old


def test_blocked_beyond_the_reviewed_year(history):
    assert "2028-01-01" in G.guide("2028-01-01", "이익배당")["error"]
    history["소득세법 시행령"].append({"시행일자": "20270301", "공포일자": "20270301", "공포번호": "39999"})
    assert "error" in G.guide("2027-03-02", "이익배당") and "error" not in G.guide("2026-12-31", "이익배당")


def test_addenda_of_an_amendment_not_yet_in_force(monkeypatch):
    """공포일을 주면 오늘 시행본에 없는 개정의 부칙도 찾는다."""
    monkeypatch.setattr(law, "today", lambda: "20261225")
    monkeypatch.setattr(law, "_versions", lambda name: _rows([("20260701", "20251223", "21221"), ("20270101", "20261222", "22151"), ("20280101", "20261222", "22151")]))
    unit = {"head": "부칙 <제22151호,2026.12.22>", "date": "20261222", "lines": ["제4조(자기주식등에 관한 적용례) 제17조제2항제1호의2의 개정규정은 이 법 시행 이후 자기주식등을 취득하는 경우부터 적용한다."]}
    monkeypatch.setattr(law, "_fetch_law_articles_with_addenda", lambda name, ef: ([], [unit] if ef >= "20270101" else [{**unit, "head": "부칙 <제1호>", "date": "20200101"}]))
    r = law.addenda("소득세법", "17", promulgated="20261222")
    assert r["부칙"][0]["공포일"] == "20261222" and "2027" in r["시행 전 개정"]
    assert law.addenda("소득세법", "17", promulgated="20200101")["부칙"][0]["공포일"] == "20200101"
