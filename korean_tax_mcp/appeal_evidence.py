"""사실 기준일의 시행본으로 불복 쟁점별 입증 자료를 안내한다."""

import json
import re
from datetime import date
from functools import lru_cache
from pathlib import Path
from typing import Annotated
from urllib.parse import quote

from pydantic import BaseModel, ConfigDict, Field, field_validator


class AppealIssue(BaseModel):
    model_config = ConfigDict(extra="forbid")

    issue: str = Field(pattern=r"\S", description="다툴 쟁점 이름")
    tax: str | None = Field(None, pattern=r"\S", description="이 쟁점의 세목명. 예: 법인세, 취득세, 양도소득세")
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
    rows = json.loads((Path(__file__).with_name("data") / "appeal_evidence.json").read_text(encoding="utf-8"))
    by_tax = {}
    for row in rows:
        by_tax.setdefault(row["세목"], []).append(row)
    return by_tax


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


_ADDENDA_NOTE = (
    "원문 대조 ‘함’은 발췌가 있고 사실 기준일이 수록한 시행본의 시행일부터 조회 기준일까지에 해당한다는 뜻입니다. "
    "부칙 적용례·경과조치는 article_addenda(law_name, article, event_date)로 별도 확인하세요."
)


def _addenda_calls(facts, day):
    articles = dict.fromkeys((s["법령"], s["조"]) for fact in facts for s in fact["근거 조문"])
    calls = [{"도구": "article_addenda", "인자": {"law_name": law, "article": article}}
             for law, article in articles]
    if not calls:
        calls.append({"도구": "article_addenda", "인자": {}, "채울 인자": ["law_name", "article"]})
    for call in calls:
        if day:
            call["인자"]["event_date"] = day.replace("-", "")
        else:
            call.setdefault("채울 인자", []).append("event_date (사실 기준일 YYYYMMDD)")
    return calls


def _normalized(text):
    return "".join(text.casefold().split()).replace("-", "")


# 표 수록 여부와 독립된 세목 이름. 긴 이름을 먼저 읽어 양도소득세 안의 소득세를 중복해서 세지 않는다.
_TAX_NAMES = {
    "국세": {
        "국세": ("national tax",),
        "법인세": ("corporate tax", "corporate income tax", "corporation tax", "cit"),
        "양도소득세": ("양도세", "capital gains tax", "capital gain tax", "cgt"),
        "부가가치세": ("부가세", "value added tax", "vat"),
        "종합소득세": ("종소세", "comprehensive income tax", "global income tax"),
        "소득세": ("income tax",), "상속세": ("inheritance tax", "estate tax"),
        "증여세": ("gift tax",), "상속증여세": ("상증세", "inheritance and gift tax"),
        "종합부동산세": ("종부세", "comprehensive real estate tax", "comprehensive real estate holding tax"),
        "개별소비세": ("individual consumption tax",), "증권거래세": ("securities transaction tax",),
        "주세": ("liquor tax",), "인지세": ("stamp tax", "stamp duty"), "교육세": ("education tax",),
        "농어촌특별세": ("농특세", "special tax for rural development"),
        "교통·에너지·환경세": ("교통세", "transportation energy and environment tax"), "관세": ("customs duty",),
    },
    "지방세": {
        "지방세": ("local tax",),
        "취득세": ("acquisition tax",), "등록면허세": ("등록세", "registration and license tax", "registration tax"),
        "재산세": ("property tax",), "지방소득세": ("local income tax",),
        "주민세": ("resident tax",), "자동차세": ("automobile tax",), "지역자원시설세": ("local resource and facility tax",),
        "지방교육세": ("local education tax",), "지방소비세": ("local consumption tax",),
        "레저세": ("leisure tax",), "담배소비세": ("tobacco consumption tax",),
    },
}
_TAX_ALIASES = {alias: tax for names in _TAX_NAMES.values() for tax, aliases in names.items()
                for alias in (tax, *aliases)}
TAX_NAMES_EN = {tax: next(alias for alias in aliases if alias.isascii())
                for names in _TAX_NAMES.values() for tax, aliases in names.items()}
_TAX_PATTERN = re.compile("|".join(
    r"(?<![a-z0-9])" + re.escape(alias) + r"(?![a-z0-9])" if alias.isascii() else re.escape(alias)
    for alias in sorted(_TAX_ALIASES, key=len, reverse=True)
))

# 자유 입력에서 인용을 걷어낸다. '대도시 중과'의 '과'는 부서명이 아니다.
_LAW_SUFFIX = r"법(?:률)?(?:\s*시행(?:령|규칙))?"
_REFERENCE = re.compile(
    rf"(?:(?P<law>「[^「」\n]*{_LAW_SUFFIX}\s*」"
    rf"|(?<![가-힣])(?:상속세\s*및\s*증여세|[가-힣]+){_LAW_SUFFIX})"
    r"|(?<![가-힣])[가-힣]+과(?:\s+\d{4})?(?:\s*-\s*\d+)+"
    r"|(?<![가-힣])[가-힣]+세(?:제|정책|관리|담당|조사|징수)?[과국청사])"
    r"(?:에서|에게|으로|상의|[상에의은는이가을를과와도])?(?![가-힣])"
    r"(?P<article>\s*제\d+조(?:의\d+)?(?:제\d+[항호])*)?"
)
_LAW_SUBTAXES = {
    "소득세": {"양도소득세": ("양도소득", "장기보유특별공제", "장특공제"), "종합소득세": ("종합소득",)},
    "상속증여세": {"상속세": ("상속",), "증여세": ("증여",)},
}


def _tax_text(value):
    return re.sub(r"[\s_-]+", " ", (value or "").casefold()).strip()


def _tax_label(value):
    label = _tax_text(value)
    if label.startswith("「") and label.endswith("」"):
        label = label[1:-1].strip()
    label, is_law = re.subn(_LAW_SUFFIX + "$", "", label)
    label = label.strip()
    if is_law and re.fullmatch(r"상속세\s*및\s*증여세", label):
        label = "상속증여세"
    return _TAX_ALIASES.get(label), bool(is_law)


def _issue_laws(text):
    """쟁점에 적은 법과 뒤에 덧붙인 근거 조문을 구분한다."""
    laws, citations = set(), set()
    start = len(text) - len(text.lstrip())
    for match in _REFERENCE.finditer(text):
        title = match["law"]
        if not title:
            continue
        label, _ = _tax_label(title)
        if label is None:
            continue
        title = title.strip("「」 ")
        article = (match["article"] or "").strip()
        if title == "소득세법" and re.fullmatch(r"제95조(?:제\d+[항호])*", article):
            label = "양도소득세"
        if (article and match.start() != start) or title.endswith(("시행령", "시행규칙")):
            citations.add(label)
        else:
            laws.add(label)
    return laws, citations


def _resolve_tax(item, issue, tax_system, local_tax_item, local_tax_scope, disposition):
    names = set()
    laws, citations = _issue_laws(item.issue)
    systems = {tax_system}
    if local_tax_item or local_tax_scope:
        systems.add("지방세")
    unknown_label = False
    texts = [issue, _REFERENCE.sub(" ", disposition or "")]
    for value in (local_tax_item, item.tax):
        if value:
            label, is_law = _tax_label(value)
            if label is not None:
                (laws if is_law else names).add(label)
                continue
            unknown_label = True
            texts.append(_REFERENCE.sub(" ", value))
    for text in texts:
        names.update(_TAX_ALIASES[m.group()] for m in _TAX_PATTERN.finditer(_tax_text(text)))

    if not laws and not names:
        laws = citations
    names.update(laws)
    for family in laws.intersection(_LAW_SUBTAXES):
        subtypes = _LAW_SUBTAXES[family]
        if not names.difference({family, tax_system}):
            names.update(citations.intersection(subtypes))
            phrase = _normalized(issue)
            names.update(tax for tax, terms in subtypes.items() if any(term in phrase for term in terms))
        if names.intersection(subtypes):
            names.discard(family)

    systems.update(names.intersection(_TAX_NAMES))
    names.difference_update(_TAX_NAMES)
    if len(names) > 1 or len(systems) > 1 or names.difference(_TAX_NAMES[tax_system]):
        # 실제 세목이 있으면 그 이름을, 세목 없이 국세·지방세만 충돌하면 그 구분을 보여 준다.
        conflicts = names | {system for system in systems if names.isdisjoint(_TAX_NAMES[system])}
        return None, "세목 불일치", sorted(conflicts)
    if unknown_label or not names or names.intersection(laws, _LAW_SUBTAXES):
        return None, "세목 불명", []
    return names.pop(), None, []


def _names_topic(topic, phrase):
    query = _normalized(phrase)
    if topic.get("필수어") and not any(_normalized(term) in query for term in topic["필수어"]):
        return False
    if any(_normalized(term) in query for term in topic.get("제외어", [])):
        return False
    if any(re.search(pattern, text) for pattern in topic.get("제외 패턴", []) for text in (phrase, query)):
        return False
    aliases = set(map(_normalized, topic["별칭"]))
    if query in aliases:
        return True
    groups = [list(map(_normalized, group)) for group in topic["핵심어"]]
    if not any(all(term in query for term in group) for group in groups):
        return False
    # 함께 적은 쟁점 중 일부에만 맞는 목록을 내지 않는다. 각 구절에도 이 쟁점의 단서가 있어야 한다.
    parts = re.split(r"\s+(?:및|그리고|and)\s+|[·/;]", phrase)
    terms = aliases.union(term for group in groups for term in group)
    terms.update(map(_normalized, topic.get("필수어", [])))
    return all(any(term in part for term in terms) for part in map(_normalized, parts))


def _matched_topic(tax, issue):
    phrase = _TAX_PATTERN.sub(" ", _tax_text(issue)).strip(" :·,/()[]-")
    candidates = [row for row in _table().get(tax, []) if _names_topic(row, phrase)]
    return candidates[0] if len(candidates) == 1 else None


def _unmatched_guidance(reason, conflicts, tax, issue):
    if reason == "세목 불명":
        return ['다투는 세목을 쟁점이나 tax에 적어 주세요(예: 국세 {"tax": "법인세"}, 지방세 {"tax": "취득세"}). '
                '표에 없는 쟁점은 find_article로 조문 번호를 찾고 law_article로 원문을 확인하세요.']
    if reason == "세목 불일치":
        return ["서로 다른 세목을 입력했습니다. 다투는 세목 하나를 적어 주세요. 표에 없는 쟁점은 find_article로 조회하세요.",
                "충돌한 세목: " + ", ".join(conflicts)]
    query = _normalized(issue)
    metropolitan = (("대도시" in query and "중과" in query) or
                    "metropolitansurtax" in query or "metropolitansurcharge" in query)
    if tax == "취득세" and metropolitan and not any(
        term in query for term in ("제외업종", "직접사용", "excludedindustry", "directuse")
    ):
        return ["취득세 대도시 중과에서 제외 업종·직접 사용을 다투는지 적어 주세요. 표에 없는 쟁점은 find_article로 조회하세요."]
    return ["표에 없는 쟁점입니다. find_article로 조문 번호를 찾은 뒤 law_article로 사실 기준일의 원문을 읽고 요건별로 입증할 사실을 정리하세요."]


def _issue_facts(topic, issue):
    facts = topic["다툴 사실"]
    if topic["세목"] != "법인세":
        return facts
    phrase = _normalized(issue)
    terms = {
        "인정이자": ("인정이자", "deemedinterest", "imputedinterest"),
        "지급이자": ("지급이자", "손금불산입", "업무무관"),
        "대납액": ("소득세대납", "대납액", "상여처분"),
    }
    groups = {group for group, words in terms.items() if any(w in phrase for w in words)}
    if not groups:
        groups = {"상계"} if "상계" in phrase else {"지급이자", "인정이자"}
    return [fact for fact in facts if groups.intersection(fact["쟁점 구분"])]


def _issue_evidence(item: AppealIssue, tax_system, local_tax_item, local_tax_scope, disposition):
    name, day = item.issue, item.fact_date
    issue = _REFERENCE.sub(" ", name)
    tax, reason, conflicts = _resolve_tax(item, issue, tax_system, local_tax_item, local_tax_scope, disposition)
    topic = _matched_topic(tax, issue) if tax else None
    facts = []
    result: dict = {"쟁점": name, "사실 기준일": day}
    if topic:
        result["맞춘 표 세목"] = topic["세목"]
        result["맞춘 표 쟁점"] = topic["표 쟁점"]
        facts = _issue_facts(topic, issue)
        notes = topic.get("안내", [])
        if tax == "법인세" and not any("인정이자" in row["쟁점 구분"] for row in facts):
            notes = []
    else:
        result["미일치 사유"] = reason or "표에 없음"
        notes = _unmatched_guidance(reason, conflicts, tax, issue)
        result["다음 호출"] = _dated_call("find_article", {"keyword": name}, day)
    result["다툴 사실"] = [_fact(row, day) for row in facts]
    result["안내"] = [*notes, _ADDENDA_NOTE]
    result["부칙 확인 호출"] = _addenda_calls(facts, day)
    return result


def evidence_by_issue(issues: list[AppealIssue], tax_system="국세", local_tax_item=None,
                      local_tax_scope=None, disposition=None) -> list[dict]:
    return [_issue_evidence(AppealIssue.model_validate(item), tax_system, local_tax_item, local_tax_scope, disposition)
            for item in issues]
