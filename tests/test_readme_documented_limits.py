"""README의 '작동 방식 자세히'·도구 표가 적은 대표 동작을 오프라인으로 확인한다.

README는 세부 조건을 적지 않고 "정확한 판단 조건과 이유는 결과의 상태·사유 칸"이라고 안내한다.
그래서 이 시험은 대표 동작과, 마감일·확인 결과를 내지 못할 때 상태와 사유가 함께 나오는지만 본다.
"""

from korean_tax_mcp import law, net, server

import pytest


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
    """예시법 제7조 하나만 있는 법제처 응답. 조문 응답을 시험마다 바꾼다."""
    state = {"payload": _article_payload(["① 사업자는 신고한다."], 시행일자="20260101")}

    def fetch(mst, effective, jo):
        assert jo == "000700"
        payload = state["payload"]
        if isinstance(payload, Exception):
            raise payload
        return payload

    monkeypatch.setenv("LAW_OC", "offline")
    monkeypatch.setattr(law, "_versions", lambda name: [_row()] if name == NAME else [])
    monkeypatch.setattr(law, "_jo", fetch)
    monkeypatch.setattr(law, "toc", lambda *args: {})
    monkeypatch.setattr(law, "links", lambda *args: {})
    return state


# ── law_article: 기준일 시행본의 원문과 시행일 ──

def test_article_returns_text_and_effective_date(example_law):
    result = server.law_article(NAME, "제7조", "20260610")
    assert "사업자는 신고한다" in result["본문"]
    assert result["적용 시행일"] == "20260101"
    assert result["확인 범위"] == "제7조 본문"


def test_omitted_part_conditions_stay_in_reading_notes(example_law):
    first = "① 사업자는 " + "신고 내용을 적는다. " * 450
    second = "② 사업자(특례를 적용하는 경우만 해당한다)는 자료(다만, 사본도 허용한다)를 낸다."
    example_law["payload"] = _article_payload([first, second], 시행일자="20260101")
    notes = {note["원문"] for note in server.law_article(NAME, "제7조", "20260610")["읽기 주의"]
             if note["위치"] == "제2항"}
    assert notes == {"(다만, 사본도 허용한다)", "(특례를 적용하는 경우만 해당한다)"}


def test_annex_without_number_returns_list(monkeypatch):
    monkeypatch.setattr(law, "version", lambda name, day: ("101", "20260101"))
    monkeypatch.setattr(law, "_eflaw", lambda mst, effective: {"별표": {"별표단위": [
        {"별표번호": "1", "별표가지번호": "0", "별표구분": "별표", "별표제목": "세율표"},
    ]}})
    result = server.law_article(NAME, "별표", "20260610")
    assert result["별표 목록"] == [{"별표": "별표 1", "제목": "세율표"}]


# ── tax_appeal_path: 마지막 날과 상태, 확정하지 못하면 상태와 사유 ──

def test_appeal_path_gives_last_day_and_status():
    local = server.tax_appeal_path(
        "고지", "2026-06-11", received_on="2026-06-10", extra_holidays=[],
        tax_system="지방세", local_jurisdiction="서울특별시", local_tax_item="취득세",
    )
    assert local["상태"] == "기한 내"
    assert local["마지막 날"] == "2026-09-08"


@pytest.mark.parametrize("as_of, received_on", [
    ("2026-06-11", "2026-06-10"),
    ("2026-12-22", "2026-06-01"),
    ("2026-12-22", "2026-07-01"),
])
def test_undetermined_appeal_path_states_status_and_reason(as_of, received_on):
    result = server.tax_appeal_path("고지", as_of, received_on=received_on)
    assert result["상태"] in ("판단 불가", "지원 시기 밖")
    assert result["마지막 날"] is None
    assert any(result.get(key) for key in ("이유", "필요 사실", "안내"))


# ── verify_citations: 인용마다 결과, 확인하지 못하면 사유 ──

@pytest.mark.parametrize("payload", [net.Unreachable("law", "timeout", 3), {"error": "응답 오류"}])
def test_unconfirmed_citation_states_result_and_reason(example_law, payload):
    example_law["payload"] = payload
    row = server.verify_citations("예시법 제7조", as_of="20260610")["조문"][0]
    assert row["결과"] != "확인"
    assert row["이유"]


# ── judge_options 원문 모드: 판정 없이 원문 근거 ──

def test_evidence_mode_gathers_sources_without_verdict():
    result = server.judge_options(
        statements=["예시 문장이다."], mode="evidence", references={}, as_of="20260610",
    )
    row = result["보기별"][0]
    assert row["근거"] == [] and row["판정"] is None
