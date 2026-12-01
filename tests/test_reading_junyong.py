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
    notes = reading.extract_reading_notes(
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


def test_reading_groups_all_locations_in_order():
    notes = reading.extract_reading_notes(
        "① 다른 규정을 준용한다.\n② 이 경우에는 준용하지 아니한다.\n"
        "③ 신고한 것으로 간주한다.\n④ 이 법에 따른다. 다만, 그러하지 아니하다."
    )
    assert [note["종류"] for note in notes] == ["준용", "준용", "간주", "단서"]


def test_reading_ignores_definition_but_keeps_nested_conditions():
    notes = reading.extract_reading_notes(
        '① 지급액(세액(지방세를 포함한다)을 제외하되 공제액은 포함한다)'
        '(이하 "간주하는 금액"이라 한다)은 지급한 것으로 보아 계산한다.'
    )
    assert [note["종류"] for note in notes] == ["제외·포함", "포함", "의제"]
    assert all("간주" not in note["종류"] for note in notes)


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


def test_reading_notes_cover_omitted_body(monkeypatch):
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
    assert result["읽기 주의 위치별 건수"] == {"제2항": 1}


def test_exclusion_after_closed_parenthesis_uses_the_actual_clause():
    notes = reading.extract_reading_notes("① 해당 금액(원화 기준)을 제외한다.")
    assert notes[0]["원문"] == "해당 금액(원화 기준)을 제외한다."


def test_long_reading_notes_keep_late_locations_and_followup():
    body = "\n".join(f"{i}. 다만, {'예외 대상 ' * 20}{i}번이다." for i in range(1, 71))
    result = reading.attach_reading_notes({}, body)
    assert result["읽기 주의 전체 건수"] == 70
    assert result["읽기 주의 위치별 건수"]["제70호"] == 1
    assert len(result["읽기 주의"]) < 70
    assert "paragraph" in result["읽기 주의 다시 조회"]


def test_addenda_retains_heading_for_filtered_conditions(monkeypatch):
    units = [{"head": "부칙", "date": "20251231", "lines": [
        "제3조(적용례)", "① 2026년부터 시행한다.",
        "② 제14조의 개정규정은 시행 후 신고하는 분부터 적용한다.",
    ]}]
    monkeypatch.setattr(law, "_fetch_law_articles_with_addenda", lambda *args: ([], units))
    result = law.addenda("국세기본법", "제14조")["부칙"][0]
    assert result["읽기 주의 위치별 건수"] == {"제3조 제2항": 1}


def test_law_article_attaches_reading_notes_to_original_text_paths(monkeypatch):
    from korean_tax_mcp import server

    body = "제1조(대상) ① 대상이다. 다만, 예외가 있다."
    row = {"단계": "법률", "법령": "부가가치세법", "조": "제1조", "본문": body}
    monkeypatch.setattr(law, "article", lambda *args: row.copy())
    monkeypatch.setattr(law, "article_en", lambda *args: {"본문": "Article 1"})
    monkeypatch.setattr(law, "tiers", lambda *args, **kwargs: [row])
    monkeypatch.setattr(law, "toc", lambda *args: {})
    monkeypatch.setattr(law, "links", lambda *args: {})
    args = ("부가가치세법", "제1조")
    kwargs = {"as_of": "20251231"}

    original = server.law_article(*args, **kwargs, lang="en")["original_korean"]
    assert original["reading_notes"][0]["original_text"] == "다만, 예외가 있다."
    delegation = server.law_article(*args, **kwargs, with_delegation=True)["위임체계"][0]
    assert delegation["읽기 주의"][0]["위치"] == "제1항"

    monkeypatch.setattr(timeline, "research", lambda *args: {"그 해 조문(3단)": [row]})
    research = server.research_issue(*args, period="2025")["그 해 조문(3단)"][0]
    assert research["읽기 주의 전체 건수"] == 1
    assert "읽기 주의" not in row

    monkeypatch.setattr(law, "article", lambda *args: {"error": "찾지 못했거나"})
    monkeypatch.setattr(server.admrul, "article", lambda *args, **kwargs: {"본문": body})
    rule = server.law_article(*args, **kwargs)
    assert rule["읽기 주의 위치별 건수"] == {"제1항": 1}
