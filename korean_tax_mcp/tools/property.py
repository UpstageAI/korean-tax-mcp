"""주택 양도·가업승계·명의신탁 도구."""

from typing import Annotated, Literal

from pydantic import Field

from .. import nominee_trust as _nominee_trust, one_house_exemption as _one_house
from ..server_runtime import bilingual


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
    from .. import family_business_succession as _fbs
    return _fbs.guide(inheritance_date, company_size, avg_revenue, prior_year_revenue, cross_shareholding_group, listed, years_managed, decedent_share_pct,
                      share_holding_years, ceo_ratio, ceo_years, ceo_years_in_last10, heir_succeeded_ceo, decedent_age_at_death, unavoidable_death, heir_age,
                      heir_years_in_business, heir_officer_by_deadline, heir_ceo_within_2y, spouse_qualifies, business_property_value,
                      other_property_exceeds_twice_tax, assessed_before_2023, post_events)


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
