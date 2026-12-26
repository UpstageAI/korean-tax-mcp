import asyncio

import pytest

from korean_tax_mcp import server
from test_payload_cache import AS_OF, drf  # noqa: F401


def test_server_instructions_and_evaluation_parameters():
    assert "judge_options" not in server.mcp.instructions
    assert "보기" not in server.mcp.instructions

    tools = asyncio.run(server.mcp.list_tools())
    judge = next(tool for tool in tools if tool.name == "judge_options")
    for name in ("selected_answer", "answer_target"):
        assert judge.input_schema["properties"][name]["description"].startswith("평가용")


DELEGATION = "위임 하위법령: law_article(with_delegation=True)"
ADDENDA = "사건일 적용례·경과조치: article_addenda(law_name, article, event_date)"
RULINGS = "해석·판례: rulings_by_article(law_name, article)"


@pytest.mark.usefixtures("drf")
@pytest.mark.parametrize("lang,key", [("ko", "다음 단계"), ("en", "next_step")])
@pytest.mark.parametrize("law_name,with_delegation,steps", [
    ("소득세법", False, (DELEGATION, ADDENDA, RULINGS)),
    ("소득세법", True, (ADDENDA, RULINGS)),
    ("소득세법 시행규칙", False, (ADDENDA, RULINGS)),
])
def test_law_article_next_steps(monkeypatch, lang, key, law_name, with_delegation, steps):
    monkeypatch.setattr(server.solar, "available", lambda: False)
    result = server.law_article(law_name, "제12조", as_of=AS_OF, with_delegation=with_delegation, lang=lang)
    guidance = result[key]
    assert "judge_options" not in guidance
    assert "보기" not in guidance
    assert guidance == "찾는 내용이 이 조에 없으면 목차에서 조를 골라 law_article로 바로 조회\n" + " → ".join(steps)
