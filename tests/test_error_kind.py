"""도구 응답의 오류 원인과 한국어·영어 칸을 실제 MCP 호출로 확인한다."""
import asyncio
import json
import urllib.error
import urllib.request

import pytest

from korean_tax_mcp import net, ntis
from korean_tax_mcp.server import mcp

# SDK 인자 검사를 통과하는 입력으로 각 도구의 오류 분기를 부른다.
CASES = {
    "search_tax_rulings": ({"query": "부가가치세"}, "조회 실패"),
    "search_rulings_by_issue": ({"issues": []}, "입력"),
    "search_tribunal_decisions": ({"query": "부가가치세"}, "조회 실패"),
    "get_tribunal_decision": ({"id": "abc"}, "입력"),
    "get_tax_ruling": ({"id": "abc"}, "입력"),
    "rulings_by_article": ({"law_name": "법인세법", "article": "x1"}, "입력"),
    "basic_rules": ({"law_name": "법인세법", "article": "x1"}, "입력"),
    "execution_standards": ({"law_name": "법인세법", "article": "x1"}, "입력"),
    "law_article": ({"law_name": "법인세법", "article": "제1조"}, "조회 실패"),
    "find_article": ({"keyword": ""}, "입력"),
    "compare_outcomes": ({"issue": ""}, "입력"),
    "compare_with_case": ({"facts": "", "our_view": ""}, "입력"),
    "research_issue": ({"law_name": "법인세법", "article": "제1조", "period": "?"}, "입력"),
    "verify_citations": ({"text": "", "as_of": "?"}, "입력"),
    "build_tax_memo": ({"structure": "{", "check_only": True}, "입력"),
    "tax_treaty": ({"country": "미국", "article": "x1"}, "입력"),
    "search_nts_publications": ({"query": "부가가치세"}, "조회 실패"),
    "search_local_documents": ({"query": "부가가치세"}, "조회 실패"),
    "timing_rules": ({"tax": "국징"}, "범위 밖"),
    "interest_income_guide": ({"payment_date": "?"}, "입력"),
    "transfer_pricing_guide": ({"transaction": "재화", "facts": {"unknown": True}}, "입력"),
    "sme_tax_incentives_guide": ({"founded_on": "?"}, "입력"),
    "vat_exempt_zero_rate_guide": ({"supply_date": "?"}, "입력"),
    "pension_income_guide": ({"receipt_date": "?"}, "입력"),
    "rnd_credit_requirements_guide": ({"year": 2022, "fiscal_start_month": 13}, "입력"),
    "family_business_succession_guide": ({"inheritance_date": "?"}, "입력"),
    "business_income_guide": ({"year": 2015}, "범위 밖"),
    "employment_credit_requirements_guide": ({"year": 2029}, "범위 밖"),
    "one_house_exemption_guide": ({"transfer_date": "?"}, "입력"),
    "wage_income_guide": ({"year": 2030}, "범위 밖"),
    "tax_crime_guide": ({"act_date": "?"}, "입력"),
    "retirement_income_guide": ({"retirement_date": "?"}, "입력"),
    "tax_crime_procedure_guide": ({"decision_date": "?"}, "입력"),
    "nominee_trust_guide": ({"registration_date": "?"}, "입력"),
    "other_income_guide": ({"date": "?"}, "입력"),
    "sponsorship_payment_guide": ({"payment_date": "?"}, "입력"),
    "transfer_pricing_report": ({"section": "?"}, "입력"),
    "transfer_pricing_far": ({"parties": {"회사": {}}}, "입력"),
    "transfer_pricing_cases": ({"issue": "?"}, "입력"),
    "tp_comparability_review": ({"tested": {}, "candidates": [{}]}, "입력"),
    "oecd_tp_guidelines": ({"paragraph": "?"}, "입력"),
    "treaty_withholding_rates": ({"country": "미국"}, "조회 실패"),
    "search_forms": ({"query": "법인세"}, "조회 실패"),
    "article_history": ({"law_name": "법인세법", "article": "x1"}, "입력"),
    "article_addenda": ({"law_name": "법인세법"}, "입력"),
    "verify_statement": ({"law_name": "법인세법", "article": "제1조", "statement": "", "as_of": "?"}, "입력"),
    "judge_options": ({"statements": ""}, "입력"),
    "permanent_establishment_guide": ({"year": 2030}, "범위 밖"),
    "royalty_withholding_guide": ({"payment_date": "?"}, "입력"),
    "interest_withholding_guide": ({"payment_date": "?"}, "입력"),
    "dividend_income_guide": ({"date": "?"}, "입력"),
    "corporate_residence_guide": ({"year": 2030}, "범위 밖"),
    "domestic_source_income_guide": ({"year": 2030, "income_kind": "이자"}, "범위 밖"),
    "substance_attribution_guide": ({"year": 2030, "scenario": "차명재산"}, "범위 밖"),
    "cfc_requirements_guide": ({"year": 2030}, "범위 밖"),
    "exit_tax_requirements_guide": ({"departure_date": "?"}, "입력"),
    "foreign_gift_requirements_guide": ({"gift_date": "?"}, "입력"),
    "foreign_asset_transfer_guide": ({"transfer_date": "?"}, "입력"),
    "foreign_resident_scope_guide": ({"tax_year": 1900}, "범위 밖"),
    "offshore_case_guide": ({"year": 2030, "actor": "개인"}, "범위 밖"),
    "treaty_benefit_guide": ({"payment_date": "?", "recipient": "외국법인"}, "입력"),
    "global_minimum_tax_scope": ({"fiscal_year_start": "?"}, "입력"),
    "related_party_interest_guide": ({"year": 2030}, "범위 밖"),
    "foreign_pass_through_entity_guide": ({"date": "?"}, "입력"),
    "acquisition_surcharge_guide": ({"acquisition_date": "?", "case": "다주택"}, "입력"),
    "tp_special_transactions_guide": ({"kind": "상계거래", "base_date": "?"}, "입력"),
    "tp_adjustment_followup_guide": ({"start_date": "?"}, "입력"),
    "local_business_tax_guide": ({"kind": "종업원분", "pay_month": "?"}, "입력"),
    "majority_shareholder_acquisition_guide": ({"acquired_on": "?"}, "입력"),
    "local_tax_relief_guide": ({"acquisition_date": "?"}, "입력"),
}

# 아래 도구에서는 인자 검증만으로 최상위 error 사전을 만들 수 없다.
NO_ERROR_RESULT = {
    "tax_appeal_path": "부족한 사실은 상태·필요 사실로 돌려준다. 연혁 조회 상한은 별도 시험한다.",
    "correction_claim_deadline": "부족한 사실은 확인 필요 목록으로 돌려준다.",
    "tax_audit_procedure_check": "쟁점별 판정과 추가 필요 사실을 돌려준다.",
    "residency_check": "거주자 판정과 판단 보류 사유를 돌려준다.",
    "residency_report": "보고서 생성 실패에도 거주자 판정을 함께 돌려준다.",
    "casebook_search": "SDK가 분야를 제한하며 일치하는 사례가 없으면 빈 검색 결과를 돌려준다.",
    "tax_memo_guide": "SDK가 허용한 두 언어 모두 작성 지침이 있다.",
}


def test_registered_tools_have_an_error_case_or_reason():
    names = {tool.name for tool in asyncio.run(mcp.list_tools())}
    assert CASES.keys().isdisjoint(NO_ERROR_RESULT)
    assert names == CASES.keys() | NO_ERROR_RESULT.keys()


@pytest.fixture
def offline(monkeypatch, tmp_path, clear_setting):
    def refused(*args, **kwargs):
        raise urllib.error.URLError(ConnectionRefusedError("offline"))

    monkeypatch.setattr(urllib.request, "urlopen", refused)
    monkeypatch.setattr(ntis, "CACHE", tmp_path / "ntis")
    for name in ("KOREAN_TAX_MCP_SOLAR_BASE_URL", "KOREAN_TAX_MCP_DOCS"):
        clear_setting(name)
    for name in ("LAW_OC", "UPSTAGE_API_KEY"):
        monkeypatch.delenv(name, raising=False)
    net.reset()
    yield
    net.reset()


def call(name, arguments):
    response = asyncio.run(mcp.call_tool(name, arguments))
    return json.loads(response.content[0].text)


@pytest.mark.parametrize("name", CASES)
@pytest.mark.parametrize(("lang", "key"), [("ko", "오류 종류"), ("en", "error_kind")])
def test_tool_error_response(name, lang, key, offline):
    args, expected = CASES[name]
    result = call(name, {**args, "lang": lang})
    assert result.get("error")
    assert result[key] == expected
    assert "오류 안내" not in result and "error_hint" not in result


def test_budget_error(offline, monkeypatch):
    def exhausted(*args, **kwargs):
        raise net.BudgetExceeded(5)

    monkeypatch.setattr(urllib.request, "urlopen", exhausted)
    result = call("search_forms", {"query": "신고"})
    assert result == {"error": str(net.BudgetExceeded(5)), "오류 종류": "시간 초과"}


@pytest.mark.parametrize("name", NO_ERROR_RESULT)
def test_schema_errors_precede_the_tool(name, offline):
    from mcp.server.mcpserver.exceptions import ToolError

    with pytest.raises(ToolError, match="모르는 인자"):
        asyncio.run(mcp.call_tool(name, {"unknown_argument": True}))


def test_validation_branches_behind_schema():
    from korean_tax_mcp.server import casebook_search, tax_memo_guide

    assert casebook_search("소득", area="없는 분야", lang="en")["error_kind"] == "입력"
    assert tax_memo_guide(lang="unknown")["오류 종류"] == "입력"


@pytest.mark.parametrize("kind", [None, "unknown"])
def test_runtime_rejects_unclassified_errors(kind):
    from mcp.server.mcpserver.exceptions import ToolError

    from korean_tax_mcp.server_runtime import TaxServer

    server = TaxServer("test")

    def broken() -> dict:
        result = {"error": "조회 오류"}
        if kind is not None:
            result["오류 종류"] = kind
        return result

    server.add_tool(broken)
    with pytest.raises(ToolError, match="오류 종류"):
        asyncio.run(server.call_tool("broken", {}))


def test_source_decode_error(offline, monkeypatch):
    from io import BytesIO

    monkeypatch.setenv("LAW_OC", "test")
    monkeypatch.setattr(urllib.request, "urlopen", lambda *args, **kwargs: BytesIO(b"invalid JSON"))
    result = call("article_history", {"law_name": "법인세법", "article": "제1조"})
    assert result["오류 종류"] == "조회 실패"


def test_citation_search_over_page_limit_is_out_of_scope(monkeypatch):
    from korean_tax_mcp.errors import ClassifiedValueError

    def collection(query, kinds, tax, sort, n, *, offset):
        rows = [{"DOC_ID": str(i), "NTST_DCM_DSCM_CNTN": f"예시-{i}"} for i in range(offset, offset + n)]
        return [{"collectionName": ntis.KINDS[kinds[0]], "totalCount": 151, "resultList": rows}]

    monkeypatch.setattr(ntis, "_search_collections", collection)
    with pytest.raises(ClassifiedValueError) as caught:
        ntis.citation_candidates("예시")
    assert (str(caught.value), caught.value.kind) == ("검색 결과가 조회 상한을 넘음", "범위 밖")


def test_ruling_search_invalid_tax_is_input():
    from korean_tax_mcp.tools import rulings

    expected = {"error": f"tax는 {rulings.TAXES} 중 하나", "오류 종류": "입력"}
    assert rulings.search_tax_rulings("예시", tax="미등록") == expected
    assert rulings.search_rulings_by_issue(["예시"], tax="미등록") == expected


def test_runtime_preserves_unclassified_error_in_production(monkeypatch, capsys):
    from korean_tax_mcp.server_runtime import TaxServer

    monkeypatch.delenv("KOREAN_TAX_MCP_STRICT_ERROR_KIND", raising=False)
    server = TaxServer("test")

    def broken() -> dict:
        return {"error": "원천 응답을 읽을 수 없습니다", "단계": "본문"}

    server.add_tool(broken)
    response = asyncio.run(server.call_tool("broken", {}))
    assert not response.is_error
    assert json.loads(response.content[0].text) == broken()
    if response.structured_content is not None:
        assert response.structured_content == broken()
    assert capsys.readouterr().err.splitlines() == ["broken 도구 오류에 올바른 오류 종류 칸이 필요합니다"]


@pytest.mark.parametrize("strict", [True, False])
def test_unexpected_exception_warning(strict, monkeypatch, capsys):
    from korean_tax_mcp.errors import exception_kind

    if not strict:
        monkeypatch.delenv("KOREAN_TAX_MCP_STRICT_ERROR_KIND")
    assert exception_kind(KeyError("내부 상세")) == "조회 실패"
    warning = capsys.readouterr().err
    assert ("KeyError" in warning) is strict
    assert "내부 상세" not in warning


def test_find_article_missing_key_contract(offline):
    result = call("find_article", {"keyword": "소득"})
    assert result["다음 단계"] == "https://open.law.go.kr 에서 무료 OC 키 신청 후 환경변수 LAW_OC로 설정"
    assert result["오류 종류"] == "조회 실패"


@pytest.mark.parametrize(("exception", "wording", "kind"), [
    (net.BudgetExceeded(5), "시간 예산(5초)", "시간 초과"),
    (net.Unreachable("law", "timeout", 1), "제한 시간 안에 응답하지 않았습니다(", "시간 초과"),
    (net.Unreachable("law", "refused", 1), "연결을 거부했습니다(", "조회 실패"),
    (net.CallBudgetExceeded(1, 1), "조회 상한 도달 (상한 1회, 사용 1회)", "조회 상한"),
])
def test_interrupted_delegation_contract(drf, exception, wording, kind):
    def interrupted(*args):
        raise exception

    drf.edition("소득세법")
    drf.article_response = interrupted
    result = call("law_article", {"law_name": "소득세법", "article": "제1조", "as_of": "20260101",
                                  "with_delegation": True})
    assert wording in result["error"] == str(exception)
    assert result["오류 종류"] == kind


def test_missing_article_or_law_is_input(drf):
    from korean_tax_mcp import server

    drf.edition("예시법")
    drf.document("1")
    drf.admrul()
    results = [
        server.find_article("없는말", "예시법", as_of="20260101"),
        server.find_article("단어", "없는법", as_of="20260101"),
        server.article_history("없는법", "제1조"),
        server.article_addenda("없는법", "제1조"),
        server.article_addenda("없는법", "제1조", event_date="20260101"),
        server.law_article("예시법", "별표 99", as_of="20260101"),
        server.verify_statement("본문", "예시법", "제99조", as_of="20260101"),
        server.judge_options(statements="본문", law_name="예시법", articles=["제99조"], as_of="20260101"),
    ]
    assert results[0]["error"] == "일치하는 조문 없음 — 키워드를 줄이거나 다른 말로"
    assert results[1]["error"] == "법령을 찾지 못함 — law_name 확인"
    for result in results:
        assert result["오류 종류"] == "입력", result.get("error")


def test_call_limit_english_hint(offline, monkeypatch):
    def blocked(*args, **kwargs):
        raise net.CallBudgetExceeded(1, 1)

    monkeypatch.setattr(urllib.request, "urlopen", blocked)
    result = call("search_forms", {"query": "신고", "lang": "en"})
    assert result == {"error": str(net.CallBudgetExceeded(1, 1)), "error_kind": "조회 상한",
                      "error_hint": "다시 시도해도 같음, 승인된 상한을 올려야 함"}


@pytest.mark.parametrize("tool", ["search_tax_rulings", "search_rulings_by_issue"])
def test_tribunal_limit_marks_top_level_partial(tool, monkeypatch):
    from korean_tax_mcp import tribunal

    def blocked(*args, **kwargs):
        raise net.CallBudgetExceeded(1, 1)

    monkeypatch.setattr(ntis, "search", lambda *a, **kw: [])
    monkeypatch.setattr(tribunal, "search", blocked)
    args = {"query": "취득세"} if tool == "search_tax_rulings" else {"issues": ["취득세"], "recent_years": 0}
    result = call(tool, args)
    assert "error" not in result
    assert result["조세심판원 결정례"] == []
    assert result["조세심판원 오류"] == str(net.CallBudgetExceeded(1, 1))
    assert any("조회 상한 도달" in note for note in result["부분 결과"])


@pytest.mark.parametrize("recent_only", [False, True])
def test_issue_search_limit_marks_top_level_partial(monkeypatch, recent_only):
    def search(issue, *a, **kw):
        if issue == "중단":
            raise net.CallBudgetExceeded(1, 1)
        return [{"id": "123", "문서번호": "예시"}]

    def blocked(*a, **kw):
        raise net.CallBudgetExceeded(1, 1)

    monkeypatch.setattr(ntis, "search", search)
    monkeypatch.setattr(ntis, "_search", blocked)
    args = {"issues": ["성공"] if recent_only else ["성공", "중단"], "recent_years": int(recent_only)}
    result = call("search_rulings_by_issue", args)
    assert result["쟁점별"][0]["결과"][0]["id"] == "123"
    assert any("조회 상한 도달" in note for note in result["부분 결과"])


@pytest.mark.parametrize(("page", "message"), [
    (1, "법령 연혁의 전체 범위를 확인할 수 없습니다"),
    (2, "법령 연혁 페이지가 완전하지 않습니다"),
])
def test_incomplete_history_wording(drf, page, message):
    from korean_tax_mcp import _law_host
    from korean_tax_mcp.lawcore import edition

    for n in range(1, page + 1):
        key = drf.key("lawSearch.do", f"target=eflaw&display=100&page={n}&nw=1,2,3&query=example")
        drf.responses[key] = {"LawSearch": {"law": [] if n == page else [{}] * 100, "totalCnt": "101"}}
    with pytest.raises(ValueError) as exc:
        list(edition._version_pages("query=example", require_complete=True))
    assert str(exc.value) == message
    assert _law_host.law_value_error(exc.value)["오류 종류"] == "조회 실패"


def test_edition_response_wording(drf):
    from korean_tax_mcp import _law_host
    from korean_tax_mcp.lawcore import addenda, edition

    row = {"법령명한글": "예시법", "법령일련번호": "1", "시행일자": "20200101", "공포일자": "20191201"}
    fields = ("공포일자", "공포번호", "법령일련번호")
    drf.full_response = lambda *args: {"error": "본문 오류"}
    cases = [
        (lambda: edition.edition_day(""), "시행본 날짜 형식이 올바르지 않습니다"),
        (lambda: list(addenda.statute_addenda_units(row)), "부칙 원문과 선택한 시행본의 정보가 다릅니다."),
        (lambda: addenda.selected_provisions("예시법", "제1조", row), "선택 판 부칙의 날짜 또는 번호를 확인할 수 없습니다."),
        (lambda: addenda.later_edition_provisions("예시법", "제1조", row, [], None, fields, include_heading=False),
         "선택 판의 공포일 또는 개정 연혁을 확인할 수 없습니다."),
        (lambda: addenda.later_edition_provisions("예시법", "제1조", row, [{}], None, fields, include_heading=False),
         "선택 판을 개정 연혁에서 확인할 수 없습니다."),
    ]
    for operation, message in cases:
        with pytest.raises(ValueError) as exc:
            operation()
        assert str(exc.value) == message
        assert _law_host.law_value_error(exc.value)["오류 종류"] == "조회 실패"
