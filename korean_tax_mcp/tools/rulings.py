"""판례·해석례·통칙·집행기준 도구."""

import re
from datetime import datetime
from typing import Annotated, Literal

from pydantic import Field

from ..errors import err as _err, exception_error, input_error
from .. import _mask_oc, casebook, law, localtax, net, ntis, outcome, solar, tribunal
from ..law_text import _kw_split
from ..server_runtime import ART, Kind, LAW, TAXES, Tax, bilingual


def _solar(prompt):
    return solar.chat_json(prompt)


def _day(value):
    """'2023-12-31'·'2023.12.31.'·'20231231' → '20231231'. 빈 값은 '', 여덟 자리가 아니거나 없는 날짜는 None.
    구분 기호는 연 4자리·월 2자리·일 2자리 사이와 끝에만 받는다('2023-1-231'을 12월 31일로 읽지 않게)."""
    if not value.strip():
        return ""
    match = re.fullmatch(r"([0-9]{4})[\s./년-]*([0-9]{2})[\s./월-]*([0-9]{2})[\s./일-]*", value.strip())
    if not match:
        return None
    digits = "".join(match.groups())
    try:
        datetime.strptime(digits, "%Y%m%d")
    except ValueError:
        return None
    return digits


@bilingual
def search_tax_rulings(
    query: Annotated[str, Field(description="쟁점 키워드. 예: '업무무관 가지급금 인정이자', '폐업자 세금계산서 매입세액'")],
    tax: Annotated[Tax | None, Field(description="세목 필터. 생략하면 전체")] = None,
    kinds: Annotated[list[Kind] | None, Field(description="해석=질의회신·과세기준자문·사전답변, 판례=법원·조세심판·이의·심사. 생략하면 둘 다")] = None,
    sort: Annotated[Literal["최신", "정확도"], Field(description="정확도=검색 점수순(기본), 최신=등록일 내림차순")] = "정확도",
    since: Annotated[str, Field(description="등록일 시작 YYYYMMDD (선택)")] = "",
    until: Annotated[str, Field(description="등록일 끝 YYYYMMDD (선택)")] = "",
    n: Annotated[int, Field(description="종류별 최대 건수 1~30", ge=1, le=30)] = 10,
) -> dict:
    """Search Korean tax rulings and decisions by keyword. 국세청 해석(질의회신·과세기준자문·사전답변)과 판례(법원·조세심판·이의·심사)를 키워드로 찾는다.
    언제: 쟁점은 있는데 조문을 모를 때 첫 단계로. 조문을 알면 rulings_by_article, 사례집 요약만 필요하면 casebook_search.
    반환: {결과: [{구분, 문서번호, 제목, 요지(400자), 세목, 일자, id, 링크}], 주의}. 본문은 get_tax_ruling(id).
    읽기 전용. 국세법령정보시스템 공개 조회(키 불필요), 같은 요청은 1일 캐시.
    """
    if tax and tax not in TAXES: return input_error(f"tax는 {TAXES} 중 하나")
    selected_kinds = tuple(kinds or ["해석", "판례"])
    if any(k not in ntis.KINDS for k in selected_kinds): return input_error("kinds: 해석 | 판례")
    if sort not in ("최신", "정확도"): return input_error("sort: 최신 | 정확도")
    start, end = _day(since), _day(until)
    if start is None: return input_error("since는 실제 있는 날짜 YYYYMMDD(예: 20230101)")
    if end is None: return input_error("until은 실제 있는 날짜 YYYYMMDD(예: 20231231)")
    if start and end and start > end: return input_error("since가 until보다 늦음 — 등록일 시작은 끝과 같거나 앞선 날짜")
    try:
        failures: list[str] = []
        with net.budget(45):
            results = ntis.search(query, selected_kinds, tax, sort, max(1, min(int(n), 30)), start, end, notes=failures)
        partial = {"부분 결과": failures} if failures else {}
        note = localtax.local_tax_note(query, results)
        if note is not None:
            try:
                dated = bool(start or end)
                # 법제처 조회에는 기간 조건을 넣지 않으므로, 기간이 있으면 넉넉히 받아 의결일로 거른다.
                t = tribunal.search(query, 30 if dated else n, local_only=True)
                decisions = [x for x in t["결과"] if ntis.in_period(x["일자"], start, end)][:n] if dated else t["결과"]
                return {**partial, "결과": results, "조세심판원 결정례": decisions,
                        "지방세 안내": note,
                        "주의": "해석·판례는 회신·선고 당시 법 기준 — 적용 연도 조문과 대조"
                              + (". 조세심판원 결정례는 등록일이 아니라 의결일(일자)로, 검색 상위에서 받은 것만 걸렀음" if dated else "")}
            except Exception as e:
                if isinstance(e, net.CallBudgetExceeded):
                    failures.append(f"조세심판원: {e}")
                    partial = {"부분 결과": failures}
                return {**partial, "결과": results, "조세심판원 결정례": [],
                        "조세심판원 오류": _mask_oc(str(e)),
                        "지방세 안내": note,
                        "주의": "해석·판례는 회신·선고 당시 법 기준 — 적용 연도 조문과 대조"}
        return {**partial, "결과": results, "주의": "해석·판례는 회신·선고 당시 법 기준 — 적용 연도 조문과 대조"}
    except Exception as e:
        return _err(e)


@bilingual
def search_rulings_by_issue(
    issues: Annotated[list[str], Field(description="쟁점 문장 1~6개. 예: ['가지급금 인정이자 익금산입', '업무무관 자산 지급이자 손금불산입']")],
    tax: Annotated[Tax | None, Field(description="세목 필터. 생략하면 전체")] = None,
    kinds: Annotated[list[Kind] | None, Field(description="해석=질의회신·과세기준자문·사전답변, 판례=법원·조세심판·이의·심사. 생략하면 둘 다")] = None,
    n_per: Annotated[int, Field(description="쟁점마다 종류별(해석·판례) 최대 건수 1~10 — search_tax_rulings의 n과 같은 규칙", ge=1, le=10)] = 5,
    recent_years: Annotated[int, Field(description="최근 등록 문서 포함 연도 범위 0~10, 0이면 생략", ge=0, le=10)] = 3,
) -> dict:
    """Search rulings and decisions by multiple issues, separately per issue. 질문을 짧은 쟁점 문장 1~6개로 나눠 쟁점마다 해석·판례를 따로 검색한다.

    언제: 질문에 쟁점이 둘 이상이거나 긴 문장일 때, 질문을 짧은 쟁점 문장 1~6개로 나눠 넘긴다(예: ['가지급금 인정이자 익금산입', '업무무관 자산 지급이자 손금불산입']). 쟁점이 하나면 search_tax_rulings.
    반환: {'쟁점별': [{쟁점, 결과: [{선정, 구분, 문서번호, 제목, 요지, 세목, 일자, id, 링크, ...}]}, ...], '주의': ...}.
    '선정: 정확도'는 검색 점수순, '선정: 최근'은 recent_years년 내 최근 등록 문서. 읽기 전용. 국세법령정보시스템 공개 조회(키 불필요), 같은 요청은 1일 캐시.
    """
    if not issues: return input_error("issues는 1개 이상 필요")
    if len(issues) > 6: return input_error("issues는 1~6개")
    if tax and tax not in TAXES: return input_error(f"tax는 {TAXES} 중 하나")
    selected_kinds = tuple(kinds or ["해석", "판례"])
    if any(k not in ntis.KINDS for k in selected_kinds): return input_error("kinds: 해석 | 판례")
    failures: list[str] = []
    try:
        result = ntis.search_issues(issues, selected_kinds, tax, max(1, min(int(n_per), 10)), max(0, min(int(recent_years), 10)),
                                    raise_if_all_failed=True, notes=failures)
        partial = {"부분 결과": failures} if failures else {}
        # 쟁점별 결과를 평평하게 합쳐 중복 id 제거 + localtax note 확인
        combined_query = " ".join(issues)
        flat: list[dict] = []
        seen_ids: set[str] = set()
        for item in result:
            for r in item.get("결과", []):
                rid = r.get("id", "")
                if rid and rid in seen_ids:
                    continue
                if rid:
                    seen_ids.add(rid)
                flat.append(r)
        note = localtax.local_tax_note(combined_query, flat)
        if note is not None:
            try:
                tt, t_ids = [], set()
                local_results = net.batch(lambda issue: tribunal.search(issue, n_per, local_only=True), issues)
                for _, error in local_results:
                    if isinstance(error, net.CallBudgetExceeded):
                        raise error
                if all(error is not None for _, error in local_results):
                    raise local_results[0][1]
                for x in (row for t, error in local_results if error is None for row in t["결과"]):                               # 중복 id 제거, 기존 쟁점별 결과는 그대로
                    if x.get("id") in t_ids:
                        continue
                    t_ids.add(x.get("id")); tt.append(x)
                return {**partial, "쟁점별": result, "조세심판원 결정례": tt,
                        "지방세 안내": note,
                        "주의": "해석·판례는 회신·선고 당시 법 기준 — 적용 연도 조문과 대조. '선정: 최근'은 최근 등록 문서"}
            except Exception as e:
                if isinstance(e, net.CallBudgetExceeded):
                    failures.append(f"조세심판원: {e}")
                    partial = {"부분 결과": failures}
                return {**partial, "쟁점별": result, "조세심판원 결정례": [],
                        "조세심판원 오류": _mask_oc(str(e)), "지방세 안내": note,
                        "주의": "해석·판례는 회신·선고 당시 법 기준 — 적용 연도 조문과 대조. '선정: 최근'은 최근 등록 문서"}
        return {**partial, "쟁점별": result, "주의": "해석·판례는 회신·선고 당시 법 기준 — 적용 연도 조문과 대조. '선정: 최근'은 최근 등록 문서"}
    except Exception as e:
        error = _err(e)
        if failures:
            error["부분 결과"] = failures
        return error


def _tribunal_keywords(query):
    words = [w for w in _kw_split(query) if len(w) >= 2 and not w[0].isdigit()
             and w not in ntis.STOP and w not in ("이내", "직접", "하는", "대해")]
    # 세목·과세 쟁점과 긴 복합명사를 우선하되, 검색어의 순서는 유지한다.
    ranked = sorted(words, key=lambda w: (w.endswith("세") or w in ("중과", "감면", "비과세", "제외", "업종"),
                                          len(w)), reverse=True)
    keep = ranked[:max(2, min(4, len(words) - 1))]
    return [w for w in words if w in keep]


@bilingual
def search_tribunal_decisions(
    query: Annotated[str, Field(description="쟁점 키워드 또는 사건번호. 예: '대도시 법인 설립 5년 이내 부동산 취득 취득세 중과', '등록세 중과', '2023서9158'·'조심2023서9158'(사건번호면 번호로 찾음)")],
    n: Annotated[int, Field(description="결과 수 1~30", ge=1, le=30)] = 10,
    local_only: Annotated[bool, Field(description="True면 지방세(청구번호에 '지'가 들어간 조심) 결정례만")] = False,
    sort: Annotated[Literal["최신", "정확도"], Field(description="정확도=검색 점수순(기본), 최신=의결일자 내림차순")] = "정확도",
) -> dict:
    """Search Tax Tribunal decisions, national and local taxes. 조세심판원 재결례(법제처 특별행정심판재결례) — 국세·지방세. 언제: 취득세·재산세 등 지방세 쟁점의 결정례, 또는 조세심판원 결정만 모아 볼 때, 사건번호를 알고 결정을 찾을 때. 지방세는 local_only=True. 반환: {결과: [{구분, 문서번호, 제목, 일자, id, 링크, 지방세}], 전체건수, 검색 방식(사건번호|키워드), 출처, 주의}. 본문은 get_tribunal_decision(id). 읽기 전용. 법제처 DRF(target=ttSpecialDecc) — LAW_OC 필요.
    """
    if n < 1 or n > 30:
        return input_error("n은 1~30")
    if sort not in ("최신", "정확도"):
        return input_error("sort: 최신 | 정확도")
    try:
        t = tribunal.search(query, n, sort=sort, local_only=local_only)
        note = "재결례는 결정 당시 법 기준 — 적용 연도 조문과 대조. 본문은 get_tribunal_decision(id)"
        if not t["결과"] and not tribunal.case_number(query) and not t.get("부분 결과"):
            words = _tribunal_keywords(query)
            short = " ".join(words)
            if len(words) >= 2 and short != " ".join(query.split()):
                note += f". 핵심어로 다시 찾음: '{short}'"
                try:
                    t = tribunal.search(short, n, sort=sort, local_only=local_only)
                except (law.NoKey, *net.REQUEST_ERRORS) as exc:
                    note += f" (재조회 실패: {_mask_oc(str(exc))})"
            if not t["결과"]:
                suggestion = " ".join(words[:2] if len(words) > 2 else words[:1])
                if suggestion and suggestion != query.strip():
                    note += f". 핵심어로 줄여 다시 찾기: '{suggestion}'"
                else:
                    note += ". 세목이나 쟁점을 나타내는 다른 낱말로 다시 찾으세요."
        return {**t,
                "출처": "법제처 특별행정심판재결례(ttSpecialDecc) — 재결청 조세심판원",
                "주의": note}
    except Exception as e:
        return _err(e)


@bilingual
def get_tribunal_decision(
    id: Annotated[str, Field(description="search_tribunal_decisions 결과의 id ('tt:2098157' 또는 '2098157')")],
) -> dict:
    """Get the full text of one Tax Tribunal decision. 조세심판원 재결례 1건의 본문 전문. 문서번호·주문·재결요지·이유·관련법령·참조결정.
    언제: 검색 결과 중 인용·요약할 재결례를 정한 뒤. 요지만으로 판단하지 말고 본문을 읽을 때 사용.
    반환: {구분, 문서번호, 제목, 일자, 세목, 주문, 요지, 본문, 관련법령, 참조결정, id, 링크, 출처, 문서번호 확인?}.
      법제처 상세 응답에는 청구번호가 없어 문서번호는 검색 결과(없으면 사건명 검색)로 채운다 — 못 찾으면 빈 값과 '문서번호 확인'.
    읽기 전용. 법제처 DRF target=ttSpecialDecc — LAW_OC 필요.
    """
    try:
        d = tribunal.detail(id)
        return {**d, "출처": "법제처 특별행정심판재결례(ttSpecialDecc) — 재결청 조세심판원"}
    except Exception as e:
        return _err(e)


@bilingual
def get_tax_ruling(id: Annotated[str, Field(description="search_tax_rulings·rulings_by_article 결과의 id (숫자 12~20자리 또는 prec:/expc: 접두어 포함)")]) -> dict:
    """Get the full text of one ruling or decision. 해석·판례 1건의 본문 전문.
    언제: 검색 결과 중 인용·요약할 문서를 정한 뒤. 요지만으로 판단하지 말고 본문을 읽을 때 사용.
    반환: {문서번호, 제목, 요지, 등록일, 관련조문[], 본문(질의회신: 사실관계·질의·회신 / 판례: 주문·이유, 최대 2만 자), 링크}.
    읽기 전용. 국세법령정보시스템 공개 조회(키 불필요), 같은 요청은 1일 캐시.
    """
    try: return ntis.document(id)
    except Exception as e: return _err(e)


@bilingual
def rulings_by_article(
    law_name: Annotated[str, Field(description=LAW)],
    article: Annotated[str, Field(description=ART)],
    kinds: Annotated[list[Kind] | None, Field(description="해석·판례 중 선택. 생략하면 둘 다")] = None,
    tax: Annotated[Tax | None, Field(description="세목 필터 (선택)")] = None,
    keyword: Annotated[str, Field(description="결과를 좁힐 추가 키워드 (선택)")] = "",
    sort: Annotated[Literal["최신", "정확도"], Field(description="정확도=검색 점수순(기본), 최신=등록일 내림차순")] = "정확도",
    n: Annotated[int, Field(description="종류별 최대 건수 1~30", ge=1, le=30)] = 10,
) -> dict:
    """List rulings and decisions that cite a specific statute article. 특정 조문을 관련 법령으로 인용한 해석·판례 모음.
    언제: 조문을 알고 그 조문의 실무 해석을 모을 때(예: 법인세법 제52조 → 부당행위계산). 키워드만 있으면 search_tax_rulings.
    반환: {법령, 조, 결과: [{구분, 문서번호, 제목, 요지, 세목, 일자, id, 링크}]}.
    읽기 전용. 국세법령정보시스템 공개 조회(키 불필요), 같은 요청은 1일 캐시.
    """
    selected_kinds = tuple(kinds or ["해석", "판례"])
    if any(k not in ntis.KINDS for k in selected_kinds): return input_error("kinds: 해석 | 판례")
    try:
        norm, hang = law.normalize_article(article)
        r = {"법령": law_name, "조": norm, "결과": ntis.search(keyword or law_name, selected_kinds, tax, sort, max(1, min(int(n), 30)),
                                                                   article=norm, law=law_name)}
        if hang: r["요청 항"] = hang
        return r
    except ValueError as e:
        return exception_error(e, "입력")
    except Exception as e:
        return _err(e)


@bilingual
def basic_rules(
    law_name: Annotated[str, Field(description=LAW)],
    article: Annotated[str, Field(description="법 조문('제52조'). 주면 그 조에 딸린 통칙 전부, 생략하면 전체에서 keyword로 검색")] = "",
    keyword: Annotated[str, Field(description="통칙 제목·본문 검색어 (선택)")] = "",
    as_of: Annotated[str | int, Field(description="선택. 최신본만 제공하므로 기준일 적용 여부를 안내")] = "",
) -> dict:
    """Get NTS Basic Rules (국세 기본통칙) full text by article or keyword. 국세 기본통칙 전문(최신 고시본).
    언제: 조문의 국세청 공식 해석 기준이 필요할 때. 실무 집행 기준 목록은 execution_standards, 개별 사안 해석은 rulings_by_article.
    반환: {법령, 기준(고시 연도), 통칙: [{통칙(번호·제목), 본문}], 링크}.
    읽기 전용. 국세법령정보시스템 공개 조회(키 불필요), 같은 요청은 1일 캐시.
    """
    try:
        norm, hang = law.normalize_article(article)
        r = ntis.basic_rules(law_name, norm, keyword)
        if as_of not in ("", None):
            r["기준일 안내"] = "현재 제공되는 최신본입니다. as_of는 적용하지 않습니다."
        r["조"] = norm
        if hang: r["요청 항"] = hang
        return r
    except ValueError as e:
        return exception_error(e, "입력")
    except Exception as e: return _err(e)


@bilingual
def execution_standards(
    law_name: Annotated[str, Field(description=LAW)],
    article: Annotated[str, Field(description="법 조문('제52조'). 주면 그 조의 집행기준 항목만")] = "",
    keyword: Annotated[str, Field(description="항목 제목 검색어 (선택)")] = "",
    as_of: Annotated[str | int, Field(description="선택. 최신본만 제공하므로 기준일 적용 여부를 안내")] = "",
) -> dict:
    """List Tax Execution Standards (세법집행기준) items with page numbers. 세법집행기준 항목(최신 발간본).
    언제: 조문별 집행 기준이 있는지·몇 쪽인지 확인할 때. 본문은 책자(PDF)라 제공하지 않으므로 통칙 본문이 필요하면 basic_rules.
    반환: {법령, 기준(발간 연도), 항목: [{항목(번호·제목), 쪽}], 링크, 주의}.
    읽기 전용. 국세법령정보시스템 공개 조회(키 불필요), 같은 요청은 1일 캐시.
    """
    try:
        norm, hang = law.normalize_article(article)
        r = ntis.exec_standards(law_name, norm, keyword)
        if as_of not in ("", None):
            r["기준일 안내"] = "현재 제공되는 최신본입니다. as_of는 적용하지 않습니다."
        r["조"] = norm
        if hang: r["요청 항"] = hang
        return r
    except ValueError as e:
        return exception_error(e, "입력")
    except Exception as e: return _err(e)


@bilingual
def casebook_search(
    query: Annotated[str, Field(description="쟁점 문장이나 키워드")],
    area: Annotated[Literal["법인", "부가", "소득", "상증", "양도", "국기", "국조", "종부"] | None, Field(description="분야 필터 (선택)")] = None,
    k: Annotated[int, Field(description="결과 수 1~10", ge=1, le=10)] = 5,
) -> dict:
    """Search the NTS 2025 Tax Interpretation Casebook (96 curated cases). 국세청 「2025 세법해석 사례집」 쟁점 검색.
    언제: 국세청이 대표 사례로 고른 해석을 빠르게 볼 때(오프라인, 즉시). 최신·전체 해석은 search_tax_rulings.
    반환: {결과: [{문서번호, 회신일, 분야, 쟁점, 답변요지, 쪽, 점수, 인용}], 안내?, 사례집에 없는 말?}. 검색어 낱말 절반 이상(드문 말일수록 무겁게)이 든 사례만 — 없으면 0건과 안내.
    읽기 전용, 외부 호출 없음.
    """
    if area and area not in casebook.AREAS: return input_error(f"area는 {casebook.AREAS} 중 하나")
    out = {"결과": casebook.search(query, area, max(1, min(int(k), 10)))}
    _, absent = casebook.coverage_weights(query)
    if absent: out["사례집에 없는 말"] = absent
    if not out["결과"]:
        out["안내"] = (f"사례집 {len(casebook._load()[0])}건 중 검색어와 맞는 사례 없음(관련 없는 사례는 내지 않음). "
                     "최신·전체 해석은 search_tax_rulings(query) 또는 search_rulings_by_issue로 찾기")
    return out


@bilingual
def compare_outcomes(
    issue: Annotated[str, Field(description="쟁점 한 문장. 예: '특정 임원만을 위한 퇴직금 지급규정에 따른 퇴직금의 손금산입 여부'")],
    tax: Annotated[Tax | None, Field(description="세목 필터 (선택)")] = None,
    n: Annotated[int, Field(description="본문까지 읽을 결정·판결 수(4~20). 많을수록 느림(건당 약 0.5초)", ge=4, le=20)] = 12,
    explain: Annotated[bool, Field(description="True면 '승패를 가른 지점' 정리. 기본은 사용자 AI용 판단 안내 반환(전송 없음), Solar 설정 시 Solar가 요약")] = False,
) -> dict:
    """Win/loss side by side for one issue: taxpayer-won vs lost decisions with both sides' arguments and the deciding reasoning. 같은 쟁점의 조세심판·심사·이의·법원 판결을 납세자 승(인용·취소)/일부 인용/패(기각)로 나누고, 건마다 납세자 주장·과세관청 의견·결정 이유(판단 끝부분)를 나란히.
    언제: 불복·조사 대응에서 '이긴 쪽은 무엇을 입증했고 진 쪽은 무엇이 부족했나'를 볼 때. 이긴 사례만 걸러 보지 않는다(양쪽을 같이).
    결과 판정은 본문 주문(主文)·결론 문장을 규칙으로 읽음(모델 추정 아님). 주장·이유는 본문에서 잘라 온 발췌.
    반환: {쟁점, 집계, '납세자 승(인용·취소)', 일부 인용, '납세자 패(기각)', 각하·기타, 갈린 지점?(explain), mode?, 주의}.
    explain=True: Solar 설정이 없으면 mode="host_ai" — 갈린 지점에 사용자 AI용 판단 안내(발췌는 위 목록). 설정 시 Solar 요약(mode=solar_cloud/solar_onprem).
    읽기 전용. 국세법령정보시스템 조회, 약 5~10초.
    """
    if not issue.strip(): return input_error("issue 필요")
    try: r = outcome.compare(issue, tax, n)
    except Exception as e: return _err(e)
    r["주의"] = "결정 당시 법 기준 — 적용 연도 조문(law_article as_of)과 대조. 사실관계가 다르면 결론도 다를 수 있음"
    if r["집계"][outcome.WIN] + r["집계"][outcome.PART] == 0:
        r["안내"] = "납세자 승 사례가 검색 상위에 없음 — 쟁점 문구를 바꾸거나 n을 늘려 다시 찾기"
    if explain:
        sides = [(k, x) for k in (outcome.WIN, outcome.PART, outcome.LOSE) for x in r[k][:5]]
        r["mode"] = solar.mode()
        if sides and r["mode"] == "host_ai":
            r["갈린 지점"] = {"mode": "host_ai", "발췌 위치": "위 납세자 승·일부 인용·납세자 패 목록의 납세자 주장·과세관청 의견·결정 이유(판단 끝부분)",
                         "판단 안내": "사용자 AI가 판단: 위 발췌만으로 승패를 가른 지점을 사실·증빙 기준으로 비교해 "
                                   "{갈린 지점: [한 줄 (근거 문서번호)], 이긴 쪽이 입증한 것: [...], 진 쪽에 부족했던 것: [...]} 로 정리. "
                                   "각 항목에 근거 문장과 문서번호를 인용하고, 발췌에 없는 사실은 만들지 않으며, 문서번호는 목록에 있는 것만 사용. "
                                   "판단 결과를 사용자에게 보여 줄 때 AI 생성임을 표시하세요."}
        elif sides:
            lines = "\n".join(f"[{k}] {x['문서번호']} 납세자: {x.get('납세자 주장', '')[:250]} / 판단: {x.get('결정 이유(판단 끝부분)', '')[-350:]}" for k, x in sides)
            try:
                j = _solar(f"""같은 세법 쟁점의 결정·판결을 납세자 승/패로 나눈 발췌다. 승패를 가른 지점을 비교한다. 발췌에 없는 사실을 만들지 않는다. 문서번호는 아래 것만.
[쟁점] {issue[:200]}
{lines}
JSON: {{"갈린 지점":["사실·증빙 기준 한 줄 (근거 문서번호)"],"이긴 쪽이 입증한 것":["..."],"진 쪽에 부족했던 것":["..."]}}""")
                r["갈린 지점"] = {**j, "주의": f"{solar.where()} 요약 — 본문 확인 후 인용"}
                r["AI 생성 표시"] = "이 결과의 판단·요약·번역 문장은 생성형 AI(Upstage Solar Pro 4)가 작성했습니다. 근거 원문과 대조해 확인하세요."
            except Exception as e:
                r["갈린 지점"] = {"error": f"Solar 요약 실패: {_mask_oc(str(e))}"}
    return r


@bilingual
def compare_with_case(
    facts: Annotated[str, Field(description="사실관계: 누가·언제·무엇을·얼마 (최대 1500자 사용)")],
    our_view: Annotated[str, Field(description="우리 주장: 과세 논리 또는 납세자 주장 한두 문장")],
    tax: Annotated[Tax | None, Field(description="세목 필터 (선택)")] = None,
) -> dict:
    """Check your facts and argument against rulings: supports / contradicts / distinguish. 사실관계·논리를 해석·판례와 대조해 항목마다 지지·반대·구별 필요를 판정.
    언제: 주장의 근거와 반대 사례를 한 번에 점검할 때(의견서·불복 검토). 단순 검색은 search_tax_rulings.
    기본(mode="host_ai"): Solar 설정이 없으면 후보 문서의 원문 발췌(제목·요지, 문서번호, 링크)와 판단 안내를 반환 — 판정은 사용자 AI가 수행, Upstage로 전송 없음.
    반환(host_ai): {mode, 사실관계, 우리 논리, 후보: [{문서번호, 구분, 일자, 제목, 요지, 링크}], 판단 안내, 주의}.
    선택(Solar): UPSTAGE_API_KEY(클라우드, 입력이 api.upstage.ai로 전송) 또는 KOREAN_TAX_MCP_SOLAR_BASE_URL(망분리 온프렘 Solar) 설정 시
    반환: {mode, 해석: [{문서번호, 구분, 관계, 이유, 사실관계 차이, 링크}], 요약, 주의}. 문서번호는 검색 결과에 있는 것만. 약 10초.
    읽기 전용.
    """
    if not facts.strip() or not our_view.strip(): return input_error("facts·our_view 둘 다 필요")
    try:
        pool = ntis.search(f"{our_view[:60]}", ("해석", "판례"), tax, "정확도", 6)[:10]
    except Exception as e:
        return _err(e)
    pool += [{"구분": "사례집", "문서번호": c["문서번호"], "제목": c["쟁점"], "요지": c["답변요지"], "일자": c["회신일"], "링크": ""}
             for c in casebook.search(f"{facts} {our_view}", None, 3)]
    if not pool: return {"해석": [], "요약": "관련 해석·판례 없음"}
    if solar.mode() == "host_ai":
        return {"mode": "host_ai", "사실관계": facts[:1500], "우리 논리": our_view[:500],
                "후보": [{"문서번호": x["문서번호"], "구분": x["구분"], "일자": x["일자"], "제목": x["제목"], "요지": x["요지"][:800],
                        "링크": x.get("링크", "")} for x in pool],
                "판단 안내": "사용자 AI가 판단: 후보 문서마다 우리 논리와의 관계를 지지/반대/구별 필요(무관하면 제외)로 판정하고, "
                          "판정마다 근거가 된 요지 문장과 문서번호를 인용하며 사실관계 차이를 한 줄로 적는다. 확신이 없으면 '구별 필요'. "
                          "적힌 내용 밖의 사실을 창작하지 않고, 문서번호는 후보에 있는 것만 쓴다. 필요하면 get_tax_ruling으로 본문 확인. "
                          "판단 결과를 사용자에게 보여 줄 때 AI 생성임을 표시하세요.",
                "주의": "요지 발췌 기준 — 인용 전 본문 확인"}
    keyed = {f"K{i}": x for i, x in enumerate(pool, 1)}
    lines = "\n".join(f"[{k}] {x['구분']} {x['문서번호']} {x['일자']} 제목: {x['제목']} / 요지: {x['요지'][:400]}" for k, x in keyed.items())
    try:
        j = _solar(f"""세법 논리를 아래 해석·판례와 대조한다. 항목마다 우리 논리와의 관계를 판정한다. 적힌 내용 밖의 사실을 만들지 않는다. 확신이 없으면 '구별 필요'.
[사실관계] {facts[:1500]}
[우리 논리] {our_view[:500]}
[후보]
{lines}
JSON: {{"해석":[{{"키":"K1","관계":"지지|반대|구별 필요|무관","이유":"1문장","사실관계 차이":"없으면 없음"}}],"요약":"1~2문장"}}""")
    except Exception as e:
        return _err(e)
    rows = []
    for r in j.get("해석", []):
        x = keyed.get(r.get("키"))
        if x and r.get("관계") in ("지지", "반대", "구별 필요"):
            rows.append({"문서번호": x["문서번호"], "구분": x["구분"], "관계": r["관계"], "이유": r.get("이유", ""),
                         "사실관계 차이": r.get("사실관계 차이", ""), "링크": x.get("링크", "")})
    result = {"mode": solar.mode(), "해석": rows, "요약": j.get("요약", ""), "주의": f"{solar.where()} 판정은 검토 보조 — 본문 확인 후 인용"}
    if mode := solar.mode():
        if mode in ("solar_cloud", "solar_onprem"):
            result["AI 생성 표시"] = "이 결과의 판단·요약·번역 문장은 생성형 AI(Upstage Solar Pro 4)가 작성했습니다. 근거 원문과 대조해 확인하세요."
        elif mode == "host_ai":
            result["판단 안내"] = result.get("판단 안내", "") + " 판단 결과를 사용자에게 보여 줄 때 AI 생성임을 표시하세요."
    return result
