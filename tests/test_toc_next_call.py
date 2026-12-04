"""보관 목차에서 고른 호출을 기존 목차 계약과 같은 오프라인 MCP 서버에 보낸다."""

import asyncio
import json
import sys
from pathlib import Path

import pytest
from mcp import ClientSession, StdioServerParameters
from mcp.client.stdio import stdio_client

from korean_tax_mcp import law
from korean_tax_mcp.core import law_toc


TESTS = Path(__file__).resolve().parent
UNITS = json.loads((TESTS / "fixtures" / "toc_units.json").read_text(encoding="utf-8"))["법령"]
SMALL = "조세범 처벌법"
SMALL_UNITS = UNITS[f"{SMALL}|20160302"]
CORP = "법인세법"
CORP_UNITS = UNITS[f"{CORP}|20200101"]
AS_OF = "20201231"


def outline(units, focus, law_name, *, as_of=AS_OF, max_chars=1500):
    return law_toc.toc_outline(
        units, focus, max_chars, normalize_article=law.normalize_article,
        jo_label=law._jo_str, law_name=law_name, as_of=as_of,
    )


def test_follow_plain_and_branch_from_full_toc():
    toc = outline(SMALL_UNITS, "제1조", SMALL)

    async def follow():
        params = StdioServerParameters(
            command=sys.executable, args=[str(TESTS / "test_law_toc_contract.py"), "stdio"],
            cwd=TESTS.parent, env={"PYTHONPATH": str(TESTS.parent)},
        )
        async with stdio_client(params) as (reader, writer), ClientSession(reader, writer) as client:
            await client.initialize()
            tools = await client.list_tools()
            schema = next(t.input_schema for t in tools.tools if t.name == "law_article")
            for article, title in (("제4조", "면세유의 부정 유통"), ("제4조의2", "면세유류 구입카드등의 부정 발급")):
                assert f"{article} {title}" in toc["전체"]
                call, = (c for c in toc["다음 호출"] if c["arguments"]["article"] == article)
                assert call == {"name": "law_article", "arguments": {
                    "law_name": SMALL, "article": article, "as_of": AS_OF,
                }}
                assert set(schema["required"]) <= call["arguments"].keys() <= schema["properties"].keys()
                response = await client.call_tool(**call)
                assert not response.is_error
                result = json.loads(response.content[0].text)
                assert (result["법령"], result["조"], result["적용 시행일"]) == (SMALL, article, "20160302")
                assert result["적용 기준일"] == "2020년 12월 31일"
                assert result["본문"].startswith(f"{article}({title})")

    asyncio.run(follow())


def test_section_calls_match_only_listed_articles():
    toc = outline(CORP_UNITS, "제34조", CORP)
    articles = [call["arguments"]["article"] for call in toc["다음 호출"]]
    assert articles == [entry.split()[0] for entry in toc["같은 곳 조문"].split(" · ")]
    assert "제34조" in articles
    assert {"제1조", "제32조", "제999조"}.isdisjoint(articles)


@pytest.mark.parametrize("focus", ["제32조", "제999조"])
def test_overview_without_listed_articles_has_no_call(focus):
    toc = outline(CORP_UNITS, focus, CORP)
    assert set(toc) == {"개요"}


def test_omitted_ranges_and_partial_branch_number_have_no_call():
    toc = outline(SMALL_UNITS, "제4조의2", SMALL, max_chars=65)
    assert "제1조~제4조 생략" in toc["전체"]
    assert [call["arguments"]["article"] for call in toc["다음 호출"]] == ["제4조의2"]

    clipped = outline(SMALL_UNITS, "제4조의2", SMALL, max_chars=4)
    assert clipped == {"전체": "제4조…"}
    clipped = outline(SMALL_UNITS, "제4조의2", SMALL, max_chars=5)
    assert clipped == {"전체": "제4조의…"}
    clipped = outline(SMALL_UNITS, "제4조의2", SMALL, max_chars=6)
    assert clipped["전체"] == "제4조의2…"
    assert [call["arguments"]["article"] for call in clipped["다음 호출"]] == ["제4조의2"]


def test_unit_without_article_number_has_no_call():
    unit = next(row.copy() for row in SMALL_UNITS if row["조문여부"] == "조문")
    del unit["조문번호"]
    assert outline([unit], "제1조", SMALL) == {}


@pytest.mark.parametrize(("name", "as_of"), [(None, AS_OF), (SMALL, ""), (" ", AS_OF), (SMALL, " ")])
def test_next_call_needs_the_law_and_reference_date(name, as_of):
    assert outline(SMALL_UNITS, "제1조", name, as_of=as_of) == law.toc_outline(SMALL_UNITS, "제1조")
