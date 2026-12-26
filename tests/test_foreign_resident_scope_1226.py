"""foreign_resident_scope_guide — 외국인 거주자 과세 범위(소득세법 제3조제1항 단서)와 해외 자산 신고 면제를 과세기간으로 판정."""
import pytest

from korean_tax_mcp.foreign_resident_scope import guide


def _row(r, item):
    return next(x for x in r["판정"] if x["항목"].startswith(item))


def _note(r, item):
    return next(x for x in r["함께 볼 것"] if x["항목"].startswith(item))


def test_short_term_foreigner_2025():
    r = guide(2025, True, True, [{"kind": "거소", "start": "2022-03-01"}])
    assert r["결론"].startswith("외국인 단기 거주자") and "국내로 송금된 것만" in r["과세 범위"]
    assert r["거주기간 계산"]["창"] == "2015-12-31~2025-12-31" and r["거주기간 계산"]["합계 일수"] == 1401
    assert _note(r, "해외금융계좌")["판정"] == "면제" and "제54조제1호가목" in _note(r, "해외금융계좌")["근거"]
    assert _note(r, "해외현지법인·해외부동산·해외신탁")["판정"] == "의무자 아님"
    nxt = r["계산 다음 단계"]
    assert nxt["도구"] == "계산 MCP overseas_account_reporting"
    assert nxt["인자"] == {"year": 2025, "holder": "거주자", "foreigner_resident_years_in_korea_last10": 3}


@pytest.mark.parametrize("start,verdict,years", [("2021-01-01", "해당", 5), ("2020-12-31", "해당 없음", 6), ("2021-01-02", "해당", 5)])
def test_five_year_boundary_continuous(start, verdict, years):
    # 2021-01-01~2025-12-31은 1,826일로 정확히 5년(이하), 하루 더 있으면 초과
    r = guide(2025, True, True, [{"kind": "주소", "start": start}])
    assert _row(r, "10년 중")["판정"] == verdict
    assert r["계산 다음 단계"]["인자"]["foreigner_resident_years_in_korea_last10"] == years
    assert (years <= 5) == (verdict == "해당")


def test_scattered_sum_on_the_edge_is_check():
    p = [{"kind": "주소", "start": "2016-01-01", "end": "2018-12-31"}, {"kind": "주소", "start": "2021-01-01", "end": "2022-12-31"}]
    r = guide(2025, True, True, p)
    assert r["거주기간 계산"]["합계 일수"] == 1826 and _row(r, "10년 중")["판정"] == "확인 필요"
    assert "계산 다음 단계" not in r and r["결론"].startswith("확인 필요")


def test_window_drops_days_before_ten_years():
    r = guide(2025, True, True, [{"kind": "주소", "start": "2010-01-01", "end": "2016-01-10"}, {"kind": "거소", "start": "2024-06-30"}])
    rows = r["거주기간 계산"]["구간별 일수"]
    assert rows[0]["센 구간"] == "2015-12-31~2016-01-10" and rows[1]["센 구간"] == "2024-07-01~2025-12-31"


def test_departure_year_ends_on_departure():
    r = guide(2024, True, True, [{"kind": "주소", "start": "2020-03-01", "end": "2024-08-31"}], departure_date="2024-08-31")
    assert r["과세기간"] == "2024.1.1.~2024-08-31" and r["거주기간 계산"]["창"] == "2014-08-31~2024-08-31"
    assert guide(2024, True, True, departure_date="2025-01-10")["error"] == "입력 확인 필요"


@pytest.mark.parametrize("year,verdict", [(2023, "확인 필요"), (2021, "확인 필요"), (2019, "확인 필요"), (2024, "면제")])
def test_account_exemption_by_year(year, verdict):
    r = guide(year, True, True, residence_years_in_10=2)
    assert _note(r, "해외금융계좌")["판정"] == verdict
    assert ("계산 다음 단계" in r) == (year >= 2024)


def test_pre_2021_overseas_investment_is_check():
    r = guide(2020, True, True, residence_years_in_10=2)
    assert _note(r, "해외현지법인·해외부동산 자료 제출")["판정"] == "확인 필요"
    r = guide(2022, True, True, residence_years_in_10=2)
    n = _note(r, "해외현지법인·해외부동산 자료 제출")
    assert n["판정"] == "의무자 아님" and "2021.1.1. 시행본" in n["근거"]


def test_long_term_foreigner_not_exempt():
    r = guide(2026, True, True, residence_years_in_10=7.5)
    assert r["결론"].startswith("외국인 거주자(10년 중 5년 초과)") and _note(r, "해외금융계좌")["판정"] == "해당 없음"
    assert r["계산 다음 단계"]["인자"]["foreigner_resident_years_in_korea_last10"] == 8


def test_national_and_nonresident():
    assert guide(2025, False, True, residence_years_in_10=2)["결론"].startswith("거주자(국민)")
    assert guide(2025, False, None, residence_years_in_10=2)["결론"].startswith("확인 필요")
    r = guide(2025, True, False, residence_years_in_10=2)
    assert r["결론"].startswith("비거주자") and "계산 다음 단계" not in r
    assert not any(x["항목"].startswith("해외금융계좌") for x in r["함께 볼 것"])


def test_unknowns_are_checks():
    r = guide(2025)
    assert r["결론"].startswith("확인 필요") and len(r["확인 필요"]) == 3


@pytest.mark.parametrize("kw", [dict(tax_year=2015), dict(tax_year=2028), dict(tax_year=2025, residence_years_in_10=11),
                                dict(tax_year=2025, residence_periods=[{"kind": "체류", "start": "2024-01-01"}]),
                                dict(tax_year=2025, residence_periods=[{"kind": "주소", "start": "2024-01-02", "end": "2024-01-01"}])])
def test_input_errors(kw):
    assert guide(**kw)["error"] == "입력 확인 필요"


def test_overview():
    r = guide()
    assert "요건" in r and "함께 바뀌는 것" in r and "확인 시행본" in r


def test_entry_day_not_counted_and_leap_departure():
    r = guide(2024, True, True, [{"kind": "거소", "start": "2024-02-28", "end": "2024-02-29"}], departure_date="2024-02-29")
    assert r["거주기간 계산"]["합계 일수"] == 1 and r["거주기간 계산"]["창"] == "2014-02-28~2024-02-29"


@pytest.mark.parametrize("year,verdict", [(2023, "확인 필요"), (2024, "면제"), (2025, "면제")])
def test_account_exemption_with_periods(year, verdict):
    r = guide(year, True, True, [{"kind": "주소", "start": f"{year - 2}-01-01"}])
    assert _note(r, "해외금융계좌")["판정"] == verdict
    if year == 2025:
        assert _note(r, "해외현지법인·해외부동산·해외신탁")["판정"] == "의무자 아님"
    if year == 2024:
        assert "추정" in _note(r, "해외현지법인·해외부동산")["근거"]


def test_direct_years_just_over_five():
    r = guide(2025, True, True, residence_years_in_10=5.01)
    assert _row(r, "10년 중")["판정"] == "해당 없음" and r["계산 다음 단계"]["인자"]["foreigner_resident_years_in_korea_last10"] == 6
