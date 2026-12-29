"""보관한 국조법·시행령에서 같은 번호의 다른 조문을 걸러 판별용 발췌를 만든다."""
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
    ACT: {"제9조": "소득금액 조정에 따른 소득처분 및 세무조정", "제10조": "소득금액 계산의 특례",
          "제12조": "체약상대국의 과세조정에 대한 대응조정", "제13조": "소득처분 및 세무조정"},
    DECREE: {"제15조": "임시유보 처분 등", "제15조의2": "익금에 산입되는 금액의 반환 확인 등",
             "제16조": "반환이 확인되지 아니한 금액에 대한 처분 및 조정 등", "제17조": "소득금액 계산의 특례 신청절차 등",
             "제21조": "대응조정 신청절차", "제22조": "익금에 산입된 금액의 반환 여부 확인",
             "제23조": "반환이 확인되지 아니한 금액의 처분 및 조정 등", "제24조": "임시유보 처분",
             "제25조": "임시유보 처분 적용 배제 특례"},
}


def excerpts(record):
    # 비교는 조 전체로 하고, 반환이자 산식은 빼고 항·호를 인용한다.
    text = record["본문"].split("\n", 1)[1]
    quotes = [part.partition("[그림 1]")[0].rstrip()
              for part in re.split(r"\n(?=[①-⑳])", text)]
    if record["조"] in ("제15조의2", "제22조"):
        delegation, = re.findall(r"[^\s│]+부령으로 정하는 이자율", text)
        quotes.append(delegation)
    return quotes


def build():
    originals = json.loads((FIX / "tp_adjustment_followup_law_articles.json").read_text())
    calendars = json.loads((FIX / "tp_adjustment_followup_editions.json").read_text())
    articles = defaultdict(list)
    for r in originals:
        law, article = r["법령"], r["조"]
        if r["error"] or not r["본문"]:
            raise ValueError(f"{law} {article} 원문 확인 필요")
        title = TITLES[law][article]
        if r["본문"].splitlines()[0] == f"{article}({title})":
            articles[law, article].append(r)
    for law, titles in TITLES.items():
        for article in titles:
            if not articles[law, article]:
                raise ValueError(f"{law} {article} 제목과 일치하는 원문이 없음")
    return {"조문": {f"{law} {article}": {"제목": title, **pack_editions(articles[law, article], excerpts)}
                   for law, titles in TITLES.items() for article, title in titles.items()},
            "법령별 시행일": {law: sorted({iso(r[0]) for r in rows}) for law, rows in calendars.items()}}


if __name__ == "__main__":
    target = ROOT / "korean_tax_mcp/data/tp_adjustment_followup.json"
    target.write_text(json.dumps(build(), ensure_ascii=False, indent=1) + "\n", encoding="utf-8")
