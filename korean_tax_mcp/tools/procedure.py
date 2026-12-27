"""불복·경정청구·세무조사·조세범 절차 도구."""

from datetime import date
from typing import Annotated, Literal

from pydantic import Field

from .. import (
    appeal_evidence,
    correction_claim as _correction_claim,
    i18n,
    tax_appeal,
    tax_audit_procedure as _tax_audit_proc,
    tax_crime as _tax_crime,
    tax_crime_procedure as _tax_crime_proc,
    verified_window as _verified_window,
)
from ..server_runtime import LangT, bilingual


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
    issues: Annotated[list[appeal_evidence.AppealIssue] | None, Field(description="쟁점 이름(issue)을 입력하세요. 세목(tax)과 사실 기준일(fact_date, YYYY-MM-DD)은 선택입니다. 세목은 쟁점 이름에도 적을 수 있습니다. 법인세는 사업연도 종료일, 취득세는 취득일, 양도세는 양도일입니다.")] = None,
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
    issues를 넣으면 세목과 쟁점이 모두 맞을 때 표의 세목·쟁점, 다툴 사실, 조문이 명시한 서류와 실무 예시를 안내합니다.
    표를 고를 수 없으면 사유와 다음 조문 조회를 안내합니다. 원문 대조는 사실 기준일이 수록한 시행본의 대조 기간 안에 있는지 표시합니다. 부칙 적용례·경과조치는 article_addenda로 별도 확인하세요.
    반환: {기준일, 법령 시행본, 경로: [{경로, 상태, 근거, 기산사실일?, 마지막 날?, 다음 단계?, 필요 사실?}], 기간 계산 근거, 기간 계산 안내, 받은 날 안내?, 접수처 안내?, 그 밖의 경로?, 제출 특례?, 행정소송 안내?, 우편 제출?, 확인 기준일?, 연혁 재확인?, 다시 조회?, 제출 특례 안내?, 쟁점별 증빙 목록?}(국세).
    지방세 이의신청은 {기준일, 법령 시행본, 경로(이의신청), 상태, 접수처, 마지막 날, 기산사실일, 기한 일수, 기한 근거, 접수처 근거, 부칙 근거, 필요 사실, 기간 계산 안내, 다른 경로, 다른 경로 안내, 확인 기준일, 쟁점별 증빙 목록?}.
    """
    try:
        day = date.fromisoformat(as_of)
    except ValueError:
        day = None
    local = tax_system == "지방세"
    # 확인 기준일이 여럿이면 가장 늦은 날에서 재확인한다. 더 이른 확인 기준일을 쓰는 경로는 구간이 이어지지 않아 넓어지지 않는다.
    verified = (date.fromisoformat(tax_appeal._LOCAL_RULES["확인 기준일"]) if local
                else max(tax_appeal.CURRENT_LAW_VERIFIED_THROUGH, tax_appeal.TRIBUNAL_VERIFIED_THROUGH))
    rechecked = _verified_window.recheck(
        ("지방세기본법" if local else "국세기본법",), verified, day, None if local else "불복") if day is not None else None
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
    if issues is not None:
        result["쟁점별 증빙 목록"] = appeal_evidence.evidence_by_issue(
            issues, tax_system=tax_system, local_tax_item=local_tax_item,
            local_tax_scope=local_tax_scope, disposition=disposition,
        )
    return result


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
