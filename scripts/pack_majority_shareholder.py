"""보관한 과점주주 조문에서 취득일 조회에 쓸 시행본과 발췌를 만든다."""
import json
import re
from collections import defaultdict
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
FIXTURES = ROOT / "tests" / "fixtures"


def comparison_key(text):
    return re.sub(r"[\s\u2500-\u257f]+", "", text)


def iso(compact):
    return f"{compact[:4]}-{compact[4:6]}-{compact[6:]}"


def paragraph(body, marker):
    parts = re.split(r"(?=^[①-⑳])", body, flags=re.MULTILINE)
    part, = (part for part in parts if part.startswith(marker))
    return part.rstrip("\n")


def excerpts(record):
    body, article = record["본문"], record["조"]
    if body.startswith("조문 없음"):
        return []
    if article in {"제46조", "제47조"}:
        def clause(opening):
            start = body.index(opening)
            return body[start:body.index(")", start) + 1]

        definition, = (line for line in body.splitlines() if line.startswith("2. "))
        return [clause("법인(주식"), clause("발행주식총수("), definition]
    if article == "제11조":
        return [paragraph(body, marker).partition(" <개정")[0] for marker in "①②③"]
    if article == "제10조의6":
        part = paragraph(body, "④")
        return [part[:part.index("취득당시가액은") + len("취득당시가액")]]
    if record["항"]:
        return [paragraph(body, record["항"]).partition(" <개정")[0]]
    return [body.split("\n", 1)[1]]


def pack_article(raw):
    records = []
    quotations = {}
    wording_dates = {}
    previous_key = None
    for record in sorted(raw, key=lambda r: r["판 시행일"]):
        start = iso(record["판 시행일"])
        body, marker = record["본문"], record["항"]
        key = comparison_key(paragraph(body, marker) if marker else body)
        if records:
            records[-1]["다음 판과 같은 문언"] = previous_key == key
        previous_key = key
        quotes = tuple(excerpts(record))
        wording = None
        if quotes:
            if not all(q and q in body for q in quotes):
                raise ValueError(f"{record['법령']} {record['조']} {start} 발췌 확인 필요")
            wording = wording_dates.setdefault(quotes, start)
            quotations[wording] = list(quotes)
        records.append({"시행일": start, "확인일": iso(record["기준일"]),
                        "원문 위치": record["원문 위치"], "문언": wording})
    return {"문언": quotations, "시행본": records}


def main():
    original = json.loads((FIXTURES / "majority_shareholder_law_articles.json").read_text(encoding="utf-8"))
    editions = json.loads((FIXTURES / "editions.json").read_text(encoding="utf-8"))
    articles = defaultdict(list)
    for r in original["조문"]:
        # 전부개정 전의 제46조와 시행령 제2조는 다른 내용을 규정했다.
        if r["조"] in {"제46조", "제2조"} and r["판 시행일"] < "20170328":
            continue
        articles[r["법령"] + " " + r["조"]].append(r)
    data = {"설명": original["설명"],
            "조문": {name: pack_article(records) for name, records in sorted(articles.items())},
            "법령별 시행일": {name: sorted({iso(row[0]) for row in rows if "20160101" <= row[0] <= "20271231"})
                        for name, rows in editions.items()}}
    path = ROOT / "korean_tax_mcp" / "data" / "majority_shareholder.json"
    path.write_text(json.dumps(data, ensure_ascii=False, indent=1) + "\n", encoding="utf-8")


if __name__ == "__main__":
    main()
