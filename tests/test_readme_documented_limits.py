"""README의 '작동 방식 자세히'·도구 표가 적은 대표 동작을 오프라인으로 확인한다.

README가 적은 문장마다, 그 문장과 다르게 구현하면 실패하도록 기대값을 둔다.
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
    # 제1항에도 조건 구절 200개를 두어 발췌가 길이 예산을 넘게 하고, 제2항은 본문에서 생략되게 한다.
    first = "① 사업자는 " + "신고 내용을 적는다(다만, 간이과세자는 제외한다). " * 200
    second = "② 사업자(특례를 적용하는 경우만 해당한다)는 자료(다만, 사본도 허용한다)를 낸다."
    example_law["payload"] = _article_payload([first, second], 시행일자="20260101")
    result = server.law_article(NAME, "제7조", "20260610")
    assert "제2항 생략" in result["반환 범위"]
    assert "②" not in result["본문"] and "사본도 허용한다" not in result["본문"]
    assert result["읽기 주의 위치별 건수"] == {"제1항": 200, "제2항": 2}
    assert len(result["읽기 주의"]) < result["읽기 주의 전체 건수"]
    notes = [note["원문"] for note in result["읽기 주의"] if note["위치"] == "제2항"]
    assert sorted(notes) == ["(다만, 사본도 허용한다)", "(특례를 적용하는 경우만 해당한다)"]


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


@pytest.mark.parametrize("as_of, received_on, status, key, phrase", [
    # 통지일에 적용되는 시행본 본문을 확인하지 못한 경우
    ("2026-06-11", "2026-06-10", "판단 불가", "필요 사실", "통지에 적용되는"),
    # 지원 시작일 이전 통지
    ("2026-12-22", "2026-06-01", "지원 시기 밖", "안내", "시행본과 부칙을 확인"),
    # 확인 기준일 이후 조회
    ("2026-12-22", "2026-07-01", "판단 불가", "이유", "확인 기준일 이후"),
])
def test_undetermined_appeal_path_states_status_and_reason(as_of, received_on, status, key, phrase):
    result = server.tax_appeal_path("고지", as_of, received_on=received_on)
    assert result["상태"] == status
    assert result["마지막 날"] is None
    value = result[key]
    assert phrase in (" ".join(value) if isinstance(value, list) else value)


# ── verify_citations: 인용마다 결과, 확인하지 못하면 사유 ──

@pytest.mark.parametrize("payload, phrase", [
    (net.Unreachable("law", "timeout", 3), "연결 실패"),
    ({"error": "응답 오류"}, "조회 오류"),
])
def test_unconfirmed_citation_states_result_and_reason(example_law, payload, phrase):
    example_law["payload"] = payload
    row = server.verify_citations("예시법 제7조", as_of="20260610")["조문"][0]
    # 조회 실패를 조문 내용의 부정 판정(‘항 없음’ 등)으로 바꾸지 않고, 사유에 실패 원인을 적는다.
    assert row["결과"] != "확인" and "없음" not in row["결과"]
    assert phrase in row["이유"]


# ── judge_options 원문 모드: 판정 없이 원문 근거 ──

def test_evidence_mode_gathers_sources_without_verdict(example_law, monkeypatch):
    def unexpected(*args, **kwargs):
        pytest.fail("원문 모드에서 자동 판정 시도")

    monkeypatch.setattr(law, "_eflaw", lambda mst, effective: example_law["payload"]["법령"])
    monkeypatch.setattr(server.claims, "judge", unexpected)
    result = server.judge_options(
        statements=[{"id": "ㄱ", "text": "사업자는 신고한다."}], mode="evidence",
        references={"ㄱ": [{"law_name": NAME, "article": "제7조"}]}, as_of="20260610",
    )
    row = result["보기별"][0]
    assert row["판정"] is None
    assert row["상태"] == "원문 확인"
    assert row["근거"] == [{
        "법령": NAME, "위치": "제7조", "원문": "제7조(예시)\n① 사업자는 신고한다.",
        "적용 시행일": "20260101", "시행본": "101",
        "출처": "https://www.law.go.kr/lsInfoP.do?efYd=20260101&lsiSeq=101",
    }]
