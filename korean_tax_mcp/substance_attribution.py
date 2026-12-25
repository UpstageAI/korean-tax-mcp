"""실질과세·명의 위장 귀속 판정 틀 — 명의와 실질이 다를 때 누구에게 귀속시키는지(국세기본법 제14조, 국제거래는 국제조세조정에 관한 법률 제3조).

대조한 조문(법제처 연혁본, 2026-12-25): 국세기본법 제14조(2016.7.1.·2026.10.2. 시행본 — 제1항·제3항 문언 같음),
국제조세조정에 관한 법률 제2조의2(2020.6.9. 시행본)·제3조(2021.1.1.·2026.1.2. 시행본), 같은 법 시행령 제3조의2(2020.2.11.·2020.8.12. 시행본)·제3조(2021.2.17.·2026.2.27. 시행본),
국세기본법 제26조의2제1항·제2항·제5항(2026.10.2. 시행본), 부가가치세법 제60조제1항제2호(2026.1.2. 시행본), 조세범 처벌법 제11조(2021.1.1. 시행본),
국제조세조정에 관한 법률 제27조제1항·제2항(2021.1.1.·2022.1.1.·2026.1.2. 시행본)·제17조(2016.1.1.·2020.6.9. 시행본).
귀속 판단의 세 가지 사정은 판결 이유에서 읽은 범위만 옮긴다(RULINGS). 이 도구는 사실 판단을 하지 않고 넣은 사실을 요건에 대어 줄 세운다.
"""
from .rows import row as _j, won as _won

YEAR_MIN, YEAR_MAX = 2016, 2026
SCENARIOS = ("차명재산", "명의위장 사업자", "기지회사", "도관회사", "우회거래")
RATIO_MAX = 0.5                 # 시행령 제3조제1항(2020년은 제3조의2제1항) — 경제적 실질에 따른 조세부담의 50% 이하
AMOUNT_MAX = 1_000_000_000      # 제2항제1호 — 우회거래 금액 10억원 이하
REDUCTION_MAX = 100_000_000     # 제2항제2호 — 조세부담 감소액 1억원 이하

VERIFIED = [
    "국세기본법 제14조 — 2016.7.1. 시행본, 2026.10.2. 시행본",
    "국제조세조정에 관한 법률 제2조의2 — 2020.6.9. 시행본(제4항·제5항 2019.12.31. 신설)",
    "국제조세조정에 관한 법률 제3조 — 2021.1.1. 시행본, 2026.1.2. 시행본",
    "국제조세조정에 관한 법률 시행령 제3조의2 — 2020.2.11.·2020.8.12. 시행본, 제3조 — 2021.2.17.·2026.2.27. 시행본(네 시행본의 50%·10억원·1억원 기준이 같음)",
    "국세기본법 제26조의2제1항·제2항·제5항 — 2026.10.2. 시행본",
    "부가가치세법 제60조제1항제2호 — 2026.1.2. 시행본",
    "조세범 처벌법 제11조 — 2021.1.1. 시행본",
    "국제조세조정에 관한 법률 제27조제1항·제2항 — 2021.1.1.·2022.1.1.·2026.1.2. 시행본, 제17조제1항·제2항 — 2016.1.1.·2020.6.9. 시행본",
]
LIMITS = [
    "명의자에게 지배·관리 능력이 있는지, 조세회피 목적인지는 사실 판단 — 이 도구는 넣은 답을 요건에 대어 볼 뿐이고, 증빙으로 뒷받침되는지는 따로 확인해야 한다",
    "우회거래 추정의 비율·금액 기준은 2020년 시행령 제3조의2(2020.2.11. 시행)와 2021년 이후 시행령 제3조(2021.2.17. 시행)로 대조했다 — 2020.1.1.~2.10. 거래에 시행령 기준이 적용되는지(부칙)는 대조하지 않았다",
    "부과제척기간·가산세·처벌 조문은 2026년 시행본(조세범 처벌법은 2021.1.1. 시행본) 기준 — 지난 연도는 계산 MCP assessment_limitation과 law_article(as_of)로 그해 기준을 본다",
    "조세조약의 수익적 소유자·혜택 제한 조항은 판정하지 않는다 — tax_treaty로 조약 문언 확인",
    "명의신탁 증여의제의 요건은 nominee_trust_guide, 조세포탈·명의대여 처벌은 tax_crime_guide가 맡는다",
]
APPLICATION = ("year는 소득·거래가 귀속되는 과세기간(사업연도)의 연도 — 국제거래의 실질과세는 2020년까지 국제조세조정에 관한 법률 제2조의2, 2021년부터 제3조(전부개정으로 조 번호 이동). "
               "우회거래 추정 규정(제4항)은 2019.12.31. 신설")
RULINGS = [
    {"문서번호": "대법원-2015-두-2451", "구분": "판례", "일자": "2016.07.14.", "id": "000000000000228806",
     "쟁점": "배당을 받은 외국법인이 실질귀속자·수익적 소유자인지(한·영 조세조약)",
     "요지": "재산의 귀속명의자는 이를 지배·관리할 능력이 없고, 그 명의자에 대한 지배권 등을 통하여 실질적으로 이를 지배·관리하는 자가 따로 있으며, 그와 같은 명의와 실질의 괴리가 조세를 회피할 목적에서 비롯된 경우에는 "
           "그 재산에 관한 소득은 실질적으로 지배·관리하는 자에게 귀속된 것으로 보아 그를 납세의무자로 삼아야 하고, 그러한 괴리가 없으면 귀속명의자에게 귀속된 것으로 봄. "
           "이 원칙은 조세조약의 해석·적용에도 이를 배제하는 특별한 규정이 없는 한 그대로 적용(대법원 2012두16466, 2010두25466 판결을 인용)",
     "읽은 범위": "판결 이유 제1항(법리 부분)"},
    {"문서번호": "서울고등법원-2015-누-2132", "구분": "판례", "일자": "2018.01.26.", "id": "000000000000357621",
     "쟁점": "조세피난처에 세운 투자지주회사가 기지회사인지, 그 소득이 지배·관리하는 개인에게 직접 귀속되는지",
     "요지": "실질과세 원칙은 조세조약 혜택을 받으려 명목회사의 법인 형식만 이용하는 국제거래뿐 아니라, 거주자·내국법인이 조세피난처에 사업활동을 수행할 능력이 없는 외형뿐인 기지회사를 두고 "
           "그 법인 형식만 이용해 실질적 지배·관리자에게 귀속될 소득을 부당하게 유보하는 국제거래에도 적용될 수 있음(대법원 2012. 1. 19. 선고 2008두8499 전원합의체 판결을 인용). "
           "현지에 물적 시설·직원이 없고 업무를 대행사가 처리하며 이사회 결의 등 의사결정 절차가 제대로 없고 자산관리를 지배주주에게 의존한 사정을 들어 기지회사로 봄",
     "읽은 범위": "판결 이유 중 '기지회사에 해당하는지' 부분(법리·인정사실) — 대법원 2018두135(심리불속행)로 이어진 것은 검색 목록의 제목으로만 확인"},
    {"문서번호": "대법원-2008-두-13293", "구분": "판례", "일자": "2012.02.09.", "id": "000000000000150382",
     "쟁점": "자회사 명의로 취득한 주식이 모회사에 귀속되는지(과점주주 간주취득세)",
     "요지": "주식의 귀속 명의자는 이를 지배·관리할 능력이 없고 그 명의자에 대한 지배권 등을 통하여 실질적으로 지배·관리하는 자가 따로 있으며, 그 괴리가 규정의 적용을 회피할 목적에서 비롯된 경우 "
           "실질적으로 지배·관리하는 자에게 귀속된 것으로 보아 그를 납세의무자로 삼아야 함",
     "읽은 범위": "요지"},
]
RULINGS_NOTE = "문서번호·요지는 국세법령정보시스템에서 읽은 범위만 옮겼다. 원문은 get_tax_ruling(id). 대법원 2008두8499 전원합의체 판결문 자체는 읽지 않았다(다른 판결의 인용으로만 확인)."


def _dec(year):
    """우회거래 추정 기준을 정한 시행령 조 — 2020년 제3조의2, 2021년부터 제3조."""
    return "시행령 제3조의2" if year <= 2020 else "시행령 제3조"


def _intl(year):
    return "국제조세조정에 관한 법률 제2조의2" if year <= 2020 else "국제조세조정에 관한 법률 제3조"


def _elements(year):
    intl, dec = _intl(year), _dec(year)
    out = {
        "귀속(제1항)": "과세 대상인 소득·수익·재산·행위·거래의 귀속이 명의일 뿐이고 사실상 귀속되는 자가 따로 있으면 사실상 귀속되는 자를 납세의무자로 함(국세기본법 제14조제1항) — "
                   f"국제거래에서는 사실상 귀속되는 자를 납세의무자로 하여 조세조약을 적용({intl}제1항)",
        "거래 내용(제2항)": f"과세표준 계산 규정은 명칭·형식과 관계없이 실질 내용에 따라 적용(국세기본법 제14조제2항, {intl}제2항)",
        "우회·다단계 거래(제3항)": "제3자를 통한 간접적인 방법이나 둘 이상의 행위·거래를 거쳐 세법의 혜택을 부당하게 받기 위한 것으로 인정되면 경제적 실질에 따라 직접 거래 또는 연속된 하나의 거래로 봄"
                         f"(국세기본법 제14조제3항) — 국제거래의 우회거래는 {intl}제3항",
        "귀속 판단의 사정(판례)": "① 귀속명의자에게 지배·관리 능력이 없고 ② 명의자에 대한 지배권 등을 통해 실질적으로 지배·관리하는 자가 따로 있으며 ③ 그 괴리가 조세회피 목적에서 비롯된 경우 — 세 가지가 모두 있어야 실질 지배·관리자에게 귀속",
    }
    if year >= 2020:
        out["우회거래 추정(제4항)"] = (f"우회거래로 우리나라에 납부할 조세부담이 경제적 실질에 따라 계산한 조세부담의 50% 이하가 되면, 납세의무자가 정당한 사업 목적 등 조세회피 의도가 없음을 입증하지 못하는 한 "
                               f"혜택을 부당하게 받기 위한 거래로 추정({intl}제4항) — 우회거래 금액 10억원 이하이고 조세부담 감소액 1억원 이하이면 추정에서 제외({_dec(year)}제1항·제2항). "
                               f"조세부담은 소득세·법인세와 조세조약 적용대상 조세만 포함({_dec(year)}제3항)")
    else:
        out["우회거래 추정(제4항)"] = "2019년까지 없음(2019.12.31. 신설) — 부당하게 혜택을 받기 위한 거래인지는 과세관청이 입증"
    return out


def _cfc(year):
    """특정외국법인 규정의 조 번호와 저세율 기준 — (근거, 기준 문구)."""
    if year <= 2020:
        return "국제조세조정에 관한 법률 제17조", "실제부담세액이 실제발생소득의 15% 이하인 국가·지역에 본점·주사무소를 두고(2016.1.1.·2020.6.9. 시행본)"
    if year == 2021:
        return "국제조세조정에 관한 법률 제27조", "실제부담세액이 실제발생소득의 15% 이하인 국가·지역에 본점·주사무소를 두고(2021.1.1. 시행본)"
    return ("국제조세조정에 관한 법률 제27조", "본점·주사무소·실질적 관리장소를 둔 국가·지역에서의 실제부담세액이 실제발생소득에 법인세 최고세율의 70%를 곱한 금액 이하이고"
            "(2022.1.1.·2026.1.2. 시행본 — 2021.12.21. 개정의 적용 시작 사업연도는 부칙으로 확인)")


def _pct(x):
    """비율 표시 — 반올림으로 경계가 뒤집혀 보이지 않게 소수 자리를 그대로 둔다(0.501 → 50.1%)."""
    return f"{x * 100:.10g}%"


def _linked(scenario, year, country, cross_border=True):
    """시나리오별로 함께 걸리는 규정과 이어 쓸 도구."""
    if scenario == "차명재산":
        return [
            {"규정": "명의신탁재산의 증여의제", "근거": "상속세 및 증여세법 제45조의2", "내용": "등기·등록·명의개서가 필요한 재산(토지·건물 제외)을 타인 명의로 두면 실제소유자가 명의자에게 증여한 것으로 봄 — 요건은 nominee_trust_guide",
             "도구": "nominee_trust_guide → 계산 MCP nominee_gift_tax"},
            {"규정": "부과제척기간 특례", "근거": "국세기본법 제26조의2제5항제1호·제7호", "내용": "부정행위로 상속세·증여세를 포탈한 경우로서 제3자 명의로 된 재산을 상속인·수증자가 취득했거나 명의신탁 증여의제에 해당하면 "
             "안 날부터 1년 이내 부과 가능(재산가액 50억원 이하 등은 제외)", "도구": "계산 MCP assessment_limitation(inheritance_gift=true)"},
        ]
    if scenario == "명의위장 사업자":
        return [
            {"규정": "타인 명의 사업자등록 가산세", "근거": "부가가치세법 제60조제1항제2호", "내용": "타인 명의로 사업자등록을 하거나 타인 명의 등록을 이용해 사업하는 것으로 확인되면 그 타인 명의 사업 개시일부터 "
             "실제 사업이 확인되는 날 직전일까지 공급가액 합계액의 2%(2026.1.2. 시행본)", "도구": "law_article(law_name='부가가치세법', article='제60조', as_of=...)"},
            {"규정": "명의대여행위 처벌", "근거": "조세범 처벌법 제11조", "내용": "조세 회피·강제집행 면탈 목적으로 타인의 성명으로 사업자등록을 하거나 타인 명의 등록을 이용해 사업한 자는 2년 이하 징역 또는 2천만원 이하 벌금, "
             "명의를 빌려준 자는 1년 이하 징역 또는 1천만원 이하 벌금", "도구": "tax_crime_guide(offense='명의대여')"},
            {"규정": "소득·부가가치세의 귀속", "근거": "국세기본법 제14조제1항", "내용": "사업에서 생긴 소득과 매출은 실제 사업자에게 귀속 — 명의자 이름으로 한 신고·납부가 실제 사업자의 것으로 정리되는지는 해석례로 확인",
             "도구": "search_tax_rulings(query='명의위장 사업자 기납부세액')"},
        ]
    if scenario == "기지회사":
        return [
            {"규정": "소득의 직접 귀속", "근거": "국세기본법 제14조제1항", "내용": "법인 형식만 이용한 외형뿐인 회사이면 그 소득을 실질적 지배·관리자(거주자·내국법인)에게 직접 귀속시켜 과세",
             "도구": "residency_check(지배·관리자가 거주자인지)"},
            {"규정": "실질적 관리장소에 따른 내국법인", "근거": "법인세법 제1조제1호" if year <= 2018 else "법인세법 제2조제1호", "내용": "법인격은 인정하되 중요한 관리·상업적 결정이 국내에서 이루어지면 그 외국 설립 법인을 내국법인으로 과세",
             "도구": f"corporate_residence_guide(year={year})"},
            {"규정": "특정외국법인 유보소득 배당간주", "근거": _cfc(year)[0], "내용": "법인격과 소득 귀속은 그대로 두되, " + _cfc(year)[1] + " 출자한 내국인과 특수관계인 외국법인이면, "
             "지분 10% 이상을 직접·간접 보유한 내국인이 배당 가능한 유보소득을 배당받은 것으로 봄", "도구": "계산 MCP cfc_deemed_dividend"},
            {"규정": "역외거래 부과제척기간", "근거": "국세기본법 제26조의2제1항·제2항", "내용": "역외거래는 7년, 무신고 10년, 부정행위로 포탈하면 15년(2026.10.2. 시행본 — 7년·10년은 2019.1.1. 이후 성립분부터라 지난 연도는 계산 도구로 확인)", "도구": "계산 MCP assessment_limitation(offshore=true)"},
        ]
    if scenario == "도관회사":
        return [
            {"규정": "조약 적용 대상의 교체", "근거": f"{_intl(year)}제1항", "내용": "명의상 수취인이 아니라 사실상 귀속되는 자를 납세의무자로 하여 조세조약을 적용 — 실질귀속자의 거주지국 조약(없으면 국내 세율)으로 원천징수",
             "도구": f"treaty_withholding_rates(country='실질귀속자 거주지국')·tax_treaty(country='{country}', keyword='수익적 소유자')"},
            {"규정": "국내원천소득 구분과 원천징수", "근거": "법인세법 제93조·제98조, 소득세법 제119조·제156조", "내용": "소득 종류별 국내 세율과 조약 제한세율 비교", "도구": "domestic_source_income_guide → 계산 MCP nonresident_withholding"},
        ]
    if not cross_border:
        return [{"규정": "국내 우회·다단계 거래", "근거": "국세기본법 제14조제3항", "내용": "국내거래에는 조세부담 비율로 추정하는 규정이 없음 — 세법의 혜택을 부당하게 받기 위한 것인지는 과세관청이 입증",
                 "도구": "search_rulings_by_issue로 같은 구조의 판례 확인"}]
    if year <= 2019:
        first = {"규정": "우회거래(추정 규정 신설 전)", "근거": f"{_intl(year)}제3항", "내용": "추정 규정(제4항)은 2019.12.31. 신설 — 이 연도에는 조약·법의 혜택을 부당하게 받기 위한 거래인지를 과세관청이 입증",
                 "도구": "search_rulings_by_issue로 같은 구조의 판례 확인"}
    else:
        first = {"규정": "우회거래 추정", "근거": f"{_intl(year)}제4항", "내용": "조세부담이 절반 이하로 줄면 납세의무자가 정당한 사업 목적을 입증해야 함",
                 "도구": "multi_step·tax_burden_ratio·transaction_amount·tax_reduction을 넣어 다시 호출"}
    return [first,
            {"규정": "국내원천소득 구분과 원천징수", "근거": "법인세법 제93조·제98조, 소득세법 제119조·제156조", "내용": "직접 거래로 다시 볼 때의 소득 종류·세율", "도구": "domestic_source_income_guide → 계산 MCP nonresident_withholding"}]


def guide(year=None, scenario=None, cross_border=None, nominee_lacks_control=None, real_controller_exists=None, avoidance_purpose=None,
          multi_step=None, tax_burden_ratio=None, transaction_amount=None, tax_reduction=None, business_purpose_proven=None, treaty_country=None):
    if year is None or scenario is None:
        return {"요소": _elements(YEAR_MAX), "시나리오": list(SCENARIOS),
                "연도별로 달라지는 것": [
                    "2019년까지: 국제거래 실질과세는 국제조세조정에 관한 법률 제2조의2 제1항~제3항뿐 — 우회거래 추정 없음",
                    "2020년: 제2조의2제4항·제5항 신설(2019.12.31.) — 우회거래로 조세부담이 현저히 줄면 부당한 혜택 목적을 추정",
                    "2020년 기준: 시행령 제3조의2(2020.2.11. 시행)가 50%·10억원·1억원 기준을 정함",
                    "2021년부터: 전부개정으로 법 제3조·시행령 제3조로 이동(기준 같음)"],
                "적용 기준": APPLICATION, "해석·판례": RULINGS, "해석·판례 안내": RULINGS_NOTE,
                "안내": "year(2016~2026)와 scenario, 사실을 넣으면 요건별 판정을 돌려줍니다.", "한계": LIMITS, "확인 시행본": VERIFIED}
    try:
        year = int(year)
    except (TypeError, ValueError):
        return {"error": "year는 2016~2026 정수"}
    if not YEAR_MIN <= year <= YEAR_MAX:
        return {"error": "year는 2016~2026"}
    if scenario not in SCENARIOS:
        return {"error": f"scenario는 {' | '.join(SCENARIOS)}"}
    if tax_burden_ratio is not None and tax_burden_ratio < 0:
        return {"error": "tax_burden_ratio는 0 이상(우회거래 조세부담 ÷ 경제적 실질에 따른 조세부담)"}
    for k, v in (("transaction_amount", transaction_amount), ("tax_reduction", tax_reduction)):
        if v is not None and v < 0:
            return {"error": f"{k}는 0 이상(원)"}
    if cross_border is False and scenario in ("기지회사", "도관회사"):
        return {"error": f"{scenario}는 외국에 둔 법인을 거치는 국제거래 구조 — cross_border=False와 함께 쓸 수 없음(국내 명의 문제는 scenario='차명재산' 또는 '명의위장 사업자')"}
    if cross_border is None:
        cross_border = scenario in ("기지회사", "도관회사", "우회거래")
    intl, dec = _intl(year), _dec(year)
    basis1 = "국세기본법 제14조제1항" + (f", {intl}제1항" if cross_border else "")
    J, check = [], []
    attribution = None

    # 1. 귀속 — 판례의 세 사정
    if scenario != "우회거래" or any(v is not None for v in (nominee_lacks_control, real_controller_exists, avoidance_purpose)):
        prongs = (
            ("명의자의 지배·관리 능력", nominee_lacks_control, "명의자에게 그 재산·사업을 지배·관리할 능력이 없다", "명의자가 스스로 지배·관리할 능력이 있다",
             "명의자에게 인적·물적 시설, 자금 조달 능력, 독립된 의사결정이 있는지(nominee_lacks_control)"),
            ("실질 지배·관리자", real_controller_exists, "명의자에 대한 지배권 등을 통해 실질적으로 지배·관리하는 자가 따로 있다", "실질적으로 지배·관리하는 자가 따로 없다",
             "자금 출처, 수익의 사용처, 계좌·인감 관리, 의사결정을 실제로 한 사람이 누구인지(real_controller_exists)"),
            ("조세회피 목적", avoidance_purpose, "명의와 실질의 괴리가 조세를 회피할 목적에서 비롯됐다", "괴리가 조세회피 목적에서 비롯된 것이 아니다",
             "그 명의·구조를 택한 사업상 이유와, 택하지 않았을 때와 견준 세 부담 차이(avoidance_purpose)"),
        )
        for name, v, yes, no, ask in prongs:
            if v is None:
                J.append(_j(name, "확인 필요", "입력 없음", basis1 + " — 판례의 판단 사정"))
                check.append(ask)
            else:
                J.append(_j(name, "충족" if v else "미충족", (yes if v else no) + "고 입력", basis1 + " — 판례의 판단 사정"))
        vals = [p[1] for p in prongs]
        if all(v is True for v in vals):
            attribution = True
            J.append(_j("귀속", "실질 지배·관리자에게 귀속", "세 사정이 모두 충족(입력 사실 기준) — 명의자가 아니라 실질적으로 지배·관리하는 자가 납세의무자", basis1))
        elif any(v is False for v in vals):
            attribution = False
            asks = {p[4] for p in prongs}
            check = [c for c in check if c not in asks]      # 하나라도 미충족이면 귀속은 정해짐 — 남은 사정은 결론을 바꾸지 못함
            J.append(_j("귀속", "명의자에게 귀속", "세 사정 가운데 충족되지 않는 것이 있음 — 명의와 실질의 괴리가 인정되지 않으면 귀속명의자에게 귀속", basis1))
        else:
            J.append(_j("귀속", "확인 필요", "세 사정이 모두 채워져야 판정", basis1))

    # 2. 우회·다단계 거래 — bypass: None(보지 않음)·"아님"·"미확정"·"추정 없음"·"번복"·"적용"
    bypass = None
    if scenario == "우회거래" or multi_step is not None or tax_burden_ratio is not None:
        basis3 = "국세기본법 제14조제3항" + (f", {intl}제3항" if cross_border else "")
        if multi_step is False:
            bypass = "아님"
            J.append(_j("우회·다단계 거래", "해당 없음", "제3자를 통하거나 둘 이상의 거래를 거친 것이 아니라고 입력", basis3))
        elif multi_step is None:
            bypass = "미확정"
            J.append(_j("우회·다단계 거래", "확인 필요", "제3자를 통한 간접 거래이거나 둘 이상의 행위·거래를 거쳤는지부터 정해야 함 — 추정은 그 뒤에 봄", basis3))
            check.append("제3자를 통한 간접 거래이거나 둘 이상의 행위·거래를 거쳤는지(multi_step)")
        else:
            J.append(_j("우회·다단계 거래", "충족", "제3자를 통하거나 둘 이상의 행위·거래를 거쳤다고 입력", basis3))
            bypass = "미확정"
            if not cross_border:
                J.append(_j("우회거래 추정", "해당 없음", "조세부담 비율로 추정하는 규정은 국제거래에만 있음 — 국내거래는 세법의 혜택을 부당하게 받기 위한 것인지를 과세관청이 입증", "국세기본법 제14조제3항"))
                check.append("중간 단계를 둔 사업상 이유와, 직접 거래했을 때와 견준 세 부담 차이")
            elif year <= 2019:
                J.append(_j("우회거래 추정", "해당 없음", "추정 규정은 2019.12.31. 신설 — 이 연도에는 과세관청이 부당한 혜택 목적을 입증", f"{intl}(제4항 신설 전)"))
                check.append("중간 단계의 실체와 사업 목적 — 부당한 혜택 목적인지는 과세관청이 입증")
            elif tax_burden_ratio is None:
                J.append(_j("우회거래 추정", "확인 필요", "우회거래 조세부담 ÷ 경제적 실질에 따른 조세부담(tax_burden_ratio)을 넣어야 판정", f"{intl}제4항, {dec}제1항"))
                check.append("우회거래로 낸 한국 조세와, 직접 거래했다면 냈을 한국 조세(소득세·법인세·조약 대상 조세만)")
            elif tax_burden_ratio > RATIO_MAX:
                bypass = "추정 없음"
                J.append(_j("우회거래 추정", "해당 없음", f"조세부담 비율 {_pct(tax_burden_ratio)} — 50% 이하가 아님", f"{intl}제4항, {dec}제1항"))
            elif transaction_amount is None or tax_reduction is None:
                J.append(_j("우회거래 추정", "확인 필요", f"조세부담 비율 {_pct(tax_burden_ratio)}로 50% 이하 — 소액 제외(거래금액 10억원 이하이고 감소액 1억원 이하)인지 금액을 넣어야 판정", f"{intl}제4항, {dec}제2항"))
                check.append("우회거래 금액(transaction_amount)과 조세부담 감소액(tax_reduction)")
            elif transaction_amount <= AMOUNT_MAX and tax_reduction <= REDUCTION_MAX:
                bypass = "추정 없음"
                J.append(_j("우회거래 추정", "해당 없음", f"거래금액 {_won(transaction_amount)}·감소액 {_won(tax_reduction)} — 10억원 이하이고 1억원 이하라 추정에서 제외", f"{intl}제4항 괄호, {dec}제2항"))
            else:
                if year == 2020:
                    check.append("거래일이 2020.2.11.(시행령 제3조의2 시행일) 전이면 그 기준이 적용되는지 부칙으로 확인")
                J.append(_j("우회거래 추정", "추정됨", f"조세부담 비율 {_pct(tax_burden_ratio)}(50% 이하), 거래금액 {_won(transaction_amount)}·감소액 {_won(tax_reduction)} — 소액 제외에 해당하지 않음", f"{intl}제4항, {dec}제1항·제2항"))
                if business_purpose_proven:
                    bypass = "번복"
                    J.append(_j("정당한 사업 목적", "추정 번복", "납세의무자가 정당한 사업 목적 등 조세회피 의도가 없음을 입증했다고 입력 — 추정이 깨지고, 부당한 혜택 목적은 과세관청이 입증", f"{intl}제4항"))
                elif business_purpose_proven is False:
                    bypass = "적용"
                    J.append(_j("정당한 사업 목적", "미입증", "정당한 사업 목적을 입증하지 못함 — 경제적 실질에 따라 직접 거래 또는 연속된 하나의 거래로 보아 적용", f"{intl}제3항·제4항"))
                else:
                    J.append(_j("정당한 사업 목적", "확인 필요", "추정 상태 — 납세의무자가 정당한 사업 목적을 입증할 수 있는지에 따라 갈림", f"{intl}제4항"))
                    check.append("중간 단계를 둔 사업상 이유를 보여 주는 자료(의사결정 기록, 중간 법인의 실체·기능·위험 부담)")

    laws = "세법·조세조약" if cross_border else "세법"
    tail = {"번복": " 우회거래 추정은 번복됨", "추정 없음": " 우회거래 추정 대상도 아님", "아님": " 우회·다단계 거래도 아님"}.get(bypass, "")
    attr_pending = attribution is None and any(x["항목"] == "귀속" for x in J)
    if attribution is True:
        concl = f"실질 지배·관리자에게 귀속(입력 사실 기준) — 명의자가 아닌 실질 귀속자 기준으로 {laws}을 적용"
        if bypass == "미확정":
            concl += ". 우회·다단계 거래 판단은 남아 있음(확인 필요)"
        elif bypass == "적용":
            concl += ". 우회거래로도 추정되고 사업 목적 미입증"
    elif bypass == "적용":
        concl = f"우회거래로 추정되고 사업 목적 미입증(입력 사실 기준) — 직접 거래한 것으로 보아 {laws}을 적용"
        if attr_pending:
            concl += ". 누구에게 귀속되는지의 판단은 남아 있음(확인 필요)"
    elif attr_pending or bypass == "미확정":
        concl = ("명의자에게 귀속(귀속 사정 기준)이나 우회·다단계 거래 판단이 남음 — " if attribution is False else "") + "확인 필요 — 아래 확인 필요 사항을 채우면 다시 판정"
    elif attribution is False:
        concl = "명의자에게 귀속(입력 사실 기준) — 명의와 실질의 괴리가 인정되지 않음." + tail if tail else "명의자에게 귀속(입력 사실 기준) — 명의와 실질의 괴리가 인정되지 않음"
    elif bypass == "번복":
        concl = "우회거래 추정 번복(입력 사실 기준) — 부당한 혜택 목적은 과세관청이 입증"
    elif bypass == "추정 없음":
        concl = "우회거래 추정 대상 아님(입력 사실 기준) — 부당한 혜택 목적은 과세관청이 입증"
    elif bypass == "아님":
        concl = "우회·다단계 거래 아님(입력 사실 기준) — 제3항을 적용할 거래가 없음"
    else:
        concl = "확인 필요 — 아래 확인 필요 사항을 채우면 다시 판정"
    country = treaty_country or "상대국"
    linked = _linked(scenario, year, country, cross_border)
    calc = [{"도구": "계산 MCP assessment_limitation", "용도": "부과제척기간(역외거래·부정행위 여부에 따라 7·10·15년)"}]
    names = {"차명재산": ("nominee_gift_tax", "명의신탁 증여의제 증여세"), "기지회사": ("cfc_deemed_dividend", "직접 귀속이 인정되지 않을 때 — 특정외국법인 유보소득 배당간주액"),
             "도관회사": ("nonresident_withholding", "실질귀속자 기준 원천징수세액"), "우회거래": ("nonresident_withholding", "직접 거래로 볼 때의 원천징수세액")}
    skip = scenario == "우회거래" and bypass == "아님"            # 다단계 거래가 아니면 직접 거래로 다시 볼 세액이 없다
    if scenario in names and not skip and (cross_border or names[scenario][0] != "nonresident_withholding"):
        use = names[scenario][1]
        if scenario == "도관회사" and attr_pending:
            use = "실질귀속자가 정해지면 — " + use
        if scenario == "차명재산":
            use = "nominee_trust_guide에서 증여의제 요건이 충족되면 — " + use       # 증여의제 요건은 귀속 판단과 따로 본다
        calc.insert(0, {"도구": f"계산 MCP {names[scenario][0]}", "용도": use})
    if linked and linked[0]["규정"] == "우회거래 추정" and bypass in ("아님", "추정 없음", "번복", "적용"):
        linked[0] = {**linked[0], "도구": "입력한 사실로 판정을 마침 — 판정 칸의 '우회·다단계 거래'·'우회거래 추정' 참고"}
    if scenario == "우회거래" and bypass == "아님":
        linked = [x for x in linked if x["규정"] != "국내원천소득 구분과 원천징수"]
    return {"기준 연도": year, "적용 기준": APPLICATION, "시나리오": scenario, "국제거래": bool(cross_border), "결론": concl, "판정": J, "확인 필요": check,
            "요소": _elements(year), "함께 걸리는 규정": linked,
            "다음 단계": [f"law_article(law_name='국세기본법', article='제14조', as_of='{year}1231')로 원문 확인"]
            + ([f"law_article(law_name='국제조세조정에 관한 법률', article='{intl.split()[-1]}', as_of='{year}1231')"] if cross_border else [])
            + ["search_rulings_by_issue로 같은 구조의 판례를 찾아 사실관계 비교"],
            "계산 다음 단계": calc, "해석·판례": RULINGS, "해석·판례 안내": RULINGS_NOTE, "한계": LIMITS, "확인 시행본": VERIFIED}
