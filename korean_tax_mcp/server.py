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
from typing import Annotated, Literal

from pydantic import Field

from .errors import err as _err, failure, input_error, lookup_error
from . import (
    _mask_oc,
    admrul,
    claims as claims,
    law,
    net,
    ntis,
    practice_law,
    reading,
    solar as solar,
    timeline,
    timing_rules as _timing_rules_data,
)
from ._law_host import law_result, law_value_error, tier_error_kind
from .option_check import OptionReference as OptionReference, _split_options as _split_options
from .server_runtime import (
    ART,
    Kind as Kind,
    LANG,
    LangT as LangT,
    LAW,
    LOCAL_READ,
    MEMO_NEXT as MEMO_NEXT,
    MODEL_READ,
    NEXT_KEY as NEXT_KEY,
    RO,
    TAXES as TAXES,
    Tax,
    WRITE_FILE,
    _call_tool_strict as _call_tool_strict,
    _memo_next as _memo_next,
    _similar_args as _similar_args,
    bilingual,
    mcp,
)
from .core.law_article import formula_body as _formula_body, show_formula_sources as _show_formula_sources
from .settings import get_setting
from .tool_catalog import startup_selection
from .tools import (
    rulings,
    procedure,
    statutes,
    verification,
    documents,
    international,
    income,
    transfer_pricing,
    business,
    property,
    residency,
    local_tax,
)
from .tools.income import InterestType as InterestType
from .tools.statutes import TimingTax as TimingTax, _admrul_lines


# 조문 조회와 시점별 조사에서 호출 시점의 본문 길이·시간 제한을 함께 쓴다.
RESP_MAX_CHARS = int(get_setting("KOREAN_TAX_MCP_RESP_MAX_CHARS"))


def _truncate_text(text, limit=None):
    """일정 길이 초과 응답을 잘라내고 '생략됨, 링크 참조' 표시. 한도는 '확인 범위'·'빠진 호'가 보는 값과 같게 부를 때 읽는다."""
    limit = RESP_MAX_CHARS if limit is None else limit
    if len(text) <= limit:
        return text
    return text[:limit] + "\n[이하 생략됨 — 전체 본문은 링크 참조]"


# as_of를 주지 않았을 때 다시 조회할 날짜를 고르는 법 — 말일을 기본으로 권하지 않는다(사건일이 기준인 일이 많다)
_AS_OF_PICK = "양도일·증여일·상속개시일·지급일·공급시기처럼 사건일이 기준이면 그 날짜, 소득세·법인세·부가가치세처럼 과세기간 단위면 과세기간 종료일"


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
    when: Annotated[practice_law.When | None, Field(title="When", description="사건일·과세기간 종료일·사업연도로 시행본, 인용 줄과 뒤 개정 부칙 조회")] = None,
) -> dict:
    """Get statute text as in force on a date, with optional Act → Decree → Rule chain. 조문 원문(기준일 시행본)과 3단 위임.

    as_of에는 그 일이 있은 날을 넣는다 — 양도일·증여일·상속개시일·지급일·공급시기처럼 사건일이 기준이면 그 날짜, 소득세·법인세·부가가치세처럼 과세기간 단위면 과세기간(사업연도) 종료일(생략하면 오늘 시행본).
    언제: 세액·요건 판단처럼 사실 발생 시점의 법령이 필요할 때. 해석·판례는 회신 당시 법 기준이므로 이 도구로 적용 연도 조문과 대조.
    별표: article='별표 1'(가지번호는 '별표 3의2')이면 그 시행본의 별표 원문(표는 글자 그림 그대로), article='별표'면 별표 목록. 긴 별표는 keyword로 그 낱말이 든 줄과 앞뒤 줄만.
    조문 번호를 모르면 find_article로 먼저 찾는다. 긴 조문(4,000자 초과)은 keyword(키워드가 든 항만) 또는 paragraph(특정 항)로 필요한 항만 조회 — 둘 다 없으면 항 목록과 안내 반환.
    결과의 '연결'에 상위·하위 조문 위치가 있으니 그 조를 law_article로 이어서 조회.
    행정규칙(외국환거래규정·국세청 고시 등)은 법령에 없을 때 자동 폴백 — as_of를 주면 그 날짜에 시행 중이던 연혁본(법제처 등록분)과 부칙, 생략하면 현행본.
    반환: {법령, 조, 적용 시행일, 적용 기준일, 본문, 링크, 반환 범위, 확인 범위?(실제로 실은 항·호), 빠진 호?, 연결, 읽기 주의(조회 범위의 조건 발췌와 위치별 건수), 기준일 안내?, 최근 개정?, 시행 예정 개정 안내?, 다시 조회?, 기준일 결정?, 선택 판 부칙?, 같은 시행일 판?, 뒤 개정 적용례?, 찾아본 범위?, 뒤 개정 시행일?, 인용?} 또는 {위임체계: [{단계, 법령, 조, 적용 시행일, 본문}]} (+ 기본통칙·집행기준).
    읽기 전용. 법제처 공식 API — 환경변수 LAW_OC(무료) 필요, 없으면 발급 안내 오류.
    부칙 포함: with_addenda=True이면 본문 시행본의 공포일·공포번호와 일치하는 부칙을 함께 반환한다. 확인이 어려우면 사유와 대체 조회 방법을 안내한다. 사건일은 적용례 원문과 대조한다.
    when.date에 사건일 또는 연도를 넣는다. kind를 지정하거나 tax로 기준을 고른다. 사건일은 월·일까지 입력한다. 과세기간은 연도만 주면 그해 종료일을 쓴다(법인 결산월일은 fiscal_year_end).
    when을 주면 선택 판·같은 시행일 판·뒤 개정의 적용례와 경과조치를 찾는다. 같은 시행일에는 공포일·번호 순으로 마지막 판을 인용하고, 뒤 개정 적용례가 없으면 찾아본 범위를 표시한다.
    전체 시간 예산 약 45초 — 넘으면 받은 부분(본문 등)만 돌려주고 '부분 결과'에 빠진 항목을 적는다.
    """
    decision = None
    if when is not None:
        try:
            decision = practice_law.resolve_when(when, as_of=as_of, event_date=event_date)
        except ValueError as e:
            return input_error(_mask_oc(str(e)))
        as_of = event_date = decision["기준일"]
    with net.budget(LAW_ARTICLE_BUDGET), _show_formula_sources():
        result = _law_article(law_name, article, as_of, with_delegation, with_rules, keyword, paragraph,
                              with_addenda, event_date, practice=decision is not None)
    if decision:
        result["기준일 결정"] = decision
    if with_addenda and "부칙 적용례" not in result:
        result["부칙 적용례"] = {
            "확인 상태": "원문 확인 필요", "안내": "요청한 조문과 시행본을 함께 확인할 수 없습니다.",
            "대체 조회": "국가법령정보센터에서 법령명과 기준일로 시행본을 선택하고 해당 조문과 부칙을 확인하세요.",
        }
    return result


# law_article 전체 시간 예산(초). MCP 클라이언트의 흔한 60초 제한보다 짧게 — 넘기면 받은 부분만 돌려준다.
try: LAW_ARTICLE_BUDGET = float(get_setting("KOREAN_TAX_MCP_LAW_ARTICLE_BUDGET") or 45)
except ValueError: LAW_ARTICLE_BUDGET = 45.0


_READING_EVIDENCE_KEYS = {"원문 위치": "source_location", "확인 범위": "verification_scope"}


def _state_given_scope(result, article, given, text):
    """본문을 일부만 실었으면 '확인 범위'에 실은 항·호만 적는다.

    '제N조 본문'은 인용 줄(practice_law)이 원문을 확인했는지 가리는 값이기도 해서, 그 판정이 끝난 답에만 쓴다.
    """
    if result.get("확인 범위") != f"{article} 본문":
        return
    parts = [given] if given else []
    if len(text) > RESP_MAX_CHARS:
        parts.append(f"앞 {RESP_MAX_CHARS:,}자")
    if parts:
        result["확인 범위"] = f"{article} 일부: " + " 가운데 ".join(parts)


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
    text = _formula_body(source)
    _state_given_scope(result, source.get("조"), "", text)
    if LANG.get() == "en":
        for key, english_key in _READING_EVIDENCE_KEYS.items():
            if key in result:
                result[english_key] = result.pop(key)
    if result.get("error"):
        return result
    body = source.get("본문", "")
    result["본문"] = _truncate_text(text)
    return reading.attach_reading_notes(result, body, compact=True)


def _research_readings(r):
    tiers = r.get("그 해 조문(3단)")
    if isinstance(tiers, list):
        r["그 해 조문(3단)"] = [_reading_body(row) for row in tiers]


def _with_korean_original(translation, korean):
    translation["원문(한국어)"] = _reading_body(korean, "적용 시행일")
    return translation


def _attach_related(out, fetched, partial):
    """받은 목차·연결·기본통칙과 조회 실패를 원문 결과에 붙인다."""
    for key, (result, error) in fetched.items():
        if error is not None:
            message = _err(error)["error"] if key in ("기본통칙", "집행기준") else _mask_oc(str(error))
            out[key] = {"error": message}
            if isinstance(error, net.CallBudgetExceeded):
                partial.append(f"{key} ({error})")
            elif isinstance(error, net.INTERRUPTED):
                partial.append(key)
        elif key == "기본통칙" and "통칙" in result:
            out[key] = {**result, "통칙": [{"통칙": t["통칙"], "본문": _truncate_text(t.get("본문", ""))} for t in result["통칙"]]}
        elif key == "집행기준" and "항목" in result:
            out[key] = {**result, "항목": [{"항목": item["항목"], "쪽": item["쪽"]} for item in result["항목"]]}
        elif key != "연결":
            if isinstance(result, dict) and "오류 종류" in result:
                # 보조 조회의 실패는 전체 도구의 오류가 아니다.
                result = result.copy()
                result.pop("오류 종류")
                result.pop("오류 안내", None)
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


def _law_article(law_name, article, as_of, with_delegation, with_rules, keyword, paragraph,
                 with_addenda=False, event_date="", *, practice=False):
    event = ""
    edition = None
    adm_scope = ""
    rule = {}
    given_scope = full_text = ""   # 실은 항·호와 자르기 전 본문 — 끝에서 '확인 범위'에 옮긴다
    if with_addenda and str(event_date or "").strip():
        try:
            event = law.as_of_or_today(event_date)
            if not str(as_of or "").strip():
                as_of = event
        except ValueError as e:
            return input_error(_mask_oc(str(e)))
    given = bool(str(as_of or "").strip())   # 기준일을 받았는지 — 없으면 오늘 기준이라는 안내를 붙인다
    try: ef = law.as_of_or_today(as_of)
    except ValueError as e: return input_error(_mask_oc(str(e)))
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
            return law_result(ap, "입력")
        norm, hang = law.normalize_article(article)
        if practice:
            group = practice_law.edition_group(law_name, ef)
            if group.reason:
                return {**practice_law.unresolved_group(group, law_name, norm, False), "인용": "인용 보류 — " + group.reason}
            edition = group.selected
        elif with_addenda:
            edition = law.version_row(law_name, ef)
        if LANG.get() == "en" and not with_delegation:   # 영어: 공식 영문 번역본 + 한국어 원문 시행본
            out = law_result(law.article_en(law_name, norm), "조회 실패")
            ko = law.article(law_name, norm, ef, **({"edition": edition} if edition is not None else {}))
            out = _with_korean_original(out, ko)
        elif with_delegation:
            tiers = law.tiers(law_name, norm, ef, notes=partial, edition=edition,
                              with_primary_document=with_addenda and edition is not None)
            out = {"위임체계": [_reading_body(t, "단계", "법령", "조", "적용 시행일") for t in tiers]}
            if tiers and all(t.get("error") for t in tiers):
                error = failure(tiers[0]["error"], tier_error_kind(tiers[0], partial))
                if any(key in tier for tier in tiers for key in _READING_EVIDENCE_KEYS):
                    error.update(out)
                return error
        else:
            out = law._article_body_with_scope(
                law_name, norm, hang, ef, paragraph or law.article_scope(article), keyword, requested_ho=law.requested_ho(article),
                annotate=reading.attach_reading_notes, edition=edition,
                fits=lambda row: len(_formula_body(row)) <= RESP_MAX_CHARS
            )
            out = law_result(out, "조회 실패" if "적용 시행일" in out else "입력")
            if not out.get("error") and out.get("원문 위치"):
                out["링크"] = out["원문 위치"]
            given_scope, full_text = out.pop("본문 범위", ""), _formula_body(out)
            out["본문"] = _truncate_text(full_text)
        if hang and not paragraph:
            out["요청 항"] = hang
        scope = law.article_scope(article) if not paragraph else ""
        ho = law.requested_ho(article) if scope else None
        if ho and hang:
            out["요청 위치"] = scope
            t = law.ho_text(out.get("본문", ""), hang, ho)
            if t: out["요청 호"] = t
    except ValueError as e:
        return law_value_error(e)
    except law.NoKey as e:
        return lookup_error(_mask_oc(str(e)))
    except Exception as e:
        return _err(e)
    # 법령 조회가 "찾지 못했거나 … 시행본이 없음"이면 행정규칙(고시·훈령) 폴백
    if out.get("error") and "찾지 못했거나" in out["error"]:
        try:
            adm_article = article
            options = {}
            if practice:
                parts = re.match(r"^\s*(제?\d+(?:-\d+)?조(?:의\d+)?)(.*)$", article)
                if parts:
                    adm_article, adm_scope = parts[1], parts[2].strip()
                group = practice_law.edition_group(law_name, ef, administrative=True)
                if group.reason:
                    return {**practice_law.unresolved_group(group, law_name, admrul.normalize(adm_article), True),
                            "인용": "인용 보류 — " + group.reason}
                next_ef = min((r["시행일자"] for r in group.history if (r.get("시행일자") or "") > ef), default=None)
                options = {"selected": rule, "as_of_version": (group.selected, next_ef, len(group.history))}
            adm = admrul.article(law_name, adm_article, as_of=ef if given else None, **options)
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
    provisions = {}
    if practice and (edition or out.get("구분", "").startswith("행정규칙")):
        scope = paragraph or law.article_scope(article)
        administrative = edition is None
        try:
            if administrative:
                norm = out["조"]
                lines = _admrul_lines(out.get("본문", ""), split_sentences=False)
                out["인용"], selected = practice_law.administrative_citation(
                    out, law.paragraph_in_article(hang, paragraph) or adm_scope, lines, rule)
            else:
                source = out
                if with_delegation or LANG.get() == "en":
                    source = law._article_body_with_scope(law_name, norm, hang, ef, scope, "", edition=edition)
                    if source.get("원문 위치") and not source.get("error"):
                        out["링크"] = source["원문 위치"]
                out["인용"], selected = practice_law.statute_citation(source, edition, norm, scope)
        except (OSError, RuntimeError, LookupError, ValueError) as error:
            out["인용"] = "인용 보류 — " + _mask_oc(str(error))
            partial.append("인용")
            selected = None
        provisions = practice_law.provision_jobs(law_name, norm, ef, selected, administrative, group)
        jobs.update(provisions)
    fetched = dict(zip(jobs, net.batch(lambda job: job(), jobs.values())))
    for key in provisions:
        practice_law.attach_provisions(out, key, fetched.pop(key), partial)
    if provisions:
        practice_law.attach_peers(out, group, law_name, norm, administrative, partial)
    _attach_related(out, fetched, partial)
    if partial:
        missing = ", ".join(dict.fromkeys(partial))
        if practice or any("조회 상한 도달" in note for note in partial):
            out["부분 결과"] = "확인하지 못한 항목: " + missing
        else:
            out["부분 결과"] = (f"시간 예산({LAW_ARTICLE_BUDGET:.0f}초)·연결 문제로 받지 못한 항목: {missing}. "
                              "받은 본문은 그대로 유효함 — 빠진 항목이 필요하면 잠시 후 다시 호출하거나 with_delegation·with_rules 없이 나눠 조회")
    next_steps = [
        "사건일 적용례·경과조치: article_addenda(law_name, article, event_date)",
        "해석·판례: rulings_by_article(law_name, article)",
    ]
    if not with_delegation and not law_name.endswith("시행규칙"):
        next_steps.insert(0, "위임 하위법령: law_article(with_delegation=True)")
    out["다음 단계"] = "찾는 내용이 이 조에 없으면 목차에서 조를 골라 law_article로 바로 조회\n" + " → ".join(next_steps)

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
    except net.CallBudgetExceeded as error:
        out["부분 결과"] = " ".join(filter(None, (out.get("부분 결과"), f"시행 예정 개정 조회 중단: {error}")))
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
            detail = law.edition_addenda(edition, norm, event)
            own = out.get("선택 판 부칙")
            if isinstance(own, dict) and detail.get("개정 식별 정보") == {key: own[key] for key in ("공포일", "공포번호")}:
                detail["일반 적용례"] = list(dict.fromkeys(detail["일반 적용례"] + own["일반 적용례"]))
            if note := detail.pop("부분 결과", None):
                out["부분 결과"] = " ".join(filter(None, (out.get("부분 결과"), note)))
            out["부칙 적용례"] = detail

    _state_given_scope(out, norm, given_scope, full_text)
    return out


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
        _research_readings(r)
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
    except ValueError as e: return law_value_error(e)
    except Exception as e: return _err(e)


def _register(fn, annotations=RO):
    mcp.add_tool(fn, annotations=annotations)
    return fn


# list_tools의 공개 순서. 직접 호출하는 클라이언트도 같은 함수를 server에서 찾는다.
search_tax_rulings = _register(rulings.search_tax_rulings)
search_rulings_by_issue = _register(rulings.search_rulings_by_issue)
search_tribunal_decisions = _register(rulings.search_tribunal_decisions)
get_tribunal_decision = _register(rulings.get_tribunal_decision)
tax_appeal_path = _register(procedure.tax_appeal_path)
get_tax_ruling = _register(rulings.get_tax_ruling)
rulings_by_article = _register(rulings.rulings_by_article)
basic_rules = _register(rulings.basic_rules)
execution_standards = _register(rulings.execution_standards)
casebook_search = _register(rulings.casebook_search, LOCAL_READ)
mcp.add_tool(law_article, annotations=RO)
find_article = _register(statutes.find_article)
compare_outcomes = _register(rulings.compare_outcomes)
compare_with_case = _register(rulings.compare_with_case, MODEL_READ)
mcp.add_tool(research_issue, annotations=RO)
verify_citations = _register(verification.verify_citations)
tax_memo_guide = _register(documents.tax_memo_guide)
build_tax_memo = _register(documents.build_tax_memo, WRITE_FILE)
tax_treaty = _register(international.tax_treaty)
search_nts_publications = _register(documents.search_nts_publications)
search_local_documents = _register(documents.search_local_documents, LOCAL_READ)
timing_rules = _register(statutes.timing_rules)
interest_income_guide = _register(income.interest_income_guide)
transfer_pricing_guide = _register(transfer_pricing.transfer_pricing_guide)
sme_tax_incentives_guide = _register(business.sme_tax_incentives_guide)
vat_exempt_zero_rate_guide = _register(business.vat_exempt_zero_rate_guide)
pension_income_guide = _register(income.pension_income_guide)
rnd_credit_requirements_guide = _register(business.rnd_credit_requirements_guide)
family_business_succession_guide = _register(property.family_business_succession_guide)
business_income_guide = _register(income.business_income_guide)
employment_credit_requirements_guide = _register(business.employment_credit_requirements_guide)
one_house_exemption_guide = _register(property.one_house_exemption_guide)
wage_income_guide = _register(income.wage_income_guide)
tax_crime_guide = _register(procedure.tax_crime_guide)
retirement_income_guide = _register(income.retirement_income_guide)
tax_crime_procedure_guide = _register(procedure.tax_crime_procedure_guide)
tax_audit_procedure_check = _register(procedure.tax_audit_procedure_check)
nominee_trust_guide = _register(property.nominee_trust_guide)
other_income_guide = _register(income.other_income_guide)
sponsorship_payment_guide = _register(income.sponsorship_payment_guide)
transfer_pricing_report = _register(transfer_pricing.transfer_pricing_report)
transfer_pricing_far = _register(transfer_pricing.transfer_pricing_far)
transfer_pricing_cases = _register(transfer_pricing.transfer_pricing_cases)
tp_comparability_review = _register(transfer_pricing.tp_comparability_review, MODEL_READ)
oecd_tp_guidelines = _register(transfer_pricing.oecd_tp_guidelines)
treaty_withholding_rates = _register(international.treaty_withholding_rates)
search_forms = _register(documents.search_forms)
article_history = _register(statutes.article_history)
article_addenda = _register(statutes.article_addenda)
verify_statement = _register(verification.verify_statement)
judge_options = _register(verification.judge_options)
residency_check = _register(residency.residency_check)
residency_report = _register(residency.residency_report)
permanent_establishment_guide = _register(international.permanent_establishment_guide)
royalty_withholding_guide = _register(international.royalty_withholding_guide)
interest_withholding_guide = _register(international.interest_withholding_guide)
dividend_income_guide = _register(income.dividend_income_guide)
correction_claim_deadline = _register(procedure.correction_claim_deadline)
corporate_residence_guide = _register(international.corporate_residence_guide)
domestic_source_income_guide = _register(international.domestic_source_income_guide)
substance_attribution_guide = _register(international.substance_attribution_guide)
cfc_requirements_guide = _register(international.cfc_requirements_guide)
exit_tax_requirements_guide = _register(international.exit_tax_requirements_guide)
foreign_gift_requirements_guide = _register(international.foreign_gift_requirements_guide)
foreign_asset_transfer_guide = _register(international.foreign_asset_transfer_guide)
foreign_resident_scope_guide = _register(international.foreign_resident_scope_guide)
offshore_case_guide = _register(international.offshore_case_guide)
treaty_benefit_guide = _register(international.treaty_benefit_guide)
global_minimum_tax_scope = _register(international.global_minimum_tax_scope)
related_party_interest_guide = _register(international.related_party_interest_guide)
tp_adjustment_followup_guide = _register(international.tp_adjustment_followup_guide, LOCAL_READ)
tp_special_transactions_guide = _register(international.tp_special_transactions_guide, LOCAL_READ)
foreign_pass_through_entity_guide = _register(international.foreign_pass_through_entity_guide)
local_business_tax_guide = _register(local_tax.local_business_tax_guide, LOCAL_READ)
majority_shareholder_acquisition_guide = _register(local_tax.majority_shareholder_acquisition_guide)
acquisition_surcharge_guide = _register(local_tax.acquisition_surcharge_guide)
local_tax_relief_guide = _register(local_tax.local_tax_relief_guide)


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
