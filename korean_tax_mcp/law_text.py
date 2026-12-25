"""조문 글 가공 — 조·항·호 번호 읽기, 항·호 고르기, 긴 조문 줄이기, 낱말 찾기.

법제처를 부르지 않고 캐시도 쓰지 않는 함수만 둔다. 조회는 law.py에 있고, law.py가 이 이름들을 그대로 다시 내보낸다.
"""
import re


def _list(x): return x if isinstance(x, list) else ([x] if x else [])


# ── 항 번호 ①~⑳ ↔ 1~20 (U+2460~U+2473) — 법제처 본문·인용·보기 번호가 모두 이 원문자를 쓴다 ──
def hang_circled(n):
    """1 → '①', …, 20 → '⑳'. 범위 밖이면 None."""
    return chr(0x2460 + n - 1) if 1 <= n <= 20 else None


def hang_num(s):
    """'①' → 1, …, '⑳' → 20. 원문자가 아니면 None(첫 글자만 본다)."""
    if not s or not (0x2460 <= ord(s[0]) <= 0x2473): return None
    return ord(s[0]) - 0x2460 + 1


_ARTICLE_RE = re.compile(
    r"(?:제\s*)?\d+\s*조\s*(?:의\s*\d+)?"
    r"|"
    r"(?:제\s*)?\d+\s*의\s*\d+"
    r"|"
    r"\d+\s*-\s*\d+"
    r"|"
    r"\d+"
)
def normalize_article(raw):
    """'26의2', '26조의2', '제26조의2', '26-2', '26_2', '§26의2', 'Art. 26-2' → '제26조의2'.
    '10', '10조', '제10조' → '제10조'.
    항·호가 붙은 입력('제26조의2 제1항', '26의2①')은 조 부분만 정규화하고 항 정보는 분리.
    '의정서'처럼 숫자가 아닌 값은 그대로 반환.
    정규화 실패 시 ValueError."""

    if raw is None:
        return None, None
    s = raw.strip()
    if not s:
        return None, None

    # 조약 '의정서' 등 숫자 아닌 값은 그대로 통과
    if not _ARTICLE_RE.search(s):
        return s, None

    # §/Art./영문 접두사 제거 (공백 포함)
    s2 = re.sub(r"^\s*(?:§|Art\.|Article)\s*", "", s)

    # 조 번호는 맨 앞 '제N조(의M)'·'N의M'·'N-M'만 읽고, 뒤에 오는 항·호 숫자는 조 번호에 섞지 않는다
    # ('제17조 제2항 제2호'가 제172조로 읽히던 문제)
    m = re.match(r"\s*(?:제\s*)?(\d+)\s*(?:조)?\s*(?:(?:의|-|_)\s*(\d+))?", s2)
    if not m:
        raise ValueError("조문은 '제52조' 형식 — 예: '제52조', '26의2', '26-2'")
    main_no = int(m.group(1))
    branch_no = int(m.group(2)) if m.group(2) else 0

    # 나머지에서 항(①~⑳ 또는 'N항') 우선, 항이 없으면 호('N호')
    rest = s2[m.end():]
    hang_info = None
    c = re.search(r"[①-⑳]", rest)
    h = re.search(r"(?:제\s*)?(\d+)\s*항", rest)
    if c:
        hang_info = f"제{hang_num(c.group(0))}항"
    elif h:
        hang_info = f"제{h.group(1)}항"
    else:
        ho = re.search(r"(?:제\s*)?(\d+)\s*호", rest)
        if ho:
            hang_info = f"제{ho.group(1)}호"

    norm = f"제{main_no}조" + (f"의{branch_no}" if branch_no else "")
    return norm, hang_info


def article_scope(raw):
    """조 번호 뒤에 지정된 항·호 표현을 원문 그대로 반환한다."""
    s = re.sub(r"^\s*(?:§|Art\.|Article)\s*", "", str(raw or ""))
    match = re.match(r"\s*(?:제\s*)?\d+\s*(?:조)?\s*(?:(?:의|-|_)\s*\d+)?", s)
    if not match:
        return ""
    rest = s[match.end():].strip()
    return rest if re.match(r"[①-⑳]|(?:제\s*)?\d+\s*[항호]", rest) else ""


def requested_ho(raw):
    """'제17조 제2항 제2호' → '제2호'. 항과 호가 함께 왔을 때 호만 돌려줌(없으면 None)."""
    if not raw: return None
    rest = article_scope(raw)
    if not (re.search(r"[①-⑳]", rest) or re.search(r"\d+\s*항", rest)): return None
    ho = re.search(r"(?:제\s*)?(\d+)\s*호", rest)
    if ho: return f"제{ho.group(1)}호"
    c = re.search(r"[①-⑳]\s*(\d+)\s*$", rest)    # '제17조②2'
    return f"제{c.group(1)}호" if c else None


def ho_text(body, hang, ho):
    """본문에서 hang(예: '제2항') 안의 ho(예: '제2호') 줄과 그 아래 목(가.·나.)까지 잘라 돌려줌. 못 찾으면 ''."""
    try:
        hn = int(re.sub(r"\D", "", hang)); hon = _ho_tuple(ho)
    except ValueError:
        return ""
    if not hon: return ""
    lines = body.split("\n")
    mark = hang_circled(hn)
    start = next((i for i, ln in enumerate(lines) if mark and ln.lstrip().startswith(mark)), None)
    if start is None: return ""
    out = []
    for ln in lines[start + 1:]:
        t = ln.lstrip()
        if re.match(r"^[①-⑳]", t): break                       # 다음 항
        m = _HO_LINE.match(t)
        if m:
            if out: break                                           # 다음 호(9의2 포함)
            if (int(m.group(1)), int(m.group(2) or 0)) == hon: out.append(ln)
            continue
        if out: out.append(ln)                                      # 목·이어지는 줄
    return "\n".join(out)


def _name_key(name):
    return re.sub(r"\s+", "", name or "")


def _last_cell(line):
    """표 한 줄의 마지막 칸 글자(테두리 줄에 걸친 병합 칸 값 포함). 표 줄이 아니면 ''."""
    t = line.rstrip()
    if not t or t[-1] not in "│┤": return ""
    t = t[:-1]
    cut = max(t.rfind(ch) for ch in "│┤┼├")
    return t[cut + 1:].strip(" ─") if cut >= 0 else ""


def _payload_units(p):
    return [u for u in _list(p.get("조문", {}).get("조문단위")) if isinstance(u, dict)] if p else []


def _jo_str(no, br): return f"제{int(no)}조" + (f"의{int(br)}" if br and br != "00" else "")


def _article_mentioned(line, norm):
    """부칙 줄이 이 조를 가리키는지 — '제87조'는 '제87조의2'와 구별."""
    line = re.sub(r"^\s*(?:부칙\s*)?제\d+조(?:의\d+)?\s*\([^)]*\)", "", line)
    line = re.sub(r"부칙\s*제\d+조(?:의\d+)?", "", line)
    # 다른 법령을 명시하여 인용한 조문은 이 법령의 조로 잡지 않는다.
    line = re.sub(r"「[^」]+」\s*(?:의\s*)?제\d+조(?:의\d+)?", "", line)
    if re.search(re.escape(norm) + r"(?!\s*의\s*\d|\d)", line):
        return True
    key = lambda value: tuple(map(int, re.findall(r"\d+", value)))
    for match in re.finditer(r"(제\d+조(?:의\d+)?)부터\s*(제\d+조(?:의\d+)?)까지", line):
        if key(match[1]) <= key(norm) <= key(match[2]):
            return True
    return False


def _kw_split(kw):
    words = re.findall(r"[가-힣A-Za-z0-9]+", kw)
    return list(dict.fromkeys(
        re.sub(r"(?<=[가-힣]{2})(?:으로|에서|에게|까지|부터|의|을|를|은|는|에)$", "", word)
        for word in words if word not in {"등", "및", "그", "대한", "관한"}
    ))


def _sentences_with_keywords(text, kw_words, max_chars=200):
    """키워드 단어가 모두 들어간 문장 1~2개(각 200자 이내)."""
    if not text or not kw_words:
        return []
    parts = re.split(r"\n+|(?<=。)|(?<=[^\d]\.)(?=\s|$)", text)
    sents = [part.strip() for part in parts if part.strip()]
    # 키워드 단어가 하나라도 포함된 문장 중, 많이 포함된 순서로 상위 2개
    scored_sents = []
    for s in sents:
        positions = [s.lower().find(w.lower()) for w in kw_words]
        hits = [pos for pos in positions if pos >= 0]
        if hits:
            start = max(0, min(min(hits) - max_chars // 3, len(s) - max_chars))
            scored_sents.append((len(hits), s[start:start + max_chars]))
    scored_sents.sort(key=lambda x: -x[0])
    return [s for _, s in scored_sents[:2]]


def _title_compress(s):
    """제목 정규화: 가운뎃점(ㆍ·)과 공백을 단어 구분자로 쓴 뒤,
    낱말 중 '등'·'등의'만 제거하고 이어 붙인다.

    예: '경정 등의 청구' → '경정청구', '가산세 감면 등' → '가산세감면',
         '사업자등록' → '사업자등록', '등기ㆍ등록 등' → '등기등록'
    """
    if not s:
        return ""
    # 가운뎃점을 공백으로 바꿔 단어 경계를 만든 뒤 분할
    s = s.replace("ㆍ", " ").replace("·", " ")
    words = s.split()
    words = [w for w in words if w not in ("등", "등의")]
    return "".join(words)


def _title_score(keyword, title, kw_words):
    if not title:
        return 0
    comp_kw = _title_compress(keyword)
    comp_title = _title_compress(title)
    tl = title.lower()
    if comp_kw and comp_title and comp_kw == comp_title:
        # 제목 압축형과 키워드 압축형이 완전히 같음 → 맨 위로 올리는 큰 가산점
        return 1000 + sum(title.count(w) for w in kw_words)
    if comp_kw and comp_title and comp_kw in comp_title:
        # 제목 압축형에 키워드 압축형이 들어 있음 → '모든 단어 있음'과 같게 취급
        return 100 + sum(title.count(w) for w in kw_words)
    if all(w.lower() in tl for w in kw_words):
        return 100 + sum(title.count(w) for w in kw_words)
    return sum(1 for w in kw_words if w.lower() in tl)


def _항_번호_파싱(s):
    """'①'·'1'·'제1항'·'2항' → '제N항'. N=1~20만 유효, 아니면 None."""
    if len(s) == 1 and hang_num(s):
        return f"제{hang_num(s)}항"
    m = re.match(r"^제(\d+)항", s)
    if m and 1 <= int(m.group(1)) <= 20:
        return f"제{m.group(1)}항"
    m = re.match(r"^(\d+)항", s)
    if m and 1 <= int(m.group(1)) <= 20:
        return f"제{m.group(1)}항"
    m = re.match(r"^(\d+)$", s)
    if m and 1 <= int(m.group(1)) <= 20:
        return f"제{m.group(1)}항"
    return None


def _호_문자열_파싱(s):
    """'2호'·'제2호' → '제2호'. 숫자+호, 없으면 None."""
    if not s:
        return None
    m = re.match(r"^제(\d+)호$", s)
    if m:
        return f"제{m.group(1)}호"
    m = re.match(r"^(\d+)호$", s)
    if m:
        return f"제{m.group(1)}호"
    return None


def _normalize_paragraph_spec(spec):
    """'①'·'1'·'제1항'·'②2호'·'제2항 제2호'·'제2항제2호'·'2,3' 등을 파싱.

    반환: (항번호_또는_None, 호번호_또는_None, 여러항목록_또는_None)
    - 항+호(P1): ("제2항", "제2호", None)
    - 단일 항(기존): ("제2항", None, None)
    - 여러 항(P3): (None, None, ["제2항", "제3항"])
    - 해석 불가(P5): (None, None, None)
    """
    if spec is None:
        return None, None, None
    s = str(spec).strip()
    if not s:
        return None, None, None

    paragraph_range = re.fullmatch(r"(?:제\s*)?(\d+)\s*항\s*(?:~|∼|-|부터)\s*(?:제\s*)?(\d+)\s*항(?:\s*까지)?", s)
    if paragraph_range:
        first, last = map(int, paragraph_range.groups())
        if 1 <= first <= last <= 20:
            return None, None, [f"제{n}항" for n in range(first, last + 1)]
        return None, None, None

    # 쉼표로 여러 항 구분 (P3)
    if "," in s:
        parts = [p.strip() for p in s.split(",")]
        parsed = []
        for p in parts:
            hn = _항_번호_파싱(p)
            if hn is None:
                return None, None, None
            parsed.append(hn)
        return None, None, parsed

    # P1 우선: 원문자 + 호 패턴 ("②2호", "②제2호")
    m = re.match(r"^([①-⑳])(.*)$", s)
    if m:
        hang = f"제{hang_num(m.group(1))}항"
        ho = _호_문자열_파싱(m.group(2).strip())
        if ho:
            return hang, ho, None
        return hang, None, None

    # 단일 항 파싱 (원문자 단독, "제N항", "N항", "N")
    hang = _항_번호_파싱(s)
    if hang is None:
        return None, None, None

    # 항 뒤의 호 파싱 ("제N항 제M호", "제N항제M호", "N항 M호")
    ho = _호_뒤_파싱(s, hang)
    if ho:
        return hang, ho, None

    return hang, None, None


_HO_ONE = re.compile(r"^제?\s*(\d+)(?:\s*의\s*(\d+))?\s*(호)?(?:\s*의\s*(\d+))?$")
def _호_하나(s):
    """'5'·'5호'·'제5호'·'9의2'·'제9호의2' → ((9, 2), 호 표시 여부). 못 읽으면 None."""
    m = _HO_ONE.match(s.strip())
    if not m:
        return None
    return (int(m.group(1)), int(m.group(2) or m.group(4) or 0)), bool(m.group(3))


def _호_목록_파싱(spec):
    """호 여러 개·구간 지정을 읽는다(실사용 점검 #110). '5호,6호'·'5,6호'·'5~6호'·'①5호,6호'·'제1항 제5호~제6호'.

    반환: (항 또는 None, [("하나", (n, b)) | ("구간", (n, b), (n, b))]) — 호 지정 형식이 아니면 None.
    '2,3'처럼 '호'가 하나도 없으면 여러 항 지정이므로 None.
    """
    s = str(spec or "").strip()
    if "호" not in s:
        return None
    hang, rest = None, s
    m = re.match(r"^([①-⑳])\s*(.*)$", s) or re.match(r"^제?\s*(\d+)\s*항\s*(.*)$", s)
    if m:
        g = m.group(1)
        hang = f"제{hang_num(g) or int(g)}항"
        rest = m.group(2)
    items, marked = [], False
    for part in re.split(r"\s*(?:,|ㆍ|·|、|/|및)\s*", rest.strip()):
        if not part:
            continue
        ends = re.split(r"\s*(?:~|∼|-|부터)\s*", re.sub(r"\s*까지$", "", part))
        if len(ends) == 1:
            one = _호_하나(ends[0])
            if not one:
                return None
            items.append(("하나", one[0])); marked |= one[1]
        elif len(ends) == 2:
            a, b = _호_하나(ends[0]), _호_하나(ends[1])
            if not (a and b):
                return None
            items.append(("구간", a[0], b[0])); marked |= a[1] or b[1]
        else:
            return None
    if not items or not marked:
        return None
    return hang, items


def _호_목록_선택(para_text, items):
    """항 텍스트에서 items에 해당하는 호 tuple 목록(본문 순서)과 없는 호 라벨 목록."""
    have = [_ho_tuple(h) for h in _항_내_호_목록(para_text)]
    pick, missing = [], []
    for it in items:
        if it[0] == "하나":
            if it[1] in have:
                pick.append(it[1])
            else:
                missing.append(_ho_label(*it[1]))
        else:
            lo, hi = it[1], it[2]
            got = [t for t in have if lo <= t <= hi]
            if not got:
                missing.append(f"{_ho_label(*lo)}~{_ho_label(*hi)}")
            pick += got
    seen = set()
    pick = [t for t in have if t in pick and not (t in seen or seen.add(t))]
    return pick, missing


def _호_목록_본문(body, paragraph, spec):
    """호 목록 지정(spec = _호_목록_파싱 결과)으로 본문을 고른다. 반환: dict(본문, 반환 범위, 안내?) 또는 None(항·호를 못 찾음)."""
    hang, items = spec
    _, paragraphs = _split_paragraphs(body)
    note = ""
    if not paragraphs:                                   # 항 없이 호만 있는 조문
        cands = [("", _split_article_title(body)[1])]
    elif hang:
        cands = [(hn, pt) for hn, pt in paragraphs if hn == hang]
    else:
        # 항을 주지 않으면 제1항의 호로 본다. 제1항에 그 호가 없으면 그 호가 있는 첫 항
        cands = sorted(paragraphs, key=lambda x: x[0] != "제1항")
    for hn, pt in cands:
        pick, missing = _호_목록_선택(pt, items)
        if not pick:
            continue
        if paragraphs and not hang:
            note = f"항을 지정하지 않아 {hn}의 호로 봄 — 다른 항이면 '제2항 5호,6호'처럼 항을 함께 지정"
        if missing:
            note = (note + ". " if note else "") + f"{', '.join(missing)}가 {hn or '이 조'}에 없음 — 호 목록: {', '.join(_항_내_호_목록(pt))}"
        head = re.sub(r"<개정[^>]*>|<개정\b|<신설[^>]*>|<신설\b", "", pt.split("\n")[0]).strip() if hn else ""
        parts = [head] if head else []
        parts += [_추출_호_본문(pt, _ho_label(*t)) or "" for t in pick]
        out = {"본문": "\n".join(p for p in parts if p),
               "반환 범위": (f"{hn} " if hn else "") + ", ".join(_ho_label(*t) for t in pick)}
        if note:
            out["안내"] = note
        return out
    return None


def _호_뒤_파싱(전체_입력, 항_번호):
    """항 번호 뒤의 호 부분을 추출. '②2호'·'제2항 제2호' 등에서 '제N호' 반환."""
    # 1. 입력이 원문자(①~⑳)로 시작하면 그 원문자 뒤 추출
    if 전체_입력 and hang_num(전체_입력):
        m = re.match(rf"^{re.escape(전체_입력[0])}(.*)$", 전체_입력)
        if m:
            return _호_문자열_파싱(m.group(1).strip())
    # 2. '제N항'·'N항' 형태 뒤 추출
    항_숫자 = re.sub(r"\D", "", 항_번호)  # "제2항" → "2"
    m = re.match(rf"^(?:제\s*)?{항_숫자}항\s*(.*)$", 전체_입력)
    if m:
        return _호_문자열_파싱(m.group(1).strip())
    return None


_ARTICLE_TITLE_RE = re.compile(r"^(제\d+조(?:의\d+)?)\s*\(")
# 줄 맨 앞 원문자(①~⑳)로 항 경계를 찾는 공용 정규식
_PARA_START = re.compile(r"^[ \t]*([①-⑳])")
def _split_paragraphs(body):
    """본문(항 부분만)에서 조 제목 분리 후 항 경계 원문자 기준으로 항 텍스트를 추출.

    반환: (조_제목_줄, [(항_번호, 항_텍스트_strip), ...])
    항 마커가 하나도 없으면 빈 리스트.
    조 제목 줄이 없으면 빈 문자열.
    """
    jo_head, para_body = _split_article_title(body)
    if not para_body:
        return jo_head, []
    lines = para_body.split("\n")
    paragraphs = []  # [(hang_no, start_line_idx), ...]
    current_no = None
    current_start = None
    for i, ln in enumerate(lines):
        m = _PARA_START.match(ln)
        if m:
            no = hang_num(m.group(1))
            if no:
                if current_no is not None:
                    paragraphs.append((current_no, current_start))
                current_no = f"제{no}항"
                current_start = i
    if current_no is not None:
        paragraphs.append((current_no, current_start))

    out = []
    for idx, (hang_no, start) in enumerate(paragraphs):
        end = paragraphs[idx + 1][1] if idx + 1 < len(paragraphs) else len(lines)
        chunk = "\n".join(lines[start:end]).strip()
        out.append((hang_no, chunk))
    return jo_head, out


def _split_article_title(body):
    """본문에서 조 제목 줄과 항 텍스트를 분리.

    반환: (조_제목_줄, 항_텍스트)
    조 제목이 없으면 ("", body)를 반환.
    """
    if not body:
        return "", ""
    lines = body.split("\n")
    if not lines:
        return "", ""
    first = lines[0].strip()
    if _ARTICLE_TITLE_RE.match(first):
        jo_line = lines[0]
        body_lines = lines[1:]
        # DRF 응답에서 조 제목 라인에 붙는 개정/신설 태그 제거
        jo_clean = re.sub(r"<개정[^>]*>|<개정\b|<신설[^>]*>|<신설\b", "", jo_line).strip()
        return jo_clean, "\n".join(body_lines)
    return "", body


def _추출_호_본문(para_text, ho):
    """항 텍스트 내에서 ho(예: '제2호')에 해당하는 호 본문(호 줄 + 목·가·나 포함) 추출.
    호 줄은 줄 맨 앞 'N.' (숫자+점). 다음 호(N. 다른 숫자) 직전까지."""
    ho_no = _ho_tuple(ho)
    if not ho_no:
        return None
    lines = para_text.split("\n")
    out = []
    found = False
    for ln in lines:
        t = ln.lstrip()
        # 첫 줄의 항 마커(원문자)는 건너뛰고, 그 이후 원문자는 다음 항 경계로 처리
        if not found and re.match(r"^[①-⑳]\s*", t):
            continue
        if re.match(r"^[①-⑳]", t):            # 다음 항 경계
            break
        m = _HO_LINE.match(t)
        if m:
            if found:
                break                         # 다음 호(9의2 포함) → 종료
            if (int(m.group(1)), int(m.group(2) or 0)) == ho_no:
                found = True
                out.append(ln)
            continue
        if found:
            out.append(ln)                    # 목·이어지는 줄
    return "\n".join(out) if out else None


def _항_내_호_목록(para_text):
    """항 텍스트에서 호 번호 목록(줄 맨 앞 'N.' 형태) 추출."""
    lines = para_text.split("\n")
    hos = []
    for ln in lines:
        t = ln.lstrip()
        # 첫 줄의 항 마커(원문자)는 건너뛰기
        if not hos and re.match(r"^[①-⑳]\s*", t):
            continue
        if re.match(r"^[①-⑳]", t):
            break
        m = _HO_LINE.match(t)
        if m:
            hos.append(m.group(1) + (f"의{m.group(2)}" if m.group(2) else ""))
    return hos


def _ho_label(no, branch=None):
    return f"제{int(no)}호" + (f"의{int(branch)}" if branch else "")


def _ho_tuple(s):
    """'제9호의2'·'9의2'·'제9호'·'9' → (9, 2)·(9, 0). 못 읽으면 None."""
    m = re.search(r"(\d+)\s*(?:호)?\s*(?:의\s*(\d+))?", s or "")
    return (int(m.group(1)), int(m.group(2) or 0)) if m else None


_HO_LINE = re.compile(r"^(\d+)(?:의(\d+))?\.")   # 줄 맨 앞 호 표시: '9.'·'9의2.'
