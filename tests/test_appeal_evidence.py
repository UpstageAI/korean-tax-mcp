"""불복 쟁점별 증빙, 사실 기준일의 원문 대조와 선택 출력 계약."""

import asyncio
import json
import re
from pathlib import Path

import pytest
from mcp.server.mcpserver.exceptions import ToolError

from korean_tax_mcp import appeal_evidence, cite, i18n
from korean_tax_mcp.server import mcp


BASE = {"disposition": "고지", "as_of": "2026-12-27", "stage": "없음", "extra_holidays": []}
CORPORATE = {**BASE, "received_on": "2026-11-20"}
ACQUISITION = {**BASE, "received_on": "2026-10-15", "tax_system": "지방세",
               "local_jurisdiction": "서울특별시", "local_tax_item": "취득세"}
TRANSFER = {**BASE, "received_on": "2026-12-01"}
OUTPUT = "쟁점별 증빙 목록"
CITATIONS = json.loads((Path(__file__).parent / "fixtures" / "practice_1227_citations.json").read_text(encoding="utf-8"))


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
    business, offset, rate, special = facts_for(CORPORATE, "법인세 가지급금 인정이자(대납액)·지급이자 손금불산입", "2024-12-31")
    assert "특수관계인" in business["근거 조문"][0]["원문 발췌"]
    statute, decree, rule = offset["근거 조문"]
    assert statute == business["근거 조문"][0] and statute["조문"] == "법인세법 제28조제1항제4호"
    assert (decree["조문"], decree["원문 대조"]) == ("법인세법 시행령 제53조제3항", "함")
    assert "동일인에 대한 가지급금등과 가수금이 함께 있는 경우에는 이를 상계" in decree["원문 발췌"]
    assert documents(offset)["상대방별 가지급금·가수금 원장과 입출금 내역"] == "실무 예시"
    assert (rule["조문"], rule["원문 대조"], rule["원문 발췌"]) == ("법인세법 시행규칙 제28조제2항", "함",
        "②동일인에 대한 가지급금등과 가수금의 발생시에 각각 상환기간 및 이자율등에 관한 약정이 있어 이를 상계할 수 없는 경우에는 영 제53조제3항 후단의 규정에 의한 상계를 하지 아니한다.")
    later = facts_for(CORPORATE, "법인세 가수금 상계", "2025-01-01")[0]["근거 조문"][-1]
    assert later["다음 호출"] == {"도구": "law_article", "인자": {
        "law_name": "법인세법 시행규칙", "article": "제28조", "paragraph": "제2항", "as_of": "20250101"}}
    assert documents(rate)["당좌대출이자율을 선택한 경우 제출한 가지급금 등의 인정이자조정명세서(갑)"] == "조문 요건"
    assert "제44조제5호" in special["근거 조문"][-1]["조문"]


def test_local_objection_distinguishes_industry_area_and_period():
    industry, area, period, registration = facts_for(ACQUISITION, "취득세 대도시 중과 제외 업종 직접 사용", "2024-11-15")
    assert industry["근거 조문"][1]["조문"] == "지방세법 시행령 제26조제1항제12호"
    assert "소프트웨어사업" in industry["근거 조문"][1]["원문 발췌"]
    assert documents(industry)["「소프트웨어 진흥법」 제2조제3호의 소프트웨어사업에 해당함을 보이는 자료"] == "실무 예시"
    assert "그 해당 부분" in area["근거 조문"][0]["원문 발췌"]
    assert documents(area)["직접 사용·임대 구역을 표시한 층별 도면과 임대차계약서"] == "실무 예시"
    assert "부동산 취득일부터" in period["사실"] and "겸용" in period["사실"]
    assert "부동산 취득일부터 2년 이상" in period["근거 조문"][0]["원문 발췌"]
    assert documents(registration)["법인 등기사항증명서(설립일·본점 이전 기재)"] == "실무 예시"
    assert all(s["원문 대조"] == "함" for f in (industry, area, period, registration) for s in f["근거 조문"])


@pytest.mark.parametrize("filename", ["appeal_evidence.json", "appeal_evidence_en.json"])
def test_evidence_table_omits_unsupported_software_certificate(filename):
    table = (Path(appeal_evidence.__file__).with_name("data") / filename).read_text(encoding="utf-8")
    assert "신고 확인서" not in table
    assert "certificate confirming that the software business operator filed a report" not in table


def test_transfer_review_distinguishes_actual_and_registered_residence():
    holding, residence, registration = facts_for(TRANSFER, "양도소득세 1세대 1주택 장기보유 특별공제 보유·거주기간", "2025-06-20")
    assert holding["근거 조문"][0]["조문"] == "소득세법 제95조제2항"
    assert "양도일" in holding["근거 조문"][1]["원문 발췌"]
    assert residence["근거 조문"][0]["조문"] == "소득세법 시행령 제159조의4"
    assert "거주기간이 2년 이상" in residence["근거 조문"][0]["원문 발췌"]
    assert set(documents(residence).values()) == {"실무 예시"}
    assert "다투는 기간 그 주택에 다른 세입자의 주민등록 전입·확정일자 내역과 공과금 납부자" in documents(residence)
    assert all("카드" not in doc and "학교" not in doc for doc in documents(residence))
    assert "제154조제1항" in registration["사실"]
    assert documents(registration) == {"주민등록표 등본": "실무 예시"}
    assert "주민등록표 등본" in registration["근거 조문"][0]["원문 발췌"]


@pytest.mark.parametrize("lang,field,notes,gist,disposition,exemption", [
    ("ko", OUTPUT, "안내", "다른 세입자가 주민등록 전입·확정일자 부여받은 것으로 확인되며 공과금 역시 주민등록 전입내역과 같이 세입자들이 납부하였음",
     "처분청은 청구인이 해당 주택에 2년 이상 실제 거주하지 않았다고 보아 장기보유특별공제를 적용하지 않았습니다", "1세대 1주택 비과세"),
    ("en", "evidence_by_issue", "guidance", "paid the utility bills",
     "tax authority denied the long-term holding deduction", "one-home-per-household exemption"),
])
def test_residence_guidance_distinguishes_decision_and_reply_dates(lang, field, notes, gist, disposition, exemption):
    item, = call(TRANSFER, lang=lang, issues=[{"issue": "양도세 1주택 장특공제"}])[field]
    decision, = [note for note in item[notes] if "조심 2022서2027" in note]
    assert gist in decision and not re.search(cite._CITED_DATE, decision)
    assert disposition in decision
    reply, = [note for note in item[notes] if "서면4팀-797(2005. 5. 21.)" in note]
    assert "재산세과-646" in reply and exemption in reply


def test_residence_guidance_quotes_archived_decision_and_cited_reply():
    item, = call(TRANSFER, issues=[{"issue": "양도세 1주택 장특공제"}])[OUTPUT]
    decision = CITATIONS["거주기간 심판례"]
    reply = next(r for r in CITATIONS["질의회신"] if r["문서번호"] == "재산세과-646")
    for number, source in (("조심 2022서2027", decision["요지"]), ("서면4팀-797", reply["인용 본문"])):
        note, = [line for line in item["안내"] if number in line]
        quote, = re.findall("“([^”]+)”", note)
        assert quote in source


@pytest.mark.parametrize("args", [CORPORATE, ACQUISITION])
@pytest.mark.parametrize("lang,field", [("ko", OUTPUT), ("en", "evidence_by_issue")])
def test_only_opted_in_field_changes(args, lang, field):
    base = call(args, lang=lang)
    assert field not in base
    assert call(args, lang=lang, issues=None) == base
    assert call(args, lang=lang, issues=[]) == {**base, field: []}
    name = "취득세 대도시 중과 제외 업종" if args == ACQUISITION else "법인세 가수금 상계"
    result = call(args, lang=lang, issues=[{"issue": name}, {"issue": "매입세액 안분", "fact_date": "2024-12-31"}])
    known, unknown = result.pop(field)
    assert json.dumps(result, ensure_ascii=False) == json.dumps(base, ensure_ascii=False)
    if lang == "en":
        assert not i18n.untranslated_keys([known, unknown])
        ref = known["disputed_facts"][0]["supporting_articles"][0]
        assert ref["source_excerpt"] is None and "source_comparison" in ref
        assert known["fact_date"] is None and known["issue"] == name
        assert unknown["next_call"]["arguments"]["as_of"] == "20241231"
    else:
        assert "표에 없는 쟁점" in unknown["안내"][0] and "law_article" in unknown["안내"][0]
        assert unknown["다툴 사실"] == []
        assert unknown["다음 호출"] == {"도구": "find_article", "인자": {"keyword": "매입세액 안분", "as_of": "20241231"}}


@pytest.mark.parametrize("day", [None, "2023-12-31", "2025-06-21"])
@pytest.mark.parametrize("args,name", [(TRANSFER, "양도세 1주택 장특공제"), (CORPORATE, "법인세 가지급금 인정이자")])
def test_unverified_day_does_not_inherit_an_excerpt_or_required_document(day, args, name):
    facts = facts_for(args, name, day)
    assert facts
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
    {"issue": "인정이자", "tax": 123}, {"issue": "인정이자", "tax": "  "},
])
def test_invalid_issue_is_rejected_by_tool(item):
    with pytest.raises(ToolError):
        call(CORPORATE, issues=[item])


@pytest.mark.parametrize("options", [{}, {"issues": []}])
def test_unknown_argument_lists_all_allowed_arguments(options):
    with pytest.raises(ToolError) as exc:
        call(CORPORATE, issuez=[], **options)
    message = str(exc.value)
    assert "모르는 인자 issuez" in message and "issuez → issues" in message
    allowed = mcp._tool_manager.get_tool("tax_appeal_path").parameters["properties"]
    assert "쓸 수 있는 인자: " + ", ".join(sorted(allowed)) in message


@pytest.mark.parametrize("args,name,day", [
    (CORPORATE, "부가가치세 가수금 상계", "2024-12-31"),
    (CORPORATE, "상속세 가수금 상계", "2024-12-31"),
    (TRANSFER, "토지 장기보유특별공제 보유기간", "2025-06-20"),
    (CORPORATE, "가수금 상계", "2024-12-31"),
    (CORPORATE, "동일인 가수금 상계", "2024-12-31"),
    (CORPORATE, "부가세 법인 가지급금 인정이자", "2024-12-31"),
    (CORPORATE, "상속세 법인 가수금 상계", "2024-12-31"),
    (TRANSFER, "장특공제", "2025-06-20"),
    (TRANSFER, "장기보유특별공제", "2025-06-20"),
    (TRANSFER, "비사업용 토지 장특공제 거주기간", "2025-06-20"),
    (TRANSFER, "토지 장특공제 거주기간", "2025-06-20"),
    (TRANSFER, "비사업용 장특공제 거주기간", "2025-06-20"),
    (TRANSFER, "1세대 2주택 장특공제 거주기간", "2025-06-20"),
    (TRANSFER, "1세대 11주택 장특공제 보유기간", "2025-06-20"),
    (CORPORATE, "가지급금 인정이자 및 1주택 장특공제", "2024-12-31"),
    (CORPORATE, "법인세 가지급금 인정이자 및 1주택 장특공제", "2024-12-31"),
    (ACQUISITION, "가지급금 인정이자", "2024-12-31"),
    ({**ACQUISITION, "local_tax_item": "재산세"}, "대도시 중과 제외 업종", "2024-11-15"),
    (ACQUISITION, "법인세 대도시 중과 제외 업종", "2024-11-15"),
])
def test_out_of_scope_or_ambiguous_issue_offers_lookup_only(args, name, day):
    item, = call(args, issues=[{"issue": name, "fact_date": day}])[OUTPUT]
    assert item["쟁점"] == name and item["다툴 사실"] == [] and "맞춘 표 쟁점" not in item
    assert "맞춘 표 세목" not in item and item["미일치 사유"] in ("세목 불명", "세목 불일치", "표에 없음")
    assert "표에 없는 쟁점" in item["안내"][0]
    assert item["다음 호출"] == {"도구": "find_article", "인자": {"keyword": name, "as_of": day.replace("-", "")}}
    assert item["부칙 확인 호출"] == [{"도구": "article_addenda", "인자": {"event_date": day.replace("-", "")},
                                     "채울 인자": ["law_name", "article"]}]


@pytest.mark.parametrize("args,name,day,tax,topic,articles", [
    (CORPORATE, "법인세 가수금 상계", "2024-12-31", "법인세", "법인세 가지급금 인정이자·지급이자 손금불산입",
     {"법인세법": ["제28조"], "법인세법 시행령": ["제53조", "제89조"], "법인세법 시행규칙": ["제28조", "제43조"]}),
    (ACQUISITION, "대도시 중과 제외 업종", "2024-11-15", "취득세", "취득세 대도시 중과 제외 업종 직접 사용",
     {"지방세법": ["제13조"], "지방세법 시행령": ["제26조"]}),
    (TRANSFER, "양도세 장특공제 거주기간", "2025-06-20", "양도소득세", "1세대 1주택 장기보유특별공제 보유·거주기간",
     {"소득세법": ["제95조"], "소득세법 시행령": ["제159조의4", "제154조"]}),
])
def test_matched_topic_and_addenda_for_each_distinct_article(args, name, day, tax, topic, articles):
    for fact_date in (day, None):
        item, = call(args, issues=[{"issue": name, "fact_date": fact_date}])[OUTPUT]
        assert item["쟁점"] == name and item["맞춘 표 쟁점"] == topic
        assert item["맞춘 표 세목"] == tax
        assert "미일치 사유" not in item
        assert "부칙 적용례·경과조치는 article_addenda(law_name, article, event_date)로 별도 확인" in item["안내"][-1]
        expected = sorted((law, number) for law, numbers in articles.items() for number in numbers)
        calls = item["부칙 확인 호출"]
        assert sorted((c["인자"]["law_name"], c["인자"]["article"]) for c in calls) == expected
        for c in calls:
            assert c["도구"] == "article_addenda" and "as_of" not in c["인자"]
            if fact_date:
                assert c["인자"]["event_date"] == fact_date.replace("-", "") and "채울 인자" not in c
            else:
                assert "event_date" not in c["인자"] and c["채울 인자"] == ["event_date (사실 기준일 YYYYMMDD)"]


@pytest.mark.parametrize("args,issue,numbers", [
    (CORPORATE, "법인세 인정이자", ["법인세과-476"]),
    (TRANSFER, "양도소득세 1세대 1주택 장특공제", ["부동산거래관리과-0631", "재산세과-646"]),
])
def test_guidance_quotes_recorded_rulings(args, issue, numbers):
    summaries = {r["문서번호"]: r["요지"] for r in CITATIONS["질의회신"]}
    item, = call(args, issues=[{"issue": issue}])[OUTPUT]
    for number in numbers:
        assert any(number in note and summaries[number] in note for note in item["안내"])


def test_corporate_interest_in_an_issue_sentence_keeps_the_match():
    issue = "법인세의 인정이자 계산에서 따질 사실"
    item, = call(CORPORATE, issues=[{"issue": issue}])[OUTPUT]
    assert item["맞춘 표 세목"] == "법인세" and item["다툴 사실"]


@pytest.mark.parametrize("args,issue,day,matched", [
    (CORPORATE, "Corporate tax: Related-party loan deemed interest", "2024-12-31", "Corporate tax"),
    (CORPORATE, "corporate income tax imputed interest", "2024-12-31", "Corporate tax"),
    (TRANSFER, "capital gains tax long-term holding deduction residence period", "2025-06-20", "one home per household"),
    (ACQUISITION, "acquisition tax metropolitan surtax excluded industry direct use", "2024-11-15", "Acquisition tax"),
])
def test_english_checklists_translate_labels_values_and_guidance(args, issue, day, matched):
    item, = call(args, lang="en", issues=[{"issue": issue, "fact_date": day}])["evidence_by_issue"]
    assert item["issue"] == issue and matched in item["matched_topic"]
    assert "article_addenda" in item["guidance"][-1] and "transitional provisions" in item["guidance"][-1]
    assert all("도구" not in c and c["arguments"]["event_date"] == day.replace("-", "") for c in item["addenda_calls"])
    notes = " ".join(item["guidance"])
    if args == CORPORATE:
        assert "법인세과-476" in notes and "daily balances" in notes and "entire business year" in notes
    if args == TRANSFER:
        assert "부동산거래관리과-0631" in notes and "재산세과-646" in notes and "actual residence" in notes
        examples = item["disputed_facts"][1]["supporting_documents"]
        assert any("other tenants" in d["document"].lower() and "who paid the utility bills" in d["document"] for d in examples)
        assert all("no such entries" not in d["document"] for d in examples)
        assert not re.search(r"card|school", str(examples), re.I)
    if args == ACQUISITION:
        industry, *_, registration = item["disputed_facts"]
        assert any("software business under Article 2, subparagraph 3 of the Software Promotion Act" in d["document"]
                   for d in industry["supporting_documents"])
        assert "head office" in registration["fact"] and "corporate registration" in registration["supporting_documents"][0]["document"]
    assert not re.search("[가-힣]", re.sub("법인세과-476|부동산거래관리과-0631|재산세과-646|서면4팀-797|조심 2022서2027", "", notes))
    categories = set()
    for fact in item["disputed_facts"]:
        assert not re.search("[가-힣]", fact["fact"])
        for doc in fact["supporting_documents"]:
            assert not re.search("[가-힣]", doc["document"])
            categories.add(doc["category"])
        for ref in fact["supporting_articles"]:
            assert "제" in ref["article"]
            if ref["source_excerpt"] is None:
                assert ref["source_comparison"] == "not_checked" and "no excerpt" in ref["reason"]
            else:
                assert ref["source_comparison"] == "checked" and re.search("[가-힣]", ref["source_excerpt"])
    assert categories == ({"statutory_requirement", "practical_example"} if args == CORPORATE else {"practical_example"})


@pytest.mark.parametrize("day,reason", [(None, "no fact date"), ("2025-01-01", "outside the recorded range")])
def test_english_unverified_and_unknown_guidance_preserves_lookup_arguments(day, reason):
    items = [{"tax": "corporate tax", "issue": "가지급금", "fact_date": day}, {"issue": "법인", "fact_date": day}]
    known, unknown = call(CORPORATE, lang="en", issues=items)["evidence_by_issue"]
    ref = known["disputed_facts"][0]["supporting_articles"][0]
    assert reason in ref["reason"] and ref["source_comparison"] == "not_checked"
    assert "No matching checklist" in unknown["guidance"][0] and "law_article" in unknown["guidance"][0]
    assert unknown["issue"] == unknown["next_call"]["arguments"]["keyword"] == "법인"
    if day is None:
        assert ref["next_call"]["arguments_to_fill"] == ["as_of (fact date, YYYYMMDD)"]
        assert unknown["addenda_calls"][0]["arguments_to_fill"] == ["law_name", "article", "event_date (fact date, YYYYMMDD)"]
    assert i18n.localize({"사실": "함", "종류": "실무 예시"}) == {"facts_found": "함", "kind": "실무 예시"}


def assert_no_checklist(item, reason, issue, day):
    assert item["미일치 사유"] == reason
    assert item["다툴 사실"] == [] and "맞춘 표 세목" not in item and "맞춘 표 쟁점" not in item
    assert '"원문 대조": "함"' not in json.dumps(item, ensure_ascii=False)
    assert "표에 없는 쟁점" in item["안내"][0]
    assert item["다음 호출"] == {"도구": "find_article", "인자": {"keyword": issue, "as_of": day.replace("-", "")}}


@pytest.mark.parametrize("tax", ["부가가치세", "상속세", "증여세", "종합소득세"])
@pytest.mark.parametrize("issue", ["가수금 상계", "가지급금", "가지급금 인정이자"])
def test_advances_do_not_cross_national_taxes(tax, issue):
    name = f"{tax} {issue}"
    item, = call(CORPORATE, issues=[{"issue": name, "fact_date": "2024-12-31"}])[OUTPUT]
    assert_no_checklist(item, "표에 없음", name, "2024-12-31")


@pytest.mark.parametrize("tax,system", [("등록면허세", "지방세"), ("재산세", "지방세"), ("종합부동산세", "국세")])
@pytest.mark.parametrize("issue", ["대도시 중과", "직접 사용", "대도시 중과 제외 업종 직접 사용"])
def test_metropolitan_surtax_requires_acquisition_tax(tax, system, issue):
    item, = call(BASE, tax_system=system, issues=[{"tax": tax, "issue": issue, "fact_date": "2024-11-15"}])[OUTPUT]
    assert_no_checklist(item, "표에 없음", issue, "2024-11-15")


@pytest.mark.parametrize("tax,subject", [("양도소득세", "토지"), ("양도소득세", "비사업용 토지"),
                                         ("상속세", "1세대 1주택"), ("증여세", "1세대 1주택")])
@pytest.mark.parametrize("term", ["장기보유", "보유기간", "거주기간"])
def test_housing_checklist_requires_tax_and_residential_subject(tax, subject, term):
    issue = f"{subject} 장기보유특별공제 {term}"
    item, = call(TRANSFER, issues=[{"tax": tax, "issue": issue, "fact_date": "2025-06-20"}])[OUTPUT]
    assert_no_checklist(item, "표에 없음", issue, "2025-06-20")


@pytest.mark.parametrize("args,issue,reason", [
    (CORPORATE, {"issue": "법인세 1주택 장기보유특별공제 거주기간"}, "표에 없음"),
    (ACQUISITION, {"issue": "인정이자"}, "표에 없음"),
    (CORPORATE, {"issue": "가지급금 인정이자"}, "세목 불명"),
    (CORPORATE, {"issue": "법인 가수금 상계"}, "세목 불명"),
    (TRANSFER, {"issue": "1세대 1주택 장기보유특별공제 거주기간"}, "세목 불명"),
    ({**BASE, "tax_system": "지방세", "local_tax_scope": "특별시세"}, {"issue": "대도시 중과 제외 업종"}, "세목 불명"),
    (CORPORATE, {"issue": "법인세·부가가치세 가지급금 인정이자"}, "세목 불일치"),
    (CORPORATE, {"tax": "법인세", "issue": "부가가치세 가수금 상계"}, "세목 불일치"),
    (ACQUISITION, {"tax": "재산세", "issue": "취득세 대도시 중과 제외 업종"}, "세목 불일치"),
    (ACQUISITION, {"issue": "등록면허세 대도시 중과 제외 업종"}, "세목 불일치"),
    (CORPORATE, {"tax": "취득세", "issue": "대도시 중과 제외 업종"}, "세목 불일치"),
    (CORPORATE, {"tax": "세목 미상", "issue": "법인세 가지급금"}, "세목 불명"),
    (TRANSFER, {"tax": "양도세", "issue": "1세대 11주택 장특공제 거주기간"}, "표에 없음"),
])
def test_missing_conflicting_and_unlisted_pairs(args, issue, reason):
    day = "2024-12-31"
    item, = call(args, issues=[{**issue, "fact_date": day}])[OUTPUT]
    assert_no_checklist(item, reason, issue["issue"], day)


@pytest.mark.parametrize("issue,tax,reason", [
    ("VAT related-party loan deemed interest", None, "not in checklist"),
    ("private imputed interest", None, "unknown tax"),
    ("imputed interest", None, "unknown tax"),
    ("VAT / corporate tax imputed interest", None, "tax mismatch"),
    ("value-added tax deemed interest", "Corporate tax", "tax mismatch"),
    ("capital gains tax long-term holding deduction residence period", "gift tax", "tax mismatch"),
    ("land long-term holding deduction residence period", "capital gains tax", "not in checklist"),
])
def test_english_unmatched_pairs(issue, tax, reason):
    item, = call(BASE, lang="en", issues=[{"tax": tax, "issue": issue, "fact_date": "2024-12-31"}])["evidence_by_issue"]
    assert item["unmatched_reason"] == reason and item["disputed_facts"] == []
    assert "matched_tax" not in item and "matched_topic" not in item
    assert '"source_comparison": "checked"' not in json.dumps(item)
    assert item["next_call"] == {"tool": "find_article", "arguments": {"keyword": issue, "as_of": "20241231"}}


def test_each_issue_resolves_its_own_tax():
    issues = [{"tax": "corporate tax", "issue": "imputed interest"},
              {"issue": "capital gains tax long-term holding deduction residence period"},
              {"issue": "imputed interest"}]
    corp, transfer, missing = call(BASE, issues=issues, lang="en")["evidence_by_issue"]
    assert (corp["matched_tax"], transfer["matched_tax"]) == ("corporate tax", "capital gains tax")
    assert missing["unmatched_reason"] == "unknown tax"


def test_disposition_tax_is_a_fallback_and_must_agree():
    # 공개 도구의 처분 종류에는 아직 세목명이 없다. 판별 경로에는 처분 내용을 그대로 전달한다.
    for issue, disposition, expected in [
        ({"issue": "가지급금"}, "법인세 경정 고지", "법인세"),
        ({"issue": "법인세 가지급금"}, "법인세 고지", "법인세"),
        ({"tax": "법인세", "issue": "가지급금"}, "부가가치세 고지", "세목 불일치"),
        ({"issue": "법인세 가지급금"}, "부가가치세 고지", "세목 불일치"),
        ({"issue": "가지급금"}, "법인세 및 부가가치세 경정", "세목 불일치"),
    ]:
        item, = appeal_evidence.evidence_by_issue([issue], disposition=disposition)
        assert item.get("맞춘 표 세목", item.get("미일치 사유")) == expected


def test_same_alias_in_another_tax_does_not_compete(monkeypatch):
    by_tax = appeal_evidence._table()
    query = "가수금 상계"
    row = {"세목": "부가가치세", "표 쟁점": "추가 쟁점", "별칭": [query], "핵심어": []}
    monkeypatch.setitem(by_tax, "부가가치세", [row])
    assert appeal_evidence._matched_topic("법인세", query)["세목"] == "법인세"
    assert appeal_evidence._matched_topic("부가가치세", query) == row
    monkeypatch.setitem(by_tax, "부가가치세", [row, {**row, "표 쟁점": "다른 쟁점"}])
    assert appeal_evidence._matched_topic("부가가치세", query) is None


def test_table_keys_are_unique_and_resolve_from_their_names():
    for tax, rows in appeal_evidence._table().items():
        assert len({row["표 쟁점"] for row in rows}) == len(rows)
        for row in rows:
            issue = appeal_evidence.AppealIssue(tax=tax, issue=row["표 쟁점"])
            system = next(system for system, names in appeal_evidence._TAX_NAMES.items() if tax in names)
            item, = appeal_evidence.evidence_by_issue([issue], tax_system=system)
            assert (item["맞춘 표 세목"], item["맞춘 표 쟁점"]) == (tax, row["표 쟁점"])


@pytest.mark.parametrize("args,issue,plain", [
    (TRANSFER, "양도소득세 1세대 1주택 장기보유특별공제 소득세법 제95조제2항", "양도세 1세대1주택 장특공제"),
    (TRANSFER, "양도세 1세대1주택 장특공제 소득세법 제95조", "양도세 1세대1주택 장특공제"),
    (TRANSFER, "양도소득세 1세대 1주택 거주기간 재산세과-646", "양도세 1세대1주택 장특공제"),
    (CORPORATE, "법인세 가지급금 인정이자 소득세과-1234", "법인세 인정이자"),
    (CORPORATE, "법인세 가지급금 인정이자 상속세및증여세법 제45조의5와 구별", "법인세 인정이자"),
    (TRANSFER, "양도소득세 장특공제 거주기간 소득세법 시행령 제159조의4", "양도세 1세대1주택 장특공제"),
    (CORPORATE, "법인세 인정이자 「상속세 및 증여세법 시행규칙」 제1조", "법인세 인정이자"),
    (CORPORATE, "법인세 가지급금 상속세 및 증여세법 시행령 제1조", "법인세 가지급금"),
    (CORPORATE, "관세사가 확인한 법인세 인정이자", "법인세 인정이자"),
    (CORPORATE, "부가가치세과 상속증여세과 소득세국 국세청의 법인세 인정이자", "법인세 인정이자"),
    (ACQUISITION, "취득세 대도시 중과 직접 사용 재산세과", "취득세 대도시 중과 직접 사용"),
    (CORPORATE, "법인세 가지급금 인정이자 소득세관리과", "법인세 인정이자"),
])
def test_references_preserve_the_checklist_and_original_issue(args, issue, plain):
    actual, expected = call(args, issues=[{"issue": text, "fact_date": "2025-06-10"}
                                          for text in (issue, plain)])[OUTPUT]
    assert expected["맞춘 표 쟁점"] and expected["다툴 사실"]
    assert actual == {**expected, "쟁점": issue}


@pytest.mark.parametrize("tax,issue,expected", [
    ("법인세법", "가지급금 인정이자", "법인세"),
    ("양도소득세법", "1세대1주택 장특공제", "양도소득세"),
    ("「법인세법 시행령」", "인정이자", "법인세"),
    (None, "양도세 1세대1주택 거주기간", "양도소득세"),
    (None, "capital gains tax residence period for one home per household", "양도소득세"),
])
def test_explicit_law_titles_and_residence_shorthand(tax, issue, expected):
    item, = call(BASE, issues=[{"tax": tax, "issue": issue}])[OUTPUT]
    assert item["맞춘 표 세목"] == expected and item["다툴 사실"]


@pytest.mark.parametrize("issue", [
    "소득세법 시행규칙 제1조 가지급금", "재산세과-646 1세대 1주택 거주기간",
    "관세사 인정이자", "「상속세 및 증여세법」 인정이자",
])
def test_reference_alone_cannot_supply_the_tax(issue):
    item, = call(BASE, issues=[{"issue": issue}])[OUTPUT]
    assert item["미일치 사유"] == "세목 불명" and item["다툴 사실"] == []


@pytest.mark.parametrize("issue", ["양도세 1세대1주택 비과세 거주기간", "양도세 11세대 1주택 거주기간",
                                   "capital gains tax one home per household exemption residence period"])
def test_residence_shorthand_stays_within_the_deduction(issue):
    item, = call(TRANSFER, issues=[{"issue": issue}])[OUTPUT]
    assert item["미일치 사유"] == "표에 없음" and item["다툴 사실"] == []


@pytest.mark.parametrize("lang", ["ko", "en"])
def test_each_unmatched_reason_explains_the_next_action(lang):
    unknown, mismatch, unlisted = call(BASE, lang=lang, issues=[
        {"issue": "가지급금"}, {"tax": "법인세법", "issue": "부가가치세 가지급금 소득세법 제95조"},
        {"issue": "부가가치세 가지급금"},
    ])[OUTPUT if lang == "ko" else "evidence_by_issue"]
    if lang == "ko":
        assert unknown["미일치 사유"] == "세목 불명" and '{"tax": "법인세"}' in unknown["안내"][0]
        assert mismatch["미일치 사유"] == "세목 불일치"
        assert "법인세, 부가가치세" in " ".join(mismatch["안내"]) and "소득세" not in " ".join(mismatch["안내"])
        assert unlisted["미일치 사유"] == "표에 없음" and "find_article" in unlisted["안내"][0]
    else:
        assert unknown["unmatched_reason"] == "unknown tax" and '{"tax": "corporate tax"}' in unknown["guidance"][0]
        assert mismatch["unmatched_reason"] == "tax mismatch"
        assert "corporate tax, value added tax" in " ".join(mismatch["guidance"])
        assert not re.search("[가-힣]", str(mismatch["guidance"]))
        assert unlisted["unmatched_reason"] == "not in checklist" and "find_article" in unlisted["guidance"][0]


@pytest.mark.parametrize("lang,issue", [("ko", "취득세 대도시 중과"), ("en", "acquisition tax metropolitan surtax")])
def test_broad_metropolitan_surtax_in_acquisition_checklist(lang, issue):
    item, = call(ACQUISITION, lang=lang, issues=[{"issue": issue}])[OUTPUT if lang == "ko" else "evidence_by_issue"]
    if lang == "ko":
        assert item["맞춘 표 세목"] == "취득세" and item["다툴 사실"]
        assert "제외 업종 직접 사용" in item["맞춘 표 쟁점"]
    else:
        assert item["matched_tax"] == "acquisition tax" and item["disputed_facts"]
        assert "direct use" in item["matched_topic"]


def test_direct_use_period_question_starts_at_the_recorded_acquisition_date():
    facts = facts_for(ACQUISITION, "취득세 대도시 중과 직접 사용", "2024-11-15")
    period, = [fact for fact in facts if fact["근거 조문"][0]["조문"] == "지방세법 제13조제3항제2호"]
    start = "부동산 취득일부터"
    assert period["사실"].startswith(start)
    excerpt = period["근거 조문"][0]["원문 발췌"]
    assert f"가. {start} 2년 이상" in excerpt and f"나. {start} 2년 이상" in excerpt


@pytest.mark.parametrize("args,tax,issue,expected", [
    (BASE, None, "법인세법 가지급금 인정이자", "법인세"),
    (BASE, None, "「법인세법」 제52조 인정이자", "법인세"),
    (BASE, None, "인정이자 「법인세법」 제52조", "법인세"),
    (BASE, None, "양도소득세법상 1세대 1주택 장기보유특별공제", "양도소득세"),
    (BASE, None, "「소득세법」 제95조 1세대 1주택 거주기간", "양도소득세"),
    (BASE, None, "소득세법상 양도소득세 1주택 장특공제", "양도소득세"),
    (BASE, "소득세법", "양도세 1주택 장특공제", "양도소득세"),
    (BASE, "소득세법", "1세대 1주택 장기보유 특별공제", "양도소득세"),
    (BASE, "소득세법", "1세대 1주택 거주기간 「소득세법」 제95조", "양도소득세"),
    (ACQUISITION, None, "지방세법상 대도시 중과 제외 업종", "취득세"),
    (BASE, None, "서면법규법인세과-123 양도소득세 1주택 장특공제", "양도소득세"),
    (BASE, None, "법규법인세과 2020-123 양도소득세 1주택 장특공제", "양도소득세"),
    (BASE, None, "법인세법상 인정이자 서면법규소득세과-2020-123", "법인세"),
    (BASE, None, "법인세 가지급금 법규소득세과 2020-123", "법인세"),
    (BASE, None, "소득세법 시행령 가지급금 인정이자 법인세", "법인세"),
])
def test_issue_law_and_tax_identify_the_same_checklist(args, tax, issue, expected):
    item, = call(args, issues=[{"issue": issue, "tax": tax}])[OUTPUT]
    assert item["맞춘 표 세목"] == expected and item["다툴 사실"]
    assert item["쟁점"] == issue


@pytest.mark.parametrize("tax,issue,reason", [
    ("소득세법", "종합소득세 필요경비", "표에 없음"),
    (None, "소득세법 종합소득 필요경비", "표에 없음"),
    ("상속세및증여세법", "상속세 신고", "표에 없음"),
    (None, "상속세및증여세법 증여세 신고", "표에 없음"),
    (None, "「상속세 및 증여세법」 상속재산 평가", "표에 없음"),
    ("상속세 및 증여세법", "증여재산 평가", "표에 없음"),
    (None, "소득세법 제95조의2 1세대 1주택 거주기간", "세목 불명"),
    (None, "서면법규법인세과-123 인정이자", "세목 불명"),
    (None, "법규법인세과 2020-123 인정이자", "세목 불명"),
    (None, "법인세법 부가가치세 가지급금 인정이자", "세목 불일치"),
    ("부가가치세", "「법인세법」 제52조 가지급금 인정이자", "세목 불일치"),
    (None, "법인세법 소득세법 가지급금 인정이자", "세목 불일치"),
    (None, "소득세법상 법인세 가지급금 인정이자", "세목 불일치"),
    ("소득세법", "양도소득세 및 종합소득세 1주택 장특공제", "세목 불일치"),
    (None, "상속세및증여세법 상속세 및 증여세", "세목 불일치"),
    (None, "지방세법 법인세 인정이자", "세목 불일치"),
])
def test_law_scope_and_document_numbers_do_not_supply_a_wrong_checklist(tax, issue, reason):
    day = "2025-06-20"
    item, = call(BASE, issues=[{"issue": issue, "tax": tax, "fact_date": day}])[OUTPUT]
    assert_no_checklist(item, reason, issue, day)


@pytest.mark.parametrize("lang,field,notes,scope", [
    ("ko", OUTPUT, "안내", "비과세 판정 사례"),
    ("en", "evidence_by_issue", "guidance", "one-home-per-household exemption"),
])
def test_transfer_rulings_identify_the_exemption_before_the_summaries(lang, field, notes, scope):
    item, = call(TRANSFER, lang=lang, issues=[{"issue": "양도세 1주택 장특공제"}])[field]
    guidance, first, second, *_ = item[notes]
    assert scope in guidance
    assert "부동산거래관리과-0631" in first and "재산세과-646" in second
