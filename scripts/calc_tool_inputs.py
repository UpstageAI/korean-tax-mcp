"""계산 MCP 도구 입력 칸 표(tests/fixtures/calc_tool_inputs.json)를 다시 쓴다.

세법 쪽 코드가 '계산 MCP <도구>'로 가리키는 계산 MCP 도구만 골라, 계산 MCP 저장소의 도구 계약 파일
(그 저장소의 tests/data/tool_contract.json)에서 입력 칸(이름·형·고를 수 있는 값·필수)을 옮긴다.
    python -m scripts.calc_tool_inputs <계산 MCP의 tool_contract.json 경로> <계산 MCP 판·커밋 표시>
"""
import json
import re
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
FIXTURE = ROOT / "tests" / "fixtures" / "calc_tool_inputs.json"
NAME = re.compile(r"계산 MCP[ `'\"]*([a-z][a-z0-9_]+)")


def referenced():
    names = set()
    for p in sorted((ROOT / "korean_tax_mcp").rglob("*.py")):
        names |= set(NAME.findall(p.read_text(encoding="utf-8")))
    return names


def build(contract_path, source):
    contract = json.loads(Path(contract_path).read_text(encoding="utf-8"))
    tools = {n: {"properties": contract[n]["입력"]["properties"], "required": contract[n]["입력"].get("required", [])}
             for n in sorted(referenced()) if n in contract}
    name = "corporate_local_income_tax"
    if name in tools:
        tools[name]["$defs"] = {"Site": contract[name]["입력"]["$defs"]["Site"]}
    return {"_출처": source, "tools": tools}


if __name__ == "__main__":
    out = build(sys.argv[1], sys.argv[2])
    FIXTURE.write_text(json.dumps(out, ensure_ascii=False, indent=1) + "\n", encoding="utf-8")
    print(f"{FIXTURE.relative_to(ROOT)}: 계산 MCP 도구 {len(out['tools'])}개")
