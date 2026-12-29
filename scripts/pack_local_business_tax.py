"""주민세·법인지방소득세 원문에서 판 비교와 요건 확인에 쓸 발췌를 만든다."""
import json
import re
from collections import defaultdict
from pathlib import Path

if __package__:
    from .article_editions import iso, pack_editions
else:  # python scripts/pack_local_business_tax.py
    from article_editions import iso, pack_editions

ROOT = Path(__file__).resolve().parents[1]
FIXTURES = ROOT / "tests" / "fixtures"


def excerpts(record):
    body = record["본문"]
    article = record["조"]
    if article == "제74조":
        return body.splitlines()[1:]
    # 제목 뒤에 바로 본문이 오는 조문도 있다.
    text = body.partition(")")[2].strip()
    paragraphs = re.split(r"\n(?=[①-⑳])", text)
    if article == "제83조":
        return paragraphs[1:2]
    if article == "제100조의13":
        return paragraphs[:1]
    if article == "제84조의5":
        # 고용 요건과 특례만 인용한다. 공제액 식·월 적용급여액 산식은 제외한다.
        return [paragraphs[0].partition(" <개정")[0], paragraphs[1], paragraphs[3], paragraphs[4]]
    return paragraphs


def build():
    originals = json.loads((FIXTURES / "local_business_tax_law_articles.json").read_text())
    calendars = json.loads((FIXTURES / "editions.json").read_text())
    articles = defaultdict(list)
    laws = set()
    for record in originals:
        if record["error"] or not record["본문"]:
            raise ValueError("조문 원문 확인 필요")
        laws.add(record["법령"])
        articles[record["법령"] + " " + record["조"]].append(record)
    return {"조문": {name: pack_editions(rows, excerpts) for name, rows in articles.items()},
            "법령별 시행일": {law: sorted({iso(r[0]) for r in calendars[law] if "20160101" <= r[0] <= "20271231"})
                         for law in sorted(laws)}}


if __name__ == "__main__":
    target = ROOT / "korean_tax_mcp" / "data" / "local_business_tax.json"
    target.write_text(json.dumps(build(), ensure_ascii=False, indent=1) + "\n", encoding="utf-8")
