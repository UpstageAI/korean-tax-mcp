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
from .core import law_article, law_toc
from .core.law_article import texts as _texts
from .settings import get_setting
from .law_text import (  # noqa: F401 — 글 가공 함수는 law_text에 있고, 예전 이름(law.…)으로도 쓸 수 있게 다시 내보낸다
    _AMEND_TAG,
    _ARTICLE_RE,
    _ARTICLE_TITLE_RE,
    _HO_HOL,
    _HO_LINE,
    _HO_MARKER_IN_BLOCK,
    _HO_NUM,
    _HO_ONE,
    _MOK,
    _MOK_LINE,
    _PARA_START,
    _apply_long_article_logic,
    _article_mentioned,
    _build_truncated_body,
    _cut_at_line_break,
    _ho_label,
    _ho_runs,
    _ho_tuple,
    _jo_str,
    _keyword_scope,
    _kw_norm,
    _kw_split,
    _last_cell,
    _list,
    _mok_suffix,
    _name_key,
    _normalize_paragraph_spec,
    _parse_paragraphs,
    _payload_units,
    _pick_paragraph,
    _sentences_with_keywords,
    _split_article_title,
    _split_paragraphs,
    _title_compress,
    _title_score,
    _추출_호_본문,
    _항_내_호_목록,
    _항_번호_파싱,
    _항_범위,
    _항_블록,
    _호_뒤_파싱,
    _호_목_맥락_분할,
    _호_목_분할,
    _호_목록_본문,
    _호_목록_선택,
    _호_목록_파싱,
    _호_문자열_파싱,
    _호_하나,
    article_scope,
    hang_circled,
    hang_num,
    ho_text,
    normalize_article,
    requested_ho as requested_ho,
)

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
_CACHE_TTL = int(get_setting("KOREAN_TAX_MCP_CACHE_TTL"))


_ttl_cache = partial(net.ttl_cache, ttl=_CACHE_TTL)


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


KST = timezone(timedelta(hours=9))


def today():
    """오늘(한국 표준시) YYYYMMDD — 법령 시행일은 한국 날짜 기준."""
    return datetime.now(KST).strftime("%Y%m%d")


def today_date():
    """오늘(한국 표준시)을 date로 — 이 패키지에서 '오늘'을 읽는 곳은 today()와 이 함수뿐이다(시험이 지킨다)."""
    return datetime.strptime(today(), "%Y%m%d").date()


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


def upcoming(law, as_of=""):
    """기준일(없으면 오늘)에 공포돼 있지만 아직 시행 전인 개정본(공포일 ≤ 기준일 < 시행일)의 [(시행일자, 가장 늦은 공포일자)], 시행일 순.
    기준일 뒤에 공포된 개정은 세지 않는다 — 지난 기준일로 물으면 그날에는 없던 개정이기 때문이다. 날짜가 8자리 숫자가 아닌 줄은 건너뛴다.
    연혁 표시(현행·연혁·시행예정)가 아니라 시행일로 판단한다 — 오래전에 공포돼 시행일만 먼 줄이 '연혁'으로 표시된 경우가 있다. 조회에 쓰는 판은 바꾸지 않는다 — 알림용."""
    day = as_of_or_today(as_of)
    out = {}
    for v in _versions(law):
        ef, pub = str(v.get("시행일자") or ""), str(v.get("공포일자") or "")
        if re.fullmatch(r"\d{8}", ef) and re.fullmatch(r"\d{8}", pub) and pub <= day < ef:
            out[ef] = max(out.get(ef, ""), pub)
    return sorted(out.items())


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


_ARTICLE_CHANGE_NOTE = re.compile(r"[ 	]*<(?:개정|신설)[ 	]+[\d., 	]+>(?=[ 	]*$)", re.M)


def article(law, article_no, as_of="", *, edition=None):
    return law_article.article(
        law, article_no, as_of,
        normalize_article=normalize_article,
        version_row=version_row,
        jo6=jo6,
        fetch_article=_jo,
        name_notes=name_notes,
        hang_circled=hang_circled,
        edition=edition,
    )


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


def _three_tier(law):
    mst, _ = version(law)
    return _three_tier_rows(mst) if mst else []


@_ttl_cache(maxsize=64)
def _three_tier_rows(mst):
    d = _get("lawService.do", f"target=thdCmp&MST={mst}&knd=2")
    return _list(d.get("LspttnThdCmpLawXService", {}).get("위임조문삼단비교", {}).get("법률조문"))


_three_tier.cache_clear = _three_tier_rows.cache_clear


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
    if any(law_toc.is_deleted_article(text, norm) for h, ho, text in rows if not h and not ho):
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


_ADDENDA_HEADING = re.compile(r"^[ \t]*제\s*\d+\s*조(?:의\s*\d+)?[ \t]*\(([^\n)]+)\)", re.M)
_ADDENDA_OWNER = re.compile(r"^\s*부\s*칙\s*[（(]([^）)]+)[）)]")
_ADDENDA_ITEM = re.compile(r"^(?:[①-⑳㉑-㉟㊱-㊿]|<\d+>)\s*")
_ADDENDA_SECTION_TITLE = re.compile(r"(?:.*(?:법률?|법령|시행령|시행규칙)」?\s*의\s*개정|시행일"
                                    r"|.*(?:적용례|경과조치)|다른\s*법(?:률|령)?과의\s*관계)")
_AMENDMENT_START = re.compile(r"(?:「[^」]+」|[가-힣\d ·ㆍ]+?)\s*(?:일부|전부)를\s*다음과\s*같이\s*개정")
_OMITTED_ARTICLES = re.compile(r"제\d+조(?:의\d+)?\s*(?:부터\s*제\d+조(?:의\d+)?까지\s*)?생략")


def _addenda_text(unit):
    return "\n".join(_texts({"부칙내용": unit.get("부칙내용")}))


def _foreign_amendment_excerpt(text, name):
    """다른 법 부칙에서는 요청 법령을 명시한 조·항과 그 이어지는 줄만 읽는다."""
    target = re.compile(r"(?<![가-힣])「?" + re.escape(name)
                        + r"」?(?=\s*(?:일부|전부|중|제\d+조|의\s*개정|에\s*(?:관한|따른|대한)))")
    keep = False
    named_heading = False
    article_paragraphs = False
    excerpt = []
    for line in text.splitlines()[1:]:
        clause = line.strip()
        heading = _ADDENDA_HEADING.match(clause)
        if heading:
            clause = clause[heading.end():].lstrip()
            names_target = bool(target.search(heading[1]))
            if names_target or _ADDENDA_SECTION_TITLE.fullmatch(heading[1]):
                keep = named_heading = names_target
                article_paragraphs = False
            else:
                # 신설 조문의 '제N조(제목) ① …'와 다음 줄의 '② …'는 같은 개정 본문이다.
                article_paragraphs = keep and (not clause or bool(_ADDENDA_ITEM.match(clause)))
        item = _ADDENDA_ITEM.match(clause)
        if item:
            clause = clause[item.end():]
        if target.match(clause):
            keep = True
            article_paragraphs = False
        elif _AMENDMENT_START.match(clause) or _OMITTED_ARTICLES.match(clause):
            keep = named_heading = article_paragraphs = False
        elif item and (not article_paragraphs or clause.startswith(("생략", "부터"))):
            keep = named_heading
            article_paragraphs = False
        if keep:
            excerpt.append(line)
    return "\n".join(excerpt)


def _amendment_mentions_article(line, norm):
    # _article_mentioned는 부칙 자체의 조 번호를 제외한다. 개정 본문의 조 제목은 번호도 대조한다.
    heading = _ADDENDA_HEADING.match(line)
    if heading and not _ADDENDA_SECTION_TITLE.fullmatch(heading[1]):
        if re.sub(r"\s+", "", heading[0].split("(", 1)[0]) == norm:
            return True
    return _article_mentioned(line, norm)


def _own_article_addenda(edition, units, norm, raw):
    """타법개정이 다른 조를 바꾼 경우, 시행된 자체 개정 중 이 조를 명시한 가장 최근 부칙을 찾는다."""
    name = edition.get("법령명한글") or raw.get("기본정보", {}).get("법령명_한글")
    candidates = {}
    for unit in units:
        if not isinstance(unit, dict):
            continue
        text = _addenda_text(unit)
        owner = _ADDENDA_OWNER.match(text)
        if owner and _name_key(owner[1]) != _name_key(name):
            continue
        if not (any(_article_mentioned(line, norm) for line in text.splitlines())
                or any(_article_mentioned(m[1], norm) for m in _ADDENDA_HEADING.finditer(text))):
            continue
        candidates[(unit.get("부칙공포일자"), str(unit.get("부칙공포번호")).lstrip("0"))] = text
    if not candidates:
        return None
    content, _ = law_article._article_content(raw, jo6(norm), norm)
    dates = [f"{int(y):04}{int(m):02}{int(d):02}"
             for line in _texts(content) for tag in _AMEND_TAG.findall(line)
             for y, m, d in re.findall(r"(\d{4})\.\s*(\d{1,2})\.\s*(\d{1,2})", tag)]
    enacted = [row for row in _versions(name) if row.get("시행일자", "99999999") <= edition["시행일자"]
               and row.get("제개정구분명") != "타법개정"]
    # 조문에 개정일 표시가 없으면 가장 최근에 공포되어 시행 중인 자체 개정까지만 본다.
    latest_change = max(dates, default=None) or max((r.get("공포일자") or "" for r in enacted), default="")
    matches = []
    for row in enacted:
        key = (row.get("공포일자"), str(row.get("공포번호")).lstrip("0"))
        if key in candidates and key[0] == latest_change:
            matches.append((row, candidates[key]))
    return max(matches, key=lambda pair: (pair[0]["시행일자"], pair[0]["공포일자"]), default=None)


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

    def unverified(reason):
        result["안내"] = reason
        result["대체 조회"] = (
            "원문 위치에서 해당 시행본의 부칙을 확인하세요. article_addenda에 같은 법령명과 "
            "공포일(promulgated)을 넣으면 그날의 부칙을, 조 번호(article)를 넣으면 관련 부칙을 볼 수 있습니다. 공포번호도 대조하세요."
        )
        return result

    if not date or not number:
        return unverified("시행본의 공포일 또는 공포번호를 확인할 수 없습니다.")
    try:
        raw = _eflaw(mst, effective)
    except (OSError, RuntimeError, ValueError, AttributeError):
        # 부칙 조회 실패는 이미 받은 조문 응답에 영향을 주지 않는다.
        return unverified("부칙 원문 조회 실패. 받은 조문 본문은 그대로 볼 수 있습니다.")
    if not isinstance(raw, dict) or not raw or raw.get("error"):
        return unverified("부칙 원문 조회 실패. 법제처 응답을 확인하세요.")
    metadata = raw.get("기본정보") or {}
    if not isinstance(metadata, dict) or not law_article._same_edition(edition, metadata, edition.get("법령명한글", "")):
        return unverified("부칙 원문과 조문이 가리키는 시행본 정보가 다릅니다.")
    addenda = raw.get("부칙")
    if not addenda and ("기본정보" in raw or "조문" in raw or "부칙" in raw):
        return unverified("조회한 시행본 응답에 부칙 없음.")
    if not isinstance(addenda, dict):
        return unverified("부칙 원문 조회 실패. 부칙 목록을 확인할 수 없습니다.")
    units = _list(addenda.get("부칙단위"))
    if not units:
        return unverified("조회한 시행본 응답에 부칙 없음.")
    matched = [
        unit for unit in units
        if isinstance(unit, dict)
        and str(unit.get("부칙공포일자") or "") == str(date)
        and str(unit.get("부칙공포번호") or "").lstrip("0") == str(number).lstrip("0")
    ]
    if not matched:
        return unverified("해당 공포일과 공포번호에 일치하는 부칙을 찾지 못했습니다.")
    texts = [_addenda_text(unit) for unit in matched]
    if not any(text.strip() for text in texts):
        return unverified("일치하는 부칙의 본문이 비어 있습니다.")
    full_text = "\n".join(text for text in texts if text.strip())
    owner = _ADDENDA_OWNER.match(full_text)
    name = edition.get("법령명한글") or metadata.get("법령명_한글", "")
    if edition.get("제개정구분명") == "타법개정" or owner and _name_key(owner[1]) != _name_key(name):
        excerpt = _foreign_amendment_excerpt(full_text, name) if name else ""
        own = None
        mentions_article = any(_amendment_mentions_article(line, norm) for line in excerpt.splitlines())
        if name and not mentions_article:
            try:
                own = _own_article_addenda(edition, units, norm, raw)
            except (OSError, RuntimeError, ValueError):
                return unverified("타법개정과 이 조의 자체 개정 연혁을 대조하지 못했습니다.")
        if own:
            row, full_text = own
            result["개정 식별 정보"] = {"공포일": row["공포일자"], "공포번호": row["공포번호"]}
            result["안내"] = (f"시행일은 조회한 시행본의 날짜입니다. {norm}의 적용례는 "
                            f"법령 자체 개정(제{row['공포번호']}호)의 부칙에서 발췌했습니다.")
        else:
            if not excerpt:
                return unverified("타법개정 부칙에서 이 법에 해당하는 조항을 특정할 수 없습니다.")
            result["전문"] = excerpt
            note = "타법개정 부칙 중 이 법 관련 문구만 발췌했습니다."
            if not mentions_article:
                note += " 요청한 조의 적용례는 별도로 확인하세요."
            return unverified(note)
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
    return unverified("부칙 원문에 생략 표시 또는 빈 본문이 있습니다.")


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
    if promulgated and not out and as_of is None:
        # 공포됐지만 아직 시행 전인 개정의 부칙은 오늘 시행본에 없다 — 그 개정이 처음 시행되는 시행본에서 찾는다.
        later = [str(row["시행일자"]) for row in _versions(law) if str(row.get("공포일자")) == promulgated and str(row.get("시행일자")) > ef]
        if later:
            return {**addenda(law, article_no, promulgated, since, n, min(later), line_offset),
                    "시행 전 개정": f"{min(later)} 시행 예정 — 그 시행본의 부칙"}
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


# ── law_article 목차 (SPEC t1) ────────────────────────────────────────────────────

def toc_outline(units, article_no, max_chars=1500):
    """법령 조문단위 목록에서 전체 또는 요약 목차를 반환한다."""
    return law_toc.toc_outline(
        units, article_no, max_chars, normalize_article=normalize_article, jo_label=_jo_str
    )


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
