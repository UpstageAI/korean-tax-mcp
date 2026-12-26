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
    import subprocess
    import sys

    name = "KOREAN_TAX_MCP_CACHE_TTL"
    monkeypatch.delenv(name, raising=False)
    monkeypatch.setenv(SETTINGS[name].aliases[0], "12")

    def ttl_values():
        # 각 설정으로 서버 모듈을 처음 읽고, 현재 시험의 조회원과 시계는 보존한다.
        code = "from korean_tax_mcp import law, ntis\nprint(law._CACHE_TTL, ntis.TTL)"
        values = subprocess.check_output([sys.executable, "-c", code], text=True, timeout=120,
                                         cwd=Path(__file__).resolve().parents[1])
        return tuple(map(int, values.split()))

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


def test_today_setting_blank_means_not_fixed(monkeypatch):
    from datetime import date
    from korean_tax_mcp.lawsource import SystemClock

    for blank in ("", "  "):
        monkeypatch.setenv("KOREAN_TAX_MCP_TODAY", blank)
        assert isinstance(SystemClock("KOREAN_TAX_MCP_TODAY").today(), date)
    monkeypatch.setenv("KOREAN_TAX_MCP_TODAY", "2026-12-27")
    assert SystemClock("KOREAN_TAX_MCP_TODAY").today() == date(2026, 12, 27)
    monkeypatch.setenv("KOREAN_TAX_MCP_TODAY", "2026-13-01")
    try:
        SystemClock("KOREAN_TAX_MCP_TODAY")
    except ValueError as error:
        assert "KOREAN_TAX_MCP_TODAY" in str(error)
    else:
        raise AssertionError("잘못된 날짜는 오류여야 한다")
