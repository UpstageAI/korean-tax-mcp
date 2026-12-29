"""국제조세·거주자·조세조약·원천징수 도구."""

from typing import Annotated, Literal

from pydantic import Field, StrictBool

from ..errors import err as _err, exception_error
from .. import (
    cfc_requirements as _cfc_req,
    corporate_residence as _corp_res,
    domestic_source_income as _dsi,
    exit_tax_requirements as _exit_req,
    foreign_asset_transfer as _fat,
    foreign_gift_requirements as _fgift_req,
    foreign_resident_scope as _frs,
    global_minimum_tax as _gmt,
    i18n,
    law,
    tp_adjustment_followup as _followup,
    tp_special_transactions as _special,
    ntis,
    offshore_case as _offshore,
    pass_through_entity as _pte,
    permanent_establishment as _pe,
    related_party_interest as _rpi,
    substance_attribution as _substance,
    treaty_benefit as _treaty_benefit,
)
from ..server_runtime import LANG, LangT, _memo_next, bilingual


_INCOME_EN = {"dividends": "배당", "interest": "이자", "royalties": "사용료"}


_PLACE = Literal["국내", "국외", "혼재"]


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
        return exception_error(e, "입력")
    except Exception as e: return _err(e)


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
    try: return ntis.withholding_rates(country, _INCOME_EN.get(income, income) if income is not None else None)
    except Exception as e: return _err(e)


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
    from .. import royalty_withholding as _royalty
    return _royalty.guide(payment_date, recipient_country, recipient_type, licensed, allocation, patent_registered_in_korea, used_in_korea,
                          services_performed_in_korea, sale_price_contingent, attributable_to_korean_pe, application_before_payment, application_date,
                          beneficial_owner_confirmed, related_party, net_of_tax, accrued_unpaid, payer_vat_exempt_business, related_to_imported_goods,
                          amount_krw, treaty_lookup=lambda c: ntis.withholding_rates(c, "사용료"), settled_by_setoff=settled_by_setoff, services_provided_on=services_provided_on,
                          fiscal_start_month=fiscal_start_month)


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
    from .. import interest_withholding as _interest
    return _interest.guide(payment_date, recipient_country, recipient_type, payment_kind, payer_type, for_overseas_branch, attributable_to_korean_pe,
                           beneficial_owner_confirmed, application_before_payment, application_date, application_changed, related_party, net_of_tax,
                           accrued_unpaid, capitalized_to_principal, interest_waived, remitted_to_third_party, pass_through_obligation,
                           treaty_lookup=lambda c: ntis.withholding_rates(c, "이자"), english=LANG.get() == "en",
                           fiscal_start_month=fiscal_start_month)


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
    accrued_on: Annotated[str | None, Field(description="납세의무 성립일(YYYY-MM-DD). 생략하면 year의 12월 31일로 가정. 2016~2027년 밖이면 오류 대신 판정 근거에 '대조 범위'로 표시")] = None,
    traded_on: Annotated[str | None, Field(description="거래일(YYYY-MM-DD). 생략하면 year를 쓰고 2019·2020년은 개정 전후를 함께 표시. 2016~2027년 밖이면 오류 대신 판정 근거에 '대조 범위'로 표시")] = None,
) -> dict:
    """Walk an offshore tax case through four links — does the person or entity fall under Korean tax law, does the income, who is it really attributed to, and what must be reported — with the tool to call at each link, overseas reporting duties and penalties, and how likely the facts are to surface.

    역외 사안 네 고리 안내 — 한 사실관계를 사람·법인이 국내법에 닿는가, 소득이 닿는가, 귀속 바로잡기, 드러내기의 네 순서로 대어 보고, 고리마다 부를 도구·넘길 인자·확인할 사실을 돌려준다. 넷째 고리는 해외금융계좌·해외현지법인·해외부동산·해외신탁의 신고·자료 제출 의무, 미이행 과태료·처벌, 부과제척기간·가산세를 함께 준다.
    언제: 해외 계좌·법인·부동산·신탁이 얽힌 사안을 처음 받아 무엇부터 볼지 순서를 잡을 때, 미신고 해외 자산의 제재와 기간을 한 번에 볼 때.
    입력: year(2016~2027), actor(개인·법인), status(첫 고리 답), structures(명의·거래 구조), holdings(보유 해외 자산), unreported(미신고·미제출), unreported_account_amount, no_return, fraud, treaty_country, accrued_on(성립일), traded_on(거래일).
    반환: {기준 연도, 적용 기준, 대상, 고리: [{고리, 상태, 효과, 부를 도구: [{도구, 인자, 추가로 넣을 인자, 용도}], 확인할 사실}], 신고·자료 제출 판정: [{항목, 판정(의무 확인·미이행·확인 필요·해당 없음), 사유, 근거}], 신고·자료 제출(유형별 의무·근거·면제·미이행·도구·자료 경로·적용 시기), 계산 다음 단계: [{도구, 용도, 인자, 채울 인자, 안내}], 드러날 가능성: [{대상, 등급, 이유}], 드러날 가능성 안내, 다음 단계, 한계, 확인 시행본, '판정 근거(행위시점)'}. 성립일·거래일·계좌 보유 연도를 기준으로 요건과 조문 원문, 적용 부칙, 계산 MCP에 넘길 입력을 정할 문언을 돌려준다.
    연도에 따라 다름: 2020년분까지는 전부개정 전 조문(해외금융계좌 국제조세조정에 관한 법률 제34조, 해외현지법인·해외부동산 소득세법 제165조의2·법인세법 제121조의2 — 2020년분의 제출기한은 부칙 제17651호 제17조에 따라 종료일이 속하는 달의 말일부터 6개월, 해외금융계좌 과태료·소명은 구 제35조·제34조의3으로 안내, 2016~2019년분 해외현지법인·해외부동산과 그 제재 조문은 확인 필요), 2021년분부터 제53조·제58조. 해외부동산 보유현황은 2022.1.1. 시행 개정으로 더해져 2021년분(제출기한이 시행 뒤)부터 제출하고 그 과태료는 2023.1.1. 이후 위반부터, 해외신탁명세는 2025.1.1. 이후 개시 과세기간부터, 역외거래 제척기간 7년·10년은 2019년 성립분부터, 부정행위 15년은 2018년 성립분까지·가산세 60%는 2019년 거래분까지 '국제거래'에서 발생한 부정행위만(아니면 10년·40% — 두 경우를 함께 적음). 신고·제출하지 않았다고 넣어도 그 연도분의 기한(다음 연도 6월 30일)이 오늘까지 지나지 않았으면 미이행으로 단정하지 않음.
    판정은 하지 않음 — 고리별 판정은 residency_check·corporate_residence_guide·domestic_source_income_guide·substance_attribution_guide와 계산 MCP가 맡음. '드러날 가능성'은 법정 기준이 아니라 과세당국이 자료를 받는 법정 경로(정기 금융정보 교환, 외국환 신고, 명세 제출)가 있는지로 나눈 분류. 읽기 전용, 외부 호출 없음.
    """
    return _offshore.guide(year, actor, status, structures, holdings, unreported, unreported_account_amount, no_return, fraud, treaty_country,
                           accrued_on=accrued_on, traded_on=traded_on)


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


def tp_adjustment_followup_guide(
    start_date: Annotated[str, Field(description="기준일 YYYY-MM-DD. 신고일 또는 임시유보 처분 통지서 수령일·결정·경정일")],
    basis: Annotated[_followup.Basis | None, Field(description="조정의 신고 또는 결정·경정 경로")] = None,
    counterparty: Annotated[_followup.Counterparty | None, Field(description="내국법인을 기준으로 본 상대방의 구분")] = None,
    exclusion: Annotated[_followup.Exclusion | None, Field(description="확인한 임시유보 배제 사유. 미확인 시 생략")] = None,
    related_party_confirmed: Annotated[bool | None, Field(description="상대방의 국외특수관계인 해당 여부")] = None,
    income_transferred: Annotated[bool | None, Field(description="정상가격 조정에 따른 내국법인 익금산입액이 그 상대방에게 이전되었는지")] = None,
    counterparty_relation: Annotated[str | None, Field(description="출자 방향 또는 주주 관계를 뒷받침하는 사실")] = None,
    relation_confirmed: Annotated[bool | None, Field(description="관계 자료를 대조한 결과가 선택한 counterparty와 일치하는지")] = None,
    returned_in_time: Annotated[bool | None, Field(description="검토하는 금액에 반환이자를 더해 반환하고 해당 기한 안에 확인서를 제출했는지")] = None,
    map_started: Annotated[bool | None, Field(description="상호합의절차가 개시되었는지")] = None,
    map_started_in_time: Annotated[bool | None, Field(description="계산한 기한 안에 상호합의가 개시된 사실을 확인했는지")] = None,
    correlative_conditions_met: Annotated[bool | None, Field(description="체약상대국의 정상가격 조정, 상호합의 종결, 거주자의 서류 구비와 기한 내 수정신고·경정청구를 모두 확인했는지")] = None,
    adjustment: Annotated[int | None, Field(gt=0, description="계산에 넘길 익금산입액(원)")] = None,
    returned: Annotated[int | None, Field(ge=0, description="계산에 넘길 반환액(원)")] = None,
    fiscal_year_end: Annotated[str | None, Field(description="거래일이 속한 사업연도 종료일 YYYY-MM-DD")] = None,
    return_date: Annotated[str | None, Field(description="반환일 YYYY-MM-DD")] = None,
    interest_rate: Annotated[float | None, Field(allow_inf_nan=False, description="해당 시행규칙에서 확인한 반환이자율. 계산 도구 입력 단위")] = None,
    assessment_period_end: Annotated[str | None, Field(description="부과제척기간 만료일 YYYY-MM-DD")] = None,
    map_notice_date: Annotated[str | None, Field(description="상호합의 결과 통보일 YYYY-MM-DD")] = None,
    map_start_date: Annotated[str | None, Field(description="상호합의 개시일 YYYY-MM-DD")] = None,
    transfer_notice_date: Annotated[str | None, Field(description="이전소득금액통지서 수령일 YYYY-MM-DD")] = None,
    correlative_notice_date: Annotated[str | None, Field(description="대응조정을 위한 상호합의 종결 통보일 YYYY-MM-DD")] = None,
    *, lang: LangT = "ko",
) -> dict:
    """Check post-adjustment transfer pricing requirements against the Korean statute and decree in force on the event date.

    언제: 이전가격 조정 뒤 임시유보, 반환 확인, 미반환액 처분 구분, 상호합의·대응조정 신청 요건을 확인할 때.
    입력: 2016~2027년 start_date와 확인한 사실. 금액·기한 계산은 계산 MCP tp_adjustment_followup에서 한다.
    반환: {기준일, 요건별 판정, '판정 근거(행위시점)', 계산 MCP 입력, 채울 인자, 계산 다음 단계?, 주의·한계, 다음에 부를 도구}.
    읽기 전용. 보관 원문을 사용한다.
    """
    result = _followup.guide(
        start_date, basis=basis, counterparty=counterparty, exclusion=exclusion,
        related_party_confirmed=related_party_confirmed, income_transferred=income_transferred,
        counterparty_relation=counterparty_relation, relation_confirmed=relation_confirmed,
        returned_in_time=returned_in_time, map_started=map_started, map_started_in_time=map_started_in_time,
        correlative_conditions_met=correlative_conditions_met, adjustment=adjustment, returned=returned,
        fiscal_year_end=fiscal_year_end, return_date=return_date, interest_rate=interest_rate,
        assessment_period_end=assessment_period_end, map_notice_date=map_notice_date, map_start_date=map_start_date,
        transfer_notice_date=transfer_notice_date, correlative_notice_date=correlative_notice_date)
    result = _memo_next("tp_adjustment_followup_guide", result, lang)
    if lang == "ko":
        return result
    if "error" in result:
        return i18n.english(result, translate=False)
    result["transfer_pricing_basis_at_event"] = result.pop("판정 근거(행위시점)")
    en = i18n.english(result, translate=False)
    en["calculation_inputs"] = result["계산 MCP 입력"]
    if "next_calculation" in en:
        en["next_calculation"]["arguments"] = en["calculation_inputs"]
    for row, original in zip(en["requirement_findings"], result["요건별 판정"]):
        row["verdict"] = {"충족": "met", "미충족": "not met", "확인 필요": "needs confirmation"}[original["판정"]]
    return en


def tp_special_transactions_guide(
    kind: Annotated[_special.Kind, Field(description="확인할 거래 유형")],
    base_date: Annotated[str, Field(description="거래일 또는 검토할 과세연도의 기준일 YYYY-MM-DD (2016~2027년)")],
    joint_development_agreement: Annotated[StrictBool | None, Field(description=_special.LABELS["joint_development_agreement"][0])] = None,
    foreign_related_participant: Annotated[StrictBool | None, Field(description=_special.LABELS["foreign_related_participant"][0])] = None,
    contribution_differs: Annotated[StrictBool | None, Field(description=_special.LABELS["contribution_differs"][0])] = None,
    benefit_proportionate_share: Annotated[StrictBool | None, Field(description=_special.LABELS["benefit_proportionate_share"][0])] = None,
    force_majeure: Annotated[StrictBool | None, Field(description=_special.LABELS["force_majeure"][0])] = None,
    excluded_costs_removed: Annotated[StrictBool | None, Field(description=_special.LABELS["excluded_costs_removed"][0])] = None,
    costs_shared_as_agreed: Annotated[StrictBool | None, Field(description=_special.LABELS["costs_shared_as_agreed"][0])] = None,
    expected_benefit_measure: Annotated[StrictBool | None, Field(description=_special.LABELS["expected_benefit_measure"][0])] = None,
    benefit_ratio_changed: Annotated[StrictBool | None, Field(description=_special.LABELS["benefit_ratio_changed"][0])] = None,
    entry_or_withdrawal: Annotated[StrictBool | None, Field(description=_special.LABELS["entry_or_withdrawal"][0])] = None,
    consideration_differs: Annotated[StrictBool | None, Field(description=_special.LABELS["consideration_differs"][0])] = None,
    statement_filed: Annotated[StrictBool | None, Field(description=_special.LABELS["statement_filed"][0])] = None,
    unrelated_international_transaction: Annotated[StrictBool | None, Field(description=_special.LABELS["unrelated_international_transaction"][0])] = None,
    prior_contract: Annotated[StrictBool | None, Field(description=_special.LABELS["prior_contract"][0])] = None,
    terms_determined: Annotated[StrictBool | None, Field(description=_special.LABELS["terms_determined"][0])] = None,
    price_differs: Annotated[StrictBool | None, Field(description=_special.LABELS["price_differs"][0])] = None,
    same_foreign_related_party: Annotated[StrictBool | None, Field(description=_special.LABELS["same_foreign_related_party"][0])] = None,
    same_tax_year: Annotated[StrictBool | None, Field(description=_special.LABELS["same_tax_year"][0])] = None,
    prior_offset_agreement: Annotated[StrictBool | None, Field(description=_special.LABELS["prior_offset_agreement"][0])] = None,
    offset_proven: Annotated[StrictBool | None, Field(description=_special.LABELS["offset_proven"][0])] = None,
    withholding_transaction: Annotated[StrictBool | None, Field(description=_special.LABELS["withholding_transaction"][0])] = None,
    *,
    shares_determined: Annotated[StrictBool | None, Field(description="2021-01-01 전 구법 — " + _special.LABELS["shares_determined"][0])] = None,
    shares_fixed_by_agreement: Annotated[StrictBool | None, Field(description="2021-01-01부터 — " + _special.LABELS["shares_fixed_by_agreement"][0])] = None,
    lang: LangT = "ko",
) -> dict:
    """Check cost sharing, third-party transactions and offsets against Korean transfer pricing law in force on the transaction or tax-year reference date.

    언제: 정상원가분담 약정, 제3자 개입 거래 또는 상계거래의 요건과 행위일 시행본을 확인할 때.
    입력: kind, base_date와 선택한 유형에서 확인한 사실. 각 사실은 참·거짓으로 표시하고 모르면 비운다.
    반환: {기준일, 요건별 판정, '판정 근거(행위시점)', 채울 인자, 주의·한계, 다음에 부를 도구}.
    보관한 법률·시행령 원문에서 조문과 항·호를 인용한다.
    """
    result = _special.guide(
        kind, base_date, lang=lang,
        joint_development_agreement=joint_development_agreement,
        foreign_related_participant=foreign_related_participant,
        contribution_differs=contribution_differs,
        benefit_proportionate_share=benefit_proportionate_share,
        force_majeure=force_majeure,
        excluded_costs_removed=excluded_costs_removed,
        costs_shared_as_agreed=costs_shared_as_agreed,
        expected_benefit_measure=expected_benefit_measure,
        shares_determined=shares_determined,
        shares_fixed_by_agreement=shares_fixed_by_agreement,
        benefit_ratio_changed=benefit_ratio_changed,
        entry_or_withdrawal=entry_or_withdrawal,
        consideration_differs=consideration_differs,
        statement_filed=statement_filed,
        unrelated_international_transaction=unrelated_international_transaction,
        prior_contract=prior_contract,
        terms_determined=terms_determined,
        price_differs=price_differs,
        same_foreign_related_party=same_foreign_related_party,
        same_tax_year=same_tax_year,
        prior_offset_agreement=prior_offset_agreement,
        offset_proven=offset_proven,
        withholding_transaction=withholding_transaction,
    )
    if lang == "en" and "error" in result:
        return i18n.english(result, translate=False)
    return _memo_next("tp_special_transactions_guide", result, lang)
