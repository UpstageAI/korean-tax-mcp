"""1.0 계약 — 도구별 입력·출력 칸 목록(tests/fixtures/tool_io_contract.json)이 지금 도구와 같은지.

칸 이름을 바꾸거나 빼거나 새 도구를 넣으면 이 시험이 깨진다. 의도한 변경이면
python -m scripts.tool_io_contract 로 파일을 다시 쓰고, CHANGELOG에 바뀐 칸을 적는다(1.0부터 이름을 바꾸거나 빼면 큰 판 번호).
"""
import asyncio
import json

import pytest

from korean_tax_mcp.server import _similar_args, mcp
from scripts.tool_io_contract import FIXTURE, build, declared_outputs

# 설명에 '반환: {…}'가 없는 도구 — 1.0 전에 모두 채움(2026-12-26). 새 도구도 반환을 적어야 함
NO_DECLARED_OUTPUT = set()


def test_contract_file_matches_tools():
    saved = json.loads(FIXTURE.read_text(encoding="utf-8"))
    now = build()
    assert set(saved) == set(now), f"도구 목록이 바뀜: 더해진 {sorted(set(now) - set(saved))}, 빠진 {sorted(set(saved) - set(now))} — python -m scripts.tool_io_contract"
    for name in now:
        assert saved[name] == now[name], f"{name}: 입력·출력 칸이 바뀜 — 의도한 변경이면 python -m scripts.tool_io_contract 로 다시 쓰고 CHANGELOG에 적기"


def test_every_tool_declares_outputs_except_known_gaps():
    now = build()
    missing = {n for n, v in now.items() if not v["출력"]}
    assert missing == NO_DECLARED_OUTPUT, (f"반환 칸을 적지 않은 새 도구: {sorted(missing - NO_DECLARED_OUTPUT)}, "
                                           f"반환을 채웠으면 목록에서 뺄 도구: {sorted(NO_DECLARED_OUTPUT - missing)}")


def test_declared_outputs_parser():
    assert declared_outputs("반환: {결과: [{구분, 문서번호}], 주의}.") == ["결과", "주의"]
    assert declared_outputs("반환: {'쟁점별': {…}, '주의'}") == ["쟁점별", "주의"]
    assert declared_outputs("반환: {안내?, 결과}") == ["안내?", "결과"]
    assert declared_outputs("설명만 있음") is None
    assert declared_outputs("반환: [{법령, 조}]") == ["법령", "조"]                                   # 목록을 돌려주는 도구
    assert declared_outputs("반환(host_ai): {mode, 후보}. 반환: {mode, 해석}") == ["mode", "후보"]     # 첫 번째(기본 경로)
    assert declared_outputs("결과를 반환한다. 언제: … 반환: {결론, 판정}") == ["결론", "판정"]     # 앞쪽 '반환' 낱말은 건너뜀
    assert declared_outputs("반환: {결과, …}") == ["결과"] and declared_outputs("반환: {결과, ...}") == ["결과"]
    # 괄호가 칸 이름의 일부면 따옴표로 적는다. 꼴 표시 뒤의 ?도 '있을 때만'
    assert declared_outputs("반환: {'그 해 조문(3단)', '원천징수세율(연금수령)'?, 판정(설명), 시기 규칙[]?}") == [
        "그 해 조문(3단)", "원천징수세율(연금수령)?", "판정", "시기 규칙?"]


def _err(name, args):
    try:
        asyncio.run(mcp.call_tool(name, args))
    except Exception as e:      # ToolError
        return str(e)
    return ""


def test_unknown_key_suggests_similar_names():
    text = _err("corporate_residence_guide", {"year": 2024, "head_ofice_in_korea": True})
    assert "모르는 인자 head_ofice_in_korea" in text and "비슷한 인자: head_ofice_in_korea → head_office_in_korea" in text
    assert "yar → year" in _err("cfc_requirements_guide", {"yar": 2024})
    # 앞부분이 같은 이름이 둘 이상이면 같은 계열 목록으로 제시
    assert "subsidiar → subsidiaries_held_6_months | subsidiary_requirements_met" in _err("cfc_requirements_guide", {"subsidiar": True})
    # 별칭표(date → as_of)가 있으면 그쪽만, 비슷한 이름이 없으면 쓸 수 있는 인자 목록만
    text = _err("law_article", {"law_name": "법인세법", "article": "제24조", "date": "20251231"})
    assert "date → as_of" in text and "비슷한 인자" not in text
    # 한 글자 인자(k)를 긴 이름의 앞부분으로 보고 제시하지 않음
    assert "keyword → k" not in _err("casebook_search", {"keyword": "부당행위"})
    text = _err("corporate_residence_guide", {"zzz": 1})
    assert "비슷한 인자" not in text and "쓸 수 있는 인자" in text


@pytest.mark.parametrize("tool,wrong", [("corporate_residence_guide", "head_office"), ("cfc_requirements_guide", "year_end"),
                                        ("cfc_requirements_guide", "burden"), ("cfc_requirements_guide", "amount")])
def test_no_reverse_single_prefix_or_loose_suggestion(tool, wrong):
    """하나뿐인 앞부분 일치(head_office → head_office_in_korea), 반대 방향(year_end → year), 느슨한 유사(amount → months)는 권하지 않음."""
    assert "비슷한 인자" not in _err(tool, {wrong: 1})


def test_one_letter_deletion_typos_are_all_recovered():
    """계산 MCP와 같은 재기 — 모든 도구의 모든 인자에서 한 글자를 뺀 오타가 그 인자를 제시받는지."""
    tools = asyncio.run(mcp.list_tools())
    miss, total = [], 0
    for t in tools:
        allowed = set((getattr(t, "input_schema", None) or getattr(t, "inputSchema", None) or {}).get("properties", {}))
        for a in allowed:
            for i in range(len(a)):
                typo = a[:i] + a[i + 1:]
                if typo in allowed or len(typo) < 2:
                    continue
                total += 1
                hit = next((x for x in _similar_args([typo], allowed)), "")
                if a not in hit.split(" → ", 1)[-1].split(" | "):
                    miss.append(f"{t.name}: {typo} → {a}")
    assert total > 1000 and not miss, (total, miss[:20])
