"""1.0 전(2026-12-26) — 설명의 '반환' 칸이 실제 결과에 나오는지, 영어 결과(lang='en')에 한국어 칸 이름이 남지 않는지.

표본 인자(tests/fixtures/tool_io_samples.json)로 도구를 실제로 부른다. 네트워크는 막는다(시험에 실네트워크 호출 금지) —
법제처·국세청 조회가 있어야 결과가 나오는 도구는 NEEDS_NETWORK에 적고 이 시험에서 부르지 않는다.
"""
import asyncio
import errno
import json
import re
import urllib.error
import urllib.request
from pathlib import Path

import pytest

from korean_tax_mcp import i18n, ntis
from korean_tax_mcp.server import mcp
from scripts.tool_io_contract import FIXTURE

SAMPLES = json.loads((Path(__file__).parent / "fixtures" / "tool_io_samples.json").read_text(encoding="utf-8"))
CONTRACT = json.loads(FIXTURE.read_text(encoding="utf-8"))
# 조회가 있어야 결과가 나오는 도구(다른 시험이 가짜 응답으로 본다)
NEEDS_NETWORK = {"article_addenda", "article_history", "basic_rules", "compare_outcomes", "compare_with_case", "execution_standards",
                 "find_article", "get_tax_ruling", "get_tribunal_decision", "interest_withholding_guide", "judge_options", "law_article",
                 "research_issue", "rulings_by_article", "search_forms", "search_local_documents", "search_nts_publications",
                 "search_rulings_by_issue", "search_tax_rulings", "search_tribunal_decisions", "tax_treaty", "treaty_withholding_rates", "verify_citations",
                 "verify_statement"}
HANGUL = re.compile("[가-힣]")


@pytest.fixture(autouse=True)
def _offline(monkeypatch, tmp_path):
    def refused(req, *a, **k):
        raise urllib.error.URLError(ConnectionRefusedError(errno.ECONNREFUSED, "blocked in tool_io_samples"))
    monkeypatch.setattr(urllib.request, "urlopen", refused)
    monkeypatch.setattr(ntis, "CACHE", tmp_path / "ntis-cache")
    monkeypatch.setenv("KTM_WORK_DIR", str(tmp_path))
    for key in ("UPSTAGE_API_KEY", "KOREAN_TAX_MCP_SOLAR_BASE_URL"):
        monkeypatch.delenv(key, raising=False)


def _call(name, args):
    r = asyncio.run(mcp.call_tool(name, args))
    if r.structured_content is not None:
        return r.structured_content
    return json.loads(r.content[0].text)


def test_every_tool_is_sampled_or_needs_network():
    assert not set(SAMPLES) & NEEDS_NETWORK
    assert set(SAMPLES) | NEEDS_NETWORK == set(CONTRACT), (
        f"표본도 없고 NEEDS_NETWORK에도 없는 도구: {sorted(set(CONTRACT) - set(SAMPLES) - NEEDS_NETWORK)}")


@pytest.mark.parametrize("name", sorted(SAMPLES))
def test_declared_outputs_appear_in_result(name):
    out = _call(name, SAMPLES[name])
    assert isinstance(out, dict) and "error" not in out, out
    must = [k for k in CONTRACT[name]["출력"] or [] if not k.endswith("?")]
    missing = [k for k in must if k not in out]
    assert not missing, f"{name}: 설명의 반환 칸이 결과에 없음 {missing} — 설명이나 결과를 고치기"


@pytest.mark.parametrize("name", sorted(SAMPLES))
def test_english_result_has_no_korean_field_names(name):
    ko = _call(name, SAMPLES[name])
    en = _call(name, {**SAMPLES[name], "lang": "en"})
    assert "error" not in en, en
    left = i18n.untranslated_keys(ko) | i18n.untranslated_keys(en)
    assert not left, f"{name}: 영어 결과에 한국어로 남는 칸(또는 같은 이름으로 겹치는 칸) {sorted(left)} — i18n.KEYS에 더하거나, 키가 데이터면 DATA_KEYED에"


def test_data_keyed_tables_keep_input_values():
    # 입력값이 키인 표(배당 유형 등)는 영어 결과에서도 그대로 — 그 값을 다시 넣어야 하므로
    en = _call("dividend_income_guide", {"lang": "en"})
    types = en[i18n.KEYS["배당 유형"]]
    assert "이익배당" in types and "의제배당_합병" in types
    assert i18n.localize({"facts 키": {"packaged_for_sale": "x"}, "부분 결과": {"법인세법": "e", "그 해 조문(3단)": "e"}}) == {
        "facts_keys": {"packaged_for_sale": "x"}, "partial_result": {"법인세법": "e", "statutes_at_base_date": "e"}}
    # 되돌려 넣는 형식(사실 요청의 형식)은 키·값 모두 원문 그대로
    fmt = {"사실 요청": {"형식": {"사실": [{"후보": "후보 name 그대로", "항목": "거래단계"}]}, "항목": {"거래단계": {"묻는 것": "q"}}}}
    assert i18n.localize(fmt) == {"fact_request": {"format": {"사실": [{"후보": "후보 name 그대로", "항목": "거래단계"}]},
                                                    "item": {"거래단계": {"question": "q"}}}}
    assert not HANGUL.search(i18n.localize({"20260401 등록일 조문": 1}).popitem()[0])
