"""작은 고침(2026-12-25): 조약 조문 정보의 열쇠, 번역표의 겹친 열쇠."""
import ast
from pathlib import Path

from korean_tax_mcp import i18n
from korean_tax_mcp.residency.tool import treaty_lookup


def test_treaty_info_keys_have_no_leading_space():
    def treaty(country, _q, _topic):
        return {"발효일": "1979-10-20", "링크": "x", "조문": [{"조": "제4조", "제목": "거주자", "본문": "가" * 600}]}
    info = treaty_lookup("미국", treaty)
    assert set(info) == {"country", "발효일", "article", "article_title", "article_text", "link", "source"}
    assert info["article"] == "제4조" and info["article_title"] == "거주자" and len(info["article_text"]) == 500


def test_translation_table_has_no_repeated_key():
    tree = ast.parse(Path(i18n.__file__).read_text(encoding="utf-8"))
    for node in ast.walk(tree):
        if isinstance(node, ast.Dict):
            keys = [k.value for k in node.keys if isinstance(k, ast.Constant)]
            repeated = sorted({k for k in keys if keys.count(k) > 1})
            assert not repeated, repeated


def test_translation_of_formerly_repeated_keys_is_unchanged():
    # 뒤에 적힌 값이 쓰이고 있었다 — 앞의 죽은 줄만 지움
    assert i18n.KEYS["전체건수"] == "total_count" and i18n.KEYS["관련법령"] == "related_statutes"
    out = i18n.english({"전체건수": 3, "관련법령": ["a"]}, translate=False)
    assert out["total_count"] == 3 and out["related_statutes"] == ["a"]


def test_timing_rules_keyword_without_tax_searches_whole_table():
    from korean_tax_mcp import timing_rules as T
    r = T.lookup(keyword="인정상여")
    assert [x["근거"] for x in r["규칙"]] == ["소득세법 시행령 제49조제1항제3호"] and r["규칙"][0]["세목"] == "소득"
    assert "표 전체" in r["안내"]
    assert len(T.lookup(kind="근로소득 수입시기")["규칙"]) == len(T.lookup(tax="소득", kind="근로소득 수입시기")["규칙"]) > 0
    # 조건 없이 부르면 전처럼 공통 규칙만
    plain = T.lookup()
    assert plain["규칙"] and {x["세목"] for x in plain["규칙"]} == {"공통"} and plain["안내"] == "세목(tax)을 주면 그 세목 규칙 전부"
    # 표에 없는 낱말은 전처럼 없음 안내
    assert "해당 규칙 없음" in T.lookup(keyword="가나다라마")["안내"]


def test_treaty_lookup_skipped_is_not_reported_as_failure():
    from korean_tax_mcp import interest_withholding as G
    r = G.guide("2026-06-01", "미국", payment_kind="차입금 이자", payer_type="내국법인·거주자·국가 등", treaty_lookup=False)
    text = str(r)
    assert "not callable" not in text and "조회 실패" not in text


def test_transfer_pricing_particle():
    from korean_tax_mcp import transfer_pricing as TP
    assert TP.guide("금전대차")["먼저 볼 방법"]["이유"].startswith("금전대차는 ")
    assert TP.guide("지급보증")["먼저 볼 방법"]["이유"].startswith("지급보증은 ")


def test_royalty_guide_names_the_calc_tool_that_exists():
    # 계산 MCP 0.81.1의 도구 이름은 withholding_late_payment_penalty (withholding_penalty라는 도구는 없음)
    import re
    from pathlib import Path
    from korean_tax_mcp import royalty_withholding
    text = Path(royalty_withholding.__file__).read_text(encoding="utf-8")
    assert "withholding_late_payment_penalty" in text
    assert not re.search(r"(?<![A-Za-z0-9_])withholding_penalty(?![A-Za-z0-9_])", text)
