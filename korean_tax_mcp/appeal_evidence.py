"""사실 기준일의 시행본으로 불복 쟁점별 입증 자료를 안내한다."""

import json
from datetime import date
from functools import lru_cache
from pathlib import Path
from typing import Annotated
from urllib.parse import quote

from pydantic import BaseModel, ConfigDict, Field, field_validator


class AppealIssue(BaseModel):
    model_config = ConfigDict(extra="forbid")

    issue: str = Field(pattern=r"\S", description="다툴 쟁점 이름")
    fact_date: Annotated[str, Field(pattern=r"^[0-9]{4}-[0-9]{2}-[0-9]{2}$")] | None = Field(
        None, description="요건을 대조할 사실 기준일 YYYY-MM-DD",
    )

    @field_validator("fact_date")
    @classmethod
    def valid_fact_date(cls, value):
        if value is not None:
            date.fromisoformat(value)
        return value


@lru_cache(maxsize=1)
def _table():
    return json.loads((Path(__file__).with_name("data") / "appeal_evidence.json").read_text(encoding="utf-8"))


def _article(source, day):
    law, article = source["법령"], source["조"]
    location = source.get("위치", "")
    checked = bool(source.get("원문 발췌") and day and source["시행일"] <= day <= source["조회 기준일"])
    result = {
        "조문": f"{law} {article}{location}",
        "원문 발췌": source["원문 발췌"] if checked else None,
        "원문 대조": "함" if checked else "안 함",
        "링크": source["링크"] if checked else f"https://www.law.go.kr/법령/{quote(law)}/{article}",
    }
    if not checked:
        if not source.get("원문 발췌"):
            reason = "조문 원문 미수록"
        elif day is None:
            reason = "사실 기준일 생략"
        else:
            reason = f"대조 범위 밖(시행일 {source['시행일']}, 조회 기준일 {source['조회 기준일']})"
        result["사유"] = f"시행본 미확인 — {reason}"
        args = {"law_name": law, "article": article}
        if location:
            args["paragraph"] = location
        result["다음 호출"] = _dated_call("law_article", args, day)
    return result


def _dated_call(tool, args, day):
    call = {"도구": tool, "인자": args}
    if day:
        args["as_of"] = day.replace("-", "")
    else:
        call["채울 인자"] = ["as_of (사실 기준일 YYYYMMDD)"]
    return call


def _fact(row, day):
    sources = [_article(s, day) for s in row["근거 조문"]]
    checked = all(s["원문 대조"] == "함" for s in sources)
    evidence = [
        {"종류": doc, "구분": category if checked else "실무 예시"}
        for category in ("조문 요건", "실무 예시") for doc in row.get(category, [])
    ]
    return {"사실": row["사실"], "증빙": evidence, "근거 조문": sources}


def _issue_evidence(item: AppealIssue):
    name, day = item.issue, item.fact_date
    query = "".join(name.split())
    result = {"쟁점": name, "사실 기준일": day, "다툴 사실": []}
    for topic in _table():
        if query in topic["별칭"] or any(all(term in query for term in group) for group in topic["핵심어"]):
            result["다툴 사실"].extend(_fact(row, day) for row in topic["다툴 사실"])
            if "안내" in topic:
                result.setdefault("안내", []).append(topic["안내"])

    if not result["다툴 사실"]:
        result["안내"] = ["표에 없는 쟁점입니다. find_article로 조문 번호를 찾은 뒤 law_article로 사실 기준일의 원문을 읽고 요건별로 입증할 사실을 정리하세요."]
        result["다음 호출"] = _dated_call("find_article", {"keyword": name}, day)
    return result


def evidence_by_issue(issues: list[AppealIssue]) -> list[dict]:
    return [_issue_evidence(AppealIssue.model_validate(item)) for item in issues]
