"""시행일 기준 조문 조회와 법제처 응답 가공."""

import re
import urllib.parse


_IMG = re.compile(r"<img\b[^>]*?src=\"([^\"]+)\"[^>]*>", re.I)


def _strip_img(body):
    """본문의 <img …> 태그를 '[그림 N]' 표시로 바꾸고 링크 목록을 따로 돌려준다(계산식 그림 — 글자 상자는 본문에 남음)."""
    links = []
    def rep(m):
        links.append(m.group(1)); return f"[그림 {len(links)}]"
    body = _IMG.sub(rep, body)
    body = re.sub(r"</?img\b[^>]*>", "", body, flags=re.I)
    return body, [f"[그림 {i}] {u}" for i, u in enumerate(links, 1)]


def texts(o):
    if isinstance(o, dict):
        for k, v in o.items():
            if k.endswith("내용") and k != "개정문내용" and isinstance(v, str): yield v
            elif k.endswith("내용") and k != "개정문내용" and isinstance(v, list) and all(isinstance(x, str) for x in v):
                yield "\n".join(v)   # 여러 줄짜리 목(가·나·다)은 문자열 목록으로 온다 — 빠뜨리면 공제율 등 핵심 문언이 사라짐
            elif isinstance(v, list) and v and all(isinstance(x, list) for x in v):
                for row in v: yield "\n".join(x for x in row if isinstance(x, str))
            else: yield from texts(v)
    elif isinstance(o, list):
        for v in o: yield from texts(v)


_DRF_PARAGRAPH_MARK = re.compile(r"^(\s*)<(1[6-9]|20)>(?=[ \t])")


def article(law, article_no, as_of, *, normalize_article, version_row, jo6,
            fetch_article, name_notes, hang_circled, edition=None):
    """시행본을 골라 해당 조문을 조회하고 응답을 구성한다."""
    norm, _ = normalize_article(article_no)
    row = edition if edition is not None else version_row(law, as_of)
    if not row: return {"error": f"'{law}'를 찾지 못했거나 {as_of or '오늘'} 이전 시행본이 없음 — 정식 법령명 확인"}
    mst, ef = row["법령일련번호"], row["시행일자"]
    d = fetch_article(mst, ef, jo6(norm))
    lines = [
        _DRF_PARAGRAPH_MARK.sub(lambda match: match[1] + hang_circled(int(match[2])), t.strip())
        for t in texts(d.get("법령", d)) if t.strip()
    ]
    # DRF 응답 구조상 "항"→"호" 순회가 "조문내용"보다 먼저 yield될 수 있으므로
    # 조 제목 라인(제N조(...) 형태)과 편·장·절·관 제목을 명시적으로 분리한다.
    HEAD_RE = re.compile(r'^제\d+조(?:의\d+)?\s*\(')
    GUAN_RE = re.compile(r'^제\d+(관|장|절|관)\b')
    head = None
    body_lines = []
    for ln in lines:
        if GUAN_RE.match(ln):
            continue  # 편·장·절·관 제목 제거
        if HEAD_RE.match(ln) and head is None:
            head = ln  # 조 제목 라인 저장 (맨 앞에 배치)
            continue
        body_lines.append(ln)
    if head is not None:
        # 머리말 라인에서 개정/신설 표시 제거 (완전 태그 + 잘린 꺾쇠)
        head = re.sub(r'<개정[^>]*>|<개정\b|<신설[^>]*>|<신설\b', '', head).strip()
        body_lines.insert(0, head)
    body, imgs = _strip_img("\n".join(body_lines))
    name = row.get("법령명한글") or law
    out = {"법령": name, "조": norm, "적용 시행일": ef, "본문": body or "조문 없음 — 조번호 확인",
           "링크": f"https://www.law.go.kr/법령/{urllib.parse.quote(name)}/{norm}"}
    if imgs: out["그림"] = imgs
    out.update(name_notes(law, as_of))
    return out
