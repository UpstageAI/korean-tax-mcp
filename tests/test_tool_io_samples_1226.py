"""1.0 전(2026-12-26) — 설명의 '반환' 칸이 실제 결과에 나오는지, 영어 결과(lang='en')에 한국어 칸 이름이 남지 않는지,
표본 결과의 칸 이름(한국어·영어, 3층까지)이 고정 목록(tests/fixtures/tool_io_sample_keys.json)에서 빠지거나 바뀌지 않았는지.

표본 인자(tests/fixtures/tool_io_samples.json — 도구마다 인자 하나 또는 경로별 목록, 첫 번째가 설명의 첫 반환)로 도구를 실제로 부른다.
네트워크는 막는다(시험에 실네트워크 호출 금지) — 법제처·국세청 조회가 있어야 결과가 나오는 도구는 NEEDS_NETWORK에 적고 부르지 않는다.
칸을 더한 것은 통과하고, 고정 목록을 새로 쓰려면 KOREAN_TAX_MCP_WRITE_SAMPLE_KEYS=1 로 이 시험을 돌린다(이름을 바꾸거나 뺀 것은 CHANGELOG에).
"""
import asyncio
import errno
import json
import re
import urllib.error
import urllib.request
from collections import Counter
from pathlib import Path

import pytest

from korean_tax_mcp.settings import get_setting

from korean_tax_mcp import i18n, ntis
from korean_tax_mcp.server import mcp
from scripts.tool_io_contract import FIXTURE

SAMPLES = json.loads((Path(__file__).parent / "fixtures" / "tool_io_samples.json").read_text(encoding="utf-8"))
SAMPLES = {k: v if isinstance(v, list) else [v] for k, v in SAMPLES.items()}
# 기존 국세·지방세 표본에 선택 출력의 한국어·영어 경로를 추가한다.
SAMPLES["tax_appeal_path"].append({
    **SAMPLES["tax_appeal_path"][0],
    "issues": [{"issue": "가지급금 인정이자", "tax": "법인세", "fact_date": "2024-12-31"}, {"issue": "부가세 매입세액 안분"}],
})
KEYS_FIXTURE = Path(__file__).parent / "fixtures" / "tool_io_sample_keys.json"
# 입력의 고를 수 있는 값과 글자가 같지만 결과에서는 칸 이름인 것 — 영어로 바꾼다
STRUCTURAL = {"소득", "국내", "지방세", "해석", "판례", "별표", "제한세율"}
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
    monkeypatch.setenv("KOREAN_TAX_MCP_WORK_DIR", str(tmp_path))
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
    out = _call(name, SAMPLES[name][0])
    assert isinstance(out, dict) and "error" not in out, out
    must = [k for k in CONTRACT[name]["출력"] or [] if not k.endswith("?")]
    missing = [k for k in must if k not in out]
    assert not missing, f"{name}: 설명의 반환 칸이 결과에 없음 {missing} — 설명이나 결과를 고치기"
    declared = {k.rstrip("?") for k in CONTRACT[name]["출력"] or []}
    extra = [k for k in out if k not in declared]
    assert not extra, f"{name}: 결과에 있는데 설명의 반환에 없는 칸 {extra} — 반환 줄에 적기(있을 때만이면 끝에 ?)"


def _paths(x, pre="", depth=3, out=None):
    out = set() if out is None else out
    if depth and isinstance(x, dict):
        for k, v in x.items():
            p = f"{pre}/{k}"
            out.add(p)
            _paths(v, p, depth - 1, out)
    elif depth and isinstance(x, list):
        for v in x:
            _paths(v, pre + "[]", depth, out)
    return out


def _dict_keys(x, out=None):
    out = set() if out is None else out
    if isinstance(x, dict):
        for k, v in x.items():
            out.add(k)
            _dict_keys(v, out)
    elif isinstance(x, list):
        for v in x:
            _dict_keys(v, out)
    return out


@pytest.mark.parametrize("name", sorted(SAMPLES))
def test_english_result_has_no_korean_field_names(name):
    for args in SAMPLES[name]:
        ko = _call(name, args)
        en = _call(name, {**args, "lang": "en"})
        assert "error" not in en, en
        left = i18n.untranslated_keys(ko) | i18n.untranslated_keys(en)
        assert not left, f"{name}: 영어 결과에 한국어로 남는 칸(또는 같은 이름으로 겹치는 칸) {sorted(left)} — i18n.KEYS에 더하거나, 키가 데이터면 DATA_KEYED에"
        # 되돌려 넣는 입력값(고를 수 있는 값)이 결과의 키로 나오면 영어 결과에서도 그 글자 그대로
        values = {v for r in CONTRACT[name]["입력"].values() for v in r.get("값") or [] if isinstance(v, str) and HANGUL.search(v)}
        moved = sorted(k for k in (values & _dict_keys(ko)) - STRUCTURAL if k not in _dict_keys(en))
        assert not moved, f"{name}: 입력값인 키가 영어 결과에서 바뀜 {moved} — i18n.INPUT_VALUE_KEYS에"


def test_result_field_names_are_not_dropped_or_renamed():
    now = {}
    for name in sorted(SAMPLES):
        ko, en = set(), set()
        for args in SAMPLES[name]:
            _paths(_call(name, args), out=ko)
            _paths(_call(name, {**args, "lang": "en"}), out=en)
        now[name] = {"ko": sorted(ko), "en": sorted(en)}
    if get_setting("KOREAN_TAX_MCP_WRITE_SAMPLE_KEYS") == "1":
        KEYS_FIXTURE.write_text(json.dumps(now, ensure_ascii=False, indent=0) + "\n", encoding="utf-8")
    saved = json.loads(KEYS_FIXTURE.read_text(encoding="utf-8"))
    for name, v in saved.items():
        for lang in ("ko", "en"):
            gone = sorted(set(v[lang]) - set(now.get(name, {}).get(lang, [])))
            assert not gone, f"{name}({lang}): 결과에서 빠지거나 이름이 바뀐 칸 {gone[:10]} — 의도했으면 KTM_WRITE_SAMPLE_KEYS=1 로 다시 쓰고 CHANGELOG에"


def test_english_names_do_not_add_new_duplicates():
    # 같은 영어 이름을 쓰는 한국어 키 쌍 — 한 사전에 함께 들어가면 하나가 사라진다. 지금 있는 7쌍 밖으로 늘지 않게(쌍을 없애면 known에서도 뺀다)
    known = {"question", "summary", "law", "reason", "candidates", "holding", "links"}
    inv = {}
    for k, v in i18n.KEYS.items():
        inv.setdefault(v, []).append(k)
    dup = {v for v, ks in inv.items() if len(ks) > 1}
    assert dup == known and all(len(inv[v]) == 2 for v in dup), {v: inv[v] for v in dup ^ known}


def test_data_keyed_tables_keep_input_values():
    # 입력값이 키인 표(배당 유형 등)는 영어 결과에서도 그대로 — 그 값을 다시 넣어야 하므로
    en = _call("dividend_income_guide", {"lang": "en"})
    types = en[i18n.KEYS["배당 유형"]]
    assert "이익배당" in types and "의제배당_합병" in types
    assert i18n.localize({"facts 키": {"packaged_for_sale": "x"}, "부분 결과": {"법인세법": "e", "그 해 조문(3단)": "e", "20260401 등록일 조문": "e"}}) == {
        "facts_keys": {"packaged_for_sale": "x"},
        "partial_result": {"법인세법": "e", "statutes_at_base_date": "e", "article_as_of_registration_20260401": "e"}}
    assert i18n.untranslated_keys({"부분 결과": {"법인세법": "e"}}) == set()
    # 되돌려 넣는 형식은 아래 모든 층에서 값도 번역하지 않음
    assert i18n.localize({"형식": {"a": {"b": "질의회신"}}}) == {"format": {"a": {"b": "질의회신"}}}
    # 입력값이 키인 것(해외금융계좌 등)은 그대로
    assert "해외금융계좌" in i18n.localize({"신고·자료 제출": {"해외금융계좌": 1}})["reporting_duties"]
    # 어떤 도구에서는 칸 이름인 낱말(외국법인 등)은 번역
    assert not HANGUL.search("".join(i18n.localize({"외국법인": 1, "내국법인": 2, "비거주자": 3})))
    # 되돌려 넣는 형식(사실 요청의 형식)은 키·값 모두 원문 그대로
    fmt = {"사실 요청": {"형식": {"사실": [{"후보": "후보 name 그대로", "항목": "거래단계"}]}, "항목": {"거래단계": {"묻는 것": "q"}}}}
    assert i18n.localize(fmt) == {"fact_request": {"format": {"사실": [{"후보": "후보 name 그대로", "항목": "거래단계"}]},
                                                    "item": {"거래단계": {"question": "q"}}}}
    assert not HANGUL.search(i18n.localize({"20260401 등록일 조문": 1}).popitem()[0])


def _long_sentences(value):
    if isinstance(value, str):
        # URL을 뺀 문장 단위로 센다. 60자 미만의 꼬리는 매번 반복돼도 이 시험에 잡히지 않는다.
        for line in re.split(r"(?<=[.!?。！？])\s+|\n+", value):
            sentence = " ".join(re.sub(r"https?://\S+", "", line).split())
            if len(sentence) >= 60:
                yield sentence
    elif isinstance(value, dict):
        for key, item in value.items():
            if key not in {"본문", "text", "원문", "original_text", "원문 발췌", "source_excerpt", "문서번호", "doc_no"}:
                yield from _long_sentences(item)
    elif isinstance(value, list):
        for item in value:
            yield from _long_sentences(item)


@pytest.mark.parametrize("lang", ["ko", "en"])
def test_long_sentences_repeat_in_fewer_than_one_fifth_of_responses(lang):
    counts = Counter()
    total = 0
    for name, samples in SAMPLES.items():
        for args in samples:
            result = _call(name, {**args, "lang": lang})
            counts.update(set(_long_sentences(result)))
            total += 1
    repeated = {sentence: n for sentence, n in counts.items() if 5 * n >= total}
    assert not repeated, (lang, total, repeated)
