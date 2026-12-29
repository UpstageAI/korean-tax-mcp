"""지방세 이의신청·심판례·취득세 중과·감면 도구."""

from typing import Annotated, Literal

from pydantic import BaseModel, ConfigDict, Field

from .. import acquisition_surcharge as _acq_surcharge, local_tax_relief as _local_relief
from .. import i18n, local_business_tax as _business
from .. import majority_shareholder as _majority
from ..server_runtime import LANG, LangT, _memo_next, bilingual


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


@bilingual
def majority_shareholder_acquisition_guide(
    acquired_on: Annotated[str, Field(description="과점주주가 되거나 지분이 늘어난 취득일 YYYY-MM-DD(2016~2027년)")],
    listed: Annotated[bool | None, Field(description="취득일에 대통령령으로 정한 증권시장에 상장한 법인인지")] = None,
    ratio_after: Annotated[float | None, Field(ge=0, le=1, description="취득 뒤 본인과 특수관계인의 합산 비율(0~1). 의결권 없는 주식 제외")] = None,
    ratio_before_max: Annotated[float | None, Field(ge=0, le=1, description="취득 전 보유했던 최고비율(0~1)")] = None,
    prior_majority: Annotated[bool | None, Field(description="이번 취득 전에 과점주주였던 적이 있는지")] = None,
    related_parties: Annotated[list[_majority.Relation] | None,
                               Field(description="합산한 사람별로 취득일 당시 시행령상 확인한 관계. 본인만이면 빈 목록, 모르면 생략")] = None,
    exercises_rights: Annotated[bool | None, Field(description="합산한 주식 또는 출자에 관한 권리를 실질적으로 행사하는지")] = None,
    at_incorporation: Annotated[bool | None, Field(description="법인설립 시 발행 주식·지분을 취득하여 과점주주가 되었는지")] = None,
    voting_excluded_shares: Annotated[bool | None, Field(description="의결권 없는 주식이 있는지")] = None,
    status_before: Annotated[_majority.BeforeStatus | None,
                             Field(description="취득 직전 지위. 계속 보유와 과점주주 재진입을 구별. "
                                               "2023-03-14 이후 ‘과점주주’는 지방세법 시행령 제10조의2 기준")] = None,
    ratio_at_prior_entry: Annotated[float | None, Field(ge=0, le=1, description="재진입인 경우 종전에 과점주주가 된 당시 비율(0~1)")] = None,
) -> dict:
    """Check the acquisition-date requirements for a majority shareholder's deemed acquisition under the Local Tax Act.

    언제: 주식·지분 취득으로 과점주주가 되거나 지분이 늘어난 때의 요건, 설립 시 제외 및 계산에 필요한 사실을 확인할 때.
    입력: acquired_on(취득일)과 확인한 사실. 비율은 0~1, 모르는 사실은 생략한다.
    반환: {기준일, 요건별 판정, '판정 근거(행위시점)', 계산 MCP 입력, 채울 인자, 계산 다음 단계?, 주의·한계}.
    취득일 당시 조문 위치·발췌와 적용 시행본 또는 대조 범위를 제시한다. 감면·중과와 금액은 별도로 확인한다.
    """
    result = _majority.guide(acquired_on, listed=listed, ratio_after=ratio_after, ratio_before_max=ratio_before_max,
                             prior_majority=prior_majority, related_parties=related_parties, exercises_rights=exercises_rights,
                             at_incorporation=at_incorporation, voting_excluded_shares=voting_excluded_shares,
                             status_before=status_before, ratio_at_prior_entry=ratio_at_prior_entry)
    if LANG.get() == "en" and "판정 근거(행위시점)" in result:
        result["acquisition_basis_at_event"] = result.pop("판정 근거(행위시점)")
    return result


class BusinessSite(BaseModel):
    model_config = ConfigDict(extra="forbid", allow_inf_nan=False)

    name: Annotated[str, Field(min_length=1, description="사업장이 있는 시·군·구 이름")]
    employees: Annotated[float | None, Field(ge=0, description="사업장의 종업원 수")] = None
    floor_area: Annotated[float | None, Field(ge=0, description="사업장의 연면적(㎡)")] = None


def local_business_tax_guide(
    kind: Annotated[_business.Kind, Field(description="확인할 주민세 유형 또는 법인지방소득세 안분")],
    base_date: Annotated[str | None, Field(description="사업소분 기준일 YYYY-MM-DD. 생략하면 올해 7월 1일")] = None,
    pay_month: Annotated[str | None, Field(description="종업원분 급여 지급 달 YYYY-MM")] = None,
    fiscal_start: Annotated[str | None, Field(description="법인지방소득세 사업연도 개시일 YYYY-MM-DD")] = None,
    owner: Annotated[_business.Owner | None, Field(description="사업소를 둔 사업주가 개인인지 법인인지. 법인지방소득세 안분에서는 내국법인으로 확인한 경우에 법인을 입력")] = None,
    has_business_place: Annotated[bool | None, Field(description="해당 지방자치단체에 인적·물적 설비를 갖추고 계속 사업하거나 사무를 보는 장소를 두었는지")] = None,
    employee_types: Annotated[list[_business.EmployeeType] | None, Field(description="확인할 종사자·급여 유형. 육아휴직 기간 급여와 6개월 이상 계속 육아휴직 뒤 복귀 후 1년 급여를 구분한다. 육아휴직 급여와 비과세 급여만 입력하면 세부 요건은 확인 필요")] = None,
    sme: Annotated[bool | None, Field(description="중소기업기본법 제2조 요건을 별도로 확인한 결과")] = None,
    employees: Annotated[int | None, Field(ge=0, description="해당 월 사업소의 월 통상인원")] = None,
    prior_avg_employees: Annotated[float | None, Field(ge=0, allow_inf_nan=False, description="해당 판 제84조의5에 따른 직전 평균 종업원 수")] = None,
    avg_monthly_payroll: Annotated[int | None, Field(ge=0, description="영 제85조의2에 따라 산정한 해당 사업소의 급여총액 월평균(원)")] = None,
    sites: Annotated[list[BusinessSite] | None, Field(description="사업장이 있는 시·군·구 이름과 종업원 수, 연면적(㎡). 같은 이름은 한 번만 입력하고 모르는 수치는 생략")] = None,
    pay_date: Annotated[str | None, Field(description="지급 달 도중 개정이 있으면 실제 급여 지급일 YYYY-MM-DD")] = None,
    suspended_year: Annotated[bool | None, Field(description="해당 연도 7월 1일 현재 1년 이상 휴업을 계속하고 있는지")] = None,
    individual_scale_met: Annotated[bool | None, Field(description="개인 사업주의 당시 시행령상 규모 요건을 확인한 결과")] = None,
    registered_owner: Annotated[bool | None, Field(description="2019년 전 재산분 과세대장에 등재된 사업주인지")] = None,
    pays_wages: Annotated[bool | None, Field(description="사업주가 해당 사업소 종업원에게 급여를 지급했는지")] = None,
    hired_more: Annotated[bool | None, Field(description="해당 사업소에서 종업원을 추가로 고용했는지")] = None,
    sites_confirmed: Annotated[bool | None, Field(description="내국법인의 본점·주사무소와 관할별 안분 대상 사업장을 영 제88조에 따라 별도로 확인한 결과")] = None,
    special_start_month: Annotated[str | None, Field(description="제84조의5제2항 각 호의 요건을 확인한 특례 시작 달 YYYY-MM")] = None,
    *, lang: LangT = "ko",
) -> dict:
    """Check business and employee resident tax requirements and corporate local income tax allocation against dated statutory excerpts.

    언제: 주민세 사업소분의 사업주, 종업원분의 급여 범위·면세점·중소기업 고용지원, 내국법인의 사업장별 안분 신고 요건을 확인할 때.
    입력: kind와 유형에 맞는 base_date, pay_month, fiscal_start. 확인한 사실만 입력한다.
    반환: {기준일, 요건별 판정, '판정 근거(행위시점)', 계산 MCP 입력, 채울 인자, 계산 다음 단계?, 주의·한계}.
    2016~2027년 보관 원문에서 행위시점 시행본과 발췌를 제시한다. 2021년 전에는 구 균등분·재산분의 대응 조문을 안내한다.
    """
    result = _business.guide(kind, base_date=base_date, pay_month=pay_month, fiscal_start=fiscal_start, owner=owner,
                             has_business_place=has_business_place, employee_types=employee_types, sme=sme,
                             employees=employees, prior_avg_employees=prior_avg_employees, avg_monthly_payroll=avg_monthly_payroll,
                             sites=[s.model_dump(exclude_none=True) for s in sites] if sites is not None else None,
                             pay_date=pay_date, suspended_year=suspended_year, individual_scale_met=individual_scale_met,
                             registered_owner=registered_owner, pays_wages=pays_wages, hired_more=hired_more,
                             sites_confirmed=sites_confirmed, special_start_month=special_start_month)
    result = _memo_next("local_business_tax_guide", result, lang)
    if lang != "en":
        return result
    if "error" in result:
        return i18n.english(result, translate=False)
    result["local_tax_basis_at_event"] = result.pop("판정 근거(행위시점)")
    en = i18n.english(result, translate=False)
    # 계산 enum과 사업장 이름은 영어 결과에서도 그대로 다시 입력할 수 있어야 한다.
    en["calculation_inputs"] = result["계산 MCP 입력"]
    if "next_calculation" in en:
        en["next_calculation"]["arguments"] = result["계산 MCP 입력"]
    for row, original in zip(en["requirement_findings"], result["요건별 판정"]):
        row["verdict"] = {"충족": "met", "미충족": "not met", "확인 필요": "needs confirmation"}[original["판정"]]
    return en
