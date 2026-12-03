"""제70조의 항·호가 발췌 자리를 놓고 경쟁하는 경우를 오프라인으로 확인한다."""

import asyncio
import json

import pytest

from korean_tax_mcp import law
from korean_tax_mcp.server import mcp

# 국가법령정보센터 조문정보 (lsJoLnkSeq=1018093643), 제70조 발췌.
TITLE = "수정세금계산서 또는 수정전자세금계산서의 발급사유 및 발급절차"
VAT_70 = f"""제70조({TITLE})
① 법 제32조제7항에 따른 수정세금계산서 또는 수정전자세금계산서는 다음 각 호의 구분에 따른 사유 및 절차에 따라 발급할 수 있다.
1. 처음 공급한 재화가 환입(還入)된 경우: 재화가 환입된 날을 작성일로 적고 비고란에 처음 세금계산서 작성일을 덧붙여 적은 후 붉은색 글씨로 쓰거나 음(陰)의 표시를 하여 발급
2. 계약의 해제로 재화 또는 용역이 공급되지 아니한 경우: 계약이 해제된 때에 그 작성일은 계약해제일로 적고 비고란에 처음 세금계산서 작성일을 덧붙여 적은 후 붉은색 글씨로 쓰거나 음(陰)의 표시를 하여 발급
② 일반과세자에서 간이과세자로 과세유형이 전환된 후 과세유형전환 전에 공급한 재화 또는 용역에 제1항제1호부터 제3호까지의 사유가 발생한 경우에는 제1항제1호부터 제3호까지의 절차에도 불구하고 처음에 발급한 세금계산서 작성일을 수정세금계산서 또는 수정전자세금계산서의 작성일로 적고, 비고란에 사유 발생일을 덧붙여 적은 후 추가되는 금액은 검은색 글씨로 쓰고 차감되는 금액은 붉은색 글씨로 쓰거나 음(陰)의 표시를 하여 수정세금계산서나 수정전자세금계산서를 발급할 수 있다.
③ 간이과세자에서 일반과세자로 과세유형이 전환된 후 과세유형전환 전에 공급한 재화 또는 용역에 제1항제1호부터 제3호까지의 사유가 발생하여 수정세금계산서나 수정전자세금계산서를 발급하는 경우에는 제1항제1호부터 제3호까지의 절차에도 불구하고 처음에 발급한 세금계산서 작성일을 수정세금계산서 또는 수정전자세금계산서의 작성일로 적고, 비고란에 사유 발생일을 덧붙여 적은 후 추가되는 금액은 검은색 글씨로 쓰고 차감되는 금액은 붉은색 글씨로 쓰거나 음(陰)의 표시를 해야 한다.
"""


@pytest.mark.parametrize(
    ("keyword", "expected"),
    [
        ("당초 세금계산서의 작성일을 작성일로, 환입일을 비고란에 적는다", "제1항 제1호 처음 공급한 재화가 환입"),
        ("과세유형 전환 후 당초 세금계산서의 작성일을 작성일로, 환입일을 비고란에 적는다", "제1항 제1호 처음 공급한 재화가 환입"),
        ("과세유형 전환 후 당초 세금계산서의 작성일을 작성일로, 계약해제일을 비고란에 적는다", "제1항 제2호 계약의 해제"),
        ("과세유형 전환 환입", "제1항 제1호 처음 공급한 재화가 환입"),
    ],
    ids=["return-date", "return-with-tax-type", "cancellation-with-tax-type", "literal-return"],
)
def test_find_article_reserves_excerpt_for_matching_ho(monkeypatch, keyword, expected):
    day = "20260401"
    monkeypatch.setattr(law, "version", lambda name, ef: ("1", day))
    monkeypatch.setattr(law, "_fetch_law_articles_with_addenda", lambda name, ef: (
        [{"조": "제70조", "제목": TITLE, "본문": VAT_70, "적용 시행일": day}], [],
    ))

    response = asyncio.run(mcp.call_tool("find_article", {
        "keyword": keyword, "law_name": "부가가치세법 시행령", "as_of": day, "n": 1,
    }))
    result, = json.loads(response.content[0].text)["결과"]
    assert result["조"] == "제70조"
    assert result["일치 문장"][0].startswith(expected)
    assert 1 <= len(result["일치 문장"]) <= 2
    assert all(len(snippet) <= 200 for snippet in result["일치 문장"])
