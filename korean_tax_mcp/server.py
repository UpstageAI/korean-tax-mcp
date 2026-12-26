"""korean-tax-mcp — 한국 세법 근거 MCP 서버.

국세청 질의회신·과세기준자문·사전답변·판례·조세심판·이의·심사, 국세 기본통칙, 세법집행기준, 세법해석 사례집,
시점별 조문과 법률→시행령→시행규칙 위임 체계를 한곳에서 찾는다.

키 없이: 해석·판례 검색과 본문, 조문별 해석, 기본통칙, 집행기준, 사례집
LAW_OC(법제처, 무료): 시점별 조문·위임 체계
AI 판단(대조·요약·번역): 기본은 사용자 AI(호스트)가 수행 — 원문 발췌와 판단 안내를 반환, Upstage로 전송 없음
UPSTAGE_API_KEY 또는 KOREAN_TAX_MCP_SOLAR_BASE_URL(선택): Solar가 대조·요약·번역 수행
"""
import os
import re
import time

from datetime import date
from typing import Annotated, Literal

from mcp.types import ToolAnnotations
from pydantic import Field

# claims는 여기서 직접 쓰지 않지만 시험이 server.claims로 바꿔 끼우므로 이름을 남긴다
from . import __version__, _mask_oc, admrul, casebook, cite, claims as claims, i18n, law, localdocs, localtax, net, ntis, outcome, reading, solar, timeline, tribunal
from . import tax_appeal
from . import option_check
from .errors import err as _err
from .option_check import OptionReference, _split_options as _split_options   # 도구 서명과 시험이 쓰는 이름
from . import correction_claim as _correction_claim
from . import timing_rules as _timing_rules_data
from . import acquisition_surcharge as _acq_surcharge
from . import local_tax_relief as _local_relief
from . import transfer_pricing as _transfer_pricing
from . import oecd_tpg as _oecd_tpg
from . import tp_report as _tp_report
from . import tp_review as _tp_review
from . import sme_incentives as _sme_incentives
from . import rnd_requirements as _rnd_requirements
from . import employment_requirements as _employment_requirements
from . import one_house_exemption as _one_house
from . import tax_crime as _tax_crime
from . import permanent_establishment as _pe
from . import corporate_residence as _corp_res
from . import cfc_requirements as _cfc_req
from . import exit_tax_requirements as _exit_req
from . import foreign_gift_requirements as _fgift_req
from . import foreign_asset_transfer as _fat
from . import foreign_resident_scope as _frs
from . import domestic_source_income as _dsi
from . import substance_attribution as _substance
from . import offshore_case as _offshore
from . import treaty_benefit as _treaty_benefit
from . import global_minimum_tax as _gmt
from . import related_party_interest as _rpi
from . import pass_through_entity as _pte
from . import tax_audit_procedure as _tax_audit_proc
from . import tax_crime_procedure as _tax_crime_proc
from . import nominee_trust as _nominee_trust
from . import vat_exempt_zero_rate as _vat_ezr
from . import tax_memo as _tax_memo
from . import verified_window as _verified_window
from .security import HTTP_MODE
from .tool_catalog import CatalogServer, startup_selection

mcp = CatalogServer(
    "korean-tax-mcp", title="Korea Tax Law (한국 세법 근거)", version=__version__,
    description="Korean tax law evidence for AI agents: NTS rulings, court and tax tribunal decisions, basic rules, "
                "point-in-time statutes, tax treaties (96 countries), treaty withholding rates, residency, transfer pricing.",
    instructions="목록에 없는 도구는 find_tool(query=검색어)로 찾고 find_tool(group=묶음 이름)으로 연 뒤 목록을 새로 고친다. "
                 "한국 세법 쟁점의 근거(국세청 해석·판례·통칙·집행기준·조문)를 찾는다. search_tax_rulings로 넓게 찾고, get_tax_ruling으로 본문을 읽고, "
                 "조문 단위로는 rulings_by_article·basic_rules·law_article을 쓴다. 조문 번호를 모르면 find_article로 먼저 찾고, 긴 조문은 law_article의 keyword/paragraph로 필요한 항만 보라. "
                 "특정 사업연도 기준 정리는 research_issue, 사실 날짜의 귀속·공급시기는 timing_rules, 쟁점의 납세자 승·패 사례 비교는 compare_outcomes, 초안 검수는 verify_citations, 국제거래는 tax_treaty·search_nts_publications. 문서번호는 결과에 있는 것만 인용하고, "
                 "해석·판례는 회신·선고 당시 법 기준이므로 적용 연도의 조문(law_article as_of)과 대조하라고 안내한다. "
                 "귀속·공급시기·성립시기는 직접 정하기 전에 timing_rules를 먼저 본다. "
                 "여러 보기의 판단이 필요한 질문은 judge_options 원문 모드로 보기별 근거를 받은 뒤, 답변 직전에 응답 끝 확인 목록을 따르세요. "
                 "계산 도구(korean-tax-calc-mcp) 결과가 직접 계산이나 기억과 다르면 바로 어느 쪽을 고르지 말고, 두 값을 가르는 조문을 law_article로 열어 요건을 사실관계에 하나씩 대조한다. "
                 "도구가 틀렸다는 조문 근거를 찾지 못하면 도구 값을 따르고, 다른 값을 쓸 때는 그 조문 번호를 밝힌다. "
                 "세무 질문의 출발점은 이 서버다: 거래·사안에 맞는 요건 안내 도구(이름이 _guide로 끝나는 도구 — 예: 외국에 지급하는 사용료는 royalty_withholding_guide, 이자는 interest_withholding_guide)를 먼저 불러 따질 요건과 확인할 사실을 받고, 사용자 자료에서 그 사실을 확인한 뒤, 안내가 알려 주는 계산 도구(korean-tax-calc-mcp)로 금액을 구한다. 요건·소득 구분·적용 세율 판단은 이 서버가, 금액 계산은 계산 서버가 맡는다. "
                 "사용자가 메모·보고서·의견서·Word(.docx) 파일을 원하면: 요건 안내 도구(_guide) → 계산(korean-tax-calc-mcp) → tax_memo_guide → build_tax_memo 순서로 부른다. build_tax_memo가 완성된 .docx를 저장하고 경로를 돌려주므로, docx를 직접 만들거나 일반 문서 도구로 대신하지 않는다. "
                 "세무 메모·의견서·검토 보고(Word)를 원하면 tax_memo_guide로 따지는 순서와 구조를 받고 → 이 서버의 요건·조약·조문 도구로 근거를, korean-tax-calc-mcp 계산기로 숫자를 받아 구조를 채운 뒤 → build_tax_memo로 만들고 경고를 고쳐 다시 만든다. Excel을 함께 내면 메모를 쓰기 전에 엑셀을 먼저 끝낸다 — 계산 근거 통합 문서는 직접 짜고(구성 자유, 읽는 사람의 질문 단위로 필요한 줄만), 금액은 korean-tax-calc-mcp 계산 도구로 얻고, 저장한 뒤 korean-tax-calc-mcp의 verify_workbook으로 금액 칸을 대조한 결과를 메모 구조(workings_check)에 적는다. 법정서식(별지 서식) 엑셀이 필요하면 export_workbook. 도구 결과나 사용자가 준 사실에 없는 내용은 단정하지 않는다. "
                 "도구 결과는 한국어로 나오지만, 답변은 사용자가 질문한 언어로 작성한다(국문 용어는 괄호로 병기). "
                 "Tool results are mostly in Korean; always answer in the language the user asked in, keeping key Korean terms in parentheses. "
                 "If the user wants a memo, report, opinion or Word (.docx) file: requirement guide (*_guide) → calculators (korean-tax-calc-mcp) → tax_memo_guide → build_tax_memo. "
                 "build_tax_memo writes the finished .docx and returns its path — do not build the docx yourself or with a generic document tool. "
                 "If an Excel file goes with the memo, build the workings workbook yourself (the layout is yours — only the lines the reader's questions need), take the amounts from the korean-tax-calc-mcp calculators, save it and run verify_workbook (korean-tax-calc-mcp) on the saved file to check the amount cells, then record the result in the memo structure (workings_check). Use export_workbook only when a statutory form (별지 서식) is needed as an Excel file.")

# 모르는 인자는 무시하지 않고 오류로 돌려준다. 기준일을 date로 넣으면 그동안 조용히 오늘 시행본이 나왔다(2026-11-08).
_ARG_HINT = {"date": "as_of", "기준일": "as_of", "base_date": "as_of", "effective_date": "as_of", "law": "law_name",
             "법령": "law_name", "법령명": "law_name", "조문": "article", "query": "keyword"}
_call_tool_orig = mcp.call_tool


def _similar_args(unknown, allowed):
    """오타·줄임으로 보이는 인자에 비슷한 이름을 붙인다 — 'X → Y' (별칭표 _ARG_HINT에 있는 것은 뺀다)."""
    import difflib
    out = []
    for k in unknown:
        if _ARG_HINT.get(k) in allowed:
            continue
        # 유사도 0.8(계산 MCP와 같음 — 0.6은 amount → months처럼 뜻이 다른 이름을 권함)
        hits = difflib.get_close_matches(k, sorted(allowed), n=3, cutoff=0.8)
        # 앞부분이 같은 이름은 넣은 이름으로 시작하는 쪽만, 그런 이름이 둘 이상일 때만(같은 계열 목록).
        # 반대 방향(year_end → year, tax_rate → tax)이나 하나뿐인 것은 뜻이 다른 칸을 권하게 되어 뺀다
        fam = [a for a in sorted(allowed) if a not in hits and len(k) >= 4 and a.startswith(k)]
        if len(fam) >= 2:
            hits += fam[:3 - len(hits)]
        if hits:
            out.append(f"{k} → {' | '.join(hits)}")
    return out


async def _call_tool_strict(name, arguments, context=None):
    tool = mcp._tool_manager.get_tool(name)
    if tool is not None and isinstance(arguments, dict):
        allowed = set((tool.parameters or {}).get("properties", {}))
        unknown = [k for k in arguments if k not in allowed]
        if unknown:
            from mcp.server.mcpserver.exceptions import ToolError
            tips = [f"{k} → {_ARG_HINT[k]}" for k in unknown if _ARG_HINT.get(k) in allowed]
            near = _similar_args(unknown, allowed)
            raise ToolError(f"{name}: 모르는 인자 {', '.join(unknown)} — 계산하지 않음."
                            + (f" 이 이름을 쓰세요: {'; '.join(tips)}." if tips else "")
                            + (f" 비슷한 인자: {'; '.join(near)}." if near else "")
                            + f" 쓸 수 있는 인자: {', '.join(sorted(allowed))}"
                            + (" (기준일은 as_of, YYYYMMDD)" if "as_of" in allowed else ""))
    is_http = HTTP_MODE.get() or (context is not None and context.request_context.request is not None)
    transport = HTTP_MODE.set(is_http)
    try:
        return await _call_tool_orig(name, arguments, context)
    except Exception as e:
        from mcp.server.mcpserver.exceptions import ToolError
        raise ToolError(_mask_oc(str(e))) from None
    finally:
        HTTP_MODE.reset(transport)


mcp.call_tool = _call_tool_strict

TAXES = tuple(ntis.TAX_CODES)
RO = ToolAnnotations(read_only_hint=True, destructive_hint=False, idempotent_hint=True, open_world_hint=True)
Tax = Literal["법인", "부가", "소득", "양도", "상증", "국기", "국징", "조특", "국조", "종부"]
Kind = Literal["해석", "판례"]
LAW = "정식 법령명(예: 법인세법, 법인세법 시행령)"
ART = "조문 번호. '제52조' 또는 '제28조의2' 형식"


import contextvars
LANG = contextvars.ContextVar("lang", default="ko")
LangT = Annotated[Literal["ko", "en"], Field(description="Output language. English labels and official texts where available.")]


MEMO_NEXT = {"ko": "서면 결과물(메모·보고서·의견서·Word 파일)을 요청받았으면 반드시 tax_memo_guide → build_tax_memo를 부른다 — build_tax_memo가 완성된 .docx를 저장하고 경로를 돌려준다. docx를 직접 만들지 않는다. Excel을 함께 내면 계산 근거 통합 문서는 직접 짜고(구성 자유, 금액은 계산 MCP 도구로 얻음), 저장한 뒤 계산 MCP의 verify_workbook으로 금액 칸을 대조한 결과를 메모 구조(workings_check)에 적는다. 법정서식(별지 서식) 엑셀이 필요하면 export_workbook.",
             "en": "If a written deliverable (memo, report, opinion, Word file) was requested, you must call tax_memo_guide → build_tax_memo — build_tax_memo writes the finished .docx and returns its path. Do not build the docx yourself. If an Excel file goes with it, build the workings workbook yourself (the layout is yours; take the amounts from the calculation server's tools), save it, check the amount cells with the calculation server's verify_workbook and record the result in the memo structure (workings_check). Use export_workbook only when a statutory form (별지 서식) is needed as an Excel file."}
NEXT_KEY = "다음에 부를 도구"


def _memo_next(name, r, lang):
    """요건 안내 도구(이름이 _guide로 끝남) 결과의 '다음에 부를 도구'에 서면 결과물 안내 한 줄을 붙인다(도구 모듈은 고치지 않음)."""
    if not name.endswith("_guide") or not isinstance(r, dict) or "error" in r: return r
    key = i18n.KEYS[NEXT_KEY] if i18n.KEYS[NEXT_KEY] in r else NEXT_KEY   # 영어 키를 이미 낸 도구(english=True)는 그 칸에 붙임
    cur = r.get(key)
    cur = list(cur) if isinstance(cur, (list, tuple)) else ([cur] if cur else [])
    return {**r, key: cur + [MEMO_NEXT["en" if lang == "en" else "ko"]]}


def bilingual(fn):
    """도구에 lang 파라미터를 붙이고 lang='en'이면 결과를 영어로. 요건 안내 도구(_guide)에는 서면 결과물 안내 한 줄을 붙인다."""
    import functools, inspect
    sig = inspect.signature(fn)
    params = list(sig.parameters.values()) + [inspect.Parameter("lang", inspect.Parameter.KEYWORD_ONLY, default="ko", annotation=LangT)]

    @functools.wraps(fn)
    def wrapper(*a, lang="ko", **k):
        if lang == "en" and "english" in sig.parameters: k["english"] = True
        tok = LANG.set(lang)
        try: r = fn(*a, **k)
        finally: LANG.reset(tok)
        if fn.__name__ == "judge_options" and k.get("mode") == "evidence":
            return r  # 조문 인용을 번역하거나 바꾸지 않는다.
        r = _memo_next(fn.__name__, r, lang)
        return i18n.english(r) if lang == "en" else r
    wrapper.__signature__ = sig.replace(parameters=params)
    wrapper.__annotations__ = {**fn.__annotations__, "lang": LangT}
    return wrapper



@mcp.tool(annotations=RO)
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
    if tax and tax not in TAXES: return {"error": f"tax는 {TAXES} 중 하나"}
    kinds = tuple(kinds or ["해석", "판례"])
    if any(k not in ntis.KINDS for k in kinds): return {"error": "kinds: 해석 | 판례"}
    if sort not in ("최신", "정확도"): return {"error": "sort: 최신 | 정확도"}
    try:
        failures = []
        with net.budget(45):
            results = ntis.search(query, kinds, tax, sort, max(1, min(int(n), 30)), re.sub(r"\D", "", since), re.sub(r"\D", "", until), notes=failures)
        partial = {"부분 결과": failures} if failures else {}
        note = localtax.local_tax_note(query, results)
        if note is not None:
            try:
                t = tribunal.search(query, n, local_only=True)
                return {**partial, "결과": results, "조세심판원 결정례": t["결과"],
                        "지방세 안내": note,
                        "주의": "해석·판례는 회신·선고 당시 법 기준 — 적용 연도 조문과 대조"}
            except Exception as e:
                return {**partial, "결과": results, "조세심판원 결정례": [],
                        "조세심판원 오류": _mask_oc(str(e)),
                        "지방세 안내": note,
                        "주의": "해석·판례는 회신·선고 당시 법 기준 — 적용 연도 조문과 대조"}
        return {**partial, "결과": results, "주의": "해석·판례는 회신·선고 당시 법 기준 — 적용 연도 조문과 대조"}
    except Exception as e:
        return _err(e)


@mcp.tool(annotations=RO)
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
    if not issues: return {"error": "issues는 1개 이상 필요"}
    if len(issues) > 6: return {"error": "issues는 1~6개"}
    if tax and tax not in TAXES: return {"error": f"tax는 {TAXES} 중 하나"}
    kinds = tuple(kinds or ["해석", "판례"])
    if any(k not in ntis.KINDS for k in kinds): return {"error": "kinds: 해석 | 판례"}
    try:
        result = ntis.search_issues(issues, kinds, tax, max(1, min(int(n_per), 10)), max(0, min(int(recent_years), 10)))
        if all("오류" in item for item in result):
            return {"error": result[0]["오류"]}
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
                if all(error is not None for _, error in local_results):
                    raise local_results[0][1]
                for x in (row for t, error in local_results if error is None for row in t["결과"]):                               # 중복 id 제거, 기존 쟁점별 결과는 그대로
                    if x.get("id") in t_ids:
                        continue
                    t_ids.add(x.get("id")); tt.append(x)
                return {"쟁점별": result, "조세심판원 결정례": tt,
                        "지방세 안내": note,
                        "주의": "해석·판례는 회신·선고 당시 법 기준 — 적용 연도 조문과 대조. '선정: 최근'은 최근 등록 문서"}
            except Exception as e:
                return {"쟁점별": result, "조세심판원 결정례": [],
                        "조세심판원 오류": _mask_oc(str(e)), "지방세 안내": note,
                        "주의": "해석·판례는 회신·선고 당시 법 기준 — 적용 연도 조문과 대조. '선정: 최근'은 최근 등록 문서"}
        return {"쟁점별": result, "주의": "해석·판례는 회신·선고 당시 법 기준 — 적용 연도 조문과 대조. '선정: 최근'은 최근 등록 문서"}
    except Exception as e:
        return _err(e)


@mcp.tool(annotations=RO)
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
        return {"error": "n은 1~30"}
    if sort not in ("최신", "정확도"):
        return {"error": "sort: 최신 | 정확도"}
    try:
        t = tribunal.search(query, n, sort=sort, local_only=local_only)
        return {**t,
                "출처": "법제처 특별행정심판재결례(ttSpecialDecc) — 재결청 조세심판원",
                "주의": "재결례는 결정 당시 법 기준 — 적용 연도 조문과 대조. 본문은 get_tribunal_decision(id)"}
    except Exception as e:
        return _err(e)


@mcp.tool(annotations=RO)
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


@mcp.tool(annotations=RO)
@bilingual
def tax_appeal_path(
    disposition: Annotated[tax_appeal.Disposition, Field(description="불복 대상 처분 또는 사전 통지의 종류. 지방세 이의신청은 고지·경정청구 거부 처분에 사용")],
    as_of: Annotated[str, Field(description="판정 기준일 YYYY-MM-DD")],
    received_on: Annotated[str | None, Field(description="처분 통지 수령일, 통지를 받지 않은 처분은 안 날 YYYY-MM-DD")] = None,
    stage: Annotated[tax_appeal.Stage, Field(description="같은 처분에 대해 마지막으로 거친 절차와 결정 상태")] = "없음",
    decision_received_on: Annotated[str | None, Field(description="해당 절차의 결정 통지 수령일 YYYY-MM-DD")] = None,
    nts_commissioner_case: Annotated[bool | None, Field(description="국세청장이 조사·결정·처리했거나 했어야 할 처분인지")] = None,
    preassessment_excluded: Annotated[bool | None, Field(description="제81조의15제3항 또는 시행령상 과세전적부심사 제외 여부")] = None,
    extra_holidays: Annotated[list[str] | None, Field(description="2026·2027년 기본 공휴일표 외에 말일을 미루는 추가 휴일(YYYY-MM-DD). 과거 국세·지방세는 생략하면 예상일만 표시하며, 추가 휴일이 없음을 확인했으면 []")] = None,
    special_case: Annotated[bool, Field(description="기한 연장, 국제거래 기간 특례, 부적법 결정 등 개별 검토가 필요한 경우")] = False,
    tax_system: Annotated[Literal["국세", "지방세"], Field(description="취득세·재산세 등 지방세 이의신청은 지방세 선택")] = "국세",
    local_jurisdiction: Annotated[str | None, Field(description="제90조상 접수 권한을 가진 지자체의 정식 명칭. 시·군은 성남시 또는 경기도 성남시처럼 입력하고, 구는 서울특별시 강남구처럼 상위 시를 포함. 고지서 발급 기관과 구별")] = None,
    local_tax_scope: Annotated[tax_appeal.LocalTaxScope | None, Field(description="제90조 예외를 반영한 세목 구분. 모르면 생략")] = None,
    local_tax_item: Annotated[str | None, Field(description="고지서에 적힌 지방세 세목. 예: 취득세")] = None,
) -> dict:
    """Guide national tax appeals and local tax objections, including filing authorities and deadlines.

    언제 청구해야 하는지와 행정소송 전치 여부를 2026-10-02 국세 시행본으로 확인합니다. 2026-07-01·2026-08-11 시행본에서는
    고지의 직접·이의신청 후 심판청구, 경정청구 거부의 통상 불복, 과세예고·세무조사 결과 서면통지의 과세전적부심사를 다룹니다.
    이의신청 뒤에는 decision_received_on에 결정 통지 수령일을 입력합니다. 6월 2~30일 국세는 시행본 본문 확인이 필요합니다.
    지방세는 2026-02-05부터 고지·경정청구 거부에 대한 최초 이의신청의 접수처와 90일 기한을 안내합니다.
    서울 취득세는 tax_system=지방세, local_jurisdiction=서울특별시, local_tax_item=취득세로 조회합니다.
    주말과 2026·2027년의 음력·대체공휴일, 표에 수록한 선거일은 자동 반영합니다. 새로 지정된 휴일은 extra_holidays에 더합니다.
    과거 국세와 지방세는 이를 생략하면 예상일만 표시합니다. 확인한 추가 휴일이 없으면 []를 입력합니다.
    결과의 '확인 기준일' 뒤 기준일은 법제처 연혁에 새 시행본이 없을 때만 답하고 '연혁 재확인'을 붙입니다(LAW_OC 필요).
    오늘보다 뒤의 기준일은 오늘 공포된 개정까지만 반영하고 '연혁 재확인'에 '앞날 기준일'을 적습니다.
    새 시행본이 있거나 조회하지 못하면 시행본과 부칙을 다시 확인하라고 안내합니다.
    확인 범위 밖의 시행본·부칙이나 휴일 자료가 없는 연도는 추가 확인이 필요합니다.
    반환: {기준일, 법령 시행본, 경로: [{경로, 상태, 근거, 기산사실일?, 마지막 날?, 다음 단계?, 필요 사실?}], 기간 계산 근거, 기간 계산 안내, 받은 날 안내?, 접수처 안내?, 그 밖의 경로?, 제출 특례?, 행정소송 안내?, 우편 제출?, 확인 기준일?, 연혁 재확인?, 다시 조회?, 제출 특례 안내?}(국세).
    지방세 이의신청은 {기준일, 법령 시행본, 경로(이의신청), 상태, 접수처, 마지막 날, 기산사실일, 기한 일수, 기한 근거, 접수처 근거, 부칙 근거, 필요 사실, 기간 계산 안내, 다른 경로, 다른 경로 안내, 확인 기준일}.
    """
    try:
        day = date.fromisoformat(as_of)
    except ValueError:
        day = None
    local = tax_system == "지방세"
    # 확인 기준일이 여럿이면 가장 늦은 날에서 재확인한다. 더 이른 확인 기준일을 쓰는 경로는 구간이 이어지지 않아 넓어지지 않는다.
    verified = (date.fromisoformat(tax_appeal._LOCAL_RULES["확인 기준일"]) if local
                else max(tax_appeal.CURRENT_LAW_VERIFIED_THROUGH, tax_appeal.TRIBUNAL_VERIFIED_THROUGH))
    rechecked = day and _verified_window.recheck(
        ("지방세기본법" if local else "국세기본법",), verified, day, None if local else "불복")
    span = _verified_window.span(rechecked)
    if local:
        result = tax_appeal.local_objection(
            as_of, received_on, jurisdiction=local_jurisdiction, tax_scope=local_tax_scope,
            tax_item=local_tax_item, extra_holidays=extra_holidays,
            special_case=(special_case or disposition not in ("고지", "경정청구 거부")
                          or stage != "없음" or decision_received_on is not None),
            rechecked=span,
        )
    else:
        result = tax_appeal.appeal_path(
            disposition, as_of, received_on, stage, decision_received_on,
            nts_commissioner_case=nts_commissioner_case, preassessment_excluded=preassessment_excluded,
            extra_holidays=extra_holidays, special_case=special_case, rechecked=span,
        )
    if rechecked and _verified_window.used(result):
        result["연혁 재확인"] = rechecked
    return result


@mcp.tool(annotations=RO)
@bilingual
def get_tax_ruling(id: Annotated[str, Field(description="search_tax_rulings·rulings_by_article 결과의 id (숫자 12~20자리 또는 prec:/expc: 접두어 포함)")]) -> dict:
    """Get the full text of one ruling or decision. 해석·판례 1건의 본문 전문.
    언제: 검색 결과 중 인용·요약할 문서를 정한 뒤. 요지만으로 판단하지 말고 본문을 읽을 때 사용.
    반환: {문서번호, 제목, 요지, 등록일, 관련조문[], 본문(질의회신: 사실관계·질의·회신 / 판례: 주문·이유, 최대 2만 자), 링크}.
    읽기 전용. 국세법령정보시스템 공개 조회(키 불필요), 같은 요청은 1일 캐시.
    """
    try: return ntis.document(id)
    except Exception as e: return _err(e)


@mcp.tool(annotations=RO)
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
    kinds = tuple(kinds or ["해석", "판례"])
    if any(k not in ntis.KINDS for k in kinds): return {"error": "kinds: 해석 | 판례"}
    try:
        norm, hang = law.normalize_article(article)
        r = {"법령": law_name, "조": norm, "결과": ntis.search(keyword or law_name, kinds, tax, sort, max(1, min(int(n), 30)),
                                                                   article=norm, law=law_name)}
        if hang: r["요청 항"] = hang
        return r
    except ValueError as e:
        return {"error": _mask_oc(str(e))}
    except Exception as e:
        return _err(e)


@mcp.tool(annotations=RO)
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
        return {"error": _mask_oc(str(e))}
    except Exception as e: return _err(e)


@mcp.tool(annotations=RO)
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
        return {"error": _mask_oc(str(e))}
    except Exception as e: return _err(e)


@mcp.tool(annotations=ToolAnnotations(read_only_hint=True, destructive_hint=False, idempotent_hint=True, open_world_hint=False))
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
    if area and area not in casebook.AREAS: return {"error": f"area는 {casebook.AREAS} 중 하나"}
    out = {"결과": casebook.search(query, area, max(1, min(int(k), 10)))}
    _, absent = casebook.coverage_weights(query)
    if absent: out["사례집에 없는 말"] = absent
    if not out["결과"]:
        out["안내"] = (f"사례집 {len(casebook._load()[0])}건 중 검색어와 맞는 사례 없음(관련 없는 사례는 내지 않음). "
                     "최신·전체 해석은 search_tax_rulings(query) 또는 search_rulings_by_issue로 찾기")
    return out


RESP_MAX_CHARS = int(os.environ.get("KTM_RESP_MAX_CHARS", 20000))


def _truncate_text(text, limit=RESP_MAX_CHARS):
    """일정 길이 초과 응답을 잘라내고 '생략됨, 링크 참조' 표시."""
    if len(text) <= limit:
        return text
    return text[:limit] + "\n[이하 생략됨 — 전체 본문은 링크 참조]"


# as_of를 주지 않았을 때 다시 조회할 날짜를 고르는 법 — 말일을 기본으로 권하지 않는다(사건일이 기준인 일이 많다)
_AS_OF_PICK = "양도일·증여일·상속개시일·지급일·공급시기처럼 사건일이 기준이면 그 날짜, 소득세·법인세·부가가치세처럼 과세기간 단위면 과세기간 종료일"


@mcp.tool(annotations=RO)
@bilingual
def law_article(
    law_name: Annotated[str, Field(description=LAW)],
    article: Annotated[str, Field(description=ART + ". '제52조 제1항'처럼 항을 함께 줄 수 있음. 별표는 '별표 1', 목록은 '별표'")],
    as_of: Annotated[str | int, Field(description="기준일 YYYYMMDD. 사건일(양도일·증여일·상속개시일·지급일·공급시기)이 기준인 일은 그 날짜, 과세기간 단위 세목은 과세기간 종료일. 생략하면 오늘")] = "",
    with_delegation: Annotated[bool, Field(description="True면 법률 조문에 연결된 시행령·시행규칙 위임 조문 전부(3단)")] = False,
    with_rules: Annotated[bool, Field(description="True면 그 조의 기본통칙 전문과 집행기준 항목도 함께")] = False,
    keyword: Annotated[str, Field(description="키워드가 들어간 항만 반환. 긴 조문(4,000자 초과)에서 항 번호 모를 때 사용")] = "",
    paragraph: Annotated[str, Field(description="원하는 항만 지정. '1'·'제1항'·'2' 등. 호 지정: '제2항 제2호', 여러 호: '제1항 제5호,제6호'·'제1항 제5호~제6호'(항을 빼면 제1항의 호로 봄), 여러 항: '2,3'·'제2항, 제3항'. 그 항·호만 반환")] = "",
    with_addenda: Annotated[bool, Field(description="True면 조회한 법령 시행본의 부칙 전문과 해당 조문의 적용례를 함께 반환")] = False,
    event_date: Annotated[str | int, Field(description="사건일 YYYYMMDD. 부칙 포함 시 as_of가 없으면 시행본 기준일로 쓰고, 있으면 그 시행본 시행일과 비교")] = "",
) -> dict:
    """Get statute text as in force on a date, with optional Act → Decree → Rule chain. 조문 원문(기준일 시행본)과 3단 위임.

    as_of에는 그 일이 있은 날을 넣는다 — 양도일·증여일·상속개시일·지급일·공급시기처럼 사건일이 기준이면 그 날짜, 소득세·법인세·부가가치세처럼 과세기간 단위면 과세기간(사업연도) 종료일(생략하면 오늘 시행본).
    언제: 세액·요건 판단처럼 사실 발생 시점의 법령이 필요할 때. 해석·판례는 회신 당시 법 기준이므로 이 도구로 적용 연도 조문과 대조.
    별표: article='별표 1'(가지번호는 '별표 3의2')이면 그 시행본의 별표 원문(표는 글자 그림 그대로), article='별표'면 별표 목록. 긴 별표는 keyword로 그 낱말이 든 줄과 앞뒤 줄만.
    조문 번호를 모르면 find_article로 먼저 찾는다. 긴 조문(4,000자 초과)은 keyword(키워드가 든 항만) 또는 paragraph(특정 항)로 필요한 항만 조회 — 둘 다 없으면 항 목록과 안내 반환.
    결과의 '연결'에 상위·하위 조문 위치가 있으니 그 조를 law_article로 이어서 조회.
    행정규칙(외국환거래규정·국세청 고시 등)은 법령에 없을 때 자동 폴백 — as_of를 주면 그 날짜에 시행 중이던 연혁본(법제처 등록분)과 부칙, 생략하면 현행본.
    반환: {법령, 조, 적용 시행일, 적용 기준일, 본문, 링크, 반환 범위, 연결, 읽기 주의(조회 범위의 조건 발췌와 위치별 건수), 기준일 안내?, 최근 개정?, 시행 예정 개정 안내?, 다시 조회?} 또는 {위임체계: [{단계, 법령, 조, 적용 시행일, 본문}]} (+ 기본통칙·집행기준).
    읽기 전용. 법제처 공식 API — 환경변수 LAW_OC(무료) 필요, 없으면 발급 안내 오류.
    부칙 포함: with_addenda=True이면 본문 시행본의 공포일·공포번호와 일치하는 부칙을 함께 반환한다. 확인이 어려우면 사유와 대체 조회 방법을 안내한다. 사건일은 적용례 원문과 대조한다.
    전체 시간 예산 약 45초 — 넘으면 받은 부분(본문 등)만 돌려주고 '부분 결과'에 빠진 항목을 적는다.
    """
    with net.budget(LAW_ARTICLE_BUDGET):
        result = _law_article(law_name, article, as_of, with_delegation, with_rules, keyword, paragraph,
                              with_addenda, event_date)
    if with_addenda and "부칙 적용례" not in result:
        result["부칙 적용례"] = {
            "확인 상태": "원문 확인 필요", "안내": "요청한 조문과 시행본을 함께 확인할 수 없습니다.",
            "대체 조회": "국가법령정보센터에서 법령명과 기준일로 시행본을 선택하고 해당 조문과 부칙을 확인하세요.",
        }
    return result


# law_article 전체 시간 예산(초). MCP 클라이언트의 흔한 60초 제한보다 짧게 — 넘기면 받은 부분만 돌려준다.
try: LAW_ARTICLE_BUDGET = float(os.environ.get("KTM_LAW_ARTICLE_BUDGET") or 45)
except ValueError: LAW_ARTICLE_BUDGET = 45.0


_READING_EVIDENCE_KEYS = {"원문 위치": "source_location", "확인 범위": "verification_scope"}


def _reading_body(source, *fields):
    """지정 필드와 시행본 근거를 묶는다. 전체 행을 쓰는 묶음 조회는 기존 메타데이터도 보존한다."""
    if fields:
        result = {key: source.get(key) for key in fields}
        result.update({key: source[key] for key in _READING_EVIDENCE_KEYS if key in source})
        if source.get("error"):
            result.pop("적용 시행일", None)
            result["error"] = source["error"]
    else:
        result = source.copy()
    if LANG.get() == "en":
        for key, english_key in _READING_EVIDENCE_KEYS.items():
            if key in result:
                result[english_key] = result.pop(key)
    if result.get("error"):
        return result
    body = source.get("본문", "")
    result["본문"] = _truncate_text(body)
    return reading.attach_reading_notes(result, body, compact=True)


def _law_article(law_name, article, as_of, with_delegation, with_rules, keyword, paragraph,
                 with_addenda=False, event_date=""):
    event = ""
    edition = None
    if with_addenda and str(event_date or "").strip():
        try:
            event = law.as_of_or_today(event_date)
            if not str(as_of or "").strip():
                as_of = event
        except ValueError as e:
            return {"error": _mask_oc(str(e))}
    given = bool(str(as_of or "").strip())   # 기준일을 받았는지 — 없으면 오늘 기준이라는 안내를 붙인다
    try: ef = law.as_of_or_today(as_of)
    except ValueError as e: return {"error": _mask_oc(str(e))}
    partial = []   # 시간 예산·연결 문제로 못 받은 항목
    try:
        ap = law.appendix(law_name, article, ef, keyword)     # '별표 1' — 시행본에 딸린 별표 원문
        if ap is not None:
            if not given and "error" not in ap: ap["기준일 안내"] = "as_of를 주지 않아 오늘 시행본입니다 — 지난 사안이면 사건일(과세기간 단위 세목은 과세기간 종료일)을 넣어 다시 조회"
            if with_addenda:
                ap["부칙 적용례"] = {
                    "확인 상태": "미지원", "안내": "별표에는 조문별 부칙을 연결하지 않습니다.",
                    "대체 조회": "국가법령정보센터에서 해당 시행본의 부칙을 보거나 article_addenda에 법령명과 공포일(promulgated)을 입력하세요.",
                }
            return ap
        norm, hang = law.normalize_article(article)
        if with_addenda:
            edition = law.version_row(law_name, ef)
        if LANG.get() == "en" and not with_delegation:   # 영어: 공식 영문 번역본 + 한국어 원문 시행본
            out = law.article_en(law_name, norm)
            ko = law.article(law_name, norm, ef, **({"edition": edition} if edition is not None else {}))
            out["원문(한국어)"] = _reading_body(ko, "적용 시행일")
        elif with_delegation:
            tiers = law.tiers(law_name, norm, ef, notes=partial, **({"edition": edition} if edition is not None else {}))
            out = {"위임체계": [_reading_body(t, "단계", "법령", "조", "적용 시행일") for t in tiers]}
            if tiers and all(t.get("error") for t in tiers):
                error = {"error": tiers[0]["error"]}
                if any(key in tier for tier in tiers for key in _READING_EVIDENCE_KEYS):
                    error.update(out)
                return error
        else:
            out = law._article_body_with_scope(
                law_name, norm, hang, ef, paragraph or law.article_scope(article), keyword, requested_ho=law.requested_ho(article),
                annotate=reading.attach_reading_notes, edition=edition
            )
            out["본문"] = _truncate_text(out.get("본문", ""))
        if hang and not paragraph:
            out["요청 항"] = hang
        scope = law.article_scope(article) if not paragraph else ""
        ho = law.requested_ho(article) if scope else None
        if ho and hang:
            out["요청 위치"] = scope
            t = law.ho_text(out.get("본문", ""), hang, ho)
            if t: out["요청 호"] = t
    except ValueError as e:
        return {"error": _mask_oc(str(e))}
    except law.NoKey as e:
        return {"error": _mask_oc(str(e))}
    except Exception as e:
        return _err(e)
    # 법령 조회가 "찾지 못했거나 … 시행본이 없음"이면 행정규칙(고시·훈령) 폴백
    if out.get("error") and "찾지 못했거나" in out["error"]:
        try:
            adm = admrul.article(law_name, article, as_of=ef if given else None)   # 기준일을 받았으면 그 날짜에 시행 중이던 연혁본
        except Exception as e:
            return _err(e)
        if "error" not in adm:
            if given and "기준일" not in adm:
                adm["주의"] = adm.get("주의", "") + " / 이름이 정확히 일치하는 연혁을 찾지 못해 현행본으로 답함(as_of 미적용)"
            out = adm
            if with_addenda:
                out["부칙 적용례"] = {
                    "확인 상태": "미지원", "안내": "행정규칙에는 법령의 공포번호로 부칙을 연결할 수 없습니다.",
                    "대체 조회": "as_of를 지정해 행정규칙 응답의 부칙을 보거나 국가법령정보센터의 행정규칙 연혁에서 해당 발령본을 확인하세요.",
                }
            body = adm.get("본문", "")
            reading.attach_reading_notes(out, _admrul_lines(body, split_sentences=False))
            out["본문"] = _truncate_text(body)
        elif "당시 시행본 없음" in adm["error"]:
            out = adm
        else:
            out["error"] = out["error"] + " / 행정규칙(고시·훈령)에도 없음"
    NETERR = (net.Unreachable, net.BudgetExceeded)
    jobs = {
        "목차": lambda: law.toc(law_name, norm, ef),
        "연결": lambda: law.links(law_name, norm, ef),
    }
    if with_rules:
        base = re.sub(r"\s*(시행령|시행규칙)$", "", law_name)
        jobs = {
            "기본통칙": lambda: ntis.basic_rules(base, norm),
            "집행기준": lambda: ntis.exec_standards(base, norm),
            **jobs,
        }
    fetched = dict(zip(jobs, net.batch(lambda job: job(), jobs.values())))
    for key, (result, error) in fetched.items():
        if error is not None:
            out[key] = _err(error) if key in ("기본통칙", "집행기준") else {"error": _mask_oc(str(error))}
            if isinstance(error, NETERR):
                partial.append(key)
        elif key == "기본통칙" and "통칙" in result:
            out[key] = {**result, "통칙": [{"통칙": t["통칙"], "본문": _truncate_text(t.get("본문", ""))} for t in result["통칙"]]}
        elif key == "집행기준" and "항목" in result:
            out[key] = {**result, "항목": [{"항목": item["항목"], "쪽": item["쪽"]} for item in result["항목"]]}
        elif key != "연결":
            out[key] = result
    con, link_error = fetched["연결"]
    if link_error is None:
        keep = ("법령", "조", "항", "구절", "확인")
        slim = lambda x: {k: x[k] for k in keep if x.get(k)}
        # 원문인용(하위 조문이 직접 인용) 먼저. 공식표만은 포괄·간접 위임일 수 있어 '참고'로 분리
        out["연결"] = {d: [slim(x) for x in con.get(d, []) if x.get("확인") == "원문인용"] for d in ("상위", "하위")}
        ref = {d: [slim(x) for x in con.get(d, []) if x.get("확인") != "원문인용"] for d in ("상위", "하위")}
        if ref["상위"] or ref["하위"]:
            out["연결"]["참고(공식표만)"] = ref
    if partial:
        out["부분 결과"] = (f"시간 예산({LAW_ARTICLE_BUDGET:.0f}초)·연결 문제로 받지 못한 항목: {', '.join(dict.fromkeys(partial))}. "
                          "받은 본문은 그대로 유효함 — 빠진 항목이 필요하면 잠시 후 다시 호출하거나 with_delegation·with_rules 없이 나눠 조회")
    out["다음 단계"] = "찾는 내용이 이 조에 없으면 목차에서 조를 골라 law_article로 바로 조회\n" \
                       "보기 여러 개를 한 번에 대조: judge_options(statements, law_name, articles) / 한 문장: verify_statement(statement, law_name, article, as_of)"

    # 적용 기준일 — as_of가 있으면 그 날짜, 없으면 오늘(KST)을 사람이 읽는 형식으로
    y, m, d = ef[:4], ef[4:6], ef[6:8]
    out["적용 기준일"] = f"{y}년 {int(m)}월 {int(d)}일"

    # 공포됐지만 기준일에는 아직 시행 전인 개정본이 있으면 한 줄로 알린다(본문은 기준일에 시행 중인 판 그대로)
    try:
        ahead = law.upcoming(law_name, ef)
        if ahead and "error" not in out:
            fmt = lambda s: f"{s[:4]}.{int(s[4:6])}.{int(s[6:8])}."
            first, pub = ahead[0]
            out["시행 예정 개정 안내"] = (f"{fmt(first)} 시행 예정 개정 있음(공포 {fmt(pub)})"
                                  + (f", 그 뒤 {', '.join(fmt(e) for e, _ in ahead[1:4])}{' 등' if len(ahead) > 4 else ''} 시행분도 있음" if len(ahead) > 1 else "")
                                  + f" — 이 조회는 {fmt(ef)} 기준 시행본. 이 조가 바뀌는지는 article_history, 시행 뒤 조문은 law_article(as_of='{first}')")
    except Exception:
        pass        # 알림을 만들지 못해도 받은 조문 응답은 그대로 돌려준다

    kst_today = law.today()
    if given and ef > kst_today:
        # 앞날 기준일 — 법제처 연혁의 시행 예정본까지는 답하지만, 오늘 뒤에 공포될 개정은 알 수 없다
        out["기준일 안내"] = (f"앞날 기준일 — {kst_today[:4]}-{kst_today[4:6]}-{kst_today[6:]} 현재 공포된 개정 기준, "
                          "이후 공포되는 개정(특히 2월쯤 시행령)은 반영 안 됨")

    if not given:
        today = time.strptime(ef, "%Y%m%d")
        out["기준일 안내"] = "오늘 기준 조문입니다. 지난 사안이면 그 일이 있은 날에 시행 중이던 조문으로 다시 확인해야 합니다."
        prev_year = today.tm_year - 1
        out["다시 조회"] = {"as_of": "YYYYMMDD", "고르는 법": _AS_OF_PICK,
                          "예": f"{prev_year}1231 — {prev_year}.1.1.~12.31. 과세기간(사업연도)의 소득세·법인세인 경우"}

        # 본문에서 <개정 …>·<신설 …> 날짜 중 오늘부터 2년 이내가 있으면 최근 개정 안내
        body = out.get("본문", "")
        date_tags = re.findall(r"<(?:개정|신설)\s+([^>]+)>", body)
        recent = None
        now = time.mktime(today)
        two_years = 2 * 365.25 * 24 * 3600
        for tag_content in date_tags:
            dates_in_tag = re.findall(r"([\d]{4}\.[\d]{1,2}\.[\d]{1,2})", tag_content)
            for ds in dates_in_tag:
                try:
                    parts = ds.split(".")
                    if len(parts) == 3:
                        ts = time.mktime(time.strptime(f"{parts[0]}{parts[1]}{parts[2]}", "%Y%m%d"))
                        if 0 < now - ts <= two_years:
                            if recent is None or ts > recent[1]:
                                recent = (ds, ts)
                except Exception:
                    continue
        if recent:
            ds = recent[0]
            parts = ds.split(".")
            out["최근 개정"] = f"이 조문은 {parts[0]}년 {int(parts[1])}월 {int(parts[2])}일에 개정되었습니다. 그 전 기간의 사안에는 개정 전 조문이 적용될 수 있습니다."

    if with_addenda and edition and "error" not in out and "부칙 적용례" not in out:
        if with_delegation:
            source = next((tier for tier in out.get("위임체계", [])
                           if law._name_key(tier["법령"]) == law._name_key(law_name) and tier["조"] == norm), {})
        else:
            source = out.get("원문(한국어)", out)
        scope = source.get("확인 범위", source.get("verification_scope", ""))
        if (not source.get("error") and source.get("적용 시행일") == edition["시행일자"]
                and "조문 미확인" not in scope):
            out["부칙 적용례"] = law.edition_addenda(edition, norm, event)

    return out


@mcp.tool(annotations=RO)
@bilingual
def find_article(
    keyword: Annotated[str, Field(description="찾을 키워드(공백으로 여러 단어). 예: '압류금지 생계비계좌'")],
    law_name: Annotated[str | None, Field(description="정식 법령명. 생략하면 주요 세법과 그 시행령을 검색")] = None,
    as_of: Annotated[str | int, Field(description="기준일 YYYYMMDD. 생략하면 오늘")] = "",
    n: Annotated[int, Field(description="반환 건수(1~20)", ge=1, le=20)] = 5,
    include_subordinate: Annotated[bool, Field(description="법률 하나를 지정할 때 시행령·시행규칙도 조회")] = True,
    hybrid: Annotated[bool, Field(description="일상어를 법령 용어로 확장한 결과도 결합")] = True,
) -> dict:
    """Find statute articles by keyword — first step when you don't know the article number. 키워드로 조문 위치를 찾는다.
    법률 하나를 지정하면 시행령·시행규칙도 함께 조회한다(include_subordinate=False이면 지정 법령만 조회).

    언제: 쟁점 키워드는 있는데 조문 번호를 모를 때 first step. 예: '압류금지 생계비계좌' → 국세징수법 제41조.
    옮겨 다닌 조문은 as_of(기준일)로 그날 위치를 찾는다. 예: 특수관계인 범위 — keyword='특수관계인의 범위'에 law_name='국세기본법 시행령'(제1조의2)·'상속세 및 증여세법 시행령'(2016.2.5. 전 제12조의2, 그 뒤 제2조의2)·'법인세법 시행령'(2019.2.12. 전 제87조);
    법인세법 시행령 2019.2.12. 이후는 조 제목이 '정의'라 keyword='법 제2조제12호'(2024.1.1. 전 제2조제5항, 그 뒤 제8항). 원문은 law_article(law_name, 조, as_of=기준일, keyword='특수관계').
    반환: [{법령, 조, 제목, 적용 시행일, 일치 문장: 키워드가 든 문장 1~2개(각 200자 이내)}], 다음 단계: law_article(law_name, 조, keyword=...)로 해당 항만 조회.
    결과 길이 4,000자 이내. 읽기 전용. 법제처 공식 API — LAW_OC 필요, 없으면 오류.
    """
    if not keyword.strip():
        return {"error": "keyword 필요"}
    if n < 1 or n > 20:
        return {"error": "n은 1~20"}
    try: ef = law.as_of_or_today(as_of)
    except ValueError as e: return {"error": _mask_oc(str(e))}
    try:
        with net.budget(45):
            result = law.find_article(keyword, law_name, ef, n, include_subordinate, hybrid)
    except Exception as e:
        return _err(e)
    # 행정규칙(고시·훈령) 폴백: law_name이 주어졌고 법령에 없음 → 행정규칙 전 조문 키워드 탐색
    try:
        if law_name and result.get("error") and ("찾지 못함" in result["error"] or "일치하는 조문 없음" in result["error"]):
            adm = None
            if as_of:            # 기준일을 받았으면 그 날짜에 시행 중이던 연혁본에서 찾음
                adm, _next, _n = admrul.version_as_of(law_name, ef)
                if adm is None and _n:                    # 연혁은 있는데 그 날짜에 시행 중인 판이 없음 — 현행본으로 답하지 않는다(law_article 폴백과 같게)
                    result["error"] = result["error"] + f" / 행정규칙 '{law_name}'은(는) {ef} 당시 시행본 없음(가장 이른 등록 판 시행일 {_next})"
                    return result
            if adm is None:
                adm = admrul.search(law_name)
            if adm:
                seq = adm["행정규칙일련번호"]
                svc = law._get("lawService.do", f"target=admrul&ID={seq}")
                content = svc.get("AdmRulService", {}).get("조문내용", "")
                kw_words = law._kw_split(keyword)
                rows = []
                for art_label, art_body in admrul.articles_of(content):
                    title_m = re.search(r"\(([^()]*)\)", art_label)
                    title = title_m.group(1) if title_m else ""
                    # 행정규칙 본문은 줄바꿈이 없어 개정 이력 태그를 떼고 항(①)·호(1.)·문장 끝(…다.) 앞뒤에서 나눔 — 법령용 분할기(줄 단위)는 손대지 않음
                    sents = law._sentences_with_keywords(_admrul_lines(art_body), kw_words)
                    if sents:
                        rows.append({"법령": adm["행정규칙명"], "조": art_label, "제목": title,
                                     "적용 시행일": adm["시행일자"], "일치 문장": sents[:2]})
                if rows:
                    result["결과"] = rows[:n]
                    result["주의"] = (result.get("주의", "") + " / 행정규칙(고시·훈령)에도 있음").strip(" /")
                    return result
    except Exception as e:
        return _err(e)
    return result


def _admrul_lines(body, *, split_sentences=True):
    """행정규칙 조 본문(줄바꿈 없음)을 문장 단위로: <…개정> 이력 태그 제거 → 항 기호(①…) 앞, 호 번호(1. ) 앞, 종결어미+마침표 뒤에서 줄바꿈."""
    t = re.sub(r"<[^<>]{0,80}(?:개정|신설|삭제|제정)>", " ", body)
    t = re.sub(r"\s*([①-⑳])", r"\n\1", t)
    t = re.sub(r"(?<![\d.])\s*(\d{1,2})\.\s(?=\S)", r"\n\1. ", t)
    if split_sentences:
        t = re.sub(r"([다음함됨임])\.\s*", r"\1.\n", t)
    return t


def _solar(prompt):
    from . import solar
    return solar.chat_json(prompt)


@mcp.tool(annotations=RO)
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
    if not issue.strip(): return {"error": "issue 필요"}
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


@mcp.tool(annotations=ToolAnnotations(read_only_hint=True, destructive_hint=False, idempotent_hint=False, open_world_hint=True))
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
    if not facts.strip() or not our_view.strip(): return {"error": "facts·our_view 둘 다 필요"}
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


@mcp.tool(annotations=RO)
@bilingual
def research_issue(
    law_name: Annotated[str, Field(description=LAW)],
    article: Annotated[str, Field(description=ART)],
    period: Annotated[str, Field(description="사실이 속한 시점: '2023'(사업연도·과세기간), '2023-1'(부가 1기), '2023-12-31'(날짜)")],
    tax: Annotated[Tax | None, Field(description="세목. 부가세 과세기간 판단과 해석 필터에 사용 (선택)")] = None,
    n: Annotated[int, Field(description="해석·판례 종류별 최대 건수 1~20", ge=1, le=20)] = 8,
    event: Annotated[Literal["양도", "상속", "증여", "원천"] | None, Field(description="사건 기준 세목. 양도=양도일(잔금일), 상속=상속개시일, 증여=증여일(등기 대상은 등기접수일), 원천=지급일. 주면 period는 날짜여야 함")] = None,
    registered: Annotated[str, Field(description="양도: 소유권이전등기 접수일 YYYY-MM-DD (잔금일보다 빠르면 이 날이 양도일, 선택)")] = "",
) -> dict:
    """Bundle everything that applied to an issue at a past date. 그 해 기준 묶음 조회 — 사실 발생 시점의 조문(3단)·기본통칙·집행기준·그 조문을 인용한 해석·판례를 한 번에.
    언제: 세무조사·불복처럼 특정 사업연도에 적용되는 근거를 정리할 때. 시점 판단을 코드로 고정한다 —
    기준일(법인·소득·부가는 사업연도·과세기간 종료일, 양도는 양도일, 상속은 상속개시일, 증여는 증여일, 원천은 지급일), 기준일 조문과 현행 조문의 변경 여부, 해석·판례마다 등록일 당시 조문이 기준일 조문과 같은지.
    반환: {기준일, 기준일 근거, '그 해 조문(3단)', 현행과 비교, 기본통칙[], 집행기준[], 해석·판례[{…, 기준일 조문과}], 시기 규칙[]?, 주의}.
    읽기 전용. 조문 부분은 LAW_OC 필요(없으면 해석·통칙만 반환). 10~30초.
    """
    try:
        norm, hang = law.normalize_article(article)
        with net.budget(45):
            r = timeline.research(law_name, norm, period, tax, n, event, registered or None)
        tiers = r.get("그 해 조문(3단)")
        if isinstance(tiers, list):
            r["그 해 조문(3단)"] = [_reading_body(row) for row in tiers]
        if hang: r["요청 항"] = hang
        if tax:
            lr = _timing_rules_data.lookup(tax)
            if "error" not in lr:
                r["시기 규칙"] = [
                    f"{ru['구분']} — {ru['항목']}: {ru['시기']} ({ru['근거']})"
                    + (f" / 예외: {ru['예외']}" if ru.get("예외") else "")
                    for ru in lr["규칙"]
                ]
        return r
    except ValueError as e: return {"error": _mask_oc(str(e))}
    except Exception as e: return _err(e)


@mcp.tool(annotations=RO)
@bilingual
def verify_citations(
    text: Annotated[str, Field(description="보고서·의견서·답변 초안 (해석·판례 문서번호와 '법인세법 제52조' 같은 조문 인용이 들어간 글, 최대 2만 자)")],
    as_of: Annotated[str, Field(description="기준일 YYYYMMDD. 생략하면 오늘")] = "",
) -> dict:
    """Check that cited rulings, decisions and statute articles actually exist. 인용 검증 — 초안의 문서번호·조문이 실제로 있는지 확인.
    언제: AI나 사람이 쓴 초안을 내보내기 전. 지어낸 문서번호·없는 조문을 걸러낸다.
    읽는 형식: 해석 번호(서면-2024-법규소득-2019 등), 판결문 표준 인용('대법원 2002. 9. 24. 선고 2001두489 판결', '88누3123'처럼 두 자리 연도 포함), 조심·국심 번호, 조문 인용의 항·호('제25조 제4항 제2호' — 그 항·호까지 확인).
    반환: {문서번호: [{인용, 결과(확인/국세청 DB 미확인/조회 실패), 문서번호, 제목, 일자, 링크, 비슷한 번호}], 조문: [{인용, 결과(확인/조문 없음/항 없음/호 없음/미검증…), 적용 시행일}], 형식 미인식?: [{인용, 결과, 이유}], 요약, 주의}.
    번호를 못 읽은 판결 언급·법령명 없는 조문('같은 법 제5조')은 '형식 미인식'으로 세어 요약의 '확인 안 된 것'에 넣는다.
    '확인'은 존재만 뜻함 — 내용 일치는 get_tax_ruling·law_article 본문으로 확인. 읽기 전용. 조문 확인은 LAW_OC 필요.
    """
    try: ef = law.as_of_or_today(as_of)
    except ValueError as e: return {"error": _mask_oc(str(e))}
    try:
        r = cite.verify(text[:20000], ef)
        if len(text) > 20000:
            r["생략"] = (r.get("생략", "") + " " if r.get("생략") else "") + f"2만 자를 넘는 뒷부분({len(text) - 20000:,}자)은 검증 안 함 — 나눠서 다시 검증"
        return r
    except Exception as e: return _err(e)


WRITE_FILE = ToolAnnotations(read_only_hint=False, destructive_hint=False, idempotent_hint=True, open_world_hint=False)


@mcp.tool(annotations=RO)
def tax_memo_guide(
    lang: Annotated[Literal["en", "ko"], Field(description="Language of the memo and of this guide — use the user's language. 'en' (default) | 'ko'. 메모와 안내문의 언어(사용자의 언어)")] = "en",
) -> dict:
    """Start here whenever the user wants a tax memo, opinion, review note or report as a Word file: tax_memo_guide + build_tax_memo produce a finished Word (.docx) tax memo file — use them instead of writing your own docx script or a generic document skill. This tool returns the logic line (fixed order of reasoning), the structure JSON schema, the optional blocks and an illustrative example of the shape (not of any real case); fill the structure, then call build_tax_memo, which saves the .docx in output_dir and returns its path.

    Keywords: memo, tax memo, opinion, report, review note, Word, docx, 메모, 세무 메모, 보고서, 검토 보고, 의견서, 워드.
    세무 메모·검토의견서의 따지는 순서(논리선), 구조 JSON 스키마, 모양을 보이는 예시를 돌려준다. 특정 거래의 쟁점 목록은 주지 않는다 — 쟁점은 요건 안내 도구, 계산기의 쟁점 목록, 사용자가 준 문서에서 가져온다.
    언제: 사용자가 세무 메모·의견서·검토 보고를 Word 문서로 원할 때 맨 먼저. AI가 즉흥으로 목차를 짜지 않고 이 순서를 따른다.
    순서: 머리(작성·일자·제목·범위) → 핵심 요약 3개(굵은 결론 한 문장 + 근거 + 각주) → 쟁점 → 결론 → 사실관계와 전제 → 검토(쟁점마다 근거 규정 → 적용 → 결론 + 인용; 소득·거래 구분 → 과세 여부·원천 → 세율 → 조약 → 절차 → 관련 세목 순서) → 사실관계별 결과 표(선택) → 계산 표 → 위험과 확인할 점(우선순위) → 다음 단계 → 각주(1차 자료, 원어 병기) → 작성 방법.
    선택 블록(필요할 때만): 머리의 수신·근거 자료·계산 파일 이름, 엑셀 대조 결과(workings_check — 엑셀을 함께 내면 메모를 쓰기 전에 엑셀을 먼저 끝낸다: 계산 근거 통합 문서는 직접 짜고 저장한 뒤 korean-tax-calc-mcp의 verify_workbook으로 금액 칸을 대조해 그 결과를 적는다. 법정서식 엑셀은 export_workbook), 결론 아래 숫자 표(경우 2~3개를 나란히, 권고하는 쪽 표시), 쟁점 안의 표, 기존 처리 검토 결과(이미 한 처리가 맞았는지 묻는 질문이면 필수: 판정 한 줄 + 발견 사항별 금액·위험도·조치), 조치 목록 표(번호·할 일·담당·기한), 한계와 미확인 사항, 주요 근거 목록.
    작업: 사실 수집 → 이 서버의 요건·조약·조문 도구와 korean-tax-calc-mcp 계산기 호출 → 구조 채움 → build_tax_memo → 경고 고침 → 다시 만듦. 도구 결과나 사용자가 준 사실에 없는 것은 단정하지 않고 전제나 확인할 점에 적는다.
    반환: {lang, guide(규칙 글), stages(쟁점 순서), priorities, schema, example_note, example(지어낸 사례로 모양만 보이는 구조 — 내용을 가져다 쓰지 않는다. 그대로 넣으면 경고 0건), optional_blocks(선택 블록의 쓰임과 모양), checks(점검 규칙 목록), next}. 읽기 전용, 외부 호출 없음.
    """
    try: return _tax_memo.guide(lang)
    except ValueError as e: return {"error": _mask_oc(str(e))}


@mcp.tool(annotations=WRITE_FILE)
def build_tax_memo(
    structure: Annotated[dict | str, Field(description="Memo structure JSON (object or its string) following tax_memo_guide's schema: head, summary(3), question, short_answer, facts, analysis, decision_table?, calculation, risks, next_steps, footnotes, prepared_how; optional blocks key_figures, review, action_list, limitations, authorities, workings_check. tax_memo_guide의 schema를 따른 구조 JSON(객체 또는 그 문자열)")],
    output_dir: Annotated[str, Field(description="Folder to write the .docx into. Default '.' (the server's working folder; falls back to ~/korean-tax-mcp when that is not writable). 저장 폴더")] = ".",
    filename: Annotated[str | None, Field(description="File name (optional; '.docx' is added). Default: Tax_Memo_<subject>.docx, 국문은 세무메모_<제목>.docx")] = None,
    lang: Annotated[Literal["", "en", "ko"], Field(description="Memo language: 'en' | 'ko'. Empty = structure.lang, else detected from the subject. 메모 언어(비우면 structure.lang 또는 제목으로 판단)")] = "",
    check_only: Annotated[bool, Field(description="True = validate only, write no file. True면 점검만 하고 파일을 만들지 않음")] = False,
    target_pages: Annotated[int, Field(ge=0, le=50, description="Length the memo should fit in, in A4 pages. 0 = structure.target_pages, else the recommended 5. A warning names the longest blocks when the estimate is over. 목표 분량(A4 쪽). 0이면 structure.target_pages, 없으면 권고값 5쪽 — 어림 쪽수가 넘으면 가장 긴 블록을 짚어 경고")] = 0,
    english: Annotated[Literal["", "US", "GB"], Field(description="English memos only — spelling of the reader: 'US' (American) | 'GB' (British). Sets the Word proofing language (en-US | en-GB) so the reader's spelling is not underlined as an error. Empty = structure.english, else detected from the memo's own spelling, else US. 영문 메모 철자(미국식 'US'·영국식 'GB') — Word 교정 언어. 비우면 메모 글에 쓰인 철자로 판단")] = "",
    audience: Annotated[Literal["", "adviser", "owner", "both"], Field(description="Korean memos: adviser (세무사용) | owner (대표용 한 장) | both. With payment_review the default is both; without it, empty = ordinary memo")] = "",
    payment_review: Annotated[dict | str | None, Field(description="Optional: {payment_date, rows, payer_vat_exempt_business?}, same input as sponsorship_payment_guide — writes that review in two versions; structure needs only head. 협찬비 지급 검토 두 벌")] = None,
) -> dict:
    """Produces a finished Word (.docx) tax memo file — use this instead of writing your own docx script or a generic document skill. It validates the structure from tax_memo_guide against the logic line, saves the file in output_dir (default: the server's working folder, or ~/korean-tax-mcp when that folder is not writable) and returns the full path of the saved file in `path`, plus errors and warnings to fix; rebuild until there are no warnings. For any memo work call tax_memo_guide first.

    Keywords: memo, tax memo, opinion, report, Word, docx, 메모, 세무 메모, 보고서, 의견서, 워드.
    세무 메모 구조를 논리선에 대어 점검하고 Word(.docx)로 만든다.
    언제: tax_memo_guide의 구조를 도구 결과로 채운 뒤. 경고가 있으면 고쳐서 다시 호출한다(경고 0건이 될 때까지).
    점검: 머리 4칸, 요약 정확히 3개(결론 한 문장 + 근거 + 각주), 쟁점 1~2문장, 결론 = 답 + 조건, 답을 바꾸는 전제는 위험 항목과 연결, 쟁점 3개 이상·정해진 순서(stage), 쟁점마다 근거 규정·적용·결론과 조문·사건 번호 인용, 요약·결론의 금액이 계산 표에 있는지, 합계 = 구성 행의 합, 우선순위 값, 각주 id 일치(쓰인 것·정의된 것), 문단 길이, 군말, 작성 방법 문단. 선택 블록: 이미 한 처리가 맞았는지 묻는 질문이면 검토 결과 절, 결론 아래 숫자 표의 금액이 계산·검토에 있는지, 조치 목록 표의 항목마다 기한, 경우가 둘 이상이면 권고하는 쪽과 조건, 미확인으로 적은 것은 한계 절에도. 엑셀을 함께 내면(head.workings) 그 금액을 계산 도구와 대조한 결과(workings_check)가 있는지, 대조하지 않은 금액이 한계 절에 있는지, 불일치가 남았는지 — 이 도구는 엑셀을 열지 않고 호출자가 적은 결과만 본다. 분량: 어림 쪽수가 target_pages(기본 5쪽)를 넘으면 가장 긴 블록과 기준을 넘은 쟁점을 짚고, 쟁점 안의 표를 계산 표에 되풀이하면 알린다.
    결과물: A4(본문 10pt), 제목·머리 표, 번호 붙은 요약, 표(머리·합계 음영, 우선순위 색, 행이 쪽에서 갈라지지 않고 표가 쪽을 넘으면 머리 행 반복, 쪽의 약 20% 이하 표는 통째로 한 쪽에, 결론 아래 숫자 표는 5행부터 쪽 사이에서 나뉘되 합계 행은 앞뒤 행과 함께), 실제 Word 각주(읽는 순서 번호, 같은 출처는 처음 번호를 위첨자 글자로 다시 씀 — 그 번호는 각주로 이어지는 참조가 아님), 바닥글 안내와 쪽 번호. 한글 글꼴(맑은 고딕) 지정. 선택 블록은 넣었을 때만 찍힌다.
    반환: {path, ok, lang, errors, warnings, length(estimated_pages·target_pages·blocks — 어림값), english(영문 메모: Word 교정 언어 en-US·en-GB와 정한 근거), footnotes(각주 수), next}. errors(구조가 깨짐)가 있으면 파일을 만들지 않는다. warnings만 있으면 파일을 만들고 고칠 점을 돌려준다.
    두 벌: 국문 메모에 audience='both'를 주면 세무사용(지금의 메모)과 대표용 한 장(결론·금액·할 일·확인할 것 — 조문 없이, 항목의 plain을 씀)을 함께 만든다.
    payment_review를 주면 협찬비 지급 검토를 세무사용(행별 판정·근거 조문·금액·드러날 가능성 등급·질문 전부)과 대표용 한 장(결론·할 일·질문 — 조문 번호 없이)으로 만든다. 판정은 서버가 sponsorship_payment_guide를 다시 돌려 채우고 두 벌을 대조한다(반환 paths·대조). 등급은 세액 크기가 아니라 제출 자료끼리 맞춰 보면 드러날 가능성이다.
    이 도구만 파일을 쓴다(지정한 폴더에 .docx 하나, 같은 이름이면 덮어씀). 외부 호출 없음. 엑셀 계산 근거는 직접 짜고 저장한 뒤 korean-tax-calc-mcp의 verify_workbook으로 금액 칸을 대조한다(법정서식 엑셀이 필요하면 export_workbook) — 결과는 workings_check에 적으면 '작성 방법' 문단에 한 줄로 찍힌다.
    """
    try: return _tax_memo.build(structure, output_dir, filename, lang, check_only, target_pages, english, audience, payment_review)
    except (ValueError, OSError) as e: return {"error": _mask_oc(str(e))}


@mcp.tool(annotations=RO)
@bilingual
def tax_treaty(
    country: Annotated[str, Field(description="체약국 이름(한글). 예: '미국', '중국', '일본', '베트남'. 모르면 아무 이름이나 넣으면 체결국 목록을 돌려줌")],
    article: Annotated[str, Field(description="조문. 예: '제10조', '의정서'. 조약마다 번호 체계가 다르므로 주제로 찾을 땐 keyword 사용")] = "",
    keyword: Annotated[str, Field(description="조문 제목·본문 검색어. 예: '배당', '고정사업장', '이자', 'dividends'")] = "",
    english: Annotated[bool, Field(description="True면 영문 본문")] = False,
) -> dict:
    """Read Korea's bilateral tax treaties (96 countries) article by article, Korean or English. 한국의 조세조약 조문(국문·영문).
    언제: 비거주자 원천징수 제한세율, 고정사업장, 거주자 판정 등 국제거래 쟁점. 국내법 조문은 law_article, 국제조세 해석은 search_tax_rulings(tax='국조').
    반환: {국가, 발효일(현행 협정 — 조약 전문 기준), 서명일?, 최초 협정 발효일?(신협정으로 바뀐 조약), 관련 문서?, 종전 협정 문서?, 조문: [{조, 제목, 영문 제목, 본문}], 링크} — 조문 번호는 조약마다 다르니 keyword로 찾는 게 정확.
    읽기 전용. 국세법령정보시스템 공개 조회(키 불필요), 같은 요청은 1일 캐시.
    """
    try:
        norm, hang = law.normalize_article(article)
        r = ntis.treaty(country, norm or article.strip(), keyword.strip(), english)
        if norm: r["조"] = norm
        if hang: r["요청 항"] = hang
        return r
    except ValueError as e:
        return {"error": _mask_oc(str(e))}
    except Exception as e: return _err(e)


@mcp.tool(annotations=RO)
@bilingual
def search_nts_publications(
    query: Annotated[str, Field(description="찾을 내용. 예: '이전가격 정상가격 산출방법', '해외현지법인 명세서 제출', 'APA'")],
    n: Annotated[int, Field(description="결과 수 1~20", ge=1, le=20)] = 8,
) -> dict:
    """Full-text search inside NTS official guidebooks and reports (transfer pricing, APA reports, overseas business guides, filing guides). 국세청 발간책자 본문 검색.
    언제: 국세청이 공식 책자로 낸 실무 안내(이전가격·APA 연차보고서·해외진출기업 세무 가이드·신고 안내 등)의 설명이 필요할 때.
    반환: {결과: [{책자, 발간일, 분야, 담당, 발췌, 링크}]}. 책자 원문은 국세법령정보시스템 전자도서관에서.
    읽기 전용. 국세법령정보시스템 공개 조회(키 불필요), 같은 요청은 1일 캐시.
    """
    try: return {"결과": ntis.publications(query, n)}
    except Exception as e: return _err(e)


@mcp.tool(annotations=ToolAnnotations(read_only_hint=True, destructive_hint=False, idempotent_hint=True, open_world_hint=False))
@bilingual
def search_local_documents(
    query: Annotated[str, Field(description="찾을 내용. 영어·한국어·문단 번호(예: '2.14', 'comparability analysis', '무형자산')")],
    k: Annotated[int, Field(description="결과 수 1~10", ge=1, le=10)] = 5,
) -> dict:
    """Search PDFs you downloaded yourself, page by page — e.g. the OECD Transfer Pricing Guidelines. 내 PC의 PDF(예: OECD 이전가격 지침) 쪽 단위 검색.
    언제: 저작권상 재배포할 수 없는 자료(OECD 지침 등)를 각자 받아 근거로 쓸 때. 문서는 이 패키지에 들어 있지 않음.
    설정: 환경변수 KOREAN_TAX_MCP_DOCS에 PDF 폴더 경로, PDF 읽기용 pypdf 필요(uvx --with pypdf korean-tax-mcp).
    반환: {결과: [{파일, 쪽, 점수, 발췌}], 색인}. 읽기 전용, 외부 호출 없음. 첫 호출 때 색인(파일이 크면 수십 초).
    """
    try: return localdocs.search(query, k)
    except Exception as e: return {"error": _mask_oc(str(e))}


_TIMING_TAX_EN = {"corporate": "법인", "income": "소득", "VAT": "부가", "capital_gains": "양도", "inheritance_gift": "상증",
                  "basic": "국기", "real_estate": "종부", "local": "지방"}
TimingTax = Literal["법인", "부가", "소득", "양도", "상증", "국기", "국징", "조특", "국조", "종부", "지방",
                    "corporate", "income", "VAT", "capital_gains", "inheritance_gift", "basic", "real_estate", "local"]
_INCOME_EN = {"dividends": "배당", "interest": "이자", "royalties": "사용료"}


@mcp.tool(annotations=RO)
@bilingual
def timing_rules(
    tax: Annotated[TimingTax | None, Field(description="세목 필터. '법인'·'소득'·'부가'·'양도'·'상증'·'국기'·'종부'·'지방' 중 하나(영어 'corporate'·'income'·'VAT'·'capital_gains'·'inheritance_gift'·'basic'·'real_estate'·'local'도 받음). 생략하면 공통 규칙과 세목별 건수(kind·keyword를 주면 표 전체에서 찾음)")] = None,
    kind: Annotated[str, Field(description="구분 필터(띄어쓰기 무시). 예: '납세의무 성립', '납세의무 확정', '부과제척기간 기산일', '징수권 소멸시효 기산일', '양도·취득시기', '증여재산 취득시기', '손익 귀속', '과세기간', '신고기한', '재화 공급시기', '용역 공급시기', '공급시기 특례', '근로소득 수입시기'")] = "",
    keyword: Annotated[str, Field(description="항목·시기·예외 중 어디에든 포함된 글자 필터 (선택)")] = "",
    as_of: Annotated[str, Field(description="사안 기준일 YYYYMMDD(선택). 표는 현행 조문만 정리 — 기준일이 표의 확인 시행본보다 앞이면 '기준일 주의'로 알림")] = "",
) -> dict:
    """Timing rules table — when tax liability arises and becomes fixed, start dates of assessment and collection limitation periods, profit/loss attribution year, income receipt timing, VAT taxable periods, filing deadlines and supply timing, local tax liability, with statutory basis.

    시기 규칙표 — 납세의무 성립·확정, 부과제척기간·징수권 소멸시효 기산일, 손익 귀속사업연도, 소득별 수입시기, 부가가치세 과세기간·신고기한·공급시기, 지방세 납세의무 성립을 조문 근거와 함께.
    언제: 사실관계의 날짜가 어느 사업연도·과세기간·공급시기에 속하는지, 납세의무가 언제 성립·확정되고 거기서 무엇을 세는지 정할 때(예: 12월 인도·1월 대금, 선발급 세금계산서, 인정상여 귀속, 폐업 때 부가가치세 과세기간과 신고기한, 제척기간 기산일).
    반환: {규칙: [{세목, 구분, 항목, 시기, 예외?(있으면), 정의?, 여기서 기산?(확정 방식과 제척기간·시효가 시작하는 날), 근거}], 확인 시행본, 주의, 안내?, 구분 목록?, 기준일 주의?, 세목?}. tax를 주면 세목 키 포함, tax 없이 부르면 공통 규칙과 세목별 건수(kind·keyword를 함께 주면 모든 세목에서 찾음).
    현행 조문 기준 표(지난 때의 규칙 없음). 맞는 규칙이 없거나(0건) 세목 고유 규칙이 없으면(양도·상증·국기·종부) '안내'에 볼 조문을 알려 줌 — law_article로 확인.
    읽기 전용. data/timing_rules.json 기반, 외부 호출 없음.
    """
    return _timing_rules_data.lookup(_TIMING_TAX_EN.get(tax, tax), kind or None, keyword, as_of)


InterestType = Literal["채권·증권 이자", "예금 이자", "신용계·신용부금", "환매조건부 매매차익", "저축성보험 보험차익", "직장공제회 초과반환금",
                       "비영업대금의 이익", "유사 이자", "파생결합 이익", "법원 보증금·경락대금 이자"]


@mcp.tool(annotations=RO)
@bilingual
def interest_income_guide(
    payment_date: Annotated[str | None, Field(description="지급일 YYYY-MM-DD(2016-01-01~2026-12-31, 그 뒤는 법제처 연혁에 새 개정이 없을 때만). 원천징수세율·저축성보험 범위는 지급일 기준. 생략하면 year로 판정")] = None,
    year: Annotated[int | None, Field(description="귀속연도(2016~2026, 그 뒤는 법제처 연혁에 새 개정이 없을 때만, 선택). payment_date가 없으면 그 해 12월 31일(진행 중인 해는 오늘)로 봄")] = None,
    income_type: Annotated[InterestType | None, Field(description="이자 유형 — 채권·증권 이자 | 예금 이자 | 신용계·신용부금 | 환매조건부 매매차익 | 저축성보험 보험차익 | 직장공제회 초과반환금 | 비영업대금의 이익 | 유사 이자 | 파생결합 이익 | 법원 보증금·경락대금 이자")] = None,
    facts: Annotated[dict | None, Field(description="사실관계(선택, 아는 것만 — 생략하고 부르면 '입력 안내'에 키 목록). 저축성보험 {contract_date: 'YYYY-MM-DD', holding_years: 10, premium_type: '일시납·일반'|'월적립식'|'종신형 연금', "
                                                     "total_premium: 원, monthly_premium: 원, payment_years: 5, equal_monthly: true, annuity_within_10y: false, lifetime_annuity_ok: true, injury_benefit: false, similar_contract: false}, "
                                                     "비영업대금 {lending_business: false(대금업 표방·불특정다수 대여면 true), p2p: true(온라인투자연계금융업자 경유)}, "
                                                     "공통 {withheld: true, financial_income_total: 그 해 이자·배당 합계(원), unverified_name: 비실명, realname_act, long_term_bond, bond_issued_before_2018, nonprofit_group, public_interest_trust}")] = None,
) -> dict:
    """Korean interest income guide by payment date or tax year — what counts as interest income (Income Tax Act Article 16), private lending versus a money-lending business, savings insurance gains and their exclusion (Decree Article 25), exemption, separate taxation (Article 14(3)), the KRW 20 million comprehensive taxation threshold and withholding rates (Article 129), checked against the text and transitional rules in force. It does not compute tax.

    이자소득 요건 안내 — 지급일(귀속연도)의 시행본으로 이자소득의 범위(소득세법 제16조 — 채권·증권 이자와 할인액, 예금 이자, 비영업대금의 이익, 저축성보험 보험차익, 직장공제회 초과반환금, 유사 이자 등), 비영업대금과 대금업 사업소득의 구분, 저축성보험 과세 제외 요건(시행령 제25조 — 10년 이상, 일시납 한도, 월적립식 요건, 종신형 연금보험), 비과세(제12조제1호), 분리과세(제14조제3항 — 비실명, 법원 보증금·경락대금, 직장공제회, 2천만원 이하), 원천징수세율(제129조)을 판정한다.
    언제: 개인 간 대여 이자가 비영업대금인지 사업소득인지, 온라인투자연계 이자의 원천징수세율, 저축성보험 만기·해지 환급금 차익이 과세되는지, 이자·배당이 2천만원을 넘어 종합과세되는지, 비실명 이자 세율을 확인할 때.
    입력: payment_date(지급일) 또는 year(귀속연도), income_type(이자 유형), facts(저축성보험 계약일·유지기간·납입 방식·금액, 대금업 표방 여부, 온라인투자연계 경유, 원천징수 여부, 이자·배당 합계 등 아는 것만).
    반환: {기준일, 귀속연도, 소득 유형, 판정: [{항목, 판정, 사유, 근거}], 요건: [{요건, 내용, 근거}], 한계, 관련 해석, 다음 단계, 확인 시행본, 기준일 주의?}. 입력을 모두 생략하면 유형 목록·facts 키·날짜별 변화.
    지급일·계약일에 따라 다름: 비실명 세율(2017년까지 38%, 2018년 40%, 2019~2022년 42%, 2023년부터 45%), 비영업대금 14% 단서(2020년 온라인 중개업자 경유, 2021년부터 온라인투자연계금융업자 경유 — 2019년까지 없음), 장기채권 분리과세 30%(2018.1.1. 삭제, 그 전 발행분 종전), 저축성보험 한도(2017.3.31.까지 계약 2억원, 2017.4.1.부터 1억원·월적립식 월 150만원, 2013.2.15. 전 계약 종전 규정, 2025.2.28. 이후 지급분 유사 계약 제외).
    세액을 계산하지 않는다(계산 MCP의 financial_income_aggregate, withholding_tax). 수입시기 표는 timing_rules(tax='소득', kind='이자소득 수입시기'). 읽기 전용, 외부 호출 없음. 원문은 law_article(as_of=지급일), 부칙은 article_addenda.
    """
    from . import interest_income as _ii
    return _ii.guide(payment_date, year, income_type, facts)


@mcp.tool(annotations=RO)
@bilingual
def transfer_pricing_guide(
    transaction: Annotated[Literal["재화", "용역", "금전대차", "지급보증", "무형자산"], Field(description="거래 유형 — 재화(제품·상품 공급), 용역(경영관리·전산지원·파견 등), 금전대차(대여·차입), 지급보증, 무형자산(상표·기술 사용료 등)")],
    foreign_related: Annotated[bool, Field(description="거래 상대가 국외특수관계인인지(기본 True). False면 법인세법 제52조 대상이라고만 안내")] = True,
    exception: Annotated[Literal["무상이전·채무면제", "무수익자산", "출연금대납", "자본거래"] | None, Field(description="국제거래라도 법인세법 제52조를 적용하는 예외 유형(국조령 제4조)에 해당하면 지정 — 자산 무상 이전·채무 면제 / 수익 없는 자산 매입·현물출자·비용 부담 / 출연금 대신 부담 / 자본거래(증자·감자·합병 등)")] = None,
    facts: Annotated[dict | None, Field(description="사실관계(선택, 값은 true/false) — internal_comparable: 특수관계 없는 자와의 같은·유사 거래 가격이 있음 / buyer_resells: 구매자가 특수관계 없는 자에게 다시 판매(해외 판매법인) / seller_cost_known: 제조·판매·용역 제공 원가를 파악할 수 있음 / joint_profit: 양쪽이 함께 이익을 실현하고 공헌도를 나눌 수 있음")] = None,
    as_of: Annotated[str, Field(description="사안 기준일 YYYYMMDD(선택). 표는 2021.1.1. 이후 시행본 기준 — 그 전이면 '기준일 주의'로 알림")] = "",
    comparable: Annotated[dict | None, Field(description="비교대상 선정 기준을 분석대상에 맞출 때(선택, 재화·용역·무형자산) — role: '판매'|'제조'|'용역'(분석대상 기능, 생략하면 재화·무형자산은 판매·제조 공통, 용역은 용역) / limited_risk: 제한위험 기능 / tested_loss: 분석대상에 영업손실 연도 있음 / economic_crisis: 특수한 경제위기 상황 고려(시행령 제15조제7항 — crisis_exception을 켬). 값은 true/false")] = None,
) -> dict:
    """Transfer pricing guide — which rule applies to a related-party transaction, the arm's length methods with statutory basis, selection criteria and transaction-specific rules. It does not compute an arm's length price.

    정상가격 산출방법 안내 — 국외특수관계인 거래에 적용할 규정(국조법 정상가격 조정 / 법인세법 제52조), 쓸 수 있는 산출방법과 조문, 선택 기준, 적용 절차, 거래 유형별 특칙, 조정·소득처분.
    언제: 해외 자회사·모회사와의 공급가, 용역 대가, 대여 이자율, 지급보증 수수료, 사용료를 어떤 방법으로 정하고 무엇을 준비해야 하는지 볼 때.
    반환: {거래 유형, 적용 규정: {적용, 결론, 근거, 예외 유형?}, 산출방법: [{호, 방법, 정의, 맞는 상황, 필요 자료, 근거, 입력 사실?}], 먼저 볼 방법?, 순서, 비교가능 거래(뜻·분석요소·내부 비교가능 거래·이익률 자료의 한계·거래의 독립성(기본통칙 8-0…1, OECD 지침 3.24-3.26)·실질 지배 기준(시행령 제2조제2항)·사분위(기본통칙 8-15…1)), 비교대상 선정 기준?(재화·용역·무형자산 — 기준값마다 성격(법정·법정(준용)·통칙·관행(근거 약함, 바꿀 수 있음))·출처·기준일·근거 강도, 판례 신호(품목·거래단계·마케팅·연도별 판정 등)는 숫자가 아닌 확인 질문, 넘길 값: 계산 MCP tp_comparable_screen의 screens·quartile_method와 kr_comparable_profile_compare의 rules 입력 형식 그대로), 선택 기준, 적용 절차, 거래 유형 특칙, 조정·처분, 한계, 다음 단계, 계산 다음 단계(거래 유형별 계산 MCP 도구 — arm_length_range, 비교대상 탐색이 필요하면 kr_comparable_candidates → kr_comparable_profile_compare → tp_comparable_screen → arm_length_range, deemed_interest 등), 확인 시행본, 기준일 주의?, OECD 지침?}.
      exception을 주면 법인세법 제52조 적용과 소득처분(시행령 제106조)만 안내. foreign_related=False면 법인세법 제52조 대상이라고만 안내.
    정상가격을 산출하지 않고, 거래가격이 정상가격인지도 판정하지 않는다. '먼저 볼 방법'은 입력한 사실이 법 제8조제1항 각 호의 정의 문언에 맞는 방법일 뿐 — 가장 합리적인 방법은 시행령 제14조 기준으로 비교가능 거래 자료를 놓고 판단.
    읽기 전용. data/transfer_pricing.json 기반(2021·2026 시행본 대조), 외부 호출 없음. 원문은 law_article, 해석·결정례는 search_tax_rulings(tax='국조').
    """
    return _transfer_pricing.guide(transaction, foreign_related, exception, facts, as_of, comparable)


@mcp.tool(annotations=RO)
@bilingual
def sme_tax_incentives_guide(
    founded_on: Annotated[str, Field(description="창업일(법인 설립등기일) YYYYMMDD(선택, 2016~2027). 생략하면 창업 시기별 감면율 표와 제도 개요")] = "",
    region: Annotated[str, Field(description="창업 지역 — 수도권과밀억제권역 | 수도권(과밀억제권역도 인구감소지역도 아닌 수도권) | 수도권 인구감소지역 | 수도권 밖. founded_on을 주면 필수")] = "",
    youth: Annotated[bool, Field(description="청년창업 여부 — 대표자가 창업 당시 15~34세(병역 기간 6년 한도 차감)이고 법인의 최대주주")] = False,
    industry: Annotated[str, Field(description="업종 — 제조업 | 위탁제조(제조업체에 맡겨 생산) | 통신판매업 | 도매업 | 소매업 | 그 밖의 대상 업종. founded_on을 주면 필수")] = "",
    oem: Annotated[dict | None, Field(description="위탁제조 요건(값 true/false, 선택) — domestic_maker: 국내 제조업체에 맡김 / own_planning: 직접 기획 / own_name: 자기 명의로 제조 / own_sale: 인수해 자기 책임으로 직접 판매")] = None,
    venture_confirmed_on: Annotated[str, Field(description="벤처기업 확인일 YYYYMMDD(선택)")] = "",
    size: Annotated[Literal["소기업", "중기업", ""], Field(description="특별세액감면용 기업 규모(선택) — 소기업은 매출액이 중소기업기본법 시행령 별표 3 기준 이내")] = "",
    hq_in_capital_area: Annotated[bool | None, Field(description="본점이 지금 수도권에 있는지(선택). 생략하면 창업 지역으로 봄")] = None,
) -> dict:
    """Guide to Korean SME tax incentives — startup tax reduction, venture startup, SME special tax reduction and loss carryback, with eligibility by founding date, region, founder age and industry. It does not compute tax.

    중소기업 조세지원 안내 — 창업중소기업 세액감면(조세특례제한법 제6조), 창업벤처중소기업, 중소기업 특별세액감면(제7조), 결손금 소급공제(법인세법 제72조)가 적용될 수 있는지와 감면율·감면기간·근거 조문.
    언제: 창업한 지 몇 해 안 된 중소기업이나 위탁생산·온라인 판매 회사가 이익이 난 해에 받을 수 있는 감면과 적자가 난 해의 환급 제도를 한 번에 확인할 때.
    반환: {입력, 창업중소기업 세액감면: {해당, 사유, 감면율?, 감면기간?, 한도?, 확인할 것?, 근거}, 창업벤처중소기업?, 중소기업 특별세액감면: {업종 구분, 본점, 감면율, 한도, 해당, 근거}, 선택?, 함께 볼 것, 결손금 소급공제, 한계, 다음 단계, 계산 다음 단계(감면세액은 계산 MCP startup_tax_reduction·sme_special_tax_reduction·loss_carryback_refund 등), 확인 시행본}.
      founded_on을 생략하면 창업 시기별 감면율 표·위탁제조 요건·특별세액감면 감면율 표를 돌려줌.
    감면율은 창업일 기준(개정 부칙의 적용례·경과조치). 도매업·소매업은 창업감면 업종이 아니고, 위탁제조는 네 요건을 모두 갖추면 제조업으로 봄(시행규칙 제4조의2).
    세액을 계산하지 않는다. 중소기업·소기업·지역 해당 여부는 판정하지 않는다. 읽기 전용, 외부 호출 없음. 원문은 law_article, 적용례는 article_addenda.
    """
    return _sme_incentives.guide(founded_on, region, youth, industry, oem, venture_confirmed_on, size, hq_in_capital_area)


@mcp.tool(annotations=RO)
@bilingual
def vat_exempt_zero_rate_guide(
    supply_date: Annotated[str | None, Field(description="공급일 YYYY-MM-DD(2016-01-01~2026-12-31, 그 뒤는 법제처 연혁에 새 개정이 없을 때만). 그 날의 시행본으로 판정. 생략하면 유형 목록과 날짜별 변화")] = None,
    category: Annotated[str | None, Field(description="공급 유형 — 면세: 미가공식료품 | 의료보건 | 교육 | 금융·보험 | 주택 임대 | 토지 공급 | 도서·신문 | 여객운송 | 국민주택 공급. "
                                                      "영세율: 직수출 | 중계무역 등 수출 | 내국신용장·구매확인서 | 비거주자 지정 인도 재화 | 국외 제공 용역 | 외국항행 용역 | 외화 획득 용역 | 수출재화임가공 | 외항선박 등 공급 | 외교공관등 공급 | 외교관 면세판매 | 주한 국제연합군·미군 공급 | 외국인 관광객 관광알선")] = None,
    facts: Annotated[dict | None, Field(description="사실관계(선택, 유형별 키 — 생략하고 부르면 '입력 안내'에 키 목록). 예: 의료보건 {provider: '의사등', cosmetic_listed: true}, "
                                                     "외화 획득 용역 {counterparty_nonresident: true, has_domestic_place: false, service_kind: '전문서비스업', payment: '외국환은행 원화', reciprocal: true}, "
                                                     "주택 임대 {residential: true, house_floor_area: 120, building_footprint: 60, land_area: 400, outside_urban: false}, "
                                                     "내국신용장·구매확인서 {issued_in_time: true}, 토지 공급 {lease: true, land_lease_housing: true, national_housing_size: true}, 여객운송 {transport: '시외고급고속버스'}, "
                                                     "외화 획득 용역 중 전자상거래 소매 중개업은 filed_or_assessed_on(신고·결정·경정일 — 2022.2.15. 이후면 열거), 공통 {also_zero_rated: true(면세 재화를 수출), supplier_nonresident: true, reciprocal: true}")] = None,
    waive_exemption: Annotated[bool | None, Field(description="면세포기(부가가치세법 제28조)를 검토하는지(선택)")] = None,
) -> dict:
    """VAT exemption and zero-rating by supply date — whether a supply is exempt (Article 26), taxable, or zero-rated (Articles 21 to 25), the scope set by the Enforcement Decree, exemption waiver (Article 28) and zero-rate attachments (Decree Article 101), checked against the text in force on the supply date. It does not compute tax.

    부가가치세 면세·영세율 판정 안내 — 공급일의 시행본으로 면세(부가가치세법 제26조 — 미가공식료품, 의료보건, 교육, 금융·보험, 주택 임대와 부수토지 한도, 토지, 도서·신문, 여객운송), 면세포기(제28조), 영세율(제21조 수출 형태, 제22조 국외 제공 용역, 제23조 외국항행, 제24조 외화 획득 — 시행령 제33조의 거래 상대방·업종·대금 결제 요건, 제25조 상호주의)과 영세율 첨부서류(시행령 제101조)를 판정한다.
    언제: 미용 목적 시술이 과세인지, 학원 교육이 면세인지, 겸용주택 임대의 부수토지가 어디까지 면세인지, 국내사업장 없는 외국법인에 제공한 용역이나 구매확인서 거래가 영세율인지, 면세 재화를 수출할 때 면세포기가 되는지 확인할 때.
    입력: supply_date(공급일), category(공급 유형), facts(유형별 사실 — 내국신용장·구매확인서 기한 내 발급, 대금 결제 방법, 상대방의 비거주자 여부와 국내사업장 유무, 상호면세 등), waive_exemption.
    반환: {공급일, 구분, 유형, 판정: [{항목, 판정(면세·과세·영세율·확인 필요 등), 사유, 근거}], 요건, 면세포기?, 영세율 첨부서류?, 관련 해석, 한계, 다음 단계, 확인 시행본}. 입력을 모두 생략하면 유형 목록·facts 키·날짜별 변화.
    공급일에 따라 다름: 외화 획득 용역의 비거주자 범위(2017.2.7.)·투자자문업(2020.7.1.), 보세구역 물품 반출 수출(2019.2.12.), 삭도·관광유람선 여객운송 과세(2019.1.1.), 사회적협동조합 교육·간병(2020.7.1.), 실내 도서열람 면세(2023.1.1.), 영세율 첨부서류 표(2023.2.28.), 수의사 진료 '예방 및 치료'(2023.10.1.), 시외고급고속버스 과세(2024.2.29.), 토지임대부 분양주택 부수토지 임대 면세(2024.7.1.), 동물 혈액 면세(2025.1.1.). 전자상거래 소매 중개업 영세율은 공급일이 아니라 신고·결정·경정일(2022.2.15.) 기준.
    세액을 계산하지 않는다(계산 MCP의 vat_return_general, 공급시기는 vat_supply_timing). 미가공식료품은 시행규칙 별표 1의 구분·관세율표 번호와 단순가공식료품 목록(포장품 2022.7.1.~2025.12.31. 한시 면세)을, 국민주택 공급은 주거전용면적(85㎡, 수도권 밖 비도시 읍·면 100㎡)과 건설·설계·리모델링 용역 등록 요건을 판정한다. 읽기 전용, 외부 호출 없음. 원문은 law_article(as_of=공급일).
    """
    return _vat_ezr.guide(supply_date, category, facts, waive_exemption)


@mcp.tool(annotations=RO)
@bilingual
def pension_income_guide(
    receipt_date: Annotated[str | None, Field(description="수령일(지급일) YYYY-MM-DD(2016-01-01~2026-12-31, 그 뒤는 법제처 연혁에 새 개정이 없을 때만). 그 날의 시행본·과세기간으로 판정. 생략하면 구분·날짜별 변화·입력 안내")] = None,
    pension_type: Annotated[Literal["공적연금", "연금저축계좌", "퇴직연금계좌"] | None, Field(description="공적연금(국민연금·공무원연금 등) | 연금저축계좌 | 퇴직연금계좌(DC·IRP 등)")] = None,
    age: Annotated[int | None, Field(description="수령일 현재 나이(선택) — 55세 요건과 원천징수세율(70세·80세 구간)")] = None,
    join_date: Annotated[str | None, Field(description="연금계좌 가입일 YYYY-MM-DD(선택) — 가입 5년 경과, 2013.3.1. 전 가입이면 기산연차 6년차")] = None,
    source: Annotated[Literal["이연퇴직소득", "세액공제 받은 납입액", "운용수익", "세액공제 받지 않은 납입액", "그 밖의 이연소득"] | None,
                      Field(description="인출 재원(선택) — 이연퇴직소득(연금계좌로 옮겨 원천징수되지 않은 퇴직소득) | 세액공제 받은 납입액 | 운용수익 | 세액공제 받지 않은 납입액(과세제외) | 그 밖의 이연소득")] = None,
    amount: Annotated[float | None, Field(description="그 과세기간 인출액(원, 부득이한 인출분 제외, 선택) — 연금수령한도와 비교")] = None,
    annual_private_total: Annotated[float | None, Field(description="그 과세기간 사적연금 연금수령 합계(원, 이연퇴직소득 연금수령분·부득이한 인출분 제외, 선택) — 분리과세 기준(1천200만원·1천500만원) 판정")] = None,
    start_requested: Annotated[bool | None, Field(description="연금계좌취급자에게 연금수령 개시를 신청한 후 인출했는지(선택)")] = None,
    account_value: Annotated[float | None, Field(description="과세기간 개시일(개시 신청 연도는 신청일) 현재 연금계좌 평가액(원, 선택) — 연금수령한도 계산")] = None,
    pension_year: Annotated[int | None, Field(description="연금수령연차(선택) — 11년차 이상이면 한도 없음")] = None,
    reason: Annotated[Literal["천재지변", "사망", "해외이주", "3개월 이상 요양", "재난 15일 이상 입원", "파산·개인회생", "연금계좌취급자 영업정지 등", "본인 의료비"] | None,
                      Field(description="부득이한 인출·의료비 인출 사유(선택, 시행령 제20조의2제1항)")] = None,
    docs_within_6m: Annotated[bool | None, Field(description="사유 확인일(의료비는 지급일)부터 6개월 이내에 서류를 연금계좌취급자에게 냈는지(선택)")] = None,
    lifetime_contract: Annotated[bool | None, Field(description="사망할 때까지 연금수령하고 중도 해지할 수 없는 종신계약인지(선택)")] = None,
    actual_receipt_year: Annotated[int | None, Field(description="이연퇴직소득의 연금 실제 수령연차(선택) — 2020년부터 원천징수 비율 구분")] = None,
    deposit_date: Annotated[str | None, Field(description="이연퇴직소득을 연금계좌에 입금한 날 YYYY-MM-DD(선택) — 해외이주 인출의 3년 요건")] = None,
    emigration_date: Annotated[str | None, Field(description="해외이주일 YYYY-MM-DD(선택, 생략하면 수령일로 봄)")] = None,
    public_benefit: Annotated[Literal["노령·퇴직연금", "유족연금", "장애·장해·상이연금", "산업재해보상보험 연금", "국군포로 연금", "일시금"] | None,
                              Field(description="공적연금 급여 종류(선택) — 비과세 연금·퇴직소득(일시금) 판정")] = None,
    public_fund: Annotated[Literal["국민연금", "그 밖의 공적연금"] | None, Field(description="공적연금 지급자(선택) — 과세기준금액 계산식 구분")] = None,
) -> dict:
    """Korean pension income requirements by receipt date (2016 to 2026) — public pensions versus pension accounts (pension savings and retirement pension accounts), conditions for pension-type withdrawal (age 55, five years, annual withdrawal limit), taxation of other withdrawals, medical and unavoidable withdrawals, the separate-taxation threshold for private pensions, withholding rates, tax-exempt pensions and the pension income deduction, checked against the text and transitional rules in force on the receipt date. It does not compute tax.

    연금소득 요건 안내 — 수령일의 시행본으로 공적연금(소득세법 제20조의3제1항제1호 — 2002.1.1. 이후 기여·근로분만 과세, 시행령 제40조 과세기준금액)과 사적연금(연금계좌)을 나누고,
    연금수령 요건(시행령 제40조의2제3항 — 55세 이후 개시 신청, 가입 5년 경과, 연금수령한도 = 평가액 ÷ (11 − 연금수령연차) × 120/100), 연금외수령 과세(기타소득 15% 분리과세·이연퇴직소득은 퇴직소득),
    부득이한 인출과 의료비 인출(시행령 제20조의2), 사적연금 분리과세 기준(법 제14조제3항제9호)과 15% 분리 계산 선택(법 제64조의4), 원천징수세율(법 제129조제1항제5호의2·제5호의3), 비과세 연금(법 제12조제4호), 연금소득공제(법 제47조의2)를 판정한다.
    언제: 연금저축·IRP에서 꺼낸 돈이 연금소득인지 기타소득인지, 55세 전·5년 전·한도 초과 인출이 어떻게 과세되는지, 요양·파산 등으로 중도 인출할 때 분리과세되는지, 사적연금이 연 1천200만원·1천500만원을 넘으면 어떻게 되는지, 나이·종신계약·퇴직소득 수령연차별 원천징수세율, 유족연금·장애연금이 비과세인지 확인할 때.
    입력: receipt_date(수령일), pension_type, 그리고 아는 사실만(age, join_date, source(재원), amount, annual_private_total, start_requested, account_value, pension_year, reason, docs_within_6m, lifetime_contract, actual_receipt_year, deposit_date, public_benefit, public_fund). 생략한 사실은 '확인 필요'로 남김.
    반환: {수령일, 과세기간, 연금 구분, 구분, 판정: [{항목, 판정(충족·미충족·연금수령·연금외수령·분리과세·종합과세·비과세·확인 필요 등), 사유, 근거}], '원천징수세율(연금수령)'?, 분리과세 기준?, 연금소득공제, 관련 해석, 한계, 다음 단계, 확인 시행본, 계좌?}. 입력을 모두 생략하면 구분·날짜별 변화·입력 안내.
    수령일에 따라 다름: 이연퇴직소득 해외이주 인출 3년 요건(2017.2.3. 이후 입금분), 퇴직소득 연금 원천징수 70%→실제 수령연차 10년 초과 60%(2020.1.1.), 재난 15일 이상 입원 인출 사유(2022.2.15.), 15% 분리 계산 선택(2023.1.1.), 분리과세 기준 1천200만원→1천500만원(2024.1.1. 이후 지급분), 종신계약 4%→3%·20년 초과 50%(2026.1.1. 이후 지급분).
    세액을 계산하지 않는다(계산 MCP의 pension_income, pension_account_withdrawal). 요양·재난 인출 한도(시행규칙 제11조의2)는 금액을 안내하고, 지방소득세는 다루지 않는다. 읽기 전용, 외부 호출 없음. 원문은 law_article(as_of=수령일), 부칙은 article_addenda.
    """
    from . import pension_income as _pension
    return _pension.guide(receipt_date, pension_type, age, join_date, source, amount, annual_private_total, start_requested, account_value, pension_year,
                          reason, docs_within_6m, lifetime_contract, actual_receipt_year, deposit_date, emigration_date, public_benefit, public_fund)


@mcp.tool(annotations=RO)
@bilingual
def rnd_credit_requirements_guide(
    year: Annotated[int | None, Field(description="과세연도(2016~2026, 선택). 생략하면 연도별로 달라진 요건 목록")] = None,
    lab: Annotated[bool | None, Field(description="인정받은 기업부설연구소·연구개발전담부서(또는 창작연구소, 산업디자인전문회사)가 있는지(선택)")] = None,
    sme: Annotated[bool, Field(description="중소기업 여부")] = True,
    staff: Annotated[list | None, Field(description="인건비 대상인지 볼 직원 [{name?, role(연구전담요원 | 연구보조원 | 연구요원 | 연구지원 | 행정사무 | 그 밖의 직원), shareholder_executive?(지배주주이거나 10% 초과 주주인 임원 또는 그 특수관계인이면 true)}]")] = None,
    costs: Annotated[list | None, Field(description="대상 비용인지 볼 항목 — 인건비 | 사회보험료 | 연구용 재료·시약 | 연구용 소프트웨어 | 연구용 시설 임차·이용 | 클라우드 이용료 | 인공지능 학습용 데이터 | 위탁·공동연구개발비 | 직무발명 보상금 | 기술자문비 | 특허 조사·분석비 | 퇴직급여 | 성과급")] = None,
    outsourced_to: Annotated[list | None, Field(description="연구개발을 맡긴 곳 [{name?, org(대학 | 국공립연구기관 | 정부출연연구기관 | 비영리법인 | 기업이 설립한 연구기관 | 다른 기업의 전담부서등 | 국외기업 부설 연구기관 | 연구산업 영위 기업 | 산학협력단 | 기술시험·검사 및 분석업 기업 | 산업디자인 기관 | 산업기술연구조합 | 대학 교수 개인 | 그 밖의 기업), performed_by_lab?(상대 기업의 전담부서등이 직접 수행했는지), system_development?(사업 운영·관리 시스템 개발 위탁이면 true)}]")] = None,
    grant_funded: Annotated[bool | None, Field(description="정부·지방자치단체·공공기관 출연금 등으로 지출한 금액이 있는지(선택)")] = None,
    activities: Annotated[list | None, Field(description="연구개발 활동인지 볼 활동 설명(문장 목록, 선택) — 연구개발에서 빼는 활동 문언과 대조")] = None,
    fiscal_start_month: Annotated[int | None, Field(description="사업연도가 시작하는 달(1~12, 선택). 역년이 아니면 year는 그 사업연도가 끝나는 해 — 개정 적용례를 사업연도 시작일·종료일·비용 발생일로 나눔")] = None,
) -> dict:
    """Requirements for the Korean R&D tax credit by tax year — recognized lab, eligible staff and costs, outsourced research, excluded activities and records, checked against the text in force that year. It does not compute tax.

    연구·인력개발비 세액공제 요건 안내 — 과세연도별 요건(연구개발 활동, 전담부서등, 인건비 대상자, 주주인 임원 제외, 정부 출연금 제외, 증거서류)과 사실관계 판정(조세특례제한법 제10조, 시행령 별표 6, 시행규칙 제7조).
    언제: 연구소·전담부서를 둔 회사의 인건비·재료비·위탁개발비가 그 해 세액공제 대상인지, 대표나 주주 임원의 인건비를 넣을 수 있는지, 위탁생산 업체에 낸 개발비가 위탁연구개발비인지 확인할 때.
    반환: {과세연도, 요건: [{요건, 내용, 근거}], 판정?: [{항목, 판정(대상·대상 아님·조건부·확인 필요), 사유, 근거}], 한계, 다음 단계, 확인 시행본}. year를 생략하면 연도별 변화와 입력 구분값.
    연도별로 다름: 연구개발에서 빼는 활동(2018년까지 7개 → 2025년부터 10개), 인건비 대상자(2021년부터 연구전담요원·연구보조원), 비용 항목(2024년 사회보험료, 2025년 클라우드 이용료, 2026년 인공지능 학습용 데이터 등), 증거서류(2020년부터 연구노트 작성·보관).
    세액을 계산하지 않는다(계산 MCP의 rnd_tax_credit). 연구소 인정 여부와 활동의 실질은 판정하지 않는다. 읽기 전용, 외부 호출 없음. 원문은 law_article(article='별표 6').
    """
    return _rnd_requirements.guide(year, lab, sme, staff, costs, outsourced_to, grant_funded, activities, fiscal_start_month)


@mcp.tool(annotations=RO)
@bilingual
def family_business_succession_guide(
    inheritance_date: Annotated[str | None, Field(description="상속개시일 YYYY-MM-DD(2016-01-01~2026-12-31, 그 뒤는 법제처 연혁에 새 개정이 없을 때만, 선택). 생략하면 상속개시일별로 달라진 요건 목록")] = None,
    company_size: Annotated[str | None, Field(description="중소기업 | 중견기업 | 일반(선택). 상속개시일이 속하는 과세기간 직전 과세기간 말 기준")] = None,
    avg_revenue: Annotated[float | None, Field(description="직전 3개 과세기간·사업연도 매출액 평균(원, 선택) — 2017년 이후 상속개시분의 중견기업 기준(3천억·4천억·5천억원) 판정")] = None,
    prior_year_revenue: Annotated[float | None, Field(description="직전 사업연도 매출액(원, 선택) — 2016년 상속개시분의 '규모 확대로 중소기업에서 벗어난 기업' 기준(3천억원) 판정")] = None,
    cross_shareholding_group: Annotated[bool | None, Field(description="상호출자제한기업집단 내 기업인지(선택) — 2016년 상속개시분 판정에 씀")] = None,
    listed: Annotated[bool | None, Field(description="상장법인인지(선택) — 피상속인 지분율 기준(상장법인은 낮음)")] = None,
    years_managed: Annotated[float | None, Field(description="피상속인이 가업을 계속 경영한 기간(년, 선택) — 10년 요건과 공제 한도 구간")] = None,
    decedent_share_pct: Annotated[float | None, Field(description="피상속인과 특수관계인 합산 지분율(%, 의결권 없는 우선주 제외, 선택)")] = None,
    share_holding_years: Annotated[float | None, Field(description="그 지분율 이상을 계속 보유한 기간(년, 선택)")] = None,
    ceo_ratio: Annotated[float | None, Field(description="가업 영위기간 중 피상속인이 대표이사(대표자)로 재직한 기간의 비율(0~1, 선택)")] = None,
    ceo_years: Annotated[float | None, Field(description="피상속인의 대표이사 재직 연수(선택) — 10년 이상 요건은 상속인이 대표이사직을 승계한 경우만")] = None,
    ceo_years_in_last10: Annotated[float | None, Field(description="상속개시일부터 소급한 10년 중 대표이사 재직 연수(선택)")] = None,
    heir_succeeded_ceo: Annotated[bool | None, Field(description="상속인이 피상속인의 대표이사직을 승계해 상속개시일까지 계속 재직했는지(선택)")] = None,
    decedent_age_at_death: Annotated[float | None, Field(description="피상속인 사망 당시 나이(선택) — 65세 이전 사망이면 상속인 2년 종사 요건 예외(65를 넣으면 '확인 필요' — 생년월일·사망일로 확인)")] = None,
    unavoidable_death: Annotated[bool | None, Field(description="천재지변·인재 등 부득이한 사유로 사망했는지(선택)")] = None,
    heir_age: Annotated[float | None, Field(description="상속개시일 현재 상속인 나이(선택)")] = None,
    heir_years_in_business: Annotated[float | None, Field(description="상속개시일 전 상속인이 직접 가업에 종사한 기간(년, 선택)")] = None,
    heir_officer_by_deadline: Annotated[bool | None, Field(description="상속세 신고기한까지 임원으로 취임했는지(선택)")] = None,
    heir_ceo_within_2y: Annotated[bool | None, Field(description="신고기한부터 2년 이내 대표이사등으로 취임했는지(선택)")] = None,
    spouse_qualifies: Annotated[bool | None, Field(description="상속인의 배우자가 상속인 요건(나이·종사·임원 취임·대표이사 취임)을 모두 갖췄는지(선택) — true면 상속인이 갖춘 것으로 봄")] = None,
    business_property_value: Annotated[float | None, Field(description="가업상속 재산가액(원, 사업무관자산 제외 후, 선택) — 한도를 적용한 공제액 표시")] = None,
    other_property_exceeds_twice_tax: Annotated[bool | None, Field(description="중견기업: 가업상속재산 외 상속재산이 그 상속인 상속세액의 2배를 넘는지(선택)")] = None,
    assessed_before_2023: Annotated[bool | Literal["자산 처분만"] | None, Field(description="2022년 이전 상속개시분: 2023.1.1. 전에 사후관리 위반으로 상속세·이자상당액이 이미 부과됐는지(선택). 그 부과가 가업용 자산 처분(종전 제18조제6항제1호가목)에만 해당해 처분비율로 부과됐으면 '자산 처분만' — 이때는 2023.1.1. 전 공제를 받았고 그때 사후관리 기간이 지나지 않았으면 5년 기준(법률 제19195호 부칙 제7조제2항 단서·제1호·제2호)")] = None,
    post_events: Annotated[list | None, Field(description="사후관리 사유 [{event(가업용 자산 처분 | 가업 미종사 | 지분 감소 | 고용 미달 | 조세포탈·회계부정 형 확정), date?(YYYY-MM-DD), ratio?(자산 처분 비율 %), employment_ratio?(정규직 수 평균 비율 %), payroll_ratio?(총급여액 평균 비율 %), justified?(시행령의 정당한 사유이면 true)}]")] = None,
) -> dict:
    """Requirements for the Korean family business inheritance deduction by date of inheritance — qualifying company and revenue cap, decedent shareholding and CEO tenure, heir age and involvement, deduction cap by years managed, post-inheritance management and recapture, and the 2023 payment deferral — checked against the text and transitional rules in force. It does not compute tax.

    가업상속공제 요건 안내 — 상속개시일별 요건(중소기업·중견기업과 매출액 기준, 피상속인 10년 이상 경영, 최대주주 지분과 보유기간, 대표이사 재직, 상속인 나이·종사·임원·대표이사 취임, 공제 한도, 사후관리와 추징, 납부유예 개요)과 사실관계 판정(상속세 및 증여세법 제18조의2, 2022년까지 제18조제2항제1호, 시행령 제15조, 제72조의2).
    언제: 회사를 물려받을 때 가업상속공제를 받을 수 있는지, 매출액이 기준을 넘는지, 공제 한도가 얼마인지, 상속 후 자산 처분·지분 감소·고용 감소가 추징 사유인지, 2023년 개정 전 상속분에 5년 사후관리가 적용되는지 확인할 때.
    입력: inheritance_date(상속개시일)와 아는 사실만. 생략한 사실은 판정하지 않고 요건만 보여 줌.
    반환: {상속개시일, 조문, 요건: [{구분, 요건, 내용, 근거}], '공제액(한도 적용)'?, 판정?: [{항목, 판정(충족·미충족·확인 필요·추징 사유·해당 없음), 사유, 근거}], 사후관리 적용, 한계, 관련 해석, 다음 단계, 확인 시행본, '시행령 개정(2020~2025)'?, 함께 확인?}.
    상속개시일별로 다름: 중견기업 매출액 기준(2021년까지 3천억원, 2022년 4천억원, 2023년부터 5천억원), 한도(2017년까지 200·300·500억원(15년·20년 구간), 2018~2022년 200·300·500억원, 2023년부터 300·400·600억원), 사후관리 기간(10년·7년·5년, 2023.1.1. 당시 사후관리 중이면 5년), 자산 처분 기준(20%·10% → 40%), 고용 기준(→ 5년 평균 90%), 납부유예(2023년부터).
    세액·추징세액·이자상당액을 계산하지 않는다. 영농상속공제와 조세특례제한법 가업승계 증여세 과세특례는 다루지 않는다. 읽기 전용, 외부 호출 없음. 원문은 law_article(as_of=상속개시일), 부칙은 article_addenda.
    """
    from . import family_business_succession as _fbs
    return _fbs.guide(inheritance_date, company_size, avg_revenue, prior_year_revenue, cross_shareholding_group, listed, years_managed, decedent_share_pct,
                      share_holding_years, ceo_ratio, ceo_years, ceo_years_in_last10, heir_succeeded_ceo, decedent_age_at_death, unavoidable_death, heir_age,
                      heir_years_in_business, heir_officer_by_deadline, heir_ceo_within_2y, spouse_qualifies, business_property_value,
                      other_property_exceeds_twice_tax, assessed_before_2023, post_events)


@mcp.tool(annotations=RO)
@bilingual
def business_income_guide(
    year: Annotated[int | None, Field(description="과세기간(2016~2026, 그 뒤는 법제처 연혁에 새 개정이 없을 때만, 선택). 생략하면 과세기간별로 달라진 기준과 업종 구분 목록")] = None,
    industry: Annotated[str | None, Field(description="업종(선택) — 농업·임업·어업 | 작물재배업 | 곡물·식량작물 재배업 | 광업 | 도매·소매업 | 부동산매매업 | 비주거용 건물 건설업 | 그 밖의 사업 | 제조업 | 숙박·음식점업 | "
                                                     "전기·가스·증기·공기조절 공급업 | 수도·하수·폐기물처리·원료재생업 | 건설업 | 주거용 건물 개발·공급업 | 운수·창고업 | 정보통신업 | 금융·보험업 | 상품중개업 | "
                                                     "부동산임대업 | 부동산업(매매업 제외) | 전문·과학·기술서비스업 | 사업시설관리·사업지원·임대서비스업 | 교육서비스업 | 보건업·사회복지서비스업 | "
                                                     "예술·스포츠·여가 관련 서비스업 | 협회·단체 | 수리·기타 개인서비스업 | 수리·기타 개인서비스업(인적용역) | 가구내 고용활동 | "
                                                     "논·밭 임대(작물 생산) | 농어가부업 | 전통주 제조 | 조림(임목 벌채·양도) | 연근해·내수면어업 | 양식어업. 주택 수만 주면 부동산임대업")] = None,
    revenue_prev: Annotated[float | None, Field(description="직전 과세기간 수입금액(원, 선택) — 복식부기·단순경비율 판정")] = None,
    revenue_curr: Annotated[float | None, Field(description="해당 과세기간 수입금액(원, 선택) — 성실신고확인 판정, 2019년부터 단순경비율 판정, 작물재배업 10억원 판정")] = None,
    new_business: Annotated[bool | None, Field(description="해당 과세기간에 신규로 사업을 개시했는지(선택) — 직전 과세기간 수입금액이 있으면 false")] = None,
    professional: Annotated[bool | None, Field(description="의료업·수의업·약국 또는 부가가치세법 시행령 제109조제2항제7호 전문직 사업자인지(선택) — 항상 복식부기, 단순경비율 제외")] = None,
    business_service: Annotated[bool | None, Field(description="가·나목 업종 중 시행령 별표 3의3 사업서비스업을 영위하는지(선택) — 성실신고확인은 5억원 기준")] = None,
    asset_sale_prev: Annotated[float | None, Field(description="직전 과세기간 수입금액 중 복식부기의무자의 사업용 유형자산(차량·운반구 등) 양도 수입금액(원, 선택) — 2020년부터 복식부기 판정에서 뺌")] = None,
    asset_sale_curr: Annotated[float | None, Field(description="해당 과세기간 수입금액 중 사업용 유형자산 양도 수입금액(원, 선택) — 2019년 과세기간 신고분부터 성실신고확인 판정에서 뺌")] = None,
    exempt_income: Annotated[float | None, Field(description="비과세 업종의 해당 과세기간 소득금액(원, 선택) — 농어가부업 3천만원, 전통주 1천200만원, 조림 600만원(2026년 3천만원), 어로·양식어업 5천만원 판정")] = None,
    house_count: Annotated[int | None, Field(description="소유 주택 수(선택) — 본인·배우자 합산, 국외주택 포함, 시행령 제8조의2제3항(다가구·공동소유·전대)대로 센 수")] = None,
    house_prices: Annotated[list | None, Field(description="주택별 기준시가(원) 목록(선택) — 1주택이면 그 주택 기준시가(9억원·12억원 판정), 2026년 2주택 간주임대료는 주택 수만큼")] = None,
    overseas_house: Annotated[bool | None, Field(description="1주택이 국외에 있는지(선택) — 국외주택 임대소득은 비과세 제외")] = None,
    small_house_count: Annotated[int | None, Field(description="간주임대료 주택 수에서 빼는 소형주택 수(선택) — 2016년 85㎡·3억원, 2017~2018년 60㎡·3억원, 2019년부터 40㎡·2억원 이하")] = None,
    deposit_total: Annotated[float | None, Field(description="주택 임대보증금·전세금 합계(원, 선택) — 간주임대료 3억원·12억원 판정")] = None,
    rental_revenue: Annotated[float | None, Field(description="해당 과세기간 주거용 건물 임대업 수입금액 합계(원, 선택, 공동사업은 손익분배비율로 나눈 몫 합산) — 2천만원 판정")] = None,
    registered_rental: Annotated[bool | None, Field(description="등록임대주택(민간임대주택법 등록 + 법 제168조 사업자등록 + 임대료 등 증가율 5% 이하)인지(선택) — 분리과세 필요경비율 60%·50%")] = None,
    other_income: Annotated[float | None, Field(description="분리과세 주택임대소득을 뺀 종합소득금액(원, 선택) — 2천만원 이하면 400만원·200만원 추가 공제")] = None,
) -> dict:
    """Requirements for Korean business income by tax year — scope of business income, non-taxable items (farmland lease, one-house rental, farm side business, traditional liquor, afforestation, crop farming, fishing), house rental taxation (separate taxation of rent up to 20 million won, deemed rent on deposits), bookkeeping duty, sincere-filing confirmation, estimated assessment with standard or simple expense ratios, business account and cash receipt duties — checked against the statute and enforcement decree texts and transitional rules in force each year. It does not compute tax.

    사업소득 요건 안내 — 과세기간별 사업소득 범위(소득세법 제19조), 비과세(제12조제2호 — 논밭 임대, 1주택 주택임대(기준시가 9억원 → 12억원, 국외주택 제외), 농어가부업, 전통주, 조림, 작물재배업, 어로·양식어업), 주택임대소득 과세 방식(2천만원 이하 분리과세, 간주임대료 주택 수·소형주택 기준, 등록임대주택 필요경비율 60%·50%와 공제 400만원·200만원), 기장 의무(복식부기의무자·간편장부대상자, 시행령 제208조제5항), 성실신고확인대상(제70조의2, 시행령 제133조), 추계와 기준경비율·단순경비율 적용 대상(시행령 제143조), 사업용계좌·현금영수증 의무 개요를 판정한다.
    언제: 개인사업자가 그 해 복식부기의무자인지 간편장부대상자인지, 성실신고확인 대상인지, 추계신고하면 단순경비율을 쓸 수 있는지, 주택 임대소득이 비과세인지·분리과세를 고를 수 있는지·보증금에 간주임대료가 붙는지 확인할 때.
    입력: year(과세기간)와 industry, 수입금액(revenue_prev 직전, revenue_curr 해당), 주택임대 사실(house_count, house_prices 기준시가, deposit_total 보증금 합계, rental_revenue, registered_rental). 생략한 사실은 판정하지 않고 '확인 필요'.
    반환: {과세기간, 업종, 업종 구분, 판정: [{항목, 판정, 사유, 근거}], 그 해 기준, 한계, 관련 해석, 다음 단계, 확인 시행본}. year를 생략하면 과세기간별 변화와 업종 목록.
    과세기간에 따라 다름: 1주택 비과세 고가주택(2022년까지 9억원, 2023년부터 12억원), 2천만원 이하(2018년까지 비과세, 2019년부터 분리과세), 소형주택(2016년 85㎡·3억원, 2017~2018년 60㎡·3억원, 2019년부터 40㎡·2억원), 간주임대료 2주택 기준(2026년부터), 성실신고확인(2017년까지 20억·10억·5억원, 2018년부터 15억·7억5천만·5억원), 단순경비율 해당연도 수입금액 요건(2019년부터), 인적용역 3천600만원(2023년부터), 조림 비과세 3천만원(2026년부터), 어로어업(2020년)·양식어업(2024년) 비과세.
    세액·소득금액은 계산하지 않는다(계산 MCP의 estimated_business_income, housing_rental_income, housing_deemed_rent_income, income_tax). 업종 겸영 환산, 시행규칙·별표 업종표는 대조하지 않아 '한계'에 적는다. 읽기 전용, 외부 호출 없음. 원문은 law_article(as_of=과세기간 말일).
    """
    from . import business_income as _bi
    return _bi.guide(year, industry, revenue_prev, revenue_curr, new_business, professional, business_service, asset_sale_prev, asset_sale_curr,
                     exempt_income, house_count, house_prices, overseas_house, small_house_count, deposit_total, rental_revenue, registered_rental, other_income)


@mcp.tool(annotations=RO)
@bilingual
def employment_credit_requirements_guide(
    year: Annotated[int | None, Field(description="과세연도(2018~2026, 선택). 생략하면 연도별로 달라진 요건 목록")] = None,
    credit: Annotated[str | None, Field(description="고용증대 | 통합고용(선택). 생략하면 2022년까지 고용증대, 2023년부터 통합고용 기준")] = None,
    size: Annotated[str | None, Field(description="중소기업 | 중견기업 | 일반(선택)")] = None,
    consumer_service: Annotated[bool | None, Field(description="소비성서비스업(호텔업·여관업, 유흥주점업 등)을 경영하는지(선택)")] = None,
    workers: Annotated[list | None, Field(description="상시근로자·청년등인지 볼 직원 [{name?, age?, military_years?(병역 이행 연수), age_at_contract?(근로계약 체결일 현재 나이), contract_date?(YYYY-MM-DD), contract_months?(근로계약기간 총 개월 — 갱신 포함, 기간의 정함이 없으면 생략), service_months?(근로기간 개월 — 2026년 통합고용), part_time?, monthly_hours?(단시간근로자의 1개월 소정근로시간, 2026년 통합고용은 월 평균 근로시간), fixed_term?(기간제), dispatched?(파견), youth_harmful_workplace?, executive?(임원), foreigner?(외국인), resident?(외국인이 소득세법의 거주자인지), owner_or_family?(최대주주·대표자 본인, 배우자, 직계존비속, 친족), withholding?(근로소득세 원천징수 확인), social_insurance?(국민연금·건강보험 납부 확인), disabled_kind?(장애인 | 상이자 | 5·18민주화운동부상자 | 고엽제후유의증환자), career_break?, defector?(북한이탈주민)}]")] = None,
    startup_reduction: Annotated[bool | None, Field(description="같은 과세연도에 창업중소기업 감면(제6조)을 받는지(선택)")] = None,
    founded: Annotated[str | None, Field(description="창업일 YYYY-MM-DD(선택) — 2025년부터 창업감면과의 관계 판정에 씀")] = None,
    extra_reduction_for_employment: Annotated[bool | None, Field(description="제6조제7항(고용 증가에 따른 추가 감면)을 받는지(선택)")] = None,
    took_employment_increase: Annotated[bool | None, Field(description="고용증대(제29조의7) 공제를 받았는지(선택) — 통합고용 판정에 씀")] = None,
    increase: Annotated[float | None, Field(description="상시근로자 증가 인원(선택) — 2026년 통합고용의 최소고용증가인원수 판정에 씀")] = None,
    fiscal_start_month: Annotated[int | None, Field(description="사업연도가 시작하는 달(1~12, 선택). 역년이 아니면 year는 그 사업연도가 끝나는 해 — 시작한 해의 규정으로 판정('Y.12.31.이 속하는 과세연도'·'Y.1.1. 이후 개시하는 과세연도'가 Y년에 시작한 사업연도), 이월공제 기간만 신고일 기준")] = None,
) -> dict:
    """Requirements for the Korean employment tax credits by tax year — who counts as a regular employee and as a youth-or-equivalent employee, industry exclusion, overlap with the startup reduction, carryforward — checked against the text in force that year. It does not compute tax.

    고용 세액공제 요건 안내 — 고용증대(조세특례제한법 제29조의7)와 통합고용(제29조의8)의 과세연도별 요건(업종, 상시근로자 범위, 청년등 범위, 인원 계산, 공제 기간과 사후관리, 창업감면과의 관계, 이월공제, 신청)과 직원별 판정.
    언제: 직원이 상시근로자 수에 들어가는지(계약직, 단시간근로자, 임원, 대표 가족), 청년등 인원에 들어가는지(나이, 병역, 60세 이상, 경력단절), 창업감면을 받는 해에 고용 공제를 함께 받을 수 있는지 확인할 때.
    반환: {과세연도, 제도, 그 해에 쓸 수 있는 제도, 요건: [{요건, 내용, 근거}], 판정?: [{항목, 판정, 사유, 근거, 인원_환산?}], 한계, 관련 해석, 다음 단계, 확인 시행본}. year를 생략하면 연도별 변화와 입력 구분값.
    연도별로 다름: 제도(2022년까지 고용증대, 2023·2024년 선택, 2025년부터 통합고용), 청년 나이(고용증대 29세, 통합고용 34세), 청년등 범위(2021년 60세 이상, 2025년 경력단절 근로자·북한이탈주민), 창업감면과의 관계(2025.1.1. 이후 창업분은 제6조 전체와 배제), 2026년 통합고용의 상시근로자 범위·인원 계산·최소고용증가인원수.
    세액을 계산하지 않는다(계산 MCP의 employment_increase_credit, integrated_employment_credit). 임원·친족 해당 여부와 경력단절 요건의 실질은 판정하지 않는다. 읽기 전용, 외부 호출 없음. 원문은 law_article, 적용례는 article_addenda.
    """
    return _employment_requirements.guide(year, credit, size, consumer_service, workers, startup_reduction, founded, extra_reduction_for_employment, took_employment_increase, increase, fiscal_start_month)


@mcp.tool(annotations=RO)
@bilingual
def one_house_exemption_guide(
    transfer_date: Annotated[str | None, Field(description="양도일 YYYY-MM-DD(2016-01-01 이후). 생략하면 양도일·취득일별로 달라진 요건 목록")] = None,
    acquisition_date: Annotated[str | None, Field(description="양도하는 주택의 취득일 YYYY-MM-DD(선택) — 보유기간, 2017.8.3. 거주요건 기준일")] = None,
    adjusted_area_at_acquisition: Annotated[bool | None, Field(description="양도하는 주택이 취득 당시 조정대상지역에 있었는지(선택) — 거주 2년 요건")] = None,
    residence_periods: Annotated[list | None, Field(description="거주 기간 [{from: 전입일, to: 전출일 또는 양도일}] (선택, 주민등록 기준)")] = None,
    contract_date: Annotated[str | None, Field(description="양도하는 주택의 매매계약·계약금 지급일 YYYY-MM-DD(선택) — 2017.8.2. 이전 계약 경과조치")] = None,
    homeless_at_contract: Annotated[bool | None, Field(description="계약금 지급일 현재 세대가 무주택이었는지(선택)")] = None,
    contract_before_designation: Annotated[bool | None, Field(description="조정대상지역 공고일 이전에 매매계약·계약금 지급을 했는지(선택) — 시행령 제154조제1항제5호")] = None,
    transfer_price: Annotated[float | None, Field(description="양도가액(주택과 부수토지 전체의 실지거래가액, 원, 선택) — 고가주택 9억원·12억원 판정")] = None,
    other_houses_disposed_date: Annotated[str | None, Field(description="2주택 이상을 보유하다 다른 주택을 모두 처분해 1주택이 된 날 YYYY-MM-DD(선택) — 2021.1.1.~2022.5.9. 양도분 보유기간 기산")] = None,
    new_house_acquisition_date: Annotated[str | None, Field(description="일시적 2주택의 신규 주택 취득일 YYYY-MM-DD(선택) — 양도하는 주택이 종전 주택")] = None,
    new_house_contract_date: Annotated[str | None, Field(description="신규 주택(분양권 포함) 매매계약·계약금 지급일 YYYY-MM-DD(선택) — 2018.9.13.·2019.12.16.·2026.8.3. 경과조치")] = None,
    both_adjusted_at_new_acquisition: Annotated[bool | None, Field(description="신규 주택 취득일 현재 종전 주택과 신규 주택이 모두 조정대상지역인지(선택) — 처분기한 단축. 조정대상지역 공고일 이전에 신규 주택을 취득·계약했으면 false(2022.5.10. 이후 양도분은 제155조제1항제2호가 아니라 제1호 3년)")] = None,
    moved_in_date: Annotated[str | None, Field(description="신규 주택에 세대전원이 전입한 날 YYYY-MM-DD(선택) — 2019.12.17. 이후 취득분의 1년 이내 전입요건")] = None,
    special: Annotated[Literal["상속주택", "동거봉양", "혼인", "농어촌주택"] | None, Field(description="특례 사유(선택)")] = None,
    special_date: Annotated[str | None, Field(description="특례 기준일 YYYY-MM-DD(선택) — 상속개시일, 동거봉양 합가일, 혼인일")] = None,
    rental_registered_date: Annotated[str | None, Field(description="양도 주택을 임대하려고 소득세법 제168조 사업자등록과 민간임대주택법 임대사업자등록을 신청한 날 YYYY-MM-DD(선택) — 구 시행령 제154조제1항제4호 거주요건 면제(2017.9.19.~2020.2.10. 양도분, 그 뒤는 2019.12.16. 이전 신청분만)")] = None,
    rental_rule_kept: Annotated[bool | None, Field(description="임대의무기간 중 양도가 아니고, 2019.2.12. 이후 임대차계약 체결·갱신분의 임대보증금·임대료 연 증가율이 5% 이하인지(선택) — 구 제154조제1항제4호 단서")] = None,
    existing_tenant_lease_end: Annotated[str | None, Field(description="신규 주택 취득일 현재 살고 있던 기존 임차인의 임대차 종료일 YYYY-MM-DD(선택, 취득 후 갱신한 계약 제외) — 2019.12.17. 이후 취득분의 1년 양도·전입 기한을 임대차 종료일까지(2년 한도)로 늘리는 제155조제1항제2호 단서")] = None,
) -> dict:
    """Korean capital gains tax exemption for a one-house household as in force on the transfer date — household definition, holding and residence periods (two-year residence for houses acquired in adjustment areas), temporary two-house disposal deadlines, the high-priced house threshold and main special cases. It does not compute tax.

    1세대 1주택 양도소득세 비과세 요건 안내 — 양도일의 시행본과 개정 부칙으로 1세대 범위(소득세법 제88조제6호, 시행령 제152조의3), 1주택·보유기간·거주기간(시행령 제154조), 일시적 2주택 처분기한과 상속·동거봉양·혼인·농어촌주택 특례(제155조), 고가주택 기준(법 제89조제1항제3호, 시행령 제156조)을 판정한다.
    언제: 집을 팔 때 비과세인지 — 보유 2년·거주 2년을 채웠는지, 조정대상지역 거주요건이 붙는지, 이사하면서 두 채가 된 경우 종전 집을 언제까지 팔아야 하는지, 양도가액이 고가주택 기준을 넘는지 확인할 때.
    입력: transfer_date(필수), 취득일·조정대상지역 여부·거주 기간, 신규 주택 취득일·조정대상지역 여부(일시적 2주택), 양도가액, 특례 사유와 기준일.
    반환: {양도일, 요건: [{요건, 내용, 근거}], 판정?: [{항목, 판정, 사유, 근거}], 한계, 관련 해석, 다음 단계, 확인 시행본, 함께 확인?}. transfer_date를 생략하면 양도일별 변화.
    양도일에 따라 다름: 거주요건(2017.8.3. 이후 취득·2017.9.19. 이후 양도), 임대사업자 거주요건 면제(2017.9.19.~2020.2.10. 양도, 2019.12.16. 이전 등록 신청분은 그 뒤도), 동거봉양 합가 5년 → 10년(2018.2.13. 이후 양도), 다른 주택 처분일 기산(2021.1.1.~2022.5.9. 양도), 조정대상지역 간 일시적 2주택 처분기한(2018.10.23. 2년, 2020.2.11. 1년, 2022.5.10. 2년, 2023.1.12. 3년, 2026.10.1. 2년 — 그 밖은 3년), 고가주택 12억원(2021.12.8. 이후 양도), 혼인 합가 5년 → 10년(2024.11.12. 이후 양도).
    세액과 장기보유특별공제는 계산하지 않는다(계산 MCP의 capital_gains_income·capital_gains_tax). 1세대 구성·주택 해당 여부·조정대상지역 지정은 사실 판단이라 입력값으로 본다. 읽기 전용, 외부 호출 없음. 원문은 law_article(as_of=양도일).
    """
    return _one_house.guide(transfer_date, acquisition_date, adjusted_area_at_acquisition, residence_periods, contract_date, homeless_at_contract,
                            contract_before_designation, transfer_price, other_houses_disposed_date, new_house_acquisition_date, new_house_contract_date,
                            both_adjusted_at_new_acquisition, moved_in_date, special, special_date, rental_registered_date, rental_rule_kept,
                            existing_tenant_lease_end)


@mcp.tool(annotations=RO)
@bilingual
def wage_income_guide(
    year: Annotated[int | None, Field(description="귀속연도(2016~2026). 생략하고 payment_date도 없으면 연도별 변화 목록")] = None,
    payment_date: Annotated[str | None, Field(description="지급일 YYYY-MM-DD(선택) — 식사대(2023.1.1.)·출산·보육 급여(2024.1.1.·2026.1.1.)·출산지원금·직무발명보상금처럼 지급일로 갈리는 개정에 씀. year를 생략하면 지급일의 연도를 귀속연도로 봄")] = None,
    items: Annotated[list | None, Field(description="판정할 항목 [{항목, 월금액|연금액|금액, 지급일?, 조건}] — 항목: 식대(식사제공) | 자가운전보조금(차량: 본인소유|본인명의임차|기타, 업무사용, 실제여비수령) | "
                                                    "연구보조비(연구기관: 교원|연구기관|기업부설연구소|기타) | 보육수당(자녀출생일 목록 또는 자녀수 — 과세기간 개시일 현재 6세 이하) | 출산지원금(금액, 자녀출생일, 지급차수, 특수관계) | "
                                                    "야간근로수당(연금액, 생산직직종, 월정액급여, 직전연도총급여, 광산일용) | 국외근로(국외유형: 일반|원양어업|선박|건설현장|공무원등, 설계) | "
                                                    "직무발명보상금(연금액, 퇴직후, 특수관계, 같은해근로비과세) | 임직원 할인(할인금액, 시가합계, 재판매제한, 공통기준) | 주식매수선택권(재직중행사, 금액) | 임원 퇴직소득 한도 초과액(퇴직일)")] = None,
    employee: Annotated[dict | None, Field(description="근로자 사실(선택) {일급_시급(날·시간 단위로 급여 계산), 업종(건설|하역|기타), 계속고용개월(동일 고용주), 관리기술업무, 정기지급(하역), "
                                                       "외국인, 최초근로일(국내 최초 근로 제공일 YYYY-MM-DD), 특수관계기업} — 일용근로자 판정과 외국인 단일세율(조세특례제한법 제18조의2)")] = None,
) -> dict:
    """Korean wage (employment) income requirements by tax year and payment date — scope of wage income, tax-exempt allowances and their caps (meals, own-car allowance, childcare, childbirth support, overtime for production workers, overseas work, employee invention compensation, employee discounts), daily-worker status and the flat-rate option for foreign employees — checked against the text and transitional rules in force. It does not compute tax.

    근로소득 요건 안내 — 귀속연도·지급일의 시행본과 개정 부칙으로 근로소득 범위(소득세법 제20조, 임원 퇴직소득 한도 초과액 제22조제3항, 주식매수선택권 행사이익 시행령 제38조제1항제17호, 직무발명보상금의 근로·기타 구분),
    비과세 근로소득(법 제12조제3호, 시행령 제12조·제16조·제17조~제17조의5)의 항목별 한도와 과세분, 일용근로자 판정(시행령 제20조), 외국인근로자 단일세율 특례(조세특례제한법 제18조의2)를 판정한다.
    언제: 식대·자가운전보조금·보육수당·출산지원금·야간근로수당·국외근로수당·직무발명보상금이 그 해 얼마까지 비과세인지, 일용근로자로 분리과세되는지, 외국인 직원이 19% 단일세율을 고를 수 있는지, 퇴직 후 받은 보상금이나 스톡옵션 이익이 근로소득인지 확인할 때.
    입력: year(귀속연도) 또는 payment_date(지급일), items(항목·금액·조건), employee(일용·외국인 판정용 사실). 생략한 조건은 판정하지 않고 요건만 보여 줌.
    반환: {귀속연도, 지급일, 조문, 요건: [{구분, 내용, 근거}], 판정?: [{항목, 판정(비과세·일부 과세·과세·확인 필요·근로소득·기타소득), 사유, 근거, 한도, 비과세(월|연), 과세(월|연), 소득구분?}], 합계?, 일용근로자?, 외국인 단일세율?, 한계, 관련 해석, 다음 단계, 확인 시행본}.
    연도·지급일에 따라 다름: 식사대 월 10만원 → 20만원(2023.1.1. 이후 받는 분), 출산·보육 월 10만원 → 20만원(2024.1.1. 이후 지급분) → 자녀 1명당 20만원(2026.1.1. 이후 지급분), 출산지원금 전액(2025.1.1. 이후 신고·연말정산, 2024년 지급분 포함),
    직무발명보상금 2016년 지급분까지 비과세 기타소득 → 연 300만원(2017)·500만원(2019)·700만원(2024), 국외 건설현장 등 월 300만원 → 500만원(2024), 생산직 월정액급여 150만원 → 190만원(2018)·210만원(2019)·260만원(2026)과 직전 총급여 2,500만원 → 3천만원(2020)·3,700만원(2026), 외국인 단일세율 17% → 19%(2017)·적용 기간 5년 → 20년(2023).
    세액·총급여는 계산하지 않는다(계산 MCP의 earned_income_gross_pay·wage_income_tax·daily_worker_withholding). 읽기 전용, 외부 호출 없음. 원문은 law_article(as_of=지급일), 부칙은 article_addenda.
    """
    from . import wage_income as _wage_income
    return _wage_income.guide(year, payment_date, items, employee)


@mcp.tool(annotations=RO)
@bilingual
def tax_crime_guide(
    act_date: Annotated[str | None, Field(description="행위일 YYYY-MM-DD(2016-01-01 이후). 조세포탈은 기수 시기(신고·납부기한이 지난 때 등). 생략하면 범칙행위 목록과 행위일별 변화")] = None,
    offense: Annotated[str | None, Field(description="조세포탈 | 면세유 부정유통 | 면세유류 구입카드 부정발급 | 가짜석유제품 | 무면허 주류 | 체납처분 면탈 | 장부 소각·파기 | 성실신고 방해 | 세금계산서 미발급·거짓기재 | 세금계산서 미수취·거짓수취 | 실물거래 없는 세금계산서 | 명의대여 | 납세증명표지 불법사용 | 원천징수 불이행 | 거짓 근로소득 원천징수영수증 | 해외금융계좌 비밀유지 위반 | 해외금융계좌 신고의무 불이행")] = None,
    evaded_tax: Annotated[float | None, Field(description="포탈세액등(원, 선택) — 조세포탈의 제3조제1항 단서(3억원·5억원) 판정에 씀")] = None,
    tax_due: Annotated[float | None, Field(description="신고·납부하여야 할 세액(원, 선택) — 포탈세액등이 3억원 이상일 때 100분의 30 기준 판정에 씀")] = None,
    annual_evaded_tax: Annotated[float | None, Field(description="연간 포탈세액등(원, 선택) — 특정범죄 가중처벌 등에 관한 법률 제8조(연간 5억원·10억원) 판정에 씀")] = None,
    supply_amount_total: Annotated[float | None, Field(description="공급가액등의 합계액(원, 선택) — 실물거래 없는 세금계산서의 특정범죄 가중처벌(30억원·50억원) 판정에 씀")] = None,
    for_profit: Annotated[bool | None, Field(description="영리 목적인지(선택) — 실물거래 없는 세금계산서의 특정범죄 가중처벌 판정에 씀")] = None,
    unreported_amount: Annotated[float | None, Field(description="해외금융계좌 신고의무 위반금액(원, 선택) — 50억원 초과 판정에 씀")] = None,
    document: Annotated[str | None, Field(description="세금계산서 | 계산서(선택) — 미발급·미수취 행위의 대상 문서. 계산서는 2019.1.1. 시행본부터 제10조제1항·제2항 대상")] = None,
) -> dict:
    """Korean tax crime provisions as in force on the date of the act — applicable article, elements, statutory penalty, amount thresholds, aggravated punishment, complaint requirement, limitation period and corporate liability. It does not decide guilt or a sentence.

    조세범 처벌법 요건 안내 — 행위일의 시행본으로 적용 조문, 구성요건, 법정형, 금액 기준(제3조제1항 단서, 특정범죄 가중처벌 등에 관한 법률 제8조·제8조의2, 해외금융계좌 50억원), 고발(제21조), 공소시효(제22조), 양벌규정(제18조)을 돌려준다.
    언제: 조세포탈, 거짓 세금계산서 발급·수취, 명의대여, 원천징수한 세금 미납부, 체납처분 면탈 같은 행위가 어느 조문에 걸리고 법정형과 가중처벌 기준이 무엇인지, 고발이 있어야 하는지, 공소시효가 몇 년인지 확인할 때.
    반환: {행위일, 적용 시행본, 범칙행위, 조문, 구성요건, 법정형, 병과·가중·감경?, 부정한 행위?, 기수 시기?, 판정?: [{항목, 판정(해당·해당 아님·확인 필요·대상·대상 아님), 사유, 법정형?, 근거}], 공통 규정, 한계, 다음 단계, 확인 시행본}. 입력을 모두 생략하면 범칙행위 목록과 행위일별 변화.
    행위일에 따라 다름: 제10조제1항·제2항의 계산서(2019.1.1.부터), 제14조의 근로장려금 목적(2019.1.1.부터), 제15조·제16조 해외금융계좌 벌칙(2019.1.1.부터), 인용 조문(2021.1.1.).
    형량·벌금액·통고처분 금액을 정하지 않는다. 고의와 부정한 행위의 실질, 정당한 사유, 영리 목적은 판정하지 않는다. 2016.1.1. 전 행위와 지방세·관세 포탈은 다루지 않는다. 읽기 전용, 외부 호출 없음. 원문은 law_article(as_of=행위일).
    """
    return _tax_crime.guide(act_date, offense, evaded_tax, tax_due, annual_evaded_tax, supply_amount_total, for_profit, unreported_amount, document)


@mcp.tool(annotations=RO)
@bilingual
def retirement_income_guide(
    retirement_date: Annotated[str | None, Field(description="퇴직일 YYYY-MM-DD(2016-01-01~2026-12-31, 그 뒤는 법제처 연혁에 새 개정이 없을 때만). 중간정산은 지급받은 날, 퇴직판정 특례는 사유 발생일. 생략하면 퇴직일별로 달라진 요건 목록")] = None,
    executive: Annotated[bool | None, Field(description="임원(법인세법 시행령 제40조제1항 각 호의 직무 종사자)인지(선택) — 임원 퇴직소득 한도 판정")] = None,
    event: Annotated[Literal["퇴직", "종업원이 임원", "조직변경·전출", "상근임원이 비상근임원", "비정규직이 정규직", "중간정산"] | None, Field(description="사유(선택, 기본 퇴직) — 시행령 제43조 퇴직판정 특례·중간정산")] = None,
    benefit_paid: Annotated[bool | None, Field(description="퇴직판정 특례 사유에서 퇴직급여를 실제로 받았는지(선택)")] = None,
    interim_reason: Annotated[Literal["근로자퇴직급여보장법 시행령 제3조제1항 사유", "퇴직연금제도 폐지", "그 밖의 사유"] | None, Field(description="중간정산 사유(선택) — 시행령 제43조제2항")] = None,
    service_start_date: Annotated[str | None, Field(description="임원 한도 계산 근무기간 시작일 YYYY-MM-DD(선택) — 임원 취임 때 퇴직금을 정산받았으면 임원 근무 시작일")] = None,
    retirement_income: Annotated[float | None, Field(description="퇴직소득금액(원, 비과세·공적연금 일시금 제외, 선택) — 임원 한도 초과분 판정")] = None,
    salary_3y_to_2019: Annotated[float | None, Field(description="2019.12.31.부터 소급 3년(2012.1.1.~2019.12.31. 근무기간이 3년 미만이면 그 기간) 총급여 합계(원, 비과세 제외, 선택) — 2020.1.1. 이후 퇴직 임원의 3배 구간")] = None,
    salary_3y_before_retirement: Annotated[float | None, Field(description="퇴직일부터 소급 3년(2020.1.1. 이후 근무기간, 2019년 이전 퇴직은 전체 근무기간이 3년 미만이면 그 기간) 총급여 합계(원, 비과세 제외, 선택)")] = None,
    pre2012_retirement_income: Annotated[float | None, Field(description="2011.12.31.에 퇴직했다고 가정할 때 퇴직소득금액(원, 선택) — 생략하면 근무기간 비율로 계산(시행령 제42조의2제6항)")] = None,
    years_of_service: Annotated[int | None, Field(description="근속연수(년, 1년 미만은 1년, 선택) — 근속연수공제 종전표·개정표 판정", ge=1)] = None,
    deferral: Annotated[Literal["퇴직일 현재 연금계좌", "연금계좌로 지급", "지급 후 연금계좌 입금", "이연 안 함"] | None, Field(description="과세이연 방식(선택) — 법 제146조제2항")] = None,
    paid_date: Annotated[str | None, Field(description="퇴직소득을 지급받은 날 YYYY-MM-DD(선택) — 60일 이내 연금계좌 입금 판정")] = None,
    pension_deposit_date: Annotated[str | None, Field(description="연금계좌에 입금한 날 YYYY-MM-DD(선택)")] = None,
) -> dict:
    """Korean retirement income requirements as in force on the retirement date — scope of retirement income, actual retirement and deemed non-retirement, interim settlement, the executive retirement income cap (3x for 2012-2019 service, 2x from 2020, pre-2012 accrual excluded; excess is wage income), retirement income deductions, tax deferral via pension accounts, timing and exemptions. It does not compute tax.

    퇴직소득 요건 안내 — 퇴직일의 시행본과 개정 부칙으로 퇴직소득 범위(소득세법 제22조, 시행령 제42조의2), 현실적 퇴직과 퇴직으로 보지 않는 경우·중간정산(시행령 제43조), 임원 퇴직소득 한도(법 제22조제3항 — 근무기간 구간별 배수, 초과분 근로소득), 퇴직소득공제(근속연수공제·환산급여공제, 법 제48조)와 세액계산 개요, 과세이연(법 제146조제2항, 이연퇴직소득), 수입시기(시행령 제50조제2항), 비과세(법 제12조제3호)를 판정한다.
    언제: 퇴직금이 퇴직소득인지, 임원으로 승진·전출·중간정산 때 퇴직으로 보는지, 임원 퇴직금 중 한도를 넘어 근로소득이 되는 금액이 얼마인지, 근속연수공제가 어느 표로 적용되는지, 연금계좌로 옮기면 과세이연되는지 확인할 때.
    입력: retirement_date(필수), 임원 여부·근무 시작일·구간별 총급여·퇴직소득금액(임원 한도), 사유·퇴직급여 수령 여부·중간정산 사유, 근속연수, 과세이연 방식·지급일·입금일.
    반환: {퇴직일, 사유, 요건: [{항목, 내용, 기간별 배수?, 근거}], 판정?: [{항목, 판정, 사유, 기간별 배수?, 한도액?, 근로소득으로 보는 금액?, 근거}], 한계, 관련 해석, 다음 단계, 확인 시행본}. retirement_date를 생략하면 퇴직일별 변화.
    퇴직일에 따라 다름: 임원 한도(2020.1.1. 이후 퇴직은 2012~2019년 근무 3배·2020년 이후 근무 2배, 그 전 퇴직은 2012년 이후 근무 3배), 해외 파견 급여 포함·비정규직 정규직 전환 특례(2020.2.11.), 근속연수공제 개정표(2023.1.1. 이후 퇴직), 2016~2019년 퇴직의 종전·개정 세액 혼합 비율.
    세액은 계산하지 않는다(계산 MCP의 retirement_income_tax). 현실적 퇴직·임원 해당 여부는 사실 판단이라 입력값으로 본다. 근로자퇴직급여 보장법의 중간정산 세부 사유는 다루지 않는다. 읽기 전용, 외부 호출 없음. 원문은 law_article(as_of=퇴직일).
    """
    from . import retirement_income as _retirement_income
    return _retirement_income.guide(retirement_date, executive, event, benefit_paid, interim_reason, service_start_date, retirement_income,
                                    salary_3y_to_2019, salary_3y_before_retirement, pre2012_retirement_income, years_of_service, deferral,
                                    paid_date, pension_deposit_date)


@mcp.tool(annotations=RO)
@bilingual
def tax_crime_procedure_guide(
    decision_date: Annotated[str | None, Field(description="절차 시점 YYYY-MM-DD(2016-01-01 이후) — 그 날짜의 조세범 처벌절차법·시행령으로 안내. 생략하면 날짜별 변화")] = None,
    offense_article: Annotated[int | None, Field(description="조세범 처벌법 조 번호(3~16, 선택) — 범칙행위 범위·선정 심의 판정")] = None,
    evasion_proviso: Annotated[bool | None, Field(description="조세포탈이 제3조제1항 단서(3억·5억원 기준)에 해당하는지(선택) — 영장 없는 압수 '장기 3년 이상' 판정")] = None,
    offense_paragraph: Annotated[int | None, Field(description="조세범 처벌법 항 번호(선택) — 제7조·제9조·제10조·제11조·제13조는 항마다 법정형이 달라 영장 없는 압수 판정에 씀. 생략하면 항별로 안내")] = None,
    annual_reported_revenue: Annotated[float | None, Field(description="연간 신고수입금액(원, 선택) — 의무 조세범칙조사 기준(시행령 제6조) 판정")] = None,
    annual_suspected_evasion: Annotated[float | None, Field(description="연간 조세포탈 혐의금액(원, 선택)")] = None,
    expected_evaded_tax: Annotated[float | None, Field(description="조세포탈 예상세액(원, 가산세 제외, 선택) — 연간 5억원 기준")] = None,
    filed_return: Annotated[bool | None, Field(description="과세표준신고서를 냈는지(선택) — 안 냈으면 신고수입금액을 20억원 미만으로 봄")] = None,
    registered: Annotated[bool | None, Field(description="사업자등록을 했는지(선택) — 안 했으면 신고수입금액을 20억원 미만으로 봄")] = None,
    in_progress: Annotated[bool | None, Field(description="조세범칙행위가 진행 중인지(선택)")] = None,
    flight_or_destroy_risk: Annotated[bool | None, Field(description="도주·증거인멸 우려가 있는지(선택, 사실 판단은 입력값)")] = None,
    prison_likely: Annotated[bool | None, Field(description="정상에 따라 징역형에 처할 것으로 판단되는지(선택) — 즉시 고발 사유")] = None,
    cannot_pay: Annotated[bool | None, Field(description="통고대로 이행할 자금·납부 능력이 없는지(선택) — 즉시 고발 사유")] = None,
    unreachable: Annotated[bool | None, Field(description="거소 불명·서류 수령 거부로 통고할 수 없는지(선택) — 즉시 고발 사유")] = None,
    investigation_end_date: Annotated[str | None, Field(description="조세범칙조사를 마친 날 YYYY-MM-DD(선택) — 통고 기한 10일")] = None,
    committee_resolution_date: Annotated[str | None, Field(description="위원회 의결일 YYYY-MM-DD(선택) — 위원회 사건의 통고 기한 기산일")] = None,
    notice_date: Annotated[str | None, Field(description="통고처분일 YYYY-MM-DD(선택) — 공소시효 정지·중단, 불복, 납부 방법")] = None,
    notice_served_date: Annotated[str | None, Field(description="통고서 송달일 YYYY-MM-DD(선택) — 15일 불이행 고발")] = None,
    paid_date: Annotated[str | None, Field(description="통고대로 이행한 날 YYYY-MM-DD(선택)")] = None,
    accused_date: Annotated[str | None, Field(description="고발일 YYYY-MM-DD(선택)")] = None,
) -> dict:
    """Korean tax crime investigation procedure as in force on the given date — who decides each stage (selection, deliberation committee, investigation, notice disposition, complaint, no-charge), mandatory triggers and deadlines. It does not decide guilt.

    조세범칙조사 절차 안내 — 조세범 처벌절차법·시행령으로 대상 선정(의무 기준), 조세범칙조사심의위원회(구성·심의 사항), 조사(영장·예외), 처분(통고처분·고발·무혐의)의 결정 주체와 근거, 즉시 고발·불이행 고발 의무, 통고 기한, 통고처분과 공소시효(중단·정지), 불복 제외를 날짜별 시행본으로 돌려준다.
    언제: 조세범칙조사가 어떤 단계로 진행되고 누가 결정하는지, 금액이 의무 조사 기준에 드는지, 위원회 심의가 필요한지, 통고처분 뒤 언제 고발되는지, 공소시효가 어떻게 되는지 확인할 때.
    반환: {기준일, 날짜별 규정, 절차: [{단계, 내용, 주체, 근거}], 판정: [{항목, 판정, 사유, 근거}], 한계, 다음 단계, 확인 시행본}. decision_date를 생략하면 날짜별 변화.
    날짜에 따라 다름: 범칙행위 범위(2019.1.1. 제3조~제16조), 위원회 정원(2016.3.29.)·위촉위원(2016.12.5.)·회의 구성(2023.2.28.), 처분 없는 종결 심의·영장 없는 압수 한정·납부 방법·공소시효 정지(2023.1.17.), 세무공무원 지명권자 지방공소청장·압수물 인계처 사법경찰관(2026.10.2.).
    벌금상당액을 계산하지 않는다(계산 MCP의 tax_crime_settlement_amount). 범칙행위·고의·정상 판단은 하지 않는다. 국세청 훈령(조사사무처리규정 제87조~제101조)의 실무 기한은 한계에 참고로 적는다. 읽기 전용, 외부 호출 없음.
    """
    return _tax_crime_proc.guide(decision_date, offense_article, evasion_proviso, annual_reported_revenue, annual_suspected_evasion, expected_evaded_tax,
                                 filed_return, registered, in_progress, flight_or_destroy_risk, prison_likely, cannot_pay, unreachable,
                                 investigation_end_date, committee_resolution_date, notice_date, notice_served_date, paid_date, accused_date,
                                 offense_paragraph=offense_paragraph)


@mcp.tool(annotations=RO)
def tax_audit_procedure_check(
    issues: Annotated[list[_tax_audit_proc.Issue], Field(min_length=1, description="판정할 쟁점 하나 이상")],
    facts: Annotated[_tax_audit_proc.AuditFacts, Field(description="확인된 사실만 입력. 모르는 사실은 생략")],
    as_of: Annotated[date, Field(description="절차 판정 기준일 YYYY-MM-DD")],
    lang: LangT = "ko",
) -> dict:
    """Check Korean tax audit procedure against the National Tax Basic Act as of a given date.

    언제: 중복조사 금지, 사전통지 기한·생략, 연기신청, 조사기간·연장, 범위확대, 결과 서면통지 기한을 확인할 때.
    사전통지는 2024-01-01부터, 나머지 쟁점은 2026-07-01부터 응답의 '확인 기준일'까지 판정한다.
    날짜는 YYYY-MM-DD, 금액은 원 단위. 판정·사유·추가 필요 사실·시행 여부·원문 링크를 쟁점별로 반환한다.
    반환: {기준일, 확인 기준일, 판정: [{쟁점, 기준일 시행 원문 확인, 근거, 판정, 사유, 추가 필요 사실, 함께 확인?}], 다시 조회?, 연혁 재확인?}.
    확인 기준일 뒤 기준일은 법제처 연혁에 새 시행본이 없을 때만 판정하고 '연혁 재확인'을 붙인다(LAW_OC 필요).
    오늘보다 뒤의 기준일은 오늘 공포된 개정까지만 반영하고 '앞날 기준일'을 적는다.
    읽기 전용. 확인 기준일 이내는 외부 호출 없음.
    """
    rechecked = _verified_window.recheck(
        ("국세기본법", "국세기본법 시행령"), _tax_audit_proc._LAST_VERIFIED, as_of, "세무조사")
    result = _tax_audit_proc.check(issues, facts, as_of, _verified_window.span(rechecked))
    if rechecked:
        result["연혁 재확인"] = rechecked
    return i18n.english(result, translate=False) if lang == "en" else result


@mcp.tool(annotations=RO)
@bilingual
def nominee_trust_guide(
    trust_type: Annotated[str | None, Field(description="타인명의(명의자 명의로 등기등·명의개서) | 명의개서해태(취득 후 실제소유자 명의로 개서하지 않음). 생략하면 날짜별 변화와 입력 구분값")] = None,
    asset_type: Annotated[str | None, Field(description="비상장주식 | 상장주식 | 출자지분 | 사채 | 차량 | 선박 | 항공기 | 건설기계 | 기타등록재산 | 토지 | 건물 | 예금·금전")] = None,
    registration_date: Annotated[str | None, Field(description="명의자 명의로 등기등·명의개서를 한 날 YYYY-MM-DD(타인명의 유형의 증여의제일)")] = None,
    acquisition_date: Annotated[str | None, Field(description="실제소유자의 소유권취득일 YYYY-MM-DD(명의개서해태 유형 — 다음 해 말일의 다음 날이 증여의제일, 평가기준일)")] = None,
    agreement: Annotated[str | None, Field(description="명의신탁 합의 여부(선택): 합의 | 명의도용 | 모름")] = None,
    exception: Annotated[str | None, Field(description="적용 제외·추정 배제 사유(선택): 신탁재산 | 비거주자_법정대리인 | 양도세신고_변경신고 | 상속세신고_포함 | 양도담보")] = None,
    origin: Annotated[str | None, Field(description="재산의 내력(선택): 최초 | 매도대금_재취득 | 합병신주 | 유상증자신주 | 무상주 | 신탁자사망_상속 | 기존수탁주식_양수 | 수탁자사망_상속인명의")] = None,
    nominee_kind: Annotated[str | None, Field(description="명의자: 개인 | 영리법인 | 비영리법인(선택)")] = None,
    avoided_taxes: Annotated[list | None, Field(description="명의신탁으로 회피될 수 있던 조세 목록(선택) — 예: 배당 종합과세, 과점주주 간주취득세, 과점주주 제2차 납세의무, 양도소득세 대주주")] = None,
    non_tax_purposes: Annotated[list | None, Field(description="조세 외 목적 목록(선택) — 예: 발기인 수 충족, 대주주 공시요건 회피, 체류자격")] = None,
    inheritance_return_date: Annotated[str | None, Field(description="상속세 신고일 YYYY-MM-DD(선택) — 상속세신고_포함 추정 배제는 2016.1.1. 이후 신고분")] = None,
    inheritance_return_type: Annotated[str | None, Field(description="정기 | 수정 | 기한후(선택)")] = None,
    foreknown: Annotated[bool | None, Field(description="결정·경정을 미리 알고 한 수정신고·기한 후 신고인지(선택)")] = None,
    no_shareholder_register: Annotated[bool | None, Field(description="주주명부·사원명부가 없는지(선택) — 주식등변동상황명세서로 판정, 증여일 규정")] = None,
    restored_to: Annotated[str | None, Field(description="실명 환원 상대(선택): 실제소유자 | 제3자")] = None,
    restored_date: Annotated[str | None, Field(description="환원·이전일 YYYY-MM-DD(선택)")] = None,
    filed: Annotated[bool | None, Field(description="증여세 신고 여부(선택) — 부과제척기간 10년·15년")] = None,
    asset_value: Annotated[float | None, Field(description="재산 가액(원, 선택) — 계산 MCP 인자 미리 채움")] = None,
    transfer_date: Annotated[str | None, Field(description="주주명부가 없는 법인일 때 증여세·양도소득세 신고서에 적힌 소유권이전일, 없으면 주식등변동상황명세서의 거래일 YYYY-MM-DD(선택)")] = None,
    additional_holidays: Annotated[list[str] | None, Field(description="신고기한 무렵의 설·추석 연휴·대체공휴일·임시공휴일 YYYY-MM-DD 목록(선택) — 공휴일표가 없는 해에 씀")] = None,
) -> dict:
    """Korean deemed gift on nominee-held (title-trusted) property — Inheritance and Gift Tax Act Article 45-2 — as in force on the deemed gift date: covered assets, presumption of a tax-avoidance purpose and rebuttal, failure to transfer title, timing and valuation date, taxpayer (actual owner for deemed gifts on or after 2019-01-01, nominee's secondary property liability), aggregation and tax base, filing deadline, assessment period, restoration, case law on repeated taxation, corporate links, and the Real Estate Real Name Act for land and buildings. It does not compute tax.

    명의신탁재산의 증여 의제 안내 — 상속세 및 증여세법 제45조의2를 증여의제일의 시행본으로: 대상 재산(등기등이 필요한 재산, 토지·건물 제외), 조세회피목적 추정과 반증, 명의개서 해태 의제, 증여시기·평가기준일, 납세의무자(2019.1.1. 이후 의제분은 실제소유자, 명의자 물적납세의무), 합산배제·과세표준(증여재산공제 없음), 신고기한, 부과제척기간, 실명 환원, 반복 과세 제한 판례, 법인 쪽(주식등변동상황명세서, 과점주주 제2차 납세의무·간주취득세), 토지·건물이면 부동산실명법 안내.
    언제: 차명주식·차명 등록재산이 증여의제에 걸리는지, 누가 증여세를 내는지, 언제가 증여일·평가기준일인지, 조세회피목적을 반증할 수 있는지, 합병신주·매도대금 재취득·유상증자 신주가 다시 과세되는지, 제척기간이 몇 년인지 확인할 때.
    입력: trust_type, asset_type, registration_date(타인명의) 또는 acquisition_date(명의개서해태), 선택으로 agreement, exception, origin, nominee_kind, avoided_taxes, non_tax_purposes, filed, transfer_date(주주명부 없는 법인), additional_holidays.
    반환: {증여의제일, 적용 규정, 증여의제: {판정, 사유}, 증여시기, 납세의무, 세액 계산 요소, 부과제척기간, 판정: [{항목, 판정, 사유, 근거?, 판례?}], 실명 환원?, 법인 연계?, 계산 다음 단계?, 한계, 다음 단계, 확인 시행본}. 토지·건물이면 {증여의제, 부동산}.
    날짜에 따라 다름: 2019.1.1. 이후 의제분 납세의무자·연대·물적납세의무·관할·합산배제(2018.12.31. 이전 취득 해태분은 부칙 제6조로 종전), 2016.1.1. 상속세 신고 추정 배제, 2020.1.1. 주주명부 없는 경우 증여일.
    세액은 계산 MCP의 nominee_gift_tax. 조세회피목적·합의의 실질은 판정하지 않는다. 부동산실명법 과징금·이행강제금은 기준(제5조·제6조, 시행령 별표)을 안내하되 금액은 계산하지 않는다. 읽기 전용, 외부 호출 없음.
    """
    return _nominee_trust.guide(trust_type, asset_type, registration_date, acquisition_date, agreement, exception, origin, nominee_kind,
                                avoided_taxes, non_tax_purposes, inheritance_return_date, inheritance_return_type, foreknown,
                                no_shareholder_register, restored_to, restored_date, filed, asset_value, transfer_date, additional_holidays)


@mcp.tool(annotations=RO)
@bilingual
def other_income_guide(
    date: Annotated[str | None, Field(description="지급일(수입시기) YYYY-MM-DD(2016-01-01~2026-12-31, 그 뒤는 법제처 연혁에 새 개정이 없을 때만) — 서화·골동품은 양도일, 투표권 환급금·슬롯머신은 원인 발생일. 생략하면 날짜별 변화와 입력값 목록")] = None,
    income_item: Annotated[str | None, Field(description="기타소득 항목: 상금 | 공익상금 | 복권 | 경품 | 사행행위 | 투표권환급금 | 저작권양도 | 영화필름등 | 산업재산권등 | 일시대여 | 통신판매중개대여 | 지역권지상권 | 위약금배상금 | 주택입주지체상금 | 유실물 | 무주물 | 특수관계경제적이익 | 슬롯머신 | 원고료인세 | 알선수수료 | 사례금 | 공제부금해지 | 일시적인적용역 | 기타소득처분 | 연금외수령 | 주식매수선택권 | 직무발명보상금 | 뇌물 | 알선수재 | 서화골동품 | 종교인소득 | 가상자산 (강연료·원고료·위약금·서화 같은 별칭도 됨)")] = None,
    amount: Annotated[float | None, Field(description="받은 금액(원, 건별, 선택) — 의제 필요경비·기타소득금액·과세최저한·원천징수세액 계산")] = None,
    facts: Annotated[dict | None, Field(description="사실관계(선택) — recurring(계속·반복), deposit_forfeited(계약금이 위약금으로 대체), holding_10y(서화 보유 10년 이상), living_domestic_artist(생존 국내 원작자), business_premises(서화 사업장·사업자등록), national_heritage, to_museum, nontaxable_award(시행령 제18조제1항 상 등), retired(직무발명 퇴직 후), related_party, employment_exempt_used(원), religious_as_wage(종교인소득 근로소득 선택), unpaid_committee(무보수 위원 수당), actual_expense(원), annual_rent_8_2(원), ticket_total(원), refund_per_vote(원), refund_multiple, annual_separable_income(원), withheld")] = None,
) -> dict:
    """Korean other income (Income Tax Act Article 21) as in force on the payment date (2016-2026): which item applies, deemed necessary expense rate by date (80% to 70% from 2018-04-01 to 60% from 2019), minimum taxable threshold (Article 84), separate taxation (elective up to KRW 3 million or mandatory), withholding rate (Article 129), and non-taxable other income (Article 12(5)). It does not compute final tax.

    기타소득 요건 안내 — 소득세법 제21조를 지급일(수입시기)의 시행본으로: 소득 구분(각 호), 필요경비(의제율 연도별), 과세최저한(제84조), 분리과세(제14조제3항제8호 — 300만원 이하 선택·복권 등 무조건), 원천징수세율(제129조제1항제6호 — 20%, 복권 등 3억원 초과분 30%, 연금외수령·공제부금 해지 15%), 비과세(제12조제5호), 종교인소득 근로소득 선택, 가상자산 시행 유예를 판정한다.
    언제: 강연료·원고료·위약금·상금·서화 양도대금 등이 기타소득인지, 필요경비를 몇 % 인정하는지, 과세최저한에 드는지, 분리과세를 고를 수 있는지, 원천징수세율이 얼마인지, 비과세인지 확인할 때.
    입력: date(지급일·수입시기), income_item, 선택으로 amount, facts(사실관계 플래그).
    반환: {기준일, 과세기간, 소득, 판정: [{항목(소득 구분·필요경비·과세최저한·분리과세·원천징수세율·비과세 등), 판정, 사유, 근거}], 원천징수세액?, 계산 다음 단계?, 관련 해석, 한계, 다음 단계, 확인 시행본, '원천징수세액(소득세)'?}. date·income_item을 생략하면 날짜별 변화와 입력값 목록.
    날짜에 따라 다름: 의제율 80%(~2018.3.31.)·70%(2018.4.1.~)·60%(2019 과세기간~), 서화 필요경비(2020)·소득 구분(2021.1.1. 양도분), 투표권·슬롯머신 과세최저한(2016.7.1.), 복권 과세최저한 200만원(2023.1.1.), 분리과세 선택 대상 호(2018·2019·2020), 직무발명 비과세 한도(300만·500만·700만원), 가상자산(2027.1.1. 이후 양도분).
    세액 계산은 계산 MCP의 other_income_aggregate(종교인소득은 religious_income). 일시적·계속적 등 사실 판단은 입력값으로만 쓴다. amount를 주면 필요경비·기타소득금액을 함께 보여 주는데, 이는 과세최저한·분리과세(300만원) 판정에 쓰는 값이다 — 신고·원천징수할 세액은 계산 MCP 결과를 쓴다. 종교인소득 필요경비는 시행령 제87조제3호 표(받은 금액 구간별)로 계산한다. 읽기 전용, 외부 호출 없음.
    """
    from . import other_income as _other_income
    return _other_income.guide(date, income_item, amount, facts)


@mcp.tool(annotations=RO)
@bilingual
def sponsorship_payment_guide(
    payment_date: Annotated[str | None, Field(description="지급일 YYYY-MM-DD(2026-01-01~2026-12-31, 그 뒤는 법제처 연혁에 새 개정이 없을 때만). 생략하면 입력값 목록")] = None,
    rows: Annotated[list[dict] | None, Field(description="지급 행 목록(50행까지). 행 키: 받는_사람(국내개인 | 국내과세사업자 | 국내면세사업자 | 해외개인 | 해외법인), 형태(현금 | 제품 | 판매연동수수료, 기본 현금), 금액(원, 제품은 시가), 이름, 게시_의무, 견본품, 계속_반복, 물적시설_고용, 국가, 용역_제공_장소(국내 | 국외), 콘텐츠_이용허락, 미화_금액(해외 한 건, 달러) — true/false 값은 모르면 생략")] = None,
    payer_vat_exempt_business: Annotated[bool | None, Field(description="지급자가 면세사업을 하는지 — 해외 행의 부가가치세 대리납부 판정(선택)")] = None,
) -> dict:
    """Sponsorship to influencers, row by row — cash (withholding basis and rate, evidence, VAT) and products given in Korea (VAT only): values for the calculation server and fact questions. It assembles existing guides.

    협찬비(현금)·제품 제공(시딩) 행 판정 — 받는 쪽(국내 개인·과세사업자·면세사업자·해외 개인·법인)별로 원천징수 여부·세율의 근거 조문, 증빙, 부가가치세 처리, 계산 MCP에 넘길 값을 한 번에 돌려준다.
    언제: 인플루언서·크리에이터에게 준 광고·게시 대가나 제품을 여러 건 점검할 때.
    반환: {지급일, 요약, 행: [{행, 상태(판정함·확인 필요·판정하지 않음), 결론, 판정, 확인할 사실, 넘길 값, 쓴 도구}], 질문 목록: [{질문, 답에 따라 바뀌는 것, 행}], 한계, 확인 시행본, 질문 안내?, 다음 단계?}.
    새 판정 규칙이 아니라 other_income_guide·royalty_withholding_guide와 원문 대조 조문을 조립한다. 모르는 사실은 되묻지 않고 질문 목록으로 낸다.
    국내에서 준 제품은 부가가치세까지만 판정한다(받는 사람의 소득·현물 원천징수는 미판정). 판매 연동 수수료, 해외로 보낸 제품은 해석을 찾지 못해 사유와 질문만 낸다. 세액은 계산 MCP. 읽기 전용.
    """
    from . import sponsorship as _sponsorship
    return _sponsorship.guide(payment_date, rows, payer_vat_exempt_business)


@mcp.tool(annotations=RO)
@bilingual
def transfer_pricing_report(
    section: Annotated[str, Field(description="목차 번호(선택). 'Ⅱ'(장 전체, '2'도 됨) 또는 'Ⅱ-7'('2-7'도 됨). 생략하면 24개 항목 전부")] = "",
    keyword: Annotated[str, Field(description="제목·작성방법·준비 자료에 들어 있는 말로 좁히기(선택). 예: '다년도', '차이 조정', '계약서'")] = "",
) -> dict:
    """Transfer pricing report outline following the Korean Local File form — per item: how to write it, facts to prepare, statutory basis, OECD guideline paragraphs, related decisions.

    정상가격 검토 보고서 뼈대 — 개별기업보고서(국조칙 별지 제13호) 목차 24개 항목별 작성방법, 준비할 사실·자료, 근거 조문, OECD 이전가격지침 문단, 쓸 도구, 관련 결정례 + 분석절차 아홉 단계(시행규칙 제7조).
    언제: 해외 자회사·모회사와의 거래에 대해 정상가격 검토 보고서나 개별기업보고서를 쓸 때 무엇을 어떤 순서로 채울지 정할 때.
    반환: {항목: [{번호, 장, 제목, 작성방법, 준비할 사실·자료, 근거, OECD 지침 문단?, 도구?, 관련 결정례?}], 전체건수, 분석절차, 제출 의무, 확인 시행본, 한계, 다음 단계}.
    목차와 작성방법은 서식 원문(2026.3.20. 시행본)을 옮긴 것. 정상가격을 산출하지 않고 거래가격이 정상가격인지 판정하지 않는다. 읽기 전용, 외부 호출 없음.
    """
    return _tp_report.outline(section, keyword)


@mcp.tool(annotations=RO)
@bilingual
def transfer_pricing_far(
    parties: Annotated[dict | None, Field(description="거래 당사자 {이름: {기능: [..], 자산: [..], 고유무형자산: true|false}} — 둘 이상. 기능 예: 설계·제조·조립·연구·개발·용역·구매·유통·마케팅·광고·운송·재무·관리. 생략하면 질문지를 돌려줌")] = None,
    risks: Annotated[list | None, Field(description="위험 목록 [{위험, 계약상(계약상 부담자 이름), 손익귀속(이익·손실이 실제 귀속된 쪽), 관리통제: [이름], 재정능력: [이름]}] — 위험 예: 시장위험·투자위험·재무위험·신용위험·재고위험")] = None,
    facts: Annotated[dict | None, Field(description="사실관계(값 true/false, 선택) — internal_comparable: 특수관계 없는 자와의 같은·유사 거래 가격 있음 / tested_resells_to_third_parties: 분석대상 당사자가 제3자에게 재판매 / tested_processing_or_manufacturing: 분석대상 당사자가 중요한 가공·제조 수행 / tested_bears_inventory: 분석대상 당사자가 재고 부담 / intermediate_goods_or_services: 중간재 거래 또는 용역 제공 / asset_intensive: 자산 집약적 활동 / both_unique_intangibles: 양쪽이 특수한 무형자산 형성에 관여")] = None,
    tested_party: Annotated[str, Field(description="분석대상 당사자로 보려는 쪽의 이름(선택) — 생략하면 도구가 고른 후보 기준")] = "",
) -> dict:
    """Functions-assets-risks analysis for a related-party transaction under the Korean rules — risk allocation steps, tested party candidate, method suitability and profit level indicators by statutory wording.

    기능·자산·위험 분석 — 거래 당사자의 사실관계를 시행규칙 제6조·제10조의 틀로 정리. 위험은 계약상 부담자 → 손익의 실제 귀속 → 관리·통제 기능과 재정적 능력 순으로 부담자를 정함(제10조).
    언제: 본사와 해외법인 중 누가 어떤 기능·위험을 지는지 정리해 분석대상 당사자, 산출방법, 이익 지표의 논거를 세울 때(개별기업보고서 Ⅱ-7·Ⅱ-8·Ⅱ-9).
    반환: {당사자별 기능·자산·위험, 위험 분석: [{위험, 부담자, 결론, 재배분?, 경로}], 분석대상 당사자: {후보, 이유, 근거, OECD 지침 문단}, 산출방법 적합성: [{방법, 적합성, 이유, 근거}], 거래순이익률 지표?, 쟁점?, 보고서 항목, 비교대상 선정, 계산 다음 단계, 근거, OECD 지침, 한계}(parties를 줄 때). parties 없이 부르면 {질문지(비교가능성 일곱 요소별), 위험 분석 순서, 입력 형식, 근거, OECD 지침 문단, 보고서 항목, 비교대상 선정, 계산 다음 단계}.
      비교대상 선정: 거래의 독립성(국조법 기본통칙 8-0…1 — 특수관계기업 간 거래 자료는 비교대상거래로 못 씀, OECD 지침 3.24-3.26), 실질 지배 기준(시행령 제2조제2항: 임원 절반·거래 의존 50%·자금 50%·지식재산 50% 등), 사분위(기본통칙 8-15…1: 위치 (n+2)/4·(3n+2)/4, 소수면 관례상 인접 두 값 평균), 기능 유사성 판례.
      계산 다음 단계: 계산 MCP kr_comparable_candidates → kr_comparable_profile_compare → tp_comparable_screen → arm_length_range.
    '문언상 맞음'은 시행규칙 제6조제2항의 적합성 평가 문언에 맞는다는 뜻일 뿐 — 가장 합리적인 방법은 시행령 제14조제1항 기준으로 판단. 입력한 사실이 맞는지, 정상가격인지는 판정하지 않는다. 읽기 전용, 외부 호출 없음.
    """
    return _tp_report.far(parties, risks, facts, tested_party)


@mcp.tool(annotations=RO)
@bilingual
def transfer_pricing_cases(
    issue: Annotated[str, Field(description="쟁점(선택, 일부만 써도 됨) — 입증책임·다년도 자료·비교대상 선정·비교대상 독립성·분석대상 당사자·차이 조정·판매·생산 자회사와의 거래·정상이자율·지급보증 수수료·용역 대가. 생략하면 전부")] = "",
    outcome: Annotated[Literal["납세자 승", "과세관청 승", "일부", "해석"] | None, Field(description="결과로 좁히기(선택) — '일부'는 쟁점·부문별로 판단이 갈린 사건")] = None,
) -> dict:
    """Transfer pricing decisions by issue — cases where the taxpayer prevailed and where the assessment was upheld, side by side, with points to reflect in a report.

    이전가격 쟁점별 결정례 — 쟁점 10개에 대해 납세자 주장이 받아들여진 사례, 과세관청 처분이 유지된 사례, 쟁점·부문별로 갈린 사례를 나란히, 보고서에 반영할 점과 함께.
    비교대상 선정(품목·거래단계·마케팅 기능 유사성, 정성 선정의 일관성)과 비교대상 독립성(특수관계기업 간 거래 자료, 거래·자금 의존, 임원 겸임) 사례를 따로 모았다.
    언제: 정상가격 검토 보고서에서 회사 논리를 세울 때 같은 쟁점에서 무엇이 통했고 무엇이 통하지 않았는지 확인할 때, 비교대상 후보를 넣고 뺄 근거를 찾을 때.
    반환: {쟁점: {이름: {설명, 사례: [{문서번호, id, 구분, 일자, 결과, 요지, 읽은 범위, 링크, 판단 위치?, 관련 문서?: [{문서번호, 일자, id, 비고, 링크}]}], 보고서에 반영할 점, 납세자 승, 과세관청 승, 일부}}, 쟁점 목록, 주의, 다음 단계, 계산 다음 단계, 확인일?}.
    요지는 국세법령정보시스템·조세심판원의 요지와 본문 판단 부분을 옮긴 것으로 모두 본문과 대조했다(2026-11-15·16) — '읽은 범위'가 '요지와 본문'인 질의회신·사전답변 3건은 본문에 회신문이 따로 없어 결론은 요지 기준. 심리불속행 판결(대법원 2024두64901)은 판단을 '관련 문서'의 원심·1심에서 읽는다. 인용 전에 get_tax_ruling(id)로 본문 확인. 상당수가 2020년 이전 구법 사안이라 현행 조문과 대조해야 한다.
    읽기 전용. data/tp_cases.json 기반(2026-11-12 검색, 2026-11-15·16 본문 대조), 외부 호출 없음.
    """
    return _tp_report.cases(issue, outcome or "")


@mcp.tool(annotations=ToolAnnotations(read_only_hint=True, destructive_hint=False, idempotent_hint=False, open_world_hint=True))
@bilingual
def tp_comparability_review(
    tested: Annotated[dict, Field(description="분석대상 — role: 판매|제조|용역, function(선택): 기능 대분류 A 제조·B 유통·C 서비스·D 무형자산(비우면 role로 — 판매 B, 제조 A, 용역 C), limited_risk: true/false, products: 취급 품목(예: '침구청소기 단일 품목'), channel: 거래단계·채널(예: '국내 도매상에 1차 도매'), description: 기능·위험 설명, product_words(선택): {same: [같은 제품군 낱말], other: [다른 제품군 낱말]} — 업종 팩이 없는 품목을 도구가 같은 잣대로 판정, 숫자(선택, 비율은 0~1) advert: 광고선전비/매출, rnd: 연구개발비/매출, sales: 매출액, export: 수출 비중, inv: 재고/매출")],
    candidates: Annotated[list[dict], Field(description="비교대상 후보(최대 20개) — 계산 MCP kr_comparable_candidates의 후보_프로필 항목을 그대로 넣어도 됨(공시 숫자·매출 구성·업종코드를 도구가 규칙으로 읽음). 직접 적을 때는 [{name, description: 사업보고서 '사업의 개요'·감사보고서 회사 개요 원문, sales_lines: 매출 구성 행 이름 목록, 숫자(선택) advert, rnd, related_sales: 특수관계 매출 비중(÷ 매출), related_purchase: 특수관계 매입 비중(÷ 매출원가), related_amounts: 계산 MCP 프로필의 {매출액, 특수관계 매출, 특수관계 매입} 금액(원)(늘 숫자로 보여 주고, 특수관계 수익·비용 합산 ÷ 매출 25% 이상이면 사람 확인 — 선별은 기본 제외·되살릴 수 있음, 25%는 해외 통례이고 법령 기준 아님. 한쪽 50%는 실질 지배 신호로 표시), company_size(선택): 중소|중견|대|일반 — 상증법 정상거래비율 참고선(30%·중견 40%·중소 50%)에 씀, 모르면 빼기, sales, export, inv, production: 계산 MCP kr_comparable_candidates의 production(사업보고서 '원재료 및 생산설비'의 외주 문장·생산능력 원문 — 있으면 직접 제조 여부를 이것으로 먼저 봄), mix: 계산 MCP 프로필의 매출 구성 {product, merchandise, service, sw_license, platform_fee, coverage}, goods_merch_ratio: 계산 MCP 프로필의 재화 원가·재고 상품 비율 — mix나 goods_merch_ratio를 주면 기능 대분류(1층)를 숫자로 먼저 판정, industry_code: 계산 MCP 프로필의 DART 등록 업종코드 — 주면 품목(R1)을 원문 낱말과 교차 확인하고 엇갈리면 '업종코드 오등록 의심'으로 사람 확인, sales_channel: 계산 MCP 프로필의 sales_channel(사업보고서 판매조직·판매경로·주요 매출처 원문) — 거래단계(R2) 관련 문장과 근거 대조 원문에 더함}]. 결과의 후보별 '추가 정보 확인 필요'는 불명인 품목·거래단계·광고·연구개발 가운데 알면 권고가 바뀌는 것만. 계산 MCP kr_comparable_profile_compare 결과의 비율을 그대로 옮겨도 됨")],
    judgments: Annotated[dict | None, Field(description="사용자 AI가 채운 문장 신호 판정(host_ai 2단계) — 1단계 결과의 '판정 형식' 그대로 {판정: [{후보, 신호, 판정, 이유, 근거 문장, 확신도}]}. 주면 근거 문장을 원문과 대조하고 권고를 붙임")] = None,
    rules: Annotated[dict | None, Field(description="숫자 신호 기준값 바꾸기(선택) — advert_abs_tol, rnd_abs_tol, size_ratio, export_abs_tol, ratio_low, ratio_high(관행 기본값, 법령 숫자 아님), related_review(사용자 검토선, 기본값 없음 — 한쪽 비중에 적용, 안 주면 한쪽 50%를 실질 지배 신호로: 국조법 시행령 제2조제2항제3호 다목 준용), related_total_max(특수관계 수익·비용 합산 ÷ 매출 판정선, 기본 0.25 — 해외 통례(인도 판례: 특수관계 거래 필터 문턱 15% 또는 25%(비교대상 수에 따라) — 예: U.L. India v. Dy. CIT, ITAT 방갈로르, (2022) 96 ITR 191 수록, 판례 요약으로만 확인)이고 법령 기준 아님, null이면 끔)")] = None,
    decisions: Annotated[list[dict] | None, Field(description="사람이 제외로 확정한 후보와 사유(선택) — [{name, reason}]. 같은 사유가 남긴 후보 설명에도 있는지 대조(정성 선정 일관성)")] = None,
    facts: Annotated[dict | None, Field(description="사용자 AI가 후보 원문을 읽어 뽑은 사실(선택) — 결과의 '사실 요청' 형식 그대로 {사실: [{후보, 항목(거래단계|직접 제조|광고·마케팅 수행|연구개발·자체 브랜드|주된 품목), 값, 인용문}]}. 인용문이 그 후보 원문에 글자 그대로 있어야 받고(없으면 버림), 같음·다름은 도구 규칙이 정함. 거래단계는 판매 상대가 적힌 문장만(도소매업 같은 업종 표현은 받지 않음). 받을 때마다 값이 달라 '사실 갈림'이 된 후보는 사람이 확인한 사실과 함께 '저장분 바꿈': true를 주면 그 후보의 그 항목 저장분만 그것으로 바뀜. 분석대상 쪽은 거래단계·광고·마케팅 수행·연구개발·자체 브랜드만 받음(제조 여부·품목은 입력으로 정함). 특수관계 금액은 결과의 '특수관계 사실 요청' 형식으로 {후보, 항목(특수관계 매출 금액|특수관계 매입 금액|특수관계 그 밖의 거래), 값(인용문에 적힌 금액 숫자, 표에 그 줄이 없으면 '항목 없음', 원문이 문장으로 거래가 없다고 적었으면 '거래 없음 명시' — 그 문장이 든 원문 줄에 숫자가 하나도 없을 때만 받음), 단위(원|천원|만원|백만원|억원|십억원), 인용문, 단위 인용문('단위: 천원' 같은 표기 그대로), 이름(그 밖의 거래일 때 인용문에 적힌 거래 이름), 방향(그 밖의 거래일 때 수익|비용|모름)} — 인용문·금액 숫자·단위 표기가 그 후보의 특수관계 주석 원문에 글자 그대로 있어야 받고, 금액은 도구가 곱하고 더해 '선별에 넘길 특수관계 값'으로 냄(저장하지 않음). '거래 없음 명시'는 0으로 계산하고 인용문을 근거로 남기며 '항목 없음'은 0으로 보고 related_zero_basis에 '0으로 봄'으로 표시(주석에 미수수익 같은 경과 이자·수익 잔액이 있으면 그 밖의 손익은 0으로 보지 않음). 공시로 거래단계를 확인하지 못한 후보는 빼지 않고 '회사에 확인할 것'으로 표시. 그 밖의 손익 거래(외주비·지급수수료·로열티·임차료·이자 등)는 방향별로 더해 related_party_other_income·related_party_other_expense·related_party_other(방향 모름)로 넘기고 선별이 합산에 넣음 — 잔액·자금·자산 거래(차입·대여·채권·채무·보증금·자산 취득·처분·배당 지급·출자)는 받지 않음")] = None,
    repeat: Annotated[int, Field(description="같은 후보를 따로 판정할 횟수(기본 1, 최대 3 — Solar 판정일 때만). 권고를 정하는 신호는 규칙이 정해 회차가 달라도 권고는 같고, 모델이 판정하는 참고 신호가 회차마다 갈린 것을 '갈린 신호'로 적음(다수결 아님). 모델 호출이 그만큼 늘어남", ge=1, le=3)] = 1,
) -> dict:
    """Comparability review of transfer pricing comparables — the tool extracts facts from the source text and disclosed figures and decides each core signal (products, trade level, marketing, R&D, related-party share, size, segments, inventory) by rule, so the same input gives the same result; AI judges only reference signals. It recommends include / human review / exclude with the deciding case law. People approve or amend.

    이전가격 비교대상 후보의 기능 유사성 AI 권고 — 후보마다 판례 신호(R1 품목, R2 거래단계·채널, R3 마케팅, R4 연구개발·무형자산, R5 특수관계 거래 비중, R7 규모, R8 수출 비중, R12 사업부문 혼재, R14 재고 비율)를 판정하고, 판정마다 이유·근거 원문 문장·확신도·판례·볼 포인트를 붙여 포함 / 사람 확인 / 제외 후보로 권고한다. 사람은 승인·수정만 한다.
    언제: 계산 MCP kr_comparable_candidates·kr_comparable_profile_compare로 후보를 모은 뒤, 어느 후보를 남기고 뺄지 판례 근거와 함께 정리할 때. 정상가격 검토 보고서의 정성 선정 단계.
    업종 팩: 품목(R1)은 분석대상 품목에 맞는 업종 팩(지금 화장품·컴퓨터)의 같은/다른 제품군 낱말로 도구가 먼저 판정 — 같은 제품군 낱말만 있으면 가까움, 같은 제품군 낱말 없이 다른 제품군 낱말만 있으면 다름, 섞이면 정하지 않음. 팩이 없는 품목은 tested.product_words {same: [같은 제품군 낱말], other: [다른 제품군 낱말]}를 넣으면 그 낱말로 판정하고, 없으면 일반 규칙 — tested.products의 제품군 낱말을 후보 공시의 품목 서술(매출 구성 품목 이름·사업 목적 문장)과 대조해 구체 낱말이 있으면 가까움, 넓은 낱말(기계·장비 등)만 같으면 가까움(확신도 낮음), 용도가 다르거나 같은 묶음의 다른 낱말뿐이거나 낱말이 없으면 불명(사람 확인 — 낱말이 없다는 것만으로 다르다고 하지 않음), 매출 구성에 분석대상 낱말이 없는 품목이 매출의 절반 이상이어도 불명(비중 표시) — 일반 규칙은 다름을 내지 않음. 걸린 낱말·문장과 '일치 수준'을 함께 냄. 쓴 팩은 결과 '업종 팩'.
    판정: 숫자 신호는 양쪽 숫자가 있으면 도구가 기준값(관행 기본값, rules로 바꿈)으로 판정. 권고를 정하는 문장 신호(품목·거래단계·마케팅·연구개발)와 사업부문 혼재는 도구가 원문 낱말·공시 숫자에서 뽑은 사실에 규칙을 적용해 정하고 모델에 묻지 않음 — 후보별 '사실'(값·출처)과 '사실 엇갈림'을 함께 냄. 거래단계(R2)는 제조 여부가 다르면 다름이고, 판매 상대(도매·소매)는 도구가 문장으로 정하지 않아 facts로 받은 사실이 없으면 불명으로 두고 관련 문장을 보여 줌. 규칙이 못 정한 신호는 불명으로 두며, 사용자 쪽 판정을 judgments로 넣으면 그것을 쓰고 판정 주체를 표시. 참고 신호(수출·위험·계약·전략)는 Solar 설정이 있으면 Solar, 없으면 사용자 AI(mode='host_ai' — 1단계에서 판정할 신호·원문·형식을 받고, 판정을 judgments로 넣어 다시 부름).
    사실 받기: 문장을 읽어야 알 수 있는 사실(거래단계, 직접 제조, 광고·마케팅 수행, 연구개발·자체 브랜드, 주된 품목)은 결과의 '사실 요청'(후보별 뽑을 항목과 관련 문장)을 보고 사용자 AI가 값과 인용문으로 뽑아 facts로 넣는다. 도구는 인용문이 그 후보 원문에 글자 그대로 있는지 대조해 없으면 그 사실을 버리고('버린 사실'), 통과한 사실만 규칙에 넣어 같음·다름을 정한다. 받은 사실은 저장해 같은 원문에 다시 쓰고, 받을 때마다 값이 다르면 '사실 갈림'으로 인용문과 함께 보여 주고 쓰지 않는다. 거래단계는 후보와 분석대상(후보 이름 자리에 '분석대상') 양쪽 사실이 있어야 비교한다. 도구 낱말 규칙이 읽은 것(직접 제조·광고·연구개발)과 모델이 읽은 사실이 다르면 어느 쪽도 쓰지 않고 '사실 엇갈림'에 둘 다 보여 준다.
    검증: AI가 낸 근거 문장을 입력 원문(후보 설명·매출 구성, 분석대상 입력 칸)과 대조 — 원문 문장에 주어를 붙이거나 줄여 옮긴 인용은 판정을 두고 확신도만 낮추고('일부 일치'), 새로 쓴 문장·질문 문장·다른 후보 문장이면 판정을 '불명'으로 낮추고 'AI 원래 판정'에 모델 판정을 남긴다. 권고는 깔때기 규칙(2026-11-19) — 1층: 후보 기능 대분류(매출 구성, 없으면 원가·재고의 상품 비율; 제조는 직접·위탁 브랜드를 나눠 표시)가 분석대상과 다르면 제외 후보이고 문장 판정을 묻지 않음, 대분류를 못 정하면 사람 확인. 2층: 숫자 차이(광고·특수관계 거래 비중·규모·재고)는 사람 확인 — 특수관계 거래 비중은 매출·매입 중 높은 쪽이 50% 이상(국조법 시행령 제2조제2항제3호 다목 준용)일 때만이고, 비중만으로는 특수관계가 아님(2009두24122). 법령·판례상 비교대상의 특수관계 거래 비중 숫자 기준은 없어 후보마다 비중 숫자와 상증법 정상거래비율 참고선(목적이 다른 증여의제 규정 — 표시만)을 '특수관계 거래 비중'에 붙임. 핵심 신호(품목·거래단계·마케팅·연구개발) 둘 이상이 다르면 제외 후보(대법원 2012두23341, 수원고법 2023누16871, 2024두54065), 하나면 사람 확인, 불명이 3개 이상이면 사람 확인. 수출·사업부문·위험·계약·전략 차이는 제외·사람 확인 사유가 아니라 보고서에 차이와 조정 여부를 적을 것.
    반환: {입력, 신호 설명, 기준값, mode, 판정 주체, 집계, 후보별 권고: [{후보, 권고, 이유, 확신도, 특수관계 거래 비중: {특수관계 매출 비중, 특수관계 매입 비중, 합산 기준: {기준, 합산, 매출 쪽, 비용 쪽, 방향 모름, 빠진 갈래, 해당}, 의존 신호(실질 지배 신호), 참고선, 안내}, 깔때기: {층, 결과, 사유, 대분류, 대분류 근거, 세부}, 신호: [{신호, 이름, 판정, 이유, 근거 문장?, 원문 확인?, AI 원래 판정?, 확신도?, 판정 주체, 조정 가능, 판례?, 볼 포인트?}], 사람이 볼 것}], 묶음 검사(표본 수·정성 선정 일관성·연도), 승인 안내, 계산 다음 단계, 주의, AI 생성 표시?, 못 한 검사?, 분석요소 대응?, 근거 확인?, 판정 방식?, 업종 팩?, 사실 요청?}. host_ai 1단계는 {판정할 신호, 숫자 판정(도구), 후보 원문, 판정 형식, 판단 안내}.
    정상가격이나 비교가능성을 확정하지 않는다. 판례는 transfer_pricing_cases와 같은 본문 대조분. Solar 설정 시 후보 설명이 Solar로 전송된다(온프렘 Solar면 망 밖으로 나가지 않음).
    """
    if repeat > 1 and judgments is None and facts is None:
        return _tp_review.review_repeat(tested, candidates, rules, decisions, repeat)
    r = _tp_review.review(tested, candidates, judgments, rules, decisions, facts)
    if repeat > 1 and "error" not in r:                    # judgments·facts를 넣은 호출은 반복하지 않음 — 조용히 무시하지 않고 알림
        r["판정 반복"] = {"횟수": 1, "안내": "repeat는 Solar가 판정할 때만 씀 — judgments·facts(사용자 쪽 판정·사실)를 넣은 호출은 한 번만 판정함"}
    return r


@mcp.tool(annotations=RO)
@bilingual
def oecd_tp_guidelines(
    paragraph: Annotated[str, Field(description="문단 번호나 범위. 예: '2.14', '3.55-3.62', '1.36, 2.2'. 한 번에 12개까지 전문")] = "",
    keyword: Annotated[str, Field(description="찾을 말 — 영어 표현(예: 'limited risk distributor', 'working capital adjustment') 또는 한국어 용어(비교가능성·사분위·판매법인·분석대상당사자·저부가가치·지급보증·손실·다년도 등). 띄어 쓴 낱말은 모두 들어 있어야 함")] = "",
    chapter: Annotated[int | None, Field(description="장 번호 1~10(선택). keyword와 함께 주면 그 장 안에서만 찾고, 혼자 주면 그 장의 절 목록", ge=1, le=10)] = None,
    crosswalk: Annotated[str, Field(description="국조법령 조문·주제로 대응 문단 찾기. 예: '시행령 제15조', '정상가격 범위', '금전대차'. '전체'면 대응표 전부")] = "",
    n: Annotated[int, Field(description="keyword 검색 결과 수(기본 6)", ge=1, le=20)] = 6,
) -> dict:
    """OECD Transfer Pricing Guidelines 2022 — paragraph text by number, keyword search, chapter outline, and a crosswalk to the Korean statute.

    OECD 이전가격지침(2022) 문단 조회·검색·국조법령 대응표. 본문 제1장~제10장 문단 1,391개(영문 원문, 쪽 번호·절 제목 포함).
    언제: 국조법령에 규정이 없거나 해석이 갈리는 대목(분석 대상 당사자 선정, 판매법인의 기능·위험, 정상가격 범위 안의 지점, 손실 비교대상, 다년도 자료, 시장 침투 전략 등)에서 정상가격 논거를 세울 때.
    쓰는 법: crosswalk로 조문에 대응하는 문단 범위를 찾고 → paragraph로 전문을 읽는다. 조문을 모르면 keyword로 찾는다. 아무것도 안 주면 장 목록.
    반환: {문단 수, 결과: [{문단, 장, 절, 쪽, 본문}], 더 있음?, 없는 문단?, 출처, 지위, 주의}(paragraph). keyword → {전체건수, 결과: [{문단, 장, 절, 쪽, 발췌}], 검색어, 다음 단계?} / chapter → {장, 제목, 한국어, 절: [{절, 시작 문단, 쪽}]} / crosswalk → {대응표: [{주제, 국내, 문단, 핵심?}], 전체건수} / 인자 없음 → {장}. 모두 출처·주의 포함, chapter 밖은 지위도.
    지위: 지침은 국내에서 법적 효력이 있는 규정이 아니다(대법원 2012두1969) — 국조법령과 다르면 국조법령이 우선하고, 지침은 해석·논거 자료로 쓴다.
    읽기 전용, 외부 호출 없음. 출처: OECD (2022), OECD Transfer Pricing Guidelines for Multinational Enterprises and Tax Administrations 2022, https://doi.org/10.1787/0e655865-en (PDF 추출문 — 인용 전에 쪽 번호로 원문 확인, 부속서는 없음).
    """
    if paragraph:
        return _oecd_tpg.lookup(paragraph)
    if keyword:
        return _oecd_tpg.search(keyword, chapter, n)
    if crosswalk:
        return _oecd_tpg.crosswalk("" if crosswalk.strip() == "전체" else crosswalk)
    if chapter:
        return _oecd_tpg.sections(chapter)
    return _oecd_tpg.chapters()


@mcp.tool(annotations=RO)
@bilingual
def treaty_withholding_rates(
    country: Annotated[str, Field(description="체약국 이름(한글). 예: '미국', '중국', '일본', '싱가포르'")],
    income: Annotated[Literal["배당", "이자", "사용료", "dividends", "interest", "royalties"] | None, Field(description="소득 종류(영어 dividends·interest·royalties도 받음). 생략하면 셋 다")] = None,
) -> dict:
    """Treaty withholding tax caps on dividends, interest and royalties for a country, with the clause text. 조세조약 원천징수 제한세율(배당·이자·사용료).
    언제: "미국 법인에 배당하면 몇 %?" 같은 질문. 세율과 지분 요건을 조약 원문에서 뽑고 근거 조항((a)·(b)…)을 함께 준다. 조문 전체는 tax_treaty.
    반환: {국가, 발효일(현행 협정), 최초 협정 발효일?, 제한세율: [{소득, 조문, 세율: [{세율(%), 항, 근거, 근거(국문)?}], 요건·기타: [{지분요건(%), 근거} | {구분, 조항, 근거, 근거(국문)?}], 세율 안내?, 다음 단계?, 개정 문서 언급, 주의}], 지방소득세: {대상조세 포함, 근거, 안내}, 주의, 링크}.
    세율마다 그 세율이 적힌 항·목의 문장만 근거로 붙인다(예: 한미 제14조 15%는 (1)항, 10%는 (2)항). 요건·기타에는 같은 조의 고정사업장 실질 관련 항·특수관계 초과분 항·원천 규칙과, 따로 있는 소득의 원천 조·혜택 배제 조(예: 한미 제6조(3)·제17조)를 문언 그대로 싣는다.
    자동 추출이라 개정 의정서·교환각서가 조문을 바꿨으면 '개정 문서 언급'에 표시 — 적용 전 확인.
    지방소득세: 대상조세에 한국 지방소득세(주민세)가 있는 조약은 제한세율이 법인세+지방소득세 합계 상한(법인세법 제98조의7제1항제2호), 없으면 지방소득세는 따로(제1항제1호). 징수 근거는 지방세법 제103조의52제1항.
    사용료는 어느 세율이 적용되는지·국내원천인지·신청 절차를 royalty_withholding_guide로, 이자는 interest_withholding_guide로 이어서 확인.
    읽기 전용. 국세법령정보시스템 공개 조회(키 불필요), 같은 요청은 1일 캐시.
    """
    try: return ntis.withholding_rates(country, _INCOME_EN.get(income, income))
    except Exception as e: return _err(e)


@mcp.tool(annotations=RO)
@bilingual
def search_forms(
    query: Annotated[str, Field(description="별표·서식 이름에 들어가는 말. 예: '소득금액변동통지서', '국제거래명세서', '기준내용연수', '상각률표'")],
    kind: Annotated[Literal["별표", "서식"] | None, Field(description="별표(세율표·내용연수표 등)만 또는 서식(신고서·명세서)만. 생략하면 둘 다")] = None,
    n: Annotated[int, Field(description="결과 수 1~20", ge=1, le=20)] = 10,
) -> dict:
    """Search statutory annexes (rate and useful-life tables) and official tax forms. 세법 별표·서식 검색.
    언제: 세율표·기준내용연수표·상각률표 같은 별표나, 신고서·명세서·통지서 서식을 찾을 때. 조문 본문은 law_article.
    반환: {결과: [{구분(별표/서식), 이름, 법령, 세법, 시행일, 내용(서식 안 글 600자), 링크}]}. 같은 서식은 최신 시행본만.
    읽기 전용. 국세법령정보시스템 공개 조회(키 불필요), 같은 요청은 1일 캐시.
    """
    try: return {"결과": ntis.forms(query, kind, n)}
    except Exception as e: return _err(e)


@mcp.tool(annotations=RO)
@bilingual
def article_history(
    law_name: Annotated[str, Field(description=LAW)],
    article: Annotated[str, Field(description=ART)],
    last: Annotated[int, Field(description="비교할 최근 시행본 수 2~20 (시행예정 포함)", ge=2, le=20)] = 8,
) -> dict:
    """When did this article change, and will an upcoming amendment change it? 조문 개정 이력과 시행 예정 개정.
    언제: "이 조문 언제 바뀌었나", "곧 바뀌나" — 사업연도별 적용 조문이 다른지 판단할 때. 특정 날짜 원문은 law_article(as_of).
    반환: {법령, 조, 연혁: [{시행일, 공포일, 제개정, 상태(연혁/현행/시행예정), 이 조 변경(바뀜/그대로)}], 요약, 주의}.
    읽기 전용. 법제처 공식 API — LAW_OC 필요.
    """
    try:
        norm, hang = law.normalize_article(article)
        r = law.history(law_name, norm, last)
        if hang: r["요청 항"] = hang
        return r
    except ValueError as e:
        return {"error": _mask_oc(str(e))}
    except law.NoKey as e: return {"error": _mask_oc(str(e))}
    except Exception as e: return _err(e)


@mcp.tool(annotations=RO)
@bilingual
def article_addenda(
    law_name: Annotated[str, Field(description=LAW)],
    article: Annotated[str, Field(description="이 조를 언급한 부칙만(예 '제87조'). promulgated를 주면 생략 가능")] = "",
    promulgated: Annotated[str, Field(description="특정 개정의 공포일 YYYYMMDD — 그 부칙 전문(시행일·일반 적용례·경과조치). article_history의 공포일을 그대로")] = "",
    since: Annotated[str, Field(description="이 날짜(YYYYMMDD) 이후 공포된 부칙만")] = "",
    n: Annotated[int, Field(description="반환 부칙 수(1~20)", ge=1, le=20)] = 8,
    event_date: Annotated[str, Field(description="사건 일자 YYYYMMDD(거래·취득·양도·지급일이나 과세기간 종료일). article과 함께 주면 그날 시행본과, 이 조를 언급한 부칙을 사건 전·후 공포로 나눠 적용례·경과조치를 고름")] = "",
    line_offset: Annotated[int, Field(description="부칙의 다음 줄 오프셋으로 이어서 조회", ge=0)] = 0,
) -> dict:
    """Addenda (부칙): from when does an amendment apply? 개정 조문의 시행일·적용례·경과조치.
    기준일 시행본 한 건의 조문과 부칙을 함께 보려면 law_article(as_of=기준일, with_addenda=True)를 사용한다.
    언제: 연중 개정된 규정을 어느 과세기간·어느 지급/양도분부터 적용하는지 판단할 때. article_history로 바뀐 시점(공포일)을 찾고 이 도구로 그 부칙을 읽는다.
    입력: 법령명 → law_name, 조 → article(그 조를 언급한 부칙 줄), 공포일 → promulgated(그 개정 부칙 전문), 이후만 → since, 개수 → n.
    반환: {법령, 조, 부칙: [{부칙, 공포일, 이 조 관련 / 시행일·일반 적용례 | 전문}], 읽는 법, 주의}.
    event_date를 주면: {사건 일자, 사건 일자 시행본, 사건 전 공포 부칙(이 조 언급), 사건 뒤 공포 부칙(이 조 언급), 이 조 본문이 바뀐 시행일, 읽는 법} — 판단은 하지 않고 부칙 원문을 고른다.
    읽기 전용. 법제처 공식 API — LAW_OC 필요.
    """
    try:
        if event_date:
            if not article: return {"error": "event_date는 article과 함께"}
            return law.addenda_for_event(law_name, article, event_date)
        if not article and not promulgated:
            return {"error": "article 또는 promulgated 중 하나는 필요"}
        return law.addenda(law_name, article or None, promulgated or None, since or None, n, line_offset=line_offset)
    except ValueError as e:
        return {"error": _mask_oc(str(e))}
    except law.NoKey as e: return {"error": _mask_oc(str(e))}
    except Exception as e: return _err(e)


@mcp.tool(annotations=RO)
@bilingual
def verify_statement(
    statement: Annotated[str, Field(description="대조할 진술·한 문장·주장. 예: '관할 세무서장은 체납자가 2회 체납하고 체납액이 2천만원인 경우 사업의 정지 또는 허가등의 취소를 요구할 수 있다.'")],
    law_name: Annotated[str, Field(description=LAW)],
    article: Annotated[str, Field(description="조문 번호. '제112조' 또는 '제21조' 형식")],
    as_of: Annotated[str | int, Field(description="기준일 YYYYMMDD. 생략하면 오늘")] = "",
    paragraph: Annotated[str, Field(description="특정 항만 대조. '제2항'·'2' 등. 주면 그 항·하위 단위만 대조")] = "",
) -> dict:
    """Check one statement against the statute text word by word. 진술·주장을 조문 원문과 글자 수준에서 대조해 모순 신호(숫자·양태·반대말·시점)와 단서 누락을 돌려준다.

    언제: 보기 문장·주장·고객 진술이 특정 조문과 맞는지 확인할 때. 조문을 읽고도 놓치는 차이를 표로 보여 준다 — 법적 판단을 대신하지 않는다.
    반환: {법령, 조, 시행본, 판정('모순'|'구절 다름'|'차이 없음'|'판단 필요'), 근거:{위치, 원문}, 대조:[{종류,진술,조문}], 단서:[...], 겹침, 주의}.
    - 판정: 숫자·양태·반대말·시점 신호 하나라도 있으면 '모순', 신호는 없지만 진술과 원문 구절이 다르면 '구절 다름'(대조에 진술·조문 구절을 원문 그대로 — 같은 뜻인지는 직접 판단), 다른 구절도 없고 겹침 0.5 이상 '차이 없음', 겹침 0.5 미만 '판단 필요'.
    읽기 전용. 법제처 API 필요(LAW_OC). 조문 문구는 시행본 원문 그대로 — 지어내지 않는다.
    """
    return option_check.verify_statement(statement, law_name, article, as_of, paragraph)


@mcp.tool(annotations=RO)
@bilingual
def judge_options(
    statements: Annotated[list[str] | list[dict] | str, Field(description="보기·진술 문장들. 문자열 리스트(id는 보기 번호 순서(원문자 1~5번)), {'id','text'} 리스트(id 그대로), 또는 1~5번·ㄱ~ㄹ 번호가 든 문장 하나(자동 분리)")],
    law_name: Annotated[str, Field(description=LAW)] = "",
    articles: Annotated[list[str] | None, Field(description="자동 대조에 필요한 조문 1~5개. 원문 모드에서는 references 사용")] = None,
    as_of: Annotated[str | int, Field(description="기준일 YYYYMMDD. 원문 모드 필수, 자동 대조는 생략하면 오늘")] = "",
    also_decree: Annotated[bool | None, Field(description="True면 각 조의 law.links 하위 위임 조문 중 원문인용이 확인된 것(최대 3개)도 후보 조에 추가")] = None,
    check_options: Annotated[bool | None, Field(description="True면 보기별 원문 문장과 맞음·틀림·판단 불가를 추가")] = None,
    selected_answer: Annotated[str | None, Field(description="모델이 고른 단일 보기의 id. 생략하면 최종 답 검증 없이 보기만 대조")] = None,
    answer_target: Annotated[Literal["correct", "incorrect"] | None, Field(description="옳은 보기 선택은 correct(기본), 틀린 보기 선택은 incorrect")] = None,
    *,
    mode: Annotated[Literal["auto", "evidence"], Field(description="evidence는 보기별 시행본 원문과 최종 답 확인 목록을 제공하는 원문 모드")] = "auto",
    references: Annotated[dict[str, list[OptionReference]] | None, Field(description="원문 모드의 보기 ID별 참조 목록. 각 참조는 law_name과 article(조, 선택적으로 항·호). 조문을 모르면 먼저 find_article로 찾으세요")] = None,
) -> dict:
    """Check several answer options or claims against 1 to 5 articles at once. 보기·주장 여러 개를 조문 1~5개와 한 번에 글자 대조해 보기마다 가장 맞는 조와 판정을 표로 돌려준다.

    언제: 여러 보기(객관식 보기·고객 진술·주장 문장)를 특정 조문(1~5개)과 한 번에 대조할 때. 보기마다 verify_statement를 따로 부르지 않고 한 번 호출로 처리.
    원문 모드(mode="evidence"): as_of 및 보기 ID별 references를 입력한다. 각 참조는 {"law_name": 법령명, "article": 조·항·호} 형식.
    참조가 없거나 조회·범위 제한으로 원문을 확인하지 못한 보기는 '원문 미확인'으로 표시한다. 판정은 비워 두며 모델은 인용과 단서를 읽고 final_checklist를 답변에 적용한다.
    원문은 보기당 합계 12,000자(유니코드 코드 포인트)까지 제공한다. 남은 한도를 넘는 참조는 원문을 생략하고 '미확인 참조'에 사유 '잘림'을 표시한다.
    원문 모드에서는 law_name, articles, also_decree, check_options, selected_answer, answer_target 대신 references를 사용한다.
    입력: statements(문자열 리스트 → id 보기 번호 순서(원문자 1~5번), 5개 초과 시 1,2,3… / {'id','text'} 리스트 → id 그대로),
           law_name(정식 법령명), articles('제112조' 등 1~5개), as_of(기준일, 생략 시 오늘), also_decree(기본 False — True면 각 조의 하위 위임 조문 중 law.links에서 원문인용이 확인된 것 최대 3개도 후보 조에 추가).
    처리: law.version → law._full_units로 각 조 단위 수집 → claims.judge(보기마다 모든 후보 조에 compare 실행, 겹침 최대 조 채택, 동률이면 신호 있는 쪽).
    check_options=True 또는 selected_answer를 주면 각 보기의 원문 판정에 근거 문장과 맞음·틀림·판단 불가를 반환한다. 문장만으로 확인할 수 없으면 사유를 표시한다.
    selected_answer를 주면 answer_target 방향에 따라 단일 정답과의 일치·불일치·판단 불가를 최종 답 검증에 표시한다.
    보기 id 하나를 선택하는 형식이며, 기호만으로 조합의 정오를 추론하지 않는다.
    반환: {법령, 시행본, 후보조(실제 대조한 조 목록), 보기별:[{id, 조, 판정, 근거:{위치,원문}, 대조, 단서, 겹침, 사유?}],
           요약:{모순,구절 다름,차이 없음,판단 필요 — 각 id 목록}, 주의}.
    판정: 숫자·양태·반대말·시점 신호 있으면 '모순', 신호 없이 구절이 다르면 '구절 다름'(같은 뜻인지 직접 판단), 다른 구절 없고 겹침 0.5 이상 '차이 없음', 없으면 '판단 필요'.
          단, 준 조문과 겹침이 0.3 미만이면 신호가 있어도 '모순' 대신 '판단 필요'(사유: '겹침 낮음 — 다른 조문일 수 있음') — 준 조문과 무관한 보기에서 우연한 숫자·반대말 신호가 모순으로 나가는 것을 막음.
    읽기 전용. 법제처 API 필요(LAW_OC). 조문 문구는 시행본 원문 그대로 — 지어내지 않는다. '판단 필요'는 글자 대조 결과일 뿐 법적 판단이 아님 — 원문으로 확인.
    """
    return option_check.judge_options(statements, law_name, articles, as_of, also_decree, check_options, selected_answer, answer_target, mode=mode, references=references)


# ── residency_check / residency_report (지시서 1~2) ─────────────────────────
from .residency.models import ResidencyInput
from .residency.judgment import run_check
from .residency import tool as residency_tool

_RULES_MD = os.path.join(os.path.dirname(__file__), "data", "residency", "rules.md")
try:
    with open(_RULES_MD, encoding="utf-8") as _f:
        _RULES_TEXT = _f.read()
except Exception:
    _RULES_TEXT = "(rules.md 읽기 실패 — residency_report 정상 동작 안 됨)"


@mcp.tool(annotations=RO)
@bilingual
def residency_check(
    judgment_year: Annotated[int, Field(description="판정 대상 연도 (소득 지급 연도). 예: 2026")],
    domestic_stay_days: Annotated[int | None, Field(description="판정 연도(그 해 1.1.~12.31.) 국내 체류일수. 직접 입력값. entry_dates를 제공하면 자동 계산이 우선.")] = None,
    entry_dates: Annotated[list[str] | None, Field(description="입국 날짜 목록(YYYY-MM-DD). 제공 시 입국 다음날~출국일 가운데 판정 연도의 날을 자동 계산. 앞 해부터 이어진 체류도 넣는다.")] = None,
    exit_dates: Annotated[list[str] | None, Field(description="출국 날짜 목록(YYYY-MM-DD). entry_dates와 1:1 대응.")] = None,
    temporary_exit_days: Annotated[int, Field(description="관광·질병 치료 등 명백히 일시적인 출국 기간 합계(일). 시행령 제4조제2항에 따라 국내 거소로 간주.")] = 0,
    temporary_exit_reason: Annotated[str, Field(description="일시적 출국 사유 (예: '관광 5일, 치료 3일').")] = "",
    family_in_korea: Annotated[bool, Field(description="국내에 생계를 같이하는 가족이 있는지 여부.")] = False,
    family_desc: Annotated[str, Field(description="국내 가족 상황 설명 (예: '배우자·자녀 2명 서울 거주, 자녀 국내 학교 재학').")] = "",
    domestic_assets: Annotated[bool, Field(description="국내 부동산·예금·사업용 자산 등 국내 소재 자산이 있는지 여부.")] = False,
    asset_desc: Annotated[str, Field(description="국내 자산 요약 (예: '서울 아파트 자가(부부 공동명의), 국내 증권사 주식, 성남 상가 임대').")] = "",
    job_needs_183_days: Annotated[bool, Field(description="국내 183일 이상 거주를 통상 필요로 하는 직업인지 여부 (시행령 제2조제3항제1호).")] = False,
    domestic_business_activity: Annotated[bool, Field(description="국내 사업·경영 활동, 국내 사업자등록, 국내 근로소득 등 국내 경제활동 유무.")] = False,
    economic_activity_desc: Annotated[str, Field(description="경제활동 요약 (예: '국내 A건설 자문·임원 근로소득, 국내 C컨설팅 사업, 국내 B법인 배당').")] = "",
    foreign_nationality: Annotated[bool, Field(description="외국 국적이 있는지 여부.")] = False,
    foreign_permanent_residency: Annotated[bool, Field(description="외국 영주권 또는 그에 준하는 장기체류자격을 얻었는지 여부 (시행령 제2조제4항).")] = False,
    foreign_nationality_desc: Annotated[str, Field(description="외국 국적·영주권 상세 (예: '미국 국적, 2015년 미국 영주권 취득').")] = "",
    dispatched_by_korean_company: Annotated[bool, Field(description="내국법인(100% 출자 현지법인 포함) 파견 여부 (시행령 §3 특례 적용 대상).")] = False,
    local_hire_not_dispatch: Annotated[bool, Field(description="해외 현지법인에 '파견'이 아니라 퇴직 후 현지 채용된 경우 (§3 미적용, 대법원 2010두15056 구조).")] = False,
    dispatch_desc: Annotated[str, Field(description="파견/현지채용 상세 (예: 'S국 현지법인에 2018년 파견' 또는 '미국 현지법인에 퇴직 후 Senior Director로 신규 채용').")] = "",
    public_official_overseas: Annotated[bool, Field(description="공무원으로서 국외 근무 중인지 여부 (시행령 §3 특례 적용 대상).")] = False,
    overseas_job_desc: Annotated[str, Field(description="해외 근무 형태 종합 설명.")] = "",
    treaty_country: Annotated[str, Field(description="상대국 이름(한글). 예: '미국', '일본', '사우디아라비아'. 모르면 빈 문자열.")] = "",
    treaty_country_is_resident: Annotated[bool, Field(description="상대국 국내법상 거주자로 취급되는지 여부.")] = False,
    treaty_country_resident_desc: Annotated[str, Field(description="상대국 거주자 근거 (예: '미국 영주권자로서 미국 세법 거주지 테스트 충족').")] = "",
    permanent_home: Annotated[Literal["국내만", "국외만", "양쪽", "없음"], Field(description="항구적 주거 소재. 단기체류용이 아닌 계속 사용 가능한 주거 (소유·임차 무관).")] = "없음",
    permanent_home_desc: Annotated[str, Field(description="항구적 주거 상세 (예: '국내: 서울 아파트 자가(부부 공동), 국외: S국 아파트 임차(실사용 낮음)').")] = "",
    center_of_vital_interests: Annotated[Literal["국내", "국외", "판단 보류"], Field(description="중대한 이해관계의 중심지(판례상 양국 사업규모·소득규모·체류일수 등 비교).")] = "판단 보류",
    habitual_abode: Annotated[Literal["국내", "국외", "양쪽", "판단 보류"], Field(description="일상적 거소.")] = "판단 보류",
    nationality: Annotated[Literal["대한민국", "외국", "복수국적", "미입력"], Field(description="국적 (조약 tie-break 4단계). 미입력 시 4단계 보류 → 판정 보류.")] = "미입력",
    notes: Annotated[str, Field(description="추가 참고사항.")] = "",
) -> dict:
    """Korean tax residency test in 3 steps: domestic law, dual residence, treaty tie-breaker; rule-based, no network. 비거주자·거주자 3단계 판정 (규칙 기반, 외부 호출 없이 동작).

    언제: 판정 입력 데이터로 거주자·비거주자·이중거주자·조세조약 tie-break 결과를 즉시 확인할 때.
    판단은 코드 규칙 기반 — Solar 키 없어도 동작. AI 판단 기본은 사용자 AI(호스트)가 수행 — 판정 코드는 고정.
    반환: {입력, 법리, '1단계(소득세법)', '2단계(이중거주자)', '3단계(조세조약 tie-break)', 최종 판정, 유사 판례 top3, 판단이 갈리는 지점·추가 확인 사항, 주의, 최종 판정 근거?}.
    읽기 전용, 외부 호출 없음(tax_treaty는 선택 호출, 실패 시 mock 안내 첨부).

    판단 순서: (1) 소득세법 §1의2·시행령 제2조(제1항·제3항·제4항)·§3·§4 → 주소/거소/파견 특례 → 거주자·비거주자·판단 보류
    (2) 이중거주자 여부 (증명책임: 납세의무자, 대법원 2006두3964)
    (3) 조세조약 tie-break (항구적 주거 → 중대한 이해관계 중심지 → 일상적 거소 → 국적 → 상호합의)
    - 상대국이 주어지면 tax_treaty(country, keyword='거주자')로 조약 거주자 조문 번호·tie-break 원문 일부를 첨부한다.
      (오프라인/모의 환경에서는 treaty_country만 있으면 조약 체결국임을 전제하고 mock tie-break 원문을 첨부한다.)
    - rules.md의 유사 판례(사실관계 키워드 매칭 상위 3건, 판결요지 요약)를 첨부한다.
    - rules.md 6-4절(찾지 못함/추정) 판례는 인용하지 않는다.
    - 법리: 국내 생활관계만으로 판단(국내외 비교 아님, 대법원 92누11695)을 결과에 명시한다.
    """
    inp = ResidencyInput(**locals())   # 서명의 인자 이름이 ResidencyInput의 필드와 같다
    result = run_check(inp, residency_tool.treaty_lookup(inp.treaty_country, ntis.treaty))
    return residency_tool.check_output(result, LANG.get(), i18n.english)


@mcp.tool(annotations=RO)
@bilingual
def residency_report(
    judgment_year: Annotated[int, Field(description="판정 대상 연도. residency_check와 동일.")],
    domestic_stay_days: Annotated[int | None, Field(description="판정 연도(그 해 1.1.~12.31.) 국내 체류일수.")] = None,
    entry_dates: Annotated[list[str] | None, Field(description="입국 날짜 목록(YYYY-MM-DD).")] = None,
    exit_dates: Annotated[list[str] | None, Field(description="출국 날짜 목록(YYYY-MM-DD).")] = None,
    temporary_exit_days: Annotated[int, Field(description="일시 출국 기간 합계(일).")] = 0,
    temporary_exit_reason: Annotated[str, Field(description="일시 출국 사유.")] = "",
    family_in_korea: Annotated[bool, Field(description="국내 생계 가족 유무.")] = False,
    family_desc: Annotated[str, Field(description="국내 가족 상황.")] = "",
    domestic_assets: Annotated[bool, Field(description="국내 자산 유무.")] = False,
    asset_desc: Annotated[str, Field(description="국내 자산 요약.")] = "",
    job_needs_183_days: Annotated[bool, Field(description="183일 거주 필요 직업 여부.")] = False,
    domestic_business_activity: Annotated[bool, Field(description="국내 경제활동 유무.")] = False,
    economic_activity_desc: Annotated[str, Field(description="경제활동 요약.")] = "",
    foreign_nationality: Annotated[bool, Field(description="외국 국적 유무.")] = False,
    foreign_permanent_residency: Annotated[bool, Field(description="외국 영주권 유무.")] = False,
    foreign_nationality_desc: Annotated[str, Field(description="외국 국적·영주권 상세.")] = "",
    dispatched_by_korean_company: Annotated[bool, Field(description="내국법인 파견 여부.")] = False,
    local_hire_not_dispatch: Annotated[bool, Field(description="현지 채용(§3 미적용) 여부.")] = False,
    dispatch_desc: Annotated[str, Field(description="파견/현지채용 상세.")] = "",
    public_official_overseas: Annotated[bool, Field(description="공무원 국외 근무 여부.")] = False,
    overseas_job_desc: Annotated[str, Field(description="해외 근무 형태.")] = "",
    treaty_country: Annotated[str, Field(description="상대국 이름(한글).")] = "",
    treaty_country_is_resident: Annotated[bool, Field(description="상대국 거주자 여부.")] = False,
    treaty_country_resident_desc: Annotated[str, Field(description="상대국 거주자 근거.")] = "",
    permanent_home: Annotated[Literal["국내만", "국외만", "양쪽", "없음"], Field(description="항구적 주거.")] = "없음",
    permanent_home_desc: Annotated[str, Field(description="항구적 주거 상세.")] = "",
    center_of_vital_interests: Annotated[Literal["국내", "국외", "판단 보류"], Field(description="중대한 이해관계 중심지.")] = "판단 보류",
    habitual_abode: Annotated[Literal["국내", "국외", "양쪽", "판단 보류"], Field(description="일상적 거소.")] = "판단 보류",
    nationality: Annotated[Literal["대한민국", "외국", "복수국적", "미입력"], Field(description="국적. 미입력 시 4단계 보류 → 판정 보류.")] = "미입력",
    notes: Annotated[str, Field(description="추가 참고사항.")] = "",
) -> dict:
    """Write a residency review report from the residency_check result (Solar if a key is set, otherwise returns the result for your AI). residency_check 결과 + rules.md를 Solar Pro 4에 넣어 판정 검토 보고서(마크다운) 작성.

    언제: residency_check 결과를 더 상세한 서술형 판정 검토 보고서(report_template.md 형식)로 만들 때.
    Solar 선택 구조(기존 korean-tax-mcp와 동일): UPSTAGE_API_KEY(클라우드) 또는 KOREAN_TAX_MCP_SOLAR_BASE_URL(온프렘) 설정 시 Solar가 보고서 작성,
    키 없으면 친절한 안내 + residency_check 결과만 반환.
    반환: {mode, residency_check 결과, 보고서?, 오류?, 안내?, Solar 설정 방법?, 주의?, AI 생성 표시?, AI 생성 표시 안내?}.
    결론: 보고서 결론은 residency_check 결과를 바꾸지 못함(Solar는 서술만, 판정은 코드).
    읽기 전용, 외부 호출: tax_treaty·rules.md 읽기·Solar 호출(키 있을 때만).
    """
    # 1) residency_check 먼저 실행
    check_result = residency_check(**locals(), lang=LANG.get())   # 서명이 residency_check와 같다

    # 2) Solar 설정 확인
    _lang = LANG.get()
    mode = solar.mode()
    if mode == "host_ai":
        # 키 없음 → 안내 + check 결과만 반환
        lang_note = (
            "한국어 안내: Upstage API 키(UPSTAGE_API_KEY) 또는 온프렘 Solar(KOREAN_TAX_MCP_SOLAR_BASE_URL) 설정 후 "
            "다시 실행하면 판정 검토 보고서를 작성합니다. 현재는 키 없이 residency_check 결과만 반환합니다. "
            "보고서 결론은 residency_check 결과를 바꾸지 않습니다."
        ) if _lang == "ko" else (
            "English: Set UPSTAGE_API_KEY (Upstage cloud) or KOREAN_TAX_MCP_SOLAR_BASE_URL (on-prem Solar) "
            "and run again to get the review report. Without a key, only the residency_check result is returned. "
            "The report conclusion cannot change the residency_check result."
        )
        return {
            "mode": "host_ai",
            "안내": lang_note,
            "residency_check 결과": check_result,
            "Solar 설정 방법": "export UPSTAGE_API_KEY=발급키  또는  export KOREAN_TAX_MCP_SOLAR_BASE_URL=http://온프렘주소/v1",
            "AI 생성 표시 안내": "판단 결과를 사용자에게 보여 줄 때 AI 생성임을 표시하세요.",
        }

    # 3) Solar 호출 → 보고서 작성
    rules_text = _RULES_TEXT if _RULES_TEXT and not _RULES_TEXT.startswith("(") else "(rules.md 읽기 실패)"
    prompt = (
        f"[residency_check 판정 결과]\n"
        + "\n".join(f"{k}: {v}" for k, v in check_result.items())
        + f"\n\n[판정 규칙(rules.md)]\n{rules_text[:8000]}"
        + "\n\n위 판정 결과와 규칙을 근거로 report_template.md 형식의 판정 검토 보고서(마크다운)를 작성하라. "
        "결론은 위 residency_check 결과를 바꾸지 말고, 그 결과를 서술적으로 풀어서 부기하라. "
        "가상 사례면 '본 사례는 가상(합성) 데이터 기반 검토 보조 자료' 안내문을 맨 위에 한 번 넣는다. "
        "마지막에 '조세 전문가 확인 필요' 디스클레이머를 포함하라."
    )

    try:
        report_md = solar.chat_json(prompt, max_tokens=8192).get("0", "")
        if not report_md:
            raise RuntimeError("Solar 응답이 비어 있음")
    except Exception as e:
        return {
            "mode": mode,
            "오류": f"Solar 보고서 생성 실패: {_mask_oc(str(e))}",
            "residency_check 결과": check_result,
        }

    return {
        "mode": mode,
        "solar": solar.where(_lang),
        "보고서": report_md,
        "residency_check 결과": check_result,
        "AI 생성 표시": "이 결과의 판단·요약·번역 문장은 생성형 AI(Upstage Solar Pro 4)가 작성했습니다. 근거 원문과 대조해 확인하세요.",
        "주의": "보고서는 서술만 제공할 뿐 residency_check의 판정 결과를 바꾸지 않는다. 판정은 코드(규칙 기반)로 고정된다.",
    }


@mcp.tool(annotations=RO)
@bilingual
def permanent_establishment_guide(
    year: Annotated[int | None, Field(description="판정 연도(2016~2026) — 그해 연말 시행본으로 판정. 외국법인은 사업연도 개시일이 속하는 연도, 비거주자는 소득이 발생한 연도(부칙 일반적 적용례). 생략하면 요소 목록과 연도별 변화")] = None,
    taxpayer: Annotated[Literal["외국법인", "비거주자"], Field(description="외국법인(법인세법 제94조) 또는 비거주자(소득세법 제120조)")] = "외국법인",
    fixed_place: Annotated[bool | None, Field(description="국내에 사업의 전부 또는 일부를 수행하는 고정된 장소가 있는지(선택)")] = None,
    place_types: Annotated[list[Literal["지점·사무소·영업소", "상점·판매장소", "작업장·공장·창고", "건설현장", "용역 제공 장소", "광산·천연자원 장소"]] | None, Field(description="국내 장소 유형(선택, 여러 개)")] = None,
    construction_months: Annotated[float | None, Field(description="건축 장소·건설·조립·설치공사 현장(감독 장소 포함)의 존속 기간(개월, 선택) — 6개월 초과면 국내사업장")] = None,
    service_months_in_12: Annotated[float | None, Field(description="고용인을 통한 용역 제공이 계속되는 12개월 중 용역 수행 기간 합계(개월, 선택)")] = None,
    similar_service_years: Annotated[float | None, Field(description="유사한 종류의 용역이 계속적·반복적으로 수행된 기간(년, 선택) — 6개월 이하일 때 2년 이상이면 국내사업장")] = None,
    specific_activities: Annotated[list[Literal["자산 구입", "판매 목적 아닌 저장·보관", "광고·선전·정보·시장조사", "타인에게 가공"]] | None, Field(description="그 장소를 이 활동만을 위해 쓰는 경우(선택) — 제4항 특정 활동 장소")] = None,
    preparatory_or_auxiliary: Annotated[bool | None, Field(description="그 장소의 활동이 사업 수행상 예비적·보조적 성격인지(선택) — 2019년부터 제외 요건")] = None,
    related_pe_complementary: Annotated[bool | None, Field(description="본인 또는 특수관계인이 같은 장소나 국내 다른 장소에 국내사업장이 있고 활동이 상호 보완적인지(선택) — 2019년부터 제5항제1호")] = None,
    combined_not_preparatory: Annotated[bool | None, Field(description="상호 보완적 활동을 결합한 전체 활동이 예비적·보조적 성격이 아닌지(선택) — 2019년부터 제5항제2호")] = None,
    agent_contract_authority: Annotated[bool | None, Field(description="국내에서 본인을 위해 계약을 체결할 권한을 가지고 반복 행사하는 자가 있는지(선택)")] = None,
    agent_principal_role: Annotated[bool | None, Field(description="체결 권한은 없지만 계약 체결 과정에서 중요한 역할을 반복 수행하는 자가 있는지(선택) — 2019년부터 제3항제2호")] = None,
    agent_types: Annotated[list[Literal["자산 상시 보관·배달", "주로 특정 외국법인만을 위한 독립대리인", "특수관계 외국법인을 위한 독립대리인", "보험료 징수·보험 인수"]] | None, Field(description="대리인이 시행령(법인세법 시행령 제133조·소득세법 시행령 제180조)의 '이에 준하는 자' 유형에 해당하면(선택) — 독립대리인은 2025년까지 '주로 특정 외국법인(비거주자)만을 위한', 2026.2.27.부터 '전적으로 또는 거의 전적으로 특수관계 외국법인(비거주자)을 위한'이 요건")] = None,
    treaty_country: Annotated[str | None, Field(description="거주지국(한글, 선택) — 조세조약 고정사업장 조항 조회 안내에 씀")] = None,
) -> dict:
    """Korean permanent establishment (domestic place of business) test under domestic law for a given year — fixed place, listed places, construction sites over six months, service PE (more than six months in twelve, or similar services for two years or more), dependent agents (contract authority; from 2019 also the principal role in concluding contracts), the preparatory or auxiliary exclusion (unconditional through 2018; from 2019 only if preparatory and auxiliary, from 2020 preparatory or auxiliary) and the anti-fragmentation rule from 2019. Treaty PE articles can differ and are not decided here; use tax_treaty.

    국내사업장(고정사업장) 판정 안내 — 법인세법 제94조(외국법인)·소득세법 제120조(비거주자)의 요소(고정된 장소, 포함 장소, 6개월 초과 건설현장, 용역 PE, 종속대리인, 준비적·보조적 활동 제외, 세분화 방지)에 사실을 대어 요소별로 '국내사업장 있음·해당 없음·확인 필요'를 돌려준다.
    언제: 외국법인이나 비거주자가 국내에 지점·사무소·현장·직원·대리인을 두었을 때 국내사업장이 생기는지, 연도에 따라 종속대리인·예비적 활동 요건이 어떻게 달랐는지 확인할 때.
    입력: year(2016~2026), taxpayer, 장소 사실(fixed_place, place_types, construction_months, service_months_in_12, similar_service_years), 활동 사실(specific_activities, preparatory_or_auxiliary, related_pe_complementary, combined_not_preparatory), 대리인 사실(agent_contract_authority, agent_principal_role, agent_types), treaty_country.
    반환: {기준 연도, 적용 시행본, 적용 기준(부칙 적용례), 납세자, 결론, 판정: [{항목, 판정, 사유, 근거}], 확인 필요, 요소(연도별 조문 요지), 조세조약(조약에서 확인할 조항 — 건설 기간·용역 고정사업장 조항 유무, 국내법상 용역·건설로 '있음'이면 주의), 다음 단계, 계산 다음 단계(결론별 계산 MCP 도구 — 있으면 corporate_tax·branch_profits_tax, 없으면 nonresident_withholding), 해석·판례: [{문서번호, 구분, 일자, id, 쟁점, 요지, 읽은 범위}], 한계, 확인 시행본, 해석·판례 안내?}.
    연도에 따라 다름: 2018년까지 종속대리인은 계약 체결 권한 반복 행사자만·특정 활동 장소는 조건 없이 제외, 2019년 계약 체결 과정의 중요한 역할 추가·'예비적이며 보조적'일 때만 제외·세분화 방지 신설, 2020년부터 '예비적 또는 보조적', 2022년부터 외국법인연락사무소 자료 제출, 2026.2.27.부터 시행령의 독립대리인 요건 변경.
    조세조약의 고정사업장 조항이 국내법과 다르거나 우선할 수 있음 — tax_treaty(country, keyword='고정사업장')로 확인. 사실 판단(고정성, 예비적·보조적 성격, 대리인 독립성)은 하지 않음. 읽기 전용, 외부 호출 없음. 원문은 law_article(as_of).
    """
    return _pe.guide(year, taxpayer, fixed_place, place_types, construction_months, service_months_in_12, similar_service_years, specific_activities,
                     preparatory_or_auxiliary, related_pe_complementary, combined_not_preparatory, agent_contract_authority, agent_principal_role, agent_types, treaty_country)



@mcp.tool(annotations=RO)
@bilingual
def royalty_withholding_guide(
    payment_date: Annotated[str | None, Field(description="사용료 지급일 YYYY-MM-DD(2016-01-01~2026-12-31, 그 뒤는 법제처 연혁에 새 개정이 없을 때만). 생략하면 요소 목록·지급일별 변화·결정 트리·미등록 특허 판례")] = None,
    recipient_country: Annotated[str | None, Field(description="수취인 거주지국(한글). 예: '미국', '일본', '싱가포르'. 조세조약 사용료 조문을 조회해 세율·요건에 씀")] = None,
    recipient_type: Annotated[Literal["법인", "개인", "corporation", "individual"], Field(description="수취인이 외국법인인지 비거주자 개인인지. 개인은 사용료를 소득세법(제119조제10호·제156조·제156조의6·제156조의8)으로 안내하고, 개인의 인적용역은 조약 조항 확인으로 돌림")] = "법인",
    licensed: Annotated[list[Literal["특허", "노하우", "상표", "저작권", "소프트웨어", "용역", "권리 양도",
                                     "patent", "know-how", "trademark", "copyright", "software", "services", "sale of the right"]] | None,
                        Field(description="지급 대상(여러 개면 혼합계약). 용역은 노하우 이전이 없는 순수 기술·경영 용역, 권리 양도는 특허권 등의 매각")] = None,
    allocation: Annotated[dict | None, Field(description="혼합계약의 대상별 대가 비율(선택). 예: {'특허': 0.7, '용역': 0.3} — 입력값을 그대로 씀")] = None,
    patent_registered_in_korea: Annotated[bool | None, Field(description="대상 특허가 한국에 등록되어 있는지(선택)")] = None,
    used_in_korea: Annotated[bool | None, Field(description="권리·기술이 국내 제조·생산·판매에 사실상 사용되는지(선택). 전부 국외 사용이면 false")] = None,
    services_performed_in_korea: Annotated[bool | None, Field(description="용역을 국내에서 수행했는지(선택, 지급 대상에 용역이 있을 때)")] = None,
    sale_price_contingent: Annotated[bool | None, Field(description="권리 양도 대가가 생산성·사용·처분에 따라 달라지는 조건부 변동대가인지(선택). 확정 고정대가면 false")] = None,
    attributable_to_korean_pe: Annotated[bool | None, Field(description="권리가 수취인의 국내 고정사업장(국내사업장)과 실질적으로 관련되는지(선택)")] = None,
    application_before_payment: Annotated[bool | None, Field(description="제한세율 적용신청서를 지급 전에 받았는지(선택)")] = None,
    application_date: Annotated[str | None, Field(description="제한세율 적용신청서를 받은 날 YYYY-MM-DD(선택) — 2026.1.1. 이후 신청분이면 세무서 제출의무 판정에 씀")] = None,
    beneficial_owner_confirmed: Annotated[bool | None, Field(description="수취인이 국내원천소득의 실질귀속자임을 확인했는지(선택)")] = None,
    related_party: Annotated[bool | None, Field(description="수취인이 지급자의 국외특수관계인인지(선택)")] = None,
    net_of_tax: Annotated[Literal["없음", "법인세", "법인세+지방소득세", "none", "corporate_tax", "corporate_and_local_tax"] | None,
                          Field(description="세금부담 약정(순액 지급) — 지급자가 부담하는 세금 범위(선택)")] = None,
    accrued_unpaid: Annotated[bool | None, Field(description="미지급비용으로 계상만 하고 아직 지급하지 않았는지(선택)")] = None,
    payer_vat_exempt_business: Annotated[bool | None, Field(description="지급자에게 부가가치세 면세사업이 있어 사용료가 거기에 쓰이는지(선택)")] = None,
    related_to_imported_goods: Annotated[bool | None, Field(description="사용료가 지급자가 수입하는 물품과 관련되는지(선택) — 관세 과세가격 가산 검토")] = None,
    amount_krw: Annotated[int | None, Field(description="지급액(원, 선택) — 국제거래명세서 면제 기준(무형자산거래 1억원 이하)과 지급명세서 가산세 안내에만 씀. 세액은 계산하지 않음", ge=0)] = None,
    settled_by_setoff: Annotated[bool | None, Field(description="사용료를 송금하지 않고 상대방에게서 받을 채권과 상계·차감 정산했는지(선택) — 상계해도 사용료 총액을 원천징수")] = None,
    services_provided_on: Annotated[str | None, Field(description="국외 용역을 제공한 날(YYYY-MM-DD, 선택, 기간이면 마친 날) — 국외 제공 인적용역 3%(2017.1.1. 시행) 경과조치는 제공일 기준(법률 제14386호 부칙 제11조). 없으면 지급일로 나눔")] = None,
    fiscal_start_month: Annotated[int | None, Field(description="지급자 사업연도가 시작하는 달 1~12(선택, 없으면 1월) — 이전가격(국제조세조정에 관한 법률) 조문과 국제거래명세서 면제는 개시하는 과세연도 기준(법률 제17651호·제19191호 부칙 제2조)이라 지급일이 속한 사업연도의 개시일로 고름")] = None,
) -> dict:
    """Requirement guide for cross-border royalties paid from Korea to a foreign corporation or nonresident, in the order a tax examiner checks them — characterization (royalty, know-how, software, services, sale of the right), Korean source (Corporate Tax Act Article 93 item 8, including sub-item (c) for payments from 1 January 2020, and the treaty source rule), domestic rate of 20 percent, treaty cap (for the Korea-US treaty 15 percent under Article 14(1) or 10 percent under Article 14(2); other countries from the treaty text), local income tax, procedure (reduced-rate application before payment, filing duty from 2026, refund claim within five years, payment by the 10th of the following month, payment statement), gross-up for net-of-tax clauses, transfer pricing, VAT reverse charge and customs value. It returns a decision path to 0, 10, 15, 20 percent or other, the Supreme Court en banc decision of 18 September 2025 (2021Du59908) on patents not registered in Korea, and confidence labels. It does not compute tax.

    국외 지급 사용료 원천징수 요건 안내 — 내국법인 등이 외국법인·비거주자에게 지급하는 특허·노하우·상표·저작권·소프트웨어 사용료(용역·권리 양도 포함)에 사실을 대어 조사 순서대로 요소별 판정, 확인할 사실, 근거, 확신도(확인함·유추·근거 없음·미확인)를 돌려준다. 수취인이 개인이면 소득세법 조문으로 안내한다.
    언제: "미국 모회사에 주는 기술 사용료, 몇 %를 떼야 하나", "국내 미등록 특허 사용료도 원천징수하나", "신청서를 지급 뒤에 받았는데 15%로 해도 되나", "순액으로 송금하기로 했는데 과세표준은" 같은 질문.
    입력: payment_date(지급일), recipient_country, recipient_type, licensed(여러 개면 혼합계약)와 allocation, 사실(patent_registered_in_korea, used_in_korea, services_performed_in_korea, sale_price_contingent, attributable_to_korean_pe, application_before_payment, application_date, beneficial_owner_confirmed, related_party, net_of_tax, accrued_unpaid, settled_by_setoff, payer_vat_exempt_business, related_to_imported_goods), amount_krw. 모르는 사실은 비워 두면 그 요소가 '확인 필요'로 나오고 추정하지 않는다.
    반환: {지급일, 수취인, 지급 대상, 결정: {결론, 구분(0%·10%·15%·20%·기타·확인 필요), 법인세율(개인은 소득세율)·지방소득세율·합계, 경로, 전제, 막힌 사실?, 가능한 결과?}, 판정: [{항목, 판정, 사유, 근거, 확신도}], 확인할 사실, 미등록 특허 판례, 결정 트리, 다음에 부를 도구, 근거 없음(찾아본 곳·날짜와 함께 닫은 쟁점), 미확인, 한계, 확인 시행본, 기준일 주의?, 조약 조회?}.
    판정 순서: 소득 구분 → 국내원천(법인세법 제93조제8호, 조약 원천 조항) → 국내 세율(제98조제1항제6호, 2018년까지 제3호) → 조약 제한세율 → 지방소득세(제98조의7 — 2020년까지 국제조세조정에 관한 법률 제29조, 지방세법 제103조의52) → 절차(제98조의6, 지급명세서 제120조의2) → 세금부담 약정(기본통칙 98-0…2) → 이전가격(국제조세조정에 관한 법률 제7조·제13조, 시행령 제36조) → 부가가치세 대리납부·관세 과세가격.
    지급일에 따라 다름: 제93조제8호 다목은 2020.1.1. 이후 지급분부터(그 전은 단서 후문), 실질귀속자 증명서류는 2023.1.1. 이후 신청분부터, 경정청구 기산일은 2018.12. 이후 원천징수분부터 다음 달 11일(부칙으로 2018.12.분 포함), 신청서 세무서 제출(제98조의6제4항)은 2026.1.1. 이후 신청분부터, 경정청구는 2026.1.1.부터 제5항. 말레이시아 라부안 소재 수취인은 국내 세율을 먼저 적용(제98조의5, 재정경제부 고시 제2006-21호). 국내 미등록 특허는 대법원 2025. 9. 18. 선고 2021두59908 전원합의체 판결로 종전 판례 8건이 변경됨.
    외국에 지급하는 이자는 interest_withholding_guide. 한미 조세조약은 원문으로 확인한 값, 다른 나라는 조약 원문 자동 추출값이라 tax_treaty로 조문을 읽어야 한다. 법인세법 제93조·제98조·제98조의6과 소득세법 대응 조문, 지급명세서 가산세·지방세법·국세기본법·부가가치세법·관세법·국제조세조정에 관한 법률 조문은 2016~2025 각 연말 시행본으로 대조해 지급일로 나눴고, 서식·기본통칙·고시는 현행본 기준이라 2025년 이전 지급분은 law_article(as_of)로 확인. 세액 계산은 계산 MCP nonresident_withholding, 서면 메모는 tax_memo_guide.
    읽기 전용. recipient_country를 주면 국세법령정보시스템 공개 조회로 조약 조문을 읽음(키 불필요, 1일 캐시) — 조회에 실패하면 조약 부분만 '확인 필요'.
    """
    from . import royalty_withholding as _royalty
    return _royalty.guide(payment_date, recipient_country, recipient_type, licensed, allocation, patent_registered_in_korea, used_in_korea,
                          services_performed_in_korea, sale_price_contingent, attributable_to_korean_pe, application_before_payment, application_date,
                          beneficial_owner_confirmed, related_party, net_of_tax, accrued_unpaid, payer_vat_exempt_business, related_to_imported_goods,
                          amount_krw, treaty_lookup=lambda c: ntis.withholding_rates(c, "사용료"), settled_by_setoff=settled_by_setoff, services_provided_on=services_provided_on,
                          fiscal_start_month=fiscal_start_month)


@mcp.tool(annotations=RO)
@bilingual
def interest_withholding_guide(
    payment_date: Annotated[str | None, Field(description="이자 지급일 YYYY-MM-DD(2016-01-01~2026-12-31, 그 뒤는 법제처 연혁에 새 개정이 없을 때만). 미지급이면 지급 예정일. 생략하면 요소 목록·지급일별 변화·결정 트리")] = None,
    recipient_country: Annotated[str | None, Field(description="수취인 거주지국(한글). 예: '미국', '싱가포르'. 조세조약 이자 조문을 조회해 세율·요건에 씀")] = None,
    recipient_type: Annotated[Literal["법인", "개인", "corporation", "individual"], Field(description="수취인이 외국법인인지 비거주자 개인인지. 개인은 소득세법(제119조제1호·제156조·제156조의6·제156조의8)으로 안내")] = "법인",
    payment_kind: Annotated[Literal["차입금 이자", "채권 이자", "지급보증수수료", "loan_interest", "bond_interest", "guarantee_fee"] | None,
                            Field(description="지급 대상. 차입금 이자(대여금·비영업대금 이자, 국내 세율 20%), 채권 이자(국가·지방자치단체·내국법인 발행 채권, 14%), 지급보증수수료(이자 아님 — 소득 구분 안내)")] = None,
    payer_type: Annotated[Literal["내국법인·거주자·국가 등", "외국법인·비거주자의 국내사업장", "국외 지급·국내사업장 손금 산입", "국외(국내사업장과 무관)",
                                  "domestic", "korean_pe", "foreign_payer_pe_deductible", "foreign"] | None,
                          Field(description="지급자 구분(선택) — 국내원천 판정(법인세법 제93조제1호 가목·나목)에 씀")] = None,
    for_overseas_branch: Annotated[bool | None, Field(description="거주자·내국법인의 국외사업장이 직접 빌린 차입금의 이자인지(선택) — 그렇다면 국내원천에서 제외")] = None,
    attributable_to_korean_pe: Annotated[bool | None, Field(description="채권이 수취인의 국내사업장과 실질적으로 관련되거나 귀속되는지(선택)")] = None,
    beneficial_owner_confirmed: Annotated[bool | None, Field(description="수취인이 국내원천소득의 실질귀속자임을 확인했는지(선택)")] = None,
    application_before_payment: Annotated[bool | None, Field(description="제한세율 적용신청서를 지급 전에 받았는지(선택). application_date를 주면 그 날짜로 판정")] = None,
    application_date: Annotated[str | None, Field(description="제한세율 적용신청서를 받은 날 YYYY-MM-DD(선택) — 지급 전 수령·3년 경과·2026년 세무서 제출 의무 판정에 씀")] = None,
    application_changed: Annotated[bool | None, Field(description="신청서를 받은 뒤 그 내용(수취인·조약 조항·세율 등)에 변동이 있었는지(선택)")] = None,
    related_party: Annotated[bool | None, Field(description="수취인이 국외지배주주·국외특수관계인인지(선택) — 과소자본·정상이자율·과다이자, 조약 특수관계 항")] = None,
    net_of_tax: Annotated[Literal["없음", "법인세", "법인세+지방소득세", "none", "corporate_tax", "corporate_and_local_tax"] | None,
                          Field(description="세금부담 약정(순액 지급) — 지급자가 부담하는 세금 범위(선택). 개인 수취인이면 법인세 자리를 소득세로 읽음")] = None,
    accrued_unpaid: Annotated[bool | None, Field(description="이자를 미지급 비용으로 계상만 하고 아직 지급하지 않았는지(선택)")] = None,
    capitalized_to_principal: Annotated[bool | None, Field(description="이자를 지급하지 않고 원금에 더했는지(원본 전입, 선택)")] = None,
    interest_waived: Annotated[bool | None, Field(description="미지급 이자를 대주가 면제했는지(선택)")] = None,
    remitted_to_third_party: Annotated[bool | None, Field(description="이자를 수취인 아닌 제3자(계열 재무법인 등) 명의 계좌로 송금했는지(선택)")] = None,
    pass_through_obligation: Annotated[bool | None, Field(description="대주가 받은 이자를 다른 법인에 넘길 계약상 의무가 있는지(백투백 조달, 선택)")] = None,
    fiscal_start_month: Annotated[int | None, Field(description="지급자(차입 법인) 사업연도가 시작하는 달 1~12(선택, 없으면 1월) — 과소자본·소득 대비 과다이자·정상가격 조문은 개시하는 과세연도 기준(법률 제17651호 부칙 제2조·제6조)이라 지급일이 속한 사업연도의 개시일로 고름")] = None,
) -> dict:
    """Requirement guide for withholding on interest paid from Korea to a foreign corporation or nonresident, in the order a tax examiner checks them — characterization (loan or bond interest; a guarantee fee is not interest), Korean source (Corporate Tax Act Article 93 item 1), domestic rate (20 percent, 14 percent for bonds issued by the State, local governments or Korean companies), treaty cap from the treaty text with the special-relationship clause, local income tax inside or outside the cap, procedure (beneficial owner, reduced-rate application received before payment and valid for three years, filing duty from 2026, refund claim within five years, timing for accrued, capitalized or waived interest, payment by the 10th of the following month), gross-up for net-of-tax clauses, and thin capitalization, arm's length interest and the 30 percent interest cap handed to the calculation server. It returns a decision path, confidence labels and the calculator arguments. It does not compute tax.

    국외 지급 이자 원천징수 요건 안내 — 내국법인 등이 외국법인·비거주자에게 지급하는 차입금 이자·채권 이자(이자로 잘못 처리하기 쉬운 지급보증수수료 포함)에 사실을 대어 조사 순서대로 요소별 판정, 확인할 사실, 근거, 확신도(확인함·유추·근거 없음·미확인)와 계산 MCP로 넘길 인자를 돌려준다. 수취인이 개인이면 소득세법 조문으로 안내한다.
    언제: "해외 모회사 차입금 이자, 몇 %를 떼나", "신청서를 3년 전에 받았는데 그대로 써도 되나", "미지급 이자도 지금 떼야 하나", "이자를 원금에 더했는데 원천징수 대상인가", "보증료도 이자로 떼나", "순액으로 송금하기로 했는데 과세표준은" 같은 질문.
    입력: payment_date(지급일), recipient_country, recipient_type, payment_kind, payer_type, 사실(for_overseas_branch, attributable_to_korean_pe, beneficial_owner_confirmed, application_before_payment, application_date, application_changed, related_party, net_of_tax, accrued_unpaid, capitalized_to_principal, interest_waived, remitted_to_third_party, pass_through_obligation). 모르는 사실은 비워 두면 그 요소가 '확인 필요'로 나오고 추정하지 않는다.
    반환: {지급일, 수취인, 지급 대상, 지급자, 결정: {결론, 구분(0%·14%·20%·제한세율·기타·확인 필요), 법인세율(개인은 소득세율)·지방소득세율·합계, 경로, 전제, 막힌 사실?, 가능한 결과?, 원천징수 시점?, 순액 약정 반영?}, 판정: [{항목, 판정, 사유, 근거, 확신도}], 확인할 사실, 결정 트리, 다음에 부를 도구, 계산 다음 단계(계산 MCP nonresident_withholding·withholding_late_payment_penalty·thin_capitalization·arm_length_range와 인자), 근거 없음(찾아본 곳·날짜와 함께 닫은 쟁점), 미확인, 한계, 확인 시행본, 지급보증수수료 회신?, 실질귀속자 해석?, 기준일 주의?, 조약 조회?}.
    판정 순서: 소득 구분 → 국내원천(법인세법 제93조제1호) → 국내 세율(제98조제1항제1호, 2018년까지 제3호) → 조약 제한세율(treaty_withholding_rates 자동 추출, 특수관계 항) → 지방소득세(제98조의7 — 2020년까지 구 국제조세조정에 관한 법률 제29조) → 절차(제98조의6, 시행령 제138조의7, 시행령 제137조) → 세금부담 약정(기본통칙 98-0…2) → 과소자본(국제조세조정에 관한 법률 제22조)·소득 대비 과다이자(제24조, 2019.1.1. 이후 개시 과세연도)·정상이자율.
    지급일에 따라 다름: 국내 세율의 호(2019.1.1.), 지방소득세 특례 조문(2021.1.1.), 실질귀속자 증명서류(2023.1.1. 이후 신청분), 신청서 세무서 제출(제98조의6제4항, 2026.1.1. 이후 신청분)과 경정청구 항(2026년 제5항). 원본 전입 이자의 원천징수 시점은 근거 없음(두 결과 제시).
    조약 세율은 조약 원문 자동 추출값이라 tax_treaty로 조문을 읽어야 한다. 사용료는 royalty_withholding_guide, 세액 계산은 계산 MCP nonresident_withholding, 서면 메모는 tax_memo_guide.
    읽기 전용. recipient_country를 주면 국세법령정보시스템 공개 조회로 조약 조문을 읽음(키 불필요, 1일 캐시) — 조회에 실패하면 조약 부분만 '확인 필요'.
    """
    from . import interest_withholding as _interest
    return _interest.guide(payment_date, recipient_country, recipient_type, payment_kind, payer_type, for_overseas_branch, attributable_to_korean_pe,
                           beneficial_owner_confirmed, application_before_payment, application_date, application_changed, related_party, net_of_tax,
                           accrued_unpaid, capitalized_to_principal, interest_waived, remitted_to_third_party, pass_through_obligation,
                           treaty_lookup=lambda c: ntis.withholding_rates(c, "이자"), english=LANG.get() == "en",
                           fiscal_start_month=fiscal_start_month)


@mcp.tool(annotations=RO)
@bilingual
def dividend_income_guide(
    date: Annotated[str | None, Field(description="배당 지급일 YYYY-MM-DD(2016-01-01~, 2027년은 법령 연혁이 확인될 때). 생략하면 지급일별로 달라진 요건 목록과 배당 유형")] = None,
    dividend_type: Annotated[Literal["이익배당", "법인으로보는단체", "법인과세신탁재산", "의제배당_감자", "의제배당_자기주식취득", "의제배당_자본전입", "의제배당_해산", "의제배당_합병",
                                     "의제배당_자기주식지분증가", "의제배당_분할", "인정배당", "집합투자기구", "파생결합증권", "수익증권·투자계약증권",
                                     "외국법인배당", "국조법간주배당", "출자공동사업자", "유사배당"] | None,
                             Field(description="배당 유형(선택) — 소득세법 제17조제1항 각 호·제2항 각 호. 인정배당은 법인세법 제67조에 따라 배당으로 처분된 금액")] = None,
    facts: Annotated[dict | None, Field(description="사실관계(선택) — corp_tax_paid: 지급 법인의 해당 소득(감자 재원 등)에 법인세가 과세되었는지(true/false) / "
                                                    "reduced_corp: '전액감면'(법인세법 제51조의2, 조세특례제한법 제100조의16·제104조의31 적용 법인) 또는 '일부감면'(조세특례제한법 제63조의2·제121조의2·제121조의4·제121조의8·제121조의9 적용 법인) / "
                                                    "capitalization_source: 자본전입 재원 '이익잉여금'·'자본준비금'·'자기주식소각이익'·'재평가적립금_토지'·'재평가적립금_토지외' / "
                                                    "reserve_reduction: 감액 배당 재원 '주식발행초과금'·'자본준비금'(종류 모름)·'재평가적립금'·'재평가적립금_토지외'(토지 재평가차액 상당액이 아닌 부분)·'재평가적립금_토지' / shareholder: 2026년 이후 감액 배당을 받은 주주 '상장법인 대주주'·'상장법인 소액주주'·'비상장법인 주주'·'비상장법인 소액주주(장외매매)' / reserve_dividend: 받은 감액 배당금(원) / stock_book_value: 보유 주식의 장부가액(원) / treasury_acquired_on: 회사가 자기주식을 취득한 날 / market_purchase: 회사가 증권시장·다자간매매체결회사로 취득했는지(true/false) / retire_from_earnings: 이익잉여금으로 소각하려고 취득했는지(true/false) / institutional_pef: 기관전용 사모집합투자기구 배당인지(true/false) / "
                                                    "total_financial_income: 그 해 이자·배당 합계(원, 배당가산액 제외) / withheld: 원천징수되었는지(true/false) / real_name_unverified: 실지명의 미확인인지(true/false)")] = None,
    accrual_date: Annotated[str | None, Field(description="수입시기 YYYY-MM-DD(선택) — 잉여금 처분결의일·감자 결정일·결산확정일 등. 주면 귀속연도를 표시")] = None,
) -> dict:
    """Korean dividend income guide as in force on the payment date — scope of dividend income and deemed dividends (Income Tax Act Article 17), whether the gross-up applies and its rate (11 percent for payments up to 2023, 10 percent from 2024), separate versus global taxation around the 20 million won threshold, withholding rates, receipt timing and an outline of the dividend tax credit. It does not compute tax.

    배당소득 요건 안내 — 지급일의 시행본과 개정 부칙으로 배당소득 범위(소득세법 제17조제1항 각 호)와 의제배당(제17조제2항: 감자·자본전입·해산·합병·자기주식 보유 중 자본전입·분할), 인정배당(법인세법 제67조), 배당가산(Gross-up) 대상과 제외(제17조제3항, 시행령 제27조의3), 가산율, 분리과세·비과세(제12조제1호, 제14조제3항), 금융소득 종합과세기준 2천만원(제14조제3항제6호, 제62조), 원천징수세율(제129조)·원천징수시기(제131조), 수입시기(시행령 제46조), 배당세액공제 개요(제56조, 시행령 제116조의2)를 판정한다.
    언제: 받은 배당이 배당소득인지·의제배당인지, 배당가산(Gross-up)과 배당세액공제 대상인지, 가산율이 11%인지 10%인지, 2천만원 기준으로 종합과세되는지, 원천징수세율과 수입시기(귀속연도)가 무엇인지 확인할 때.
    입력: date(지급일), dividend_type, facts(법인세 과세 여부·감면 법인·자본전입 재원·감액 배당·기관전용 사모집합투자기구·연간 이자배당 합계·원천징수·실지명의), accrual_date(수입시기).
    반환: {지급일, 귀속연도?, 배당 유형?, 요건: [{요건, 내용, 근거}], 판정?: [{항목, 판정, 사유, 근거}], 한계, 관련 해석, 다음 단계, 확인 시행본}. date를 생략하면 지급일별 변화와 배당 유형.
    지급일에 따라 다름: 가산율(2023.12.31. 이전 지급 11%, 2024.1.1.~2026.12.31. 지급 10%, 2027.1.1. 이후 11%), 2025.1.1. 이후 가산 제외 추가(법인세 미과세 감자 의제배당·재평가적립금·자본준비금 감액 배당), 실지명의 미확인 세율(38%·40%·42%·45%), 배당소득 범위(파생결합증권 2018, 법인과세 신탁재산 2021, 수익증권·투자계약증권 2025.7.1.), 조세특례제한법 고배당기업 특례(2015~2017 사업연도, 2026.1.1. 이후).
    세액·배당가산액·배당세액공제액은 계산하지 않는다(계산 MCP의 dividend_tax_credit·financial_income_aggregate·deemed_dividend_*). 사실관계는 입력값으로 본다. 읽기 전용, 외부 호출 없음. 원문은 law_article(as_of=지급일), 적용례는 article_addenda.
    """
    from . import dividend_income as _dividend_income
    return _dividend_income.guide(date, dividend_type, facts, accrual_date)



@mcp.tool(annotations=RO)
@bilingual
def correction_claim_deadline(
    tax: Annotated[str, Field(description="세목 이름. 예를 들어 부가가치세, 종합소득세, 법인세")],
    filing_deadline: Annotated[date, Field(description="해당 세목의 법정신고기한 YYYY-MM-DD. 토·일요일·공휴일인 달력 날짜를 넣으면 다음 날로 미뤄 세고 `신고기한 보정`에 알림(국세기본법 제5조제1항). 개별 기한 연장은 반영된 날짜를 넣음")],
    filing: Annotated[_correction_claim.Filing, Field(description="과세표준신고서 제출 여부와 시기")],
    reason: Annotated[_correction_claim.Reason, Field(description="제45조의2 또는 시행령 제25조의2에 대응하는 사유 유형")],
    known_on: Annotated[date | None, Field(description="후발적 사유가 발생한 것을 안 날. 증액분은 처분 통지 수령일 또는 통지 없이 처분을 안 날")] = None,
    as_of: Annotated[date | None, Field(description="청구 가능 기간을 대조할 기준일 YYYY-MM-DD. 생략하면 한국 날짜 기준 오늘")] = None,
    event_on: Annotated[date | None, Field(description="후발적 사유 자체의 발생일 YYYY-MM-DD. 불복이면 결정 확정일, 연동이면 결정·경정일")] = None,
    tax_determined: Annotated[bool | None, Field(description="국세 과세표준 및 세액의 결정을 받았는지 여부. 기한 내 신고가 아닌 후발적 청구에 사용")] = None,
    increased_assessment: Annotated[bool | None, Field(description="통상 청구의 대상이 결정·경정으로 증가한 과세표준 및 세액인지 여부")] = None,
    additional_holidays: Annotated[list[date] | None, Field(description="말일 주변에서 확인한 음력·대체·선거·임시 공휴일 목록. 확인한 해당일이 없으면 빈 목록")] = None,
    jurisdiction: Annotated[Literal["국세", "지방세"], Field(description="세금의 관할. 지방세를 고르면 관련 조문만 안내")] = "국세",
) -> dict:
    """Classify a Korean national tax correction claim and calculate its filing deadline.

    언제 쓰는가 — 신고의 과다·과소 또는 후발적 사유에 따른 경정청구의 근거 조문과 마감일이 필요할 때.
    국세기본법 제45조의2제1항·제2항, 시행령 제25조의2 및 해당 연장 부칙을 대조한다.
    원문은 대조 기준일의 시행본이고, 과거 기한은 적용례에 따라 계산한다.
    마감일과 경과 여부는 입력 사실 및 확인한 공휴일을 전제로 한다. 원천징수·연말정산 및 종합부동산세
    부과·고지의 준용 기산점은 제5항·제6항을 따로 확인한다. 지방세는 지방세기본법 제50조를 안내한다.
    반환: {세목, 구분(통상|후발적), 기준일, 원문 대조 기준일, 근거: [{조문, 원문, 출처}], 적용례, 기간 규칙, 달력상 말일, 청구 마감일, 기한 경과, 확인 필요, 신고기한 보정?, '제1항 통상 청구'?, 기간 계산 근거}.
    """
    return _correction_claim.assess(
        tax, filing_deadline, filing, reason, known_on, as_of=as_of, event_on=event_on,
        tax_determined=tax_determined, increased_assessment=increased_assessment,
        additional_holidays=additional_holidays, jurisdiction=jurisdiction,
    )


_PLACE = Literal["국내", "국외", "혼재"]


@mcp.tool(annotations=RO)
@bilingual
def corporate_residence_guide(
    year: Annotated[int | None, Field(description="판정하려는 사업연도의 연도(2016~2026) — 2018년까지 법인세법 제1조, 2019년부터 제2조. 생략하면 요소와 연도별 변화")] = None,
    head_office_in_korea: Annotated[bool | None, Field(description="등기상 본점이 국내에 있는지(선택)")] = None,
    main_office_in_korea: Annotated[bool | None, Field(description="주사무소가 국내에 있는지(선택) — 본점이 없는 비영리법인 등")] = None,
    board_meeting_place: Annotated[_PLACE | None, Field(description="이사회나 그에 상당하는 의사결정기관 회의가 통상 열리는 곳(선택)")] = None,
    executive_work_place: Annotated[_PLACE | None, Field(description="최고경영자와 중요 임원이 통상 업무를 하는 곳(선택)")] = None,
    senior_management_place: Annotated[_PLACE | None, Field(description="고위 관리자의 일상적 관리가 이루어지는 곳(선택)")] = None,
    accounting_records_place: Annotated[_PLACE | None, Field(description="회계서류를 일상적으로 기록·보관하는 곳(선택)")] = None,
    foreign_entity_criteria: Annotated[list[Literal["설립지 법상 법인격", "유한책임사원만으로 구성", "독립한 권리·의무 주체", "국내 동종 단체가 법인"]] | None, Field(description="외국단체가 해당하는 시행령 기준(선택, 여러 개) — 해당하는 것이 없으면 빈 목록. '독립한 권리·의무 주체'는 2019.2.12. 삭제")] = None,
    treaty_country: Annotated[str | None, Field(description="설립지국(한글, 선택) — 이중거주 때 조약 조회 안내에 씀")] = None,
) -> dict:
    """Is a company a Korean (domestic) corporation or a foreign corporation — head office, main office, or place of effective management in Korea — for a given business year, with the facts courts weigh for effective management and the decree test for foreign entities.

    내국법인·외국법인 판정 안내 — 법인세법의 정의(본점·주사무소·사업의 실질적 관리장소)에 사실을 대어 '내국법인·외국법인·확인 필요'를 돌려준다.
    언제: 외국에 세운 법인이 국내에서 관리되고 있을 때 내국법인으로 전 소득이 과세되는지, 해외 페이퍼컴퍼니·특수목적법인의 법인세법상 지위를 볼 때. 역외 사안의 첫 고리(법인이 국내법에 닿는가).
    입력: year(2016~2026), 본점·주사무소(head_office_in_korea, main_office_in_korea), 실질적 관리장소 사정 네 가지(board_meeting_place, executive_work_place, senior_management_place, accounting_records_place — 국내·국외·혼재), foreign_entity_criteria, treaty_country.
    반환: {기준 연도, 적용 기준, 결론, 판정: [{항목, 판정, 사유, 근거}], 효과(과세 범위), 확인 필요(사실 확인 질문), 요소(그 연도 조문 요지), 다음 단계, 계산 다음 단계, 해석·판례: [{문서번호, 구분, 일자, id, 쟁점, 요지, 읽은 범위}], 한계, 확인 시행본, 해석·판례 안내?}.
    연도에 따라 다름: 2018년까지 정의는 제1조·외국법인 기준 4개, 2019년부터 제2조, 외국법인 기준 제3호(독립한 권리·의무 주체)는 2019.2.12. 개정으로 삭제되고 2020.1.1. 시행(대통령령 제29529호 부칙 제1조 단서)이라 2020년부터 3개.
    실질적 관리장소는 제반 사정을 종합하는 사실 판단이라 네 사정이 모두 한쪽일 때만 '입력 사실 기준'으로 답하고 나머지는 확인 필요로 둠. 조약의 이중거주 판정은 tax_treaty. 읽기 전용, 외부 호출 없음. 원문은 law_article(as_of).
    """
    return _corp_res.guide(year, head_office_in_korea, main_office_in_korea, board_meeting_place, executive_work_place, senior_management_place,
                           accounting_records_place, foreign_entity_criteria, treaty_country)


@mcp.tool(annotations=RO)
@bilingual
def domestic_source_income_guide(
    year: Annotated[int | None, Field(description="소득을 지급한 날이 속하는 연도(2016~2026). 생략하면 호별 구분표와 연도별 변화")] = None,
    recipient: Annotated[Literal["외국법인", "비거주자"], Field(description="받는 자 — 외국법인(법인세법 제93조) 또는 비거주자(소득세법 제119조)")] = "외국법인",
    income_kind: Annotated[Literal["이자", "배당", "부동산소득", "선박등임대", "사업", "인적용역", "근로", "퇴직", "연금", "부동산등양도", "사용료", "유가증권양도", "기타"] | None, Field(description="소득 종류 — 근로·퇴직·연금은 비거주자만. 생략하면 구분표")] = None,
    payer_in_korea: Annotated[bool | None, Field(description="지급자 요건을 갖췄는지(선택) — 이자: 국가·지방자치단체·거주자·내국법인 또는 외국법인·비거주자의 국내사업장이 지급(외국법인·비거주자가 지급하고 그 국내사업장의 손금·필요경비에 산입되는 이자 포함, 거주자·내국법인의 국외사업장이 직접 차용한 차입금의 이자는 제외). "
                                                                 "배당: 내국법인, 법인으로 보는 단체, 그 밖에 국내에 소재하는 자가 지급. 선박등임대: 임차인이 거주자·내국법인 또는 외국법인·비거주자의 국내사업장(국가·지방자치단체는 해당 없음)")] = None,
    performed_in_korea: Annotated[bool | None, Field(description="용역·근로를 국내에서 제공했는지(선택) — 인적용역·근로·퇴직")] = None,
    asset_in_korea: Annotated[bool | None, Field(description="자산이 국내에 있는지(선택) — 부동산소득·부동산등양도·유가증권양도. 유가증권이면 내국법인이 발행한 주식등·그 밖의 유가증권, 증권시장에 상장된 외국법인 발행 주식등, 외국법인의 국내사업장이 발행한 그 밖의 유가증권인지")] = None,
    used_in_korea: Annotated[bool | None, Field(description="권리·자산·정보를 국내에서 사용하는지(선택) — 사용료")] = None,
    paid_in_korea: Annotated[bool | None, Field(description="대가를 국내에서 지급하는지(선택) — 사용료·연금")] = None,
    has_pe: Annotated[bool | None, Field(description="받는 자에게 국내사업장이 있는지(선택) — permanent_establishment_guide 결과")] = None,
    attributable_to_pe: Annotated[bool | None, Field(description="소득이 그 국내사업장과 실질적으로 관련되거나 귀속되는지(선택)")] = None,
    payer_is_individual: Annotated[bool | None, Field(description="부동산등양도소득의 양수자(지급자)가 개인인지(선택) — 개인이면 원천징수의무 없음")] = None,
    treaty_country: Annotated[str | None, Field(description="받는 자의 거주지국(한글, 선택) — 조약 조회 안내에 씀")] = None,
) -> dict:
    """Classify a payment to a foreign corporation or nonresident as Korean-source income by item (interest, dividends, real estate, leasing, business, personal services, employment, retirement, pension, real-estate transfers, royalties, securities transfers, other) and tell whether it is taxed by return or by withholding.

    국내원천소득 구분 안내 — 외국법인(법인세법 제93조 제1호~제10호)·비거주자(소득세법 제119조 제1호~제12호)가 받는 소득이 어느 호의 국내원천소득인지, 신고납부·종합과세인지 원천징수(분리과세)인지를 돌려준다.
    언제: 해외로 나가는 지급이 한국에서 과세되는 소득인지, 어떤 호·세율로 원천징수하는지 볼 때. 역외 사안의 둘째 고리(소득이 국내법에 닿는가).
    입력: year(2016~2026), recipient, income_kind, 원천 사실(payer_in_korea, performed_in_korea, asset_in_korea, used_in_korea, paid_in_korea), 과세방식 사실(has_pe, attributable_to_pe, payer_is_individual), treaty_country.
    반환: {기준 연도, 적용 기준, 수취인, 소득, 결론, 판정: [{항목(국내원천 해당·과세방식), 판정, 사유, 근거}], 확인 필요, 기준(그 호의 원천 기준), 연도별로 달라지는 것, 다음 단계, 계산 다음 단계: [{도구, 용도, 인자, 채울 인자}], 한계, 확인 시행본}. income_kind 없이 부르면 {구분: [{소득, 근거, 기준}]}.
    연도에 따라 다름: 2017.1.1. 시행본부터 조약상 국내 발생으로 간주되는 국외 제공 인적용역 포함(원천징수 3%), 2018년까지 원천징수 호는 제1호~제5호·2019년부터 제1호~제8호, 2020 시행본부터 사용료 단서가 다목·특허 침해 손해배상금 목으로 바뀜, 2024.12.31. 배당 호 가·다·라목 삭제.
    호 번호는 2016~2026 시행본에서 같고 목·세율은 2026.7.1. 시행본 기준 — 지난 지급분은 law_article(as_of=지급일). 시행령이 정하는 범위(사업·인적용역·근로·유가증권)는 확인 필요로 둠. 조약의 소득 구분·제한세율은 tax_treaty·treaty_withholding_rates. 읽기 전용, 외부 호출 없음.
    """
    return _dsi.guide(year, recipient, income_kind, payer_in_korea, performed_in_korea, asset_in_korea, used_in_korea, paid_in_korea,
                      has_pe, attributable_to_pe, payer_is_individual, treaty_country)


@mcp.tool(annotations=RO)
@bilingual
def substance_attribution_guide(
    year: Annotated[int | None, Field(description="소득·거래가 귀속되는 과세기간의 연도(2016~2026). 생략하면 요소와 연도별 변화")] = None,
    scenario: Annotated[Literal["차명재산", "명의위장 사업자", "기지회사", "도관회사", "우회거래"] | None, Field(description="사안 유형 — 차명재산(타인 명의 주식·예금 등), 명의위장 사업자, 기지회사(조세피난처 등의 외형뿐인 회사에 소득 유보), 도관회사(조약 혜택을 위한 중간 법인), 우회거래(제3자·다단계 거래)")] = None,
    cross_border: Annotated[bool | None, Field(description="국제거래인지(선택) — 생략하면 기지회사·도관회사·우회거래는 국제거래로 봄. 우회거래 추정(조세부담 50% 이하)은 국제거래에만 있음")] = None,
    nominee_lacks_control: Annotated[bool | None, Field(description="명의자에게 그 재산·사업을 지배·관리할 능력이 없는지(선택)")] = None,
    real_controller_exists: Annotated[bool | None, Field(description="명의자에 대한 지배권 등을 통해 실질적으로 지배·관리하는 자가 따로 있는지(선택)")] = None,
    avoidance_purpose: Annotated[bool | None, Field(description="명의와 실질의 괴리가 조세회피 목적에서 비롯됐는지(선택)")] = None,
    multi_step: Annotated[bool | None, Field(description="제3자를 통한 간접 거래이거나 둘 이상의 행위·거래를 거쳤는지(선택)")] = None,
    tax_burden_ratio: Annotated[float | None, Field(description="우회거래로 낸 한국 조세부담 ÷ 경제적 실질에 따라 계산한 조세부담(소수, 0.4 = 40%, 선택) — 0.5 이하면 추정 대상. 조세부담은 소득세·법인세와 그 밖에 조세조약 적용대상 조세만 넣어 계산(시행령 제3조제3항)", ge=0)] = None,
    transaction_amount: Annotated[int | None, Field(description="우회거래 금액(원, 선택) — 10억원 이하이고 감소액 1억원 이하면 추정 제외", ge=0)] = None,
    tax_reduction: Annotated[int | None, Field(description="우회거래를 통한 조세부담 감소액(원, 선택) — 소득세·법인세와 그 밖에 조세조약 적용대상 조세만 넣어 계산(시행령 제3조제3항)", ge=0)] = None,
    business_purpose_proven: Annotated[bool | None, Field(description="납세의무자가 정당한 사업 목적 등 조세회피 의도가 없음을 입증했는지(선택)")] = None,
    treaty_country: Annotated[str | None, Field(description="명의상 수취인의 거주지국(한글, 선택) — 조약 조회 안내에 씀")] = None,
) -> dict:
    """Substance-over-form attribution test — when the named holder differs from the real one (nominee assets, a business run under another's name, a base company in a low-tax jurisdiction, a conduit used for treaty benefits, a roundabout transaction), who is the taxpayer and whether the treaty-shopping presumption applies.

    실질과세·명의 위장 귀속 판정 틀 — 국세기본법 제14조와 국제조세조정에 관한 법률 제3조(2020년까지 제2조의2)에 사실을 대어, 귀속을 가르는 세 사정(명의자의 지배·관리 능력, 실질 지배·관리자, 조세회피 목적)과 우회거래 추정(조세부담 50% 이하, 10억원·1억원 소액 제외, 사업 목적 입증)을 요건별로 돌려준다.
    언제: 차명 재산, 명의위장 사업자, 조세피난처의 페이퍼컴퍼니, 조약 혜택용 도관회사, 다단계 우회거래에서 누구를 납세의무자로 볼지 정리할 때. 역외 사안의 셋째 고리(귀속 바로잡기).
    입력: year(2016~2026), scenario, cross_border, 귀속 사정(nominee_lacks_control, real_controller_exists, avoidance_purpose), 우회거래 사실(multi_step, tax_burden_ratio, transaction_amount, tax_reduction, business_purpose_proven), treaty_country.
    반환: {기준 연도, 적용 기준, 시나리오, 국제거래, 결론, 판정: [{항목, 판정(충족·미충족·확인 필요·추정됨 등), 사유, 근거}], 확인 필요(사실 확인 질문), 요소, 함께 걸리는 규정: [{규정, 근거, 내용, 도구}], 다음 단계, 계산 다음 단계, 해석·판례: [{문서번호, 구분, 일자, id, 쟁점, 요지, 읽은 범위}], 한계, 확인 시행본, 해석·판례 안내?}.
    연도에 따라 다름: 2019년까지 우회거래 추정 없음, 2020년 추정 신설(시행령 제3조의2, 2020.2.11. 시행), 2021년부터 제3조·시행령 제3조(기준 같음).
    사실 판단(지배·관리 능력, 조세회피 목적)은 하지 않고 넣은 답을 요건에 댐. 함께 걸리는 규정으로 명의신탁 증여의제(nominee_trust_guide), 명의대여 처벌(tax_crime_guide), 특정외국법인 유보소득(계산 MCP cfc_deemed_dividend), 실질적 관리장소(corporate_residence_guide), 역외거래 제척기간(계산 MCP assessment_limitation)을 가리킴. 읽기 전용, 외부 호출 없음.
    """
    return _substance.guide(year, scenario, cross_border, nominee_lacks_control, real_controller_exists, avoidance_purpose, multi_step,
                            tax_burden_ratio, transaction_amount, tax_reduction, business_purpose_proven, treaty_country)


@mcp.tool(annotations=RO)
@bilingual
def cfc_requirements_guide(
    year: Annotated[int | None, Field(description="특정외국법인 사업연도 개시연도(2016~2027). 생략하면 요건과 부칙별 적용 시점")] = None,
    filing_date: Annotated[str | None, Field(description="배당간주금액을 넣는 내국인의 과세표준 신고일 YYYY-MM-DD(선택) — 없으면 둘 다 역년으로 보고 year+2년 신고")] = None,
    burden_ratio: Annotated[float | None, Field(description="실제부담세액 ÷ 실제발생소득(0~1, 선택)", ge=0, le=1)] = None,
    related_party: Annotated[bool | None, Field(description="출자한 내국인과 특수관계인지(선택)")] = None,
    ownership_with_related_ratio: Annotated[float | None, Field(description="친족 등 보유분을 더한 내국인 보유비율(0~1, 선택)", ge=0, le=1)] = None,
    actual_income: Annotated[int | None, Field(description="실제발생소득 원화 환산액(원, 선택) — 2022 개시부터 3개 사업연도 연평균", ge=0)] = None,
    months: Annotated[int, Field(description="사업연도 개월 수(1~12)", ge=1, le=12)] = 12,
    has_fixed_facility: Annotated[bool | None, Field(description="현지에 사무소·점포·공장 등 고정시설이 있는지(선택)")] = None,
    self_managed: Annotated[bool | None, Field(description="스스로 사업을 관리·지배·운영하는지(선택)")] = None,
    mainly_local_business: Annotated[bool | None, Field(description="그 국가·지역에서 주로 사업하는지(선택)")] = None,
    holding_main_business: Annotated[bool | None, Field(description="주식 보유가 주된 사업(총수입금액 50% 초과)인지(선택)")] = None,
    subsidiaries_held_6_months: Annotated[bool | None, Field(description="모든 자회사 주식을 배당기준일 현재 6개월 이상 보유했는지(선택)")] = None,
    subsidiary_requirements_met: Annotated[bool | None, Field(description="자회사가 40% 이상 보유·제27조 미적용 요건을 갖췄는지(선택)")] = None,
    holding_income_ratio: Annotated[float | None, Field(description="해외지주회사 소득금액비율 A/(B-C-D)(0~1, 선택)", ge=0, le=1)] = None,
    listed_industry: Annotated[Literal["도매업", "금융 및 보험업", "부동산업", "전문·과학·기술 서비스업", "사업시설관리·사업지원·임대서비스업", "해당 없음"] | None, Field(description="제29조제1항제1호 업종(선택, 전문·과학·기술은 건축 기술·엔지니어링 등 제외) — 아니면 '해당 없음'")] = None,
    listed_industry_share: Annotated[float | None, Field(description="그 업종 수입금액·매입원가 비중(0~1, 선택)", ge=0, le=1)] = None,
    listed_industry_related_share: Annotated[float | None, Field(description="그 업종 거래 중 특수관계자 비중(0~1, 선택)", ge=0, le=1)] = None,
    same_country_unrelated_sales_share: Annotated[float | None, Field(description="도매업의 같은 국가등 비특수관계자 판매 비중(0~1, 선택)", ge=0, le=1)] = None,
    passive_main_business: Annotated[bool | None, Field(description="주식·채권 보유, 지식재산 제공, 선박·항공기·장비 임대, 투자신탁·기금 투자가 주된 사업인지(선택)")] = None,
    passive_income: Annotated[int | None, Field(description="수동소득 합계(원, 선택)", ge=0)] = None,
    total_revenue: Annotated[int | None, Field(description="총수입금액(원, 선택)", gt=0)] = None,
    passive_excluded_dividends: Annotated[int | None, Field(description="수동소득에서 빼는 배당금(원, 선택 — 시행령 제65조제4항 단서)", ge=0)] = None,
) -> dict:
    """Controlled foreign corporation (CFC) rule check — low-tax test, related-party and 10% ownership, exemptions (small income, active business, overseas holding company) and re-application (listed industries, passive income), by business year and filing date.

    특정외국법인 유보소득 배당간주 요건 판정 — 국제조세조정에 관한 법률 제27조~제29조(2020년까지 제17조~)를 사업연도·신고일로 갈라 요건별로 판정하고, 결과를 계산 MCP cfc_deemed_dividend의 같은 이름 인자로 돌려준다.
    언제: 저세율국 자회사의 유보소득이 내국인 배당으로 간주되는지, 계산 MCP cfc_deemed_dividend에 넣을 요건 칸(고정시설·해외지주회사·수동소득)을 정할 때.
    반환: {기준 연도, 적용 기준, 결론, 판정, 확인 필요, 계산 다음 단계, 다음 단계, 부칙별 적용 시점, 한계, 확인 시행본}.
    시점: 2022 개시분부터 최고세율 70% 이하, 2023.1.1. 신고분부터 해외지주회사·수동소득 개정, 2027.1.1. 신고분부터 15% 미만. 금액은 계산 MCP. 읽기 전용.
    """
    return _cfc_req.guide(year, filing_date, burden_ratio, related_party, ownership_with_related_ratio, actual_income, months,
                          has_fixed_facility, self_managed, mainly_local_business, holding_main_business, subsidiaries_held_6_months,
                          subsidiary_requirements_met, holding_income_ratio, listed_industry, listed_industry_share, listed_industry_related_share,
                          same_country_unrelated_sales_share, passive_main_business, passive_income, total_revenue, passive_excluded_dividends)


@mcp.tool(annotations=RO)
@bilingual
def exit_tax_requirements_guide(
    departure_date: Annotated[str | None, Field(description="출국일 YYYY-MM-DD(~2027-12-31). 생략하면 요건·셈법·부칙별 적용 시점")] = None,
    residence_periods: Annotated[list[dict] | None, Field(description="국내에 주소·거소를 둔 구간 [{kind: 주소|거소, start: 주소를 둔 날·입국일, end?: 끝난 날·출국일(생략하면 departure_date)}] — 날짜로 세어 합계 연수로 바꿈")] = None,
    residence_years_in_10: Annotated[float | None, Field(description="구간 대신 합계 연수를 직접(0~10, 선택) — residence_periods가 있으면 그쪽을 씀", ge=0, le=10)] = None,
    major_shareholder: Annotated[bool | None, Field(description="출국일이 속하는 연도의 직전 연도 종료일 현재 시행령 제167조의8제1항 대주주인지(선택)")] = None,
    foreign_shares_value: Annotated[int | None, Field(description="2027년 출국분: 출국 당시 국외주식등 양도가액(출국일 시가) 합계(원, 선택)", ge=0)] = None,
    foreign_worker: Annotated[bool | None, Field(description="2027년 출국분: 외국인인 임원·사용인인지(선택)")] = None,
    work_days_in_korea: Annotated[int | None, Field(description="2027년 출국분: 출국일 10년 창 안에서 국내 근로를 제공한 기간의 날수(근무한 날만이 아니라 근로 제공 기간의 달력 날수, 주소·거소 합계 일수 이하, 선택)", ge=0)] = None,
    work_end_date: Annotated[str | None, Field(description="2027년 출국분: 국내 근로 제공이 끝난 날 YYYY-MM-DD(선택)")] = None,
    daily_worker: Annotated[bool | None, Field(description="2027년 출국분: 일용근로자인지(선택)")] = None,
    family_of_foreign_worker_acquired_before_work: Annotated[bool | None, Field(description="2027년 출국분: 외국인근로자의 배우자·20세 이하 직계비속이 그 근로 시작 전에 취득한 국외주식등인지(선택)")] = None,
) -> dict:
    """Departure (exit) tax requirement check — 5 of the last 10 years' domicile/residence counted from dates, major-shareholder test at the prior year end, shares in scope and the 2027 foreign-share exclusions, by departure date.

    국외전출세 요건 판정 — 소득세법 제118조의9(출국일 10년 중 주소·거소 5년 이상, 직전 연도 말 대주주)를 출국일로 시행본을 골라 판정하고, 주소·거소 구간을 날짜로 세어 계산 MCP emigration_exit_tax의 residence_years_in_10으로 넘긴다.
    언제: 대주주인 거주자가 해외로 이주할 때 국외전출세 납세의무가 있는지, 계산 MCP emigration_exit_tax에 넣을 거주 연수·대주주·외국인근로자 제외를 정할 때.
    반환: {출국일, 적용 기준, 결론, 판정, 거주기간 계산, 대상 주식등, 확인 필요, 계산 다음 단계, 다음 단계, 부칙별 적용 시점, 한계, 확인 시행본}.
    시점: 2018.1.1. 출국분부터(법률 제14389호 부칙 제9조), 2027.1.1. 출국분부터 국외주식등 포함(법률 제21221호 부칙 제8조). 세액은 계산 MCP. 읽기 전용.
    """
    return _exit_req.guide(departure_date, residence_periods, residence_years_in_10, major_shareholder, foreign_shares_value, foreign_worker,
                           work_days_in_korea, work_end_date, daily_worker, family_of_foreign_worker_acquired_before_work)


@mcp.tool(annotations=RO)
@bilingual
def foreign_gift_requirements_guide(
    gift_date: Annotated[str | None, Field(description="증여일 YYYY-MM-DD(2017-01-01~2027-12-31). 생략하면 요건·다른 경로·부칙별 적용 시점")] = None,
    donor_resident: Annotated[bool | None, Field(description="증여자가 증여일 현재 거주자인지(상증법 제2조제8호, 국내에 본점·주된 사무소가 있는 비영리법인 포함, 선택)")] = None,
    recipient_resident: Annotated[bool | None, Field(description="수증자가 증여일 현재 거주자인지(false면 비거주자 — 국내에 본점·주된 사무소가 없는 비영리법인 포함, 선택)")] = None,
    property_abroad: Annotated[bool | None, Field(description="증여재산이 국외에 있는지(소재지는 상증법 제5조, 선택)")] = None,
    effective_on_death: Annotated[bool | None, Field(description="증여자의 사망으로 효력이 생기는 증여(사인증여)인지(선택)")] = None,
    related_party: Annotated[bool | None, Field(description="수증자가 증여자의 특수관계인(국세기본법 제2조제20호)인지 — 면제 요건(선택)")] = None,
    foreign_gift_tax_imposed: Annotated[bool | None, Field(description="그 재산에 외국 법령으로 증여세(같은 성질의 조세 포함, 세액 면제 포함)가 부과되는지 — 면제 요건(선택)")] = None,
    relation: Annotated[Literal["배우자", "직계존속", "직계비속", "기타친족", "기타"] | None, Field(description="수증자 기준 증여자 관계 — 계산 MCP에 그대로 넘김(선택)")] = None,
    recipient_minor: Annotated[bool | None, Field(description="수증자가 미성년자인지 — 계산 MCP에 넘김(선택)")] = None,
    generation_skip: Annotated[bool | None, Field(description="자녀 아닌 직계비속 수증(세대생략)인지 — 계산 MCP에 넘김(선택)")] = None,
    gift_value: Annotated[int | None, Field(description="증여재산가액(원, 원화 환산 시가) — 계산 MCP에 넘김(선택)", ge=0)] = None,
    foreign_tax_paid: Annotated[int | None, Field(description="외국에 실제 낸 증여세(원화, 가산세 제외) — 계산 MCP에 넘김(선택)", ge=0)] = None,
    foreign_tax_base: Annotated[int | None, Field(description="외국 법령에 따른 증여세 과세표준(원화) — 계산 MCP에 넘김(선택)", ge=0)] = None,
) -> dict:
    """Foreign-gift gift tax requirement check (a resident's gift of foreign property to a nonresident, LCITA Art. 35 / former Art. 21) by gift date, with the exemption test and routing to the right gift-tax calculation.

    국외 증여 증여세 과세특례 요건 판정 — 국제조세조정에 관한 법률 제35조(2020년까지 구 제21조): 거주자가 비거주자에게 국외 재산을 증여(사인증여 제외)하면 증여자가 납부, 특수관계인이 아니고 외국 증여세가 부과되면 면제.
    언제: 해외에 사는 자녀 등에게 해외 재산을 증여할 때 누가 어느 법으로 증여세를 내는지, 계산 MCP foreign_gift_tax에 넣을 인자(면제 여부 포함)를 정할 때.
    반환: {증여일, 적용 기준, 결론, 판정, 확인 필요, 계산 다음 단계?, 다음 단계, 부칙별 적용 시점, 한계, 확인 시행본}.
    시점: 증여일로 조문을 고름(2021.1.1.부터 제35조). 수증자가 거주자면 상증법 제4조의2제1항제1호, 비거주자·국내 재산이면 같은 항 제2호로 안내. 세액은 계산 MCP. 읽기 전용.
    """
    return _fgift_req.guide(gift_date, donor_resident, recipient_resident, property_abroad, effective_on_death, related_party, foreign_gift_tax_imposed,
                            relation, recipient_minor, generation_skip, gift_value, foreign_tax_paid, foreign_tax_base)


@mcp.tool(annotations=RO)
@bilingual
def foreign_asset_transfer_guide(
    transfer_date: Annotated[str | None, Field(description="양도일 YYYY-MM-DD(2016-01-01~2027-12-31). 생략하면 요건·자산별 과세 방식·부칙별 적용 시점")] = None,
    asset_kind: Annotated[Literal["토지·건물", "부동산에 관한 권리", "기타자산", "국외주식"] | None, Field(description="국외에 있는 양도 자산의 종류 — 국외주식은 외국법인이 발행했거나 외국 시장에 상장된 주식등")] = None,
    resident: Annotated[bool | None, Field(description="양도일 현재 거주자인지(소득세법 제1조의2, residency_check 결과, 선택)")] = None,
    residence_periods: Annotated[list[dict] | None, Field(description="국내에 주소·거소를 둔 구간 [{kind: 주소|거소, start: YYYY-MM-DD, end?: YYYY-MM-DD}] — end를 비우면 양도일까지. 거소는 입국일을 start로(선택)")] = None,
    residence_start: Annotated[str | None, Field(description="양도일까지 끊김 없이 국내에 주소·거소를 둔 첫날 YYYY-MM-DD — residence_periods 대신(선택)")] = None,
    foreigner: Annotated[bool | None, Field(description="외국인인지 — 소득세법 제3조제1항 단서 안내(선택)")] = None,
    house: Annotated[bool | None, Field(description="양도한 토지·건물이 주택인지 — 1세대1주택 비과세 안내(선택)")] = None,
    fx_loan: Annotated[bool | None, Field(description="국외에서 외화를 빌려 취득했는지 — 외화차입금 환차익 제외 안내(선택)")] = None,
    foreign_tax: Annotated[bool | None, Field(description="그 양도소득에 외국에서 세금을 냈거나 낼 것이 있는지 — 외국납부세액 공제·필요경비 산입 안내(선택)")] = None,
    sme: Annotated[bool | None, Field(description="국외주식 발행법인이 중소기업인지 — 계산 MCP에 넘김(선택)")] = None,
    transfer_price: Annotated[int | None, Field(description="양도가액(원화 환산) — 계산 MCP에 넘김(선택)", ge=0)] = None,
    acquisition_price: Annotated[int | None, Field(description="취득가액(원화 환산) — 계산 MCP에 넘김(선택)", ge=0)] = None,
    expenses: Annotated[int | None, Field(description="양도비 등 필요경비(원화 환산) — 계산 MCP에 넘김(선택)", ge=0)] = None,
) -> dict:
    """Foreign asset capital gains check (Income Tax Act Arts. 118-2 to 118-8; foreign shares under Art. 94(1)(3)(c) from 2020) — whether a resident who sells property or shares abroad owes Korean capital gains tax (resident on the transfer date, continuously domiciled or resident in Korea for 5+ years up to the transfer date), and how it is taxed, by transfer date.

    국외자산 양도소득 납세의무·과세 방식 판정 — 해외 부동산·부동산에 관한 권리·기타자산과 해외주식을 판 거주자가 양도소득세를 내는지(양도일 현재 거주자, 양도일까지 계속 5년 이상 국내에 주소·거소)를 날짜로 세어 판정하고, 소득 구분·세율·기본공제·장기보유 특별공제·예정신고와 확정신고, 외화차입금 환차익 제외·외국납부세액 공제 선택과 1세대1주택 비과세 요건 문언을 함께 준다.
    언제: 해외 부동산이나 해외주식을 판 사람이 귀국 몇 년 만에 팔았는데 신고 대상인지, 언제까지 신고하는지, 계산 MCP에 무엇을 넣는지 볼 때.
    반환: {양도일, 자산 종류, 적용 기준, 결론, 판정, 과세 방식, 함께 볼 것, 거주기간 계산?, 확인 필요, 계산 다음 단계?, 다음 단계, 부칙별 적용 시점, 한계, 확인 시행본}.
    시점: 양도일로 조문을 고름 — 국외 주식등은 2020.1.1. 이후 양도분부터 제94조제1항제3호다목(법률 제16834호 부칙 제18조), 국외주식의 5년 요건은 제118조제2항(세액 계산 준용) 문언으로 보고, 국세청 사전-2024-법규재산-0409가 2023년 양도 해외상장 ETF에 같은 요건을 적용한 사례를 붙임. 국외주식 세액은 계산 MCP stock_capital_gains_tax. 읽기 전용.
    """
    return _fat.guide(transfer_date, asset_kind, resident, residence_periods, residence_start, foreigner, house, fx_loan, foreign_tax, sme,
                      transfer_price, acquisition_price, expenses)


@mcp.tool(annotations=RO)
@bilingual
def foreign_resident_scope_guide(
    tax_year: Annotated[int | None, Field(description="과세기간(연도, 2016~2027). 생략하면 요건·효과·함께 바뀌는 것")] = None,
    foreigner: Annotated[bool | None, Field(description="외국인인지(대한민국 국적이 없음, 선택)")] = None,
    resident: Annotated[bool | None, Field(description="그 과세기간에 거주자인지(소득세법 제1조의2, residency_check 결과, 선택)")] = None,
    residence_periods: Annotated[list[dict] | None, Field(description="국내에 주소·거소를 둔 구간 [{kind: 주소|거소, start: YYYY-MM-DD, end?: YYYY-MM-DD}] — end를 비우면 과세기간 종료일까지. 거소는 입국일을 start로(선택)")] = None,
    residence_years_in_10: Annotated[float | None, Field(description="과세기간 종료일 10년 전부터 국내 주소·거소 합계 연수 — residence_periods 대신(선택)", ge=0, le=10)] = None,
    departure_date: Annotated[str | None, Field(description="그해 출국해 비거주자가 됐으면 출국일 YYYY-MM-DD — 과세기간 종료일이 됨(소득세법 제5조제3항, 선택)")] = None,
) -> dict:
    """Short-term foreign resident check (Income Tax Act Art. 3(1) proviso) — whether a foreign resident has had a domicile or residence in Korea for 5 years or less in the 10 years to the end of the tax year, so that foreign-source income is taxed only when paid in or remitted to Korea, with the linked overseas account and overseas investment reporting exemptions by year.

    외국인 거주자의 과세 범위 판정 — 소득세법 제3조제1항 단서: 과세기간 종료일 10년 전부터 국내에 주소·거소를 둔 기간의 합계가 5년 이하인 외국인 거주자는 국외에서 발생한 소득을 국내에서 지급받거나 국내로 송금한 것만 과세. 구간을 날짜로 세어 판정하고, 같은 기준을 쓰는 해외금융계좌 신고 면제(국제조세조정에 관한 법률 제54조)와 해외현지법인·해외부동산·해외신탁 자료 제출 의무자 제외(제58조제1항)를 연도별로 함께 준다.
    언제: 한국에 파견 온 외국인 임직원의 해외 급여·해외 이자·배당이 과세되는지, 해외 계좌를 신고해야 하는지 볼 때.
    반환: {과세기간, 적용 기준, 결론, 과세 범위, 판정, 거주기간 계산, 함께 볼 것, 확인 필요, 계산 다음 단계?, 다음 단계, 한계, 확인 시행본}.
    시점: 과세기간 종료일(출국한 해는 출국일)로 10년 창을 잡음. 해외금융계좌 면제는 2024.1.1. 시행본부터 제54조제1호가목으로 따로 서고 그 전은 재외국민과 한 호에 묶인 문언이라 확인 필요로 둠. 2024년분부터 계산 MCP overseas_account_reporting에 연수를 넘김. 읽기 전용.
    """
    return _frs.guide(tax_year, foreigner, resident, residence_periods, residence_years_in_10, departure_date)


@mcp.tool(annotations=RO)
@bilingual
def offshore_case_guide(
    year: Annotated[int | None, Field(description="소득·보유가 속하는 과세기간의 연도(2016~2027). 생략하면 네 고리와 신고·자료 제출 의무 요지")] = None,
    actor: Annotated[Literal["개인", "법인"] | None, Field(description="사안의 주체 — 개인 또는 법인. 생략하면 요지")] = None,
    status: Annotated[Literal["거주자·내국법인", "비거주자·외국법인"] | None, Field(description="첫 고리의 답이 이미 정해졌으면(선택) — residency_check·corporate_residence_guide 결과")] = None,
    structures: Annotated[list[Literal["차명재산", "명의위장 사업자", "기지회사", "도관회사", "우회거래", "특수관계 거래"]] | None, Field(description="사안에 있는 명의·거래 구조(선택, 여러 개)")] = None,
    holdings: Annotated[list[Literal["해외금융계좌", "해외현지법인", "해외부동산", "해외신탁"]] | None, Field(description="보유한 해외 자산(선택, 여러 개)")] = None,
    unreported: Annotated[list[Literal["해외금융계좌", "해외현지법인", "해외부동산", "해외신탁"]] | None, Field(description="신고·자료 제출을 하지 않은 것(선택, 여러 개)")] = None,
    unreported_account_amount: Annotated[int | None, Field(description="해외금융계좌 미신고·과소신고 금액(원, 선택) — 50억원 초과면 형사처벌 대상", ge=0)] = None,
    no_return: Annotated[bool | None, Field(description="해당 세목의 과세표준 신고를 하지 않았는지(선택) — 제척기간·가산세 안내에 씀")] = None,
    fraud: Annotated[bool | None, Field(description="사기나 그 밖의 부정한 행위가 있는지(선택) — 제척기간·가산세 안내에 씀")] = None,
    treaty_country: Annotated[str | None, Field(description="상대국(한글, 선택) — 조약 조회 안내에 씀")] = None,
) -> dict:
    """Walk an offshore tax case through four links — does the person or entity fall under Korean tax law, does the income, who is it really attributed to, and what must be reported — with the tool to call at each link, overseas reporting duties and penalties, and how likely the facts are to surface.

    역외 사안 네 고리 안내 — 한 사실관계를 사람·법인이 국내법에 닿는가, 소득이 닿는가, 귀속 바로잡기, 드러내기의 네 순서로 대어 보고, 고리마다 부를 도구·넘길 인자·확인할 사실을 돌려준다. 넷째 고리는 해외금융계좌·해외현지법인·해외부동산·해외신탁의 신고·자료 제출 의무, 미이행 과태료·처벌, 부과제척기간·가산세를 함께 준다.
    언제: 해외 계좌·법인·부동산·신탁이 얽힌 사안을 처음 받아 무엇부터 볼지 순서를 잡을 때, 미신고 해외 자산의 제재와 기간을 한 번에 볼 때.
    입력: year(2016~2027), actor(개인·법인), status(첫 고리 답), structures(명의·거래 구조), holdings(보유 해외 자산), unreported(미신고·미제출), unreported_account_amount, no_return, fraud, treaty_country.
    반환: {기준 연도, 적용 기준, 대상, 고리: [{고리, 상태, 효과, 부를 도구: [{도구, 인자, 추가로 넣을 인자, 용도}], 확인할 사실}], 신고·자료 제출 판정: [{항목, 판정(의무 확인·미이행·확인 필요·해당 없음), 사유, 근거}], 신고·자료 제출(유형별 의무·근거·면제·미이행·도구·자료 경로·적용 시기), 계산 다음 단계: [{도구, 용도, 인자, 채울 인자, 안내}], 드러날 가능성: [{대상, 등급, 이유}], 드러날 가능성 안내, 다음 단계, 한계, 확인 시행본}.
    연도에 따라 다름: 2020년분까지는 전부개정 전 조문(해외금융계좌 국제조세조정에 관한 법률 제34조, 해외현지법인·해외부동산 소득세법 제165조의2·법인세법 제121조의2 — 2020년분의 제출기한은 부칙 제17651호 제17조에 따라 종료일이 속하는 달의 말일부터 6개월, 해외금융계좌 과태료·소명은 구 제35조·제34조의3으로 안내, 2016~2019년분 해외현지법인·해외부동산과 그 제재 조문은 확인 필요), 2021년분부터 제53조·제58조. 해외부동산 보유현황은 2022.1.1. 시행 개정으로 더해져 2021년분(제출기한이 시행 뒤)부터 제출하고 그 과태료는 2023.1.1. 이후 위반부터, 해외신탁명세는 2025.1.1. 이후 개시 과세기간부터, 역외거래 제척기간 7년·10년은 2019년 성립분부터, 부정행위 15년은 2018년 성립분까지·가산세 60%는 2019년 거래분까지 '국제거래'에서 발생한 부정행위만(아니면 10년·40% — 두 경우를 함께 적음). 신고·제출하지 않았다고 넣어도 그 연도분의 기한(다음 연도 6월 30일)이 오늘까지 지나지 않았으면 미이행으로 단정하지 않음.
    판정은 하지 않음 — 고리별 판정은 residency_check·corporate_residence_guide·domestic_source_income_guide·substance_attribution_guide와 계산 MCP가 맡음. '드러날 가능성'은 법정 기준이 아니라 과세당국이 자료를 받는 법정 경로(정기 금융정보 교환, 외국환 신고, 명세 제출)가 있는지로 나눈 분류. 읽기 전용, 외부 호출 없음.
    """
    return _offshore.guide(year, actor, status, structures, holdings, unreported, unreported_account_amount, no_return, fraud, treaty_country)


@mcp.tool(annotations=RO)
@bilingual
def treaty_benefit_guide(
    payment_date: Annotated[str | None, Field(description="소득을 지급하는 날(YYYY-MM-DD, 2016-01-01~2026-12-31). 생략하면 판정 순서 요지")] = None,
    recipient: Annotated[Literal["외국법인", "비거주자"] | None, Field(description="소득을 받는 자 — 외국법인 또는 비거주자(개인). 생략하면 요지")] = None,
    benefit: Annotated[Literal["제한세율", "비과세·면제"], Field(description="적용받으려는 조약 혜택")] = "제한세율",
    income_kind: Annotated[Literal["이자", "배당", "사용료", "인적용역", "사업", "유가증권양도", "기타"] | None, Field(description="소득 종류(선택) — 비과세·면제 신청 대상 소득인지와 계산 도구 안내에 씀")] = None,
    treaty_in_force: Annotated[bool | None, Field(description="지급일에 상대국과의 조세조약이 발효 중이고 그 소득 조문이 혜택을 주는지(선택)")] = None,
    resident_of_treaty_country: Annotated[bool | None, Field(description="받는 자가 조약상 상대국 거주자인지 — 거주자증명서(선택)")] = None,
    beneficial_owner: Annotated[bool | None, Field(description="받는 자가 그 소득의 실질귀속자인지(선택) — 국외투자기구를 거치면 fund_case로 판정")] = None,
    through_fund: Annotated[bool | None, Field(description="국외투자기구를 통해 지급받는지(선택)")] = None,
    fund_case: Annotated[Literal["조약상 납세의무자", "조약상 수익적 소유자", "투자자 입증", "투자자 미입증"] | None, Field(description="국외투자기구의 경우(선택) — 기구가 설립지국에서 조약상 납세의무자, 조약이 기구를 수익적 소유자로 취급, 기구가 투자자를 입증, 투자자를 입증하지 못함")] = None,
    application_received: Annotated[bool | None, Field(description="지급 전에 제한세율 적용신청서(또는 비과세·면제신청서)를 받았는지(선택)")] = None,
    treaty_shopping_suspected: Annotated[bool | None, Field(description="받는 자와 최종 수익자 사이에 중간 법인·거래 단계를 둔 구조인지(선택)")] = None,
    treaty_country: Annotated[str | None, Field(description="상대국(한글, 선택) — 조약 조회 안내에 씀")] = None,
    accrual_date: Annotated[str | None, Field(description="소득이 발생한 날(YYYY-MM-DD, 선택) — 인적용역소득의 비과세·면제 신청 대상 여부를 가를 때 씀(2026.1.1. 이후 발생분부터 대상). 생략하면 2026년 지급분은 '확인 필요'")] = None,
) -> dict:
    """Check whether a tax-treaty benefit (reduced rate, exemption) applies to a payment to a foreign corporation or non-resident — treaty in force, treaty residence, beneficial ownership including overseas investment vehicles, treaty abuse, and the application procedure — with the refund-claim window when it was not applied.

    조세조약 혜택 적용 판정 — 외국법인·비거주자에게 지급하는 소득에 조약의 제한세율·비과세·면제를 적용할 수 있는지를 조약 발효, 상대국 거주자, 실질귀속자(국외투자기구 특례 포함), 조약 남용(우회거래), 신청 절차 순서로 대어 본다.
    언제: 원천징수의무자가 지급 전에 제한세율을 써도 되는지 확인할 때, 펀드를 거쳐 지급하는 배당·이자의 실질귀속자를 따질 때, 신청서를 못 받아 국내세율로 뗀 뒤 돌려받을 길을 볼 때.
    입력: payment_date, recipient, benefit, income_kind, treaty_in_force, resident_of_treaty_country, beneficial_owner, through_fund, fund_case, application_received, treaty_shopping_suspected, treaty_country, accrual_date.
    반환: {기준일, 적용 기준, 수취인, 혜택, 결론, 판정: [{항목, 판정(충족·미충족·확인 필요·해당 없음), 사유, 근거}], 확인 필요, 절차(세무서 제출·경정청구 기간과 조항), 계산 다음 단계, 다음 단계, 한계, 확인 시행본}.
    지급일에 따라 다름: 국외투자기구 실질귀속자 특례는 2020.1.1. 시행, 실질귀속자 증명서류는 2023.1.1. 이후 신청분, 원천징수의무자의 신청서 세무서 제출은 2026.1.1. 이후 신청분, 경정청구는 2018.12. 이후 원천징수분이 '다음 달 11일부터 5년'(부칙으로 2018.12.분 포함), 인적용역소득의 비과세·면제 신청은 2026.1.1. 이후 발생분부터(지급일이 아니라 발생일 — 2026년 지급분은 accrual_date가 없으면 '확인 필요').
    판정은 입력한 사실을 요건에 대어 본 것 — 거주자·실질귀속자·조약 남용의 사실 판단과 조약별 혜택 배제 조항은 tax_treaty·substance_attribution_guide로 따로 확인. 읽기 전용, 외부 호출 없음.
    """
    return _treaty_benefit.guide(payment_date, recipient, benefit, income_kind, treaty_in_force, resident_of_treaty_country, beneficial_owner,
                                 through_fund, fund_case, application_received, treaty_shopping_suspected, treaty_country, accrual_date=accrual_date)


@mcp.tool(annotations=RO)
@bilingual
def global_minimum_tax_scope(
    fiscal_year_start: Annotated[str | None, Field(description="최종모기업이 연결재무제표를 작성하는 사업연도의 개시일(YYYY-MM-DD, 2026-12-31까지). 생략하면 요건 요지")] = None,
    prior_revenues_eur: Annotated[list[float] | None, Field(description="직전 4개 사업연도의 최종모기업 연결매출액(유로, 12개월 환산) — 최대 4개(선택)")] = None,
    multinational: Annotated[bool | None, Field(description="최종모기업 소재지국 밖에 기업 또는 고정사업장이 있는 그룹인지(선택)")] = None,
    located_in_korea: Annotated[bool | None, Field(description="판정하려는 기업이 국내에 소재하는지(선택)")] = None,
    excluded_entity: Annotated[Literal["정부기업", "국제기구", "비영리기구", "연금펀드", "최종모기업인 투자펀드", "최종모기업인 부동산투자기구", "제외기업이 소유한 기업", "해당 없음"] | None, Field(description="제외기업 해당 여부(선택)")] = None,
    role: Annotated[Literal["최종모기업", "중간모기업", "부분소유모기업", "그 밖의 구성기업"] | None, Field(description="그룹 안에서의 지위(선택)")] = None,
    holds_low_taxed_entity: Annotated[bool | None, Field(description="실효세율 15% 미만 국가의 구성기업 소유지분을 보유하는지(선택)")] = None,
    fiscal_year_end: Annotated[str | None, Field(description="그 사업연도의 종료일(YYYY-MM-DD, 선택) — 신고기한 계산에 씀")] = None,
    first_year: Annotated[bool | None, Field(description="그룹이 글로벌최저한세를 처음 적용받는 사업연도인지(선택) — 신고기한이 18개월")] = None,
) -> dict:
    """Check whether a group and an entity fall within Korea's global minimum tax (Pillar Two) — multinational group, EUR 750 million revenue in two of the four preceding years, excluded entities, domestic constituent entity — with which charging rules apply by fiscal-year start and the information-return deadline.

    글로벌최저한세 적용 대상 판정 — 그룹과 기업이 국제조세조정에 관한 법률 제5장의 적용 대상인지를 다국적기업그룹, 연결매출액(직전 4개 사업연도 중 2개 이상 7억5천만유로 이상), 제외기업, 국내구성기업 순서로 대어 본다.
    언제: 그룹이 글로벌최저한세 대상인지 처음 가를 때, 어느 과세 규칙이 그 사업연도에 시행 중인지 볼 때, 정보신고서 제출기한을 잡을 때.
    입력: fiscal_year_start, prior_revenues_eur, multinational, located_in_korea, excluded_entity, role, holds_low_taxed_entity, fiscal_year_end, first_year.
    반환: {기준일, 적용 기준, 결론, 판정: [{항목, 판정(충족·미충족·확인 필요·해당·해당 없음), 사유, 근거}], 확인 필요, 적용 규칙: [{규칙, 적용, 내용, 근거, 적용 시기}], 역할별 과세?, 신고?: {기한, 근거, 계산?, 안내}(2024.1.1. 전 개시분에는 두 칸이 없고, 대상이 아니면 신고는 null), 최저한세율, 다음 단계, 한계, 확인 시행본}.
    사업연도 개시일에 따라 다름: 소득산입규칙은 2024.1.1. 이후, 소득산입보완규칙은 2025.1.1. 이후, 내국추가세액은 2026.1.1. 이후 개시하는 사업연도분부터. 연결매출액의 조정사항 반영은 2025.1.1. 이후 신고분부터(부칙 제20612호 제6조제1호)라 2024년 개시 사업연도분도 포함.
    적용 대상인지만 판정 — 실효세율·추가세액·배분액은 계산하지 않음. 신고기한은 종료일부터 15개월(최초적용연도 18개월)이 되는 날과 2026.6.30. 중 늦은 날이며, 그날이 토·일요일·공휴일·노동절이면 그 다음 날. 읽기 전용, 외부 호출 없음.
    """
    return _gmt.guide(fiscal_year_start, prior_revenues_eur, multinational, located_in_korea, excluded_entity, role, holds_low_taxed_entity, fiscal_year_end, first_year)


@mcp.tool(annotations=RO)
@bilingual
def related_party_interest_guide(
    year: Annotated[int | None, Field(description="사업연도 개시일이 속하는 연도(2016~2026). 생략하면 규정 순서 요지")] = None,
    borrower: Annotated[Literal["내국법인", "외국법인 국내사업장"], Field(description="이자를 지급하는 쪽")] = "내국법인",
    from_controlling_shareholder: Annotated[bool | None, Field(description="국외지배주주(외국주주·그 외국주주가 출자한 외국법인 등)에게서 빌린 금액이 있는지(선택)")] = None,
    from_shareholder_related: Annotated[bool | None, Field(description="국외지배주주의 특수관계인에게서 빌린 금액이 있는지(선택)")] = None,
    guaranteed_by_controlling_shareholder: Annotated[bool | None, Field(description="국외지배주주의 지급보증(담보 제공 등 실질적 보증 포함)으로 제3자에게서 빌린 금액이 있는지(선택)")] = None,
    from_foreign_related: Annotated[bool | None, Field(description="국외특수관계인에게서 빌린 금액이 있는지(선택) — 소득 대비 과다이자")] = None,
    financial: Annotated[bool | None, Field(description="금융 및 보험업을 하는 법인인지(선택) — 과다이자 적용 배제, 과소자본 배수 6배")] = None,
    arm_length_proven: Annotated[bool | None, Field(description="차입 규모·조건이 특수관계 없는 자 사이의 통상적인 차입과 같거나 유사함을 증명할 수 있는지(선택) — 과소자본 적용 배제")] = None,
    hybrid_instrument: Annotated[bool | None, Field(description="국외특수관계인과의 거래 중 우리는 부채·이자, 상대국은 자본·배당으로 보는 금융상품이 있는지(선택)")] = None,
    taxed_by_counterpart: Annotated[bool | None, Field(description="그 이자가 적정기간 안에 상대국에서 상대방 소득에 포함되는 등 과세되는지(선택)")] = None,
) -> dict:
    """Check which Korean limits apply to interest paid to foreign controlling shareholders and foreign related parties — thin capitalization, the 30% earnings-stripping cap, hybrid financial instruments, and the order when they overlap, by fiscal year.

    국외지배주주·국외특수관계인에게 지급하는 이자의 손금불산입 요건 판정 — 과소자본(출자금액의 2배 초과 차입금), 소득 대비 과다이자(조정소득금액의 30% 초과 순이자비용), 혼성금융상품, 그리고 겹칠 때의 적용 순서를 사업연도별 조문으로 대어 본다.
    언제: 외국 모회사·관계회사에서 돈을 빌린 법인의 이자를 비용으로 인정받을 수 있는지 처음 가를 때, 어느 연도에 어느 조문이 걸리는지 볼 때.
    입력: year, borrower, from_controlling_shareholder, from_shareholder_related, guaranteed_by_controlling_shareholder, from_foreign_related, financial, arm_length_proven, hybrid_instrument, taxed_by_counterpart.
    반환: {기준 연도, 적용 기준, 차입 법인, 결론, 판정: [{항목, 판정(적용 대상·해당 없음·확인 필요), 사유, 근거}], 적용 순서: {판정, 내용, 근거}, 확인 필요, 계산 다음 단계: [{도구, 인자, 채울 인자, 용도}], 다음 단계, 한계, 확인 시행본}.
    사업연도 개시 연도에 따라 다름: 2020년까지는 구 제14조·제15조의2·제15조의3, 2021년부터 제22조·제24조·제25조(2021.1.1. 전부개정, 부칙 제17651호 제2조), 적용 순서는 2019·2020년 개시분 구 제16조, 2021년부터 제26조. 소득 대비 과다이자는 2019년 개시분부터(같은 부칙 제6조), 혼성금융상품은 2021년부터 지급한 사업연도 손금불산입에서 적정기간 종료 사업연도 익금산입으로 바뀜(2021.1.1. 전 지급분은 종전, 같은 부칙 제24조), 혼성금융상품 자료 제출은 2023.1.1. 시행, 제26조제2항·제3항 개정 순서는 2025년 개시분부터(부칙 제20612호 제4조).
    요건 판정만 — 손금불산입 금액은 계산 MCP thin_capitalization·excess_interest_limits. 시행령(배수·금융업·혼성금융상품 범위·적정기간)은 현행본으로 대조. 읽기 전용, 외부 호출 없음.
    """
    return _rpi.guide(year, borrower, from_controlling_shareholder, from_shareholder_related, guaranteed_by_controlling_shareholder,
                      from_foreign_related, financial, arm_length_proven, hybrid_instrument, taxed_by_counterpart)


@mcp.tool(annotations=RO)
@bilingual
def foreign_pass_through_entity_guide(
    date: Annotated[str | None, Field(description="국외투과단체과세특례 적용 신청일 또는 소득세·법인세 과세표준 신고일(YYYY-MM-DD, 2026-12-31까지). 생략하면 요건 요지")] = None,
    investor: Annotated[Literal["거주자", "내국법인", "투자신탁등", "비거주자·외국법인"] | None, Field(description="신청하려는 출자자(주주·출자자·수익자) 구분(선택) — 투자신탁등은 자본시장법상 투자신탁·투자합자조합·투자익명조합")] = None,
    entity_form: Annotated[Literal["외국법인", "국외투자기구", "법인 아닌 단체와 유사한 단체", "해당 없음"] | None, Field(description="국외 단체의 형태(선택)")] = None,
    established_abroad: Annotated[bool | None, Field(description="그 단체가 국외에서 설립되었는지(선택)")] = None,
    investors_directly_liable: Annotated[bool | None, Field(description="설립지나 본점·주사무소 소재지국 세법에 따라 단체가 아닌 출자자가 그 소득에 직접 납세의무를 지는지(선택)")] = None,
    no_tax_on_anyone: Annotated[bool | None, Field(description="그 나라가 개인과 법인의 소득 전부에 납세의무를 두지 않는 나라인지(선택)")] = None,
    applied: Annotated[bool | None, Field(description="국외투과단체과세특례 적용 신청을 했는지(선택)")] = None,
    still_meets_requirements: Annotated[bool | None, Field(description="적용받은 뒤에도 단체가 요건을 계속 충족하는지(선택) — 포기 판정")] = None,
    tiered: Annotated[bool | None, Field(description="국외투과단체가 다른 국외투과단체에 투자하는 연속 구조인지(선택)")] = None,
    exclusion_filed: Annotated[bool | None, Field(description="연속 구조에서 적용제외 신청서를 냈는지(선택)")] = None,
) -> dict:
    """Check Korea's elective pass-through treatment for foreign fiscally transparent entities (국외투과단체과세특례) — entity, local direct taxation of investors, eligible investor, application, effects and withdrawal, by application or filing date.

    국외투과단체 과세특례 판정 — 국외에서 설립되어 현지에서 출자자가 직접 납세의무를 지는 단체의 소득을, 신청한 거주자·내국법인의 소득으로 보아 과세하는 국제조세조정에 관한 법률 제34조의2의 요건·신청·효과를 대어 본다.
    언제: 해외 투과단체에 투자한 거주자·내국법인·펀드가 그 단체 소득을 바로 자기 소득으로 신고할 수 있는지, 신청하면 무엇이 달라지는지 볼 때.
    입력: date, investor, entity_form, established_abroad, investors_directly_liable, no_tax_on_anyone, applied, still_meets_requirements, tiered, exclusion_filed.
    반환: {기준일, 적용 기준, 결론, 판정: [{항목, 판정(충족·미충족·확인 필요·해당·해당 없음), 사유, 근거}], 확인 필요, 효과: [{효과, 근거}], 다음 단계, 한계, 확인 시행본}.
    신청·신고 시점에 따라 다름: 2023.1.1. 이후 적용 신청을 하거나 과세표준을 신고하는 분부터(부칙 제19191호 제5조) — 그 전 날짜는 해당 없음.
    효과: 소득구분 유지·즉시 귀속, 이후 실제 분배는 비과세, 외국 납부세액은 외국납부세액공제 대상, 특정외국법인 유보소득 배당간주(제27조) 배제. 요건 판정만 — 소득·결손금 배분과 공제 금액은 계산하지 않음. 시행령 제70조의2는 현행본으로 대조. 읽기 전용, 외부 호출 없음.
    """
    return _pte.guide(date, investor, entity_form, established_abroad, investors_directly_liable, no_tax_on_anyone, applied,
                      still_meets_requirements, tiered, exclusion_filed)


@mcp.tool(annotations=RO)
@bilingual
def acquisition_surcharge_guide(
    acquisition_date: Annotated[str | None, Field(description="취득일 YYYY-MM-DD(2020-08-12~2026-12-31). 생략하면 중과 유형과 세율 식 요지")] = None,
    case: Annotated[Literal["법인 주택", "다주택", "주택 무상취득", "대도시 법인", "본점·공장 신증설", "사치성재산", "본점·공장 신증설+대도시 법인",
                            "대도시 법인+사치성재산", "주택 중과+사치성재산"] | None, Field(description="중과 유형. 생략하면 요지")] = None,
    standard_rate: Annotated[float | None, Field(description="표준세율(%, 선택) — 예: 유상 일반 4, 원시취득 2.8, 증여 3.5. 넣으면 세율을 숫자로 계산", gt=0, le=10)] = None,
    house_count: Annotated[int | None, Field(description="다주택: 취득하는 주택을 포함한 1세대의 주택 수(조합원입주권·분양권·주택분 오피스텔 포함)", ge=1)] = None,
    adjusted_area: Annotated[bool | None, Field(description="다주택·주택 무상취득: 취득하는 주택이 조정대상지역에 있는지")] = None,
    temporary_two_home: Annotated[bool | None, Field(description="다주택: 일시적 2주택(종전 주택등을 기간 안에 처분)인지")] = None,
    official_price: Annotated[int | None, Field(description="주택 전체의 시가표준액(원) — 저가주택 예외, 무상취득 3억원 기준", ge=0)] = None,
    in_capital_area: Annotated[bool | None, Field(description="주택이 수도권에 있는지 — 저가주택 예외 금액 기준")] = None,
    donor_one_home_family: Annotated[bool | None, Field(description="주택 무상취득: 1세대 1주택자가 가진 주택을 그 배우자·직계존비속이 받는 것인지")] = None,
    corp_event: Annotated[Literal["설립", "지점 설치", "전입"] | None, Field(description="대도시 법인: 대도시에서의 설립(휴면법인 인수 포함)·지점 설치·대도시로의 전입")] = None,
    years_since_event: Annotated[float | None, Field(description="대도시 법인: 설립·설치·전입일부터 취득일까지의 햇수", ge=0)] = None,
    excluded_industry: Annotated[bool | None, Field(description="대도시 법인: 대도시 중과 제외 업종에 직접 사용할 목적인지")] = None,
    is_housing: Annotated[bool | None, Field(description="대도시 법인: 유상거래로 취득하는 주택인지")] = None,
    luxury_kind: Annotated[Literal["골프장", "고급주택", "고급오락장", "고급선박", "별장"] | None, Field(description="사치성재산의 종류(별장은 2023.3.14. 삭제)")] = None,
    city_factory: Annotated[bool | None, Field(description="대도시 법인: 대도시(산업단지·유치지역·공업지역 제외)에서 공장을 신설·증설함에 따른 취득인지 — 5년과 관계없이 대상")] = None,
) -> dict:
    """Check whether an acquisition falls under the heavier acquisition tax rates of the Local Tax Act (corporate and multi-home housing, gifted housing, corporations in the Seoul overconcentration zone, head office or factory construction, luxury property) and return the rate formula.

    취득세 중과 판정 — 법인·다주택의 주택 유상취득, 조정대상지역 주택 무상취득, 대도시 법인의 부동산 취득, 과밀억제권역 본점·공장 신증설, 사치성재산과 그 동시 적용에 사실을 대어 중과 대상인지와 세율 식을 돌려준다(지방세법 제13조·제13조의2·제13조의3·제16조).
    언제: 취득세가 표준세율인지 중과세율인지 가를 때, 주택 수·일시적 2주택·저가주택 예외를 따질 때, 대도시 법인 중과와 사치성재산이 겹칠 때의 세율 식이 필요할 때.
    입력: acquisition_date(취득일), case(중과 유형), standard_rate(표준세율 %), house_count, adjusted_area, temporary_two_home, official_price, in_capital_area, donor_one_home_family, corp_event, years_since_event, excluded_industry, is_housing, luxury_kind, city_factory.
    반환: {기준일, 적용 기준, 유형, 결론, 판정: [{항목, 판정(해당·해당 없음·확인 필요), 사유, 근거}], 확인 필요, 세율: {식, 값, 중과기준세율, 안내}, 추징, 주택 수 판단?, 계산 다음 단계, 다음 단계, 한계, 확인 시행본}. 날짜·유형을 생략하면 {유형, 요소, 중과기준세율, 주택 수 판단, 적용 기준, 안내, 한계, 확인 시행본}.
    취득일에 따라 다름: 주택 중과(제13조의2)는 2020.8.12. 시행본부터, 별장 중과는 2023.3.14. 삭제, 저가주택 예외는 시행본에 따라 1억원 이하 또는 수도권 1억원·수도권 밖 2억원 이하, 일시적 2주택 기간은 시행본에 따라 3년 또는 3년(둘 다 조정대상지역이면 2년), 주택 수에서 빼는 소형주택 특례는 2024.1.10. 이후 취득 — 갈리는 곳은 '확인 필요'로 돌려준다.
    판정하지 않는 것: 과밀억제권역·대도시·조정대상지역 해당 여부, 대도시 중과 제외 업종, 고급주택·고급오락장의 면적·가액 기준은 넣은 사실을 그대로 쓴다. 세액은 계산하지 않음(2025년 이후 개인 주택 매매는 계산 MCP calc_acquisition_house). 감면은 local_tax_relief_guide. 읽기 전용, 외부 호출 없음.
    """
    return _acq_surcharge.guide(acquisition_date, case, standard_rate, house_count, adjusted_area, temporary_two_home, official_price, in_capital_area,
                                donor_one_home_family, corp_event, years_since_event, excluded_industry, is_housing, luxury_kind, city_factory)


@mcp.tool(annotations=RO)
@bilingual
def local_tax_relief_guide(
    acquisition_date: Annotated[str | None, Field(description="주택 취득일 YYYY-MM-DD(2024-05-17~2026-12-31). 생략하면 요건·감면 한도·공통 규칙 요지")] = None,
    acquisition_price: Annotated[int | None, Field(description="주택의 취득당시가액(원) — 12억원 이하인지", gt=0)] = None,
    no_prior_home: Annotated[bool | None, Field(description="취득일 현재 본인과 배우자가 주택을 소유한 사실이 없는지(법이 정한 예외 포함)")] = None,
    paid_transfer: Annotated[bool | None, Field(description="유상거래로 취득하는지(부담부증여는 False)")] = None,
    minor: Annotated[bool | None, Field(description="취득자가 미성년자인지")] = None,
    small_home: Annotated[bool | None, Field(description="소형주택(전용 60㎡ 이하·3억원[수도권 6억원] 이하 공동주택[아파트 제외]·도시형 생활주택·다가구주택 등)인지 — 감면 한도 300만원")] = None,
    computed_tax: Annotated[int | None, Field(description="지방세법 제11조제1항제8호 세율로 산출한 취득세액(원, 선택) — 넣으면 감면액과 납부할 세액", ge=0)] = None,
    citizen: Annotated[bool | None, Field(description="본인이 대한민국 국민인지(2026년 취득분)")] = None,
    live_in: Annotated[bool | None, Field(description="본인이 거주할 목적인지(2026년 취득분)")] = None,
) -> dict:
    """Check the first-home acquisition tax relief under the Restriction of Special Local Taxation Act (article 36-3) — requirements, the relief cap, clawback events — together with the general rules on minimum payment, clawback and overlapping reliefs.

    지방세 감면 판정 — 생애최초 주택 구입 취득세 감면(지방세특례제한법 제36조의3)의 요건별 판정, 감면 한도(200만원·소형주택 300만원), 추징 사유와, 감면 전반의 공통 규칙(최소납부 제177조의2, 추징 제178조, 중복 특례 배제 제180조)을 돌려준다.
    언제: 처음 집을 사는 사람의 취득세 감면 대상 여부와 한도를 볼 때, 감면받은 뒤 추징되는 경우를 확인할 때, 면제인데 85%만 감면되는지(최소납부) 볼 때.
    입력: acquisition_date(취득일), acquisition_price, no_prior_home, paid_transfer, minor, small_home, computed_tax, citizen, live_in.
    반환: {기준일, 적용 기준, 감면, 결론, 판정: [{항목, 판정(충족·미충족·확인 필요), 사유, 근거}], 확인 필요, 감면 한도, 감면 계산: {산출세액, 감면액, 납부할 취득세, 안내}?, 최소납부, 추징, 공통 규칙: [{규칙, 내용, 근거}], 계산 다음 단계, 다음 단계, 한계, 확인 시행본}. 취득일을 생략하면 {다루는 감면, 요건, 감면, 공통 규칙, 안내, 한계, 확인 시행본}.
    취득일에 따라 다름: 2024.5.17. 시행본은 한도 200만원, 2025.1.1. 시행본부터 소형주택 300만원, 2026.6.2. 시행본은 국민 한정·거주 목적·인구감소지역 추가와 기한 2028.12.31., 추징 사유가 '3년 이내 매각·증여·다른 용도'로 바뀜(종전은 3개월 내 미거주·추가 취득, 3년 미만 거주 후 매각 등). 2025.12.31. 개정(법률 제21309호)은 2026.1.1. 시행, 감면 요건은 그 뒤 취득분부터(부칙 제5조제1항), 추징은 2026.1.1. 전에 생긴 추징사유만 종전 규정(같은 조 제2항)이라 2025년 이전 취득분도 추징사유가 생긴 날로 가름.
    다루지 않는 것: 생애최초 밖의 감면(농업·산업단지·임대주택 등)과 감면조례. 산출세액은 계산하지 않음(2025년 이후는 계산 MCP calc_acquisition_house). 읽기 전용, 외부 호출 없음.
    """
    return _local_relief.guide(acquisition_date, acquisition_price, no_prior_home, paid_transfer, minor, small_home, computed_tax, citizen, live_in)


def main():
    import argparse
    p = argparse.ArgumentParser(prog="korean-tax-mcp", description="한국 세법 근거 MCP 서버")
    p.add_argument("--http", action="store_true", help="HTTP(streamable) 모드 — 기본은 stdio")
    p.add_argument("--port", type=int, default=int(os.environ.get("PORT", 8000)))
    p.add_argument("--host", default="127.0.0.1")
    p.add_argument("--tool-profile", help="default, full 또는 쉼표로 구분한 묶음 이름")
    a = p.parse_args()
    try:
        mcp.initial_selection = startup_selection(a.tool_profile)
    except ValueError as e:
        p.error(str(e))
    if a.http:
        import uvicorn
        from .security import http_app
        try:
            app = http_app(mcp, a.host)
        except ValueError as e:
            p.error(str(e))
        uvicorn.run(app, host=a.host, port=a.port)
    else:
        mcp.run("stdio")


if __name__ == "__main__":
    main()
