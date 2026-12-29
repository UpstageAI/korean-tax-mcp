"""1.0 전(2026-12-26) — 세법 도구가 '계산 다음 단계'로 넘기는 계산 MCP 도구·인자가 계산 MCP 입력 칸과 맞는지(기계 대조).

계산 MCP 입력 칸 표는 tests/fixtures/calc_tool_inputs.json(계산 MCP 도구 계약에서 옮김 — scripts/calc_tool_inputs.py로 다시 씀).
넘기는 경로는 표본 인자(tests/fixtures/tool_io_samples.json)와, 다른 시험에서 계산 다음 단계를 낸 입력을 모은 표
(tests/fixtures/calc_handoff_cases.json)로 실제로 불러 본다. 네트워크는 막는다.
- 도구 이름이 계산 MCP에 있는지, '인자'의 이름이 그 도구 입력 칸에 있는지, 값이 그 칸의 형·고를 수 있는 값에 맞는지
- '채울 인자'에 적은 이름도 그 도구 입력 칸에 있는지
"""
import asyncio
import errno
import importlib
import json
import re
import urllib.error
import urllib.request
from pathlib import Path

import pytest

from korean_tax_mcp import ntis
from korean_tax_mcp.server import mcp
from scripts.calc_tool_inputs import NAME, referenced

FIX = Path(__file__).parent / "fixtures"
CALC = json.loads((FIX / "calc_tool_inputs.json").read_text(encoding="utf-8"))["tools"]
CASES = json.loads((FIX / "calc_handoff_cases.json").read_text(encoding="utf-8"))
SAMPLES = json.loads((FIX / "tool_io_samples.json").read_text(encoding="utf-8"))
# 코드에 '계산 MCP <낱말>'로 나오지만 도구 이름이 아닌 것(엔진·칸 이름·이름 앞부분)
NOT_TOOLS = {"engine", "rules", "mix_", "facts_vocab", "deemed_dividend_", "residence_years_in_10", "holdings", "foreign_worker_exempt"}


@pytest.fixture(autouse=True)
def _offline(monkeypatch, tmp_path):
    def refused(req, *a, **k):
        raise urllib.error.URLError(ConnectionRefusedError(errno.ECONNREFUSED, "blocked in calc_handoff"))
    monkeypatch.setattr(urllib.request, "urlopen", refused)
    monkeypatch.setattr(ntis, "CACHE", tmp_path / "ntis-cache")
    monkeypatch.setenv("KOREAN_TAX_MCP_WORK_DIR", str(tmp_path))
    for key in ("UPSTAGE_API_KEY", "KOREAN_TAX_MCP_SOLAR_BASE_URL"):
        monkeypatch.delenv(key, raising=False)


def _fits(v, sch):
    if "anyOf" in sch:
        return any(_fits(v, s) for s in sch["anyOf"])
    if "enum" in sch and v not in sch["enum"]:
        return False
    t = sch.get("type")
    checks = {"integer": lambda x: isinstance(x, int) and not isinstance(x, bool),
              "number": lambda x: isinstance(x, (int, float)) and not isinstance(x, bool),
              "boolean": lambda x: isinstance(x, bool), "string": lambda x: isinstance(x, str),
              "array": lambda x: isinstance(x, list), "object": lambda x: isinstance(x, dict), "null": lambda x: x is None}
    if t and not checks[t](v):
        return False
    if t == "array" and sch.get("items"):
        return all(_fits(i, sch["items"]) for i in v)
    return True


def _handoffs(x):
    if isinstance(x, dict):
        for k, v in x.items():
            if k == "계산 다음 단계":
                for it in v if isinstance(v, list) else [v]:
                    if isinstance(it, dict) and "도구" in it:
                        yield it
            else:
                yield from _handoffs(v)
    elif isinstance(x, list):
        for v in x:
            yield from _handoffs(v)


def _problems(where, it):
    name = it["도구"].removeprefix("계산 MCP ").strip()
    if name not in CALC:
        return [f"{where}: 계산 MCP에 없는 도구 '{name}'"]
    props, bad = CALC[name]["properties"], []
    for k, v in (it.get("인자") or {}).items():
        if k not in props:
            bad.append(f"{where}: {name}에 없는 인자 {k}")
        elif not _fits(v, props[k]):
            bad.append(f"{where}: {name}.{k}의 값 {v!r}이 계산 MCP 입력 칸 {props[k]}에 맞지 않음")
    fill = it.get("채울 인자") or []
    for f in fill if isinstance(fill, list) else list(fill):
        k = re.split(r"[\s(—:·,]", str(f))[0]
        if re.fullmatch(r"[a-z][a-z0-9_]*", k or "") and k not in props:
            bad.append(f"{where}: {name}의 채울 인자 {k}가 계산 MCP 입력 칸에 없음")
    return bad


def test_named_calc_tools_exist():
    missing = sorted(referenced() - set(CALC) - NOT_TOOLS)
    assert not missing, f"코드가 '계산 MCP <도구>'로 가리키는데 계산 MCP 입력 칸 표에 없는 이름 {missing} — 이름을 고치거나 표를 다시 쓰기"


def test_case_table_reaches_every_handoff_module():
    mods = {c["모듈"] for c in CASES}
    assert {"acquisition_surcharge", "majority_shareholder", "local_business_tax", "cfc_requirements", "domestic_source_income", "exit_tax_requirements", "interest_withholding",
            "local_tax_relief", "nominee_trust", "other_income", "related_party_interest", "foreign_gift_requirements", "foreign_asset_transfer", "foreign_resident_scope"} <= mods


@pytest.mark.parametrize("case", CASES, ids=lambda c: c["모듈"])
def test_handoff_args_fit_calc_inputs(case):
    r = importlib.import_module(f"korean_tax_mcp.{case['모듈']}").guide(**case["입력"])
    its = list(_handoffs(r))
    assert its, f"{case['모듈']}: 계산 다음 단계가 나오지 않음"
    bad = [p for it in its for p in _problems(case["모듈"], it)]
    assert not bad, bad


@pytest.mark.parametrize("name", sorted(SAMPLES))
def test_sampled_tools_handoffs_fit_calc_inputs(name):
    bad = []
    for args in SAMPLES[name] if isinstance(SAMPLES[name], list) else [SAMPLES[name]]:
        res = asyncio.run(mcp.call_tool(name, args))
        out = res.structured_content if res.structured_content is not None else json.loads(res.content[0].text)
        bad += [p for it in _handoffs(out) for p in _problems(name, it)]
    assert not bad, bad


def test_validator_catches_wrong_names_and_types():
    assert _problems("t", {"도구": "계산 MCP emigration_exit_tax", "인자": {"residence_years": 5}})
    assert _problems("t", {"도구": "계산 MCP emigration_exit_tax", "인자": {"major_shareholder": "예"}})
    assert _problems("t", {"도구": "계산 MCP nonresident_withholding", "인자": {"amount": "지급액(원)"}})
    assert _problems("t", {"도구": "계산 MCP thin_capitalization(차입금별로)", "인자": {}})
    assert _problems("t", {"도구": "계산 MCP cfc_deemed_dividend", "인자": {}, "채울 인자": ["pretax_income"]})
    assert not _problems("t", {"도구": "계산 MCP emigration_exit_tax", "인자": {"departure_date": "2027-03-01", "residence_years_in_10": 6.5}})
    assert NAME.findall("계산 MCP `emigration_exit_tax`의") == ["emigration_exit_tax"]
