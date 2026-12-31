"""지원하지 않는 답에 붙는 이슈 안내 — 고정 글자 그대로인지, 붙지 않아야 할 답에는 없는지. 네트워크는 막는다."""
import asyncio
import inspect
import json
import urllib.error
import urllib.request
from pathlib import Path
from typing import Any, get_origin

import pytest
from mcp import Client

from korean_tax_mcp import net, ntis, server
from korean_tax_mcp.server import mcp

# 구현의 상수를 가져오지 않고 약속한 글자를 그대로 적는다.
URL = "https://github.com/UpstageAI/korean-tax-mcp/issues/new/choose"
GUIDE = {
    "ko": ("알릴 곳", "이 도구가 지원하지 않는 경우입니다. 필요한 기능이면 여기에 알려 주세요: "
                   "https://github.com/UpstageAI/korean-tax-mcp/issues/new/choose (개인정보·API 키는 넣지 마세요)"),
    "en": ("report_to", "Not supported by this tool. If you need it, tell us here: "
                        "https://github.com/UpstageAI/korean-tax-mcp/issues/new/choose (do not include personal data or API keys)"),
}
KIND_KEY = {"ko": "오류 종류", "en": "error_kind"}
FAKE = "없는나라ZZ-https://evil.example/issues?key=sk-fake-1230"
SEARCH_LIMIT = "검색 결과가 조회 상한을 넘음"                 # ntis.py가 조회 상한에서 내는 오류 글
LANGS = pytest.mark.parametrize("lang", ["ko", "en"])


@pytest.fixture(autouse=True)
def offline(monkeypatch, tmp_path, clear_setting):
    def refused(*args, **kwargs):
        raise urllib.error.URLError(ConnectionRefusedError("offline"))

    monkeypatch.setattr(urllib.request, "urlopen", refused)
    monkeypatch.setattr(ntis, "CACHE", tmp_path / "ntis")
    clear_setting("KOREAN_TAX_MCP_SOLAR_BASE_URL")
    for name in ("LAW_OC", "UPSTAGE_API_KEY"):
        monkeypatch.delenv(name, raising=False)
    net.reset()
    yield
    net.reset()


def payload(response):
    assert not response.is_error
    block, = response.content
    return json.loads(block.text)


def call(name, arguments):
    return payload(asyncio.run(mcp.call_tool(name, arguments)))


def assert_only_guide_added(result, before, lang):
    key, text = GUIDE[lang]
    assert result == {**before, key: text}
    assert list(result) == [*before, key]


def assert_no_guide(result):
    assert not {key for key, _ in GUIDE.values()} & set(result)
    assert URL not in json.dumps(result, ensure_ascii=False)


@LANGS
@pytest.mark.parametrize(("name", "args"), [
    ("tax_treaty", {"country": FAKE}),
    ("treaty_withholding_rates", {"country": FAKE}),
    ("basic_rules", {"law_name": FAKE}),
    ("rulings_by_article", {"law_name": FAKE, "article": "제1조"}),
    # 넣은 값이 조회 상한 오류의 글과 같아도 없는 법령이면 안내가 붙는다
    ("basic_rules", {"law_name": SEARCH_LIMIT}),
    ("rulings_by_article", {"law_name": SEARCH_LIMIT, "article": "제1조"}),
    ("business_income_guide", {"year": 2015}),
])
def test_out_of_scope_answer_gets_fixed_guide(name, args, lang, monkeypatch):
    monkeypatch.setattr(ntis, "treaties", lambda: {"미국": {"id": "1", "발효일": "1979.10.20."}})
    monkeypatch.setattr(ntis, "laws", lambda: {"법인세법": "1"})
    before = getattr(server, name)(**args, lang=lang)      # 서버가 안내를 붙이기 전의 답
    assert before[KIND_KEY[lang]] == "범위 밖"
    for value in {FAKE, SEARCH_LIMIT} & set(args.values()):
        assert value in before["error"]                     # 넣은 값은 오류 글에만 있고 안내에는 없다
    assert_only_guide_added(call(name, {**args, "lang": lang}), before, lang)


@LANGS
@pytest.mark.parametrize("argument", ["query", "keyword"])
def test_find_tool_without_matches_gets_fixed_guide(argument, lang):
    async def exercise():
        async with Client(mcp, mode="legacy") as client:
            return await client.session.call_tool("find_tool", {argument: FAKE, "lang": lang})

    assert_only_guide_added(payload(asyncio.run(exercise())), {"matches": []}, lang)


@LANGS
def test_find_tool_other_answers_have_no_guide(lang):
    async def exercise():
        async with Client(mcp, mode="legacy") as client:
            return [payload(await client.session.call_tool("find_tool", {**args, "lang": lang}))
                    for args in ({}, {"group": "history"}, {"query": "article_addenda"})]

    groups, opened, found = asyncio.run(exercise())
    assert groups["groups"] and opened["tools"] and found["matches"]
    for result in (groups, opened, found):
        assert_no_guide(result)


def respond(answer, lang):
    """구조화된 답도 내는 시험용 도구로 부른다(등록된 도구는 반환형이 dict라 글 답만 낸다)."""
    from korean_tax_mcp.server_runtime import TaxServer

    def sample(lang: str = "ko") -> dict[str, Any]:
        return answer

    test_server = TaxServer("test")
    test_server.add_tool(sample)
    response = asyncio.run(test_server.call_tool("sample", {"lang": lang}))
    text = payload(response)
    assert response.structured_content == text
    assert list(response.structured_content) == list(text)
    return text


@LANGS
def test_structured_and_text_answers_match(lang):
    answer = {"error": FAKE, KIND_KEY[lang]: "범위 밖", "문제": [FAKE]}
    before = json.loads(json.dumps(answer))
    assert_only_guide_added(respond(answer, lang), before, lang)
    assert answer == before                                 # 도구가 돌려준 사전은 고치지 않는다


@LANGS
@pytest.mark.parametrize("kind", ["입력", "조회 실패", "시간 초과", "조회 상한"])
def test_other_error_kinds_have_no_guide(kind, lang):
    answer = {"error": f"{FAKE} 범위 밖", KIND_KEY[lang]: kind}
    assert respond(answer, lang) == answer


@LANGS
def test_nested_out_of_scope_has_no_guide(lang):
    inner = {"error": FAKE, KIND_KEY[lang]: "범위 밖"}
    answer = {"결과": [inner], "부분 결과": {"조약": inner}}
    assert respond(answer, lang) == answer
    failed = {"error": "연결 실패", KIND_KEY[lang]: "조회 실패", "부분 결과": inner}
    assert respond(failed, lang) == failed


@LANGS
@pytest.mark.parametrize("count", [1, 2])                   # 항목이 하나면 글 블록도 하나라 사전 답과 겉모양이 같다
def test_list_items_are_not_outermost_answers(count, lang):
    from korean_tax_mcp.server_runtime import TaxServer

    items = [{"error": FAKE, KIND_KEY[lang]: "범위 밖"}] * count

    def rows(lang: str = "ko") -> list[dict[str, Any]]:
        return items

    def bare_rows(lang: str = "ko") -> list:
        return items

    test_server = TaxServer("test")
    for tool, structured in ((rows, {"result": items}), (bare_rows, None)):
        test_server.add_tool(tool)
        response = asyncio.run(test_server.call_tool(tool.__name__, {"lang": lang}))
        assert [json.loads(block.text) for block in response.content] == items
        assert response.structured_content == structured


def test_registered_tools_declare_dict_answers():
    """안내는 반환형이 사전인 도구에만 붙는다. 다른 반환형의 도구가 생기면 여기서 알린다."""
    declared = {tool.name: inspect.signature(tool.fn).return_annotation for tool in mcp._tool_manager.list_tools()}
    assert declared
    assert {name: kind for name, kind in declared.items() if kind is not dict and get_origin(kind) is not dict} == {}


@LANGS
@pytest.mark.parametrize("wrap", ["err", "exception_error"])
def test_search_limit_has_no_guide(wrap, lang, monkeypatch):
    from korean_tax_mcp import errors

    def collection(query, kinds, tax, sort, n, *, offset):
        rows = [{"DOC_ID": str(i), "NTST_DCM_DSCM_CNTN": f"예시-{i}"} for i in range(offset, offset + n)]
        return [{"collectionName": ntis.KINDS[kinds[0]], "totalCount": 151, "resultList": rows}]

    monkeypatch.setattr(ntis, "_search_collections", collection)
    with pytest.raises(errors.ClassifiedValueError) as caught:
        ntis.citation_candidates("예시")
    answer = errors.localize_error_kind(getattr(errors, wrap)(caught.value), lang)
    assert answer[KIND_KEY[lang]] == "범위 밖"              # 종류는 그대로 두고 안내만 붙이지 않는다
    assert respond(answer, lang) == answer


@LANGS
@pytest.mark.parametrize("name", ["tax_treaty", "get_tax_ruling", "search_forms"])
def test_real_tool_input_and_lookup_errors_have_no_guide(name, lang):
    args = {"tax_treaty": {"country": FAKE, "article": "x1"}, "get_tax_ruling": {"id": FAKE}, "search_forms": {"query": FAKE}}[name]
    result = call(name, {**args, "lang": lang})
    assert result[KIND_KEY[lang]] in ("입력", "조회 실패")
    assert_no_guide(result)


@LANGS
@pytest.mark.parametrize("name", ["basic_rules", "execution_standards"])
def test_missing_edition_gets_guide_but_empty_keyword_does_not(name, lang, monkeypatch):
    monkeypatch.setattr(ntis, "laws", lambda: {"법인세법": "1"})
    monkeypatch.setattr(ntis, "_act", lambda *args, **kwargs: {"exeBaseDVOList": [{"ntstNm": "법인세법", "ntstBscId": "1"}]})
    loader = {"basic_rules": "_rules", "execution_standards": "_standards"}[name]
    args = {"law_name": "법인세법", "keyword": FAKE, "lang": lang}

    monkeypatch.setattr(ntis, loader, lambda lid: (None, []))
    assert_only_guide_added(call(name, args), getattr(server, name)(**args), lang)

    row = {"lawClCd": "5", "ntstTextNm": "1-0-1 예시", "ntstTextCntn": "본문", "srtOrdr": 1}
    monkeypatch.setattr(ntis, loader, lambda lid: (2024, [row]))
    assert_no_guide(call(name, args))


@LANGS
def test_casebook_without_matches_has_no_guide(lang):
    result = call("casebook_search", {"query": "zzqx1230", "lang": lang})
    assert result[{"ko": "결과", "en": "results"}[lang]] == []
    assert_no_guide(result)


@pytest.mark.parametrize(("name", "heading"), [("README.md", "\n## 설치\n"), ("README-EN.md", "\n## Install\n")])
def test_readme_links_to_issue_page_before_install(name, heading):
    text = (Path(__file__).resolve().parents[1] / name).read_text(encoding="utf-8")
    before, found, _ = text.partition(heading)
    assert found, f"{name}에 설치 제목이 없음"                # 제목이 없으면 before가 글 전체라 자리를 볼 수 없다
    assert f"]({URL})" in before
