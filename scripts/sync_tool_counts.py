"""Refresh published tool counts with python -m scripts.sync_tool_counts."""

import asyncio
import re
from pathlib import Path

from korean_tax_mcp.server import mcp

ROOT = Path(__file__).resolve().parents[1]


def count_updates(tools):
    total = len(tools)
    read_only = sum(tool.annotations.read_only_hint is True for tool in tools)
    replacements = {
        "README.md": [
            (r"도구 \d+개 — \d+개는 읽기 전용", f"도구 {total}개 — {read_only}개는 읽기 전용"),
        ],
        "README-EN.md": [
            (r"\d+ tools — \d+ read-only", f"{total} tools — {read_only} read-only"),
        ],
        "docs/tools.md": [
            (r"도구 전체 \(\d+개\)", f"도구 전체 ({total}개)"),
        ],
        "docs/tools-en.md": [
            (r"All tools \(\d+\)", f"All tools ({total})"),
        ],
        "docs/index.md": [
            (r"\*\*Korean tax law MCP\*\* \(\d+ tools", f"**Korean tax law MCP** ({total} tools"),
        ],
        "pyproject.toml": [
            (r"tax law MCP server \(\d+ tools\)", f"tax law MCP server ({total} tools)"),
        ],
    }
    for name, patterns in replacements.items():
        path = ROOT / name
        original = updated = path.read_text(encoding="utf-8")
        for pattern, replacement in patterns:
            updated, matches = re.subn(pattern, replacement, updated)
            if matches != 1:
                raise ValueError(f"{name}: expected one count for {pattern!r}, found {matches}")
        if name.startswith("docs/tools"):
            # Each group starts with a labelled tool row, followed by rows with a blank group cell.
            groups = r"^(\| [^|`\n]+ \()\d+(\) \| `\w+` \|[^\n]*(?:\n\| \| `\w+` \|[^\n]*)*)"
            updated = re.sub(groups, lambda m: f"{m[1]}{len(m[2].splitlines())}{m[2]}", updated, flags=re.M)
        if updated != original:
            yield path, updated


if __name__ == "__main__":
    for path, updated in count_updates(asyncio.run(mcp.list_tools())):
        path.write_text(updated, encoding="utf-8")
