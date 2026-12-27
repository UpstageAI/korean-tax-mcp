"""조세심판원 재결례 조회 — 법제처 특별행정심판재결례(target=ttSpecialDecc).

재결청 조세심판원, 국세·지방세 모두. 지방세 불복은 행정심판법 적용 배제
(지방세기본법 제98조제1항)·심판청구 필요적 전치(제3항)라 결정례는 조세심판원에 있고
국세법령정보시스템에는 거의 없다. law._get 재사용 → 재시도·예산·캐시 규칙 그대로.
"""
import os
import re
import tempfile
import time
import urllib.parse

from .errors import ClassifiedValueError
from . import law, lawsource, ntis

_LAW_LINK = "https://www.law.go.kr/LSW/specialDeccInfoP.do?spDeccSeq={seq}"

_LOCAL_TAX_CODE_RE = re.compile(r"지")
# 사건번호 형태: '2023서9158', '조심2023서9158', '조심 2023서9158', '조심-2023-서-9158', '국심2006서1465'
_CASE_NO_RE = re.compile(r"^\s*(?:(조심|국심)\s*-?\s*)?((?:19|20)\d{2})\s*-?\s*([가-힣]{1,2})\s*-?\s*(\d{1,5})\s*호?\s*$")
# 일련번호 → 청구번호. 상세 응답(lawService)은 청구번호·사건번호 칸이 비어 오므로 검색 결과에서 기억해 둔다(2026-11-16 확인)
_BILL: dict[str, str] = {}


def _reset_bills():
    global _BILL
    _BILL = {}


lawsource.on_change(_reset_bills)


def case_number(query: str):
    """사건번호 형태면 (접두어, '2023서9158'), 아니면 None."""
    m = _CASE_NO_RE.match(query or "")
    if not m:
        return None
    return (m.group(1) or "", f"{m.group(2)}{m.group(3)}{m.group(4)}")


def _rows(d: dict) -> list[dict]:
    """lawSearch 응답의 decc 목록. 결과가 1건이면 법제처가 목록 대신 객체 하나를 보낸다."""
    decc = d.get("Decc", {}) if isinstance(d, dict) else {}
    rows = decc.get("decc", []) if isinstance(decc, dict) else []
    if isinstance(rows, dict):
        rows = [rows]
    return [r for r in rows if isinstance(r, dict)] if isinstance(rows, list) else []


def _fmt_date(s: str) -> str:
    """'2026.08.19' → '2026.08.19.' (검색 응답 형식). 이미 '.'이 끝에 있으면 그대로."""
    s = s.strip()
    return s if s.endswith(".") else s + "."


def _bill_cache_path(seq):
    # 교체한 조회원이나 시계의 번호가 기본 조회원의 저장 파일과 섞이지 않게 한다.
    return ntis.CACHE / "tribunal-bill" / seq if lawsource.using_defaults() else None


def _remember_bill(seq, bill):
    bills = _BILL
    if not re.fullmatch(r"[0-9]{1,12}", seq) or bills.get(seq) == bill:
        return
    path = _bill_cache_path(seq)
    # 조회원 교체와 저장 판정이 겹치면 두 곳 모두 건너뛴다. 이후의 교체는 새 사전을 쓴다.
    if bills is not _BILL:
        return
    if len(bills) >= 5000:
        bills.clear()
    bills[seq] = bill
    if path is None:
        return
    tmp = None
    try:
        path.parent.mkdir(parents=True, exist_ok=True)
        with tempfile.NamedTemporaryFile(dir=path.parent, delete=False, mode="w", encoding="utf-8") as handle:
            tmp = handle.name
            handle.write(bill)
        os.replace(tmp, path)
    except OSError:
        pass
    finally:
        if tmp is not None:
            try:
                os.unlink(tmp)
            except OSError:
                pass


def parse_search(d: dict, local_only: bool = False) -> list[dict]:
    """ttSpecialDecc lawSearch 응답을 항목 목록으로 파싱.

    반환 항목: {"구분","문서번호","제목","일자","id","링크","지방세"}
    - 지방세: 청구번호에 '지'가 들어가면 True (조심 20xx지xxxx).
    - local_only=True면 지방세 True인 항목만.
    """
    out: list[dict] = []
    for row in _rows(d):
        seq = (row.get("특별행정심판재결례일련번호") or "").strip()
        if not seq:
            continue
        bill = (row.get("청구번호") or "").strip()
        if case_number(bill):
            _remember_bill(seq, bill)
        local = bool(_LOCAL_TAX_CODE_RE.search(bill))
        if local_only and not local:
            continue
        out.append({
            "구분": "조세심판",
            "문서번호": bill,
            "제목": (row.get("사건명") or "").strip(),
            "일자": _fmt_date((row.get("의결일자") or "").strip()),
            "id": "tt:" + seq,
            "링크": _LAW_LINK.format(seq=seq),
            "지방세": local,
        })
    return out


def parse_detail(d: dict) -> dict:
    """ttSpecialDecc lawService 상세 응답을 parsed dict로.

    반환: {"구분","문서번호","제목","일자","세목","주문","요지","본문","관련법령","참조결정","id","링크"}
    - 문서번호: 상세 응답의 청구번호(대개 빈 값 — detail()이 검색 결과로 채운다)
    - 일자: 'SpecialDeccService'.'의결일자'('20260819') → '2026.08.19.'
    - 관련법령: ','로 나눠 strip. 참조결정: '/'로 나눠 strip, 빈 것 제외.
    """
    svc = d.get("SpecialDeccService", {})
    seq = (svc.get("특별행정심판재결례일련번호") or "").strip()
    raw_date = (svc.get("의결일자") or "").strip()
    y, m, dd = raw_date[:4], raw_date[4:6], raw_date[6:8]
    date_str = f"{y}.{m}.{dd}."

    rel_raw = (svc.get("관련법령") or "").strip()
    related = [x.strip() for x in rel_raw.split(",") if x.strip()] if rel_raw else []

    ref_raw = (svc.get("참조결정") or "").strip()
    refs = [x.strip() for x in ref_raw.split("/") if x.strip()] if ref_raw else []

    return {
        "구분": "조세심판",
        "문서번호": (svc.get("청구번호") or "").strip(),
        "제목": (svc.get("사건명") or "").strip(),
        "일자": date_str,
        "세목": (svc.get("세목") or "").strip(),
        "주문": (svc.get("주문") or "").strip(),
        "요지": (svc.get("재결요지") or "").strip(),
        "본문": (svc.get("이유") or "").strip(),
        "관련법령": related,
        "참조결정": refs,
        "id": "tt:" + seq,
        "링크": _LAW_LINK.format(seq=seq),
    }


def _search_raw(query: str, n: int, sort: str, page: int = 1) -> dict:
    q = urllib.parse.quote(query)
    if sort == "정확도":
        qstr = f"target=ttSpecialDecc&display={n}&page={page}&query={q}"
    else:
        qstr = f"target=ttSpecialDecc&display={n}&page={page}&sort=ddes&query={q}"
    return law._get("lawSearch.do", qstr)


def search(query: str, n: int = 10, sort: str = "정확도", local_only: bool = False, *, check_complete=False) -> dict:
    """조세심판원 재결례 검색. 반환 {"결과": [...], "전체건수": int, "검색 방식": "사건번호"|"키워드"}.

    사건번호('2023서9158', '조심2023서9158')를 넣으면 접두어를 떼고 번호로 찾고, 청구번호가 그 번호와 같은 것만 남긴다
    (같은 번호가 없으면 받은 결과 그대로)."""
    cn = case_number(query)
    d = _search_raw(cn[1] if cn else query, n, sort)
    decc = d.get("Decc", {}) if isinstance(d, dict) else {}
    total = int((decc.get("totalCnt") if isinstance(decc, dict) else 0) or 0)
    items = parse_search(d, local_only=local_only)
    raw_total = total
    complete = (check_complete and decc.get("totalCnt") is not None and raw_total == len(items) <= n
                and len({row["id"] for row in items}) == len(items) and all(row["문서번호"] for row in items))
    if local_only and not cn:
        for page in range(2, 4):
            if len(items) >= n or (page - 1) * n >= raw_total:
                break
            try:
                batch = _search_raw(query, n, sort, page)
            except law.net.REQUEST_ERRORS:
                return {"결과": items[:n], "전체건수": total, "원본전체건수": raw_total,
                        "필터후건수": len(items), "검색 방식": "키워드", "부분 결과": "추가 페이지 조회 실패"}
            seen = {row["id"] for row in items}
            items.extend(row for row in parse_search(batch, local_only=True) if row["id"] not in seen)
    mode = "키워드"
    flags = {}
    if cn:
        exact = []
        for row in items:
            candidate = case_number(row["문서번호"])
            if candidate and candidate[1] == cn[1] and (not cn[0] or candidate[0] == cn[0]):
                exact.append(row)
        if exact:
            items, total = exact, len(exact)
        mode = "사건번호" if exact else "사건번호(유사 후보)"
        flags["정확일치"] = bool(exact)
        if check_complete:
            flags["목록 완전"] = complete
    return {"결과": items[:n], "전체건수": total, "원본전체건수": raw_total,
            "필터후건수": len(items), "검색 방식": mode, **flags}


def detail(id: str) -> dict:
    """조세심판원 재결례 상세. id='tt:2098157' 또는 '2098157'."""
    seq = id
    if id.startswith("tt:"):
        seq = id[3:]
    if not re.fullmatch(r"[0-9]{1,12}", seq):
        raise ClassifiedValueError("재결례 ID는 1~12자리 숫자여야 합니다", "입력")
    d = law._get("lawService.do", urllib.parse.urlencode({"target": "ttSpecialDecc", "ID": seq}))
    out = parse_detail(d)
    if not out["문서번호"]:
        out["문서번호"] = _number_for(seq, out["제목"])
        if not out["문서번호"]:
            out["문서번호 확인"] = "법제처 상세 응답에 청구번호가 없고 사건명 검색으로도 찾지 못함 — 링크의 결정문 첫머리에서 확인"
    return out


def _read_bill(seq: str) -> str:
    path = _bill_cache_path(seq)
    if path is None:
        return ""
    try:
        if time.time() - path.stat().st_mtime < ntis.TTL:
            bill = path.read_text(encoding="utf-8")
            if case_number(bill):
                return bill
    except (OSError, UnicodeError):
        pass
    return ""


def _number_for(seq: str, title: str) -> str:
    """메모리에 청구번호가 없으면 사건명 앞 40자, 20자로 일련번호를 확인한다."""
    bill = _BILL.get(seq)
    if bill:
        return bill
    t = " ".join((title or "").split())
    if not t:
        return _read_bill(seq)
    tried = set()
    for k in (40, 20):
        q = t[:k]
        if not q or q in tried:          # 제목이 20자 이하면 두 번 찾지 않음, 21~40자면 20자로도 다시 찾음
            continue
        tried.add(q)
        try:
            rows = parse_search(_search_raw(q, 30, "정확도"))
        except law.net.REQUEST_ERRORS:
            bill = _read_bill(seq)
            if bill:
                return bill
            raise
        for row in rows:
            if row["id"] == f"tt:{seq}" and row["문서번호"]:
                return row["문서번호"]
    return ""
