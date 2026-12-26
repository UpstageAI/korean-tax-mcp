"""거주자 판정과 검토 보고서 도구."""

import os
from typing import Annotated, Literal

from pydantic import Field

from .. import _mask_oc, i18n, ntis, solar
from ..residency import tool as residency_tool
from ..residency.judgment import run_check
from ..residency.models import ResidencyInput
from ..server_runtime import LANG, bilingual


_RULES_MD = os.path.join(os.path.dirname(os.path.dirname(__file__)), "data", "residency", "rules.md")
try:
    with open(_RULES_MD, encoding="utf-8") as _f:
        _RULES_TEXT = _f.read()
except Exception:
    _RULES_TEXT = "(rules.md 읽기 실패 — residency_report 정상 동작 안 됨)"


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
