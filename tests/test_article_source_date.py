"""기준일에 선택한 시행본의 위치와 실제로 인용할 수 있는 조문 범위."""

import json
from pathlib import Path
from urllib.parse import parse_qs, urlsplit

import pytest

from korean_tax_mcp import law, server


FIXTURES = Path(__file__).parent / "fixtures"


@pytest.fixture
def archives(monkeypatch):
    paragraphs = json.loads((FIXTURES / "local_tax_art7_law_articles.json").read_text(encoding="utf-8"))
    rows = []
    documents = {}
    for day, paragraph in (("20251231", "11_before"), ("20260101", "11")):
        saved = json.loads((FIXTURES / f"local_tax_art7_{day}_law_articles.json").read_text(encoding="utf-8"))
        row = {"법령명한글": "지방세법", **saved["연혁"]}
        rows.append(row)
        documents[row["법령일련번호"], row["시행일자"]] = {
            "기본정보": {"법령명_한글": "지방세법", **saved["연혁"]},
            "조문": {"조문단위": {
                "조문여부": "조문", "조문번호": "7", "조문내용": "제7조(납세의무자 등)",
                "항": [paragraphs[paragraph]],
            }},
            "부칙": saved["부칙"],
        }

    def fetch(mst, effective, jo):
        assert jo == "000700"
        return {"법령": documents[mst, effective]}

    monkeypatch.setattr(law, "_versions", lambda name: rows if name == "지방세법" else [])
    monkeypatch.setattr(law, "_jo", fetch)
    monkeypatch.setattr(law, "toc", lambda *args: {})
    monkeypatch.setattr(law, "links", lambda *args: {})
    return rows, documents, paragraphs


def test_dated_editions_keep_their_own_source_and_item_text(archives):
    rows, _, paragraphs = archives
    for as_of, expected_day, row, key in (
        ("2025-12-31", "2025년 12월 31일", rows[0], "11_before"),
        ("2026-01-02", "2026년 1월 2일", rows[1], "11"),
    ):
        result = server.law_article("지방세법", "제7조 제11항 제4호", as_of)
        assert result["적용 기준일"] == expected_day
        assert result["적용 시행일"] == row["시행일자"]
        url = urlsplit(result["원문 위치"])
        assert (url.scheme, url.netloc, url.path) == ("https", "www.law.go.kr", "/lsInfoP.do")
        assert parse_qs(url.query) == {"efYd": [row["시행일자"]], "lsiSeq": [row["법령일련번호"]]}
        assert result["확인 범위"] == "제7조 본문"
        assert result["반환 범위"] == result["요청 위치"] == "제11항 제4호"
        paragraph = paragraphs[key]
        item = paragraph["호"][0]
        quote = "\n".join([item["호내용"], *(part["목내용"] for part in item["목"])])
        assert result["본문"] == paragraph["항내용"].split(" <신설")[0] + "\n" + quote
        assert result["요청 호"] == quote


def test_missing_item_reports_only_the_paragraph_that_was_returned(archives):
    result = server.law_article("지방세법", "제7조 제11항 제9호", "20251231")
    assert result["확인 범위"] == "제7조 본문"
    assert result["요청 위치"] == "제11항 제9호"
    assert result["반환 범위"] == "제11항"
    assert "요청 호" not in result
    assert "제9호가 없음" in result["안내"]


@pytest.mark.parametrize("units", [
    [],
    {"조문여부": "전문", "조문번호": "7", "조문내용": "제1장 총칙"},
    {"조문여부": "조문", "조문번호": "7", "조문가지번호": "2", "조문내용": "제7조의2(다른 조문)"},
    {"조문여부": "조문", "조문번호": "7", "조문내용": "  "},
])
def test_missing_article_does_not_quote_other_units_or_addenda(archives, units):
    row = archives[0][0]
    payload = archives[1][row["법령일련번호"], row["시행일자"]]
    payload["조문"]["조문단위"] = units
    result = server.law_article("지방세법", "제7조", "20251231")
    assert result["본문"] == "조문 없음 — 조번호 확인"
    assert result["확인 범위"] == "시행본 목록 (조문 미확인)"
    assert parse_qs(urlsplit(result["원문 위치"]).query)["lsiSeq"] == [row["법령일련번호"]]


@pytest.mark.parametrize(("text", "scope"), [
    ("제7조(납세의무자 등)", "제7조 제목"),
    ("제7조 삭제", "제7조 삭제 표시"),
    ("조문 없음 — 조번호 확인", "시행본 목록 (조문 미확인)"),
])
def test_only_the_text_provided_is_confirmed(archives, text, scope):
    row = archives[0][0]
    payload = archives[1][row["법령일련번호"], row["시행일자"]]
    payload["조문"]["조문단위"] = {"조문여부": "조문", "조문번호": "7", "조문내용": text}
    result = law.article("지방세법", "제7조", "20251231")
    assert result["본문"] == text
    assert result["확인 범위"] == scope


def test_empty_service_response_preserves_only_the_edition_location(archives, monkeypatch):
    monkeypatch.setattr(law, "_jo", lambda *args: {})
    result = server.law_article("지방세법", "제7조", "20251231")
    assert result["확인 범위"] == "시행본 목록 (조문 미확인)"
    assert result["본문"] == "조문 없음 — 조번호 확인"
    assert result["원문 위치"].endswith("lsiSeq=" + archives[0][0]["법령일련번호"])


def test_unlabelled_older_response_keeps_text_without_certifying_the_article(archives):
    row = archives[0][0]
    payload = archives[1][row["법령일련번호"], row["시행일자"]]
    paragraph = archives[2]["11_before"]
    payload["조문"]["조문단위"] = {"항": paragraph}
    result = law.article("지방세법", "제7조", "20251231")
    assert paragraph["항내용"] in result["본문"]
    assert result["확인 범위"] == "시행본 목록 (조문 미확인)"


def test_wrong_edition_cannot_supply_a_quote(archives):
    rows, documents, _ = archives
    old, new = [(r["법령일련번호"], r["시행일자"]) for r in rows]
    documents[old] = documents[new]
    result = server.law_article("지방세법", "제7조", "20251231")
    assert result["확인 범위"] == "시행본 목록 (조문 미확인)"
    assert "시행본 정보" in result["error"]
    assert result["본문"] == "조문 없음 — 조번호 확인"
    citation = server.verify_citations("지방세법 제7조", as_of="20251231")["조문"][0]
    assert citation["결과"] == "법령명 미확인"
    assert citation["이유"] == result["error"]


def test_lookup_failure_has_no_verified_body(archives, monkeypatch):
    def unavailable(*args):
        raise TimeoutError("조회 시간 초과")

    monkeypatch.setattr(law, "_jo", unavailable)
    result = server.law_article("지방세법", "제7조", "20251231")
    assert result["error"]
    assert "원문 위치" not in result and "확인 범위" not in result
    assert "error" in law.article("지방세법", "제7조", "20000101")


def test_error_response_cannot_certify_attached_text(archives, monkeypatch):
    fetch = law._jo
    monkeypatch.setattr(law, "_jo", lambda *args: {"error": "응답 오류", **fetch(*args)})
    result = server.law_article("지방세법", "제7조", "20251231")
    assert result["error"] == "조문 미확인 — 법제처 조문 조회 오류"
    assert result["확인 범위"] == "시행본 목록 (조문 미확인)"
    assert result["본문"] == "조문 없음 — 조번호 확인"
