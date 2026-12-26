"""옛 이름으로 설정한 서버와 새 이름으로 설정한 서버가 같은 값을 읽는다."""
import re
from pathlib import Path

import pytest

from korean_tax_mcp.settings import SETTINGS, get_setting


# 설정 이름을 검사하는 두 실조회 스위치도 오프라인 시험 선택에 포함한다.
@pytest.mark.parametrize(("name", "alias"), [
    pytest.param(name, alias, id=alias.replace("LIVE", "remote"))
    for name, setting in SETTINGS.items() for alias in setting.aliases
])
def test_setting_alias_and_precedence(monkeypatch, name, alias):
    monkeypatch.delenv(name, raising=False)
    monkeypatch.setenv(alias, "legacy")
    assert get_setting(name) == "legacy"
    monkeypatch.setenv(name, "canonical")
    assert get_setting(name) == "canonical"
    monkeypatch.setenv(name, "")
    assert get_setting(name) == ""


def test_cache_ttl_alias_only_applies_to_law(monkeypatch):
    import runpy

    from korean_tax_mcp import law, ntis

    name = "KOREAN_TAX_MCP_CACHE_TTL"
    monkeypatch.delenv(name, raising=False)
    monkeypatch.setenv(SETTINGS[name].aliases[0], "12")

    def ttl_values():
        return (runpy.run_path(law.__file__, run_name=law.__name__)["_CACHE_TTL"],
                runpy.run_path(ntis.__file__, run_name=ntis.__name__)["TTL"])

    assert ttl_values() == (12, 86400)
    monkeypatch.setenv(name, "34")
    assert ttl_values() == (34, 34)


def test_legacy_names_are_not_read_directly():
    root = Path(__file__).resolve().parents[1]
    legacy_name = re.compile(r"""["'](?:KTM_|KTCM_)[A-Z0-9_]+["']""")
    matches = []
    for folder in ("korean_tax_mcp", "tests", "eval", "scripts"):
        for path in (root / folder).rglob("*.py"):
            if path != root / "korean_tax_mcp/settings.py" and legacy_name.search(path.read_text(encoding="utf-8")):
                matches.append(str(path.relative_to(root)))
    assert not matches, matches
