"""exit_tax_requirements_guide — 출국일별 시행본·거주기간 날짜 셈·계산 MCP 인자 대조(기계 대조)."""
import asyncio
from datetime import timedelta

import pytest

from korean_tax_mcp import exit_tax_requirements as E
from korean_tax_mcp.server import mcp

# 계산 MCP emigration_exit_tax의 인자 이름(계산 MCP server.py 서명 그대로) — 넘기는 인자는 이 안에 있어야 함
CALC_ARGS = {"departure_date", "residence_years_in_10", "major_shareholder", "holdings", "holdings_reported",
             "unreported_face_value", "manager_reported", "foreign_worker_exempt"}
LONG = [{"kind": "주소", "start": "2000-01-01"}]          # 10년 창 전체가 주소


def _row(r, head):
    return next(x for x in r["판정"] if x["항목"].startswith(head))


@pytest.mark.parametrize("day,concl,shares", [
    ("2017-12-31", "납세의무 없음 — 2018.1.1. 전 출국", None),
    ("2018-01-01", "국외전출세 납세의무 있음", "평가이익"),
    ("2019-06-30", "국외전출세 납세의무 있음", "법률 제16104호 개정"),
    ("2020-01-01", "국외전출세 납세의무 있음", "2020.1.1.~2026.12.31. 시행본"),
    ("2026-12-31", "국외전출세 납세의무 있음", "2020.1.1.~2026.12.31. 시행본"),
    ("2027-01-01", "국외전출세 납세의무 있음", "다목 국외주식등 포함"),
])
def test_edition_by_departure_date(day, concl, shares):
    r = E.guide(day, LONG, None, True)
    assert r["결론"].startswith(concl), r["결론"]
    if shares:
        assert shares in r["대상 주식등"]
        assert set(r["계산 다음 단계"]["인자"]) <= CALC_ARGS
    if day.startswith("2019"):
        assert any("2019년 출국분 대상 주식등" in c for c in r["확인 필요"])


def test_after_verified_editions_is_error():
    assert E.guide("2028-01-01")["error"] == "입력 확인 필요"


def test_residence_counted_from_dates():
    # 거소는 입국한 날의 다음 날부터(시행령 제4조제1항), 주소는 주소를 둔 날부터, 겹친 날은 한 번
    start, rows, total = E.residence_days(E._d("2026-06-30", "d"), [
        {"kind": "거소", "start": "2026-06-01", "end": "2026-06-30"},
        {"kind": "주소", "start": "2026-06-20", "end": "2026-06-30"}])
    assert start.isoformat() == "2016-06-30"
    assert rows[0]["센 구간"] == "2026-06-02~2026-06-30" and rows[0]["일수"] == 29 and rows[1]["일수"] == 11 and total == 29
    # 창 밖 구간은 세지 않음, 창 첫날(10년 전 같은 날)은 넣음
    _s, rows, total = E.residence_days(E._d("2026-06-30", "d"), [{"kind": "주소", "start": "2005-01-01", "end": "2016-06-30"}])
    assert total == 1 and rows[0]["센 구간"] == "2016-06-30~2016-06-30"


@pytest.mark.parametrize("days,verdict", [(1824, "미충족"), (1825, "확인 필요"), (1829, "확인 필요"), (1830, "충족")])
def test_five_year_boundary_scattered(days, verdict):
    # 흩어진 두 구간의 합계 — 일수 환산을 법령이 정하지 않아 1,825~1,829일은 확인 필요, 그때는 연수를 넘기지 않음
    dep = E._d("2026-06-30", "d")
    first_end = E._d("2017-12-31", "d")
    second = dep - timedelta(days=days - (first_end - E._d("2017-01-01", "d")).days - 2)
    periods = [{"kind": "주소", "start": "2017-01-01", "end": "2017-12-31"}, {"kind": "주소", "start": second.isoformat()}]
    r = E.guide("2026-06-30", periods, None, True)
    assert r["거주기간 계산"]["합계 일수"] == days
    assert _row(r, "거주기간")["판정"] == verdict
    a = r["계산 다음 단계"]["인자"]
    if verdict == "확인 필요":
        assert "residence_years_in_10" not in a and "residence_years_in_10" in r["계산 다음 단계"]["채울 인자"]
        assert r["결론"].startswith("확인 필요")
    else:
        assert (a["residence_years_in_10"] >= 5) == (verdict == "충족")
    if verdict == "미충족":
        assert r["결론"].startswith("납세의무 없음")


@pytest.mark.parametrize("start,verdict", [
    ("2021-07-01", "충족"),     # 2021-07-01~2026-06-30, 1,826일 — 역으로 5년이 되는 날 2026-06-30
    ("2021-07-02", "미충족"),   # 1,825일 — 5년이 되는 날 2026-07-01에 못 미침
])
def test_five_year_boundary_continuous_by_calendar(start, verdict):
    r = E.guide("2026-06-30", [{"kind": "주소", "start": start}], None, True)
    assert _row(r, "거주기간")["판정"] == verdict
    yrs = r["계산 다음 단계"]["인자"]["residence_years_in_10"]
    assert (yrs >= 5) == (verdict == "충족")      # 계산 MCP가 판정과 같은 쪽으로 계산


def test_continuous_from_feb_29_ends_feb_28():
    # 2020-02-29부터 5년 — 2025년에 2월 29일이 없어 그 달 말일 2025-02-28에 만료(민법 제160조제3항)
    assert E._years_end(E._d("2020-02-29", "d"), 5).isoformat() == "2025-02-28"
    assert E._years_end(E._d("2021-07-01", "d"), 5).isoformat() == "2026-06-30"
    short = E.guide("2025-02-27", [{"kind": "주소", "start": "2020-02-29"}], None, True)
    assert short["거주기간 계산"]["합계 일수"] == 1826 and _row(short, "거주기간")["판정"] == "미충족"
    assert short["계산 다음 단계"]["인자"]["residence_years_in_10"] < 5
    assert _row(E.guide("2025-02-28", [{"kind": "주소", "start": "2020-02-29"}], None, True), "거주기간")["판정"] == "충족"


def test_worker_edge_inputs():
    base = dict(major_shareholder=True, foreign_worker=True, daily_worker=False)
    # 출국이 근로 종료 전 — 6개월 판정을 하지 않고 확인 필요
    periods = [{"kind": "거소", "start": "2020-03-01"}]
    total = E.guide("2027-03-01", periods)["거주기간 계산"]["합계 일수"]
    r = E.guide("2027-03-01", periods, work_end_date="2027-06-30", work_days_in_korea=total, **base)
    assert _row(r, "외국인근로자")["판정"] == "확인 필요" and "foreign_worker_exempt" not in r["계산 다음 단계"]["인자"]
    # 80%에 하루 모자라면 표시도 80.0%가 아님
    need = -(-total * 4 // 5)
    r = E.guide("2027-03-01", periods, work_end_date="2027-01-31", work_days_in_korea=need - 1, **base)
    assert "= 80.0%" not in _row(r, "외국인근로자")["사유"]
    # 2018년 1~3월 출국은 시행본 추정을 확인 필요에, 2027년 5억원 판정 안내
    assert any("2018.1.1.~3.31." in c for c in E.guide("2018-02-01", LONG, None, True)["확인 필요"])
    assert any("5억원 이하 제외" in c for c in E.guide("2027-03-01", LONG, None, True)["확인 필요"])


def test_leap_day_departure_and_bad_period():
    r = E.guide("2024-02-29", LONG, None, True)
    assert r["거주기간 계산"]["창"].startswith("2014-02-28") and any("2월 29일 출국" in c for c in r["확인 필요"])
    assert E.guide("2026-06-30", [{"kind": "주소", "start": "2020-01-01", "end": "2019-01-01"}])["error"] == "입력 확인 필요"


def test_years_given_directly_and_conflict():
    r = E.guide("2026-06-30", None, 6.5, True)
    assert _row(r, "거주기간")["판정"] == "충족" and r["계산 다음 단계"]["인자"]["residence_years_in_10"] == 6.5
    r = E.guide("2026-06-30", LONG, 3.0, True)
    assert r["계산 다음 단계"]["인자"]["residence_years_in_10"] == 10.0
    assert any("구간으로 센 값을 씀" in c for c in r["확인 필요"])


def test_major_shareholder_missing_or_false():
    r = E.guide("2026-06-30", LONG)
    assert _row(r, "대주주")["판정"] == "확인 필요" and "2025-12-31" in _row(r, "대주주")["사유"]
    assert "major_shareholder" in r["계산 다음 단계"]["채울 인자"] and r["결론"].startswith("확인 필요")
    r = E.guide("2026-06-30", LONG, None, False)
    assert r["결론"].startswith("납세의무 없음") and r["계산 다음 단계"]["인자"]["major_shareholder"] is False
    r = E.guide("2027-06-30", LONG, None, True)
    assert "국외주식등(제94조제1항제3호다목)을 빼고" in _row(r, "대주주")["사유"]


def test_foreign_worker_exclusion_2027():
    base = dict(departure_date="2027-03-01", residence_periods=[{"kind": "거소", "start": "2020-03-01"}], major_shareholder=True,
                foreign_worker=True, daily_worker=False, work_end_date="2027-01-31")
    total = E.guide(**base)["거주기간 계산"]["합계 일수"]
    need = -(-total * 4 // 5)                      # 100분의 80 이상이 되는 가장 작은 날수
    r = E.guide(**base, work_days_in_korea=need)
    assert _row(r, "외국인근로자")["판정"] == "해당" and r["계산 다음 단계"]["인자"]["foreign_worker_exempt"] is True
    r = E.guide(**base, work_days_in_korea=need - 1)
    assert _row(r, "외국인근로자")["판정"] == "해당 없음" and r["계산 다음 단계"]["인자"]["foreign_worker_exempt"] is False
    assert E.guide(**base, work_days_in_korea=total + 1)["error"] == "입력 확인 필요"
    assert _row(E.guide(**{**base, "daily_worker": True}, work_days_in_korea=total), "외국인근로자")["판정"] == "해당 없음"
    r = E.guide(**{**base, "work_end_date": None}, work_days_in_korea=total)
    assert _row(r, "외국인근로자")["판정"] == "확인 필요" and "foreign_worker_exempt" not in r["계산 다음 단계"]["인자"]


@pytest.mark.parametrize("end,last", [("2027-01-31", "2027-07-31"), ("2027-06-30", "2027-12-31"), ("2027-02-28", "2027-08-31"),
                                      ("2026-08-30", "2027-02-28"), ("2026-08-31", "2027-02-28")])
def test_six_months_from_work_end(end, last):
    # 근로 종료일 다음 날부터 6개월(국세기본법 제4조 → 민법 제157조·제160조) — 그날까지 출국이면 해당, 다음 날이면 아님
    nxt = (E._d(last, "d") + timedelta(days=1)).isoformat()
    assert E._months_after(E._d(end, "d"), 6).isoformat() == last
    for dep, want in ((last, "해당"), (nxt, "해당 없음")):
        if dep > "2027-12-31" or dep < "2027-01-01":
            continue
        periods = [{"kind": "거소", "start": "2020-03-01", "end": dep}]
        total = E.guide(dep, periods)["거주기간 계산"]["합계 일수"]
        r = E.guide(dep, periods, None, True, foreign_worker=True, daily_worker=False, work_end_date=end, work_days_in_korea=total)
        assert _row(r, "외국인근로자")["판정"] == want, (end, dep)


def test_family_exclusion_is_not_concluded():
    # 제3호는 그 외국인근로자가 제2호를 갖췄는지 이 도구가 보지 않음 — 단정하지 않고, 국외주식등 전부를 빼는 인자도 넘기지 않음
    for fw in (None, False, True):
        r = E.guide("2027-03-01", LONG, None, True, foreign_worker=fw, family_of_foreign_worker_acquired_before_work=True)
        assert _row(r, "외국인근로자 가족")["판정"] == "확인 필요"
        assert "foreign_worker_exempt" not in r["계산 다음 단계"]["인자"]
        assert any("그 뒤 취득분까지 빠져" in c for c in r["확인 필요"])


def test_foreign_share_floor_and_before_2027():
    r = E.guide("2027-03-01", LONG, None, True, foreign_shares_value=500_000_000)
    assert _row(r, "국외주식등 5억원")["판정"] == "해당"
    assert _row(E.guide("2027-03-01", LONG, None, True, foreign_shares_value=500_000_001), "국외주식등 5억원")["판정"] == "해당 없음"
    r = E.guide("2026-03-01", LONG, None, True, foreign_shares_value=900_000_000, foreign_worker=True)
    assert not [x for x in r["판정"] if "국외주식등" in x["항목"]] and any("2027.1.1. 이후 출국분부터" in c for c in r["확인 필요"])
    assert "foreign_worker_exempt" not in r["계산 다음 단계"]["인자"]


def test_bad_input():
    assert E.guide("2026-13-01")["error"] == "입력 확인 필요"
    assert "residence_periods[0]" in E.guide("2026-06-30", [{"kind": "집", "start": "2020-01-01"}])["문제"][0]


def test_calc_args_match_signature_names_and_types():
    # 계산 MCP emigration_exit_tax 서명(이름·형)을 옮긴 표 — 넘기는 인자가 그 이름·형인지
    types = {"departure_date": str, "residence_years_in_10": float, "major_shareholder": bool, "foreign_worker_exempt": bool}
    r = E.guide("2027-03-01", [{"kind": "거소", "start": "2018-03-01"}], None, True, foreign_worker=True, daily_worker=False,
                work_end_date="2027-01-31", work_days_in_korea=3000)
    a = r["계산 다음 단계"]["인자"]
    assert set(a) <= CALC_ARGS and set(types) == set(a)
    assert all(type(a[k]) is t for k, t in types.items()), {k: type(v).__name__ for k, v in a.items()}


def test_overview_and_registration():
    r = E.guide()
    assert {"요건", "대상 주식등", "거주기간 셈법", "부칙별 적용 시점", "다음 단계"} <= set(r)
    tools = {t.name: t for t in asyncio.run(mcp.list_tools())}
    t = tools["exit_tax_requirements_guide"]
    assert "언제" in t.description and len(" ".join(t.description.split())) < 800
    assert set(t.input_schema["properties"]) - {"lang"} == {
        "departure_date", "residence_periods", "residence_years_in_10", "major_shareholder", "foreign_shares_value", "foreign_worker",
        "work_days_in_korea", "work_end_date", "daily_worker", "family_of_foreign_worker_acquired_before_work"}
