"""exit_tax_requirements_guide — 출국일별 시행본·거주기간 날짜 셈·계산 MCP 인자 대조(기계 대조)."""
import asyncio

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
    ("2019-06-30", "국외전출세 납세의무 있음", "2019 시행본 미대조"),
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
        assert any("2019년 출국분의 대상 주식등" in c for c in r["확인 필요"])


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
def test_five_year_boundary(days, verdict):
    dep = E._d("2026-06-30", "d")
    first = dep - __import__("datetime").timedelta(days=days - 1)
    r = E.guide("2026-06-30", [{"kind": "주소", "start": first.isoformat()}], None, True)
    assert r["거주기간 계산"]["합계 일수"] == days
    assert _row(r, "거주기간")["판정"] == verdict
    assert r["계산 다음 단계"]["인자"]["residence_years_in_10"] == int(days / 365 * 10_000) / 10_000
    if verdict == "미충족":
        assert r["결론"].startswith("납세의무 없음")
    if verdict == "확인 필요":
        assert r["결론"].startswith("확인 필요")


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
    r = E.guide(**base, work_days_in_korea=int(total * 0.8) + 1)
    assert _row(r, "외국인근로자")["판정"] == "해당" and r["계산 다음 단계"]["인자"]["foreign_worker_exempt"] is True
    r = E.guide(**base, work_days_in_korea=int(total * 0.79))
    assert _row(r, "외국인근로자")["판정"] == "해당 없음" and r["계산 다음 단계"]["인자"]["foreign_worker_exempt"] is False
    # 근로 종료일부터 6개월 — 1월 31일 종료면 7월 31일까지 출국
    late = {**base, "departure_date": "2027-08-01", "residence_periods": [{"kind": "거소", "start": "2020-03-01", "end": "2027-08-01"}]}
    assert _row(E.guide(**late, work_days_in_korea=10_000), "외국인근로자")["판정"] == "해당 없음"
    ok = {**late, "departure_date": "2027-07-31", "residence_periods": [{"kind": "거소", "start": "2020-03-01", "end": "2027-07-31"}]}
    assert _row(E.guide(**ok, work_days_in_korea=10_000), "외국인근로자")["판정"] == "해당"
    assert _row(E.guide(**{**base, "daily_worker": True}, work_days_in_korea=10_000), "외국인근로자")["판정"] == "해당 없음"
    r = E.guide(**{**base, "work_end_date": None}, work_days_in_korea=10_000)
    assert _row(r, "외국인근로자")["판정"] == "확인 필요" and "foreign_worker_exempt" not in r["계산 다음 단계"]["인자"]
    r = E.guide("2027-03-01", LONG, None, True, family_of_foreign_worker_acquired_before_work=True)
    assert _row(r, "외국인근로자 가족")["판정"] == "해당" and r["계산 다음 단계"]["인자"]["foreign_worker_exempt"] is True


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


def test_overview_and_registration():
    r = E.guide()
    assert {"요건", "대상 주식등", "거주기간 셈법", "부칙별 적용 시점", "다음 단계"} <= set(r)
    tools = {t.name: t for t in asyncio.run(mcp.list_tools())}
    t = tools["exit_tax_requirements_guide"]
    assert "언제" in t.description and len(" ".join(t.description.split())) < 800
    assert set(t.input_schema["properties"]) - {"lang"} == {
        "departure_date", "residence_periods", "residence_years_in_10", "major_shareholder", "foreign_shares_value", "foreign_worker",
        "work_days_in_korea", "work_end_date", "daily_worker", "family_of_foreign_worker_acquired_before_work"}
