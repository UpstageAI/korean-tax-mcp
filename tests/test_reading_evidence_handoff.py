"""조문 조회 대역이 반환한 시행본 근거가 같은 원문에만 붙는지 확인한다."""

import pytest

from korean_tax_mcp import law, server


ACT = "예시법"
ACT_URL = "https://www.law.go.kr/lsInfoP.do?efYd=20240101&lsiSeq=101"
DECREE_URL = "https://www.law.go.kr/lsInfoP.do?efYd=20240601&lsiSeq=202"
UNCONFIRMED = "시행본 목록 (조문 미확인)"
MISSING_BODY = "조문 없음 — 조번호 확인"
ERROR = "조문 미확인 — 법제처 조문 조회 오류"


@pytest.fixture(autouse=True)
def offline(monkeypatch):
    monkeypatch.setattr(law, "toc", lambda *args: {})
    monkeypatch.setattr(law, "links", lambda *args: {})
    monkeypatch.setattr(server.solar, "available", lambda: False)


@pytest.mark.parametrize(("body", "evidence"), [
    ("제1조(대상) ① 예시 본문이다.", {}),
    (MISSING_BODY, {"원문 위치": ACT_URL}),
    (MISSING_BODY, {"확인 범위": UNCONFIRMED}),
    ("제1조(대상) ① 예시 본문이다.", {"원문 위치": ACT_URL, "확인 범위": "제1조 본문"}),
    ("제1조(대상)", {"원문 위치": ACT_URL, "확인 범위": "제1조 제목"}),
    ("제1조 삭제", {"원문 위치": ACT_URL, "확인 범위": "제1조 삭제 표시"}),
    (MISSING_BODY, {"원문 위치": ACT_URL, "확인 범위": UNCONFIRMED}),
])
def test_english_original_keeps_only_its_own_evidence(monkeypatch, body, evidence):
    def korean_article(name, article, as_of):
        assert (name, article, as_of) == (ACT, "제1조", "20241231")
        return {"적용 시행일": "20240101", "본문": body,
                "링크": "https://www.law.go.kr/법령/예시법/제1조", **evidence}

    monkeypatch.setattr(law, "article", korean_article)
    monkeypatch.setattr(law, "article_en", lambda *args: {"적용 시행일": "20230101", "본문": "Article 1"})
    result = server.law_article(ACT, "제1조", as_of="2024-12-31", lang="en")

    assert result["as_of_date"] == "2024년 12월 31일"
    assert result["effective_date"] == "20230101"
    assert result["text"] == "Article 1"
    expected = {"effective_date": "20240101", "text": body}
    if "원문 위치" in evidence:
        expected["source_location"] = ACT_URL
    if "확인 범위" in evidence:
        expected["verification_scope"] = evidence["확인 범위"]
    assert result["original_korean"] == expected
    assert not {"원문 위치", "확인 범위", "source_location", "verification_scope"}.intersection(result)


def test_original_evidence_survives_missing_translation(monkeypatch):
    monkeypatch.setattr(law, "article_en", lambda *args: {"error": "Translation unavailable"})
    monkeypatch.setattr(law, "article", lambda *args: {
        "error": ERROR, "본문": MISSING_BODY, "적용 시행일": "20240101",
        "원문 위치": ACT_URL, "확인 범위": UNCONFIRMED,
    })
    result = server.law_article(ACT, "제1조", as_of="20241231", lang="en")
    assert result["error"] == "Translation unavailable"
    assert result["original_korean"] == {
        "error": ERROR, "source_location": ACT_URL, "verification_scope": UNCONFIRMED,
    }


def test_delegation_keeps_evidence_with_each_original(monkeypatch):
    act = {"단계": "법률", "법령": ACT, "조": "제1조", "적용 시행일": "20240101",
           "본문": "제1조(대상) 예시 본문이다.", "원문 위치": ACT_URL, "확인 범위": "제1조 본문"}
    decree = {"단계": "시행령", "법령": ACT + " 시행령", "조": "제2조", "적용 시행일": "20240601",
              "본문": MISSING_BODY, "원문 위치": DECREE_URL, "확인 범위": UNCONFIRMED, "error": ERROR}
    rule = {"단계": "시행규칙", "법령": ACT + " 시행규칙", "조": "제3조", "적용 시행일": "20240301",
            "본문": "제3조(대상) 예시 본문이다."}

    def tiers(name, article, as_of, notes):
        assert (name, article, as_of) == (ACT, "제1조", "20241231")
        return [act, decree, rule]

    monkeypatch.setattr(law, "tiers", tiers)
    result = server.law_article(ACT, "제1조", as_of="20241231", with_delegation=True)
    assert result["적용 기준일"] == "2024년 12월 31일"
    assert result["위임체계"] == [act, {
        "단계": "시행령", "법령": ACT + " 시행령", "조": "제2조", "error": ERROR,
        "원문 위치": DECREE_URL, "확인 범위": UNCONFIRMED,
    }, rule]
    assert "원문 위치" not in result and "확인 범위" not in result

    english = server.law_article(ACT, "제1조", as_of="20241231", with_delegation=True, lang="en")
    act_en, decree_en, rule_en = english["delegation_chain"]
    assert (act_en["level"], act_en["source_location"], act_en["verification_scope"]) == (
        "Act", ACT_URL, "제1조 본문")
    assert decree_en == {"level": "Enforcement Decree", "law": ACT + " 시행령", "article": "제2조",
                         "error": ERROR, "source_location": DECREE_URL, "verification_scope": UNCONFIRMED}
    assert "source_location" not in rule_en and "verification_scope" not in rule_en


@pytest.mark.parametrize("evidence", [{}, {"원문 위치": ACT_URL, "확인 범위": UNCONFIRMED}])
def test_whole_delegation_error_preserves_only_available_evidence(monkeypatch, evidence):
    tier = {"단계": "법률", "법령": ACT, "조": "제1조", "error": ERROR, **evidence}
    monkeypatch.setattr(law, "tiers", lambda *args, **kwargs: [tier])
    result = server.law_article(ACT, "제1조", as_of="20241231", with_delegation=True)
    expected = {"error": ERROR}
    if evidence:
        expected["위임체계"] = [tier]
    assert result == expected


def test_research_keeps_row_metadata_with_english_evidence(monkeypatch):
    row = {"단계": "시행령", "법령": ACT + " 시행령", "조": "제2조", "적용 시행일": "20240601",
           "링크": "https://www.law.go.kr/법령/예시법시행령/제2조", "본문": "제2조(예시)",
           "원문 위치": DECREE_URL, "확인 범위": "제2조 제목"}
    monkeypatch.setattr(server.timeline, "research", lambda *args: {"그 해 조문(3단)": [row]})
    result = server.research_issue(ACT, "제1조", period="2024", lang="en")
    assert result["statutes_at_base_date"] == [{
        "level": "Enforcement Decree", "law": ACT + " 시행령", "article": "제2조",
        "effective_date": "20240601", "text": row["본문"], "url": row["링크"],
        "source_location": DECREE_URL, "verification_scope": "제2조 제목",
    }]
    assert row["원문 위치"] == DECREE_URL and row["확인 범위"] == "제2조 제목"
