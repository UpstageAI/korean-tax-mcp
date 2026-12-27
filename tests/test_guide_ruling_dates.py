"""실무 가이드의 예규 인용을 기존 표와 국세청 응답에서 발췌한 표기에 대조한다."""
import csv
import re
from collections import defaultdict
from pathlib import Path

from korean_tax_mcp import cite, ntis

ROOT = Path(__file__).resolve().parents[1]
SOURCES = ROOT / "tests/fixtures/guide_ruling_date_sources.tsv"
SEPARATOR = r"""(?:[ \t]+|\s*[(（,]\s*|["']\s*,\s*(?:["'](?:회신일|일자|등록일)["']\s*:\s*)?["'])"""
NUMBER = (rf"(?:{cite._DEPARTMENT}-\d+|{cite._OLD_DEPARTMENT}-\d+"
          r"|(?:서면|사전|기준|질의|법규|법령해석)-\d{4}-(?:[가-힣\d]+-)*\d+(?:·\d+)?)")
CITATION = re.compile(rf"(?P<number>{NUMBER}){SEPARATOR}(?P<day>{cite._CITED_DATE})")
REPLY = re.compile(rf"(?<!\d)(?P<day>{cite._CITED_DATE})\s*회신한[ \t]+(?P<number>{NUMBER})")


def dated_pairs(text):
    return {(m["number"], cite._date_key(m["day"])) for pattern in (CITATION, REPLY) for m in pattern.finditer(text)}


def test_dates_before_and_after_a_ruling_number():
    number = "소득세과-9999"
    pair = (number, "2010.01.01.")
    assert dated_pairs(f"2010. 1. 1. 회신한 {number}") == {pair}
    assert dated_pairs(f"{number} 2010.1.1.") == {pair}


def test_dated_guide_citations_have_a_recorded_source():
    with SOURCES.open(encoding="utf-8", newline="") as stream:
        records = list(csv.DictReader(stream, delimiter="\t"))
    package = ROOT / "korean_tax_mcp"
    # 새 모듈도 검사한다. 별도 JSON으로 제공하는 불복 증빙 가이드도 포함한다.
    paths = [*package.rglob("*.py"), *(package / "data").glob("appeal_evidence*.json")]
    texts = {path.relative_to(package).as_posix(): path.read_text(encoding="utf-8") for path in paths}
    pairs = {guide: dated_pairs(text) for guide, text in texts.items()}
    supported = defaultdict(set)
    for row in records:
        number, day = row["문서번호"], row["일자"]
        pair = number, day
        if day:
            assert row["근거 위치"], row
            if row["근거 위치"].endswith(" / DOCU_NO_STR1"):
                assert ntis._ruling_index_date(number, row["원문 표기"]) == day, row
            else:
                assert pair in dated_pairs(row["원문 표기"]), row
        for guide in row["가이드"].split(","):
            assert number in texts[guide], (guide, number)
            if day:
                assert pair in pairs[guide], (guide, pair)
                supported[guide].add(pair)
            else:
                assert not any(n == number for n, _ in pairs[guide]), (guide, number)
    for guide, found in pairs.items():
        assert found == supported[guide], (guide, found - supported[guide])
