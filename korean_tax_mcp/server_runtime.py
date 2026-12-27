"""MCP 서버 설정, 도구 인자 검사와 한국어·영어 응답 처리."""

import contextvars
from typing import Annotated, Literal

from mcp.types import ToolAnnotations
from pydantic import Field

from . import __version__, _mask_oc, i18n, ntis
from .security import HTTP_MODE
from .tool_catalog import CatalogServer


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
            # issues를 생략한 기존 불복 호출은 인자 오류의 추천·목록까지 같은 문자열을 돌려준다.
            if name == "tax_appeal_path" and "issues" not in arguments:
                allowed.discard("issues")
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
WRITE_FILE = ToolAnnotations(read_only_hint=False, destructive_hint=False, idempotent_hint=True, open_world_hint=False)
LOCAL_READ = ToolAnnotations(read_only_hint=True, destructive_hint=False, idempotent_hint=True, open_world_hint=False)
MODEL_READ = ToolAnnotations(read_only_hint=True, destructive_hint=False, idempotent_hint=False, open_world_hint=True)
Tax = Literal["법인", "부가", "소득", "양도", "상증", "국기", "국징", "조특", "국조", "종부"]
Kind = Literal["해석", "판례"]
LAW = "정식 법령명(예: 법인세법, 법인세법 시행령)"
ART = "조문 번호. '제52조' 또는 '제28조의2' 형식"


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
