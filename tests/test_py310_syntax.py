"""패키지 전 파일이 requires-python 하한(3.10) 문법으로 파싱되는지 확인.

0.11.0~0.12.11에서 f-string 식 안의 백슬래시 때문에 3.10·3.11에서 import가
깨졌는데, 테스트가 3.12에서만 돌아 걸러지지 않았다(공개 검증 사례).
"""
import ast
import sys
from importlib.util import resolve_name
from pathlib import Path

import pytest

PKG = Path(__file__).resolve().parent.parent / "korean_tax_mcp"
FILES = sorted(PKG.rglob("*.py"))
STATUTE = PKG / "statute"
STATUTE_IMPORTS = {
    "__init__": set(),
    "edition": {"lawcore.edition", "_law_host", "_mask_oc", "scrub_oc", "net", "lawsource"},
    "text": {"statute.edition", "lawcore.text", "_mask_oc", "net", "core.law_article", "core.law_toc"},
    "links": {"statute.edition", "lawcore.links", "net"},
    "addenda": {"statute.edition", "lawcore.addenda", "lawcore.law_text.jo_label", "net", "reading", "core.law_article"},
    "find": {"lawcore.find", "_mask_oc", "net"},
}


CORE = PKG / "lawcore"
ENGINE_IMPORTS = {
    "calls": set(),
    "edition": {"calls.CallBudgetExceeded", "source", "law_text", "runtime"},
    "text": {"calls.CallBudgetExceeded", "edition", "runtime", "law_article", "law_toc", "law_text"},
    "links": {"calls.CallBudgetExceeded", "edition", "text", "runtime", "law_text"},
    "addenda": {"calls.CallBudgetExceeded", "edition", "text", "runtime", "reading", "law_article", "law_text"},
    "find": {"calls.CallBudgetExceeded", "edition", "text", "addenda", "law_text"},
}


def check_statute_imports(tree, shared, package):
    """각 주제 모듈은 지정한 하위 모듈과 공용 모듈만 참조한다."""
    for node in ast.walk(tree):
        if isinstance(node, ast.Import):
            names = [a.name for a in node.names]
        elif isinstance(node, ast.ImportFrom):
            parent = resolve_name("." * node.level + (node.module or ""), package)
            names = [f"{parent}.{a.name}" for a in node.names]
        else:
            continue
        for name in names:
            if name.split(".")[0] in sys.stdlib_module_names:
                continue
            assert name.startswith("korean_tax_mcp."), name
            dep = name.removeprefix("korean_tax_mcp.")
            assert any(dep == base or dep.startswith(base + ".") for base in shared), name


@pytest.mark.parametrize("path", FILES, ids=lambda p: p.relative_to(PKG).as_posix())
def test_parses_as_python_310(path):
    src = path.read_text(encoding="utf-8")
    tree = ast.parse(src, filename=str(path), feature_version=(3, 10))
    if path.parent == STATUTE:
        check_statute_imports(tree, STATUTE_IMPORTS[path.stem], "korean_tax_mcp.statute")
    if path.parent == CORE and path.stem in ENGINE_IMPORTS:
        shared = {"lawcore." + topic for topic in ENGINE_IMPORTS[path.stem]}
        check_statute_imports(tree, shared, "korean_tax_mcp.lawcore")
