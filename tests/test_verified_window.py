"""확인 기준일 뒤의 기준일 — 법령 연혁에 새 시행본이 없을 때만 답한다."""
import asyncio
import json
from datetime import date

import pytest

from korean_tax_mcp import law, verified_window
from korean_tax_mcp.server import mcp

VERIFIED = date(2026, 12, 21)
ROWS = {
    "국세기본법": [{"시행일자": "20260811", "공포일자": "20260811"}, {"시행일자": "20261002", "공포일자": "20260922"}],
    "국세기본법 시행령": [{"시행일자": "20260701", "공포일자": "20260630"}],
    "지방세기본법": [{"시행일자": "20261002", "공포일자": "20260922"}],
}


@pytest.fixture
def history(monkeypatch):
    rows = {name: [dict(row) for row in editions] for name, editions in ROWS.items()}
    monkeypatch.setattr(law, "_versions", lambda name: rows.get(name, []))
    monkeypatch.setattr(law, "today", lambda: "20261224")
    return rows


def _tool(name, args):
    response = asyncio.run(mcp.call_tool(name, args))
    assert not response.is_error
    return json.loads(response.content[0].text)


def test_no_new_edition_extends_to_as_of(history):
    result = verified_window.recheck(("국세기본법", "국세기본법 시행령"), VERIFIED, date(2026, 12, 24))
    assert result["기준일 시행본"] == [
        {"법령": "국세기본법", "시행일": "2026-10-02"}, {"법령": "국세기본법 시행령", "시행일": "2026-07-01"},
    ]
    assert "2026-12-21" in result["내용"] and "2026-12-24" in result["내용"]


@pytest.mark.parametrize("row", [
    {"시행일자": "20261223", "공포일자": "20261201"},   # 확인 기준일 뒤 시행
    {"시행일자": "20261101", "공포일자": "20261222"},   # 확인 기준일 뒤 공포, 소급 시행
])
def test_new_edition_blocks(history, row):
    history["국세기본법"].append(row)
    assert verified_window.recheck(("국세기본법",), VERIFIED, date(2026, 12, 24)) is None


def test_scheduled_edition_after_as_of_does_not_block(history):
    history["국세기본법"].append({"시행일자": "20270101", "공포일자": "20261201"})
    assert verified_window.recheck(("국세기본법",), VERIFIED, date(2026, 12, 24))


@pytest.mark.parametrize("as_of", [date(2026, 12, 21), date(2026, 12, 25)])
def test_inside_window_or_future_is_not_rechecked(history, as_of):
    assert verified_window.recheck(("국세기본법",), VERIFIED, as_of) is None


def test_lookup_failure_or_missing_law_blocks(history, monkeypatch):
    assert verified_window.recheck(("없는법",), VERIFIED, date(2026, 12, 24)) is None

    def fail(name):
        raise law.NoKey("no key")

    monkeypatch.setattr(law, "_versions", fail)
    assert verified_window.recheck(("국세기본법",), VERIFIED, date(2026, 12, 24)) is None


def test_audit_answers_after_verified_date_when_history_is_unchanged(history):
    result = _tool("tax_audit_procedure_check", {
        "issues": ["중복조사"], "facts": {"prior_audits": []}, "as_of": "2026-12-24",
    })
    row, = result["판정"]
    assert row["판정"] == "요건 충족" and row["기준일 시행 원문 확인"]
    assert result["확인 기준일"] == "2026-12-21"
    assert result["연혁 재확인"]["확인한 날"] == "2026-12-24"
    assert "다시 조회" not in result


def test_audit_stays_blocked_when_a_new_edition_exists(history):
    history["국세기본법 시행령"].append({"시행일자": "20261223", "공포일자": "20261223"})
    result = _tool("tax_audit_procedure_check", {
        "issues": ["중복조사"], "facts": {"prior_audits": []}, "as_of": "2026-12-24",
    })
    assert result["판정"][0]["판정"] == "판단 불가" and "연혁 재확인" not in result


def test_national_appeal_answers_after_verified_date(history):
    result = _tool("tax_appeal_path", {
        "disposition": "고지", "as_of": "2026-12-24", "received_on": "2026-10-05", "extra_holidays": [],
    })
    assert "상태" not in result
    assert [row["상태"] for row in result["경로"]].count("기한 내") == 2
    assert result["연혁 재확인"]["기준일 시행본"] == [{"법령": "국세기본법", "시행일": "2026-10-02"}]
    blocked = _tool("tax_appeal_path", {
        "disposition": "고지", "as_of": "2026-12-25", "received_on": "2026-10-05", "extra_holidays": [],
    })
    assert blocked["상태"] == "판단 불가" and "연혁 재확인" not in blocked


def test_local_objection_answers_after_verified_date(history):
    args = {"disposition": "고지", "tax_system": "지방세", "local_jurisdiction": "서울특별시",
            "local_tax_item": "취득세", "received_on": "2026-10-03", "extra_holidays": [], "as_of": "2026-12-24"}
    result = _tool("tax_appeal_path", args)
    assert (result["상태"], result["접수처"], result["마지막 날"]) == ("기한 내", "서울특별시장", "2027-01-04")
    assert result["연혁 재확인"]["확인한 날"] == "2026-12-24"
    history["지방세기본법"].append({"시행일자": "20261222", "공포일자": "20261222"})
    assert _tool("tax_appeal_path", args)["상태"] == "미지원 시행본"
