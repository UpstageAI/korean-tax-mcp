"""공개 검토서 예시를 저장한 뒤 계산표의 금액·단위와 근거 각주를 대조한다."""

from xml.etree import ElementTree as ET
from zipfile import ZipFile

import pytest

from korean_tax_mcp.server import build_tax_memo, tax_memo_guide


WORD = "{http://schemas.openxmlformats.org/wordprocessingml/2006/main}"


def example_memo(year, unit):
    memo = tax_memo_guide(lang="ko")["example"]
    memo["head"]["date"] = "2026. 1. 15.(예시)"
    memo["summary"][0].update(
        conclusion="지연 가산금의 합계는 납부일 확인 후 정한다.",
        basis="정액분에 지연 일수에 따른 금액을 더한다.[^a10][^a11]",
    )
    memo["summary"][1]["basis"] = "납부가 늦어질수록 일수분이 늘어난다.[^a11]"
    memo["short_answer"] = {
        "answer": "가산금이 발생한다.",
        "conditions": "납부일을 확인해야 일수분을 정할 수 있다.",
    }
    rate_issue = next(issue for issue in memo["analysis"] if issue["stage"] == "rate")
    rate_issue["application"] = "정액분은 계산할 수 있고 지연 일수는 확인 중이다."
    rate_issue["conclusion"] = "합계는 납부일 확인 후 정한다."
    memo["limitations"] = ["납부일 미확인으로 일수분과 합계를 확정할 수 없다."]

    calc = memo["calculation"]
    calc["currency"] = unit
    for row in calc["rows"]:
        if unit == "천원":
            won = int(row["amount"].replace(",", ""))
            assert won % 1000 == 0
            row["amount"] = f"{won // 1000:,}"
        if row["item"] == "정액분":
            row["basis"] = f"{year}년 정액분 명세 · 3%[^fixed]"
        elif row["item"] == "일수분":
            row["basis"] = f"미확인: {year}년 납부 기록 · 30일 가정[^days]"
    memo["footnotes"].extend([
        {"id": "fixed", "text": f"{year}년 예시 정액분 명세 — 내지 않은 세금의 3%."},
        {"id": "days", "text": f"{year}년 예시 납부 기록 — 납부일 대조 전."},
    ])
    return memo


def visible_text(element):
    return "".join(run.text or "" for run in element.iter(WORD + "t"))


def calculation_rows(document, unit):
    header = ["항목", "근거", f"금액 ({unit})"]
    for table in document.iter(WORD + "tbl"):
        first, *rows = table.findall("{*}tr")
        if [visible_text(cell) for cell in first.findall("{*}tc")] == header:
            cells = (row.findall("{*}tc") for row in rows)
            return {visible_text(item): (basis, visible_text(amount)) for item, basis, amount in cells}
    pytest.fail(f"계산표 머리를 찾을 수 없음: {header}")


@pytest.mark.parametrize("year", [2024, 2025])
@pytest.mark.parametrize(("unit", "fixed", "daily", "total"), [
    ("원", "300,000", "30,000", "330,000"),
    ("천원", "300", "30", "330"),
], ids=["won", "thousand-won"])
def test_saved_year_unit_and_pending_amounts(year, unit, fixed, daily, total, tmp_path, monkeypatch):
    monkeypatch.setenv("KOREAN_TAX_MCP_WORK_DIR", str(tmp_path))
    result = build_tax_memo(example_memo(year, unit), str(tmp_path), f"검토서-{year}-{unit}")
    assert result["ok"], result
    with ZipFile(result["path"]) as saved:
        document = ET.fromstring(saved.read("word/document.xml"))
        notes = ET.fromstring(saved.read("word/footnotes.xml"))

    # 단위는 표 머리에서, 근거·각주·금액은 그 표의 같은 행에서 읽는다.
    rows = calculation_rows(document, unit)
    footnotes = {note.attrib[WORD + "id"]: visible_text(note).strip() for note in notes}

    fixed_basis, fixed_amount = rows["정액분"]
    assert fixed_amount == fixed
    assert visible_text(fixed_basis) == f"{year}년 정액분 명세 · 3%"
    daily_basis, daily_amount = rows["일수분"]
    assert daily_amount == "—"
    assert f"미확인: {year}년 납부 기록 · 30일 가정" in visible_text(daily_basis)
    assert f"기존 계산값 ({unit}) {daily} · 금액 확정 보류" in visible_text(daily_basis)

    for basis, expected in [
        (fixed_basis, f"{year}년 예시 정액분 명세 — 내지 않은 세금의 3%."),
        (daily_basis, f"{year}년 예시 납부 기록 — 납부일 대조 전."),
    ]:
        reference, = basis.iter(WORD + "footnoteReference")
        assert footnotes[reference.attrib[WORD + "id"]] == expected

    total_basis, total_amount = rows["가산금 합계"]
    assert total_amount == "—"
    assert f"기존 계산값 ({unit}) {total} · 금액 확정 보류" in visible_text(total_basis)
    answer, = (visible_text(p) for p in document.findall("./{*}body/{*}p")
               if "가산금이 발생한다." in visible_text(p))
    assert "합계는 담당자 확인까지 확정을 보류" in answer


@pytest.mark.parametrize(("unit", "claim"), [
    ("원", "가산금 합계는 330,000원이다."),
    ("천원", "가산금 합계는 330천원이다."),
], ids=["won", "thousand-won"])
def test_pending_total_cannot_be_stated_as_final(unit, claim, tmp_path, monkeypatch):
    monkeypatch.setenv("KOREAN_TAX_MCP_WORK_DIR", str(tmp_path))
    memo = example_memo(2025, unit)
    memo["short_answer"]["answer"] = claim
    result = build_tax_memo(memo, str(tmp_path))
    assert not result["ok"] and not result["path"]
    assert any(error.startswith("[E04] short_answer.answer:") for error in result["errors"])
    assert not list(tmp_path.glob("*.docx"))
