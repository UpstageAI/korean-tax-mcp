"""README의 '작동 방식 자세히'·도구 표·한계 절이 설명하는 경계 동작을 오프라인으로 확인한다."""

import pytest

from korean_tax_mcp import law, net, server


NAME = "예시법"


def _row(**extra):
    return {"법령명한글": NAME, "법령일련번호": "101", "시행일자": "20260101", **extra}


def _article_payload(paragraphs, **basic):
    return {"법령": {
        "기본정보": {"법령명_한글": NAME, **basic},
        "조문": {"조문단위": {
            "조문여부": "조문", "조문번호": "7", "조문내용": "제7조(예시)",
            "항": [{"항내용": text} for text in paragraphs],
        }},
    }}


@pytest.fixture
def example_law(monkeypatch):
    """예시법 제7조 하나만 있는 법제처 응답. 연혁 행과 조문 응답을 시험마다 바꾼다."""
    state = {"rows": [_row()], "payload": _article_payload(["① 사업자는 신고한다."])}

    def fetch(mst, effective, jo):
        assert jo == "000700"
        payload = state["payload"]
        if isinstance(payload, Exception):
            raise payload
        return payload

    monkeypatch.setenv("LAW_OC", "offline")
    monkeypatch.setattr(law, "_versions", lambda name: state["rows"] if name == NAME else [])
    monkeypatch.setattr(law, "_jo", fetch)
    monkeypatch.setattr(law, "toc", lambda *args: {})
    monkeypatch.setattr(law, "links", lambda *args: {})
    return state


# ── 불복 경로: 6월 2~30일 처리와 지원 시작일 검사 ──

def test_june_dates_only_block_national_procedures_with_prior_editions():
    local = server.tax_appeal_path(
        "고지", "2026-06-11", received_on="2026-06-10", extra_holidays=[],
        tax_system="지방세", local_jurisdiction="서울특별시", local_tax_item="취득세",
    )
    assert local["상태"] == "기한 내"
    assert local["마지막 날"] == "2026-09-08"

    notice = server.tax_appeal_path("고지", "2026-06-11", received_on="2026-06-10", extra_holidays=[])
    assert notice["상태"] == "판단 불가"
    assert notice["마지막 날"] is None

    lawsuit = server.tax_appeal_path(
        "고지", "2026-11-10", received_on="2026-06-10",
        stage="심판청구 결정 받음", decision_received_on="2026-10-02",
    )
    assert lawsuit["상태"] == "지원 시기 밖"


def test_unsupported_start_date_is_checked_before_verification_date():
    result = server.tax_appeal_path("고지", "2026-12-22", received_on="2026-06-01")
    assert result["상태"] == "지원 시기 밖"
    assert "확인 기준일" not in result
    assert "다시 조회" not in result
    assert result["확인할 부칙"] == "국세기본법 부칙"

    later = server.tax_appeal_path("고지", "2026-12-22", received_on="2026-07-01")
    assert later["상태"] == "판단 불가"
    assert later["확인 기준일"] == "2026-12-21"
    assert "다시 조회" in later


# ── verify_citations: 연결 실패와 오류 응답 ──

def test_citation_connection_failure_is_lookup_failure(example_law):
    example_law["payload"] = net.Unreachable("law", "timeout", 3)
    row = server.verify_citations("예시법 제7조", as_of="20260610")["조문"][0]
    assert row["결과"] == "조회 실패"
    assert row["이유"] == "법제처 국가법령정보(www.law.go.kr) 연결 실패(3회 시도)"


def test_citation_error_response_is_law_name_not_found(example_law):
    example_law["payload"] = {"error": "응답 오류"}
    row = server.verify_citations("예시법 제7조", as_of="20260610")["조문"][0]
    assert row["결과"] == "법령명 미확인"


# ── law_article: 시행본 출처 판단 ──

def test_serial_and_promulgation_number_in_body_do_not_mark_source(example_law):
    example_law["payload"] = _article_payload(["① 사업자는 신고한다."], 법령일련번호="101", 공포번호="123")
    result = server.law_article(NAME, "제7조", "20260610")
    assert "사업자는 신고한다" in result["본문"]
    assert result["링크"].startswith("https://www.law.go.kr/법령/")
    assert "원문 위치" not in result
    assert "확인 범위" not in result


@pytest.mark.parametrize("row_extra, basic", [
    ({}, {"시행일자": "20260101"}),
    ({"법령상세링크": "/DRF/lawService.do?MST=101"}, {}),
    ({"공포일자": "20251230", "공포번호": "123"}, {}),
])
def test_source_location_follows_documented_fields(example_law, row_extra, basic):
    example_law["rows"] = [_row(**row_extra)]
    example_law["payload"] = _article_payload(["① 사업자는 신고한다."], **basic)
    result = server.law_article(NAME, "제7조", "20260610")
    assert result["원문 위치"] == "https://www.law.go.kr/lsInfoP.do?efYd=20260101&lsiSeq=101"
    assert result["확인 범위"] == "제7조 본문"


def test_english_article_has_no_general_url(example_law, monkeypatch):
    monkeypatch.setattr(law, "article_en", lambda name, norm: {
        "법령": "Example Act", "조": norm, "적용 시행일": "20250101", "본문": "Article 7 A business operator shall report.",
    })
    result = server.law_article(NAME, "제7조", "20260610", lang="en")
    korean = result["original_korean"]
    assert set(korean) == {"effective_date", "text"}
    assert "url" not in result

    example_law["payload"] = _article_payload(["① 사업자는 신고한다."], 시행일자="20260101")
    korean = server.law_article(NAME, "제7조", "20260610", lang="en")["original_korean"]
    assert korean["source_location"].startswith("https://www.law.go.kr/lsInfoP.do")
    assert korean["verification_scope"] == "제7조 본문"


def test_evidence_mode_keeps_korean_keys_in_english():
    result = server.judge_options(
        statements=["예시 문장이다."], mode="evidence", references={}, as_of="20260610", lang="en",
    )
    row = result["보기별"][0]
    assert row["근거"] == [] and row["상태"] == "원문 미확인" and row["판정"] is None
    assert "basis" not in row and "status" not in row


# ── 읽기 주의 순서 ──

def test_reading_notes_in_one_sentence_are_not_in_source_order(example_law):
    first = "① 사업자는 " + "신고 내용을 적는다. " * 450
    second = "② 사업자(특례를 적용하는 경우만 해당한다)는 자료(다만, 사본도 허용한다)를 낸다."
    example_law["payload"] = _article_payload([first, second], 시행일자="20260101")
    notes = [note["원문"] for note in server.law_article(NAME, "제7조", "20260610")["읽기 주의"]
             if note["위치"] == "제2항"]
    assert notes == ["(다만, 사본도 허용한다)", "(특례를 적용하는 경우만 해당한다)"]


# ── 번호 없는 별표 ──

def test_annex_list_fields(monkeypatch):
    monkeypatch.setattr(law, "version", lambda name, day: ("101", "20260101"))
    monkeypatch.setattr(law, "_eflaw", lambda mst, effective: {"별표": {"별표단위": [
        {"별표번호": "1", "별표가지번호": "0", "별표구분": "별표", "별표제목": "세율표"},
    ]}})
    result = server.law_article(NAME, "별표", "20260610")
    assert result == {
        "법령": NAME, "적용 시행일": "20260101", "적용 기준일": "2026년 6월 10일",
        "별표 목록": [{"별표": "별표 1", "제목": "세율표"}],
        "다음 단계": "law_article(law_name, article='별표 N', as_of)로 본문 조회",
    }
