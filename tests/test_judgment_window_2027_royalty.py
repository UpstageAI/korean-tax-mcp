"""국외 지급 사용료 원천징수 도구의 새해 대비.

2026-11-14 뒤 연혁 행은 2026-12-24 법제처 연혁의 공포번호·공포일·시행일을 옮긴 고정 응답이다(실네트워크 없음).
"""
import pytest

from korean_tax_mcp import law, royalty_withholding


def _rows(spec):
    return [{"시행일자": e, "공포일자": p, "공포번호": n} for e, p, n in spec]


ROWS = {
    "법인세법": _rows([("20260701", "20251223", "21217"), ("20270101", "20201222", "17652"), ("20270101", "20261222", "22148"),
                   ("20280101", "20101230", "10423"), ("20280101", "20261222", "22148"), ("20290101", "20201222", "17652")]),
    "법인세법 시행령": _rows([("20261001", "20260930", "36738"), ("20261203", "20261201", "36878"), ("20270101", "20220308", "32517"),
                       ("20270101", "20250228", "35350"), ("20270101", "20260227", "36130")]),
    "소득세법": _rows([("20260701", "20251223", "21221"), ("20270101", "20201229", "17757"), ("20270101", "20221231", "19196"),
                   ("20270101", "20241231", "20615"), ("20270101", "20251223", "21221"), ("20270101", "20261222", "22151"),
                   ("20270909", "20260908", "21901"), ("20280101", "20261222", "22151")]),
    "소득세법 시행령": _rows([("20261001", "20260930", "36737"), ("20261203", "20261201", "36878"), ("20270101", "20220308", "32516"),
                       ("20270101", "20221231", "33207"), ("20270101", "20241231", "35121"), ("20270101", "20250228", "35349"),
                       ("20270101", "20251230", "35947"), ("20270101", "20260227", "36129"), ("20280101", "20250228", "35349")]),
    "국세기본법": _rows([("20261002", "20260929", "21987"), ("20270101", "20261222", "22143"), ("20270401", "20261222", "22143"),
                    ("20270623", "20261222", "22143"), ("20280101", "20261222", "22143"), ("20280101", "20251223", "21212")]),
    "국세기본법 시행령": _rows([("20260701", "20260227", "36125")]),
    "지방세법": _rows([("20260701", "20251231", "21308"), ("20270101", "20201229", "17769"), ("20270101", "20230314", "19230"),
                   ("20270101", "20251231", "21308"), ("20270909", "20260908", "21901")]),
    "지방세기본법": _rows([("20261002", "20260929", "22017")]),
    "국제조세조정에 관한 법률": _rows([("20260102", "20251223", "21215"), ("20270101", "20261222", "22146")]),
    "국제조세조정에 관한 법률 시행령": _rows([("20260227", "20260227", "36128")]),
    "부가가치세법": _rows([("20260102", "20251001", "21065"), ("20270101", "20261222", "22149"), ("20270701", "20261222", "22149")]),
    "관세법": _rows([("20261002", "20260324", "21490"), ("20270101", "20261222", "22142"), ("20270401", "20261222", "22142"),
                  ("20270701", "20261222", "22142"), ("20270801", "20261222", "22142")]),
    "관세법 시행령": _rows([("20260701", "20260227", "36140"), ("20261215", "20261215", "36941")]),
}


@pytest.fixture
def history(monkeypatch):
    rows = {name: [dict(row) for row in editions] for name, editions in ROWS.items()}
    monkeypatch.setattr(law, "_versions", lambda name: rows.get(name, []))
    monkeypatch.setattr(law, "today", lambda: "20280105")
    return rows


def ask(day, **kw):
    return royalty_withholding.guide(day, "미국", licensed=["특허"], treaty_lookup=False, **kw)


def judged(result):
    return {j["항목"]: j for j in result["판정"]}


def test_every_law_in_scope_has_rows():
    assert set(ROWS) == set(royalty_withholding.LAWS)


def test_range_end_and_new_year_day(history, monkeypatch):
    first = ask("2027-01-01")
    assert "error" not in first and first["연혁 재확인"]["확인 끝일"] == "2027-01-01"
    reviewed = {(x["법령"], x["시행일"]): x["공포번호"] for x in first["연혁 재확인"]["반영한 개정"]}
    assert reviewed[("법인세법", "2027-01-01")] == "17652, 22148" and reviewed[("관세법 시행령", "2026-12-15")] == "36941"
    assert reviewed[("국세기본법", "2027-01-01")] == "22143" and len(reviewed) == 12
    assert any("연혁 재확인 대상이 아님" in x for x in first["한계"])
    monkeypatch.setattr(law, "_versions", lambda name: pytest.fail("범위 안에서는 연혁을 조회하지 않는다"))
    last = ask("2026-12-31")
    assert "error" not in last and "연혁 재확인" not in last and last["한계"] == royalty_withholding.LIMITS


def test_rules_carry_over(history):
    new, old = ask("2027-01-01"), ask("2026-12-31")
    assert new["결정"] == old["결정"]
    a, b = judged(new), judged(old)
    assert set(a) == set(b)
    for key in a:      # 제출 기한의 연도만 지급일을 따라 달라진다
        assert str(a[key]).replace("2028년 2월", "2027년 2월") == str(b[key]), key


def test_penalty_period_follows_statutory_due_date(history):
    # 부칙 제5조제1항: 2027.1.1. 이후 법정납부기한이 도래하는 분부터 — 매월 납부면 2026.12.1. 이후 지급분
    before, after = judged(ask("2026-11-30"))["절차 — 미이행 가산세"], judged(ask("2026-12-01"))["절차 — 미이행 가산세"]
    assert "납부고지일의 전날" not in before["사유"] and "부칙 제5조" not in before["근거"]
    assert "납부고지일의 전날(납부고지일 전에 납부했으면 그 납부일)까지" in after["사유"] and "법률 제22143호 부칙 제5조" in after["근거"]
    assert before["판정"] == after["판정"]


def test_unreviewed_effective_dates_block(history):
    # 소득세법·지방세법 타법개정(법률 제21901호, 2027-09-09 시행)은 이 도구가 쓰지 않는 조문이다(2026-12-25 대조). 2028-01-01 시행분은 대조하지 않았다
    for day in ("2027-09-08", "2027-09-09", "2027-12-31"):
        assert "연혁 재확인" in ask(day)
    result = ask("2028-01-01")
    assert set(result) == {"error"} and "확인되지 않았습니다" in result["error"]


def test_future_new_amendment_and_lookup_failure_block(history, monkeypatch):
    monkeypatch.setattr(law, "today", lambda: "20261224")
    ahead = ask("2027-01-01")["연혁 재확인"]
    assert ahead["앞날 기준일"].startswith("2026-12-24 현재 공포된 개정 기준") and ahead["확인한 날"] == "2026-12-24"
    assert "확인되지 않았습니다" in ask("2028-01-01")["error"]
    monkeypatch.setattr(law, "today", lambda: "20270102")
    assert "앞날 기준일" not in ask("2027-01-01")["연혁 재확인"]
    monkeypatch.setattr(law, "today", lambda: "20261224")   # 아래 막힘은 앞날 기준일에서도 같다
    history["법인세법 시행령"] += _rows([("20270101", "20261231", "37100")])
    assert "확인되지 않았습니다" in ask("2027-01-01")["error"]
    history["법인세법 시행령"].pop()
    history["관세법"][1]["공포일자"] = "20261223"        # 같은 공포번호라도 공포일이 다르면 다른 개정
    assert "확인되지 않았습니다" in ask("2027-01-01")["error"]

    def broken(name):
        raise OSError("연혁 조회 실패")

    monkeypatch.setattr(law, "_versions", broken)
    assert "확인되지 않았습니다" in ask("2027-01-01")["error"]
