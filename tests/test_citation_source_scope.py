"""합성 시행본을 등록된 인용 검증 도구로 조회한다."""

import asyncio
import json

import pytest

from korean_tax_mcp import law, ntis, solar, tribunal
from korean_tax_mcp.server import mcp


def verify(text, as_of="2025-12-31", lang="ko"):
    result = asyncio.run(mcp.call_tool("verify_citations", {"text": text, "as_of": as_of, "lang": lang}))
    return json.loads(result.content[0].text)


@pytest.fixture
def editions(drf):
    rows = []
    documents = {}
    for day, serial, item in (("20250101", "501", "2의3"), ("20260101", "601", "3")):
        rows.append({"법령명한글": "법인세법", "시행일자": day, "법령일련번호": serial})
        documents[day] = {
            "기본정보": {"시행일자": day, "법령일련번호": serial},
            "조문": {"조문단위": {
                "조문번호": "7", "조문내용": "제7조(예시)",
                "항": [{"항내용": "① 첫째 항", "호": {"호내용": "1. 첫째 호"}},
                      {"항내용": "② 둘째 항", "호": {"호내용": f"{item}. 둘째 항의 호"}}],
            }},
        }

    def fetch(serial, day, jo):
        assert jo == "000700"
        assert any(r["법령일련번호"] == serial and r["시행일자"] == day for r in rows)
        return {"법령": documents[day]}

    drf.history(lambda name: rows if name == "법인세법" else [])
    drf.article_response = fetch
    return documents


OLD_SOURCE = "https://www.law.go.kr/lsInfoP.do?efYd=20250101&lsiSeq=501"
NEW_SOURCE = "https://www.law.go.kr/lsInfoP.do?efYd=20260101&lsiSeq=601"


def test_verified_locations_stop_at_the_last_matching_level(editions):
    result = verify("법인세법 제7조, 제7조②, 제7조 제2항 제2호의3, 제7조 제1항 제2호의3, 제7조 제3항")
    rows = result["조문"]
    assert [(r["결과"], r["위치"]) for r in rows] == [
        ("확인", "제7조"), ("확인", "제7조 제2항"), ("확인", "제7조 제2항 제2호의3"),
        ("호 없음", "제7조 제1항"), ("항 없음", "제7조"),
    ]
    assert all(r["링크"] == OLD_SOURCE and r["반환 범위"] == "제7조 본문" for r in rows)
    assert "제2호의3" in rows[3]["이유"] and "제3항" in rows[4]["이유"]
    assert "확인 안 된 것 2건" in result["요약"]

    later = verify("법인세법 제7조 제2항 제2호의3", as_of="20260101")["조문"][0]
    assert (later["결과"], later["위치"], later["링크"]) == ("호 없음", "제7조 제2항", NEW_SOURCE)


def test_item_without_a_paragraph_must_belong_to_the_article(editions):
    unit = editions["20250101"]["조문"]["조문단위"]
    del unit["항"]
    unit["호"] = {"호내용": "1. 조 바로 아래의 호"}
    direct, = verify("법인세법 제7조 제1호")["조문"]
    assert (direct["결과"], direct["위치"]) == ("확인", "제7조 제1호")

    nested, = verify("법인세법 제7조 제1호", as_of="20260101")["조문"]
    assert (nested["결과"], nested["위치"]) == ("호 없음", "제7조")
    assert "제7조 바로 아래" in nested["이유"]


@pytest.mark.parametrize(("unit", "scope"), [
    ({"항": {"항내용": "① 첫째 항", "호": {"호내용": "1. 첫째 호"}}}, "시행본 목록 (조문 미확인)"),
    ({"조문번호": "7", "조문가지번호": "2", "조문내용": "제7조의2(다른 조문)"}, "시행본 목록 (조문 미확인)"),
    ({"조문번호": "7", "조문내용": "제7조(예시)"}, "제7조 제목"),
    ({"조문번호": "7", "조문내용": "제7조 삭제"}, "제7조 삭제 표시"),
])
def test_limited_source_cannot_verify_the_citation(editions, unit, scope):
    editions["20250101"]["조문"]["조문단위"] = unit
    result = verify("법인세법 제7조, 제7조 제1항 제1호")
    for row in result["조문"]:
        assert row["결과"] == "확인 불가"
        assert scope in row["이유"]
        assert row["반환 범위"] == scope and row["링크"] == OLD_SOURCE
        assert "위치" not in row
    assert "확인 안 된 것 2건" in result["요약"]


@pytest.mark.parametrize(("update", "reason"), [
    ({"기본정보": {"시행일자": "20260101"}}, "시행본 정보"),
    ({"error": "조회 오류"}, "법제처 조문 조회 오류"),
])
def test_faulty_response_keeps_the_selected_edition_and_reason(editions, update, reason):
    editions["20250101"].update(update)
    result = verify("법인세법 제7조 제2항")
    row, = result["조문"]
    assert row["결과"] == "법령명 미확인" and reason in row["이유"]
    assert row["적용 시행일"] == "20250101" and row["링크"] == OLD_SOURCE
    assert row["반환 범위"] == "시행본 목록 (조문 미확인)" and "위치" not in row
    assert "확인 안 된 것 1건" in result["요약"]


def test_older_response_without_source_fields_keeps_its_result(editions):
    article = editions["20250101"]
    del article["기본정보"]
    article["조문"] = {"항": {"항내용": "① 첫째 항", "호": {"호내용": "1. 첫째 호"}}}
    result = verify("법인세법 제7조 제1항 제1호, 제7조 제2항, 제7조 제1호")
    found, missing, item = result["조문"]
    assert found == {"인용": "법인세법 제7조 제1항 제1호", "결과": "확인", "적용 시행일": "20250101"}
    assert missing["결과"] == "항 없음"
    assert item == {"인용": "법인세법 제7조 제1호", "결과": "확인", "적용 시행일": "20250101"}
    assert "확인 안 된 것 1건" in result["요약"]


def test_english_verification_with_decisions_and_articles(editions, monkeypatch):
    monkeypatch.setattr(solar, "available", lambda: False)
    monkeypatch.setattr(ntis, "citation_candidates", lambda raw, *args: [{"문서번호": raw}])
    result = verify("대법원 2020두1234, 조심 2020서1234, 법인세법 제7조 제1항 제1호, 제7조 제2항 제1호", lang="en")
    assert [(d["doc_no"], d["results"]) for d in result["doc_no"]] == [
        ("대법원 2020두1234", "verified"), ("조심 2020서1234", "verified"),
    ]
    found, missing = result["articles"]
    assert found == {"citation": "법인세법 제7조 제1항 제1호", "results": "verified",
                     "effective_date": "20250101", "url": OLD_SOURCE,
                     "scope": "제7조 본문", "location": "제7조 제1항 제1호"}
    assert (missing["results"], missing["location"]) == ("item not found", "제7조 제2항")
    assert "확인 안 된 것 1건" in result["summary"]

    editions["20250101"]["조문"] = {}
    limited, = verify("법인세법 제7조", lang="en")["articles"]
    assert (limited["results"], limited["url"], limited["scope"]) == (
        "cannot check", OLD_SOURCE, "시행본 목록 (조문 미확인)",
    )
    assert "location" not in limited


def test_tribunal_fallback_still_verifies_alongside_an_unidentified_article(editions, monkeypatch):
    editions["20250101"]["조문"] = {}
    monkeypatch.setattr(ntis, "citation_candidates", lambda *args: [])
    monkeypatch.setattr(tribunal, "search", lambda *args, **kw: {"목록 완전": True, "결과": [{"문서번호": "조심-2020-서-1234"}]})
    result = verify("조심 2020서1234, 법인세법 제7조")
    doc, = result["문서번호"]
    assert doc["결과"] == "확인" and doc["문서번호"] == "조심-2020-서-1234"
    assert "법제처 재결례" in doc["출처"]
    assert result["조문"][0]["결과"] == "확인 불가"
    assert "확인 안 된 것 1건" in result["요약"]
