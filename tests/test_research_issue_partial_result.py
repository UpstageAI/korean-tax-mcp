import asyncio
import json

import pytest

from korean_tax_mcp import law, net, ntis, server


@pytest.fixture
def research(monkeypatch):
    monkeypatch.setattr(ntis, "basic_rules", lambda *args: {"통칙": [{"본문": "통칙 원문"}]})
    monkeypatch.setattr(ntis, "exec_standards", lambda *args: {"항목": [{"본문": "집행기준 원문"}]})
    monkeypatch.setattr(ntis, "search", lambda *args: [{"문서번호": "예시-1"}])
    monkeypatch.setattr(law, "article", lambda *args: {"본문": "현행 본문"})
    monkeypatch.setattr(server.solar, "available", lambda: False)

    def call(lang):
        args = {"law_name": "예시법", "article": "제1조", "period": "2024", "lang": lang}
        response = asyncio.run(server.mcp.call_tool("research_issue", args))
        return json.loads(response.content[0].text)

    return call


@pytest.mark.parametrize("lang", ["ko", "en"])
@pytest.mark.parametrize("error", [net.BudgetExceeded(45), law.NoKey("법제처 키 미설정")],
                         ids=["lookup-failure", "missing-key"])
def test_statute_error_keeps_independent_sources(monkeypatch, research, lang, error):
    def fail(*args):
        raise error

    monkeypatch.setattr(law, "tiers", fail)
    if isinstance(error, law.NoKey):
        monkeypatch.setattr(law, "article", fail)
    result = research(lang)

    assert "error" not in result, result
    if lang == "ko":
        statutes, partial = "그 해 조문(3단)", "부분 결과"
        assert result["기준일"] == "20241231"
        assert result["기본통칙"] == [{"본문": "통칙 원문"}]
        assert result["집행기준"] == [{"본문": "집행기준 원문"}]
        assert result["해석·판례"] == [{"문서번호": "예시-1"}]
    else:
        statutes, partial = "statutes_at_base_date", "partial_result"
        assert result["base_date"] == "20241231"
        assert result["basic_rules"] == [{"text": "통칙 원문"}]
        assert result["execution_standards"] == [{"text": "집행기준 원문"}]
        assert result["rulings_and_decisions"] == [{"doc_no": "예시-1"}]
    assert result[statutes] == {"error": str(error)}
    if isinstance(error, law.NoKey):
        assert partial not in result
    else:
        assert result[partial] == {statutes: str(error)}


@pytest.mark.parametrize("lang", ["ko", "en"])
@pytest.mark.parametrize("empty", [False, True], ids=["article", "empty"])
def test_statute_list_preserves_reading_notes_or_empty_list(monkeypatch, research, lang, empty):
    body = "제1조(대상) ① 대상이다. 다만, 예외가 있다."
    rows = [] if empty else [{"단계": "법률", "조": "제1조", "본문": body}]
    monkeypatch.setattr(law, "tiers", lambda *args: rows)
    result = research(lang)

    statutes = result["그 해 조문(3단)" if lang == "ko" else "statutes_at_base_date"]
    assert isinstance(statutes, list)
    if empty:
        assert statutes == []
    else:
        row, = statutes
        assert row["본문" if lang == "ko" else "text"] == body
        notes = row["읽기 주의" if lang == "ko" else "reading_notes"]
        assert notes[0]["원문" if lang == "ko" else "original_text"] == "다만, 예외가 있다."
