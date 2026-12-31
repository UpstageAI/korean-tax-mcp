"""국세법령정보시스템(taxlaw.nts.go.kr) 조회 — 통합검색·문서 본문·기본통칙·세법집행기준.

사이트 화면이 쓰는 공개 조회(action.do)를 그대로 호출한다(로그인 불필요, 조회만).
국세청 서버 부담을 줄이려고 같은 요청은 디스크 캐시(기본 1일), 호출 간격은 최소 0.5초로 둔다.
- 검색: 질의회신·과세기준자문·사전답변 등(question), 판례·심판·이의·심사(precedent). 최신순/정확도순, 세목·기간·조문 필터.
- 본문: 문서 id(DOC_ID) → 질의·사실관계·회신(또는 판결 주문·이유) 전문과 관련 조문.
- 기본통칙: 법령별 최신 고시본에서 조문(법 제N조·영 제M조)별 통칙 전문.
- 세법집행기준: 책자(PDF 뷰어)라 본문 API가 없음 — 조문별 항목 제목·쪽·링크만.
"""
import hashlib
import html
import json
import re
import ssl
import threading
import time
import urllib.parse
import urllib.request
from functools import lru_cache
from pathlib import Path

from .errors import ClassifiedValueError, exception_name, out_of_scope
from .settings import get_setting
from . import _mask_oc, law as drf, net, overruled

BASE = "https://taxlaw.nts.go.kr"
CTX = ssl.create_default_context(); CTX.verify_flags &= ~ssl.VERIFY_X509_STRICT
TAX_CODES = {"국기": "301", "국징": "302", "법인": "303", "소득": "305", "부가": "306", "양도": "307", "상증": "308", "조특": "309", "국조": "310", "종부": "311"}
KINDS = {"해석": "question", "판례": "precedent"}


CACHE = Path(get_setting("KOREAN_TAX_MCP_CACHE"))
TTL = int(get_setting("KOREAN_TAX_MCP_CACHE_TTL", use_aliases=False))
_lock = threading.Lock(); _last = [0.0]
UA = net.USER_AGENT


def _act(action, param, timeout=net.TIMEOUT):
    serialized = json.dumps(param, ensure_ascii=False, sort_keys=True)
    key = hashlib.sha256(json.dumps([action, param], ensure_ascii=False, sort_keys=True).encode()).hexdigest()
    return _cached_action(CACHE / f"{key}.json", action, serialized, timeout)


@net.ttl_cache(maxsize=0, ttl=0)
def _cached_action(f, action, serialized, timeout):
    try:
        if f.exists() and time.time() - f.stat().st_mtime < TTL: return json.loads(f.read_text())
    except Exception:
        pass
    with _lock:   # 호출 간격 0.5초 이상
        wait = 0.5 - (time.time() - _last[0])
        if wait > 0: time.sleep(wait)
        _last[0] = time.time()
    out = _fetch(action, json.loads(serialized), timeout)
    try:
        CACHE.mkdir(parents=True, exist_ok=True); f.write_text(json.dumps(out, ensure_ascii=False))
    except Exception:
        pass
    return out


def _fetch(action, param, timeout=net.TIMEOUT):
    """연결 끊김·시간 초과는 net.request가 최대 3회 시도. 끝내 안 되면 net.Unreachable(다음 단계 안내 포함)."""
    data = urllib.parse.urlencode({"actionId": action, "paramData": json.dumps(param, ensure_ascii=False)}).encode()
    req = urllib.request.Request(BASE + "/action.do", data=data, method="POST",
                                 headers={"Content-Type": "application/x-www-form-urlencoded", "User-Agent": UA})
    d = json.loads(net.request(req, site="nts", ctx=CTX, timeout=timeout))
    if d.get("status") != "SUCCESS": raise RuntimeError(f"NTIS 응답 {d.get('status')}: {d.get('message')}")
    return d["data"][action]


def _clean(s):
    s = re.sub(r"<!H[SE]>", "", s or "")
    s = re.sub(r"<br\s*/?>|</p>", "\n", s)
    s = html.unescape(re.sub(r"<[^>]+>", " ", s))
    return re.sub(r"[ \t ]+", " ", re.sub(r"\n\s*\n+", "\n", s)).strip()


def _date(s): return f"{s[:4]}.{s[4:6]}.{s[6:8]}." if s and len(s) >= 8 else ""


def in_period(day, start="", end=""):
    """'YYYY.MM.DD.' 일자가 start~end(YYYYMMDD, 양 끝 포함, 빈 값이면 제한 없음) 안인지. 기간이 있는데 일자가 비면 False."""
    if not (start or end): return True
    digits = re.sub(r"\D", "", day or "")
    return len(digits) == 8 and (not start or start <= digits) and (not end or digits <= end)


def jo_code(article):
    """'제52조' → '0052005', '제28조의2' → '0028025' (NTIS 조문 고유번호: 조 4자리 + 가지 2자리 + 5)."""
    m = re.fullmatch(r"제?(\d+)조(?:의(\d+))?", (article or "").strip())
    if not m: raise ClassifiedValueError("조문은 '제52조' 형식", "입력")
    return f"{int(m.group(1)):04d}{int(m.group(2) or 0):02d}5"


@net.ttl_cache(maxsize=1, ttl=TTL)
def laws():
    """NTIS 조세법령 이름 → ntstBscId. 법률(01)·시행령(02)·시행규칙(03) 목록이 따로 있다."""
    out = {}
    for rows, error in net.batch(lambda code: _act("ASISTZ001MR01", {"ntstSysClCd": code}), ("01", "02", "03")):
        if error is not None:
            raise error
        out.update({x["ntstNm"]: x["ntstBscId"] for x in rows})
    return out


def law_id(name):
    """정식 이름('법인세법 시행령')으로 찾는다. 띄어쓰기 없는 표기('법인세법시행령')도 허용.
    시행령·시행규칙을 법률 ID로 대체하지 않는다(대체하면 다른 조문의 해석이 섞임)."""
    m = laws()
    if name in m: return m[name]
    norm = re.sub(r"\s+", "", name)
    for k, v in m.items():
        if re.sub(r"\s+", "", k) == norm: return v
    return None


STOP = ("여부", "경우", "해당", "관련", "대한", "있는지", "되는지", "하는지", "적용", "따른", "위한", "그", "및", "등")


def _keywords(q, k):
    """긴 쟁점 문장 → 조사·어미를 떼고 앞쪽 핵심 명사 k개."""
    out = []
    for w in re.findall(r"[가-힣A-Za-z0-9]+", q):
        w = re.sub(r"(으로|에서|에게|로서|로써|까지|부터|하는|되는|하여|으로서|의|가|이|은|는|을|를|에|와|과|로|도|만|인|한|된|할)$", "", w)
        if len(w) >= 2 and w not in STOP and w not in out: out.append(w)
    # 법률 복합어와 문장 끝의 쟁점을 우선한다.
    ranked = sorted(enumerate(out), key=lambda pair: (-(len(pair[1]) >= 4), -pair[0]))
    return " ".join(out[i] for i in sorted(i for i, _ in ranked[:k]))


def _search_ntis(query, kinds=("해석", "판례"), tax=None, sort="정확도", n=10, start="", end="", article=None, law=None, *, notes=None):
    if sort == "정확도" and not article and len(_keywords(query, 9).split()) >= 3:
        return _pooled(query, kinds, tax, n, start, end, notes=notes)
    dated = {"by_registered": True} if start or end else {}
    out = _search(query, kinds, tax, sort, n, start, end, article, law, **dated)
    dropped = getattr(out, "dropped", False)
    if not out:   # 긴 문장은 국세청 검색이 모든 단어를 요구해 0건 — 핵심어로 줄여 재시도
        for k in (5, 3):
            q2 = _keywords(query, k)
            if q2 and q2 != query:
                out = _search(q2, kinds, tax, sort, n, start, end, article, law, **dated)
                dropped = dropped or getattr(out, "dropped", False)
                if out:
                    for r in out: r["검색어(축약)"] = q2
                    break
    if dropped and notes is not None: notes.append(DROPPED_NOTE)
    return out


def search(query, kinds=("해석", "판례"), tax=None, sort="정확도", n=10, start="", end="", article=None, law=None, *, notes=None):
    try:
        return _search_ntis(query, kinds, tax, sort, n, start, end, article, law, notes=notes)
    except net.Unreachable as exc:
        # DRF 목록에는 NTIS 세목·등록일·인용 조문과 동등한 필터가 없다.
        if tax or start or end or article:
            raise
        fallback = []
        for kind in kinds:
            try:
                fallback.extend(_drf_list(_keywords(query, 4) or query, kind, n))
            except (drf.NoKey, *net.REQUEST_ERRORS) as error:
                if notes is not None:
                    notes.append(f"법제처 {kind}: {_msg(error)}")
        if not fallback:
            raise exc
        if notes is not None:
            notes.append(f"국세청: {_msg(exc)}. 법제처 검색 결과를 반환합니다.")
        return fallback


def _drf_list(query, kind, n):
    target, container, id_key, title, number, day = (
        ("prec", "PrecSearch", "판례일련번호", "사건명", "사건번호", "선고일자") if kind == "판례" else
        ("expc", "ExpcSearch", "법령해석례일련번호", "안건명", "안건번호", "회신일자")
    )
    params = urllib.parse.urlencode({"target": target, "query": query, "display": n, "search": 2})
    payload = drf._get("lawSearch.do", params).get(container, {})
    out = []
    for row in drf._list(payload.get(target)):
        if not isinstance(row, dict) or not row.get(id_key):
            continue
        seq = str(row[id_key])
        link_key = "판례상세링크" if target == "prec" else "법령해석례상세링크"
        link = row.get(link_key) or ""
        out.append({"구분": kind, "제목": row.get(title, ""), "문서번호": row.get(number, ""),
                    "일자": row.get(day, ""), "요지": "", "세목": "", "id": f"{target}:{seq}",
                    "링크": urllib.parse.urljoin("https://www.law.go.kr", link) if link else "",
                    "출처": "법제처", "일자 기준": day})
    if kind == "판례":
        order = {"대법원": 0, "고등법원": 1, "지방법원": 2}
        courts = {str(row[id_key]): row.get("법원명", "") for row in drf._list(payload.get(target))
                  if isinstance(row, dict) and row.get(id_key)}
        out.sort(key=lambda row: next((rank for court, rank in order.items()
                                       if court in courts[row["id"].split(":")[1]]), 3))
    return out[:n]


def _drf_document(target, seq, limit):
    params = urllib.parse.urlencode({"target": target, "ID": seq})
    payload = drf._get("lawService.do", params)
    row = next((value for value in payload.values() if isinstance(value, dict)), {})
    prec = target == "prec"
    body = _clean(row.get("판례내용")) if prec else "\n".join(
        _clean(row.get(key)) for key in ("질의요지", "회답", "이유")
    ).strip()
    if not row:
        raise ClassifiedValueError("법제처 응답에서 해당 문서의 상세 정보를 찾지 못했습니다", "조회 실패")
    return {"제목": row.get("사건명" if prec else "안건명", ""),
            "문서번호": row.get("사건번호" if prec else "안건번호", ""),
            "요지": _clean(row.get("판결요지" if prec else "회답")),
            "본문": _excerpt(body, limit), "잘림": len(body) > limit,
            "출처": "법제처", "id": f"{target}:{seq}"}


def search_issues(issues, kinds=("해석", "판례"), tax=None, n_per=5, recent_years=3, *, raise_if_all_failed=False, notes=None):
    """쟁점마다 search(정확도)와 _search(최신·최근연도)를 따로 호출해 쟁점별로 묶는다.

    모델이 나눈 쟁점 여러 개를 각각 검색해 쟁점별 결과로 반환. 쟁점 하나면 search_tax_rulings 사용.
    반환: [{"쟁점": str, "결과": [{..., "선정": "정확도"|"최근"}]}, ...] 또는 {"쟁점": str, "결과": [], "오류": str}.
    """
    from datetime import timedelta

    first_failure = None
    out = []
    for issue in issues:
        try:
            acc = search(issue, kinds, tax, "정확도", n_per)
            acc = [{**r, "선정": "정확도"} for r in acc]
            item = {"쟁점": issue, "결과": acc}
            if recent_years > 0:
                try:   # 최근 문서 검색만 실패하면 정확도 결과는 살리고 따로 알린다
                    y, m, d = (drf.today_date() - timedelta(days=recent_years * 365)).timetuple()[:3]
                    start = f"{y:04d}{m:02d}{d:02d}"
                    kw = _keywords(issue, 3) or issue
                    recent = _search(kw, kinds, tax, "최신", 2, start)
                    seen = {r.get("문서번호") or r.get("id") for r in acc}
                    rec = []
                    for r in recent:
                        key = r.get("문서번호") or r.get("id")
                        if key and key not in seen:
                            seen.add(key)
                            rec.append({**r, "선정": "최근"})
                            if len(rec) >= 2: break
                    acc += rec
                    if notes is not None and getattr(recent, "dropped", False):
                        notes.append(f"쟁점 {len(out) + 1} 최근 검색: {DROPPED_NOTE}")
                except Exception as e:
                    item["최근_오류"] = _msg(e)
                    if notes is not None and isinstance(e, net.CallBudgetExceeded):
                        notes.append(f"쟁점 {len(out) + 1} 최근 검색: {e}")
            out.append(item)
        except Exception as e:
            if notes is not None and isinstance(e, net.CallBudgetExceeded):
                notes.append(f"쟁점 {len(out) + 1} 검색: {e}")
            if first_failure is None:
                first_failure = e
            out.append({"쟁점": issue, "결과": [], "오류": _msg(e)})
    if raise_if_all_failed and first_failure is not None and all("오류" in item for item in out):
        raise first_failure
    return out


def _msg(e):
    """오류 문구 — 연결 실패·시간 예산 초과는 안내문 그대로, 그 밖은 '유형: 내용'."""
    if isinstance(e, net.INTERRUPTED): return str(e)
    return f"{exception_name(e)}: {str(e)}"


def _bigrams(t):
    t = re.sub(r"[^0-9A-Za-z가-힣]", "", t or "")
    return {t[i:i + 2] for i in range(len(t) - 1)}


def _pooled(query, kinds, tax, n, start, end, *, notes=None):
    """긴 쟁점 문장: 원문·핵심어 5·4·3·2개로 각각 정확도 검색해 후보를 모은 뒤, 제목·요지가 질문과 얼마나 겹치는지(글자 2-gram)로 다시 순위.
    국세청 정확도 순위가 오래된 유사 해석을 앞세우는 문제를 줄인다(사례집 96건 기준 Recall@10 90%→95%).

    검색어마다 _search를 호출하고 예외가 나면 다음 검색어로 넘어간다. 모든 검색어가 예외로 실패하면
    마지막 예외를 다시 던진다(서버 계층 search_tax_rulings가 이를 error 응답으로 바꾼다).
    일부만 실패하면 성공한 검색어 결과로 계속한다. 검색은 성공했지만 결과가 없으면 빈 목록을 반환한다."""
    pool = {}
    last_exc = None
    variants = list(dict.fromkeys(x for x in (query[:80], _keywords(query, 5), _keywords(query, 4), _keywords(query, 3), _keywords(query, 2)) if x))

    dated = {"by_registered": True} if start or end else {}

    def fetch(variant):
        return _search(variant, kinds, tax, "정확도", 30, start, end, **dated)

    first, = net.batch(fetch, variants[:1])
    failure = first[1]
    if isinstance(failure, (net.BudgetExceeded, net.CallBudgetExceeded)):
        raise failure
    if isinstance(failure, net.Unreachable):
        if failure.kind != "timeout" or len(variants) == 1:
            raise failure
        responses = [first, *net.batch(fetch, variants[-1:])]
        variants = [variants[0], variants[-1]]
    else:
        responses = [first, *net.batch(fetch, variants[1:])]
    successful = False
    for v, (rs, error) in zip(variants, responses):
        if error is not None:
            if isinstance(error, net.CallBudgetExceeded) and notes is None:
                raise error
            last_exc = error
            if notes is not None:
                notes.append(_mask_oc(f"{v}: {_msg(error)}"))
            continue
        successful = True
        for i, r in enumerate(rs):
            k = (r.get("검색 종류") or r.get("구분", ""), r["문서번호"] or r["id"])
            if k not in pool: pool[k] = (r, i, v == query[:80])
    if not successful and last_exc is not None:
        raise last_exc
    if notes is not None and any(getattr(rs, "dropped", False) for rs, _ in responses):
        notes.append(DROPPED_NOTE)
    qb = _bigrams(query)
    terms = _keywords(query, 6).split()

    def score(k):
        r, i, full = pool[k]; tb = _bigrams(r["제목"] + r["요지"])
        words = re.findall(r"[가-힣A-Za-z0-9]+", r["제목"] + " " + r["요지"])
        boundary = 0.04 * sum(term in words for term in terms)
        court_text = r.get("구분", "") + " " + r["제목"]
        court = 0.06 if "대법원" in court_text else 0.03 if "고등법원" in court_text else 0
        return len(qb & tb) / ((len(qb) * max(1, len(tb))) ** 0.5 or 1) + boundary + court + (0.05 if full else 0) + 0.02 / (1 + i)
    counts = {}
    out = []
    for key in sorted(pool, key=score, reverse=True):
        kind = key[0]
        if counts.get(kind, 0) < n:
            out.append(pool[key][0])
            counts[kind] = counts.get(kind, 0) + 1
    for r in out: r["검색 방식"] = "원문·핵심어 검색 후보를 질문과의 겹침으로 재정렬"
    return out


def _excerpt(text, limit):
    return text if len(text) <= limit else text[:max(0, limit - len("…[생략]"))] + "…[생략]"


def _search_collections(query, kinds, tax, sort, n, start="", end="", article=None, law=None, *, offset=1, by_registered=False):
    p = {"schVcb": re.sub(r"[A-Z]+", lambda m: m.group().lower(), query),   # 국세청 검색은 영문 대문자(NFT 등)를 0건 처리
          "startCount": offset, "collection": ",".join(KINDS[k] for k in kinds), "sortField": "DATE/DESC" if sort == "최신" else "SCORE/DESC",
         "searchType": "", "viewCount": str(max(1, min(int(n), 30))), "useSynonymYn": "Y", "mainIdCtl": [], "icldVcbCtl": [], "exclVcbCtl": [],
         "rltnStttCtl": [], "ntstTlawClCdList": [TAX_CODES[tax]] if tax else []}
    if start: p["bltnStrtDtm"] = start + "000000"
    if end: p["bltnEndDtm"] = end + "235959"
    if by_registered: p["schDtBase"] = "DCM_RGT_DTM"   # 없으면 국세청이 위 두 날짜를 조회에 쓰지 않는다
    if article and law:
        lid = law_id(law)
        if not lid: raise ClassifiedValueError(f"NTIS에 없는 법령명: {law}", "범위 밖")
        p["rltnStttCtl"] = [f"{lid}_{jo_code(article)}"]
    d = _act("ASEISA001MR01", p)
    return d["searchResultVO"]["collectionList"]


_NUMBER_DATE = re.compile(r"\s*\(\s*(\d{4})\s*[.-]\s*(\d{1,2})\s*[.-]\s*(\d{1,2})\.?\s*\)$")


def number_date(number):
    """문서번호에 원자료가 명시한 일자를 분리한다. 등록일은 별도 칸이다."""
    number = (number or "").strip()
    match = _NUMBER_DATE.search(number)
    if match:
        return number[:match.start()], _ymd(*match.groups())
    return number, ""


def _header_number_date(number, body):
    # 예규 표제부의 자기 문서번호에 붙은 날짜. 참고자료 속 다른 예규 인용은 제외한다.
    match = re.search(r"(?:^|\n)[ \t]*\[\s*문서번호\s*\]\s*([^\n\[]+)", body)
    if match:
        cited, day = number_date(match[1])
        if cited.strip() == number:
            return day
    return ""


def _ruling_index_date(number, index):
    """국세청 해석 문서번호 색인의 '번호 숫자일자 연월 연 월 일' 꼬리를 읽는다."""
    parts = _clean(index).split()
    if len(parts) < 6:
        return ""
    compact, day, ym, y, m, d = parts[-6:]
    if (compact == re.sub(r"[\s-]", "", number) and re.fullmatch(r"\d{8}", day)
            and day == y + m + d and ym == day[:6]):
        return _date(day)
    return ""


def _search_rows(collections, kinds, *, for_citation=False):
    out = []
    for i, c in enumerate(collections):
        collection = c.get("collectionName") or c.get("nameEn")
        category = next((k for k, code in KINDS.items() if collection == code), None)
        category = category or (kinds[i] if i < len(kinds) else c.get("nameKr", ""))
        for r in c.get("resultList") or []:
            did = r.get("DOC_ID") or ""
            gist = _clean(r.get("GIST_CNTN"))
            number = _clean(r.get("NTST_DCM_DSCM_CNTN", ""))
            registered = _date(r.get("NTST_DCM_RGT_DT", ""))
            basis = "등록일"
            if for_citation:
                number, signed = number_date(number)
                if signed:
                    basis = "문서번호 표기일"
                elif category == "해석":
                    signed = _header_number_date(number, _clean(r.get("FILE_CN")))
                    if signed:
                        basis = "문서번호 표기일"
                    else:
                        signed = _ruling_index_date(number, r.get("DOCU_NO_STR1"))
                        if signed:
                            basis = "문서번호 색인일"
            else:
                number = re.sub(r"\(\d{4}\.\s?\d{1,2}\.\s?\d{1,2}\.?\)$", "", number).strip()
                signed = ""
            out.append(overruled.mark({"검색 종류": category, "일자 기준": basis,
                        "구분": r.get("LBL1_TTL") or c.get("nameKr"), "문서번호": number, "제목": _clean(r.get("TTL")),
                        "요지": _excerpt(gist, 400), **({"잘림": True} if len(gist) > 400 else {}), "세목": r.get("NTST_TLAW_CL_NM", ""), "일자": signed or registered,
                        "id": did, "링크": f"{BASE}/qt/USEQTA002P.do?ntstDcmId={did}", "전체건수": c.get("totalCount")}))
    return out


DROPPED_NOTE = "국세청이 보낸 문서 중 등록일이 찾는 기간 밖이거나 비어 있는 것을 뺐습니다. 전체건수는 빼기 전 수일 수 있습니다."


class _Rows(list):
    """검색 결과 목록. dropped: 받은 줄에서 등록일 때문에 뺀 것이 있는지."""
    dropped = False


def _search(query, kinds=("해석", "판례"), tax=None, sort="최신", n=10, start="", end="", article=None, law=None, *, by_registered=False):
    """→ [{구분, 문서번호, 제목, 요지, 세목, 일자, id, 링크}]. sort: 최신 | 정확도. start/end: YYYYMMDD(등록일).
    article+law: 그 조문을 관련 법령으로 인용한 문서만.
    by_registered: 국세청에도 등록일로 거르게 한다. 이 값과 관계없이 start/end가 있으면 받은 줄을 양 끝을 포함해 거른다."""
    collections = _search_collections(query, kinds, tax, sort, n, start, end, article, law, by_registered=by_registered)
    rows = _search_rows(collections, kinds)
    out = _Rows(r for r in rows if in_period(r["일자"], start, end))
    out.dropped = len(out) < len(rows)
    if sort == "최신": out.sort(key=lambda x: x["일자"], reverse=True)   # 종류(해석·판례)를 섞어 등록일 내림차순
    return out


def _citation_collection(query, kind):
    """번호를 확인할 검색 종류의 전체 목록을 읽는다. 완전성을 확인할 수 없으면 실패한다."""
    rows = []
    seen = set()
    total = None
    page_size = 30
    for _ in range(5):
        collections = _search_collections(query, (kind,), None, "정확도", page_size, offset=len(rows) + 1)
        if len(collections) != 1:
            raise ClassifiedValueError("요청한 검색 종류의 결과를 특정할 수 없음", "조회 실패")
        collection = collections[0]
        if (collection.get("collectionName") or collection.get("nameEn")) != KINDS[kind]:
            raise ClassifiedValueError("요청한 검색 종류와 응답이 다름", "조회 실패")
        count = str(collection.get("totalCount"))
        if not count.isdecimal() or (total is not None and total != int(count)):
            raise ClassifiedValueError("검색 전체건수 누락 또는 변동", "조회 실패")
        total = int(count)
        page = _search_rows(collections, (kind,), for_citation=True)
        ids = {row["id"] for row in page}
        if (len(page) != min(page_size, total - len(rows)) or len(ids) != len(page)
                or "" in ids or ids & seen or any(not row["문서번호"] for row in page)):
            raise ClassifiedValueError("검색 결과 누락 또는 중복", "조회 실패")
        rows.extend(page)
        if len(rows) == total:
            return rows
        seen.update(ids)
    raise ClassifiedValueError("검색 결과가 조회 상한을 넘음", "범위 밖")


def citation_candidates(query):
    """같은 문서가 양쪽 검색 목록에 있으면 ID로 합치고, 어느 쪽이든 불완전하면 확인을 보류한다."""
    unique = {}
    for kind in KINDS:
        for row in _citation_collection(query, kind):
            previous = unique.get(row["id"])
            if previous and (row["문서번호"], row["일자"]) != (previous["문서번호"], previous["일자"]):
                raise ClassifiedValueError("같은 ID의 검색 결과가 서로 다름", "조회 실패")
            unique[row["id"]] = row
    return list(unique.values())


def document(doc_id, limit=20000):
    """문서 본문(질의회신: 사실관계·질의·회신 / 판례·결정: 주문·이유) + 관련 조문."""
    match = re.fullmatch(r"(prec|expc):([0-9]{1,12})", str(doc_id))
    if match:
        return _drf_document(match[1], match[2], limit)
    if not re.fullmatch(r"\d{12,20}", str(doc_id)): raise ClassifiedValueError("id는 숫자(검색 결과의 id)", "입력")
    d = _act("ASIQTB002PR01", {"dcmDVO": {"ntstDcmId": str(doc_id)}})
    v = d.get("dcmDVO") or {}
    # 질의·회신은 각각 독립된 칸이다. 한쪽이 다른 쪽 문장에 쓰였어도 둘 다 싣는다.
    fields = [_clean(v.get(k)) for k in ("ntstDcmCntn", "ntstDcmRplyCntn")]
    field_keys = {part: "".join(part.split()) for part in fields if part}
    # 편집기 사본에서만 공백·줄바꿈 차이를 무시한다. 같은 내용은 본래 칸의 서식을 따른다.
    editors = {}
    for item in d.get("dcmHwpEditorDVOList") or []:
        part = _clean(item.get("dcmFleByte"))
        key = "".join(part.split())
        if key and key not in field_keys.values():
            editors.setdefault(key, part)
    parts = [part for part, key in field_keys.items() if not any(key in editor for editor in editors)]
    all_keys = [*field_keys.values(), *editors]
    parts.extend(part for key, part in editors.items() if not any(key != other and key in other for other in all_keys))
    body = "\n".join(parts)
    rel = [x.get("ntstTextNm") for x in d.get("dcmRltnStttList") or [] if x.get("ntstTextNm")]
    return overruled.mark({"문서번호": v.get("ntstDcmDscmCntn", ""), "제목": _clean(v.get("ntstDcmTtl")), "요지": _clean(v.get("ntstDcmGistCntn")),
                           "등록일": _date(v.get("ntstDcmRgtDt", "")), "관련조문": rel, "본문": _excerpt(body, limit), **({"잘림": True} if len(body) > limit else {}),
                           "링크": f"{BASE}/qt/USEQTA002P.do?ntstDcmId={doc_id}"})


def _latest(action, key, lid, years):
    for y in years:
        L = _act(action, {"ntstBscId": lid, "rgtYr": str(y)}).get(key) or []
        if L: return y, L
    return None, []


@net.ttl_cache(maxsize=32, ttl=TTL)
def _rules(lid):
    years = [x["rgtYr"] for x in _act("ASISTD001MR03", {"ntstBscId": lid}).get("bscExrDVOList") or []]
    return _latest("ASISTD001MR02", "bscExrDVOList", lid, years)


def _guidance_scope(law, article, keyword):
    parent = re.sub(r"\s*(시행령|시행규칙)\s*$", "", law.strip())
    if parent == law:
        return law, article, {}
    return parent, "", {"요청 법령": law, "법령명 안내": f"{law}를 {parent} 기준으로 검색합니다. 하위법령 조 번호는 법률 조 번호와 다릅니다."
                                      + (" 입력 키워드로 검색했습니다." if keyword else " 키워드로 결과를 좁힐 수 있습니다.")}


def basic_rules(law, article="", keyword=""):
    """기본통칙(최신 고시본). article: 법 조문('제52조') — 그 조에 딸린 통칙. keyword: 제목·본문 검색."""
    law, article, note = _guidance_scope(law, article, keyword)
    lid = law_id(law)
    if not lid: raise ClassifiedValueError(f"NTIS에 없는 법령명: {law}", "범위 밖")
    year, L = _rules(lid)
    jo = jo_code(article) if article else None
    out = []
    for e in L:
        if e.get("lawClCd") != "5": continue   # 장·절 제목 제외
        t, c = e.get("ntstTextNm", ""), _clean(e.get("ntstTextCntn"))
        if jo and e.get("ntstTextUqno1") != jo: continue
        if not all(w in t + c for w in keyword.split()): continue
        out.append({"통칙": re.sub(r"\s+", " ", t).strip(), "본문": c})
    return {**note, "법령": law, "기준": f"{year}년 고시본" if year else "없음", "통칙": out,
            "링크": f"{BASE}/st/USESTD002M.do?ntstBscId={lid}"}


@net.ttl_cache(maxsize=32, ttl=TTL)
def _standards(lid):
    return _latest("ASISTE001MR02", "exeBaseDVOList", lid, range(drf.today_date().year + 1, 2014, -1))


def exec_standards(law, article="", keyword=""):
    """세법집행기준 항목 제목(최신 발간본). 번호 '52-88-1'의 앞 숫자가 법 조문. 본문은 NTIS 책자 뷰어(링크·쪽)에서."""
    law, article, note = _guidance_scope(law, article, keyword)
    m = {x["ntstNm"]: x["ntstBscId"] for x in _act("ASISTE001MR01", {}).get("exeBaseDVOList") or []}
    lid = m.get(law) or m.get({"소득세법": "종합소득세"}.get(law, ""))
    if not lid: return out_of_scope(f"집행기준 없는 법령: {law} — 가능: {sorted(m)}")
    year, L = _standards(lid)
    no = re.match(r"제?(\d+)조(?:의(\d+))?", article or "")
    pre = (f"{no.group(1)}의{no.group(2)}-" if no.group(2) else f"{no.group(1)}-") if no else ""
    out = [{"항목": re.sub(r"\s+", " ", e.get("ntstTextNm", "")).strip(), "쪽": e.get("srtOrdr")}
           for e in L if e.get("lawClCd") == "5" and (not pre or re.sub(r"\s+", "", e.get("ntstTextNm", "")).startswith(pre.replace(" ", "")))
           and all(w in e.get("ntstTextNm", "") for w in keyword.split())]
    return {**note, "법령": law, "기준": f"{year}년 발간본" if year else "없음", "항목": out,
            "링크": f"{BASE}/st/USESTE001M.do?ntstBscId={lid}&rgtYr={year}", "주의": "집행기준 본문은 책자(PDF)라 링크에서 해당 쪽 확인"}


# ── 조세조약 (96개국, 조문별 국문·영문) ──
@lru_cache(maxsize=1)
def treaties():
    return {x["txaAgrmNtnNm"]: {"id": x["txaAgrmBscId"], "발효일": _date(x.get("valdOcrnDt", ""))}
            for x in _act("ASISTC001MR01", {"txaAgrmClCd": "01"}).get("txaTraDVOList") or []}


_KDATE_LINE = re.compile(r"^\s*(\d{4})\s*년\s*(\d{1,2})\s*월\s*(\d{1,2})\s*일\s*(?:[^\n]*?)(서명|발효)\s*$")
_DOC_DATE = re.compile(r"(\d{4})\.\s*(\d{1,2})\.\s*(\d{1,2})")


def _ymd(y, m, d): return f"{int(y):04d}.{int(m):02d}.{int(d):02d}."


def treaty_meta(listed, rows):
    """현행 협정의 서명일·발효일과 부속 문서 구분(실사용 점검 #88·#108).

    국세청 조약 목록의 발효일(valdOcrnDt)은 최초 협정 기준이라, 신협정으로 바뀐 조약(일본 1999·싱가포르 2019 등)은
    조문 본문과 날짜가 어긋났다. 조약 '전문' 머리의 'YYYY년 M월 D일 … 발효' 줄을 현행 협정의 발효일로 쓴다.
    반환: (메타 dict, 종전 협정 문서 이름 set)
    """
    pre = next((r for r in rows if (r.get("txaAgrmTextNm") or "").strip() == "전문"), None)
    text = re.sub(r"<[^>]+>", "", (pre or {}).get("txaAgrmTextCntn") or "")
    cur = sign = None
    for ln in text.split("\n")[:12]:
        m = _KDATE_LINE.match(ln)
        if m and m.group(4) == "발효" and not cur: cur = _ymd(*m.group(1, 2, 3))
        if m and m.group(4) == "서명" and not sign: sign = _ymd(*m.group(1, 2, 3))
    meta = {"발효일": cur or listed}
    if sign: meta["서명일"] = sign
    if cur and cur != listed: meta["최초 협정 발효일"] = listed
    if not cur:
        meta["발효일 주의"] = "국세청 조약 목록의 발효일 — 개정 협정·의정서가 있으면 조약 전문·의정서에서 현행 문서의 발효일 확인"
    key = lambda s: tuple(int(x) for x in s.strip(".").split("."))
    related, old = [], []
    for r in rows:
        nm = (r.get("txaAgrmTextNm") or "").strip()
        if "의정서" not in (r.get("txaAgrmTextUqnm") or "") or nm in ("전문", "의정서", ""): continue
        d = _DOC_DATE.search(nm)
        superseded = nm.startswith("최초협정") or bool(cur and d and key(_ymd(*d.groups())) < key(cur))
        (old if superseded else related).append(nm)
    if related: meta["관련 문서"] = related
    if old: meta["종전 협정 문서"] = old   # 현행 협정 발효 전 문서 — 현행 조문을 고친 것이 아님
    return meta, set(old)


_KR_SIDE = re.compile(r"(?:대한민국|한국)\s*(?:의\s*경우|에\s*있어서는|에\s*대하여는|에서는|에\s*관하여는)")


def local_tax_coverage(rows):
    """대상조세 조문(보통 제2조)의 한국 측 조세에 지방소득세(주민세)가 있는지. 법인세법 제98조의7① 각 호 판단용(실사용 점검 #108)."""
    art = next((r for r in rows if "의정서" not in (r.get("txaAgrmTextUqnm") or "")
                and "대상조세" in re.sub(r"\s+", "", r.get("txaAgrmTextNm") or "")), None)
    text = re.sub(r"<[^>]+>", "", (art or {}).get("txaAgrmTextCntn") or "")
    m = _KR_SIDE.search(text)
    if not m:
        return {"대상조세 포함": None,
                "안내": "대상조세 조문에서 한국 측 조세 목록을 찾지 못함 — tax_treaty(country, keyword='대상조세')로 확인. "
                        "지방소득세(주민세)가 있으면 제한세율은 지방소득세 포함 상한(법인세법 제98조의7①2호), 없으면 지방소득세는 따로(같은 항 1호)"}
    rest = text[m.start():]
    end = re.search(r"[\"“”]\s*한국의\s*조세\s*[\"“”][^\n]*", rest)
    seg = rest[:end.end()] if end else rest[:400]
    seg = re.split(r"\n\s*(?:나\.|나\)|\(b\)|\(나\))", seg)[0]
    seg = re.sub(r"\s+", " ", seg).strip()
    no = (art.get("txaAgrmTextUqnm") or "").strip()
    if re.search(r"주민세|지방소득세", seg):
        return {"대상조세 포함": True, "근거": f"{no} {seg}".strip(),
                "안내": "대상조세에 한국 지방소득세(주민세)가 포함된 조약 — 제한세율은 원천징수 법인세(소득세)와 지방소득세를 합한 상한. "
                        "외국법인의 이자·배당·사용료는 제한세율과 '국내 세율에 지방소득세(법인세의 100분의 10)를 반영한 세율' 중 낮은 세율(법인세법 제98조의7①2호) — "
                        "예: 제한세율 10%면 법인세 10/11, 지방소득세 1/11로 나눠 합계 10%"}
    return {"대상조세 포함": False, "근거": f"{no} {seg}".strip(),
            "안내": "대상조세의 한국 측 조세에 지방소득세(주민세)가 없음 — 제한세율은 법인세(소득세)분이고, 지방소득세(원천징수세액의 100분의 10)는 따로(법인세법 제98조의7①1호)"}


TREATY_SYNONYMS = {
    "근로": ["근로", "급여", "종속적 인적용역", "고용", "dependent personal services", "employment"],
    "급여": ["근로", "급여", "종속적 인적용역", "고용", "dependent personal services", "employment"],
    "종속적 인적용역": ["종속적 인적용역", "근로", "급여", "고용", "dependent personal services", "employment"],
    "고용": ["근로", "급여", "종속적 인적용역", "고용", "dependent personal services", "employment"],
    "이사": ["이사", "이사회", "directors", "board"],
    "이사회": ["이사", "이사회", "directors", "board"],
    "directors": ["이사", "이사회", "directors", "board"],
    "인적용역": ["인적용역", "독립적 인적용역", "personal services", "independent personal services"],
    "독립적 인적용역": ["인적용역", "독립적 인적용역", "personal services", "independent personal services"],
    "고정사업장": ["고정사업장", "PE", "permanent establishment"],
    "PE": ["고정사업장", "PE", "permanent establishment"],
    "permanent establishment": ["고정사업장", "PE", "permanent establishment"],
}


def treaty(country, article="", keyword="", english=False):
    """country: 국가명(예: '미국', '중국'). article: '제10조'·'의정서' 등. keyword: 조문 제목·본문 검색."""
    t = treaties()
    name = country if country in t else next((n for n in t if country and (country in n or n in country)), None)
    if not name: return out_of_scope(f"조약 체결국에서 '{country}'를 찾지 못함", 체결국=sorted(t))
    rows = _act("ASISTC002MR01", {"txaAgrmBscId": t[name]["id"]}).get("txaTraDVOList") or []

    # keyword 동의어 확장
    search_terms = [keyword]
    if keyword and keyword in TREATY_SYNONYMS:
        search_terms = TREATY_SYNONYMS[keyword]

    out = []
    for r in rows:
        no, title = (r.get("txaAgrmTextUqnm") or "").strip(), (r.get("txaAgrmTextNm") or "").strip()
        body = (r.get("txaAgrmTextEnglCntn") if english else r.get("txaAgrmTextCntn")) or ""
        en_title = r.get("txaAgrmTextEnglNm") or ""
        if article and article.replace(" ", "") not in no.replace(" ", ""): continue
        if keyword:
            haystack = f"{title} {body} {en_title}"
            if not any(term and term in haystack for term in search_terms): continue
        out.append({"조": no, "제목": title, "영문 제목": en_title, "본문": body.strip()[:6000]})
    if keyword:   # 제목에 검색어가 있는 조문을 먼저 — '배당'이 본문에만 나오는 제5조가 제목이 '배당'인 조보다 앞서던 문제
        out.sort(key=lambda x: 0 if any(term and (term in x["제목"] or term in x["영문 제목"]) for term in search_terms) else 1)

    if not out and keyword and keyword in TREATY_SYNONYMS:
        # 동의어 확장으로도 결과가 없으면 안내 제공
        if keyword in ("이사", "이사회", "directors"):
            # 같은 조약에서 근로소득/인적용역 조문의 실제 조 번호를 찾아 안내
            labor_rows = [r for r in rows
                          if any(term in (r.get("txaAgrmTextNm") or "")
                                 for term in TREATY_SYNONYMS["근로"])
                          and "의정서" not in (r.get("txaAgrmTextUqnm") or "")]
            if labor_rows:
                labor_no = labor_rows[0].get("txaAgrmTextUqnm", "").strip()
                labor_title = labor_rows[0].get("txaAgrmTextNm", "").strip()
                안내 = f"이사 보수 조문 없음 → 근로소득 조항({labor_no} {labor_title}) 검토 권장"
            else:
                안내 = "이사 보수 조문 없음 → 근로소득 조항 검토 권장"
            return {"국가": name, **treaty_meta(t[name]["발효일"], rows)[0], "조문": [],
                    "안내": 안내,
                    "링크": f"{BASE}/st/USESTC002M.do?txaAgrmBscId={t[name]['id']}"}

    return {"국가": name, **treaty_meta(t[name]["발효일"], rows)[0], "조문": out,
            "링크": f"{BASE}/st/USESTC002M.do?txaAgrmBscId={t[name]['id']}"}


# ── 국세청 발간책자 본문 검색 (이전가격 안내·APA 보고서·세무 가이드북 등) ──
def publications(query, n=8):
    p = {"schVcb": query, "startCount": 1, "collection": "formerLibrary", "sortField": "SCORE/DESC", "searchType": "",
         "viewCount": str(max(1, min(int(n), 20))), "useSynonymYn": "Y", "mainIdCtl": [], "icldVcbCtl": [], "exclVcbCtl": [],
         "rltnStttCtl": [], "ntstTlawClCdList": []}
    d = _act("ASEISA001MR01", p)
    out = []
    for c in d["searchResultVO"]["collectionList"]:
        for r in c.get("resultList") or []:
            out.append({"책자": r.get("NTST_PLCN_BK_TTL", ""), "발간일": _date(r.get("PLCN_DT", "")), "분야": r.get("LBL2_TTL", ""),
                        "담당": r.get("NTST_JRSD_DNO_NM", ""), "발췌": _clean(r.get("FILE_CN", ""))[:400],
                        "링크": f"{BASE}/el/USEELA001M.do"})
    return out


# ── 조약별 원천징수 제한세율(배당·이자·사용료) — 원문에서 세율·요건을 뽑고 근거 문장을 함께 ──
INCOME = {"배당": "DIVIDEND", "이자": "INTEREST", "사용료": "ROYALT"}
_PCT = re.compile(r"(\d+(?:\.\d+)?)\s*(?:per\s*cent|percent|%)", re.I)


_PARA = re.compile(r"(?m)^[ \t]*(?:\((\d+)\)|(\d+)\.)[ \t]+")
_BASIS_MAX = 600


def _paragraphs(txt):
    """조문 본문을 항 단위로 나눔 — 줄 머리의 '(1)'·'1.' 표시 기준. 표시가 없으면 전체를 한 항으로. → [(항 번호 '1'…, 본문)]"""
    txt = re.sub(r"<[^>]+>", "", txt or "")
    ms = list(_PARA.finditer(txt))
    if not ms: return [("", txt.strip())] if txt.strip() else []
    return [(m.group(1) or m.group(2), txt[m.end():(ms[i + 1].start() if i + 1 < len(ms) else len(txt))].strip()) for i, m in enumerate(ms)]


def _ko_map(en_txt, ko_txt):
    """국문 본문의 항 번호 → 본문. 영문과 항 번호 순서가 똑같을 때만 돌려준다(국문 쪽 목 번호가 항으로 잘못 나뉘면 다른 문장이 붙으므로)."""
    en, ko = _paragraphs(en_txt), _paragraphs(ko_txt)
    if not ko or [a for a, _ in en] != [a for a, _ in ko]: return {}
    return {a: b for a, b in ko if a}


def _flat(s, n=_BASIS_MAX):
    s = re.sub(r"\s+", " ", s or "").strip(" ;")
    return s if len(s) <= n else s[:n].rstrip() + "…"


def _rate_items(txt, ko_txt=""):
    """세율(총액의 %)과 지분 요건(자본·의결권의 %)을 문맥으로 구분.
    근거는 그 세율이 적힌 항 안의 문장만 — 항 안에 (a)·(b) 목이 있으면 그 목까지. 다른 항의 문장을 이어 붙이지 않는다
    (한미조약 제14조에서 15%와 10%가 같은 문장으로 잘려 나오던 문제). 국문 본문에 같은 번호의 항이 있으면 '근거(국문)'으로 붙인다."""
    rates, thresholds = [], []
    ko = _ko_map(txt, ko_txt)
    for label, ptxt in _paragraphs(txt):
        marks = [m.start() for m in re.finditer(r"\(\s*[a-z]\s*\)|(?<=\s)[a-z]\)\s|;", ptxt)] + [len(ptxt)]
        for m in _PCT.finditer(ptxt):
            st = max([x for x in marks if x <= m.start()] or [0]); en = min([x for x in marks if x > m.end()] or [len(ptxt)])
            clause = _flat(ptxt[st:en])
            right = ptxt[m.end():m.end() + 60].lower()
            v = float(m.group(1))
            extra = {"항": f"({label})"} if label else {}
            if label and ko.get(label): extra["근거(국문)"] = _flat(ko[label])
            if re.match(r"\s*of the (?:voting|capital|shares|stock|issued|outstanding)", right) or re.search(r"(?:owns|holds|holding)\D{0,40}$", ptxt[max(0, m.start() - 60):m.start()].lower()):
                thresholds.append({"지분요건(%)": v, "근거": clause})
            elif "gross amount" in clause.lower() or "shall not exceed" in clause.lower():
                rates.append({"세율(%)": v, **extra, "근거": clause})
            else:
                thresholds.append({"기타(%)": v, "근거": clause})
    return rates, thresholds


_COND_SAME = (
    ("고정사업장 실질 관련 — 제한세율 대신 사업소득 과세", re.compile(r"shall not apply.{0,600}permanent establishment.{0,400}effectively connected", re.I | re.S)),
    ("특수관계 — 정상 대가 초과분은 제한세율 밖", re.compile(r"special relationship|related person", re.I)),
    ("원천 규칙", re.compile(r"deemed to arise|treated as income from sources", re.I)),
)
_SOURCE_TITLE = re.compile(r"SOURCE", re.I)
_BENEFIT_TITLE = re.compile(r"INVESTMENT OR HOLDING|LIMITATION ON BENEFITS|LIMITATION OF BENEFITS|LIMITATION OF RELIEF|ENTITLEMENT TO BENEFITS", re.I)


def _conditions(rows, art, en):
    """제한세율 조문의 적용 요건 — 같은 조의 고정사업장·특수관계·원천 항, 따로 있는 '소득의 원천' 조와 혜택 배제 조.
    문언을 그대로 옮길 뿐 해당 여부는 판단하지 않는다. → [{구분, 조항, 근거(영문), 근거(국문)?}]"""
    out = []

    def add(kind, row, label, text, ko):
        e = {"구분": kind, "조항": f"{(row.get('txaAgrmTextUqnm') or '').strip()}{f'({label})' if label else ''}", "근거": _flat(text)}
        if ko: e["근거(국문)"] = _flat(ko)
        out.append(e)

    ko = _ko_map(art.get("txaAgrmTextEnglCntn") or "", art.get("txaAgrmTextCntn") or "")
    for label, ptxt in _paragraphs(art.get("txaAgrmTextEnglCntn") or ""):
        if _PCT.search(ptxt) and re.search(r"gross amount|shall not exceed", ptxt, re.I): continue   # 세율 항은 '세율'에 있음
        for kind, pat in _COND_SAME:
            if pat.search(ptxt): add(kind, art, label, ptxt, ko.get(label) if label else ""); break
    for r in rows:
        if r is art or "의정서" in (r.get("txaAgrmTextUqnm") or ""): continue
        title = r.get("txaAgrmTextEnglNm") or ""
        rko = _ko_map(r.get("txaAgrmTextEnglCntn") or "", r.get("txaAgrmTextCntn") or "")
        if _SOURCE_TITLE.search(title):
            for label, ptxt in _paragraphs(r.get("txaAgrmTextEnglCntn") or ""):
                if re.match(en, ptxt, re.I): add("원천 규칙", r, label, ptxt, rko.get(label) if label else "")
        elif _BENEFIT_TITLE.search(title):
            body = re.sub(r"<[^>]+>", "", r.get("txaAgrmTextEnglCntn") or "")
            if body.strip(): add("혜택 배제(조약 혜택 제한)", r, "", body, re.sub(r"<[^>]+>", "", r.get("txaAgrmTextCntn") or ""))
    return out


_LOCAL_BASIS = " 지방소득세를 징수하는 근거는 지방세법 제103조의52제1항(외국법인 국내원천소득에 대한 법인세 원천징수액의 100분의 10을 법인지방소득세로 특별징수)."
ROYALTY_NEXT = ("사용료는 royalty_withholding_guide(payment_date, recipient_country, licensed, …)로 소득 구분·국내원천·제한세율 적용 요건·절차를 요소별로 확인 "
                "— 어느 세율이 적용되는지는 지급 대상(특허·노하우·상표·저작권·소프트웨어)과 신청서 수령 여부에 따라 달라짐")
INTEREST_NEXT = ("이자는 interest_withholding_guide(payment_date, recipient_country, payment_kind, …)로 국내원천·제한세율 적용 요건(신청서 지급 전 수령·3년)·지방소득세·지급 시점·순액 약정을 요소별로 확인")


def withholding_rates(country, income=None):
    t = treaties()
    name = country if country in t else next((n for n in t if country and (country in n or n in country)), None)
    if not name: return out_of_scope(f"조약 체결국에서 '{country}'를 찾지 못함", 체결국=sorted(t))
    rows = _act("ASISTC002MR01", {"txaAgrmBscId": t[name]["id"]}).get("txaTraDVOList") or []
    meta, superseded = treaty_meta(t[name]["발효일"], rows)
    # 종전 협정 원문(최초협정 등)은 같은 소득 조문을 언급해도 현행 조문을 고친 문서가 아니다(실사용 점검 #108)
    prot = [r for r in rows if "의정서" in (r.get("txaAgrmTextUqnm") or "") and r.get("txaAgrmTextNm") not in ("전문",)
            and (r.get("txaAgrmTextNm") or "").strip() not in superseded]
    out = []
    for ko, en in INCOME.items():
        if income and income != ko: continue
        art = next((r for r in rows if en in (r.get("txaAgrmTextEnglNm") or "").upper() and "의정서" not in (r.get("txaAgrmTextUqnm") or "")), None)
        if not art: out.append({"소득": ko, "조문": None, "세율": [], "주의": "조약에 별도 조문 없음 — 국내법 세율 적용 여부 확인"}); continue
        rates, others = _rate_items(art.get("txaAgrmTextEnglCntn") or "", art.get("txaAgrmTextCntn") or "")
        no = art.get("txaAgrmTextUqnm")
        touched = [f"{p.get('txaAgrmTextNm')}" for p in prot
                   if re.search(rf"(?:Article|제)\s*{re.sub(r'[^0-9]', '', no or '')}(?!\d)|{en.title()}", (p.get("txaAgrmTextEnglCntn") or "") + (p.get("txaAgrmTextCntn") or ""))]
        item = {"소득": ko, "조문": no, "제목": art.get("txaAgrmTextNm"), "세율": rates, "요건·기타": others[:6] + _conditions(rows, art, en),
                "개정 문서 언급": touched, "주의": "개정 의정서·교환각서가 이 조문을 바꿨을 수 있음 — 언급된 문서 확인" if touched else ""}
        if len({x["세율(%)"] for x in rates}) > 1:
            item["세율 안내"] = "세율이 둘 이상 — 각 세율의 '근거' 문장이 정한 대상(권리·수취인 요건)에 따라 갈림. 항 전체는 tax_treaty(country, article)로 확인"
        if ko == "사용료": item["다음 단계"] = ROYALTY_NEXT
        if ko == "이자": item["다음 단계"] = INTEREST_NEXT
        out.append(item)
    local = local_tax_coverage(rows)
    local["안내"] = local.get("안내", "") + _LOCAL_BASIS
    return {"국가": name, **meta, "제한세율": out, "지방소득세": local,
            "주의": "조약 원문에서 자동 추출 — 적용 전 원문·개정 의정서·교환각서 확인. 지방소득세를 제한세율 안에 넣을지는 '지방소득세' 항목 참고",
            "링크": f"{BASE}/st/USESTC002M.do?txaAgrmBscId={t[name]['id']}"}


# ── 별표·서식 (세율표·기준금액표·신고서 서식 등) ──
def forms(query, kind=None, n=10):
    out = _forms(query, kind, n)
    if not out:
        for k in (3, 2):
            q2 = _keywords(query, k)
            if q2 and q2 != query and (out := _forms(q2, kind, n)): break
    return out


def _forms(query, kind=None, n=10):
    p = {"schVcb": query, "startCount": 1, "collection": "appendForm", "sortField": "SCORE/DESC", "searchType": "",
         "viewCount": str(max(1, min(int(n) * 2, 40))), "useSynonymYn": "Y", "mainIdCtl": [], "icldVcbCtl": [], "exclVcbCtl": [],
         "rltnStttCtl": [], "ntstTlawClCdList": []}
    d = _act("ASEISA001MR01", p)
    out, seen = [], set()
    for c in d["searchResultVO"]["collectionList"]:
        for r in c.get("resultList") or []:
            name = _clean(r.get("FRML_NM", "")); typ = "별표" if "별표" in name or "별표" in (r.get("LBL1_NM") or "") else "서식"
            if kind and kind != typ: continue
            k = (name, r.get("BSC_ID"))
            if k in seen: continue   # 같은 서식의 여러 시행본 중 최신만
            seen.add(k)
            out.append({"구분": typ, "이름": name, "법령": r.get("NM", ""), "세법": r.get("LBL2_TTL", ""), "시행일": _date(r.get("ENFR_DT", "")),
                        "내용": _clean(r.get("FILE_CN", ""))[:600], "링크": f"{BASE}/af/USEAFE001M.do"})
            if len(out) >= n: break
    return out
