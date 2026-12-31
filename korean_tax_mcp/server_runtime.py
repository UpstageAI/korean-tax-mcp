"""MCP 서버 설정, 도구 인자 검사와 한국어·영어 응답 처리."""

import contextvars
import inspect
import json
import sys
from typing import Annotated, Literal, get_origin

from mcp.types import CallToolResult, TextContent, ToolAnnotations
from pydantic import Field

from .errors import ERROR_KINDS, exception_error, localize_error_kind, strict_error_kinds
from . import __version__, _mask_oc, i18n, net, ntis
from .issue_guide import guide_unsupported
from .lawcore.calls import CallBudgetExceeded
from .lawcore.memo import request_scope
from .security import HTTP_MODE
from .tool_catalog import CatalogServer, connection_for


# 모르는 인자는 무시하지 않고 오류로 돌려준다. 기준일을 date로 넣으면 그동안 조용히 오늘 시행본이 나왔다(2026-11-08).
_ARG_HINT = {"date": "as_of", "기준일": "as_of", "base_date": "as_of", "effective_date": "as_of", "law": "law_name",
             "법령": "law_name", "법령명": "law_name", "조문": "article", "query": "keyword"}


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


def _check_error_kind(name, values, lang):
    # SDK가 돌려주는 두 표현의 최상위 오류만 검사한다. 부분 결과 안의 보조 오류는 제외한다.
    key = "error_kind" if lang == "en" else "오류 종류"
    for value in values:
        if isinstance(value, dict) and "error" in value:
            kind = value.get(key)
            if not isinstance(kind, str) or kind not in ERROR_KINDS:
                message = f"{name} 도구 오류에 올바른 {key} 칸이 필요합니다"
                if strict_error_kinds():
                    raise AssertionError(message)
                print(message, file=sys.stderr)
                return


def _returns_dict(fn):
    """글 블록이 맨 바깥 답 전체인 도구인지 본다. SDK는 목록을 항목마다 글 블록으로 나누므로, 항목이 하나면 블록 수로는 가를 수 없다."""
    declared = inspect.signature(fn).return_annotation
    return declared is dict or get_origin(declared) is dict


class TaxServer(CatalogServer):
    async def call_tool(self, name, arguments, context=None):
        tool = self._tool_manager.get_tool(name)
        if tool is not None and isinstance(arguments, dict):
            allowed = set((tool.parameters or {}).get("properties", {}))
            unknown = [k for k in arguments if k not in allowed]
            if unknown:
                from mcp.server.mcpserver.exceptions import ToolError
                tips = [f"{k} → {_ARG_HINT[k]}" for k in unknown if _ARG_HINT.get(k) in allowed]
                near = _similar_args(unknown, allowed)
                listed = allowed
                if name == "offshore_case_guide":
                    # 날짜를 쓰지 않은 기존 호출에는 1.3.3의 오류 도움말을 그대로 돌려준다.
                    # 새 날짜 인자의 유효성 검사와 오타 제안은 전체 스키마를 쓴다.
                    dates = {"accrued_on", "traded_on"}
                    if dates.isdisjoint(arguments):
                        listed = allowed - dates
                raise ToolError(f"{name}: 모르는 인자 {', '.join(unknown)} — 계산하지 않음."
                                + (f" 이 이름을 쓰세요: {'; '.join(tips)}." if tips else "")
                                + (f" 비슷한 인자: {'; '.join(near)}." if near else "")
                                + f" 쓸 수 있는 인자: {', '.join(sorted(listed))}"
                                + (" (기준일은 as_of, YYYYMMDD)" if "as_of" in allowed else ""))
        is_http = HTTP_MODE.get() or (context is not None and context.request_context.request is not None)
        transport = HTTP_MODE.set(is_http)
        try:
            with request_scope(wait=net.wait_for_response):
                result = await super().call_tool(name, arguments, context)
            if isinstance(result, CallToolResult) and not result.is_error:
                values = [result.structured_content]
                whole = tool is not None and _returns_dict(tool.fn)
                if whole:
                    result.structured_content = guide_unsupported(name, result.structured_content)
                for block in result.content:
                    if isinstance(block, TextContent) and block.text.startswith(("{", "[")):
                        try:
                            value = json.loads(block.text)
                        except ValueError:
                            continue  # 일반 텍스트에는 SDK가 붙인 JSON 서식이 없다.
                        values.append(value)
                        guided = guide_unsupported(name, value) if whole else value
                        if guided is not value or block.text.startswith(("{\n", "[\n")):
                            block.text = json.dumps(guided, ensure_ascii=False, separators=(",", ":"))
                _check_error_kind(name, values, (arguments or {}).get("lang"))
            return result
        except Exception as e:
            from mcp.server.mcpserver.exceptions import ToolError
            raise ToolError(_mask_oc(str(e))) from None
        finally:
            HTTP_MODE.reset(transport)


_OPEN_GROUP = "목록에 없는 도구는 find_tool(query=검색어)로 찾고 find_tool(group=묶음 이름)으로 연 뒤 목록을 새로 고친다. "
# HTTP 새 규약은 요청 사이에 연결이 남지 않아 묶음을 켤 수 없다.
_OPEN_GROUP_STATELESS = ("목록에 없는 도구는 find_tool(query=검색어)로 찾아 이름으로 바로 부른다. 이 연결에서는 대화 중에 묶음을 켤 수 없다. "
                         "처음 목록은 서버를 띄울 때 --tool-profile이나 KOREAN_TAX_MCP_TOOL_GROUPS로 정한다. ")


mcp = TaxServer(
    "korean-tax-mcp", title="Korea Tax Law (한국 세법 근거)", version=__version__,
    description="Korean tax law evidence for AI agents: NTS rulings, court and tax tribunal decisions, basic rules, "
                "point-in-time statutes, tax treaties (96 countries), treaty withholding rates, residency, transfer pricing.",
    instructions=_OPEN_GROUP +
                 "조문 번호를 모르면 find_article로 찾고, law_article(as_of=기준일)로 그때의 조문을 읽는다. 긴 조문은 keyword나 paragraph로 좁힌다. "
                 "위임 하위법령은 with_delegation으로, 사건일에 적용되는 부칙은 article_addenda로, 그 조의 해석·판례는 rulings_by_article로 확인한다. "
                 "해석·판례를 넓게 찾을 때는 search_tax_rulings로 찾고 get_tax_ruling으로 본문을 읽는다. 통칙은 basic_rules로 찾는다. "
                 "결과에 나온 문서번호만 인용하고, 회신·선고 당시의 법을 적용 연도의 조문과 대조한다. "
                 "귀속·공급·성립 시기를 정하기 전에 timing_rules를 먼저 본다. 특정 사업연도 쟁점은 research_issue, 승패 사례 비교는 compare_outcomes, "
                 "초안 인용 검수는 verify_citations, 국제거래는 tax_treaty와 search_nts_publications를 쓴다. "
                 "세무 질문은 거래에 맞는 요건 안내 도구(_guide)에서 시작한다. 외국에 지급하는 사용료는 royalty_withholding_guide, 이자는 interest_withholding_guide를 쓴다. "
                 "사용자 자료로 요건·소득 구분·세율을 확인하고 금액은 korean-tax-calc-mcp로 계산한다. 직접 계산이나 기억과 값이 다르면 "
                 "law_article로 근거 조문을 열어 요건을 하나씩 대조한다. 계산 도구와 다른 값을 쓸 때는 그 근거 조문을 밝히고, 근거가 없으면 도구 값을 쓴다. "
                 "메모·보고서·의견서·Word 파일은 요건 안내 도구(_guide) → 계산(korean-tax-calc-mcp) → tax_memo_guide → build_tax_memo 순서로 만든다. "
                 "tax_memo_guide의 구조에 확인한 사실·근거·금액을 채운다. Excel을 함께 내면 메모보다 먼저 준비한다. "
                 "계산 근거 통합 문서는 직접 짜고(구성 자유, 읽는 사람의 질문 단위로 필요한 줄만), 계산 도구에서 받은 금액을 넣는다. "
                 "저장한 뒤 계산 서버의 verify_workbook으로 금액 칸을 대조한 결과를 메모 구조(workings_check)에 적는다. 법정서식(별지 서식) 엑셀이 필요하면 export_workbook. "
                 "docx를 직접 만들거나 일반 문서 도구로 대체하지 않는다. build_tax_memo가 완성한 .docx의 경로를 돌려준다. 경고가 있으면 고쳐 다시 만든다. "
                 "Answer in the language the user asked in, keeping key Korean terms in parentheses. Use official English texts where available. "
                 "Without Solar, the host handles translation. In host_ai mode, translate Korean titles, summaries, issues, answers and excerpts when presenting them. Preserve document numbers, "
                 "article numbers and URLs. Quote the Korean original beside any passage you rely on. Use only the source and the facts supplied. "
                 "For machine translations, originals of translated fields are in *_ko. Full source texts retain their original language.")


def _guide_stateless_discover(server):
    """새 규약의 server/discover 답에서, 연결이 남지 않는 HTTP일 때만 묶음 안내 문장을 바꾼다."""
    entry = server.get_request_handler("server/discover")

    async def discover(ctx, params):
        result = await entry.handler(ctx, params)
        if connection_for(ctx) is None and result.instructions:
            text = result.instructions.replace(_OPEN_GROUP, _OPEN_GROUP_STATELESS, 1)
            return result.model_copy(update={"instructions": text})
        return result

    server.add_request_handler("server/discover", entry.params_type, discover)


_guide_stateless_discover(mcp._lowlevel_server)

_call_tool_strict = mcp.call_tool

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


MEMO_NEXT = {
    "ko": "서면 결과물(.docx)이면 tax_memo_guide → build_tax_memo",
    "en": "For a .docx memo, use tax_memo_guide → build_tax_memo",
}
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
    import functools
    sig = inspect.signature(fn)
    params = list(sig.parameters.values()) + [inspect.Parameter("lang", inspect.Parameter.KEYWORD_ONLY, default="ko", annotation=LangT)]

    @functools.wraps(fn)
    def wrapper(*a, lang="ko", **k):
        if lang == "en" and "english" in sig.parameters: k["english"] = True
        tok = LANG.set(lang)
        try:
            r = fn(*a, **k)
        except CallBudgetExceeded as error:
            r = exception_error(error)
        finally:
            LANG.reset(tok)
        if fn.__name__ == "judge_options" and k.get("mode") == "evidence":
            return localize_error_kind(r, lang)  # 조문 인용을 번역하거나 바꾸지 않는다.
        # 새 원문 칸은 기존 다음 단계·언어 안내 뒤에 붙이고 번역 서비스에는 보내지 않는다.
        basis_key = "판정 근거(행위시점)"
        basis = r.pop(basis_key, None) if fn.__name__ == "offshore_case_guide" else None
        r = _memo_next(fn.__name__, r, lang)
        if lang == "en":
            r = i18n.english(r)
        if basis is not None:
            if lang == "en":
                r.update(i18n.localize({basis_key: basis}))
            else:
                r[basis_key] = basis
        return r
    wrapper.__signature__ = sig.replace(parameters=params)
    wrapper.__annotations__ = {**fn.__annotations__, "lang": LangT}
    return wrapper
