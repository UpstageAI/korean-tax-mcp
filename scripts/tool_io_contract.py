"""도구별 입력·출력 칸 목록(1.0 계약) — python -m scripts.tool_io_contract 로 tests/fixtures/tool_io_contract.json을 다시 쓴다.

입력: 도구 스키마의 인자 이름·필수 여부·꼴·고를 수 있는 값·기본값.
출력: 도구 설명의 '반환: {…}'에 적힌 맨 위 칸(끝에 ?가 붙은 칸은 있을 때만 나옴).
1.0부터 이 파일이 바뀌는 변경(칸 이름을 바꾸거나 빼기)은 CHANGELOG에 적고 판 번호를 올린다.
"""
import asyncio
import json
import re
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
FIXTURE = ROOT / "tests" / "fixtures" / "tool_io_contract.json"


def _kind(spec):
    """JSON 스키마의 꼴을 짧은 글자로 — 'integer', 'string|null', 'array[string]' 등."""
    if "anyOf" in spec:
        return "|".join(_kind(s) for s in spec["anyOf"])
    t = spec.get("type", "any")
    if t == "array":
        return f"array[{_kind(spec.get('items', {}))}]"
    return t


def _enum(spec):
    for s in [spec] + spec.get("anyOf", []):
        if "enum" in s:
            return s["enum"]
        if s.get("type") == "array" and "enum" in s.get("items", {}):
            return s["items"]["enum"]
    return None


def declared_outputs(desc):
    """설명의 '반환: {…}'에서 맨 위 칸 이름만 뽑는다. 없으면 None."""
    m = re.search(r"반환(?:\([^)]*\))?\s*:\s*\[?\{", desc or "")   # 첫 번째(기본 경로) 반환. 목록을 돌려주는 도구는 [{…}]의 칸
    if not m:
        return None
    j = m.end() - 1
    depth, buf, keys, quote = 0, "", [], None
    for ch in desc[j + 1:]:
        if quote:                       # 맨 위 칸의 따옴표 안 — 괄호·쉼표도 이름의 일부
            quote = None if ch == quote else quote
            buf += ch
            continue
        if depth == 0 and ch in "'\"" and not buf.strip():
            quote = ch
            buf += ch
            continue
        if ch in "{[(":
            depth += 1
        elif ch in "}])":
            if depth == 0:
                keys.append(buf)
                break
            depth -= 1
        if depth == 0 and ch == ",":
            keys.append(buf)
            buf = ""
            continue
        buf += ch
    out = []
    for k in keys:
        q = re.match(r"\s*(['\"])(.+?)\1", k)   # 괄호가 칸 이름의 일부면 설명에 따옴표로 적는다: '그 해 조문(3단)'
        if q:
            name, rest = q.group(2), k[q.end():]
        else:
            name = re.split(r"[:(\[{]", k.strip())[0].strip()
            rest = k.strip()[len(name):]
        # 있을 때만(?): 이름 끝, 또는 꼴·설명 괄호 바로 뒤('시기 규칙[]?', "'a'(설명)?") — '칸: 설명?'의 ?는 설명의 것
        if not name.endswith("?") and (rest.lstrip().startswith("?") or re.search(r"[\])}]\s*\?\s*$", rest)):
            name += "?"
        if name and name.strip(".…?"):
            out.append(name)
    return out


def build():
    from korean_tax_mcp.server import mcp
    tools = asyncio.run(mcp.list_tools())
    out = {}
    for t in sorted(tools, key=lambda t: t.name):
        schema = getattr(t, "input_schema", None) or getattr(t, "inputSchema", None)   # mcp 판에 따라 이름이 다름
        if not isinstance(schema, dict) or schema.get("type") != "object":
            raise RuntimeError(f"{t.name}: 입력 스키마를 읽지 못함 — 빈 계약을 쓰지 않음")
        props = schema.get("properties", {})
        req = set(schema.get("required", []))
        inputs = {}
        for name, spec in props.items():
            row = {"꼴": _kind(spec), "필수": name in req}
            if (e := _enum(spec)) is not None:
                row["값"] = e
            if "default" in spec:
                row["기본값"] = spec["default"]
            inputs[name] = row
        outs = declared_outputs(t.description)
        if outs is not None and t.name.endswith("_guide") and "다음에 부를 도구" not in outs:
            outs.append("다음에 부를 도구?")   # 요건 안내 도구 결과에는 서버가 이 칸을 붙인다(server._memo_next, @bilingual 도구만)
        out[t.name] = {"입력": inputs, "출력": outs}
    return out


if __name__ == "__main__":
    FIXTURE.write_text(json.dumps(build(), ensure_ascii=False, indent=1) + "\n", encoding="utf-8")
    print(f"{FIXTURE.relative_to(ROOT)}: {len(json.loads(FIXTURE.read_text(encoding='utf-8')))}개 도구")
