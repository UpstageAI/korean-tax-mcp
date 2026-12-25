"""1세대 1주택 안내 — 2017.8.3.~11.9. 조정대상지역 표, 수용·출국 한정, 상속개시 당시 보유한 입주권·분양권."""
from korean_tax_mcp import one_house_exemption as H


def _row(r, name):
    return [x for x in r["판정"] if x["항목"] == name][0]


def test_2017_table_period():
    r = H.guide(transfer_date="2026-12-01", acquisition_date="2017-09-01")
    row = _row(r, "거주기간 2년")
    assert row["판정"] == "확인 필요" and "서울특별시 전 지역" in row["사유"] and "제2항" in row["근거"]
    row = _row(H.guide(transfer_date="2026-12-01", acquisition_date="2017-11-09"), "거주기간 2년")
    assert "서울특별시 전 지역" in row["사유"]
    row = _row(H.guide(transfer_date="2026-12-01", acquisition_date="2017-11-10"), "거주기간 2년")
    assert "서울특별시 전 지역" not in row["사유"] and "제2항" not in row["근거"]


def test_expropriation_and_emigration_limits():
    req = [x for x in H.guide(transfer_date="2026-12-01")["요건"] if x["요건"] == "보유·거주기간 예외"][0]["내용"]
    assert "사업인정 고시일 전에 취득" in req and "5년 이내" in req and "출국일 현재 1주택" in req


def test_inherited_right_new_house_is_asked():
    r = H.guide(transfer_date="2026-12-01", acquisition_date="2024-05-01", special="상속주택", special_date="2023-01-01")
    row = _row(r, "상속주택 특례")
    assert row["판정"] == "확인 필요" and "분양권" in row["사유"]
    r = H.guide(transfer_date="2026-12-01", acquisition_date="2020-05-01", special="상속주택", special_date="2023-01-01")
    assert _row(r, "상속주택 특례")["판정"] == "충족"
