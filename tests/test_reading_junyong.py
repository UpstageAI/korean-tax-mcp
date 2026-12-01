import json
from pathlib import Path

from korean_tax_mcp import law, reading, timeline


def test_delegation_does_not_infer_links_from_same_article_number(monkeypatch):
    saved = json.loads(
        (Path(__file__).parent / "fixtures/delegation_same_number.json").read_text()
    )
    monkeypatch.setattr(law, "_three_tier", lambda name: saved["공식표 행"])
    monkeypatch.setattr(law, "_versions", lambda name: [])
    monkeypatch.setattr(law, "article", lambda name, jo, date: saved["조문"][f"{name}|{jo}"])

    name = "부가가치세법 시행규칙"
    rows = law.tiers(name, "제10조", "20251231")
    assert [(row["법령"], row["조"]) for row in rows] == [(name, "제10조")]

    rows = law.tiers("부가가치세법 시행령", "제10조", "20251231")
    assert [(row["법령"], row["조"]) for row in rows] == [
        ("부가가치세법", "제6조"),
        ("부가가치세법 시행령", "제10조"),
    ]


def test_reading_keeps_repeated_proviso_at_each_location():
    notes, _ = reading.extract_reading_notes(
        "① 다만, 그러하지 아니하다.\n② 다만, 그러하지 아니하다."
    )
    assert [note["위치"] for note in notes] == ["제1항", "제2항"]


def test_research_compares_requested_article_instead_of_first_tier(monkeypatch):
    target = {"단계": "시행령", "법령": "부가가치세법 시행령", "조": "제10조",
              "본문": "임시사업장", "적용 시행일": "20250101"}
    upper = {"단계": "법률", "법령": "부가가치세법", "조": "제6조",
             "본문": "납세지", "적용 시행일": "20240101"}
    monkeypatch.setattr(law, "tiers", lambda *args: [upper, target])
    monkeypatch.setattr(law, "article", lambda *args: target)
    monkeypatch.setattr(timeline.ntis, "basic_rules", lambda *args: {})
    monkeypatch.setattr(timeline.ntis, "exec_standards", lambda *args: {})
    monkeypatch.setattr(timeline.ntis, "search", lambda *args: [{"일자": "20250301"}])

    result = timeline.research(target["법령"], target["조"], "2025")
    assert result["현행과 비교"]["조문 변경"].startswith("없음")
    assert result["해석·판례"][0]["기준일 조문과"] == "같은 시행본"


def test_reading_preserves_priority_and_reports_overflow():
    notes, more = reading.extract_reading_notes(
        "① 다른 규정을 준용한다.\n② 이 경우에는 준용하지 아니한다.\n"
        "③ 신고한 것으로 간주한다.\n④ 이 법에 따른다. 다만, 그러하지 아니하다."
    )
    assert [note["종류"] for note in notes] == ["단서", "준용", "준용"]
    assert more == 1
    notes, _ = reading.extract_reading_notes("① 신고한 것으로 간주한다.")
    assert notes[0]["종류"] == "간주"


def test_claims_flags_omitted_qualifiers_and_reversed_application():
    from korean_tax_mcp import claims

    text = ("대상 금액(지방세를 제외한다)(부가세를 포함한다)(신고분에 한정한다)을 지급한다. "
            "이 경우 제3조를 준용하지 아니한다. 지급일에 신고한 것으로 간주한다.")
    result = claims.compare("대상 금액을 지급한다.", [("제1조", "", "", text)])
    for quote in ("(지방세를 제외한다)", "(부가세를 포함한다)", "(신고분에 한정한다)",
                  "이 경우 제3조를 준용하지 아니한다.", "지급일에 신고한 것으로 간주한다."):
        assert quote in result["단서"]
    result = claims.compare("이 경우 제3조를 준용한다.", [("제1조", "", "", text)])
    assert result["판정"] == "모순"


def test_reading_notes_follow_final_body_limit(monkeypatch):
    from korean_tax_mcp import server

    monkeypatch.setattr(law, "article", lambda *args: {
        "본문": "제1조(대상)\n① 본문이다.\n② 다만, 예외는 뒤에 있다."
    })
    monkeypatch.setattr(law, "toc", lambda *args: {})
    monkeypatch.setattr(law, "links", lambda *args: {})
    truncate = server._truncate_text
    monkeypatch.setattr(server, "_truncate_text", lambda text: truncate(text, 18))

    result = server.law_article("부가가치세법", "제1조", as_of="20251231")
    assert "예외는 뒤에 있다" not in result["본문"]
    assert "읽기 주의" not in result


def test_exclusion_after_closed_parenthesis_uses_the_actual_clause():
    notes, _ = reading.extract_reading_notes("① 해당 금액(원화 기준)을 제외한다.")
    assert notes[0]["원문"] == "해당 금액(원화 기준)을 제외한다."
