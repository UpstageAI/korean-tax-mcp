"""같은 번호의 다른 조문을 제목으로 구분하고 본문을 항 단위로 보관한다."""
import json
import re
from collections import defaultdict
from pathlib import Path

from .article_editions import iso, pack_editions

ROOT = Path(__file__).resolve().parents[1]
FIX = ROOT / "tests" / "fixtures"
ACT = "국제조세조정에 관한 법률"
DECREE = ACT + " 시행령"
TITLES = {
    ACT: {
        "제6조의2": "정상원가분담액 등에 의한 과세조정",
        "제9조": "정상원가분담액 등에 의한 결정 및 경정",
        "제7조": "제3자 개입 거래", "제10조": "제3자 개입 거래",
        "제8조": "상계거래의 인정 등", "제11조": "상계거래의 인정 등",
    },
    DECREE: {
        "제14조의2": "무형자산을 공동개발하기 위한 정상원가분담액 등의 산정 등",
        "제14조의3": "기대편익의 범위 및 산정방법",
        "제14조의4": "기대편익 변경에 따른 참여자 지분 조정과 원가등의 분담액 조정",
        "제14조의5": "중도 참여자 또는 중도 탈퇴자의 대가 수수에 대한 과세표준 결정 등",
        "제14조의6": "원가등의 분담액 조정 명세서 제출",
        "제17조": "정상원가분담액과 기대편익의 산정",
        "제18조": "기대편익 변동에 따른 참여자 지분 및 원가등의 분담액 조정",
        "제19조": "중도 참여자 또는 중도 탈퇴자의 대가 수수에 대한 과세표준 결정 등",
        "제20조": "원가등의 분담액 조정 명세서 제출",
    },
}


def excerpts(record):
    body = record["본문"].split(")", 1)[1].lstrip()
    return re.split(r"\n(?=[①-⑳])", body)


def build():
    originals = json.loads((FIX / "tp_special_transactions_law_articles.json").read_text(encoding="utf-8"))
    calendars = json.loads((FIX / "tp_special_transactions_editions.json").read_text(encoding="utf-8"))
    groups = defaultdict(list)
    for record in originals:
        law, number = record["법령"], record["조"]
        if record["error"] or not record["본문"]:
            raise ValueError(f"{law} {number} 원문 확인 필요")
        if record["본문"].startswith(f"{number}({TITLES[law][number]})"):
            groups[law, number].append(record)

    articles = {}
    for law, titles in TITLES.items():
        for number, title in titles.items():
            records = groups[law, number]
            if not records:
                raise ValueError(f"{law} {number}({title}) 원문 없음")
            articles[f"{law} {number}"] = {"제목": title, **pack_editions(records, excerpts)}
    return {"조문": articles, "법령별 시행일": {law: sorted({iso(r[0]) for r in rows})
                                             for law, rows in calendars.items()}}


if __name__ == "__main__":
    target = ROOT / "korean_tax_mcp/data/tp_special_transactions.json"
    target.write_text(json.dumps(build(), ensure_ascii=False, indent=1) + "\n", encoding="utf-8")
