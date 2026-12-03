"""법제처 국가법령정보 공동활용(DRF) — 시점별 조문 원문과 법률→시행령→시행규칙 위임 체계.

인증키(OC)는 사용자 본인 것: https://open.law.go.kr 에서 무료 신청 후 환경변수 LAW_OC.
"""
import json
import math
import os
import re
import ssl
import urllib.error
import urllib.parse
import urllib.request
from collections import Counter
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime, timedelta, timezone
from functools import partial

from . import _mask_oc, net, reading, scrub_oc

DRF = "https://www.law.go.kr/DRF"
CTX = ssl.create_default_context(); CTX.verify_flags &= ~ssl.VERIFY_X509_STRICT


class NoKey(RuntimeError):
    pass


def _oc():
    oc = os.environ.get("LAW_OC", "").strip()
    if not oc: raise NoKey("법제처 OC 키가 없습니다 — https://open.law.go.kr 에서 무료 신청 후 환경변수 LAW_OC로 설정")
    return oc


def _get(path, query):
    """법제처 DRF API 호출. 연결 끊김·시간 초과만 최대 3회 시도(지수 백오프 + 지터), 요청당 12초.
    끝내 안 되면 net.Unreachable(OC 키 없는 안내문), 시간 예산을 다 쓰면 net.BudgetExceeded.

    인증키는 여기서 만드는 요청 주소에만 쓴다. 법제처는 응답의 링크(상세링크 등)에 OC=<키>를 되돌려 주므로,
    받은 즉시 본문 전체(원문 문자열과 파싱한 중첩 값)를 OC=***로 가려 돌려준다 — 이 함수 위의 캐시·도구 결과·출처 링크·로그에 키가 남지 않게."""
    u = f"{DRF}/{path}?OC={_oc()}&type=JSON&{query}"
    try:
        raw = net.request(urllib.request.Request(u, headers={"User-Agent": net.USER_AGENT}), site="law", ctx=CTX)
    except (net.Unreachable, net.BudgetExceeded):
        raise
    except urllib.error.URLError as e:
        message = _mask_oc(str(e))
        if isinstance(e, urllib.error.HTTPError):
            raise urllib.error.HTTPError(_mask_oc(e.url), e.code, message, None, None) from None
        raise urllib.error.URLError(message) from None
    except Exception as e:
        raise RuntimeError(_mask_oc(str(e))) from None
    if isinstance(raw, (bytes, bytearray)): raw = bytes(raw).decode(json.detect_encoding(raw), "surrogatepass")
    return scrub_oc(json.loads(_mask_oc(raw, literal=False)))      # 파싱 실패 예외(JSONDecodeError.doc)에도 가린 본문만 남는다


# 메모리 캐시용 TTL (기본 24시간)
_CACHE_TTL = int(os.environ.get("KTM_CACHE_TTL", 86400))


_ttl_cache = partial(net.ttl_cache, ttl=_CACHE_TTL)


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


def jo6(article):
    """'제52조' → '005200', '제28조의2' → '002802'."""
    norm, _ = normalize_article(article)
    m = re.fullmatch(r"제(\d+)조(?:의(\d+))?", norm)
    if not m: raise ValueError("조문은 '제52조' 형식")
    return f"{int(m.group(1)):04d}{int(m.group(2) or 0):02d}"


@_ttl_cache(maxsize=128)
def _versions(law):
    # 연혁은 한 페이지 100건까지라 끝까지 넘겨 읽는다 — 첫 페이지만 읽으면 개정이 잦은 시행령은
    # 몇 년 전 시행본이 통째로 빠짐(소득세법 시행령은 2018-02 이전이 안 보였음)
    # 2026-10-30: 법제처 eflaw 검색이 nw 없이는 현행본 1건만 돌려주게 바뀜 → nw=1,2,3(연혁·시행예정·현행) 명시.
    # 빠지면 as_of 과거 시행본 조회·article_history·article_addenda가 전부 현행본으로 답하는 조용한 오류가 난다.
    def fetch(page):
        data = _get("lawSearch.do", f"target=eflaw&display=100&page={page}&nw=1,2,3&query=" + urllib.parse.quote(law))
        return data.get("LawSearch", {})

    first = fetch(1)
    rows = _list(first.get("law"))
    try:
        total = int(first.get("totalCnt") or 0)
    except ValueError:
        total = 0
    if len(rows) >= 100:
        for page_start in range(2, min(20, (total + 99) // 100) + 1, net.MAX_CONCURRENT):
            pages = range(page_start, min(page_start + net.MAX_CONCURRENT, 21, (total + 99) // 100 + 1))
            for data, error in net.batch(fetch, pages):
                if error:
                    raise error
                page_rows = _list(data.get("law"))
                rows += page_rows
                if len(page_rows) < 100:
                    return [v for v in rows if _name_key(v.get("법령명한글")) == _name_key(law)]
    # 띄어쓰기만 다른 이름은 같은 법령으로 본다.
    return [v for v in rows if _name_key(v.get("법령명한글")) == _name_key(law)]


def _name_key(name):
    return re.sub(r"\s+", "", name or "")


KST = timezone(timedelta(hours=9))


def today():
    """오늘(한국 표준시) YYYYMMDD — 법령 시행일은 한국 날짜 기준."""
    return datetime.now(KST).strftime("%Y%m%d")


def as_of_or_today(raw=None):
    """기준일 정규화 — '2025-03-01'·'2025.03.01'·'20250301' → '20250301'. 비면 오늘(KST).
    날짜 형식 또는 달력 날짜가 유효하지 않으면 ValueError."""
    value = "" if raw is None else str(raw).strip()
    if not value:
        return today()
    if re.fullmatch(r"[0-9]{8}|[0-9]{4}([.-])[0-9]{2}\1[0-9]{2}", value):
        day = re.sub(r"[.-]", "", value)
        try:
            parsed = datetime.strptime(day, "%Y%m%d")
        except ValueError:
            pass
        else:
            if parsed.date().isoformat().replace("-", "") == day:
                return day
    raise ValueError(f"as_of는 유효한 날짜 YYYYMMDD 또는 YYYY-MM-DD — '{raw}'은(는) 날짜로 읽을 수 없음. 월만 지정했다면 일까지 입력하세요")


def version_row(law, as_of=""):
    """기준일(YYYYMMDD, 없으면 오늘)에 시행 중이던 연혁본 행(법령명한글·법령일련번호·시행일자 …). 없으면 None."""
    day = as_of_or_today(as_of)
    vs = [v for v in _versions(law) if v.get("시행일자", "99999999") <= day]
    return max(vs, key=lambda x: (x["시행일자"], x.get("공포일자") or "",
                                  (str(x.get("법령일련번호") or "")).zfill(16))) if vs else None


def version(law, as_of=""):
    """기준일(YYYYMMDD, 없으면 오늘)에 시행 중이던 연혁본 → (MST, 시행일자)."""
    v = version_row(law, as_of)
    if not v: return None, None
    return v["법령일련번호"], v["시행일자"]


def name_notes(law, as_of=""):
    """입력한 법령명과 실제로 고른 시행본의 정식 명칭이 다르거나, 그 이름의 현행본이 없으면(개명·폐지) 알림."""
    out = {}
    v = version_row(law, as_of)
    if v and v.get("법령명한글") and v["법령명한글"] != law:
        out["법령명 안내"] = f"'{law}'을(를) 기준일 시행본의 정식 명칭 '{v['법령명한글']}'으로 조회"
    rows = _versions(law)
    codes = [r.get("현행연혁코드") for r in rows]
    if rows and all(codes) and not any(c in ("현행", "시행예정") for c in codes):
        last = max(r.get("시행일자", "") for r in rows)
        out["법령명 경고"] = (f"'{law}'의 마지막 시행본이 {last} — 현행본이 없음(개명·폐지 가능). "
                            "기준일 조문이 아닐 수 있으니 현행 정식 법령명으로 다시 조회")
    return out


_IMG = re.compile(r"<img\b[^>]*?src=\"([^\"]+)\"[^>]*>", re.I)
_DRF_PARAGRAPH_MARK = re.compile(r"^(\s*)<(1[6-9]|20)>(?=[ \t])")
_ARTICLE_CHANGE_NOTE = re.compile(r"[ \t]*<(?:개정|신설)[ \t]+[\d., \t]+>(?=[ \t]*$)", re.M)


def _strip_img(body):
    """본문의 <img …> 태그를 '[그림 N]' 표시로 바꾸고 링크 목록을 따로 돌려준다(계산식 그림 — 글자 상자는 본문에 남음)."""
    links = []
    def rep(m):
        links.append(m.group(1)); return f"[그림 {len(links)}]"
    body = _IMG.sub(rep, body)
    body = re.sub(r"</?img\b[^>]*>", "", body, flags=re.I)
    return body, [f"[그림 {i}] {u}" for i, u in enumerate(links, 1)]


def _texts(o):
    if isinstance(o, dict):
        for k, v in o.items():
            if k.endswith("내용") and k != "개정문내용" and isinstance(v, str): yield v
            elif k.endswith("내용") and k != "개정문내용" and isinstance(v, list) and all(isinstance(x, str) for x in v):
                yield "\n".join(v)   # 여러 줄짜리 목(가·나·다)은 문자열 목록으로 온다 — 빠뜨리면 공제율 등 핵심 문언이 사라짐
            elif isinstance(v, list) and v and all(isinstance(x, list) for x in v):
                for row in v: yield "\n".join(x for x in row if isinstance(x, str))
            else: yield from _texts(v)
    elif isinstance(o, list):
        for v in o: yield from _texts(v)


def _restore_paragraph_mark(line):
    # DRF encodes ⑯ through ⑳ as <16> through <20> in paragraph text.
    return _DRF_PARAGRAPH_MARK.sub(
        lambda match: match[1] + hang_circled(int(match[2])), line
    )


def article(law, article_no, as_of="", *, edition=None):
    norm, _ = normalize_article(article_no)
    row = edition if edition is not None else version_row(law, as_of)
    if not row: return {"error": f"'{law}'를 찾지 못했거나 {as_of or '오늘'} 이전 시행본이 없음 — 정식 법령명 확인"}
    mst, ef = row["법령일련번호"], row["시행일자"]
    d = _jo(mst, ef, jo6(norm))
    lines = [_restore_paragraph_mark(t.strip()) for t in _texts(d.get("법령", d)) if t.strip()]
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


@_ttl_cache(maxsize=256)
def _jo(mst, ef, jo):
    """시행본의 조 하나(lawService eflaw JO) 응답 — law_article·verify_citations·article_history가 같은 조를 다시 받지 않게."""
    return _get("lawService.do", f"target=eflaw&MST={mst}&efYd={ef}&JO={jo}")


@_ttl_cache(maxsize=32)
def _eflaw(mst, ef):
    """시행본 전문(lawService eflaw — 조문단위·부칙단위) 1회 다운로드 → '법령' 객체.
    _raw_units·_full_units·_fetch_law_articles가 모두 여기서 나눠 쓴다(전에는 각자 받아 같은 전문을 최대 3번 내려받았음)."""
    d = _get("lawService.do", f"target=eflaw&MST={mst}&efYd={ef}")
    return d.get("법령", d)


_APPENDIX_RE = re.compile(r"^\s*\[?\s*별표\s*(?:제\s*)?(\d+)?\s*(?:의\s*(\d+))?\s*호?\s*\]?\s*(제\s*\d+\s*호)?\s*$")
APPENDIX_MAX = 12000


def _last_cell(line):
    """표 한 줄의 마지막 칸 글자(테두리 줄에 걸친 병합 칸 값 포함). 표 줄이 아니면 ''."""
    t = line.rstrip()
    if not t or t[-1] not in "│┤": return ""
    t = t[:-1]
    cut = max(t.rfind(ch) for ch in "│┤┼├")
    return t[cut + 1:].strip(" ─") if cut >= 0 else ""


def appendix(law, article, as_of="", keyword=""):
    """별표 원문(시행본 전문에 들어 있는 '별표단위') — '별표 1', '별표 3의2'. 번호 없이 '별표'면 목록만.
    표는 법제처가 주는 글자 그림 그대로 돌려준다(줄 끝 공백만 정리). 서식(별지)은 본문이 없어 목록에서 뺀다."""
    m = _APPENDIX_RE.match(article or "")
    if not m: return None
    ef = as_of_or_today(as_of)
    mst, vef = version(law, ef)
    if not mst: return {"error": f"'{law}'의 {ef} 시행본을 찾지 못했습니다"}
    us = (_eflaw(mst, vef).get("별표") or {}).get("별표단위") or []
    us = us if isinstance(us, list) else [us]
    us = [u for u in us if isinstance(u, dict) and u.get("별표구분") != "서식"]
    def no(u): return f"별표 {int(u.get('별표번호') or 0)}" + (f"의{int(u['별표가지번호'])}" if int(u.get("별표가지번호") or 0) else "")
    listing = [{"별표": no(u), "제목": (u.get("별표제목") or "").strip()} for u in us]
    base = {"법령": law, "적용 시행일": vef, "적용 기준일": f"{ef[:4]}년 {int(ef[4:6])}월 {int(ef[6:])}일"}
    if not m.group(1):
        return {**base, "별표 목록": listing, "다음 단계": "law_article(law_name, article='별표 N', as_of)로 본문 조회"}
    want = f"별표 {int(m.group(1))}" + (f"의{int(m.group(2))}" if m.group(2) else "")
    u = next((x for x in us if no(x) == want), None)
    if u is None:
        return {"error": f"'{law}' {vef} 시행본에 {want}이(가) 없습니다", "별표 목록": listing}
    c = u.get("별표내용") or []
    lines = [x.rstrip() for row in (c if isinstance(c, list) else [c]) for x in (row if isinstance(row, list) else [row]) if isinstance(x, str)]
    lines = [x for x in lines if x.strip()]
    out = {**base, "별표": want, "제목": (u.get("별표제목") or "").strip(), "별표 시행일": u.get("별표시행일자") or ""}
    if m[3]:
        scope = re.sub(r"\s+", "", m[3])
        picked = _추출_호_본문("\n".join(lines), scope)
        if not picked:
            return {**out, "error": f"{want}에서 {scope}의 본문을 확인하지 못했습니다.",
                    "다음 단계": f"article='{want}'로 전체 별표 조회"}
        lines = picked.splitlines()
        out["요청 호"] = scope
    if not lines and u.get("별표서식PDF파일링크"):
        out["안내"] = "텍스트 본문이 없는 별표입니다. 원문 파일에서 확인하세요."
    if keyword:
        words = _kw_split(keyword)
        hit = [i for i, x in enumerate(lines) if words and all(w in re.sub(r"\s+", "", x) for w in words)]
        keep = sorted({j for i in hit for j in range(max(0, i - 3), min(len(lines), i + 4))})
        out["본문"] = "\n".join(lines[j] for j in keep)
        merged = []            # 병합된 칸(금액 등)은 그 묶음 위쪽 줄에 놓인다 — 일치한 줄 위에서 가장 가까운 마지막 칸 글자를 함께 준다
        for i in hit:
            if _last_cell(lines[i]):          # 일치한 줄에서 값이 시작 — 아래로 이어지는 줄까지
                k = j = i
                while j + 1 < len(lines) and _last_cell(lines[j + 1]): j += 1
            else:
                j = next((k for k in range(i - 1, -1, -1) if _last_cell(lines[k])), None)
                if j is None: continue
                k = j
            while k > 0 and _last_cell(lines[k - 1]): k -= 1
            v = " ".join(_last_cell(lines[x]) for x in range(k, j + 1))
            if v not in merged: merged.append(v)
        if merged: out["병합 칸 값"] = merged
        out["반환 범위"] = f"'{keyword}'가 든 줄과 앞뒤 3줄({len(hit)}곳) — 전체 {len(lines)}줄"
        if not hit and lines: out["안내"] = "키워드가 든 줄이 없습니다 — 표는 낱말이 줄 사이에서 끊길 수 있으니 짧은 낱말이나 분류기호로 다시 찾으세요"
    else:
        text = "\n".join(lines)
        out["본문"] = text[:APPENDIX_MAX]
        out["반환 범위"] = "전체" if len(text) <= APPENDIX_MAX else f"앞 {APPENDIX_MAX:,}자 — 전체 {len(text):,}자. keyword로 필요한 줄만 조회"
    if u.get("별표서식PDF파일링크"): out["원문 파일"] = "https://www.law.go.kr" + u["별표서식PDF파일링크"]
    out["읽는 법"] = "표는 법제처 제공 글자 그림 그대로입니다. 병합된 칸의 값(금액 등)은 테두리 줄 사이에 놓이므로 위아래 행과 함께 읽으세요"
    return out



def _law_payload(law, ef):
    """(법령, 기준일) → 그 시행본 전문('법령' 객체). 시행본이 없으면 None. 다운로드·TTL·잠금은 _eflaw."""
    mst, vef = version(law, ef)
    return _eflaw(mst, vef) if mst else None


def _units(law, ef):
    """전문의 조문단위 목록(전문=장·절 머리 포함). 시행본이 없으면 []."""
    return _payload_units(_law_payload(law, ef))


def _payload_units(p):
    return [u for u in _list(p.get("조문", {}).get("조문단위")) if isinstance(u, dict)] if p else []


def _three_tier(law):
    mst, _ = version(law)
    return _three_tier_rows(mst) if mst else []


@_ttl_cache(maxsize=64)
def _three_tier_rows(mst):
    d = _get("lawService.do", f"target=thdCmp&MST={mst}&knd=2")
    return _list(d.get("LspttnThdCmpLawXService", {}).get("위임조문삼단비교", {}).get("법률조문"))


_three_tier.cache_clear = _three_tier_rows.cache_clear


def _jo_str(no, br): return f"제{int(no)}조" + (f"의{int(br)}" if br and br != "00" else "")


@_ttl_cache(maxsize=32)
def _raw_units(law, ef):
    """법령 전체 조문단위 원본 목록(전문=장·절 머리 포함) — 목차용 (Claude 10-15). 전문은 _law_payload에서."""
    return _units(law, ef)


@_ttl_cache(maxsize=32)
def _full_units(law, ef):
    """법령 전체 → [(조, 항, 호, 단위 원문)] 문서 순서. 50조 제한 없음 (Claude 10-12). 전문은 _law_payload에서."""
    return _structured_units(_units(law, ef))


def _structured_units(units):
    out = []
    for u in units:
        if u.get("조문여부") != "조문": continue
        jo = _jo_str(u.get("조문번호", "0"), u.get("조문가지번호") or "00")
        for t in _texts({"조문내용": u.get("조문내용")}): out.append((jo, "", "", t))
        for h in _list(u.get("항")):
            if not isinstance(h, dict): continue
            hn = (h.get("항번호") or "").strip()
            for t in _texts({"항내용": h.get("항내용")}): out.append((jo, hn, "", t))
            for ho in _list(h.get("호")):
                if not isinstance(ho, dict): continue
                hon = (ho.get("호번호") or "").strip()
                for t in _texts({"호내용": ho.get("호내용")}): out.append((jo, hn, hon, t))
                for mk in _list(ho.get("목")):
                    if isinstance(mk, dict):
                        for t in _texts({"목내용": mk.get("목내용")}): out.append((jo, hn, hon, t))
    return out


def evidence_version(law, as_of):
    """선택한 시행본의 원문과 출처를 같은 MST 및 시행일에 고정한다."""
    row = version_row(law, as_of)
    if not row:
        return None
    mst, ef = row.get("법령일련번호"), row.get("시행일자")
    if not re.fullmatch(r"[0-9]+", str(mst)) or not ef:
        return None
    name = row.get("법령명한글") or law
    payload = _eflaw(mst, ef)
    metadata = payload.get("기본정보") or {}
    if (metadata.get("시행일자", ef) != ef
            or _name_key(metadata.get("법령명_한글", name)) != _name_key(name)):
        return None
    source = {
        "법령": name, "시행본": str(mst), "적용 시행일": ef,
        "출처": f"https://www.law.go.kr/lsInfoP.do?efYd={ef}&lsiSeq={mst}",
    }
    return source, _structured_units(_payload_units(payload))


def evidence_excerpt(units, article):
    """구조화 원문에서 지정한 조·항·호와 상위 문맥을 문서 순서대로 가져온다."""
    norm, hang = normalize_article(article)
    scope = article_scope(article)
    paragraph = int(hang[1:-1]) if hang and hang.endswith("항") else None
    item = _ho_tuple(scope.rsplit("항", 1)[-1]) if "호" in scope else None
    rows = [(h, ho, text) for jo, h, ho, text in units if jo == norm and text.strip()]
    if any(_is_deleted_article(text, norm) for h, ho, text in rows if not h and not ho):
        return ""
    if paragraph is None and item is None:
        return "\n".join(text for _, _, text in rows)

    def paragraph_number(mark):
        return hang_num(mark) or (int(mark[1:-1]) if re.fullmatch(r"제[0-9]+항", mark) else None)

    parents = {h for h, ho, _ in rows
               if (paragraph is None or paragraph_number(h) == paragraph)
               and (item is None or _ho_tuple(ho) == item)}
    if len(parents) != 1:
        return ""
    return "\n".join(text for h, ho, text in rows
                     if (not h and not ho) or (h in parents and (not ho or item is None or _ho_tuple(ho) == item)))


_DEF_RE = re.compile(r"(?:법|영)\s*(제\d+조(?:의\d+)?)((?:제\d+항)?)(?:제\d+호(?:의\d+)?)?(?:[가-하]목)?[^\"\u201c]{0,40}?에서\s*[\"\u201c]([^\"\u201d]{2,40})[\"\u201d]\s*(?:이)?란")


@_ttl_cache(maxsize=32)
def _phrase_defs(lower_law, ef):
    """하위 법령(시행령→'법', 시행규칙→'영' 인용)에서 상위 조의 위임 구절을 정의한 곳 목록"""
    cite = "법" if lower_law.endswith("시행령") else "영"
    out = []
    for jo, hn, hon, t in _full_units(lower_law, ef):
        for m in _DEF_RE.finditer(t):
            if not t[m.start():].startswith(cite): continue
            out.append({"상위조": m.group(1), "상위항": m.group(2), "구절": m.group(3), "하위조": jo, "하위항": hn, "하위호": hon})
    return out


def links(law_name, article_no, as_of=""):
    """법령·조의 상위·하위 위임 연결.

    반환: {"상위": [{"법령","조","항"?,"구절"?,"출처"?}...], "하위": [...]}
    출처①: 법제처 3단비교 공식표(_three_tier). 법률·시행령·시행규칙 어느 쪽 입력이든 양방향 조회.
    출처②: 하위 법령 원문에서 '법 제N조…에서 "…으로 정하는 X"란'(시행규칙은 '영 제N조…') 위임 구절 정의로 상위 조문 특정.
    ①∪② 합집합, (법령, 조) 중복 제거(구절 정보 보존). 법령명 비교는 공백만 무시, 급(시행령·시행규칙) 유지.
    """
    norm, _ = normalize_article(article_no)
    j = jo6(norm); no, br = int(j[:4]), int(j[4:]) if j[4:] else 0
    N = lambda s: re.sub(r"\s+", "", s or "")

    # 입력이 법률/시행령/시행규칙인지에 따라 계열 법률과 유형 결정
    tier_type = "법률"
    base_law = law_name
    if law_name.endswith(" 시행령"):
        base_law = law_name[:-4]
        tier_type = "시행령"
    elif law_name.endswith(" 시행규칙"):
        base_law = law_name[:-5]
        tier_type = "시행규칙"

    try: ef = as_of_or_today(as_of)
    except ValueError: ef = today()   # 잘못된 기준일은 오늘로(호출자가 먼저 검증함)

    up, down = [], []

    lower_of = {"법률": base_law + " 시행령", "시행령": base_law + " 시행규칙"}
    definitions = list(dict.fromkeys(
        [lower_of[tier_type]] if tier_type == "법률" else
        [law_name, lower_of[tier_type]] if tier_type == "시행령" else [law_name]
    ))
    jobs = [lambda: _three_tier(base_law), *(lambda name=name: _phrase_defs(name, ef) for name in definitions)]
    (tier_rows, error), *definition_rows = net.batch(lambda job: job(), jobs)
    if error is not None:
        raise error
    phrase_rows = dict(zip(definitions, definition_rows))

    def phrases(name):
        rows, error = phrase_rows[name]
        if error is not None:
            raise error
        return rows

    # ── 출처①: 3단비교 공식표 ──
    for r in tier_rows:
        if tier_type == "법률":
            if not r.get("조번호") or int(r.get("조번호")) != no or int(r.get("조가지번호", "00")) != br: continue
        elif tier_type == "시행령":
            d = r.get("시행령조문") or {}
            if not d.get("조번호") or int(d.get("조번호")) != no or int(d.get("조가지번호", "00")) != br: continue
        elif tier_type == "시행규칙":
            s = r.get("시행규칙조문") or {}
            if not s.get("조번호") or int(s.get("조번호")) != no or int(s.get("조가지번호", "00")) != br: continue
        d = r.get("시행령조문") or {}
        s = r.get("시행규칙조문") or {}

        if tier_type == "법률":
            if d.get("조번호"):
                down.append({"법령": base_law + " 시행령", "조": _jo_str(d["조번호"], d.get("조가지번호")), "출처": "공식표"})
            if s.get("조번호"):
                down.append({"법령": base_law + " 시행규칙", "조": _jo_str(s["조번호"], s.get("조가지번호")), "출처": "공식표"})
        elif tier_type == "시행령":
            if r.get("조번호"):
                up.append({"법령": base_law, "조": _jo_str(r["조번호"], r.get("조가지번호")), "출처": "공식표"})
            if s.get("조번호"):
                down.append({"법령": base_law + " 시행규칙", "조": _jo_str(s["조번호"], s.get("조가지번호")), "출처": "공식표"})
        elif tier_type == "시행규칙":
            if r.get("조번호"):
                up.append({"법령": base_law, "조": _jo_str(r["조번호"], r.get("조가지번호")), "출처": "공식표"})
            if d.get("조번호"):
                up.append({"법령": base_law + " 시행령", "조": _jo_str(d["조번호"], d.get("조가지번호")), "출처": "공식표"})

    # ── 출처②: 하위 법령 원문의 구절 정의 '법(영) 제N조…에서 "…으로 정하는 X"란' (Claude 10-12, 정밀 일치만) ──
    if tier_type in lower_of:   # 이 조를 인용해 구절을 정의한 하위 조문 → 하위
        for dfn in phrases(lower_of[tier_type]):
            if dfn["상위조"] == norm:
                down.append({"법령": lower_of[tier_type], "조": dfn["하위조"], "항": dfn["하위항"],
                             "구절": dfn["구절"], "상위항": dfn["상위항"], "출처": "원문정의"})
    if tier_type in ("시행령", "시행규칙"):   # 이 조 원문이 인용한 상위 조 → 상위
        upper = base_law if tier_type == "시행령" else base_law + " 시행령"
        for dfn in phrases(law_name):
            if dfn["하위조"] == norm:
                up.append({"법령": upper, "조": dfn["상위조"], "항": dfn["상위항"], "구절": dfn["구절"], "출처": "원문정의"})

    # ── ①∪② 합집합, (법령, 조) 중복 제거(구절 정보 보존) ──
    def dedup(items):
        # (법령, 조, 구절) 단위로 보존 — 한 조에 여러 위임 구절이 있으면 모두 남김. 구절 있는 항목이 있으면 같은 조의 구절 없는 중복은 제거
        out, seen = [], set()
        with_phrase = {(N(x["법령"]), x["조"]) for x in items if x.get("구절")}
        for x in items:
            k = (N(x["법령"]), x["조"], x.get("구절") or "")
            if k in seen: continue
            if not x.get("구절") and (k[0], k[1]) in with_phrase: continue
            seen.add(k); out.append(x)
        return out

    # 확인 수준 표시 (Claude 10-12): 하위 조문 원문이 상위 조를 직접 인용하면 "원문인용", 공식표에만 있으면 "공식표만"(포괄 위임·간접 연결 가능)
    def _cited(lower, lower_jo, upper_jo):
        w = "법" if lower.endswith("시행령") else "영"
        txt = "\n".join(t for jo, _, _, t in _full_units(lower, ef) if jo == lower_jo)
        return bool(re.search(w + r"\s*" + re.escape(upper_jo) + r"(?![0-9]|의\d)", txt))
    def mark(items, direction):
        for x in items:
            if x.get("출처") == "원문정의":
                x["확인"] = "원문인용"; continue
            try:
                if direction == "하위":
                    ok = _cited(x["법령"], x["조"], norm) if (tier_type == "법률" and x["법령"].endswith("시행령")) or (tier_type == "시행령" and x["법령"].endswith("시행규칙")) else False
                else:
                    ok = _cited(law_name, norm, x["조"]) if (tier_type == "시행령" and not x["법령"].endswith("시행령")) or (tier_type == "시행규칙" and x["법령"].endswith("시행령")) else False
            except Exception:
                ok = False
            x["확인"] = "원문인용" if ok else "공식표만"
        return sorted(items, key=lambda x: x["확인"] != "원문인용")
    return {"상위": mark(dedup(up), "상위"), "하위": mark(dedup(down), "하위")}


def tiers(law, article_no, as_of="", notes=None, *, edition=None):
    """법령 조문 → [상위·해당·하위 단계] 원문(기준일 시행본). 법률·시행령·시행규칙 모두 지원.
    notes(list)를 주면 연결 실패·시간 예산 초과로 못 받은 부분을 거기 적고 받은 단계만으로 계속한다
    (못 받은 단계는 {"단계","법령","조","error"}). 주지 않으면 전과 같이 예외를 올린다."""
    norm, _ = normalize_article(article_no)
    j = jo6(norm); no, br = j[:4], j[4:]

    # 입력이 시행령·시행규칙이면 계열 법률 찾기
    base_law = law
    if law.endswith(" 시행령"):
        base_law = law[:-4]
    elif law.endswith(" 시행규칙"):
        base_law = law[:-5]

    with ThreadPoolExecutor(4) as ex:   # net.submit: 작업 스레드에도 시간 예산을 넘김
        tier = net.submit(ex, _three_tier, base_law)
        for name in (base_law, base_law + " 시행령", base_law + " 시행규칙"): net.submit(ex, _versions, name)
        try:
            tier = tier.result()
        except (net.Unreachable, net.BudgetExceeded):
            if notes is None: raise
            notes.append("위임체계: 3단비교 목록(입력한 조문만 조회)")
            tier = []

    # 입력이 법률이면: 법률 조문 번호(no, br)로 행 찾기
    # 입력이 시행령이면: 시행령 조문 번호(no, br)로 행 찾기
    # 입력이 시행규칙이면: 시행규칙 조문 번호(no, br)로 행 찾기
    matched_rows = []
    for r in tier:
        if law == base_law:
            if r.get("조번호") != no or r.get("조가지번호", "00") != br: continue
        elif law.endswith(" 시행령"):
            d = r.get("시행령조문") or {}
            if d.get("조번호") != no or d.get("조가지번호", "00") != br: continue
        elif law.endswith(" 시행규칙"):
            s = r.get("시행규칙조문") or {}
            if s.get("조번호") != no or s.get("조가지번호", "00") != br: continue
        matched_rows.append(r)

    parents, dec, rul = [], [], []
    for r in matched_rows:
        d = r.get("시행령조문") or {}
        s = r.get("시행규칙조문") or {}
        if r.get("조번호"):
            parents.append(_jo_str(r["조번호"], r.get("조가지번호")))
        if d.get("조번호"):
            dec.append(_jo_str(d["조번호"], d.get("조가지번호")))
        if s.get("조번호") and "서식" not in (s.get("조제목") or ""):
            rul.append(_jo_str(s["조번호"], s.get("조가지번호")))

    if law == base_law:
        parents = [norm]
    elif law.endswith(" 시행령"):
        dec = [norm]
    else:
        rul = [norm]
    steps = [
        (stage, name, jo)
        for stage, name, articles in (
            ("법률", base_law, parents),
            ("시행령", base_law + " 시행령", dec),
            ("시행규칙", base_law + " 시행규칙", rul),
        )
        for jo in dict.fromkeys(articles)
    ]

    def one(x):
        try:
            selected = {"edition": edition} if edition is not None and x[1:] == (law, norm) else {}
            return {"단계": x[0], "법령": x[1], "조": x[2], **article(x[1], x[2], as_of, **selected)}
        except (net.Unreachable, net.BudgetExceeded) as e:
            if notes is None: raise
            notes.append(f"위임체계: {x[1]} {x[2]}")
            return {"단계": x[0], "법령": x[1], "조": x[2], "error": str(e)}

    with ThreadPoolExecutor(6) as ex:
        rows = [f.result() for f in [net.submit(ex, one, x) for x in steps]]
    return rows


# ── 영문 법령(법제처 공식 번역본, 법적 효력 없음) — OC 키에 「영문법령」 사용 신청 필요 ──
@_ttl_cache(maxsize=128)
def _en_versions(law):
    try: d = _get("lawSearch.do", "target=elaw&display=20&query=" + urllib.parse.quote(law))
    except Exception: return []
    # 2026-11-15: 영문법령 검색 응답의 법령명에 검색어 강조 태그(<strong class="tbl_tx_type">)가 붙어 이름 비교가 모두 실패했음 → 태그를 떼고, 띄어쓰기만 다른 이름도 같은 법령으로 봄
    return [v for v in _list(d.get("LawSearch", {}).get("law")) if _name_key(re.sub(r"<[^>]+>", "", v.get("법령명한글") or "")) == _name_key(law)]


def article_en(law, article_no):
    norm, _ = normalize_article(article_no)
    vs = _en_versions(law)
    if not vs:
        return {"error": "No official English translation found, or the LAW_OC key is not approved for English laws "
                         "(open.law.go.kr → OPEN API 신청 → 영문법령 체크)."}
    v = max(vs, key=lambda x: x.get("시행일자", ""))
    d = _get("lawService.do", f"target=elaw&MST={v['법령일련번호']}&JO={jo6(norm)}")
    body = "\n".join(t.strip() for t in _texts(d) if t.strip())
    if not body:
        # 2026-11-15: 영문법령 응답이 {"Law": {"JoSection": {"Jo": [{joNo, joBrNo, joYn, joCts}]}}} 형식으로 오고 JO 인자와 관계없이 전문이 옴 —
        # 조 번호(4자리)·가지번호(2자리)가 같은 조문 행(joYn == "Y")의 joCts를 본문으로 쓴다
        jo = jo6(norm)
        rows = _list(((d.get("Law") or {}).get("JoSection") or {}).get("Jo"))
        body = "\n".join((r.get("joCts") or "").strip() for r in rows
                         if r.get("joYn") == "Y" and r.get("joNo") == jo[:4] and (r.get("joBrNo") or "00") == jo[4:6])
    return {"법령": v.get("법령명영문") or re.sub(r"<[^>]+>", "", v.get("법령명한글") or "") or law, "조": norm, "적용 시행일": v.get("시행일자"), "본문": body or "article not found",
            "주의": "Official English translation by the Korea Legislation Research Institute — not legally binding and may lag behind amendments; "
                   "the Korean text prevails. Translation edition may differ from the as_of date."}


def history(law, article_no, last=8):
    """조문의 연혁: 최근 시행본들(시행예정 포함)에서 이 조 본문이 바뀐 시점."""
    norm, _ = normalize_article(article_no)
    day = today()
    allv = sorted({v["시행일자"]: v for v in _versions(law)}.values(), key=lambda x: x["시행일자"])
    past = [v for v in allv if v["시행일자"] <= day]
    future = [v for v in allv if v["시행일자"] > day]
    vs = past[-last:] + future      # 시행 예정본이 많아도 지난 시행본 last개는 항상 비교
    if not vs: return {"error": f"'{law}' 연혁을 찾지 못함 — 정식 법령명 확인"}
    jo = jo6(norm)
    def body(v):
        try:
            d = _jo(v["법령일련번호"], v["시행일자"], jo)
            return re.sub(r"\s+", "", "".join(_texts(d.get("법령", d))))
        except (net.Unreachable, net.BudgetExceeded):
            raise                      # 망 장애·시간 예산 소진은 '확인 불가'로 덮지 않고 그대로 올림
        except Exception:
            return None
    with ThreadPoolExecutor(6) as ex:   # net.submit: 작업 스레드에도 시간 예산을 넘김
        bodies = [f.result() for f in [net.submit(ex, body, v) for v in vs]]
    rows, prev = [], None
    for v, b in zip(vs, bodies):
        changed = None if b is None or prev is None else (b != prev)
        상태 = "시행예정" if v["시행일자"] > day else ("현행" if past and v["시행일자"] == past[-1]["시행일자"] else "연혁")
        rows.append({"시행일": v["시행일자"], "공포일": v.get("공포일자", ""), "제개정": v.get("제개정구분명", ""),
                     "상태": 상태, "이 조 변경": "확인 불가" if b is None else ("기준" if prev is None else ("바뀜" if changed else "그대로"))})
        if b is not None: prev = b
    upcoming = [r for r in rows if r["상태"] == "시행예정" and r["이 조 변경"] == "바뀜"]
    changed_past = [r for r in rows if r["상태"] != "시행예정" and r["이 조 변경"] == "바뀜"]
    요약 = [("지난 시행본에서 이 조가 바뀐 시행일: " + ", ".join(f"{r['시행일']}(공포 {r['공포일']})" for r in changed_past)) if changed_past
            else f"비교한 지난 {len([r for r in rows if r['상태'] != '시행예정'])}개 시행본에서 이 조 변경 없음",
            ("시행 예정 개정에서 이 조가 바뀜: " + ", ".join(r["시행일"] for r in upcoming)) if upcoming else "시행 예정 개정 중 이 조 변경 없음"]
    return {"법령": law, "조": norm, "연혁": rows, "요약": " / ".join(요약),
            "주의": f"지난 시행본 {len([r for r in rows if r['상태'] != '시행예정'])}개 + 시행 예정본 비교(법률 조문 본문 기준, 상태는 오늘 날짜로 판정). "
                   "더 이전은 law_article(as_of)로, 바뀐 개정이 언제부터 적용되는지는 article_addenda(공포일)로 확인"}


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


_ADDENDA_HEADING = re.compile(r"^[ \t]*제\s*\d+\s*조(?:의\s*\d+)?[ \t]*\(([^\n)]+)\)", re.M)


def edition_addenda(edition, norm, event_date=""):
    """선택한 시행본과 공포일·공포번호가 일치하는 부칙 전문을 반환한다."""
    mst = edition["법령일련번호"]
    effective = edition["시행일자"]
    date = edition.get("공포일자")
    number = edition.get("공포번호")
    result = {
        "개정 식별 정보": {"공포일": date, "공포번호": number},
        "시행일": effective,
        "일반 적용례": [],
        "조문별 적용례": [],
        "경과조치": [],
        "원문 위치": f"https://www.law.go.kr/lsInfoP.do?lsiSeq={mst}",
        "확인 상태": "원문 확인 필요",
    }
    if event_date:
        result["사건일"] = event_date
        result["시행일과 비교"] = (
            "시행일 전" if event_date < effective else "시행일 당일" if event_date == effective else "시행일 후"
        )
    if not date or not number:
        return result
    try:
        raw = _eflaw(mst, effective)
    except (OSError, RuntimeError, ValueError, AttributeError):
        # 부칙 조회 실패는 이미 받은 조문 응답에 영향을 주지 않는다.
        return result
    addenda = raw.get("부칙") if isinstance(raw, dict) else None
    if not isinstance(addenda, dict):
        return result
    units = _list(addenda.get("부칙단위"))
    matched = [
        unit for unit in units
        if isinstance(unit, dict)
        and str(unit.get("부칙공포일자") or "") == str(date)
        and str(unit.get("부칙공포번호") or "").lstrip("0") == str(number).lstrip("0")
    ]
    texts = ["\n".join(_texts({"부칙내용": unit.get("부칙내용")})) for unit in matched]
    if not any(text.strip() for text in texts):
        return result
    full_text = "\n".join(text for text in texts if text.strip())
    result["전문"] = full_text
    headings = list(_ADDENDA_HEADING.finditer(full_text))
    for index, heading in enumerate(headings):
        end = headings[index + 1].start() if index + 1 < len(headings) else len(full_text)
        title = heading[1]
        excerpt = full_text[heading.start():end].rstrip()
        if "경과조치" in title:
            result["경과조치"].append(excerpt)
        if "적용례" in title:
            if re.search(r"일반(?:적)?\s*적용례", title):
                result["일반 적용례"].append(excerpt)
            elif _article_mentioned(title, norm) or any(
                _article_mentioned(line, norm) for line in full_text[heading.end():end].splitlines()
            ):
                result["조문별 적용례"].append(excerpt)
    if all(text.strip() for text in texts) and not re.search(r"(?m)(?:^|\s)생략[. ]*$", full_text):
        result["확인 상태"] = "원문 확인"
    return result


def addenda(law, article_no=None, promulgated=None, since=None, n=8, as_of=None, line_offset=0):
    """부칙(시행일·적용례·경과조치) 조회.
    article_no: 이 조를 언급한 부칙 줄만. promulgated: 그 공포일(YYYYMMDD) 부칙 전체(일반 적용례 포함).
    since: 이 날짜(YYYYMMDD) 이후 공포 부칙만. as_of: 부칙 목록을 가져올 시행본 기준일(기본 오늘)."""
    ef = as_of_or_today(as_of)
    _, units = _fetch_law_articles_with_addenda(law, ef)
    if not units:
        return {"error": f"'{law}' 부칙을 찾지 못함 — 정식 법령명 확인"}
    norm = normalize_article(article_no)[0] if article_no else None
    def ymd(u):
        d = re.sub(r"\D", "", u.get("date") or "")
        if not d:
            m = re.search(r"(\d{4})\.(\d{1,2})\.(\d{1,2})", u.get("head", ""))
            d = f"{m.group(1)}{int(m.group(2)):02d}{int(m.group(3)):02d}" if m else ""
        return d
    out = []
    for u in sorted(units, key=ymd, reverse=True):
        d = ymd(u)
        if since and d and d < since: continue
        if promulgated and d != promulgated: continue
        lines = [ln.strip() for ln in u["lines"] if ln.strip()]
        if norm and not promulgated:
            hit = [i for i, ln in enumerate(lines) if _article_mentioned(ln, norm)]
            if not hit: continue
            general = [i for i, ln in enumerate(lines)
                       if "적용례" in ln or re.match(r"^(?:제\d+조|[①-⑳])\s*\(시행일\)", ln)]
            row = {"부칙": u["head"], "공포일": d, "이 조 관련": [lines[i] for i in hit[:6]],
                   "시행일·일반 적용례": [lines[i] for i in general[:3]]}
            row["이 조 관련"] = [lines[i] for i in hit[line_offset:line_offset + 6]]
            if len(hit) > 6:
                row["관련 줄 전체건수"] = len(hit)
                if line_offset + 6 < len(hit):
                    row["다음 줄 오프셋"] = line_offset + 6
            selected = set(hit[line_offset:line_offset + 6] + general[:3])
        else:
            row = {"부칙": u["head"], "공포일": d, "전문": lines[line_offset:line_offset + 60]}
            selected = set(range(line_offset, min(len(lines), line_offset + 60)))
            if line_offset + 60 < len(lines):
                row["전체 줄 수"] = len(lines)
                row["다음 줄 오프셋"] = line_offset + 60
        out.append(reading.attach_reading_notes(row, "\n".join(lines), addenda=True,
                                                selected_lines=selected, compact=True))
        if len(out) >= n: break
    return {"법령": law, **({"조": norm} if norm else {}), "부칙": out,
            "읽는 법": "개정 조문이 언제부터 적용되는지는 ① 이 조를 직접 언급한 적용례·경과조치 ② 없으면 일반 적용례(예: '시행일이 속하는 과세기간에 발생하는 소득분부터') 순으로 본다. "
                     "소득세 납세의무는 과세기간이 끝나는 때 성립(국세기본법 제21조)하므로, 연중 개정이라도 일반 적용례가 '과세기간' 기준이면 그해 전체에 적용된다.",
            "주의": "부칙 문언 대조 결과 — 법적 판단은 원문으로 확인"}
def addenda_for_event(law, article_no, event_date, last=20):
    """사건 일자 기준 부칙 고르기(2026-11-18). 판단하지 않고 부칙 줄을 원문 그대로 낸다.
    - 근거: 이 조를 직접 언급한 부칙(적용례·경과조치)을 사건 일자 전·후 공포로 나눔(시행 예정 개정 부칙 포함).
    - 참고: 이 조 본문이 바뀐 시행일(연혁). 연혁의 공포일은 같은 시행일에 다른 개정이 겹치면 다른 법 공포일이 붙어 있을 수 있어 근거로 쓰지 않음."""
    ev = as_of_or_today(event_date)
    norm = normalize_article(article_no)[0]
    h = history(law, norm, last=last)
    if h.get("error"): return h
    rows = h["연혁"]
    latest = max([r["시행일"] for r in rows] + [today()])
    got = addenda(law, norm, None, None, 20, as_of=latest)   # 시행 예정 개정의 부칙까지 보려고 가장 늦은 시행본 기준
    if got.get("error"): return got
    units = got["부칙"]
    before = [u for u in units if u["공포일"] and u["공포일"] <= ev][:3]
    after = sorted([u for u in units if u["공포일"] > ev], key=lambda u: u["공포일"])[:3]
    try: in_force = version(law, ev)[1]
    except Exception: in_force = None
    return {"법령": law, "조": norm, "사건 일자": ev,
            "사건 일자 시행본": in_force or "찾지 못함 — law_article(as_of)로 확인",
            "사건 전 공포 부칙(이 조 언급)": before or "없음 — 일반 적용례는 그 개정 부칙 전문(article_addenda promulgated)으로",
            "사건 뒤 공포 부칙(이 조 언급)": after or "없음",
            "사건 뒤 시행일·사건 전 공포일(최근 시행본 비교)": [
                {"시행일": r["시행일"], "공포일": r["공포일"]} for r in rows
                if r.get("공포일") and r["공포일"] <= ev < r["시행일"] and r["이 조 변경"] == "바뀜"
            ],
            "이 조 본문이 바뀐 시행일(최근 시행본 비교)": {"사건 전": [r["시행일"] for r in rows if r["이 조 변경"] == "바뀜" and r["시행일"] <= ev][-3:],
                                         "사건 뒤": [r["시행일"] for r in rows if r["이 조 변경"] == "바뀜" and r["시행일"] > ev][:3]},
            "읽는 법": ("① 사건 전 공포 부칙의 적용례가 사건을 덮는지(예: '…이후 취득한 분부터 적용') → "
                      "② 이 조를 언급한 적용례가 없으면 그 개정의 일반 적용례(시행일이 속하는 과세기간 등) → "
                      "③ 사건 뒤 공포 부칙에 소급·특례 적용례나 '종전의 규정에 따른다'는 경과조치가 있는지. "
                      "소득세·법인세는 납세의무 성립(과세기간 종료, 국세기본법 제21조)이 기준인 경우가 많아 거래일과 과세기간 종료일이 다르면 둘 다 넣어 본다."),
            "주의": "부칙 문언을 고른 것 — 어느 규정이 적용되는지는 원문으로 판단. 이 조를 언급하지 않는 일반 적용례는 위 목록에 없음"}


# ── 조문 위치 찾기 (find_article) ────────────────────────────────────────────

_DEFAULT_LAWS = (
    "국세기본법", "국세징수법", "소득세법", "법인세법", "부가가치세법",
    "상속세 및 증여세법", "조세특례제한법", "국제조세조정에 관한 법률",
    "국세기본법 시행령", "국세징수법 시행령", "소득세법 시행령", "법인세법 시행령",
    "부가가치세법 시행령", "상속세 및 증여세법 시행령", "조세특례제한법 시행령",
    "국제조세조정에 관한 법률 시행령",
)
_FIND_EXTRA_LAWS = {
    "시행규칙": ("소득세법 시행규칙", "법인세법 시행규칙", "부가가치세법 시행규칙"),
    "조세범|포탈|통고처분": ("조세범 처벌법", "조세범 처벌절차법"),
    "지방세|취득세|등록면허세|재산세": ("지방세법", "지방세기본법", "지방세특례제한법", "지방세징수법"),
    "종합부동산세|종부세": ("종합부동산세법", "종합부동산세법 시행령"),
    "개별소비세|개소세": ("개별소비세법", "개별소비세법 시행령"),
}
_FIND_CONCEPTS = {
    "세금을 미리 걷": "납부기한 전 징수",
    "세금을 돌려받": "국세환급금",
    "가족에게 싸게": "부당행위계산",
    "재산을 묶": "압류",
    "압류에 끼": "참가압류",
    "밀린 세금": "체납",
}

@_ttl_cache(maxsize=32)
def _fetch_law_articles_with_addenda(law, ef):
    """(법령, 기준일)의 전체 조문과 부칙을 같은 시행본 응답에서 읽는다."""
    mst, actual_ef = version(law, ef)
    if not mst:
        return [], []
    law_obj = _eflaw(mst, actual_ef)   # 전문 다운로드는 _raw_units·_full_units와 같은 캐시에서 1회
    units = [u for u in _list(law_obj.get("조문", {}).get("조문단위")) if isinstance(u, dict)]
    addenda_units = [u for u in _list(law_obj.get("부칙", {}).get("부칙단위")) if isinstance(u, dict)]

    articles = []
    for u in units:
        # "전문"(장·절 머리)은 버리고 "조문"만 쓴다
        if u.get("조문여부") != "조문":
            continue
        jo = _jo_str(u.get("조문번호", "0"), u.get("조문가지번호") or "00")
        title = (u.get("조문제목") or "").strip()
        content = u.get("조문내용") or ""
        # 삭제 조문: 제목이 비어 있고 내용이 '제N조(의M)? 삭제'로 시작하면 버린다
        if not title and re.match(r"^제\d+조(?:의\d+)?\s*삭제\b", content.strip()):
            continue
        # 본문: 조문내용 + 항→호→목 내용을 _full_units와 같은 순서로 이어붙인다
        body_parts = []
        for t in _texts({"조문내용": content}):
            body_parts.append(t)
        for h in _list(u.get("항")):
            if not isinstance(h, dict):
                continue
            for t in _texts({"항내용": h.get("항내용")}):
                body_parts.append(t)
            for ho in _list(h.get("호")):
                if not isinstance(ho, dict):
                    continue
                for t in _texts({"호내용": ho.get("호내용")}):
                    body_parts.append(t)
                for mk in _list(ho.get("목")):
                    if isinstance(mk, dict):
                        for t in _texts({"목내용": mk.get("목내용")}):
                            body_parts.append(t)
        body = "\n".join(body_parts).strip()
        # 제목 정규화: <개정…>, <신설…> 태그 제거
        title_clean = re.sub(r"<개정[^>]*>|<개정\b|<신설[^>]*>|<신설\b", "", title).strip()
        articles.append({"조": jo, "제목": title_clean, "본문": body, "적용 시행일": actual_ef})

    for item in _list((law_obj.get("별표") or {}).get("별표단위")):
        if not isinstance(item, dict) or item.get("별표구분") == "서식" or not item.get("별표번호"):
            continue
        number = int(item["별표번호"])
        if not number:
            continue
        branch = int(item.get("별표가지번호") or 0)
        label = f"별표 {number}" + (f"의{branch}" if branch else "")
        body = "\n".join(_texts({"별표내용": item.get("별표내용") or ""}))
        articles.append({"조": label, "제목": (item.get("별표제목") or "").strip(),
                         "본문": body, "적용 시행일": actual_ef})
    # 부칙 단위 파싱: 각 부칙마다 '줄 목록'과 '부칙공포일자'를 둔다 (줄바꿈 기준, 문장 부호 분할 없음)
    addenda = []
    for au in addenda_units:
        add_text = au.get("부칙내용") or ""
        raw = "\n".join(t.strip() for t in _texts({"부칙내용": add_text}) if t.strip())
        add_lines = [ln for ln in raw.split("\n") if ln.strip()] if raw else []
        if add_lines:
            head_line = add_lines[0]
        else:
            br_no = au.get("부칙공포번호") or ""
            br_date = au.get("부칙공포일자") or ""
            head_line = f"부칙 <제{br_no},{br_date}>"
        addenda.append({"lines": add_lines, "head": head_line, "date": au.get("부칙공포일자", "")})

    return articles, addenda


def _fetch_law_articles(law, ef):
    return _fetch_law_articles_with_addenda(law, ef)[0]


_FIND_CACHE = _fetch_law_articles_with_addenda


def clear_caches():
    """메모리 캐시 전부 비움 — 연혁·3단비교·전문(_eflaw)·조(_jo)·파생 목록·find_article 조문·영문 연혁.
    가짜 응답으로 도는 테스트가 테스트마다 부른다(이름으로 하나씩 비우던 곳은 그대로 두어도 됨)."""
    for f in (_versions, _three_tier, _jo, _eflaw, _raw_units, _full_units, _phrase_defs, _en_versions):
        (f.clear if hasattr(f, "clear") else f.cache_clear)()
    _FIND_CACHE.clear()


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


def _matching_ho_excerpt(body, kw_words, weights):
    """조 안에서 검색어와 가장 잘 맞는 호의 위치와 발췌를 고른다."""
    # 질문의 '환입일' 같은 날짜 표현은 원문의 '환입된 날'과도 대조한다.
    day_forms = {
        word: re.compile(re.escape(word[:-1]) + r"(?:된|한|되는)\s+날")
        for word in kw_words if re.fullmatch(r"[가-힣]{2,}일", word)
    }
    candidates = []
    occurrences = Counter()
    for paragraph in _호_목_분할(body):
        hang = "" if paragraph["항"] == "전체" else paragraph["항"]
        for item in paragraph["호"]:
            text = _AMEND_TAG.sub("", item["본문"])
            lower = text.lower()
            hits = {}
            for word in kw_words:
                pos = lower.find(word.lower())
                if pos < 0 and word in day_forms:
                    match = day_forms[word].search(lower)
                    if match:
                        pos = match.start()
                if pos >= 0:
                    hits[word] = pos
            occurrences.update(hits.keys())
            if hits and item["호"]:
                candidates.append((f"{hang} {item['호']}".strip(), text, hits))
    if not candidates:
        return "", ""

    # 여러 항·호에 반복되는 문구보다 해당 호를 구별하는 검색어에 더 큰 비중을 둔다.
    relevance = {word: weights[word] / count for word, count in occurrences.items()}
    label, text, hits = max(candidates, key=lambda item: sum(relevance[word] for word in item[2]))
    anchor = max(hits, key=lambda word: (relevance[word], -hits[word]))
    limit = 199 - len(label)
    start = max(0, min(hits[anchor] - limit // 3, len(text) - limit))
    return f"{label} {text[start:start + limit]}", text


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


def _body_score(body, kw_words, weights):
    bl = body.lower()
    return sum(math.log1p(min(bl.count(w.lower()), 10)) * weights[w] for w in kw_words)


def find_article(keyword, law_name=None, as_of="", n=5, include_subordinate=True, hybrid=True):
    """키워드로 조문 위치를 찾는다. 조문 번호를 모를 때 first step.

    law_name 생략 시 주요 세법(국세기본법·징수법·소득세법·법인세법·부가가치세법·
    상속세및증여세법·조세특례제한법·국제조세조정에관한법률 + 각 시행령)을 모두 조회.
    """
    kw_words = _kw_split(keyword)
    if not kw_words:
        return {"error": "keyword 필요"}
    if n < 1:
        n = 1
    try: ef = as_of_or_today(as_of)
    except ValueError as e: return {"error": _mask_oc(str(e))}

    if law_name is None:
        target_laws = list(_DEFAULT_LAWS)
        for pattern, extra in _FIND_EXTRA_LAWS.items():
            if re.search(pattern, keyword):
                target_laws.extend(extra)
    elif isinstance(law_name, str):
        target_laws = [law_name]
        if include_subordinate and not law_name.endswith(("시행령", "시행규칙")):
            target_laws.extend(f"{law_name} {suffix}" for suffix in ("시행령", "시행규칙"))
    else:
        target_laws = list(law_name)

    def collect(name):
        mst, _ = version(name, ef)
        return mst, _fetch_law_articles(name, ef)

    all_articles = []
    failures = {}
    no_key_raised = False
    mst_found_any = False
    names = list(dict.fromkeys(target_laws))
    for name, (result, error) in zip(names, net.batch(collect, names)):
        if isinstance(error, NoKey):
            no_key_raised = True
        elif isinstance(error, net.REQUEST_ERRORS):
            failures[name] = error
        elif error is not None:
            raise error
        else:
            mst, articles = result
            mst_found_any |= bool(mst)
            all_articles.extend({"적용 시행일": ef, **article, "_law": name} for article in articles)

    if no_key_raised:
        return {"error": "법제처 OC 키가 없습니다 — 'LAW_OC' 환경변수 설정 필요 (https://open.law.go.kr). "
                         "OC 키 없이는 law_article/find_article 모두 사용할 수 없습니다.",
                "다음 단계": "https://open.law.go.kr 에서 무료 OC 키 신청 후 환경변수 LAW_OC로 설정"}

    if failures and not all_articles:
        raise next(iter(failures.values()))

    partial = {"부분 결과": {name: _mask_oc(str(error)) for name, error in failures.items()}} if failures else {}

    if not mst_found_any:
        return {"error": "법령을 찾지 못함 — law_name 확인",
                "다음 단계": "법령 정식 명칭 확인 (예: '소득세법')."}

    if not all_articles:
        return {"error": "일치하는 조문 없음 — 키워드를 줄이거나 다른 말로",
                "다음 단계": "law_article(law_name, 조, keyword=...)로 해당 항만 조회"}

    # 3. 점수 매기기
    # 제목 전부 일치(모든 키워드 단어가 제목에 있거나, 키워드 압축형이 제목 압축형에 포함)를
    # 한 묶음으로 두고 총점순 정렬, 그 뒤에 나머지를 총점순으로 둔다.
    title_full = []
    others = []
    concept = _kw_split(" ".join(value for phrase, value in _FIND_CONCEPTS.items() if phrase in keyword)) if hybrid else []
    contexts = [f"{a['_law']} {a['조']} {a['제목']} {a['적용 시행일']} {a['본문']}".lower() for a in all_articles]
    weights = {w: 1 + math.log((1 + len(contexts)) / (1 + sum(w.lower() in ctx for ctx in contexts)))
               for w in set(kw_words + concept)}
    exact_jo = re.search(r"제\s*\d+\s*조(?:\s*의\s*\d+)?", keyword)
    jo = _name_key(exact_jo[0]) if exact_jo and not keyword[exact_jo.end():].strip() else ""
    addressed_laws = {name for name in names if _name_key(name) in _name_key(keyword)}
    if addressed_laws:
        addressed_laws = {max(addressed_laws, key=lambda name: (len(name), name))}
    appendix_ref = _APPENDIX_RE.fullmatch(keyword)
    if appendix_ref and appendix_ref[1]:
        jo = f"별표 {int(appendix_ref[1])}" + (f"의{int(appendix_ref[2])}" if appendix_ref[2] else "")
    semantic = []
    for index, a in enumerate(all_articles):
        title_s = _title_score(keyword, a.get("제목", ""), kw_words)
        body_s = _body_score(a.get("본문", ""), kw_words, weights)
        context = contexts[index]
        if concept and all(w.lower() in context for w in concept):
            semantic.append((sum(weights[w] * (2 if w in a["제목"] else 1) for w in concept), index))
        exact_ref = bool(jo and a["조"] == jo and (not addressed_laws or a["_law"] in addressed_laws))
        law_match = a["_law"] in addressed_laws and not jo
        if not (title_s or body_s or exact_ref or law_match):
            continue
        title_text = a.get("제목", "")
        all_in_title = all(w.lower() in title_text.lower() for w in kw_words)
        comp_match = _title_compress(keyword) and _title_compress(keyword) in _title_compress(title_text)
        all_in_body = all(w.lower() in a.get("본문", "").lower() for w in kw_words)
        total = title_s * 5 + body_s + (800 if all_in_title or comp_match else 0) + (10 if all_in_body else 0)
        total += (2 if law_match else 0) + sum(weights[w] for w in kw_words if w.lower() in context)
        comp_title = _title_compress(title_text)
        exact_title_word = len(comp_title) >= 2 and comp_title in kw_words
        if exact_title_word:
            total += 800
        if exact_ref:
            total += 10000
        entry = (total, index)
        if exact_ref or exact_title_word or all_in_title or comp_match:
            title_full.append(entry)
        else:
            others.append(entry)

    title_full.sort(key=lambda x: -x[0])
    others.sort(key=lambda x: -x[0])
    ranked = title_full + others
    if semantic:
        # 두 검색 결과를 순위 역수로 결합한다. 명시 조 번호와 정확한 제목은 우선한다.
        fused = {}
        for stream in (ranked, sorted(semantic, key=lambda pair: -pair[0])):
            for rank, (_, index) in enumerate(stream, 1):
                fused[index] = fused.get(index, 0) + 1 / (10 + rank)
        priority = {index for score, index in ranked if score >= 1000}
        ranked = sorted(((score, index) for index, score in fused.items()),
                        key=lambda pair: (pair[1] not in priority, -pair[0]))
    top = [(score, all_articles[index]) for score, index in ranked[:n]]

    # 4. 관련 부칙 (1위 결과의 법령 부칙에서만, 조문단위 구조에서 파싱한 부칙 중 대상만)
    addenda_for_top = []
    if top and top[0][1]["조"].startswith("제"):
        top_law = top[0][1].get("_law", "")
        top_jo = top[0][1].get("조", "")
        if top_law and top_jo:
            jo_num = re.match(r"^제(\d+)조(?:의\d+)?$", top_jo)
            if jo_num:
                pat = re.compile(re.escape(top_jo) + r"(?!\s*의\s*\d|\d)")
                matched_adds = []
                try:
                    _, adds = _fetch_law_articles_with_addenda(top_law, ef)
                except Exception:
                    adds = []
                for ad in adds:
                    for ln in ad["lines"]:
                        if _article_mentioned(ln, top_jo):
                            matched_adds.append((ad["date"], ad["head"], ln))
                matched_adds.sort(key=lambda x: x[0], reverse=True)
                for _, head, ln in matched_adds[:2]:
                    m = pat.search(ln)
                    if m:
                        jo_pos = m.start()
                        ctx_start = max(0, jo_pos - 150)
                        ctx_end = min(len(ln), jo_pos + 150)
                        snippet = ln[ctx_start:ctx_end]
                        s = f"{head} — …{snippet}…"
                    else:
                        s = f"{head} — {ln}"
                    if len(s) > 300:
                        s = s[:297] + "..."
                    addenda_for_top.append(s)

    # 5. 결과 구성 (top이 비었으면 "일치하는 조문 없음" 오류)
    if not top:
        return {"error": "일치하는 조문 없음 — 키워드를 줄이거나 다른 말로",
                "다음 단계": "law_article(law_name, 조, keyword=...)로 해당 항만 조회", **partial}

    results = []
    for _, a in top:
        body = a.get("본문", "")
        matched = _sentences_with_keywords(body, kw_words + concept)
        if a["조"].startswith("제"):
            ho_excerpt, ho_body = _matching_ho_excerpt(body, kw_words, weights)
            if ho_excerpt:
                matched = [ho_excerpt] + [
                    snippet for snippet in matched
                    if _HO_NUM.sub("", snippet, count=1).strip() not in ho_body
                ]
        if not matched and a.get("제목"):
            tl = a["제목"].lower()
            if all(w.lower() in tl for w in kw_words):
                matched = [a["제목"][:200]]
        results.append({
            "법령": a.get("_law", law_name or ""),
            "조": a.get("조", ""),
            "제목": a.get("제목", ""),
            "적용 시행일": a.get("적용 시행일", ef),
            "일치 문장": matched[:2] if matched else [],
            "검색 문맥": f"{a['_law']} {a['조']} {a['제목']} (시행 {a['적용 시행일']})",
        })

    out = {"결과": results}
    if addenda_for_top:
        out["관련 부칙"] = addenda_for_top
    out["다음 단계"] = "law_article(law_name, 조, keyword=...)로 해당 항만 조회"

    # 6. 크기 제한: 4000자 초과 시 일치 문장 축소 → 결과 수 축소
    raw = json.dumps(out, ensure_ascii=False)
    if len(raw) > 4000:
        # 일치 문장을 1개로 줄임
        for r in results:
            r["일치 문장"] = r["일치 문장"][:1]
        out2 = {"결과": results}
        if addenda_for_top:
            out2["관련 부칙"] = addenda_for_top
        out2["다음 단계"] = out["다음 단계"]
        raw = json.dumps(out2, ensure_ascii=False)
        if len(raw) > 4000:
            # 결과 수 줄이기
            while len(results) > 1 and len(json.dumps({"결과": results,
                                                          "다음 단계": out["다음 단계"],
                                                          **({"관련 부칙": addenda_for_top} if addenda_for_top else {})},
                                                       ensure_ascii=False)) > 4000:
                results.pop()
            out3 = {"결과": results}
            if addenda_for_top:
                out3["관련 부칙"] = addenda_for_top
            out3["다음 단계"] = out["다음 단계"]
            raw = json.dumps(out3, ensure_ascii=False)
        out = out2 if len(json.dumps(out2, ensure_ascii=False)) <= 4000 else out3

    out.update(partial)
    return out


# ── law_article용 항(paragraph) 파싱 헬퍼 ─────────────────────────────────────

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


def _parse_paragraphs(body):
    """본문을 줄 맨 앞 원문자(①~⑳) 기준 항으로 분할.

    반환: [{"항 번호": "제N항", "첫 문장": <항 기호 뒤 첫 줄, 최대 80자>, "길이": <항 텍스트 길이>}, ...]
    줄 맨 앞 항 기호가 하나도 없으면 빈 리스트.
    조 제목 줄은 어느 항에도 속하지 않으며, 항 텍스트 길이에도 포함되지 않는다.
    """
    if not body:
        return []
    _, paragraphs = _split_paragraphs(body)
    if not paragraphs:
        return []

    out = []
    for hang_no, para_text in paragraphs:
        first_line = para_text.split("\n")[0].lstrip()
        fm = re.match(r"^[ \t]*[①-⑳]\s*", first_line)
        text_after = first_line[fm.end():] if fm else first_line
        first_sentence = text_after.strip()[:80]
        out.append({"항 번호": hang_no, "첫 문장": first_sentence, "길이": len(para_text)})
    return out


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


def _pick_paragraph(body, paragraph_spec):
    """paragraph_spec에 해당하는 항 본문 반환(줄 맨 앞 원문자 기준, 길이 제한 없음).

    P1(항+호): 해당 항 내 특정 호부터 다음 호 직전까지(가·나·다 목 포함).
    P3(여러 항): 지정한 항들을 원래 순서대로 이어 붙임.
    단일 항(기존): 해당 항 전체.
    없으면 None."""
    if not body or not paragraph_spec:
        return None
    hang, ho, multi = _normalize_paragraph_spec(paragraph_spec)
    if hang is None and ho is None and multi is None:
        return None
    _, paragraphs = _split_paragraphs(body)
    if not paragraphs:
        if ho and hang in (None, "제1항"):
            return _추출_호_본문(body, ho) or None
        return None

    # P3: 여러 항 — 지정한 항들을 순서대로 이어서 반환
    if multi is not None:
        chunks = []
        for h in multi:
            for hn, pt in paragraphs:
                if hn == h:
                    if pt:
                        chunks.append(pt)
                    break
        if chunks:
            return "\n".join(chunks)
        return None

    # P1: 항+호 — 항 머리말(개정 태그 제거) + 해당 호 본문 추출
    if ho is not None:
        for hn, para_text in paragraphs:
            if hn == hang:
                ho_body = _추출_호_본문(para_text, ho)
                if ho_body:
                    lines = para_text.split("\n")
                    head_line = lines[0].strip() if lines else ""
                    head_clean = re.sub(r"<개정[^>]*>|<개정\b|<신설[^>]*>|<신설\b", "", head_line).strip()
                    if head_clean:
                        return head_clean + "\n" + ho_body
                    return ho_body
                return None  # 호를 못 찾았으면 None → _article_body_with_scope에서 P4 처리
        return None

    # 단일 항(기존)
    for hang_no, para_text in paragraphs:
        if hang_no == hang:
            return para_text if para_text else None
    return None


def _paragraphs_matching_keyword(body, kw):
    """키워드가 들어간 항 번호 목록(제N항 형태). 줄 맨 앞 원문자 기준 항 분할.
    항 구분이 없으면 빈 리스트."""
    if not body or not kw:
        return []
    _, paragraphs = _split_paragraphs(body)
    if not paragraphs:
        return []
    kw_lower = kw.lower()
    matched = []
    for hang_no, para_text in paragraphs:
        if kw_lower in para_text.lower():
            matched.append(hang_no)
    return sorted(set(matched), key=lambda x: int(re.search(r"\d+", x).group()))


def _항_범위(raw_paragraphs, suffix="전문"):
    """포함된 항 범위 문자열. 하나뿐이면 '제N항 전문', 여러 개면 '제N항~제M항 전문'.
    생략 항 표시에도 같은 방식으로 쓴다( suffix='생략' )."""
    first = raw_paragraphs[0][0]
    last = raw_paragraphs[-1][0]
    if first == last:
        return f"{first} {suffix}"
    return f"{first}~{last} {suffix}"


def _apply_long_article_logic(a, body, limit, prefix=""):
    """조문이 limit자 초과일 때 항 단위 절단, 생략된 항 표시, 반환 범위를 돌려준 내용대로 a에 반영한다.

    짧은 조문은 아무 역할도 하지 않는다.
    prefix: paragraph를 못 찾은 경우 안내 앞에 붙일 문구.
    """
    if len(body) <= limit:
        return
    jo_head, raw_paragraphs = _split_paragraphs(body)
    paragraphs = _parse_paragraphs(body)
    truncated, cut_hang, omitted = _build_truncated_body(jo_head, body, raw_paragraphs, limit)
    a["본문"] = truncated
    a["항 목록"] = paragraphs
    if not paragraphs:
        a["호 목록"] = _항_내_호_목록(body)
    if cut_hang:
        a["잘린 항"] = cut_hang
    if omitted:
        a["생략된 항"] = omitted
    base = "keyword 또는 paragraph로 필요한 항만 조회하세요."
    if omitted:
        omitted_str = f"{omitted[0]}~{omitted[-1]}"
        a["안내"] = prefix + base + f" 생략된 항: {omitted_str}"
    else:
        a["안내"] = prefix + base

    # 반환 범위: 실제로 돌려준 항·본문 범위
    if not raw_paragraphs:
        # 항 기호 없는 긴 본문: 잘라낸 앞부분 글자 수 + 항 목록
        a["반환 범위"] = f"앞 {len(truncated):,}자(전체 {len(body):,}자) + 항 목록"
    else:
        # 항 기호 있음: 포함된 항 범위 + (잘린 항) + (생략된 항) + 항 목록
        if omitted:
            first_omitted = omitted[0]
            omitted_idx = next(i for i, (hn, _) in enumerate(raw_paragraphs) if hn == first_omitted)

        if cut_hang:
            cut_idx = next(i for i, (hn, _) in enumerate(raw_paragraphs) if hn == cut_hang)
            if cut_idx == 0:
                included = f"{raw_paragraphs[0][0]} 일부(잘림)"
            else:
                included = _항_범위(raw_paragraphs[:cut_idx])
        elif omitted:
            if omitted_idx >= 0:
                included = _항_범위(raw_paragraphs[:omitted_idx])
            else:
                included = ""
        else:
            included = _항_범위(raw_paragraphs)

        parts = [included] if included else []
        if omitted:
            parts.append(_항_범위(raw_paragraphs[omitted_idx:], suffix="생략"))
        parts.append("항 목록")
        if len(parts) > 1:
            a["반환 범위"] = " — ".join(parts[:-1]) + " + " + parts[-1]
        else:
            a["반환 범위"] = parts[0]


def _article_body_with_scope(law_name, norm, hang_from_input, ef, paragraph, keyword, *, requested_ho=None, annotate=None, edition=None):
    """law_article 본문 반환 — paragraph/keyword 제한, 긴 본문 항 목록 처리.

    keyword 지정 시 항 → 호 → 목 순으로 필터링. 일치한 호 단위만 반환하되
    조 제목·해당 항 머리말 문장(상위 문맥)을 한 줄로 함께 붙인다.
    일치 위치("일치_위치")와, 일치 없을 때 "일치 없음" + 항·호 목록을 반환.
    """
    a = article(law_name, norm, ef, **({"edition": edition} if edition is not None else {}))
    body = a.get("본문", "")
    body = "\n".join(re.sub(r" {2,}", " ", line) if any(c in line for c in "|│┌└├┤┐┘─") else line.rstrip()
                     for line in body.split("\n"))
    body = re.sub(r"\n{3,}", "\n\n", body)
    paragraph = paragraph or " ".join(filter(None, (hang_from_input, requested_ho)))
    clipped = False

    ho_spec = _호_목록_파싱(paragraph) if paragraph else None
    if ho_spec and (ho_spec[0] is None or len(ho_spec[1]) > 1
                    or ho_spec[1][0][0] == "구간" or ho_spec[1][0][1][1]):
        # 호 여러 개·구간·항 없는 호 지정 — '5호,6호'·'제1항 제5호~제6호'·'6호' (실사용 점검 #110)
        got = _호_목록_본문(body, paragraph, ho_spec)
        if got:
            a.update(got)
        else:
            a["항 목록"] = _parse_paragraphs(body)
            clipped = len(body) > 4000
            a["본문"] = body[:4000]
            a["반환 범위"] = "전체" if len(body) <= 4000 else "항 목록"
            a["안내"] = f"'{paragraph}'의 호를 이 조문 본문에서 찾지 못함 — 항·호 번호 확인"
    elif paragraph:
        hang, ho, multi = _normalize_paragraph_spec(paragraph)

        if hang is None and ho is None and multi is None:
            # P5: 해석 불가 → 형식 예시 안내
            a["항 목록"] = _parse_paragraphs(body)
            clipped = len(body) > 4000
            if clipped:
                _apply_long_article_logic(a, body, 4000, prefix="")
            else:
                a["본문"] = body
                a["반환 범위"] = "전체"
            a["안내"] = (
                f"'{paragraph}'은 항·호 지정으로 인식할 수 없음 — "
                "받을 수 있는 형식: ②, 제2항, ②2호, 제2항 제2호, 2,3(여러 항), ①5호,6호·제1항 제5호~제6호(여러 호)"
            )
        else:
            picked = _pick_paragraph(body, paragraph)
            if picked is not None:
                # P1(항+호), P3(여러 항), 단일 항(기존)
                a["본문"] = picked
                if multi is not None:
                    a["반환 범위"] = ", ".join(multi)              # "제2항, 제3항"
                elif ho is not None:
                    a["반환 범위"] = f"{hang} {ho}"               # "제2항 제2호"
                else:
                    a["반환 범위"] = hang                          # "제2항"
            else:
                # P2 / P4 / 일반 not-found
                handled = False

                # P4: 항+호 지정인데 해당 호 없음 → 항 전체 + 호 목록 안내
                if hang is not None and ho is not None and multi is None:
                    para_text = _pick_paragraph(body, hang)
                    if para_text:
                        a["본문"] = para_text
                        a["반환 범위"] = hang
                        hos = _항_내_호_목록(para_text)
                        ho_num = re.sub(r"\D", "", ho)
                        a["안내"] = f"제{ho_num}호가 없음. 호 목록: {', '.join(hos)}"
                        handled = True

                # P2: 숫자 하나(항 번호)인데 제N항 없고 제1항 제N호 있음 → 폴백
                if not handled and hang is not None and ho is None and multi is None:
                    s = str(paragraph).strip()
                    num_m = re.match(r"^(\d+)$", s)
                    if num_m:
                        ho_no = num_m.group(1)
                        _, paragraphs = _split_paragraphs(body)
                        first_para = _pick_paragraph(body, "제1항") if paragraphs else body
                        if first_para:
                            ho_result = _추출_호_본문(first_para, f"제{ho_no}호")
                            if ho_result:
                                a["본문"] = ho_result
                                scope = f"제1항 제{ho_no}호" if paragraphs else f"제{ho_no}호"
                                a["반환 범위"] = scope
                                a["안내"] = f"제{ho_no}항이 없어 {scope}로 봄"
                                handled = True

                # 일반 not-found (P2/P4 실패 시)
                if not handled:
                    clipped = len(body) > 4000
                    prefix = f"'{paragraph}'항은 이 조문 본문에서 확인되지 않음 — 항 번호 확인. "
                    _apply_long_article_logic(a, body, 4000, prefix=prefix)
                    if "항 목록" not in a:
                        a["항 목록"] = _parse_paragraphs(body)
                    if not clipped:
                        a["항 목록"] = _parse_paragraphs(body)
                        a["안내"] = f"'{paragraph}'항은 이 조문 본문에서 확인되지 않음 — 항 번호 확인"
                        a["반환 범위"] = "전체"
    elif keyword:
        hit = _keyword_scope(body, keyword, a.get("조", ""))
        if hit:
            a["본문"], a["일치_위치"], ctx_locs = hit
            a["반환 범위"] = f"keyword 일치: {', '.join(a['일치_위치'])}"
            if ctx_locs:
                # 각 호 앞 문장에 keyword가 있어 함께 붙인 호 — 그 호 자체에는 keyword가 없다(실사용 점검 #100)
                a["맥락_위치"] = ctx_locs
                a["반환 범위"] += f" / 맥락으로 함께 붙인 호(keyword 없음): {', '.join(ctx_locs)}"
        else:
            # 항·호·목 어디에도 keyword 없음 → "일치 없음" + 항·호 목록(번호+앞30자)
            ctx_all = _호_목_맥락_분할(body)
            jo_label = a.get("조", "")
            ho_list = []
            for c in ctx_all:
                disp_항 = jo_label if c['항'] == "전체" else c['항']
                label = f"{disp_항} {c['호']}" if c['호'] else disp_항
                snippet = c['호_머리말'] or c['항_머리말'] or c['본문'][:30]
                ho_list.append({"위치": label, "앞30자": snippet[:30]})
            # 항 단위 보기 추가 (항 정보만, 호 없으면 호 목록)
            if not ho_list:
                # 항 마커조차 없는 짧은 본문 → 본문 앞 30자
                ho_list.append({"위치": "전체", "앞30자": body[:30]})
            a["일치 없음"] = f"'{keyword}'가 포함된 항·호·목이 확인되지 않음"
            a["항_호_목록"] = ho_list
            if len(body) <= 4000:
                a["본문"] = body
                a["반환 범위"] = "일치 없음 — 전체"
            else:
                prefix = f"'{keyword}'가 든 항·호·목이 없음. "
                clipped = True
                _apply_long_article_logic(a, body, 4000, prefix=prefix)
                a["반환 범위"] = "일치 없음 — " + a["반환 범위"]
    # Editorial dates travel with the text but should not displace a paragraph
    # when the complete legislative text fits within the default budget.
    elif not paragraph and len(_ARTICLE_CHANGE_NOTE.sub("", body)) > 4000:
        clipped = True
        _apply_long_article_logic(a, body, 4000)
    else:
        a["본문"] = body
        a["반환 범위"] = "전체"

    if hang_from_input:
        a["요청 항"] = hang_from_input

    # 그림 링크는 돌려준 본문에 [그림 N] 표시가 남은 것만
    if a.get("그림"):
        a["그림"] = [g for g in a["그림"] if g.split("]")[0] + "]" in a.get("본문", "")]
        if not a["그림"]: del a["그림"]

    if annotate:
        annotate(a, body if clipped else a.get("본문", ""))
    return a


def _cut_at_line_break(text, limit):
    """text를 limit자 안에서 마지막 줄바꿈 앞까지 자름. 줄바꿈이 없으면 limit자에서 자름."""
    if len(text) <= limit:
        return text
    head = text[:limit]
    last_nl = head.rfind("\n")
    if last_nl >= 0:
        return text[:last_nl]
    return text[:limit]


def _build_truncated_body(jo_head, body, paragraphs, limit):
    """조 제목 + 항들을 순서대로 이어붙이되 limit자 이하가 되는 데까지 포함.

    반환: (본문, 잘린_항_or_None, 생략된_항_목록)
    - 항 기호 없는 긴 본문: limit자 안에서 마지막 줄바꿈 앞까지 자름
    - 첫 항만으로도 limit 초과: 조 제목 + 첫 항을 limit 안에서 마지막 줄바꿈 앞까지, 잘린_항="제1항"
    paragraphs: _split_paragraphs가 반환한 [(항_번호, 항_텍스트), ...] 리스트.
    """
    if not paragraphs:
        # 항 기호 없는 본문: 조 제목 + 본문 전체를 limit 안에서 마지막 줄바꿈 앞까지
        _, para_text = _split_article_title(body)
        full = jo_head + ("\n" + para_text if para_text else "")
        return _cut_at_line_break(full, limit), None, []

    # 조 제목 + 항 순서대로 이어붙이기 (항 텍스트는 이미 _split_paragraphs에서 추출됨)
    accumulated = jo_head if jo_head else ""
    for idx, (hang_label, para_text) in enumerate(paragraphs):
        if not para_text:
            para_text = ""
        sep = "\n" if accumulated else ""
        candidate = accumulated + sep + para_text
        if len(candidate) <= limit:
            accumulated = candidate
        else:
            # 이 항에서 초과
            if idx == 0:
                # 첫 항만으로도 초과: 조 제목 + 첫 항을 limit 안에서 마지막 줄바꿈 앞까지
                truncated = _cut_at_line_break(candidate, limit)
                omitted = [paragraphs[i][0] for i in range(1, len(paragraphs))]
                return truncated, hang_label, omitted
            else:
                # 이미 포함된 항들까지만. 생략된 항 시작점 = idx
                omitted = [paragraphs[i][0] for i in range(idx, len(paragraphs))]
                return accumulated, None, omitted

    return accumulated, None, []


# ── law_article 키워드 필터: 호·목 단위 (SPEC t5b) ──────────────────────────────

_HO_HOL = re.compile(r"제(\d+)호(?:의(\d+))?")          # 제1호, 제9호의2 …
_HO_NUM = re.compile(r"^\s*(\d{1,2})(?:의(\d+))?[\.\)]")   # 1. …, 2) …, 9의2. (호 번호는 1~2자리, 가지 번호 '의N')
_MOK = re.compile(r"(?:^|\s)[가-힣]\.|\([가-힣]+\)")  # (가), (나) …, 가. 나. … (문장 말미 "다." 오인 방지)

# 항 블록 내 호 마커 탐색용: 줄 시작(\n 뒤) 위치의 호 마커만 인식.
# 항 머리말 내 "제1호에 해당하는" 같은 문장 내 제N호를 호 마커로 오인하지 않도록,
# 호 마커는 반드시 \n 뒤에 있는 것으로 제한 (블록 시작 위치 제외).
# '9의2.'처럼 가지 번호가 붙은 호도 호 경계다 — 빠지면 9의2호 문장이 9호에 묶여 '제9호'로 표시됐다(모의 2차 #65·#67).
_HO_MARKER_IN_BLOCK = re.compile(r"\n\s*(?:제\d+호(?:의\d+)?|\d{1,2}(?:의\d+)?\.)")


def _ho_label(no, branch=None):
    return f"제{int(no)}호" + (f"의{int(branch)}" if branch else "")


def _ho_tuple(s):
    """'제9호의2'·'9의2'·'제9호'·'9' → (9, 2)·(9, 0). 못 읽으면 None."""
    m = re.search(r"(\d+)\s*(?:호)?\s*(?:의\s*(\d+))?", s or "")
    return (int(m.group(1)), int(m.group(2) or 0)) if m else None


_HO_LINE = re.compile(r"^(\d+)(?:의(\d+))?\.")   # 줄 맨 앞 호 표시: '9.'·'9의2.'


def _호_목_분할(body):
    """본문을 항 → 호 → 목 트리 리스트로 분할.

    반환: [{"항": "제1항", "항_머리말": "…", "호": [{"호": "제1호", "목": ["가.", "나."], "본문": "…"}]}]
    항 표시가 없으면 전체를 하나의 항으로, 호 표시만 있으면 그 호들로 분할.
    항 마커는 줄 맨 앞 동그라미 숫자(①~⑳)를 쓴다(줄 맨 앞 표시가 없을 때만 문장 안 ①~⑩). 텍스트 "제1항"은
    문장 내 참조일 수 있어 항 마커로 사용하지 않는다(중복 필터링 불필요).
    ⑪ 이후 항이 ⑩에 묶여 '제10항'으로 표시되지 않게 줄 맨 앞 ⑪~⑳도 항 경계로 본다(실사용 점검, 소득령 제155조).
    """
    if not body:
        return []
    ant = [re.compile(r"[①-⑳]").search(body, m.start(1)) for m in re.finditer(r"(?m)^[ \t]*([①-⑳])", body)] \
        or list(re.finditer(r"[①-⑩]", body))
    if not ant:
        return [_항_블록(body, None)]
    out = []
    for idx, m in enumerate(ant):
        start = m.start()
        end = ant[idx + 1].start() if idx + 1 < len(ant) else len(body)
        block = body[start:end].strip()
        if block:
            norm = _항_번호_파싱(m.group(0))
            out.append(_항_블록(block, norm))
    return out


def _항_블록(block, 항_norm):
    """하나의 항 블록을 호·목으로 분할.

    반환: {"항": …, "항_머리말": …, "호": […]}
    항_머리말은 항 마커 뒤 첫 호 마커 앞까지의 텍스트(항의 도입부).
    개정 태그(<개정 …>) 내 날짜 숫자(예: 2019.12.31)가 호 마커로 오인되지 않도록
    호 마커 탐색 전에 개정 태그를 제거한다.
    호 마커는 \n 뒤에만 있는 것으로 제한하여 항 머리말 내 제N호를 오인하지 않는다.
    """
    # 개정 태그 제거 (호 마커 탐색용 별도 문자열)
    block_for_ho = re.sub(r"<개정[^>]*>|<개정\b[^>]*>", "", block)
    hos = list(re.finditer(_HO_MARKER_IN_BLOCK, block_for_ho))
    if not hos:
        return {"항": 항_norm or "전체", "항_머리말": block.strip(), "호": [{"호": None, "목": [], "본문": block.strip()}]}
    # 첫 호 마커 앞의 텍스트를 항_머리말로 보존 (원문 기준).
    first_ho_match = hos[0]
    항_머리말 = block[:first_ho_match.start()].strip()
    out = []
    for idx, m in enumerate(hos):
        # 호 마커 매치: \n\s*(제\d+호|\d{1,2}[\.\)])
        # 매치 그룹에서 호 번호 추출
        full_match = m.group(0)
        # 호 마커 부분 추출 (첫 줄바꿈 제외)
        ho_marker = full_match.strip()  # "\n1." → "1."
        # 호 라벨 파싱
        gm = _HO_HOL.match(ho_marker)
        gn = _HO_NUM.match(ho_marker)
        if gm:
            ho_label = _ho_label(gm.group(1), gm.group(2))
        elif gn:
            ho_label = _ho_label(gn.group(1), gn.group(2))
        else:
            ho_label = None
        # 호 내용 시작 위치: 매치 끝 위치 (호 마커 직후)
        body_start = m.end()
        # 다음 호 마커까지의 텍스트
        end = hos[idx + 1].start() if idx + 1 < len(hos) else len(block_for_ho)
        chunk = block_for_ho[body_start:end].strip()
        mok_seq = [m2.group() for m2 in _MOK.finditer(chunk)]
        out.append({"호": ho_label, "목": mok_seq, "본문": chunk})
    merged = []
    for b in out:
        if b["호"] is None and not merged:
            merged.append({"호": None, "목": b["목"], "본문": b["본문"]})
        else:
            merged.append(b)
    return {"항": 항_norm or "전체", "항_머리말": 항_머리말, "호": merged}

_AMEND_TAG = re.compile(r"<(?:개정|신설|전문개정|본조신설|타법개정|제목개정)[^>]*>")


def _kw_norm(s):
    """keyword 대조용 정규화 — 개정·신설 표시 제거, 공백 무시, 가운뎃점 통일, 소문자(실사용 점검 #92)."""
    s = _AMEND_TAG.sub("", s or "")
    s = re.sub(r"[·•‧∙]", "ㆍ", s)
    return re.sub(r"\s+", "", s).lower()


def _ho_runs(labels, all_labels):
    """같은 항의 호 라벨 목록을 연속 구간으로 묶는다. ['제1호','제2호','제3호'] → ['제1호~제3호']."""
    pos = {h: i for i, h in enumerate(all_labels)}
    runs, cur = [], []
    for h in labels:
        if cur and pos.get(h, -9) == pos.get(cur[-1], -9) + 1:
            cur.append(h)
        else:
            if cur: runs.append(cur)
            cur = [h]
    if cur: runs.append(cur)
    return [r[0] if len(r) == 1 else f"{r[0]}~{r[-1]}" for r in runs]


_MOK_LINE = re.compile(r"^\s*([가-하])\.\s")


def _mok_suffix(ho_body, kwn):
    """호 본문에서 keyword가 목(가.·나.) 줄에만 있으면 ' 아목'·' 가목·아목'을 돌려준다(2026-11-18).
    호 머리 줄에 있거나 줄 단위로 못 찾으면 ''(호까지만 표시). 목 아래 세목('1)')은 그 목에 속한다."""
    cur, moks, head_hit = None, [], False
    for ln in ho_body.split("\n"):
        m = _MOK_LINE.match(ln)
        if m: cur = m.group(1)
        if kwn in _kw_norm(ln):
            if cur is None: head_hit = True
            elif cur not in moks: moks.append(cur)
    if head_hit or not moks: return ""
    return " " + "·".join(m + "목" for m in moks)


def _keyword_scope(body, keyword, jo_label=""):
    """keyword가 든 항 머리말(각 호 외의 부분)·호·호 없는 항을 찾아 (본문, 일치_위치, 맥락_위치)를 돌려준다. 없으면 None.

    - 항 머리말에 keyword가 있으면 '제N항 각 호 외의 부분'으로 일치 표시(실사용 점검 #92 — 머리말을 안 봐서 '일치 없음'이던 문제).
    - 그 머리말이 "다음 각 호"로 이어지면 그 항의 호 전부를 함께 붙이되, keyword가 없는 호는 '맥락_위치'로 따로 적는다(#100).
    - 대조는 공백·개정 표시를 무시한다.
    """
    kwn = _kw_norm(keyword)
    if not body or not kwn:
        return None
    first_line = body.split("\n")[0].strip()
    jo_head = re.sub(r"<개정[^>]*>|<개정\b", "", first_line).strip()
    match_locs, ctx_locs, chunks = [], [], []
    for ant in _호_목_분할(body):
        disp = jo_label if ant["항"] == "전체" else ant["항"]
        head = ant.get("항_머리말", "")
        hos = [h for h in ant["호"] if h["본문"]]
        has_ho = any(h["호"] for h in hos)
        head_hit = has_ho and kwn in _kw_norm(head)
        with_all = head_hit and "각호" in _kw_norm(head)
        if head_hit:
            match_locs.append(f"{disp} 각 호 외의 부분" if disp else "각 호 외의 부분")
        lines, ctx = [], []
        for h in hos:
            hb = h["본문"]
            if not h["호"]:
                if kwn in _kw_norm(hb):          # 호 없는 항 — 본문이 곧 항 전체
                    match_locs.append(disp or "전체")
                    lines.append(hb)
                continue
            hit = kwn in _kw_norm(hb)
            if hit or with_all:
                n, b = _ho_tuple(h["호"])
                lines.append(f"{n}{'의' + str(b) if b else ''}. {hb}")
                if hit:
                    match_locs.append(f"{disp} {h['호']}{_mok_suffix(hb, kwn)}".strip())
                else:
                    ctx.append(h["호"])
        if not (head_hit or lines):
            continue
        if has_ho:
            항_head = re.sub(r"<개정[^>]*>|<개정\b", "", head).strip()
            if 항_head and 항_head != jo_head:
                chunks.append(항_head)
        chunks.extend(lines)
        all_hos = [h["호"] for h in hos if h["호"]]
        ctx_locs += [f"{disp} {r}".strip() for r in _ho_runs(ctx, all_hos)]
    if not match_locs:
        return None
    return jo_head + "\n" + "\n".join(chunks), match_locs, ctx_locs


def _호_목_맥락_분할(body):
    """호 본문 + 항/호 머리말(한 줄 요약) 정보를 함께 반환.

    반환: [{"항": …, "항_머리말": …, "호": …, "호_머리말": …, "본문": …}]
    - 항 마커가 없는 호-only 구조에서는 항_머리말을 비운다(호 간 중복 방지).
    - 각 항의 항_머리말은 `_호_목_분할`이 보존한 실제 항 머리말(항 마커 뒤 첫 호 앞 텍스트)을 사용한다.
      호-only 구조에서는 항 마커 없이 호들만 있으므로 항_머리말을 ""로 둔다.
    """
    tree = _호_목_분할(body)
    # 항 마커가 하나도 없는 호-only 구조 → 항_머리말 사용 안 함
    no_ant_markers = bool(tree) and tree[0]["항"] == "전체"
    out = []
    for ant in tree:
        항_label = ant["항"]
        if no_ant_markers:
            head = ""
        else:
            # `_호_목_분할` → `_항_블록`이 보존한 실제 항 머리말 사용
            head = ant.get("항_머리말", "")
        for ho in ant["호"]:
            hb = ho["본문"]
            hfirst = hb.split("\n")[0].strip()[:80] if hb else ""
            out.append({"항": 항_label, "항_머리말": head, "호": ho["호"],
                        "호_머리말": hfirst, "본문": hb})
    return out


# ── law_article 목차 (SPEC t1) ────────────────────────────────────────────────────

_HEAD_KIND_RE = re.compile(r"^제\d+(관|장|절|편)(?:의\d+)?(?=\s|$)")  # Claude 10-15: 제2장의2 같은 가지 머리 포함


def _heading_kind(content):
    """조문내용에서 머리 종류(관·장·절·편) 판별. 아니면 None."""
    m = _HEAD_KIND_RE.match(content.strip())
    return m.group(1) if m else None


def _heading_level(kind):
    return {"편": 0, "장": 1, "절": 2, "관": 3}.get(kind, 99)


def _clean_heading_name(content):
    """머리 원문에서 개정·신설 태그와 '삭제' 접미 제거 후 trim."""
    s = content.strip()
    s = re.sub(r"<개정[^>]*>|<개정\b|<신설[^>]*>|<신설\b", "", s).strip()
    if s.endswith(" 삭제"):
        s = s[:-3].rstrip()
    return s


def _is_deleted_article(content, norm):
    """조문내용이 '제N조 삭제'로 시작하면 True."""
    return content.strip().startswith(norm + " 삭제")


def toc_outline(units, article_no, max_chars=1500):
    """법령 조문단위 목록에서 목차 정보를 반환.

    units: lawService.do '법령.조문.조문단위' 목록.
    article_no: 정규화된 조 번호('제34조').
    반환: {'전체': '…'} (small) 또는 {'개요': '…', '이 조가 속한 곳': '…', '같은 곳 조문': '…'} (large).
    """
    norm, _ = normalize_article(article_no)

    # 1. 머리(편·장·절·관)와 조문을 분리
    heads = []       # [{"i", "level", "name", "start", "end", "articles"}]
    article_map = {} # norm → {"번호", "제목", "쪽"}
    for i, u in enumerate(units):
        if u.get("조문여부") == "전문":
            content = u.get("조문내용") or ""
            kind = _heading_kind(content)
            if kind is None:
                continue
            name = _clean_heading_name(content)
            level = _heading_level(kind)
            jo_str = _jo_str(u.get("조문번호", "0"), u.get("조문가지번호") or "00")
            try:
                no = int(re.search(r"\d+", jo_str).group())
            except Exception:
                continue
            heads.append({"i": i, "level": level, "name": name,
                          "jo_no": no, "articles": []})
        elif u.get("조문여부") == "조문":
            jo_str = _jo_str(u.get("조문번호", "0"), u.get("조문가지번호") or "00")
            try:
                no = int(re.search(r"\d+", jo_str).group())
            except Exception:
                continue
            content = u.get("조문내용") or ""
            if _is_deleted_article(content, jo_str):
                continue
            title = u.get("조문제목") or ""
            article_map[jo_str] = {"번호": no, "쪽": jo_str, "제목": title,
                                   "content": content}

    if not article_map:
        return {}

    # 2. 각 머리의 범위(구간) 결정: 다음 같은수준 이상 머리 직전까지의 조문(삭제 제외)
    for idx, h in enumerate(heads):
        end_idx = len(units)
        for j in range(idx + 1, len(heads)):
            if heads[j]["level"] <= h["level"]:
                end_idx = heads[j]["i"]
                break
        lo = h["i"] + 1
        articles = []
        first_no = None
        last_no = None
        for k in range(lo, end_idx):
            u = units[k]
            if u.get("조문여부") != "조문":
                continue
            js = _jo_str(u.get("조문번호", "0"), u.get("조문가지번호") or "00")
            if js not in article_map:
                continue
            a = article_map[js]
            articles.append(a)
            if first_no is None:
                first_no = a["번호"]
            last_no = a["번호"]
        h["articles"] = articles
        h["first_no"] = first_no
        h["last_no"] = last_no

    # 3. 전체 목차(모든 조)
    items = []
    for a in sorted(article_map.values(), key=lambda x: tuple(map(int, re.findall(r"\d+", x["쪽"])))):
        item = f"{a['쪽']} {a['제목']}" if a["제목"] else a["쪽"]
        items.append(item)
    전체 = " · ".join(items)

    def window(entries):
        if len(" · ".join(entries)) <= max_chars:
            return " · ".join(entries)
        center = next((i for i, item in enumerate(entries) if item.split()[0] == norm), 0)
        lo, hi = center, center + 1

        def render(start, end):
            visible = entries[start:end]
            if start:
                visible = [f"… {entries[0].split()[0]}~{entries[start-1].split()[0]} 생략", *visible]
            if end < len(entries):
                visible = [*visible, f"… {entries[end].split()[0]}~{entries[-1].split()[0]} 생략"]
            return " · ".join(visible)

        while True:
            choices = [(lo - 1, hi), (lo, hi + 1)]
            if center - lo > hi - center - 1:
                choices.reverse()
            fits = next(((a, b) for a, b in choices
                         if 0 <= a and b <= len(entries) and len(render(a, b)) <= max_chars), None)
            if not fits:
                result = render(lo, hi)
                if len(result) <= max_chars:
                    return result
                return entries[center][:max(0, max_chars - 1)] + "…"
            lo, hi = fits

    # 머리가 아예 없는 법령(조세범 처벌법 등): 전체 목차가 max_chars 이하면 그대로 반환
    if not heads:
        if len(전체) <= max_chars:
            return {"전체": 전체}
        return {"전체": window(items)}

    # 4. 조가 있는 머리만 유지
    hits = [h for h in heads if h["articles"]]
    if not hits:
        if len(전체) <= max_chars:
            return {"전체": 전체}
        return {"전체": window(items)}

    if len(전체) <= max_chars:
        return {"전체": 전체}

    # 5. 개요: "이름(첫조~끝조)", 가지번호 포함. 길면 관→절 순으로 빼고, 그래도 넘으면 자름 (Claude 10-15: 범위에 가지번호 빠지던 것 수정)
    def _join(maxlev):
        return " · ".join(f"{h['name']}({h['articles'][0]['쪽']}~{h['articles'][-1]['쪽']})"
                          for h in hits if h["level"] <= maxlev)
    개요 = _join(99)
    for lev in (2, 1):
        if len(개요) <= max_chars:
            break
        개요 = _join(lev)
    if len(개요) > max_chars:
        개요 = 개요[:max(0, max_chars - 7)] + "… 일부 생략"

    # 6. 요청 조가 목록에 있으면 가장 낮은 수준 머리 + 그 범위
    요청 = None
    for h in hits:
        for a in h["articles"]:
            if a["쪽"] == norm:
                if 요청 is None or h["level"] > 요청["level"]:
                    요청 = {"level": h["level"], "name": h["name"], "articles": h["articles"]}
                break

    if 요청:
        same_items = []
        for a in sorted(요청["articles"], key=lambda x: tuple(map(int, re.findall(r"\d+", x["쪽"])))):
            item = f"{a['쪽']} {a['제목']}" if a["제목"] else a["쪽"]
            same_items.append(item)
        same_str = " · ".join(same_items)
        if len(same_str) > max_chars:
            same_str = window(same_items)
        return {"개요": 개요, "이 조가 속한 곳": 요청["name"], "같은 곳 조문": same_str}

    return {"개요": 개요}


def toc(law, article_no, as_of=""):
    """version 조회(이미 캐시 활용) → 법 전체 조문단위 조회 → toc_outline."""
    norm, _ = normalize_article(article_no)
    mst, ef = version(law, as_of)
    if not mst:
        return {"error": f"'{law}'를 찾지 못했거나 {as_of or '오늘'} 이전 시행본이 없음"}
    try:
        units = _raw_units(law, ef)
        return toc_outline(units, norm)
    except (net.Unreachable, net.BudgetExceeded):
        raise   # 호출한 쪽이 '부분 결과'로 표시
    except Exception as e:
        return {"error": _mask_oc(str(e))}
