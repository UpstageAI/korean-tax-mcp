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


def check_statute_imports(tree):
    """주제 모듈은 서로와 공통 조회·글 가공 모듈만 참조한다."""
    shared = {"_mask_oc", "scrub_oc", "lawsource", "net", "reading", "settings",
              "law_text", "core.law_article", "core.law_toc"}
    shared.update(f"statute.{p.stem}" for p in STATUTE.glob("*.py"))
    for node in ast.walk(tree):
        if isinstance(node, ast.Import):
            names = [a.name for a in node.names]
        elif isinstance(node, ast.ImportFrom):
            parent = resolve_name("." * node.level + (node.module or ""), "korean_tax_mcp.statute")
            names = [f"{parent}.{a.name}" for a in node.names]
        else:
            continue
        for name in names:
            if name.split(".")[0] in sys.stdlib_module_names:
                continue
            dep = name.removeprefix("korean_tax_mcp.")
            assert any(dep == base or dep.startswith(base + ".") for base in shared), name


@pytest.mark.parametrize("path", FILES, ids=lambda p: p.relative_to(PKG).as_posix())
def test_parses_as_python_310(path):
    src = path.read_text(encoding="utf-8")
    tree = ast.parse(src, filename=str(path), feature_version=(3, 10))
    if path.parent == STATUTE:
        check_statute_imports(tree)
