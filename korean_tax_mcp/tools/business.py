"""중소기업 감면·연구개발·고용 공제·부가가치세 도구."""

from typing import Annotated, Literal

from pydantic import Field

from .. import (
    employment_requirements as _employment_requirements,
    rnd_requirements as _rnd_requirements,
    sme_incentives as _sme_incentives,
    vat_exempt_zero_rate as _vat_ezr,
)
from ..server_runtime import bilingual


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
