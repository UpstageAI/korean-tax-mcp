"""조문 조회·검색·시점별 조사 도구."""

import re
from typing import Annotated, Literal

from pydantic import Field

from ..errors import err as _err, input_error, lookup_error
from .. import _mask_oc, admrul, law, net, practice_law, timing_rules as _timing_rules_data
from .._law_host import law_result, law_value_error, _runtime
from ..server_runtime import ART, LAW, bilingual


def _admrul_lines(body, *, split_sentences=True):
    """행정규칙 조 본문(줄바꿈 없음)을 문장 단위로: <…개정> 이력 태그 제거 → 항 기호(①…) 앞, 호 번호(1. ) 앞, 종결어미+마침표 뒤에서 줄바꿈."""
    t = re.sub(r"<[^<>]{0,80}(?:개정|신설|삭제|제정)>", " ", body)
    t = re.sub(r"\s*([①-⑳])", r"\n\1", t)
    t = re.sub(r"(?<![\d.])\s*(\d{1,2})\.\s(?=\S)", r"\n\1. ", t)
    if split_sentences:
        t = re.sub(r"([다음함됨임])\.\s*", r"\1.\n", t)
    return t


_TIMING_TAX_EN = {"corporate": "법인", "income": "소득", "VAT": "부가", "capital_gains": "양도", "inheritance_gift": "상증",
                  "basic": "국기", "real_estate": "종부", "local": "지방"}
TimingTax = Literal["법인", "부가", "소득", "양도", "상증", "국기", "국징", "조특", "국조", "종부", "지방",
                    "corporate", "income", "VAT", "capital_gains", "inheritance_gift", "basic", "real_estate", "local"]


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
        return input_error("keyword 필요")
    if n < 1 or n > 20:
        return input_error("n은 1~20")
    try: ef = law.as_of_or_today(as_of)
    except ValueError as e: return input_error(_mask_oc(str(e)))
    if not law._kw_split(keyword):
        return input_error("keyword 필요")
    try:
        with net.budget(45):
            result = law.find_article(keyword, law_name, ef, n, include_subordinate, hybrid)
            result = law_result(result, "조회 실패" if result.get("다음 단계") == _runtime.profile.find_key_hint else "입력")
    except Exception as e:
        return _err(e)
    # 행정규칙(고시·훈령) 폴백: law_name이 주어졌고 법령에 없음 → 행정규칙 전 조문 키워드 탐색
    try:
        if law_name and result.get("error") and ("찾지 못함" in result["error"] or "일치하는 조문 없음" in result["error"]):
            adm = None
            if as_of:            # 기준일을 받았으면 그 날짜에 시행 중이던 연혁본에서 찾음
                adm, _next, _n = admrul.version_as_of(law_name, ef)
                if adm is None and _n:                    # 연혁은 있는데 그 날짜에 시행 중인 판이 없음 — 현행본으로 답하지 않는다(law_article 폴백과 같게)
                    result = law_result(result, "범위 밖")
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
    return _timing_rules_data.lookup(_TIMING_TAX_EN.get(tax, tax) if tax is not None else None, kind or None, keyword, as_of)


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
        return law_result(r, "입력")
    except ValueError as e:
        return law_value_error(e)
    except law.NoKey as e: return lookup_error(_mask_oc(str(e)))
    except Exception as e: return _err(e)


@bilingual
def article_addenda(
    law_name: Annotated[str, Field(description=LAW)],
    article: Annotated[str, Field(description="이 조를 언급한 부칙만(예 '제87조'). promulgated를 주면 생략 가능")] = "",
    promulgated: Annotated[str, Field(description="특정 개정의 공포일 YYYYMMDD — 그 부칙 전문(시행일·일반 적용례·경과조치). article_history의 공포일을 그대로")] = "",
    since: Annotated[str, Field(description="이 날짜(YYYYMMDD) 이후 공포된 부칙만")] = "",
    n: Annotated[int, Field(description="반환 부칙 수(1~20)", ge=1, le=20)] = 8,
    event_date: Annotated[str, Field(description="사건 일자 YYYYMMDD(거래·취득·양도·지급일이나 과세기간 종료일). article과 함께 주면 그날 시행본과, 이 조를 언급한 부칙을 사건 전·후 공포로 나눠 적용례·경과조치를 고름")] = "",
    line_offset: Annotated[int, Field(description="부칙의 다음 줄 오프셋으로 이어서 조회", ge=0)] = 0,
    when: Annotated[practice_law.When | None, Field(title="When", description="사건일 또는 과세기간·사업연도의 종료일을 기준으로 부칙 조회")] = None,
) -> dict:
    """Addenda (부칙): from when does an amendment apply? 개정 조문의 시행일·적용례·경과조치.
    기준일 시행본 한 건의 조문과 부칙을 함께 보려면 law_article(as_of=기준일, with_addenda=True)를 사용한다.
    언제: 연중 개정된 규정을 어느 과세기간·어느 지급/양도분부터 적용하는지 판단할 때. article_history로 바뀐 시점(공포일)을 찾고 이 도구로 그 부칙을 읽는다.
    입력: 법령명 → law_name, 조 → article(그 조를 언급한 부칙 줄), 공포일 → promulgated(그 개정 부칙 전문), 이후만 → since, 개수 → n.
    반환: {법령, 조, 부칙: [{부칙, 공포일, 이 조 관련 / 시행일·일반 적용례 | 전문}], 읽는 법, 주의, 기준일 결정?, 선택 판 부칙?, 같은 시행일 판?, 뒤 개정 적용례?, 찾아본 범위?, 뒤 개정 시행일?, 부분 결과?}.
    event_date를 주면: {사건 일자, 사건 일자 시행본, 사건 전 공포 부칙(이 조 언급), 사건 뒤 공포 부칙(이 조 언급), 이 조 본문이 바뀐 시행일, 읽는 법} — 판단은 하지 않고 부칙 원문을 고른다.
    when은 law_article과 같은 날짜 입력이다. article을 주면 선택 판·같은 시행일 판·뒤 개정의 조문별·일반 적용례와 경과조치를 함께 받는다. 뒤 개정 적용례가 없으면 찾아본 범위를 표시한다.
    읽기 전용. 법제처 공식 API — LAW_OC 필요.
    """
    try:
        if when is not None:
            decision = practice_law.resolve_when(when, event_date=event_date, promulgated=promulgated, since=since)
            with net.budget(45):
                return practice_law.dated_addenda(law_name, article, decision, promulgated, since, n, line_offset)
        if event_date:
            if not article: return input_error("event_date는 article과 함께")
            return law_result(law.addenda_for_event(law_name, article, event_date), "입력")
        if not article and not promulgated:
            return input_error("article 또는 promulgated 중 하나는 필요")
        return law_result(law.addenda(law_name, article or None, promulgated or None, since or None, n, line_offset=line_offset), "입력")
    except ValueError as e:
        return law_value_error(e)
    except law.NoKey as e: return lookup_error(_mask_oc(str(e)))
    except Exception as e: return _err(e)
