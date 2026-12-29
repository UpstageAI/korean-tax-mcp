"""받은 원문의 비교 키와 배포용 판 목록을 만든다."""
import re


def comparison_key(text):
    return re.sub(r"[\s\u2500-\u257f]+", "", text)


def iso(compact):
    return f"{compact[:4]}-{compact[4:6]}-{compact[6:]}"


def paragraph(body, marker):
    parts = re.split(r"(?=^[①-⑳])", body, flags=re.MULTILINE)
    part, = (part for part in parts if part.startswith(marker))
    return part.rstrip("\n")


def pack_editions(raw, excerpts):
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
