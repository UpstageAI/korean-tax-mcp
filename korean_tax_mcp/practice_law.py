"""사건일·결산일로 고른 시행본과 메모용 인용."""

import re
from dataclasses import dataclass
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field

from .errors import err, input_error, out_of_scope
from . import _mask_oc, admrul, law, net
from ._law_host import YEAR_ONLY_NOTES
from ._law_host import law_result
from .lawcore import runtime
from .lawcore.addenda import _issue_number, _valid_issue_date, selected_provisions
from .lawcore.edition import _group_as_of, _version_order
from .lawcore.law_article import _same_edition
from .lawcore.law_text import _joined_paragraphs


class When(BaseModel):
    model_config = ConfigDict(extra="forbid", str_strip_whitespace=True)
    date: str = Field(description="YYYYMMDD 또는 종료일이 속하는 연도 YYYY")
    kind: Literal["사건일", "과세기간 종료일", "사업연도"] | None = None
    tax: str | None = Field(
        default=None, description="양도소득세·증여세·상속세·취득세·원천징수·소득세·법인세·부가가치세"
    )
    fiscal_year_end: str | None = Field(default=None, pattern=r"^[0-9]{4}$", description="사업연도 종료 월일 MMDD")


def resolve_when(when, **legacy):
    when = When.model_validate(when)
    year_only = bool(re.fullmatch(r"[0-9]{4}", when.date))
    rule = runtime.active.profile.date_rules.get(when.tax)
    if when.kind:
        kind, reason = when.kind, f"직접 지정한 {when.kind} 기준"
    elif when.tax and not rule:
        raise ValueError("when.tax의 기준을 정할 수 없습니다. when.kind를 지정하세요.")
    elif when.fiscal_year_end and not when.tax:
        kind, reason = "사업연도", "지정한 사업연도 종료일 기준"
    elif rule:
        kind, label = rule
        reason = f"{when.tax}는 {label} 기준"
    elif year_only:
        kind, reason = "과세기간 종료일", "입력한 연도의 과세기간 종료일 기준"
    else:
        kind, reason = "사건일", "입력한 사건일 기준"

    if kind == "사건일" and year_only:
        raise ValueError(f"사건일 필요: when.date에 월·일까지 입력하세요. 예: {when.date}0630")
    fiscal = when.fiscal_year_end
    if fiscal and not (kind == "사업연도" or (kind == "과세기간 종료일" and when.tax == "법인세")):
        raise ValueError("fiscal_year_end는 법인세 과세기간 또는 kind='사업연도'와 함께 입력하세요.")
    if not re.fullmatch(r"[0-9]{4}(?:[0-9]{4})?", when.date):
        raise ValueError("when.date는 YYYYMMDD 또는 YYYY로 입력하세요.")
    end = fiscal or "1231"
    try:
        day = law.as_of_or_today(when.date + end if year_only else when.date)
    except ValueError:
        raise ValueError("when.date와 종료 월일로 만든 날짜가 달력에 없습니다.") from None
    if fiscal and not day.endswith(fiscal):
        raise ValueError("when.date의 월일과 fiscal_year_end가 다릅니다. 사업연도 종료일을 확인하세요.")
    if year_only:
        label = "사업연도 종료일" if when.tax == "법인세" or kind == "사업연도" else kind
        reason = f"{when.date}년 {label}({int(end[:2])}월 {int(end[2:])}일) 기준"
        if when.tax in YEAR_ONLY_NOTES:
            reason += ". " + YEAR_ONLY_NOTES[when.tax]
    for name, value in legacy.items():
        if value is not None and str(value).strip() and law.as_of_or_today(value) != day:
            raise ValueError(
                f"when의 기준일({day})과 {name}({value})가 다릅니다. 어느 날짜를 쓸지 정해 다시 입력하세요."
            )
    return {"기준일": day, "근거": reason}


@dataclass
class EditionGroup:
    history: list
    selected: dict | None
    peers: list
    reason: str = ""


def edition_group(name, day, *, administrative=False):
    """기준일의 시행본을 모은 뒤 공포일과 비교 가능한 번호로만 인용 판을 고른다."""
    history = admrul.versions(name) if administrative else law._versions(name)
    date_key, number_key = ("발령일자", "발령번호") if administrative else ("공포일자", "공포번호")
    group = _group_as_of((r for r in history if r.get("시행일자")), day)
    if len(group) < 2:
        return EditionGroup(history, next(iter(group), None), [])
    if any(not _valid_issue_date(r.get(date_key)) for r in group):
        return EditionGroup(history, None, group, f"같은 시행일 판의 {date_key}를 확인할 수 없어 선후를 가릴 수 없습니다.")
    if administrative:
        group.sort(key=lambda r: (r[date_key], _issue_number(r.get(number_key))))
    else:
        group.sort(key=_version_order)
    latest = [r for r in group if r[date_key] == group[-1][date_key]]
    if len(latest) > 1:
        numbers = [_issue_number(r.get(number_key)) for r in latest]
        if not all(numbers) or len({n[:-1] for n in numbers}) > 1 or numbers[-2] == numbers[-1]:
            return EditionGroup(history, None, group, f"시행일과 {date_key}가 같은 판의 {number_key}로 선후를 가릴 수 없습니다.")
    return EditionGroup(history, group[-1], group[:-1])


def attach_peers(out, group, name, article, administrative, missing):
    if not group.peers:
        return
    read = admrul.selected_addenda if administrative else selected_provisions
    results = net.batch(lambda row: read(name, article, row), group.peers)
    peers = []
    for row, (found, error) in zip(group.peers, results):
        day = row.get("발령일자" if administrative else "공포일자") or ""
        no = row.get("발령번호" if administrative else "공포번호") or ""
        detail = {"공포일": day, "공포번호": no, "적용 시행일": row["시행일자"]}
        if error:
            detail["확인 상태"] = "확인 불가"
            reason = _mask_oc(str(error))
        else:
            detail.update(found["선택 판 부칙"])
            reason = found.get("부분 결과")
        if reason:
            detail["부분 결과"] = reason
            missing.append(f"같은 시행일 판({day}, {no or '번호 미확인'}: {reason})")
        peers.append(detail)
    out["같은 시행일 판"] = peers


def unresolved_group(group, name, article, administrative):
    missing = [group.reason]
    out = {"법령": name, "조": article, "선택 판 부칙": "확인 불가 — " + group.reason,
           "뒤 개정 적용례": "확인 불가 — " + group.reason}
    attach_peers(out, group, name, article, administrative, missing)
    out["부분 결과"] = " ".join(missing)
    return out


def edition_metadata(edition, article):
    """조 단건 응답의 기본정보로 연혁 목록에서 생략된 공포 정보를 채운다."""
    raw = law._jo(edition["법령일련번호"], edition["시행일자"], law.jo6(article))
    body = raw.get("법령", raw) if isinstance(raw, dict) else {}
    info = body.get("기본정보") if isinstance(body, dict) else None
    if not isinstance(info, dict):
        return edition
    if not _same_edition(edition, info, edition["법령명한글"]):
        raise ValueError("조문 원문과 선택한 시행본의 정보가 다릅니다.")
    return {**edition, **{k: v for k, v in info.items() if v}}


def _written_date(raw):
    if not raw or not re.fullmatch(r"[0-9]{8}", str(raw)):
        return ""
    try:
        day = law.as_of_or_today(raw)
    except ValueError:
        return ""
    return f"{day[:4]}. {int(day[4:6])}. {int(day[6:])}."


_CITABLE_SCOPE = re.compile(r"제[0-9]+[항호](?:의[0-9]+)?(?:[, ]+제[0-9]+[항호](?:의[0-9]+)?)*")


def _citation(source, article, scope, kind, number, published, change):
    match = re.fullmatch(r"(?:제\s*)?([0-9]+(?:-[0-9]+)*)(?:\s*호)?", str(number or "").strip())
    if not match:
        return "인용 보류 — 시행본의 공포번호 또는 발령번호를 확인할 수 없습니다."
    pub, effective = _written_date(published), _written_date(source.get("적용 시행일"))
    if not kind or not pub or not effective:
        return "인용 보류 — 공포 종류·공포일·시행일을 확인할 수 없습니다."
    location = article
    if scope:
        # 앞 항에 묶여 함께 온 항('제20항~제22항')은 지정한 항이 아니므로 인용 위치에는 적지 않는다
        selected = re.sub(r"(제[0-9]+항)~제[0-9]+항", r"\1", source.get("반환 범위", ""))
        note = source.get("안내", "")
        # '제2항 제1호, 2'는 호 목록이다. 본문도 그렇게 골랐으므로 실은 호('반환 범위')를 그대로 적는다
        paragraphs = None if law._호_목록_파싱(scope) else law._normalize_paragraph_spec(scope)[2]
        if paragraphs:
            # 앞 항에 묶여 온 항은 묶음의 첫 항도 지정했을 때만 본문에 실린다
            present = {h for label, text in law._split_paragraphs(source.get("본문", ""))[1] if label in paragraphs
                       for h in (label, *_joined_paragraphs(text))}
            if not present.issuperset(paragraphs):
                return "인용 보류 — 요청한 항을 모두 원문에서 확인할 수 없습니다."
            selected = ", ".join(paragraphs)   # 모두 실렸으므로 지정한 항을 그대로 적는다
        if not _CITABLE_SCOPE.fullmatch(selected) or "없" in note or "확인되지 않음" in note:
            return "인용 보류 — 요청한 항·호를 원문에서 확인할 수 없습니다."
        location += selected.replace(" ", "").replace(",", ", ")
    no = match[1].lstrip("0") or "0"
    verb = change if change in ("제정", "전부개정") else "개정"
    return f"「{source['법령']}」({pub} {kind} 제{no}호로 {verb}된 것, {effective} 시행) {location}"


def statute_citation(source, edition, article, scope):
    """인용 줄과 뒤 개정을 찾을 공포일·공포번호를 같은 조문 응답에서 얻는다."""
    if source.get("error"):
        return "인용 보류 — 기준일 시행본의 조문을 확인할 수 없습니다.", None
    info = edition_metadata(edition, article)
    published = info.get("공포일자")
    if not info.get("공포번호"):
        return "인용 보류 — 시행본의 공포번호를 확인할 수 없습니다.", info
    if source.get("확인 범위") not in (f"{article} 본문", f"{article} 삭제 표시"):
        return "인용 보류 — 기준일 시행본의 조문을 확인할 수 없습니다.", info
    kind = info.get("법종구분") or info.get("법령구분명") or info.get("법령종류명")
    if isinstance(kind, dict):
        kind = kind.get("content")
    name = source["법령"]
    if name.endswith("시행령"):
        kind = "대통령령"
    elif name.endswith("시행규칙") and kind in ("부령", "총리령"):
        ministry = info.get("소관부처") or info.get("소관부처명")
        if isinstance(ministry, dict):
            ministry = ministry.get("content") or ministry.get("소관부처명")
        if isinstance(ministry, str) and re.fullmatch(r"[가-힣]+부", ministry.strip()):
            kind = ministry.strip() + "령"
    elif not kind and name.endswith(("법", "법률")):
        kind = "법률"
    change = info.get("제개정구분") or info.get("제개정구분명")
    return _citation(source, article, scope, kind, info.get("공포번호"), published, change), info


def administrative_citation(source, scope, lines, edition):
    if not source.get("기준일") or "admRulSeq=" not in source["링크"] or source["본문"].startswith("조문 없음"):
        return "인용 보류 — 기준일 발령본의 조문을 확인할 수 없습니다.", None
    if scope:
        spec = law._호_목록_파싱(scope)
        selected = law._호_목록_본문(lines, scope, spec) if spec else None
        if not spec and law._pick_paragraph(lines, scope):
            hang, ho, many = law._normalize_paragraph_spec(scope)
            selected = {"반환 범위": ", ".join(many) if many else " ".join(filter(None, (hang, ho)))}
        source = {**source, "본문": lines, **(selected or {})}
    kind = re.fullmatch(r"행정규칙\(([^()]+)\)", source.get("구분", ""))
    instrument = (source.get("소관") or "") + kind[1] if kind else ""
    published = source.get("발령일")
    change = edition.get("제개정구분") or edition.get("제개정구분명")
    return _citation(source, source["조"], scope, instrument, source.get("발령번호"), published, change), edition


def provision_jobs(name, article, day, edition, administrative, group):
    def selected():
        if not edition:
            raise ValueError("조문과 같은 시행본을 확인할 수 없습니다.")
        if administrative:
            return admrul.selected_addenda(name, article, edition)
        return selected_provisions(name, article, edition)

    def later():
        if not edition:
            raise ValueError("조문과 같은 시행본을 확인할 수 없습니다.")
        if administrative:
            return admrul.later_provisions(name, article, edition, history=group.history)
        return law.addenda_for_event(name, article, day, after_promulgated=edition)

    return {"선택 판 부칙": selected, "뒤 개정 적용례": later}


def attach_provisions(out, key, fetched, missing):
    provisions, error = fetched
    if error:
        reason = _mask_oc(str(error))
        out[key] = "확인 불가 — " + reason
    else:
        reason = provisions.get("부분 결과")
        out.update({k: v for k, v in provisions.items() if k != "부분 결과"})
    if reason:
        missing.append(f"{key}({reason})")


def dated_addenda(name, article, decision, promulgated, since, n, line_offset):
    day = decision["기준일"]

    def filtered():
        return law_result(law.addenda(
            name, article or None, day if promulgated else None, day if since else None, n, line_offset=line_offset
        ), "입력")

    if not article and not promulgated:
        return input_error("when은 article 또는 promulgated와 함께")

    group = edition_group(name, day)
    administrative = not (group.selected or group.peers)
    if administrative:
        group = edition_group(name, day, administrative=True)
        article = admrul.normalize(article)
    norm = article if administrative or not article else law.normalize_article(article)[0]
    if group.reason:
        out = unresolved_group(group, name, norm, administrative)
        if promulgated or since:
            (result, error), = net.batch(lambda job: job(), [filtered])
            out.update(err(error) if error else result)
        if not article:
            out.pop("뒤 개정 적용례")
        return {**out, "기준일 결정": decision}
    edition = group.selected
    if not administrative:
        primary = filtered if promulgated or since else lambda: law.addenda_for_event(
            name, article, day, with_search_scope=True
        )

        if norm and not (edition.get("공포번호") and edition.get("공포일자")):
            try:
                edition = edition_metadata(edition, norm)
            except (OSError, RuntimeError, LookupError, ValueError):
                edition = None
    else:
        if not edition and article:
            return {**out_of_scope("해당 법령의 기준일 시행본을 확인할 수 없습니다."), "기준일 결정": decision}

        def primary():
            if promulgated or since:
                return filtered()
            return {"법령": name, "조": article, "사건 일자": day, "사건 일자 시행본": edition["시행일자"]}

    provisions = provision_jobs(name, norm, day, edition, administrative, group)
    if not article:
        del provisions["뒤 개정 적용례"]
    (out, error), *results = net.batch(lambda job: job(), [primary, *provisions.values()])
    if error:
        out = err(error)
    else:
        out = law_result(out, "입력")
    event_scope = out.pop("찾아본 범위", "")
    out["기준일 결정"] = decision
    missing = ["부칙"] if out.get("error") else []
    for key, fetched in zip(provisions, results):
        attach_provisions(out, key, fetched, missing)
    if event_scope:
        out["찾아본 범위"] = "\n".join(filter(None, (out.get("찾아본 범위"), event_scope)))
    attach_peers(out, group, name, norm, administrative, missing)
    if missing:
        out["부분 결과"] = "확인하지 못한 항목: " + ", ".join(missing)
    return out
