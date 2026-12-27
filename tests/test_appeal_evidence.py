"""불복 쟁점별 증빙, 사실 기준일의 원문 대조와 선택 출력 계약."""

import asyncio
import json

import pytest
from mcp.server.mcpserver.exceptions import ToolError

from korean_tax_mcp import i18n
from korean_tax_mcp.server import mcp


BASE = {"disposition": "고지", "as_of": "2026-12-27", "stage": "없음", "extra_holidays": []}
CORPORATE = {**BASE, "received_on": "2026-11-20"}
ACQUISITION = {**BASE, "received_on": "2026-10-15", "tax_system": "지방세",
               "local_jurisdiction": "서울특별시", "local_tax_item": "취득세"}
TRANSFER = {**BASE, "received_on": "2026-12-01"}
OUTPUT = "쟁점별 증빙 목록"


def call(args, **options):
    response = asyncio.run(mcp.call_tool("tax_appeal_path", {**args, **options}))
    return json.loads(response.content[0].text)


def facts_for(args, name, day):
    item, = call(args, issues=[{"issue": name, "fact_date": day}])[OUTPUT]
    assert (item["쟁점"], item["사실 기준일"]) == (name, day)
    return item["다툴 사실"]


def documents(fact):
    return {doc["종류"]: doc["구분"] for doc in fact["증빙"]}


def test_corporate_assessment_separates_offset_interest_and_special_lending():
    business, offset, rate, special = facts_for(CORPORATE, "가지급금 인정이자·지급이자 손금불산입", "2024-12-31")
    assert "특수관계인" in business["근거 조문"][0]["원문 발췌"]
    decree, rule = offset["근거 조문"]
    assert (decree["조문"], decree["원문 대조"]) == ("법인세법 시행령 제53조제3항", "함")
    assert "동일인에 대한 가지급금등과 가수금이 함께 있는 경우에는 이를 상계" in decree["원문 발췌"]
    assert documents(offset)["상대방별 가지급금·가수금 원장과 입출금 내역"] == "실무 예시"
    assert (rule["조문"], rule["원문 대조"], rule["원문 발췌"]) == ("법인세법 시행규칙 제28조제2항", "안 함", None)
    assert rule["다음 호출"] == {"도구": "law_article", "인자": {
        "law_name": "법인세법 시행규칙", "article": "제28조", "paragraph": "제2항", "as_of": "20241231"}}
    assert documents(rate)["당좌대출이자율을 선택한 경우 제출한 가지급금 등의 인정이자조정명세서(갑)"] == "조문 요건"
    assert "제44조제5호" in special["근거 조문"][-1]["조문"]


def test_local_objection_distinguishes_industry_area_and_period():
    industry, area, period = facts_for(ACQUISITION, "취득세 대도시 중과 제외 업종 직접 사용", "2024-11-15")
    assert industry["근거 조문"][1]["조문"] == "지방세법 시행령 제26조제1항제12호"
    assert "소프트웨어사업" in industry["근거 조문"][1]["원문 발췌"]
    assert "그 해당 부분" in area["근거 조문"][0]["원문 발췌"]
    assert documents(area)["직접 사용·임대 구역을 표시한 층별 도면과 임대차계약서"] == "실무 예시"
    assert "매각" in period["근거 조문"][0]["원문 발췌"]
    assert all(s["원문 대조"] == "함" for f in (industry, area, period) for s in f["근거 조문"])


def test_transfer_review_distinguishes_actual_and_registered_residence():
    holding, residence, registration = facts_for(TRANSFER, "1세대 1주택 장기보유 특별공제 보유·거주기간", "2025-06-20")
    assert holding["근거 조문"][0]["조문"] == "소득세법 제95조제2항"
    assert "양도일" in holding["근거 조문"][1]["원문 발췌"]
    assert residence["근거 조문"][0]["조문"] == "소득세법 시행령 제159조의4"
    assert "거주기간이 2년 이상" in residence["근거 조문"][0]["원문 발췌"]
    assert set(documents(residence).values()) == {"실무 예시"}
    assert "제154조제1항" in registration["사실"]
    assert documents(registration) == {"주민등록표 등본": "조문 요건"}
    assert "주민등록표 등본" in registration["근거 조문"][0]["원문 발췌"]


@pytest.mark.parametrize("args", [CORPORATE, ACQUISITION])
@pytest.mark.parametrize("lang,field", [("ko", OUTPUT), ("en", "evidence_by_issue")])
def test_only_opted_in_field_changes(args, lang, field):
    base = call(args, lang=lang)
    assert field not in base
    assert call(args, lang=lang, issues=None) == base
    assert call(args, lang=lang, issues=[]) == {**base, field: []}
    result = call(args, lang=lang, issues=[{"issue": "가수금 상계"}, {"issue": "매입세액 안분", "fact_date": "2024-12-31"}])
    known, unknown = result.pop(field)
    assert json.dumps(result, ensure_ascii=False) == json.dumps(base, ensure_ascii=False)
    if lang == "en":
        assert not i18n.untranslated_keys([known, unknown])
        ref = known["disputed_facts"][0]["supporting_articles"][0]
        assert ref["source_excerpt"] is None and "source_comparison" in ref
        assert known["fact_date"] is None and known["issue"] == "가수금 상계"
        assert unknown["next_call"]["arguments"]["as_of"] == "20241231"
    else:
        assert "표에 없는 쟁점" in unknown["안내"][0] and "law_article" in unknown["안내"][0]
        assert unknown["다툴 사실"] == []
        assert unknown["다음 호출"] == {"도구": "find_article", "인자": {"keyword": "매입세액 안분", "as_of": "20241231"}}


@pytest.mark.parametrize("day", [None, "2023-12-31", "2025-06-21"])
def test_unverified_day_does_not_inherit_an_excerpt_or_required_document(day):
    facts = facts_for(TRANSFER, "장특공제", day)
    for fact in facts:
        assert set(documents(fact).values()) == {"실무 예시"}
        for source in fact["근거 조문"]:
            assert source["원문 발췌"] is None and source["원문 대조"] == "안 함"
            assert "시행본 미확인" in source["사유"]
            lookup = source["다음 호출"]
            if day is None:
                assert "as_of" not in lookup["인자"] and lookup["채울 인자"]
            else:
                assert lookup["인자"]["as_of"] == day.replace("-", "")


def test_check_each_article_against_its_own_edition():
    industry, *_ = facts_for(ACQUISITION, "대도시 중과 제외 업종", "2024-09-14")
    law, decree = industry["근거 조문"]
    assert law["원문 대조"] == "함" and decree["원문 대조"] == "안 함"
    assert "efYd=20240401" in law["링크"]
    industry, *_ = facts_for(ACQUISITION, "대도시 중과 제외 업종", "2024-09-15")
    assert industry["근거 조문"][1]["원문 대조"] == "함"


@pytest.mark.parametrize("item", [
    {}, {"issue": "  "}, {"issue": "거주기간", "fact_date": "20250220"},
    {"issue": "거주기간", "fact_date": "2025-02-30"}, {"issue": "인정이자", "date": "2024-12-31"},
])
def test_invalid_issue_is_rejected_by_tool(item):
    with pytest.raises(ToolError):
        call(CORPORATE, issues=[item])


def test_omitted_issues_keeps_historical_unknown_argument_message():
    with pytest.raises(ToolError) as exc:
        call(CORPORATE, issuez=[])
    message = str(exc.value)
    assert "모르는 인자 issuez" in message and "쓸 수 있는 인자" in message
    assert "issues" not in message
