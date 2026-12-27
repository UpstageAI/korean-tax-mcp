"""조문 조회 대역이 반환한 시행본 근거가 같은 원문에만 붙는지 확인한다."""

import pytest

from korean_tax_mcp import server


ACT = "예시법"
ACT_URL = "https://www.law.go.kr/lsInfoP.do?efYd=20240101&lsiSeq=101"
DECREE_URL = "https://www.law.go.kr/lsInfoP.do?efYd=20240601&lsiSeq=202"
UNCONFIRMED = "시행본 목록 (조문 미확인)"
MISSING_BODY = "조문 없음 — 조번호 확인"
ERROR = "조문 미확인 — 법제처 조문 조회 오류"


@pytest.fixture(autouse=True)
def offline(monkeypatch):
    monkeypatch.setattr(server.solar, "available", lambda: False)


@pytest.mark.parametrize(("body", "evidence"), [
    ("제1조(대상) ① 예시 본문이다.", {}),
    ("제1조(대상) ① 예시 본문이다.", {"원문 위치": ACT_URL, "확인 범위": "제1조 본문"}),
    ("제1조(대상)", {"원문 위치": ACT_URL, "확인 범위": "제1조 제목"}),
    ("제1조 삭제", {"원문 위치": ACT_URL, "확인 범위": "제1조 삭제 표시"}),
    (MISSING_BODY, {"원문 위치": ACT_URL, "확인 범위": UNCONFIRMED}),
])
def test_english_original_keeps_only_its_own_evidence(drf, body, evidence):
    drf.edition(ACT, "101", "20240101", **({"법령상세링크": ACT_URL} if evidence else {}))
    drf.article("101", "제1조", body)
    drf.document("101")
    drf.english_editions[ACT] = [{"법령명한글": ACT, "법령일련번호": "90", "시행일자": "20230101"}]
    drf.english_articles["90", "000100"] = "Article 1"
    result = server.law_article(ACT, "제1조", as_of="2024-12-31", lang="en")
    assert ("lawService.do", "target=eflaw&MST=101&efYd=20240101&JO=000100") in drf.calls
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


@pytest.mark.parametrize(("missing", "expected"), [
    ("확인 범위", {"source_location": ACT_URL}),
    ("원문 위치", {"verification_scope": UNCONFIRMED}),
])
def test_archived_original_keeps_a_single_evidence_field(drf, monkeypatch, missing, expected):
    drf.edition(ACT, "101", "20240101", 법령상세링크=ACT_URL)
    drf.document("101")
    drf.english_editions[ACT] = [{"법령명한글": ACT, "법령일련번호": "90", "시행일자": "20230101"}]
    drf.english_articles["90", "000100"] = "Article 1"
    attach = server._with_korean_original

    def attach_archived_row(translation, korean):
        # 현재 파서는 두 근거를 함께 만든다. 결합 직전의 입력만 이전 한 칸 형식으로 전달한다.
        assert korean["원문 위치"] == ACT_URL and korean["확인 범위"] == UNCONFIRMED
        return attach(translation, {key: value for key, value in korean.items() if key != missing})

    monkeypatch.setattr(server, "_with_korean_original", attach_archived_row)
    result = server.law_article(ACT, "제1조", as_of="20241231", lang="en")
    assert result["as_of_date"] == "2024년 12월 31일"
    assert result["effective_date"] == "20230101"
    assert result["text"] == "Article 1"
    assert result["original_korean"] == {"effective_date": "20240101", "text": MISSING_BODY, **expected}
    assert not {"원문 위치", "확인 범위", "source_location", "verification_scope"}.intersection(result)


@pytest.mark.parametrize("source", ["edition_link", "article_metadata", None])
def test_original_evidence_survives_missing_translation(drf, source):
    metadata = {"법령상세링크": ACT_URL} if source == "edition_link" else {}
    drf.edition(ACT, "101", "20240101", **metadata)
    drf.document("101")
    drf.english_editions[ACT] = []
    request = ("lawService.do", "target=eflaw&MST=101&efYd=20240101&JO=000100")
    payload = {"error": "조회 오류"}
    if source == "article_metadata":
        payload["기본정보"] = {"시행일자": "20240101"}
    drf.responses[drf.key(*request)] = {"법령": payload}
    result = server.law_article(ACT, "제1조", as_of="20241231", lang="en")
    assert request in drf.calls
    assert result["error"].startswith("No official English translation found")
    expected = {"error": ERROR}
    if source:
        expected.update(source_location=ACT_URL, verification_scope=UNCONFIRMED)
    assert result["original_korean"] == expected
    assert not {"원문 위치", "확인 범위", "source_location", "verification_scope"}.intersection(result)


def test_delegation_keeps_evidence_with_each_original(drf):
    act = {"단계": "법률", "법령": ACT, "조": "제1조", "적용 시행일": "20240101",
           "본문": "제1조(대상) 예시 본문이다.", "원문 위치": ACT_URL, "확인 범위": "제1조 본문"}
    decree = {"단계": "시행령", "법령": ACT + " 시행령", "조": "제2조", "적용 시행일": "20240601",
              "본문": MISSING_BODY, "원문 위치": DECREE_URL, "확인 범위": UNCONFIRMED, "error": ERROR}
    rule = {"단계": "시행규칙", "법령": ACT + " 시행규칙", "조": "제3조", "적용 시행일": "20240301",
            "본문": "제3조(대상) 예시 본문이다."}

    for mst, row in (("101", act), ("202", decree), ("303", rule)):
        drf.edition(row["법령"], mst, row["적용 시행일"], **({"법령상세링크": row["원문 위치"]} if "원문 위치" in row else {}))
        drf.article(mst, row["조"], row["본문"])
        drf.document(mst)
    drf.delegations["101"] = [{"조번호": "0001", "시행령조문": {"조번호": "0002"}, "시행규칙조문": {"조번호": "0003"}}]
    key = drf.key("lawService.do", "target=eflaw&MST=202&efYd=20240601&JO=000200")
    drf.responses[key] = {"error": ERROR}
    result = server.law_article(ACT, "제1조", as_of="20241231", with_delegation=True)
    assert ("lawService.do", "target=thdCmp&MST=101&knd=2") in drf.calls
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
def test_whole_delegation_error_preserves_only_available_evidence(drf, evidence):
    tier = {"단계": "법률", "법령": ACT, "조": "제1조", "error": ERROR, **evidence}
    drf.edition(ACT, "101", "20240101", **({"법령상세링크": ACT_URL} if evidence else {}))
    drf.article_response = lambda *_: {"error": ERROR}
    result = server.law_article(ACT, "제1조", as_of="20241231", with_delegation=True)
    expected = {"error": ERROR, "오류 종류": "조회 실패"}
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
