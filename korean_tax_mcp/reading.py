"""law_article 읽기 주의 — 돌려준 본문의 단서·우선·제외·한정·의제·준용·간주 구절 원문(최대 3개).

대상 텍스트: 이번 호출에서 실제로 돌려주는 본문(paragraph·keyword로 좁혔으면 좁힌 본문).
표시 태그(<개정 …>, <신설 …>, <전문개정 …>)는 찾기 전에 지운다.
본문이 비었거나 error면 아무것도 붙이지 않는다.
"""
import re
from typing import Optional

from . import law


def _clean_body(body: str) -> str:
    """표시 태그 제거. <개정 …>, <신설 …>, <전문개정 …>, <타법개정 …>."""
    return re.sub(r"<(?:개정|신설|전문개정|타법개정)(?:[^>]*?|)>", "", body)


def _remove_delete_only_lines(body: str) -> str:
    """'삭제 <…>'만 있는 줄은 건너뛴다."""
    lines = body.split("\n")
    out = []
    for ln in lines:
        s = ln.strip()
        if re.match(r"^삭제\s*<", s) and len(s) < 20:
            continue
        out.append(ln)
    return "\n".join(out)


_HANG = re.compile(r"^([①-⑳])\s*")
_HO = re.compile(r"^(\d+)(?:의(\d+))?\.\s*")
_MOK = re.compile(r"^[가-하]\.\s*")
_SENTENCE_END = re.compile(r"(?<=[가-힣)])\.")
APPLICATION = re.compile(r"준용하지\s*아니한다|준용한다|준용하며|준용하여|준용하는")
DEEMING = re.compile(r"간주하지\s*아니한다|간주한다")


def _sentences_with_locations(text: str):
    """본문 순서대로 항·호 위치와 문장을 반환한다."""
    hang = ho = ""
    for line in text.splitlines():
        line = line.lstrip()
        marker = _HANG.match(line)
        if marker:
            hang = f"제{law.hang_num(marker[1])}항"
            ho = ""
            line = line[marker.end():]
        marker = _HO.match(line)
        if marker:
            ho = f"제{marker[1]}호" + (f"의{marker[2]}" if marker[2] else "")
        else:
            marker = _MOK.match(line)
        if marker:
            line = line[marker.end():]
        location = " ".join(filter(None, (hang, ho))) or "본문"
        start = 0
        for end in _SENTENCE_END.finditer(line):
            sentence = line[start:end.end()].strip()
            if sentence:
                yield sentence, location
            start = end.end()
        if line[start:].strip():
            yield line[start:].strip(), location


def _find_parenthesized(text: str, start: int) -> Optional[tuple[int, int]]:
    """text[start]에서 '('를 찾았을 때 짝 맞는 괄호 묶음 (start, end) 반환.

    중첩 괄호가 있으면 그 짝이 끝날 때까지 함께 건너뛴다.
    """
    depth = 0
    inner_start = -1
    for i in range(start, len(text)):
        if text[i] == "(":
            if depth == 0:
                inner_start = i
            depth += 1
        elif text[i] == ")":
            depth -= 1
            if depth == 0 and inner_start >= 0:
                return (inner_start, i + 1)
    return None


def _truncate_exclusion_limit_legal(text: str, keyword_end: int) -> str:
    """제외·한정·의제(괄호 밖 문장): … + 찾은 말이 끝나는 곳에서 끝나는 119자"""
    # 찾은 말 끝에서 119자 전까지 거슬러 올라감
    start = max(0, keyword_end - 118)
    chunk = text[start:keyword_end + 1]
    if len(chunk) > 119:
        chunk = "…" + chunk[-119:]
    elif len(text) > 120 and start > 0:
        chunk = "…" + chunk
    return chunk


def _classify_sentence(sentence: str, pos_info: str) -> list[dict]:
    """문장 분류: 단서·우선·제외·한정·의제 및 준용·간주를 분류한다.

    준용·간주는 한 문장의 다른 단서와 함께 표시할 수 있다.
    같은 위치·원문은 중복 제거.
    반환: 분류 결과 목록 (한 문장에서 여러 개 나올 수 있음 - 제외 괄호 묶음).
    """
    results = []

    # 단서: 다만, 으로 시작 또는 그러하지 아니하다
    if sentence.startswith("다만,") or sentence.startswith("다만 "):
        results.append({"종류": "단서", "원문": sentence, "위치": pos_info})
    elif "그러하지 아니하다" in sentence:
        results.append({"종류": "단서", "원문": sentence, "위치": pos_info})

    # 우선: 불구하고
    if "불구하고" in sentence and not any(r["종류"] == "단서" for r in results):
        results.append({"종류": "우선", "원문": sentence, "위치": pos_info})

    # 제외: 제외한다, 제외하고 - 여러 괄호 묶음 가능
    for excl_match in re.finditer(r"제외한다|제외하고", sentence):
        pos = excl_match.start()
        # 괄호 안인지 확인
        before = sentence[:pos]
        last_open = before.rfind("(")
        if last_open >= 0:
            pair = _find_parenthesized(sentence, last_open)
            if pair and pos < pair[1]:
                parens_text = sentence[pair[0]:pair[1]]
                results.append({"종류": "제외", "원문": parens_text, "위치": pos_info})
                continue

        # 괄호 밖
        end = sentence.find(".", pos)
        if end == -1:
            end = len(sentence)
        full_sentence = sentence[:end + 1] if end < len(sentence) else sentence
        results.append({"종류": "제외", "원문": full_sentence, "위치": pos_info})

    # 한정: 한정한다, 한정하여, 한정하는
    if re.search(r"한정한다|한정하여|한정하는", sentence):
        if not any(r["종류"] in ("단서", "우선", "제외") for r in results):
            results.append({"종류": "한정", "원문": sentence, "위치": pos_info})

    # 의제: 본다(문장 끝), 보지 아니한다
    if re.search(r"으로 본다\.$|것으로 본다\.$", sentence):
        if not any(r["종류"] in ("단서", "우선", "제외", "한정") for r in results):
            results.append({"종류": "의제", "원문": sentence, "위치": pos_info})
    elif "보지 아니한다" in sentence:
        if not any(r["종류"] in ("단서", "우선", "제외", "한정") for r in results):
            results.append({"종류": "의제", "원문": sentence, "위치": pos_info})

    for kind, pattern in (("준용", APPLICATION), ("간주", DEEMING)):
        match = pattern.search(sentence)
        if match:
            quote = sentence
            if len(quote) > 120:
                quote = _truncate_exclusion_limit_legal(quote, match.end() - 1)
            results.append({"종류": kind, "원문": quote, "위치": pos_info})

    # 길이 제한 처리
    for r in results:
        if r["종류"] in ("단서", "우선"):
            if len(r["원문"]) > 120:
                r["원문"] = r["원문"][:119] + "…"
        elif r["종류"] in ("한정", "의제"):
            kw_match = re.search(r"한정한다|한정하여|한정하는|으로 본다\.$|것으로 본다\.$|보지 아니한다", r["원문"])
            if kw_match and len(r["원문"]) > 120:
                r["원문"] = _truncate_exclusion_limit_legal(r["원문"], kw_match.end())

    return results if results else []


def _is_duplicate(existing: list[dict], new: dict) -> bool:
    """같은 위치·원문이면 중복."""
    for e in existing:
        if e["위치"] == new["위치"] and e["원문"] == new["원문"]:
            return True
    return False


def extract_reading_notes(body: str) -> tuple[list[dict], Optional[int]]:
    """본문(body)에서 읽기 주의 추출.

    반환: (노트 목록, 더 있음 개수 또는 None).
    본문은 이미 _article_body_with_scope에서 결정된 최종 본문.
    """
    if not body:
        return [], None

    cleaned = _clean_body(body)
    cleaned = _remove_delete_only_lines(cleaned)

    if not cleaned.strip():
        return [], None

    results: list[dict] = []

    for sentence, pos_info in _sentences_with_locations(cleaned):
        notes = _classify_sentence(sentence, pos_info)
        for note in notes:
            if not _is_duplicate(results, note):
                # 길이 재확인 (분류 중 이미 잘랐지만 재확인)
                if len(note["원문"]) > 120:
                    note["원문"] = note["원문"][:119] + "…"
                results.append(note)

    # 종류 우선순위 → 본문에 나온 순서로 정렬
    priority = {"단서": 0, "우선": 1, "제외": 2, "한정": 3, "의제": 4, "준용": 5, "간주": 6}
    results.sort(key=lambda x: priority[x["종류"]])

    # 최대 3개
    capped = results[:3]
    remaining = len(results) - 3 if len(results) > 3 else 0

    return capped, remaining if remaining > 0 else None
