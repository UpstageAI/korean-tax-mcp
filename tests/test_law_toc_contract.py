"""Offline MCP contract captured on main before extracting the TOC implementation.

Print a candidate capture with:
    python tests/test_law_toc_contract.py capture
"""
import asyncio
import hashlib
import inspect
import json
import subprocess
import sys
from importlib.metadata import version
from pathlib import Path

from mcp import ClientSession, StdioServerParameters
from mcp.client.stdio import stdio_client
from packaging.version import Version

ROOT = Path(__file__).resolve().parents[1]
FIXTURES = Path(__file__).resolve().parent / "fixtures"
SNAPSHOT = FIXTURES / "law_toc_contract.json"

SMALL = "조세범 처벌법"
CORP = "법인세법"
DECREE = "소득세법 시행령"
UNAVAILABLE = "목차 연결 실패 시험용 법령"

# Handwritten inputs from the offline fixture, independent of evaluation questions.
CASES = (
    ("small-purpose", SMALL, "제1조", {}),
    ("small-definition", SMALL, "제2조", {}),
    ("small-branch", SMALL, "제4조의2", {}),
    ("small-branch-numeric", SMALL, "4의2", {}),
    ("small-limitations", SMALL, "제22조", {}),
    ("small-missing", SMALL, "제999조", {}),
    ("small-paragraph-in-input", SMALL, "제3조 제1항", {}),
    ("small-paragraph-option", SMALL, "제3조", {"paragraph": "1"}),
    ("small-item-in-input", SMALL, "제3조 제1항 제1호", {}),
    ("small-keyword", SMALL, "제3조", {"keyword": "조세"}),
    ("corp-first-chapter", CORP, "제1조", {}),
    ("corp-first-section", CORP, "제13조", {}),
    ("corp-branch", CORP, "제18조의2", {}),
    ("corp-reserves", CORP, "제29조", {}),
    ("corp-deleted", CORP, "제32조", {}),
    ("corp-provisions", CORP, "제34조", {}),
    ("corp-numeric", CORP, "34", {}),
    ("corp-paragraph-in-input", CORP, "제34조 제1항", {}),
    ("corp-range-end", CORP, "제38조", {}),
    ("corp-missing", CORP, "제999조", {}),
    ("decree-first-chapter", DECREE, "제1조", {}),
    ("decree-branch", DECREE, "제2조의2", {}),
    ("decree-section", DECREE, "제89조", {}),
    ("decree-missing", DECREE, "제999조", {}),
    ("as-of-omitted", SMALL, "제3조", {"as_of": ""}),
    ("as-of-dashed", CORP, "제34조", {"as_of": "2020-01-01"}),
    ("as-of-invalid", CORP, "제34조", {"as_of": "2020"}),
    ("invalid-article", SMALL, "조문 번호 없음", {}),
    ("no-version", CORP, "제34조", {"as_of": "20191231"}),
    ("toc-unreachable", UNAVAILABLE, "제3조", {}),
)


def arguments(name, article, overrides):
    return {"law_name": name, "article": article, "as_of": "20201231", **overrides}


def digest(value):
    canonical = json.dumps(value, ensure_ascii=False, sort_keys=True, separators=(",", ":"), allow_nan=False)
    return hashlib.sha256(canonical.encode("utf-8")).hexdigest()


def fixture_units():
    return json.loads((FIXTURES / "toc_units.json").read_text(encoding="utf-8"))["법령"]


def install_offline_fixture():
    from unittest.mock import patch
    from urllib.parse import parse_qs

    from korean_tax_mcp import law, net, server

    versions = {}
    units_by_mst = {}
    for mst, (key, units) in enumerate(fixture_units().items(), 1):
        name, date = key.split("|")
        versions[name] = {"법령명한글": name, "법령일련번호": str(mst), "시행일자": date}
        units_by_mst[str(mst)] = units
    versions[UNAVAILABLE] = {**versions[SMALL], "법령명한글": UNAVAILABLE, "법령일련번호": "99"}
    units_by_mst["99"] = units_by_mst[versions[SMALL]["법령일련번호"]]

    def fake_get(path, query):
        params = {key: values[0] for key, values in parse_qs(query).items()}
        if path == "lawSearch.do" and params["target"] == "eflaw":
            row = versions.get(params["query"])
            return {"LawSearch": {"law": [row] if row else []}}
        if path == "lawService.do" and params["target"] == "eflaw":
            mst = params["MST"]
            units = units_by_mst[mst]
            if "JO" in params:
                units = [unit for unit in units if unit.get("조문여부") == "조문"
                         and params["JO"] == law.jo6(law._jo_str(
                             unit["조문번호"], unit.get("조문가지번호") or "00"))]
            elif mst == "99":
                raise net.Unreachable("법제처", "refused", 1)
            return {"법령": {"조문": {"조문단위": units}}}
        raise AssertionError(f"Unexpected fixture request: {path}")

    def no_network(*args, **kwargs):
        raise AssertionError("Live network disabled for contract capture")

    # Only in the capture subprocess. Keep the actual law cache, parsing and TOC paths.
    patch("socket.socket.connect", no_network).start()
    patch("socket.socket.connect_ex", no_network).start()
    patch.object(law, "_get", fake_get).start()
    patch.object(law, "today", lambda: "20201231").start()
    patch.object(law, "links", lambda *args: {"상위": [], "하위": []}).start()
    patch.object(server.admrul, "article", lambda *args, **kwargs: {"error": "시험 자료 없음"}).start()
    return server


def direct_capture(server):
    import ast

    from korean_tax_mcp import law

    # Run the evaluator's actual discovery function without importing the separate
    # calculator package or loading evaluation data.
    path = ROOT / "eval" / "run_eval.py"
    tree = ast.parse(path.read_text(encoding="utf-8"))
    function = next(node for node in tree.body
                    if isinstance(node, ast.FunctionDef) and node.name == "_get_ktm_tool_names")
    namespace = {"ktm": server, "inspect": inspect}
    exec(compile(ast.Module(body=[function], type_ignores=[]), str(path), "exec"), namespace)
    names = namespace[function.name]()

    results = {}
    for key, name, article, overrides in CASES:
        law.clear_caches()
        kwargs = arguments(name, article, overrides)
        results[key] = [server.law_article(**kwargs), server.law_article(**kwargs)]

    units = fixture_units()
    small = units[f"{SMALL}|20160302"]
    corp = units[f"{CORP}|20200101"]
    decree = units[f"{DECREE}|20200701"]
    outlines = {
        "small-full": law.toc_outline(small, "제4조의2"),
        "small-cap": law.toc_outline(small, "제4조의2", 40),
        "corp-branch": law.toc_outline(corp, "제18조의2"),
        "corp-part": law.toc_outline(corp, "제34조"),
        "corp-deleted": law.toc_outline(corp, "제32조"),
        "corp-unknown": law.toc_outline(corp, "제999조"),
        "corp-cap": law.toc_outline(corp, "제34조", 300),
        "corp-truncated-outline": law.toc_outline(corp, "제34조", 20),
        "decree-section": law.toc_outline(decree, "제89조"),
        "empty": law.toc_outline([], "제1조"),
    }
    return {"evaluator_tools": names, "direct": results, "outlines": outlines}


def child_environment():
    # Capture every historical tool even when the client default is selective.
    return {"PYTHONPATH": str(ROOT), "PYTHONUTF8": "1", "TZ": "Asia/Seoul", "KOREAN_TAX_MCP_TOOL_PROFILE": "full"}


async def wire_capture():
    params = StdioServerParameters(command=sys.executable, args=[__file__, "stdio"],
                                   cwd=ROOT, env=child_environment())
    async with stdio_client(params) as (reader, writer):
        async with ClientSession(reader, writer) as client:
            init = (await client.initialize()).model_dump(mode="json", by_alias=True, exclude_unset=True)
            tools = (await client.list_tools()).model_dump(mode="json", by_alias=True, exclude_unset=True)
            assert not tools.get("nextCursor"), "Capture must cover every tool"
            calls = {}
            for key, name, article, overrides in CASES:
                result = await client.call_tool("law_article", arguments(name, article, overrides))
                calls[key] = result.model_dump(mode="json", by_alias=True, exclude_unset=True)
    return {"initialize": init, "tools_list": tools, "wire": calls}


def capture():
    direct = subprocess.check_output([sys.executable, __file__, "direct"], cwd=ROOT,
                                     env=child_environment(), timeout=30)
    return {**asyncio.run(asyncio.wait_for(wire_capture(), timeout=30)), **json.loads(direct)}


def historical_input_schema(tool):
    # MCP 2.4 omits generated argument and field titles. Use their 2.3 spelling
    # for the snapshot, retaining explicit titles, model names and references.
    schema = tool["inputSchema"].copy()

    def with_field_titles(model):
        if "properties" not in model:
            return model
        properties = {}
        for name, field in model["properties"].items():
            if "$ref" not in field and "title" not in field:
                field = {**field, "title": name.replace("_", " ").title()}
            properties[name] = field
        return {**model, "properties": properties}

    schema.setdefault("title", tool["name"] + "Arguments")
    if "$defs" in schema:
        schema["$defs"] = {name: with_field_titles(model) for name, model in schema["$defs"].items()}
    return with_field_titles(schema)


def summarize(raw):
    # Python 3.13+ removes common indentation when compiling docstrings.
    compact_sdk = Version(version("mcp")) >= Version("2.4")
    tools = []
    for tool in raw["tools_list"]["tools"]:
        description = tool.get("description")
        if description is not None:
            tool = {**tool, "description": inspect.cleandoc(description)}
        if compact_sdk:
            tool = {**tool, "inputSchema": historical_input_schema(tool)}
        tools.append(tool)
    raw = {**raw, "tools_list": {**raw["tools_list"], "tools": tools}}
    if compact_sdk:
        # The same JSON text is compact in 2.4 and indented in the 2.3 snapshot.
        # Preserve the MCP envelope and every content block when hashing it.
        wire = {}
        for key, result in raw["wire"].items():
            content = []
            for block in result["content"]:
                if block["type"] == "text":
                    block = {**block, "text": json.dumps(json.loads(block["text"]), ensure_ascii=False, indent=2)}
                content.append(block)
            wire[key] = {**result, "content": content}
        raw["wire"] = wire

    return {
        "initialize": raw["initialize"],
        "tools_list": raw["tools_list"],
        "evaluator_tools": raw["evaluator_tools"],
        "sha256": {key: digest(value) for key, value in raw.items()},
        "cases": {
            key: {
                "arguments": arguments(name, article, overrides),
                "wire_sha256": digest(raw["wire"][key]),
                "cold_sha256": digest(raw["direct"][key][0]),
                "warm_sha256": digest(raw["direct"][key][1]),
            }
            for key, name, article, overrides in CASES
        },
        "outline_sha256": {key: digest(value) for key, value in raw["outlines"].items()},
    }


def test_law_toc_contract():
    raw = capture()
    assert len(CASES) == len(raw["wire"])
    wire_result = raw["wire"]["toc-unreachable"]
    assert json.loads(wire_result["content"][0]["text"])["부분 결과"]
    assert "전체" in raw["direct"]["small-branch"][0]["목차"]
    assert "같은 곳 조문" in raw["direct"]["corp-provisions"][0]["목차"]
    baseline = json.loads(SNAPSHOT.read_text(encoding="utf-8"))
    server_info = raw["initialize"]["serverInfo"]
    assert server_info["version"] == version("korean-tax-mcp")

    # The release version changes independently of the law/TOC contract.
    # Compare the full historical response and digest using its recorded version.
    baseline_version = baseline["initialize"]["serverInfo"]["version"]
    comparable = {
        **raw,
        "initialize": {
            **raw["initialize"],
            "serverInfo": {**server_info, "version": baseline_version},
        },
    }
    assert summarize(comparable) == baseline


if __name__ == "__main__":
    mode = sys.argv.pop()
    if mode == "capture":
        print(json.dumps(summarize(capture()), ensure_ascii=False, indent=2))
    elif mode == "raw":
        print(json.dumps(capture(), ensure_ascii=False, indent=2))
    elif mode == "direct":
        print(json.dumps(direct_capture(install_offline_fixture()), ensure_ascii=False))
    elif mode == "stdio":
        install_offline_fixture().main()
    else:
        raise SystemExit(f"Unknown capture mode: {mode}")
