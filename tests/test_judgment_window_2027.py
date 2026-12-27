"""판정 도구의 새해 대비 — 2026-12-31 뒤 기준일은 연혁에 원문 대조를 마친 개정 말고 새 개정이 없을 때만 답한다.

연혁 행은 2026-12-24 법제처 연혁의 공포번호·공포일·시행일을 옮긴 고정 응답이다(실네트워크 없음).
"""
from datetime import date

import pytest

from korean_tax_mcp import business_income, interest_income, law, other_income, pension_income, retirement_income, verified_window


def _rows(spec):
    return [{"시행일자": e, "공포일자": p, "공포번호": n} for e, p, n in spec]


ROWS = {
    "소득세법": _rows([
        ("20260421", "20260421", "21548"), ("20260701", "20251223", "21221"),
        ("20270101", "20201229", "17757"), ("20270101", "20221231", "19196"), ("20270101", "20241231", "20615"),
        ("20270101", "20251223", "21221"), ("20270101", "20261222", "22151"),
        ("20270909", "20260908", "21901"),                                   # 다른 법 개정에 따른 타법개정 — 대조하지 않음
        ("20280101", "20261222", "22151"), ("20290101", "20261222", "22151"), ("20290101", "20201229", "17757"),
    ]),
    "소득세법 시행령": _rows([
        ("20261001", "20260930", "36737"), ("20261203", "20261201", "36878"),
        ("20270101", "20220308", "32516"), ("20270101", "20221231", "33207"), ("20270101", "20241231", "35121"),
        ("20270101", "20250228", "35349"), ("20270101", "20251230", "35947"), ("20270101", "20260227", "36129"),
        ("20280101", "20250228", "35349"),
    ]),
    "소득세법 시행규칙": _rows([
        ("20260701", "20260320", "00022"), ("20270101", "20220318", "00907"), ("20270101", "20221231", "00952"),
        ("20270101", "20230320", "00966"), ("20270101", "20241231", "01098"), ("20270101", "20260320", "00022"),
    ]),
    "금융실명거래 및 비밀보장에 관한 법률": _rows([("20250401", "20240102", "19911")]),
    "근로자퇴직급여 보장법 시행령": _rows([("20260101", "20251230", "35950")]),
}


@pytest.fixture
def history(drf, law_today):
    rows = {name: [dict(row) for row in editions] for name, editions in ROWS.items()}
    drf.history(lambda name: rows.get(name, []))
    law_today("20270102")
    return rows


def _other(day, item="상금", **k):
    return other_income.guide(day, item, 1_000_000, **k)


CALLS = {
    "기타소득": lambda day: _other(day),
    "이자소득": lambda day: interest_income.guide(payment_date=day, income_type="예금 이자"),
    "연금소득": lambda day: pension_income.guide(day, "연금저축계좌", age=60),
    "퇴직소득": lambda day: retirement_income.guide(day),
}


@pytest.mark.parametrize("scope", list(CALLS))
def test_last_day_of_built_in_range_answers_without_recheck(drf, history, scope):
    drf.history(lambda name: pytest.fail("범위 안에서는 연혁을 조회하지 않는다"))
    result = CALLS[scope]("2026-12-31")
    assert "error" not in result and "연혁 재확인" not in result


@pytest.mark.parametrize("scope", list(CALLS))
def test_new_year_day_answers_with_reviewed_amendments(history, scope):
    result = CALLS[scope]("2027-01-01")
    assert "error" not in result
    record = result["연혁 재확인"]
    assert record["확인 끝일"] == "2027-01-01" and record["확인한 날"] == "2027-01-02"
    assert {"법령": "소득세법", "시행일": "2027-01-01"} in record["기준일 시행본"]
    acts = [x for x in record["반영한 개정"] if x["법령"] == "소득세법"]
    assert len(acts) == 1 and acts[0]["공포번호"] == "17757, 19196, 20615, 21221, 22151" and acts[0]["원문 대조일"] == "2026-12-24"
    decree = [x["시행일"] for x in record["반영한 개정"] if x["법령"] == "소득세법 시행령"]
    assert decree == ["2026-12-03", "2027-01-01"]
    assert {"법령": "소득세법", "공포번호": "22151", "공포일": "2026-12-22", "시행일": "2028-01-01"} in record["시행 예정 개정"]
    reflected = scope == "기타소득"
    assert ("반영했습니다" in acts[0]["판단"]) is reflected


@pytest.mark.parametrize("scope", list(CALLS))
def test_future_day_answers_only_within_the_reviewed_year(law_today, history, scope):
    law_today("20261224")
    for day in ("2027-01-01", "2027-09-08", "2027-09-09", "2027-12-31"):
        result = CALLS[scope](day)
        assert "error" not in result
        assert result["연혁 재확인"]["앞날 기준일"] == "2026-12-24 현재 공포된 개정 기준 — 이후 공포되는 개정(특히 2월쯤 시행령)은 반영 안 됨"
        assert result["연혁 재확인"]["확인한 날"] == "2026-12-24"
    # 대조하지 않은 시행분(2028-01-01)부터는 앞날이어도 막는다
    result = CALLS[scope]("2028-01-01")
    assert "error" in result and "확인되지 않았습니다" in str(result)
    # 오늘 공포돼 있는 미대조 개정이 하나라도 있으면 막는다
    history["소득세법"] += _rows([("20270101", "20261223", "22300")])
    law.clear_caches()
    assert "확인되지 않았습니다" in str(CALLS[scope]("2027-01-01"))
    history["소득세법"].pop()
    law.clear_caches()
    # 날이 지나 기준일이 과거가 되면 앞날 표시가 없다
    law_today("20270102")
    assert "앞날 기준일" not in CALLS[scope]("2027-01-01")["연혁 재확인"]


@pytest.mark.parametrize("scope", list(CALLS))
@pytest.mark.parametrize(("name", "row"), [
    ("소득세법", ("20270101", "20261230", "22300")),          # 새해 첫날 시행되는 새 개정이 연혁에 나타남
    ("소득세법", ("20270201", "20270115", "22310")),          # 새해에 공포된 개정(시행 전이어도 부칙을 대조하지 않았다)
    ("소득세법 시행령", ("20270101", "20261231", "37000")),   # 연말에 공포된 시행령 개정
    ("소득세법", ("20270101", "20261223", "22151")),          # 같은 번호라도 공포일이 다르면 대조한 개정이 아니다
])
def test_unreviewed_amendment_blocks(history, scope, name, row):
    history[name] += _rows([row])
    result = CALLS[scope]("2027-01-01")
    assert "error" in result and "확인되지 않았습니다" in str(result)


@pytest.mark.parametrize("scope", list(CALLS))
def test_lookup_failure_or_empty_history_blocks(drf, history, scope):
    def broken(name):
        raise OSError("연혁 조회 실패")

    drf.history(broken)
    assert "확인되지 않았습니다" in str(CALLS[scope]("2027-01-01"))
    drf.history(lambda name: [])
    assert "확인되지 않았습니다" in str(CALLS[scope]("2027-01-01"))


@pytest.mark.parametrize(("day", "answers"), [
    ("2027-09-08", True),
    ("2027-09-09", True),     # 타법개정(법률 제21901호) — 양도소득 조문의 인용만 바뀜(2026-12-25 대조)
    ("2027-12-31", True),
    ("2028-01-01", False),    # 법률 제22151호의 2028-01-01 시행분 — 대조하지 않았다
])
def test_later_unreviewed_effective_dates_block(law_today, history, day, answers):
    law_today("20280105")
    for scope in CALLS:
        result = CALLS[scope](day)
        assert ("연혁 재확인" in result) is answers, scope


def test_scope_without_a_review_record_is_blocked(history):
    as_of = date(2027, 1, 1)
    assert verified_window.recheck(("소득세법",), date(2026, 11, 14), as_of, "기타소득")
    assert verified_window.recheck(("소득세법",), date(2026, 11, 14), as_of, "불복") is None
    assert verified_window.recheck(("소득세법",), date(2026, 11, 14), as_of) is None
    # 시행규칙 대조 기록은 연금소득에만 있다
    assert verified_window.recheck(("소득세법 시행규칙",), date(2026, 11, 14), as_of, "연금소득")
    assert verified_window.recheck(("소득세법 시행규칙",), date(2026, 11, 14), as_of, "사업소득") is None


def test_beyond_inside_range_does_not_look_up(drf):
    drf.history(lambda name: pytest.fail("조회하지 않는다"))
    assert verified_window.beyond(("소득세법",), date(2026, 11, 14), date(2026, 12, 31), date(2026, 12, 31), "기타소득") == (None, None)


def test_other_income_crypto_deferred_to_2029_and_new_item_notice(law_today, history):
    law_today("20270602")
    judged = {p["항목"]: p for p in _other("2027-06-01", "가상자산")["판정"]}
    assert judged["시행 여부"]["판정"] == "과세 안 함(시행 전)" and "2029.1.1. 이후" in judged["시행 여부"]["사유"]
    assert "2028.12.31. 보유분" in judged["시행 여부"]["2029 시행 예정본"]
    after, before = _other("2027-01-01"), _other("2026-12-31")
    notice = {x["항목"]: x for x in after["2027.1.1. 달라진 것"]}
    assert "제21조제1항제22호의3" in notice["퇴직한 임원등의 할인 이익"]["근거"] and "부칙 제3조" in notice["퇴직한 임원등의 할인 이익"]["근거"]
    assert "2027.1.1. 달라진 것" not in before
    religious = other_income.guide("2027-01-01", "종교인소득", 1_000_000)
    assert any(x["항목"] == "종교인 자녀 보육 금액 비과세" for x in religious["2027.1.1. 달라진 것"])
    # 범위 안 기준일의 다른 판정은 그대로다
    keep = lambda r: [p for p in r["판정"]]
    assert keep(after) == keep(before)


def test_interest_year_only_uses_today_while_year_is_open(history):
    result = interest_income.guide(year=2027, income_type="예금 이자")
    assert result["기준일"] == "2027-01-02" and "오늘(2027-01-02)" in result["기준일 주의"]
    assert result["연혁 재확인"]["확인 끝일"] == "2027-01-02"
    closed = interest_income.guide(year=2026, income_type="예금 이자")
    assert closed["기준일"] == "2026-12-31" and "연혁 재확인" not in closed
    rate = {p["항목"]: p["판정"] for p in interest_income.guide(payment_date="2027-01-01", income_type="예금 이자", facts={"unverified_name": True})["판정"]}
    assert rate["원천징수세율"] == {p["항목"]: p["판정"] for p in interest_income.guide(
        payment_date="2026-12-31", income_type="예금 이자", facts={"unverified_name": True})["판정"]}["원천징수세율"]


def test_pension_and_retirement_rules_carry_over(history):
    assert pension_income.lifetime_rate(date(2027, 1, 1)) == 3
    new, old = pension_income.guide("2027-01-01", "연금저축계좌", age=60), pension_income.guide("2026-12-31", "연금저축계좌", age=60)
    assert new["판정"] == old["판정"]
    assert pension_income.guide("2027-01-01")["연혁 재확인"]["확인 끝일"] == "2027-01-01"
    new, old = retirement_income.guide("2027-01-01"), retirement_income.guide("2026-12-31")
    assert new["요건"] == old["요건"]


def test_business_income_2027_by_taxable_period(law_today, history):
    result = business_income.guide(2027, "부동산임대업", house_count=1, house_prices=[1_000_000_000])
    assert result["과세기간"] == 2027 and "2027-01-02 현재 시행본" in result["과세기간 주의"]
    assert result["연혁 재확인"]["확인 끝일"] == "2027-01-02"
    judged = {p["항목"]: p for p in result["판정"]}
    assert "거주자만" in judged["주택임대 — 1주택 비과세"]["사유"] and judged["주택임대 — 1주택 비과세"]["판정"] == "비과세"
    assert "거주자만" not in str(business_income.guide(2026, "부동산임대업", house_count=1, house_prices=[1_000_000_000]))
    assert "2029.12.31.까지" in business_income.small_house(2027)[1] and "2026.12.22. 개정" in business_income.small_house(2027)[1]
    assert "2026.12.31.까지" in business_income.small_house(2026)[1]
    cash = [p for p in business_income.guide(2027, "도매·소매업", revenue_prev=400_000_000)["판정"] if p["항목"] == "현금영수증"][0]
    assert "보육시설 운영업" in cash["사유"] and "제36129호 부칙 제1조제1호·제16조" in cash["사유"]
    assert 2027 in cash["별표 3의3 연도별 추가 업종"]
    assert 2027 not in [p for p in business_income.guide(2026, "도매·소매업", revenue_prev=400_000_000)["판정"] if p["항목"] == "현금영수증"][0]["별표 3의3 연도별 추가 업종"]
    # 시작하지 않은 과세기간은 답하지 않는다
    assert "error" in business_income.guide(2028, "도매·소매업")
    # 시작 전 과세기간 — 1.1. 시행 예정본을 대조한 해만 앞날 표시와 함께 답한다
    law_today("20261224")
    ahead = business_income.guide(2027, "도매·소매업")
    assert "2027년 과세기간이 시작되지 않음 — 2027-01-01 시행 예정본" in ahead["과세기간 주의"]
    assert ahead["연혁 재확인"]["앞날 기준일"].startswith("2026-12-24 현재 공포된 개정 기준")
    assert "error" in business_income.guide(2028, "도매·소매업")
    # 끝난 과세기간은 12.31. 시행본까지 연혁이 이어져야 한다 — 2027-09-09 타법개정까지 대조했다
    law_today("20280105")
    closed = business_income.guide(2027, "도매·소매업")
    assert "error" not in closed and closed["연혁 재확인"]["확인 끝일"] == "2027-12-31"


def test_business_income_blocks_when_new_amendment_appears(history):
    history["소득세법 시행령"] += _rows([("20270101", "20261231", "37000")])
    assert "확인되지 않았습니다" in str(business_income.guide(2027, "도매·소매업"))
    assert "error" not in business_income.guide(2026, "도매·소매업")


def test_rule_changes_already_enacted_are_hard_stops(drf, law_today, history):
    # 연혁에 대조하지 않은 개정이 하나도 없어도, 내장 규칙이 없는 날짜는 답하지 않는다
    drf.history(lambda name: [{"시행일자": "20260701", "공포일자": "20251223", "공포번호": "21221"}])
    law_today("20310105")
    assert "연혁 재확인" in other_income.guide("2028-12-31", "강연료", 1_000_000)
    crypto = other_income.guide("2029-01-01", "강연료", 1_000_000)
    assert set(crypto) == {"error", "오류 종류"} and crypto["오류 종류"] == "범위 밖" and "확인되지 않았습니다" in crypto["error"]
    assert "연혁 재확인" in business_income.guide(2029, "도매·소매업")
    for year in (2030, 10000):
        late = business_income.guide(year, "도매·소매업")
        assert "error" in late and "확인되지 않았습니다" in str(late)


@pytest.mark.parametrize("year", [0, -1, 10000, 10**20])
def test_interest_year_out_of_calendar_range_is_input_error(year):
    assert "error" in interest_income.guide(year=year)


@pytest.mark.parametrize(("tool", "args"), [
    ("interest_income_guide", {"payment_date": "2030-01-02"}),
    ("dividend_income_guide", {"date": "2027-01-02"}),
    ("other_income_guide", {"date": "2027-01-02", "income_item": "상금"}),
    ("pension_income_guide", {"receipt_date": "2027-01-02"}),
    ("retirement_income_guide", {"retirement_date": "2027-01-02"}),
    ("business_income_guide", {"year": 2027}),
    ("interest_withholding_guide", {"payment_date": "2027-01-02"}),
    ("royalty_withholding_guide", {"payment_date": "2027-01-02"}),
    ("family_business_succession_guide", {"inheritance_date": "2027-01-02"}),
    ("vat_exempt_zero_rate_guide", {"supply_date": "2027-01-02"}),
    ("nominee_trust_guide", {"registration_date": "2027-01-02", "trust_type": "타인명의"}),
    ("sponsorship_payment_guide", {"payment_date": "2027-01-02", "rows": [{}]}),
])
def test_future_date_distinguishes_missing_key_and_unreviewed_history(tool, args, law_today,
                                                                     monkeypatch, request):
    from korean_tax_mcp import server

    law_today("20261227")
    monkeypatch.delenv("LAW_OC", raising=False)
    invoke = getattr(server, tool)
    missing_key = invoke(**args)
    assert missing_key["오류 종류"] == "조회 실패"
    drf = request.getfixturevalue("drf")
    drf.history(lambda name: _rows([("20270101", "20261228", "99001")]))
    unreviewed = invoke(**args)
    assert unreviewed == {**missing_key, "오류 종류": "범위 밖"}

    # 새 개정이 없어도 해당 연도의 개정을 대조한 기록이 없으면 범위를 넓히지 않는다.
    drf.history(lambda name: _rows([("20200101", "20191231", "10001")]))
    assert invoke(**args) == unreviewed


def test_future_date_keeps_lookup_exception_and_limit_distinct(drf):
    from korean_tax_mcp import net, server

    def check_exception(error):
        def unavailable(name):
            raise error

        drf.history(unavailable)
        return server.interest_income_guide(payment_date="2030-01-02")

    failed = check_exception(OSError("연혁 조회 실패"))
    assert failed["오류 종류"] == "조회 실패" and "확인되지 않았습니다" in failed["error"]
    limit = net.CallBudgetExceeded(1, 1)
    assert check_exception(limit) == {"error": str(limit), "오류 종류": "조회 상한",
                                      "오류 안내": "다시 시도해도 같음, 승인된 상한을 올려야 함"}
