"""모르는 인자는 조용히 버리지 않고 오류로 알린다 (Claude 2026-11-08).
law_article에 기준일을 date로 넣으면 그동안 무시되어 오늘 시행본이 나왔다 — 2025 사업연도 판단에 2026 조문을 쓰게 되는 위험."""
import asyncio
import json
from korean_tax_mcp.server import mcp


def _call(name, args):
    try:
        r = asyncio.run(mcp.call_tool(name, args))
    except Exception as e:      # ToolError
        return True, str(e)
    return getattr(r, "is_error", False), r.content[0].text if getattr(r, "content", None) else ""


def test_date_rejected_with_as_of_hint():
    err, text = _call("law_article", {"law_name": "법인세법", "article": "제24조", "date": "2025-12-31"})
    assert err and "date" in text and "as_of" in text


def test_law_alias_hint():
    err, text = _call("law_article", {"law": "법인세법", "article": "제24조"})
    assert err and "law → law_name" in text


def test_unknown_on_other_tools():
    err, text = _call("search_tax_rulings", {"query": "부당행위", "nonsense": 1})
    assert err and "nonsense" in text


def test_known_args_still_work(drf, law_today):
    law_today("20260201")
    old = "제24조(기부금의 손금불산입) ① 종전 규정을 적용한다."
    new = "제24조(기부금의 손금불산입) ① 개정 규정을 적용한다."
    drf.statute("법인세법", "제24조", old, mst="1", effective="20250101")
    drf.statute("법인세법", "제24조", new, mst="2", effective="20260101")
    err, text = _call("law_article", {"law_name": "법인세법", "article": "제24조", "as_of": "20251231"})
    assert not err, text
    result = json.loads(text)
    assert result["적용 기준일"] == "2025년 12월 31일"
    assert result["적용 시행일"] == "20250101"
    assert result["본문"] == old
