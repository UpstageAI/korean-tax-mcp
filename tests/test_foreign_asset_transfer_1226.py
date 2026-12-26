"""foreign_asset_transfer_guide — 국외자산 양도소득 납세의무(소득세법 제118조의2, 2020.1.1. 이후 국외주식은 제118조제2항 준용)를 양도일로 판정."""
import pytest

from korean_tax_mcp.foreign_asset_transfer import _preliminary_due, guide
from datetime import date


def _row(r, item):
    return next(x for x in r["판정"] if x["항목"].startswith(item))


def test_ruling_case_returned_less_than_five_years_not_liable():
    # 국세청 사전-2024-법규재산-0409: 2020.2. 귀국, 2023.10.20. 해외상장 ETF 양도 — 5년 미만이라 납세의무 없음
    r = guide("2023-10-20", "국외주식", resident=True, residence_periods=[{"kind": "주소", "start": "2020-02-10"}])
    assert r["결론"].startswith("납세의무 없음")
    assert _row(r, "양도일까지 계속 5년")["판정"] == "미충족"
    assert "사전-2024-법규재산-0409" in _row(r, "양도일까지 계속 5년")["근거"]
    assert "계산 다음 단계" not in r


@pytest.mark.parametrize("transfer,verdict", [("2026-04-30", "충족"), ("2026-04-29", "미충족")])
def test_five_year_boundary_counts_start_day(transfer, verdict):
    r = guide(transfer, "토지·건물", resident=True, residence_start="2021-05-01")
    assert _row(r, "양도일까지 계속 5년")["판정"] == verdict
    assert r["거주기간 계산"]["5년이 되는 날"] == "2026-04-30"


def test_residence_counts_from_day_after_entry():
    r = guide("2026-04-30", "국외주식", resident=True, residence_periods=[{"kind": "거소", "start": "2021-04-30"}])
    assert r["거주기간 계산"]["이어진 첫날"] == "2021-05-01"
    assert _row(r, "양도일까지 계속 5년")["판정"] == "충족"
    r = guide("2026-04-30", "국외주식", resident=True, residence_periods=[{"kind": "주소", "start": "2021-04-30"}])
    assert r["거주기간 계산"]["이어진 첫날"] == "2021-04-30"


def test_gap_breaks_continuity_overlap_merges():
    gap = [{"kind": "주소", "start": "2010-01-01", "end": "2022-12-31"}, {"kind": "주소", "start": "2023-02-01"}]
    r = guide("2026-06-01", "토지·건물", resident=True, residence_periods=gap)
    assert r["거주기간 계산"]["이어진 첫날"] == "2023-02-01" and _row(r, "양도일까지 계속 5년")["판정"] == "미충족"
    joined = [{"kind": "주소", "start": "2010-01-01", "end": "2023-01-15"}, {"kind": "주소", "start": "2023-01-10"}]
    r = guide("2026-06-01", "토지·건물", resident=True, residence_periods=joined)
    assert r["거주기간 계산"]["이어진 첫날"] == "2010-01-01" and r["결론"].startswith("국외자산 양도소득 납세의무 있음")


def test_shares_switch_on_2020_01_01():
    old = guide("2019-12-31", "국외주식", resident=True, residence_start="2010-01-01")
    new = guide("2020-01-01", "국외주식", resident=True, residence_start="2010-01-01", sme=True)
    assert "구 소득세법 제118조의2제3호" in old["과세 방식"]["소득 구분"] and "10%" in old["과세 방식"]["세율"]
    assert "계산 다음 단계" not in old and any("계산하지 않음" in c for c in old["확인 필요"])
    assert "제94조제1항제3호다목" in new["과세 방식"]["소득 구분"] and "제103조제1항제2호" in new["과세 방식"]["기본공제"]
    nxt = new["계산 다음 단계"]
    assert nxt["도구"] == "계산 MCP stock_capital_gains_tax" and nxt["인자"] == {"transfer_date": "2020-01-01", "market": "국외", "sme": True}
    assert nxt["채울 인자"] == ["transfer_price", "acquisition_price"]
    assert new["과세 방식"]["예정신고"].startswith("없음") and old["과세 방식"]["예정신고"].startswith("없음")


@pytest.mark.parametrize("d,due", [(date(2025, 3, 15), date(2025, 5, 31)), (date(2025, 11, 30), date(2026, 1, 31)), (date(2025, 12, 1), date(2026, 2, 28)),
                                   (date(2027, 12, 31), date(2028, 2, 29))])
def test_preliminary_due_end_of_month_plus_two(d, due):
    assert _preliminary_due(d) == due


def test_real_estate_regime_and_notes():
    r = guide("2025-03-15", "토지·건물", resident=True, residence_start="2015-01-01", house=True, fx_loan=True, foreign_tax=True)
    m = r["과세 방식"]
    assert "제55조제1항" in m["세율"] and "공제하지 않음" in m["장기보유 특별공제"] and "2025-05-31" in m["예정신고"]
    assert "2026.5.1.~5.31." in m["확정신고"]
    items = {x["항목"]: x["판정"] for x in r["함께 볼 것"]}
    assert items["1세대1주택 비과세"] == "확인 필요" and items["외화차입금 환차익"] == "제외" and items["외국납부세액"] == "선택"
    assert "계산 다음 단계" not in r
    # 주택 표시는 토지·건물에만
    r = guide("2025-03-15", "국외주식", resident=True, residence_start="2015-01-01", house=True)
    assert "1세대1주택 비과세" not in {x["항목"] for x in r["함께 볼 것"]}


def test_nonresident_not_liable_and_routes_domestic_source_for_shares():
    r = guide("2026-05-01", "국외주식", resident=False, residence_start="2010-01-01")
    assert r["결론"].startswith("납세의무 없음") and "양도일 현재 거주자" in r["결론"]
    assert any("domestic_source_income_guide" in c for c in r["확인 필요"])
    assert "계산 다음 단계" not in r


def test_resident_but_periods_stop_before_transfer_is_check():
    r = guide("2026-05-01", "국외주식", resident=True, residence_periods=[{"kind": "주소", "start": "2010-01-01", "end": "2026-04-01"}])
    assert _row(r, "양도일까지 계속 5년")["판정"] == "확인 필요" and r["결론"].startswith("확인 필요")
    r = guide("2026-05-01", "국외주식", resident=None, residence_periods=[{"kind": "주소", "start": "2010-01-01", "end": "2026-04-01"}])
    assert _row(r, "양도일까지 계속 5년")["판정"] == "미충족"


def test_unknown_resident_still_hands_off_with_warning():
    r = guide("2020-01-02", "국외주식", residence_periods=[{"kind": "거소", "start": "2014-06-30"}])
    assert r["결론"].startswith("확인 필요") and "확인 필요를 채운 뒤" in r["계산 다음 단계"]["안내"]


def test_feb29_start():
    r = guide("2025-02-28", "토지·건물", resident=True, residence_start="2020-02-29")
    assert r["거주기간 계산"]["5년이 되는 날"] == "2025-02-28" and _row(r, "양도일까지 계속 5년")["판정"] == "충족"


def test_foreigner_note_does_not_decide():
    r = guide("2025-03-15", "토지·건물", resident=True, residence_start="2015-01-01", foreigner=True)
    assert any("제3조제1항 단서" in c for c in r["확인 필요"])
    assert r["결론"].startswith("국외자산 양도소득 납세의무 있음")


@pytest.mark.parametrize("kw", [dict(transfer_date="2015-12-31", asset_kind="토지·건물"), dict(transfer_date="2028-01-01", asset_kind="토지·건물"),
                                dict(transfer_date="2025-01-01", asset_kind="주식"), dict(transfer_date="2025-01-01", asset_kind="국외주식", residence_start="2025-02-01"),
                                dict(transfer_date="2025-01-01", asset_kind="국외주식", transfer_price=-1),
                                dict(transfer_date="2025-01-01", asset_kind="국외주식", residence_periods=[{"kind": "주소", "start": "2024-01-02", "end": "2024-01-01"}]),
                                dict(transfer_date="2025-01-01", asset_kind="국외주식", residence_periods=[{"kind": "체류", "start": "2024-01-01"}])])
def test_input_errors(kw):
    assert guide(**kw)["error"] == "입력 확인 필요"


def test_overview():
    r = guide()
    assert len(r["과세 방식"]) == 3 and r["자산 종류"] == ["토지·건물", "부동산에 관한 권리", "기타자산", "국외주식"]
    assert "확인 시행본" in r and "부칙별 적용 시점" in r


def test_address_then_residence_is_continuous():
    p = [{"kind": "주소", "start": "2019-01-01", "end": "2020-06-30"}, {"kind": "거소", "start": "2020-06-30"}]
    r = guide("2024-12-31", "토지·건물", resident=True, residence_periods=p)
    assert r["거주기간 계산"]["이어진 첫날"] == "2019-01-01" and _row(r, "양도일까지 계속 5년")["판정"] == "충족"
    p = [{"kind": "주소", "start": "2019-01-01", "end": "2020-06-29"}, {"kind": "거소", "start": "2020-06-30"}]
    r = guide("2024-12-31", "토지·건물", resident=True, residence_periods=p)
    assert r["거주기간 계산"]["이어진 첫날"] == "2020-07-01"


@pytest.mark.parametrize("d", ["2016-01-01", "2027-12-31"])
def test_range_ends_accepted(d):
    r = guide(d, "국외주식", resident=True, residence_start="2005-01-01")
    assert "error" not in r and r["결론"].endswith("(입력 사실 기준)")


def test_ruling_is_cited_as_one_case_not_reason():
    r = guide("2026-05-01", "국외주식", resident=True, residence_start="2010-01-01")
    b = _row(r, "양도일까지 계속 5년")["근거"]
    assert "2023.10.20. 양도한 해외상장 ETF" in b and any("국세청 사전답변 한 건" in x for x in r["한계"])
