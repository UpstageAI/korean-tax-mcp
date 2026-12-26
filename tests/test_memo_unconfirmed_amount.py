"""합성 검토서를 공개 도구로 생성하고 저장된 계산표의 근거·금액 칸을 확인한다."""
import asyncio
import json
import zipfile
from xml.etree import ElementTree as ET

import pytest

from korean_tax_mcp.server import mcp


def call_tool(name, **arguments):
    response = asyncio.run(mcp.call_tool(name, arguments))
    return json.loads(response.content[0].text)


def credit_memo(lang):
    ko = lang == "ko"
    source = "예시세법 제8조" if ko else "Example Tax Act (예시세법), Art. 8"
    condition = "공제 요건을 접수증과 대조한다." if ko else "Check eligibility for the credit against the filing receipt."
    basis = "예시 조문에 따른다.[^credit]" if ko else "The example provision applies.[^credit]"
    conclusions = (["계산 내역은 표에 제시한다.", "공제는 신청 여부에 따라 달라진다.", "확인에는 접수증이 필요하다."]
                   if ko else ["See the calculation table.", "The credit depends on the application.", "Verification requires a receipt."])
    return {
        "lang": lang,
        "head": {"re": "공제 검토" if ko else "Credit review", "date": "2025-12-31",
                 "prepared_by": "검토팀" if ko else "Review team", "scope": "2025년 합성 사례" if ko else "Synthetic case for 2025"},
        "summary": [{"conclusion": line, "basis": basis} for line in conclusions],
        "question": "신청 공제를 적용할 수 있는가?" if ko else "Can the filing credit be applied?",
        "short_answer": {"answer": conclusions[1], "conditions": condition},
        "facts": ["2025년 신청 건이다." if ko else "The application relates to 2025."],
        "analysis": [{"stage": stage, "heading": line, "rule": basis, "application": condition, "conclusion": line}
                     for stage, line in zip(("taxability", "rate", "procedure"), conclusions)],
        "calculation": {"currency": "원" if ko else "KRW", "rows": [
            {"item": "공제 전 세액" if ko else "Tax before credit", "basis": source, "amount": "46,800", "role": "component"},
            {"item": "신청 공제" if ko else "Filing credit", "basis": ("미확인: " if ko else "Unconfirmed: ") + condition,
             "amount": "-2,300", "role": "component"},
            {"item": "납부액" if ko else "Tax payable", "basis": source, "amount": "44,500", "role": "total"},
        ]},
        "risks": [{"id": "credit", "priority": "높음" if ko else "HIGH", "point": conclusions[1], "check": condition}],
        "next_steps": [condition], "limitations": [condition], "footnotes": [{"id": "credit", "text": source}],
        "prepared_how": "형식 점검용 합성 자료이다." if ko else "Prepared from synthetic records.",
    }


def build(memo, tmp_path, monkeypatch, **args):
    monkeypatch.setenv("KOREAN_TAX_MCP_WORK_DIR", str(tmp_path))
    return call_tool("build_tax_memo", structure=memo, output_dir=str(tmp_path), **args)


def tables(path):
    with zipfile.ZipFile(path) as doc:
        root = ET.fromstring(doc.read("word/document.xml"))
    return [[["".join(t.text or "" for t in cell.findall(".//{*}t")) for cell in row.findall("{*}tc")]
             for row in table.findall("{*}tr")] for table in root.findall(".//{*}tbl")]


def mixed_amount_memo(lang):
    memo = credit_memo(lang)
    ko = lang == "ko"
    memo["calculation"]["rows"].extend([
        {"item": "추가 공제" if ko else "Additional credit", "basis": "미지원" if ko else "Unsupported",
         "amount": 0, "role": "info"},
        {"item": "기납부액" if ko else "Tax prepaid", "basis": "검토자 확정" if ko else "Confirmed by reviewer",
         "amount": 0, "role": "info"},
        {"item": "이월 금액" if ko else "Carryforward", "basis": "미지원" if ko else "Unsupported", "role": "info"},
        ["환급 신청액" if ko else "Refund requested", "—", None],
    ])
    return memo


@pytest.mark.parametrize("lang", ["ko", "en"])
def test_hold_reaches_saved_amount_cells(lang, tmp_path, monkeypatch):
    memo = mixed_amount_memo(lang)
    rows = memo["calculation"]["rows"]
    ko = lang == "ko"
    result = build(memo if ko else json.dumps(memo), tmp_path, monkeypatch, filename=f"credit-{lang}")
    assert result["ok"], result
    saved = tables(result["path"])
    assert any("2025" in cell for row in saved[0] for cell in row)
    table = next(t for t in saved if t[0][-1] == ("금액 (원)" if ko else "Amount (KRW)"))
    assert table[1] == [rows[0]["item"], rows[0]["basis"], "46,800"]
    prior = "기존 계산값" if ko else "Prior calculation"
    for row, value in zip(table[2:5], ("-2,300", "44,500", "0")):
        assert row[2] == "—"
        assert prior in row[1] and value in row[1]
        assert ("확정 보류" if ko else "pending") in row[1]
        assert ("계산 담당자" if ko else "reviewer") in row[1]
    assert rows[1]["basis"] in table[2][1] and rows[2]["basis"] in table[3][1]
    assert table[5] == [rows[4]["item"], rows[4]["basis"], "0"]
    assert table[6][2] == "—" and prior not in table[6][1]
    assert table[7] == [rows[6][0], "—", "—"]


@pytest.mark.parametrize("lang", ["ko", "en"])
def test_reviewed_and_scenario_amounts_are_independent(lang, tmp_path, monkeypatch):
    memo = credit_memo(lang)
    calc = memo["calculation"]
    calc["scenarios"] = [{"title": "B", "rows": [dict(r) for r in calc["rows"]]}]
    calc["rows"][1]["basis"] = "검토자 확정" if lang == "ko" else "Confirmed by reviewer"
    result = build(memo, tmp_path, monkeypatch)
    assert result["ok"], result
    main, scenario = [t for t in tables(result["path"]) if t[0][-1].endswith((" (원)", " (KRW)"))]
    assert [r[-1] for r in main[1:]] == ["46,800", "-2,300", "44,500"]
    assert [r[-1] for r in scenario[1:]] == ["46,800", "—", "—"]


@pytest.mark.parametrize("lang", ["ko", "en"])
def test_conflicting_conclusion_requires_correction(lang, tmp_path, monkeypatch):
    memo = credit_memo(lang)
    memo["short_answer"]["answer"] = "44,500원을 납부해야 한다." if lang == "ko" else "KRW 44,500 is due."
    for check_only in (True, False):
        result = build(memo, tmp_path, monkeypatch, check_only=check_only)
        assert not result["path"] and not result["ok"]
        assert any("short_answer.answer" in e for e in result["errors"])
    assert not list(tmp_path.glob("*.docx"))


@pytest.mark.parametrize(("lang", "field", "status"), [
    ("ko", "conditions", "공제 조건 미확인"), ("en", "note", "Unsupported: check the filing receipt."),
])
def test_hold_on_main_total_leaves_reviewed_rows_alone(lang, field, status, tmp_path, monkeypatch):
    memo = credit_memo(lang)
    calc = memo["calculation"]
    calc["rows"][1]["basis"] = "검토자 확정" if lang == "ko" else "Confirmed by reviewer"
    calc["scenarios"] = [{"title": "B", "rows": [dict(r) for r in calc["rows"]]}]
    calc["rows"][:0] = [
        {"item": "Deposit", "basis": "Receipt", "amount": 0, "role": "component"},
        {"item": "Deposit total", "basis": "Receipt", "amount": 0, "role": "total"},
    ]
    if field == "conditions":
        memo["short_answer"][field] = status
    else:
        calc[field] = status
    result = build(memo, tmp_path, monkeypatch)
    assert result["ok"], result
    main, scenario = [t for t in tables(result["path"]) if t[0][-1].endswith((" (원)", " (KRW)"))]
    assert [r[-1] for r in main[1:]] == ["0", "0", "46,800", "-2,300", "—"]
    assert [r[-1] for r in scenario[1:]] == ["46,800", "-2,300", "44,500"]
    with zipfile.ZipFile(result["path"]) as doc:
        body = ET.fromstring(doc.read("word/document.xml"))
    answer = next("".join(p.itertext()) for p in body.findall(".//{*}body/{*}p")
                  if memo["short_answer"]["answer"] in "".join(p.itertext()) and memo["short_answer"]["conditions"] in "".join(p.itertext()))
    assert ("확정을 보류" if lang == "ko" else "pending reviewer confirmation") in answer


def test_missing_credit_is_not_used_as_zero(tmp_path, monkeypatch):
    memo = credit_memo("ko")
    rows = memo["calculation"]["rows"]
    rows[1].pop("amount")
    rows[2]["amount"] = None
    result = build(memo, tmp_path, monkeypatch)
    assert result["ok"], result
    table = next(t for t in tables(result["path"]) if t[0][-1] == "금액 (원)")
    for row in table[2:4]:
        assert row[-1] == "—" and "기존 계산값" not in row[1]
        assert "금액 확정 보류" in row[1]

    answer = memo["short_answer"]["answer"]
    memo["short_answer"]["answer"] = "납부액은 0원이다."
    conflict = build(memo, tmp_path, monkeypatch, check_only=True)
    assert any("short_answer.answer" in e for e in conflict["errors"])
    memo["short_answer"]["answer"] = answer
    rows[1]["amount"] = "-2,300"
    rows[2]["amount"] = "46,800"
    result = build(memo, tmp_path, monkeypatch, check_only=True)
    assert any(w.startswith("[M15]") for w in result["warnings"])


def test_labelled_prior_amount_and_separately_confirmed_zero(tmp_path, monkeypatch):
    memo = credit_memo("ko")
    memo["short_answer"]["answer"] = "기존 계산값 44,500원은 접수증을 확인한 뒤 다시 계산한다."
    memo["calculation"]["rows"].extend([
        {"item": "추가 공제", "basis": "미지원", "amount": 0, "role": "info"},
        {"item": "기납부액", "basis": "검토자 확정", "amount": 0, "role": "info"},
    ])
    memo["summary"][0]["conclusion"] = "기납부액은 0원이다."
    result = build(memo, tmp_path, monkeypatch)
    assert result["ok"], result
    memo["summary"][0]["conclusion"] = "기납부액은 0원이며 추가 공제는 0원이다."
    conflict = build(memo, tmp_path, monkeypatch)
    assert not conflict["path"] and any("summary[0].conclusion" in e for e in conflict["errors"])


@pytest.mark.parametrize("lang", ["ko", "en"])
def test_held_total_in_result_table_headings(lang, tmp_path, monkeypatch):
    memo = credit_memo(lang)
    ko = lang == "ko"
    claim = "최종 납부액 44,500원" if ko else "Final amount due: KRW 44,500"
    table = {"title": claim, "columns": ["항목" if ko else "Item", claim],
             "rows": [["신청" if ko else "Application", "접수" if ko else "Filed"]]}
    memo["key_figures"] = table
    memo["analysis"][0]["table"] = table
    memo["decision_table"] = table

    for check_only in (True, False):
        result = build(memo, tmp_path, monkeypatch, check_only=check_only)
        assert not result["ok"] and not result["path"]
        for section in ("key_figures", "analysis[0].table", "decision_table"):
            for field in ("title", "columns[1]"):
                assert any(f"[E04] {section}.{field}:" in error for error in result["errors"])
    assert not list(tmp_path.glob("*.docx"))

    memo["calculation"]["rows"][1]["basis"] = "접수증 확인" if ko else "Receipt verified"
    reviewed = build(memo, tmp_path, monkeypatch)
    assert reviewed["ok"], reviewed
    assert table["columns"] in [saved[0] for saved in tables(reviewed["path"])]


def test_result_table_heading_allows_year_and_labelled_prior_amount(tmp_path, monkeypatch):
    memo = credit_memo("ko")
    memo["calculation"]["rows"].append({"item": "이월액", "basis": "미확인", "amount": 2025, "role": "info"})
    memo["key_figures"] = {"title": "기존 계산값 44,500원", "columns": ["연도", "2025"],
                           "rows": [["처리", "확인 대기"]]}
    result = build(memo, tmp_path, monkeypatch)
    assert result["ok"], result
    assert ["연도", "2025"] in [saved[0] for saved in tables(result["path"])]
