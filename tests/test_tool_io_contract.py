"""1.0 계약 — 도구별 입력·출력 칸 목록(tests/fixtures/tool_io_contract.json)이 지금 도구와 같은지.

칸 이름을 바꾸거나 빼거나 새 도구를 넣으면 이 시험이 깨진다. 의도한 변경이면
python -m scripts.tool_io_contract 로 파일을 다시 쓰고, CHANGELOG에 바뀐 칸을 적는다(1.0부터 이름을 바꾸거나 빼면 큰 판 번호).
"""
import asyncio
import json

from korean_tax_mcp.server import mcp
from scripts.tool_io_contract import FIXTURE, build, declared_outputs

# 설명에 '반환: {…}'가 아직 없는 도구 — 1.0 전에 채울 목록(줄어들기만 해야 함)
NO_DECLARED_OUTPUT = {"correction_claim_deadline", "oecd_tp_guidelines", "residency_report", "tax_appeal_path", "tax_audit_procedure_check", "transfer_pricing_far"}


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


def _err(name, args):
    try:
        asyncio.run(mcp.call_tool(name, args))
    except Exception as e:      # ToolError
        return str(e)
    return ""


def test_unknown_key_suggests_similar_names():
    text = _err("corporate_residence_guide", {"year": 2024, "head_ofice_in_korea": True})
    assert "모르는 인자 head_ofice_in_korea" in text and "비슷한 인자: head_ofice_in_korea → head_office_in_korea" in text
    text = _err("cfc_requirements_guide", {"yaer": 2024})
    assert "yaer → year" in text
    # 줄여 쓴 이름도 앞부분이 같으면 제시
    assert "head_office → head_office_in_korea" in _err("corporate_residence_guide", {"head_office": True})
    # 별칭표(date → as_of)가 있으면 그쪽만, 비슷한 이름이 없으면 쓸 수 있는 인자 목록만
    text = _err("law_article", {"law_name": "법인세법", "article": "제24조", "date": "20251231"})
    assert "date → as_of" in text and "비슷한 인자" not in text
    # 한 글자 인자(k)를 긴 이름의 앞부분으로 보고 제시하지 않음
    assert "keyword → k" not in _err("casebook_search", {"keyword": "부당행위"})
    text = _err("corporate_residence_guide", {"zzz": 1})
    assert "비슷한 인자" not in text and "쓸 수 있는 인자" in text
