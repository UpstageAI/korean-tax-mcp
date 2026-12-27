"""국외 지급 이자 원천징수 도구의 2027년 지급분. 연혁 행은 사용료 시험의 고정 응답을 쓴다(실네트워크 없음)."""
import pytest

from korean_tax_mcp import interest_withholding as G
from korean_tax_mcp import law
from test_judgment_window_2027_royalty import ROWS, history  # noqa: F401


def ask(day, **kw):
    return G.guide(day, "미국", payment_kind="차입금 이자", payer_type="내국법인·거주자·국가 등", treaty_lookup=False, **kw)


def judged(r):
    assert "error" not in r, r
    return {j["항목"]: j for j in r["판정"]}


def test_every_law_in_scope_has_rows():
    assert set(G.LAWS) <= set(ROWS)


@pytest.mark.parametrize("day", ["2027-01-01", "2027-04-01", "2027-09-09", "2027-12-31"])
@pytest.mark.parametrize("who", ["법인", "개인"])
def test_2027_payments_give_the_same_judgment_as_2026(history, day, who):
    new, old = ask(day, recipient_type=who, related_party=True), ask("2026-12-31", recipient_type=who, related_party=True)
    assert "연혁 재확인" in new and "연혁 재확인" not in old
    assert {k: v["판정"].replace("2028년", "2027년") for k, v in judged(new).items()} == {k: v["판정"] for k, v in judged(old).items()}
    assert all(s["인자"].get("year", 2027) == 2027 for s in new["계산 다음 단계"])


def test_unreviewed_year_and_new_amendment_stay_blocked(history):
    assert "2028-01-01" in ask("2028-01-01")["error"]
    history["법인세법"].append({"시행일자": "20270301", "공포일자": "20270210", "공포번호": "29999"})
    law.clear_caches()
    assert "error" in ask("2027-03-01")


def test_failed_history_lookup_is_not_an_answer(drf, history, monkeypatch):
    def fail(name): raise RuntimeError("조회 실패")
    drf.history(fail)
    assert "error" in ask("2027-01-01") and "error" not in ask("2026-12-31")
