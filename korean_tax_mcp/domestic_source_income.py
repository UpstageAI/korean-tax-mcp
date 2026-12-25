"""국내원천소득 구분 안내 — 외국법인(법인세법 제93조)·비거주자(소득세법 제119조)가 받는 소득이 어느 호의 국내원천소득인지와 과세방식.

대조한 조문(법제처 연혁본, 2026-12-25): 법인세법 제93조·소득세법 제119조의 2016·2018·2019·2020·2022·2024 연말 시행본과 2026.7.1. 시행본
(호 번호는 일곱 시행본에서 같음), 법인세법 제91조·소득세법 제121조(2026.7.1. 시행본),
법인세법 제98조제1항·소득세법 제156조제1항(2016·2018·2019 연말 시행본과 2026.7.1. 시행본 — 2018년까지 제1호~제5호, 2019년부터 제1호~제8호).
2021·2023·2025 연말 시행본은 대조하지 않았고 2017 연말 시행본은 인적용역 호(제93조제6호·제119조제6호, 원천징수 제2호)만 대조했다 — 개정이 처음 보인 시행본을 그대로 적는다.
"""
from .rows import row as _j

YEAR_MIN, YEAR_MAX = 2016, 2026
RECIPIENTS = ("외국법인", "비거주자")
# 종류: (법인세법 제93조 호, 소득세법 제119조 호, 원천 기준, 법인세법 제98조제1항 호, 소득세법 제156조제1항 호, 세율)
KINDS = {
    "이자": ("제1호", "제1호", "국가·지방자치단체·거주자·내국법인 또는 외국법인·비거주자의 국내사업장이 지급(가목), 또는 외국법인·비거주자가 지급하되 그 국내사업장의 손금·필요경비에 산입되는 것(나목). "
            "거주자·내국법인의 국외사업장이 직접 차용한 차입금의 이자는 제외", "제1호", "제1호", "지급금액의 20%(국가·지방자치단체·내국법인이 발행하는 채권의 이자는 14%)"),
    "배당": ("제2호", "제2호", "내국법인·법인으로 보는 단체, 그 밖에 국내에 소재하는 자가 지급하는 배당소득과 국제조세조정에 관한 법률에 따라 배당으로 처분된 금액", "제2호", "제2호", "지급금액의 20%"),
    "부동산소득": ("제3호", "제3호", "국내에 있는 부동산·부동산상의 권리와 국내에서 취득한 광업권 등의 양도·임대·운영으로 생기는 소득(부동산등양도소득 제외)", None, None, None),
    "선박등임대": ("제4호", "제4호", "거주자·내국법인 또는 외국법인·비거주자의 국내사업장에 선박·항공기·등록된 자동차·건설기계, 산업상·상업상·과학상의 기계·설비·장치 등을 임대", "제3호", "제3호", "지급금액의 2%"),
    "사업": ("제5호", "제5호", "경영하는 사업에서 발생하는 소득(조세조약에 따라 국내원천사업소득으로 과세할 수 있는 소득 포함)으로서 대통령령으로 정하는 소득(인적용역소득 제외)", "제3호", "제3호",
           "지급금액의 2%(조세조약에 따라 국내원천 사업소득으로 과세할 수 있는 소득은 제외)"),
    "인적용역": ("제6호", "제6호", "국내에서 대통령령으로 정하는 인적용역을 제공해 발생하는 소득(제공받는 자가 부담한 항공료 등 대통령령으로 정하는 비용은 제외)", "제4호", "제4호",
             "지급금액의 20%(국외에서 제공한 인적용역이 조세조약에 따라 국내에서 발생한 것으로 보는 소득은 3%)"),
    "근로": (None, "제7호", "국내에서 제공하는 근로와 대통령령으로 정하는 근로의 대가", None, None, None),
    "퇴직": (None, "제8호", "국내에서 제공하는 근로의 대가로 받는 퇴직소득", None, None, None),
    "연금": (None, "제8호의2", "국내에서 지급받는 연금소득(소득세법 제20조의3제1항 각 호)", None, None, None),
    "부동산등양도": ("제7호", "제9호", "국내에 있는 토지·건물·부동산에 관한 권리 등(소득세법 제94조제1항제1호·제2호·제4호가목·나목)과 비상장 부동산주식등(자산총액 중 부동산 등 50% 이상인 내국법인의 주식등)의 양도", "제5호", "제5호",
               "지급금액의 10%(취득가액·양도비용이 확인되면 지급금액의 10%와 양도차익의 20% 중 적은 금액)"),
    "사용료": ("제8호", "제10호", "저작권·특허권·상표권·디자인·노하우 등 권리·자산·정보를 국내에서 사용하거나 그 대가를 국내에서 지급하는 경우의 대가와 그 권리등의 양도소득", "제6호", "제6호", "지급금액의 20%"),
    "유가증권양도": ("제9호", "제11호", "내국법인이 발행한 주식등과 그 밖의 유가증권, 증권시장에 상장된 외국법인 발행 주식등, 외국법인의 국내사업장이 발행한 그 밖의 유가증권의 양도소득으로서 대통령령으로 정하는 소득", "제7호", "제7호",
               "지급금액의 10%(취득가액·양도비용이 확인되면 지급금액의 10%와 양도차익의 20% 중 적은 금액)"),
    "기타": ("제10호", "제12호", "앞의 호에 해당하지 않는 소득 가운데 각 목에 열거된 것 — 국내 자산·사업 관련 보험금·보상금·손해배상금, 국내에서 지급하는 위약금·배상금, 상금·현상금·포상금, 국내 매장물, "
           "면허·허가로 설정된 권리와 부동산 외 국내자산의 양도, 복권 당첨금품 등, 기타소득으로 처분된 금액, 국외특수관계인 보유 내국법인 주식의 자본거래 가치 증가분, "
           "국내 사업·인적용역·자산과 관련해 받은 경제적 이익 등", "제8호", "제8호", "지급금액의 20%(국외 등록 특허권등 침해 손해배상금 등은 15%)"),
}
PERSONAL_ONLY = ("근로", "퇴직", "연금")
CALC_KIND = {"이자": "이자", "배당": "배당", "사용료": "사용료", "인적용역": "인적용역", "기타": "기타"}
CALC_ASSET = {"부동산등양도": "부동산등", "유가증권양도": "주식"}

VERIFIED = [
    "법인세법 제93조 — 2016.1.25.·2018.11.1.·2019.1.1.·2020.1.1.·2022.2.18.·2024.1.1.·2026.7.1. 시행본",
    "소득세법 제119조 — 2016.9.1.·2018.9.21.·2019.1.1.·2020.8.28.·2022.7.1.·2024.7.1.·2026.7.1. 시행본",
    "법인세법 제91조 — 2026.7.1. 시행본, 제98조제1항 — 2016.1.25.·2018.11.1.·2019.1.1.·2026.7.1. 시행본",
    "소득세법 제121조 — 2026.7.1. 시행본, 제156조제1항 — 2016.9.1.·2018.9.21.·2019.1.1.·2026.7.1. 시행본",
]
CHANGES = [
    "2016 시행본: 인적용역은 국내에서 제공한 것만. 2017.1.1. 시행본부터 국외에서 제공한 인적용역이 조세조약에 따라 국내에서 발생한 것으로 간주되는 소득 포함, 그 소득의 원천징수는 3%(2016.12.20. 개정 — 시행 전에 국외에서 제공한 분은 종전 규정)",
    "2019 시행본까지: 사용료 호에 단서 — 사용지 기준 조세조약이면 국외에서 사용된 권리등의 대가는 국내 지급 여부와 관계없이 국내원천소득으로 보지 않고, 국외 등록 특허권등이 국내 제조·판매 등에 사용되면 국내에서 사용된 것으로 봄",
    "2020 시행본부터: 위 단서 대신 사용료 다목(사용지 기준 조세조약에서 사용료 정의에 포함되는 그 밖의 유사한 재산·권리 — 국내 미등록 특허권등의 기술이 국내에서 사실상 실시·사용되는 것)과 "
    "기타소득의 국외 등록 특허권등 침해 손해배상금 목(법인세법 제10호차목·소득세법 제12호카목) 신설",
    "2022 연말 시행본부터: 산업상·상업상·과학상 기계·설비·장치 임대소득을 조세조약이 사용료로 구분하면 사용료에 포함(2021 시행본은 대조하지 않음). 배당 호가 목으로 나뉨",
    "2024.12.31. 개정: 배당 호의 가목(파생결합사채 이익)·다목(집합투자증권 환매 이익 등)·라목(파생결합증권 이익) 삭제",
    "2026.7.1. 시행본: 외국법인의 기타소득 다목(국내 자산 수증)에 현저히 낮은 가액 양수의 대가·시가 차액 포함, 외국법인 배당에 장외파생상품 거래를 통해 지급받는 소득 포함(2025 시행본은 대조하지 않음)",
]
LIMITS = [
    "호 번호는 대조한 일곱 시행본에서 같지만, 목과 세율은 2026.7.1. 시행본 기준 — 지난 지급분은 law_article(as_of=지급일)로 그날 조문을 본다",
    "과세방식 조문(법인세법 제91조·소득세법 제121조)은 2026.7.1. 시행본만 대조했다",
    "원천징수 호·세율(법인세법 제98조제1항·소득세법 제156조제1항)은 2016·2018·2019 연말 시행본과 2026.7.1. 시행본으로 대조했다 — 2018년까지는 제1호~제5호 체계, 2019년부터 소득별 제1호~제8호(2017 시행본은 인적용역 호만 대조, 2020~2025 시행본은 대조하지 않음)",
    "'대통령령으로 정하는' 사업소득·인적용역·근로·유가증권양도소득의 범위(시행령)는 이 도구가 대조하지 않았다",
    "조세조약이 과세권을 달리 정하면 조약이 우선할 수 있다 — 소득 구분과 제한세율은 tax_treaty·treaty_withholding_rates로 확인",
    "소득의 실질 귀속자가 따로 있는지는 substance_attribution_guide로 본다",
]
APPLICATION = "year는 소득을 지급한(받은) 날이 속하는 연도 — 원천징수는 지급일에 시행 중인 조문, 신고납부는 그 과세기간(사업연도)의 조문"


def _source(kind, year, f):
    """국내원천 해당 여부 — (판정, 사유, 확인할 것)."""
    payer, perf, asset, used, paid = f["payer_in_korea"], f["performed_in_korea"], f["asset_in_korea"], f["used_in_korea"], f["paid_in_korea"]
    if kind == "이자":
        if payer:
            return "국내원천소득", "지급자가 국가·지방자치단체·거주자·내국법인·국내사업장이라고 입력(가목)", ["거주자·내국법인의 국외사업장이 직접 차용한 차입금의 이자가 아닌지(단서)"]
        if payer is False:
            return "확인 필요", "지급자가 국외의 외국법인·비거주자 — 그 지급자의 국내사업장과 실질적으로 관련해 손금·필요경비에 산입되면 국내원천(나목)", ["지급자에게 국내사업장이 있고 이자가 그 사업장의 손금·필요경비에 산입되는지"]
        return "확인 필요", "지급자가 누구인지(payer_in_korea)를 넣어야 판정", ["이자 지급자가 국가·지방자치단체·거주자·내국법인·국내사업장인지"]
    if kind in ("배당", "선박등임대"):
        who = "내국법인·법인으로 보는 단체 등 국내에 소재하는 자" if kind == "배당" else "거주자·내국법인·국내사업장(임차인)"
        if payer:
            return "국내원천소득", f"지급자가 {who}라고 입력", []
        if payer is False:
            return "해당 없음", f"지급자가 {who}가 아니라고 입력", []
        return "확인 필요", "지급자(payer_in_korea)를 넣어야 판정", [f"지급자가 {who}인지"]
    if kind in ("부동산소득", "부동산등양도"):
        if asset:
            return "국내원천소득", "자산이 국내에 있다고 입력", (["양도한 주식이 비상장 부동산주식등(자산총액 중 부동산 등 50% 이상)인지 — 상장 부동산주식등은 유가증권양도소득"] if kind == "부동산등양도" else [])
        if asset is False:
            return "해당 없음", "자산이 국내에 없다고 입력", []
        return "확인 필요", "자산 소재지(asset_in_korea)를 넣어야 판정", ["부동산·권리가 국내에 있는지"]
    if kind == "사업":
        return "확인 필요", "사업소득은 '대통령령으로 정하는 소득'만 국내원천 — 시행령 열거(국내에서 한 판매·용역 등)에 해당하는지 확인", [
            "국내에서 수행한 사업 활동이 무엇인지(재고자산 양도 장소, 용역 제공 장소 등)", "국내사업장이 있는지 — permanent_establishment_guide"]
    if kind == "인적용역":
        if perf:
            return "국내원천소득", "인적용역을 국내에서 제공했다고 입력", ["그 용역이 대통령령으로 정하는 인적용역인지", "제공받는 자가 부담한 항공료 등 비용은 소득에서 제외"]
        if perf is False:
            if year <= 2016:
                return "해당 없음", "국외에서 제공 — 2016 시행본은 국내에서 제공한 인적용역만 국내원천", []
            return "확인 필요", "국외에서 제공 — 대통령령으로 정하는 인적용역이고 조세조약이 국내에서 발생한 것으로 간주하면 국내원천(2017.1.1. 시행본부터)", [
                "적용 조세조약이 그 용역 대가를 국내에서 발생한 것으로 보는지(tax_treaty)", "2017.1.1. 전에 국외에서 제공한 용역이면 종전 규정(국내원천 아님)"]
        return "확인 필요", "용역 제공 장소(performed_in_korea)를 넣어야 판정", ["인적용역을 국내에서 제공했는지"]
    if kind in ("근로", "퇴직"):
        if perf:
            return "국내원천소득", "근로를 국내에서 제공했다고 입력", ["국내·국외 근무가 섞였으면 국내 근무분만"]
        if perf is False:
            if kind == "퇴직":
                return "해당 없음", "근로를 국외에서 제공했다고 입력 — 퇴직소득은 국내에서 제공하는 근로의 대가만", []
            return "확인 필요", "근로를 국외에서 제공 — '대통령령으로 정하는 근로'에 해당하면 국내원천", ["내국법인의 임원 등 시행령이 정한 근로인지(시행령은 이 도구가 대조하지 않음)"]
        return "확인 필요", "근로 제공 장소(performed_in_korea)를 넣어야 판정", ["근로를 국내에서 제공했는지"]
    if kind == "연금":
        if paid:
            return "국내원천소득", "연금을 국내에서 지급받는다고 입력", []
        if paid is False:
            return "해당 없음", "국내에서 지급받는 연금이 아니라고 입력", []
        return "확인 필요", "지급지(paid_in_korea)를 넣어야 판정", ["연금을 국내에서 지급받는지"]
    if kind == "사용료":
        note = ("사용지 기준 조세조약이면 국외에서 사용된 권리등의 대가는 국내 지급이어도 국내원천소득으로 보지 않음(2019 시행본까지의 단서)" if year <= 2019
                else "사용지 기준 조세조약에서는 국내 미등록 특허권등의 기술이 국내에서 사실상 실시·사용되는 경우가 다목(2020 시행본부터)")
        if used:
            return "국내원천소득", "권리등을 국내에서 사용한다고 입력", [note]
        if paid and year <= 2019:
            # 2019 시행본까지: 사용지 기준 조약이면 국외에서 사용된 대가는 국내 지급이어도 국내원천소득으로 보지 않는다는 단서가 국내법에 있었다
            return "확인 필요", "대가를 국내에서 지급하나 사용지가 국내가 아니거나 미입력 — 적용 조세조약이 사용지 기준이면 국외에서 사용된 대가는 국내원천소득이 아님(2019 시행본까지의 단서)", [
                "적용 조세조약이 사용지 기준인지(tax_treaty)", "권리등을 실제로 어디서 사용하는지(used_in_korea)"]
        if paid:
            return "국내원천소득", "권리등의 사용지는 국내가 아니거나 미입력이지만 대가를 국내에서 지급한다고 입력(국내법)", [note, "적용 조세조약이 사용지 기준인지(tax_treaty)"]
        if used is False and paid is False:
            return "해당 없음", "국내에서 사용하지도, 국내에서 지급하지도 않는다고 입력", []
        return "확인 필요", "사용지(used_in_korea)와 지급지(paid_in_korea)를 넣어야 판정", ["권리등을 국내에서 사용하는지", "대가를 국내에서 지급하는지"]
    if kind == "유가증권양도":
        if asset:
            return "확인 필요", "내국법인 발행 주식등·국내 상장 외국법인 주식등의 양도 — '대통령령으로 정하는 소득'에 해당해야 국내원천", [
                "국내사업장이 없는 양도자의 상장주식 장내 양도로 지분율 요건에 못 미치는지 등 시행령의 범위(계산 MCP nonresident_capital_gains_withholding의 max_ownership_ratio)"]
        if asset is False:
            return "해당 없음", "내국법인 발행분·국내 상장분·국내사업장 발행분이 아니라고 입력", []
        return "확인 필요", "양도한 유가증권의 발행자(asset_in_korea)를 넣어야 판정", ["내국법인이 발행했거나 국내 증권시장에 상장된 것인지"]
    return "확인 필요", "기타소득은 각 목에 열거된 것만 국내원천 — 어느 목인지 원문으로 확인", ["소득이 앞의 호(이자~유가증권양도)에 해당하지 않는지", "열거된 목 가운데 무엇인지(law_article)"]


# 2018년까지의 원천징수 호(법인세법 제98조제1항·소득세법 제156조제1항 — 2016·2018 연말 시행본에서 같음): 제1호 선박등임대·사업, 제2호 인적용역,
# 제3호 이자·배당·사용료·기타, 제4호 부동산등양도, 제5호 유가증권양도. 2019.1.1. 시행본부터 소득별 제1호~제8호.
OLD_WITHHOLDING = {"이자": "제3호", "배당": "제3호", "선박등임대": "제1호", "사업": "제1호", "인적용역": "제2호", "부동산등양도": "제4호", "사용료": "제3호", "유가증권양도": "제5호", "기타": "제3호"}


def _withholding(kind, year):
    """그 연도의 원천징수 호와 세율 — (호, 세율 문구). 원천징수 대상 호가 아니면 (None, None)."""
    if KINDS[kind][3] is None:
        return None, None
    ho = OLD_WITHHOLDING[kind] if year <= 2018 else KINDS[kind][3]
    rate = KINDS[kind][5]
    if kind == "인적용역" and year < 2017:
        rate = "지급금액의 20%"                      # 국외 제공분 3%는 2017.1.1. 시행본부터(2016.12.20. 개정)
    if kind == "기타" and year < 2020:
        rate = "지급금액의 20%"                      # 특허권등 침해 손해배상금 15%는 2020 시행본부터
    return ho, rate


def _method(kind, recipient, year, has_pe, attributable, payer_individual):
    """과세방식 한 줄 — (판정, 사유, 근거)."""
    ho, rate = _withholding(kind, year)
    if recipient == "외국법인":
        if kind == "부동산소득":
            return "신고납부", "국내원천 부동산소득이 있는 외국법인은 국내원천소득 총합계액으로 과세표준을 계산", "법인세법 제91조제1항"
        if has_pe and attributable:
            return "신고납부", "국내사업장과 실질적으로 관련되거나 그 국내사업장에 귀속되는 소득 — 국내사업장을 가진 외국법인의 과세표준에 합산", "법인세법 제91조제1항"
        if kind == "부동산등양도" and payer_individual:
            # 양수자가 개인이면 국내사업장 유무·귀속과 관계없이 원천징수의무가 없다(제98조제1항 괄호)
            std = "제91조제1항" if has_pe else "제91조제2항(국내원천 부동산소득이 있는 외국법인이면 제1항)" if has_pe is False else "제91조"
            return ("원천징수 제외", "부동산등양도소득을 지급하는 자가 거주자·비거주자(개인)이면 원천징수의무가 없음 — "
                    + ("국내사업장이 있는 외국법인이라 원천징수되지 않은 이 소득은 국내원천소득 총합계액에 들어감" if has_pe else "외국법인이 신고·납부하는 절차는 법인세법 제97조 이하를 원문으로 확인"
                       + ("" if has_pe is False else "(국내사업장 유무에 따라 과세표준 조항이 갈림)")), f"법인세법 제98조제1항 괄호, {std}")
        if has_pe is None or (has_pe and attributable is None):
            return "확인 필요", "국내사업장이 있는지, 소득이 그 사업장에 귀속되는지에 따라 신고납부와 원천징수가 갈림", "법인세법 제91조, 제98조제1항"
        if kind == "부동산등양도":
            if payer_individual is None:
                return "확인 필요", "양수자(지급자)가 개인이면 원천징수의무가 없고 법인이면 지급할 때 원천징수", f"법인세법 제98조제1항{ho}·괄호"
        if has_pe:
            return "원천징수", f"국내사업장이 있으나 그 사업장에 귀속되지 않는 소득 — 지급할 때 {rate}", f"법인세법 제98조제1항{ho}, 제91조제3항"
        return "원천징수", f"국내사업장이 없는 외국법인 — 지급할 때 {rate}", f"법인세법 제98조제1항{ho}, 제91조제2항(국내원천 부동산소득이 있는 외국법인이면 제3항)"
    if kind in ("퇴직", "부동산등양도"):
        why, basis = "국내원천 퇴직소득·부동산등양도소득이 있는 비거주자", "소득세법 제121조제2항"
        if kind == "부동산등양도":
            in_pe = has_pe and attributable
            if payer_individual or in_pe:
                why += " — 양수자가 개인이거나 소득이 국내사업장에 귀속되면 원천징수 대상이 아님"
            elif payer_individual is False and (has_pe is False or attributable is False):
                why += f" — 양수자가 법인이라 지급할 때 {rate}를 원천징수"
                basis += f", 제156조제1항{ho}"
            else:
                why += " — 양수자가 법인이고 국내사업장에 귀속되지 않으면 지급할 때 원천징수(양수자·국내사업장 귀속 확인 필요)"
                basis += f", 제156조제1항{ho}"
        return "거주자와 같은 방법으로 분류과세", why, basis
    if kind == "부동산소득":
        return "종합과세", "국내원천 부동산소득이 있는 비거주자는 국내원천소득을 종합하여 과세", "소득세법 제121조제2항"
    if has_pe is None:
        return ("확인 필요", "국내사업장이 있으면(근로·연금소득은 국내원천 부동산소득이 있는 경우에도) 종합과세, 없으면 소득별 분리과세" if ho is None
                else "국내사업장이 있고 그 사업장에 귀속되면 종합과세, 국내사업장이 없으면 소득별 분리과세(원천징수)", "소득세법 제121조제2항·제3항")
    if ho is None:      # 근로·연금 — 제156조제1항의 원천징수 대상 호가 아니라 국내사업장 귀속 여부로 갈리지 않음
        if has_pe:
            return "종합과세", "국내사업장이 있는 비거주자의 국내원천 근로·연금소득은 종합하여 과세(제156조제1항으로 원천징수되는 소득이 아님)", "소득세법 제121조제2항"
        return ("분리과세", "국내사업장이 없는 비거주자는 소득별로 분리과세 — 다만 국내원천 부동산소득이 있는 비거주자이면 근로·연금소득도 종합과세(제121조제2항). "
                "근로·연금소득은 제156조제1항의 원천징수 대상 호에 없어 징수 방법을 따로 확인", "소득세법 제121조제3항(국내원천 부동산소득이 있으면 제2항)")
    if has_pe and attributable:
        return "종합과세", "국내사업장이 있는 비거주자의 국내원천소득(원천징수되는 소득 제외)", "소득세법 제121조제2항"
    if has_pe and attributable is None:
        return "확인 필요", "소득이 국내사업장에 실질적으로 관련·귀속되는지에 따라 종합과세와 분리과세(원천징수)가 갈림", "소득세법 제121조제2항·제4항"
    return "분리과세(원천징수)", f"국내사업장이 없거나 국내사업장에 귀속되지 않는 소득 — 지급할 때 {rate}", f"소득세법 제121조제3항·제4항, 제156조제1항{ho}"


def guide(year=None, recipient="외국법인", income_kind=None, payer_in_korea=None, performed_in_korea=None, asset_in_korea=None,
          used_in_korea=None, paid_in_korea=None, has_pe=None, attributable_to_pe=None, payer_is_individual=None, treaty_country=None):
    if recipient not in RECIPIENTS:
        return {"error": "recipient는 외국법인 | 비거주자"}
    col = 0 if recipient == "외국법인" else 1
    law, art = ("법인세법", "제93조") if recipient == "외국법인" else ("소득세법", "제119조")
    table = [{"소득": k, "근거": f"{law} {art}{v[col]}", "기준": v[2]} for k, v in KINDS.items() if v[col]]
    if year is None or income_kind is None:
        return {"수취인": recipient, "구분": table, "연도별로 달라지는 것": CHANGES, "적용 기준": APPLICATION,
                "안내": "year(2016~2026)와 income_kind, 사실을 넣으면 국내원천 해당 여부와 과세방식을 돌려줍니다.", "한계": LIMITS, "확인 시행본": VERIFIED}
    try:
        year = int(year)
    except (TypeError, ValueError):
        return {"error": "year는 2016~2026 정수"}
    if not YEAR_MIN <= year <= YEAR_MAX:
        return {"error": "year는 2016~2026"}
    if income_kind not in KINDS:
        return {"error": f"income_kind는 {' | '.join(KINDS)}"}
    if recipient == "외국법인" and income_kind in PERSONAL_ONLY:
        return {"error": f"{income_kind}소득은 비거주자(소득세법 제119조제7호·제8호·제8호의2)에만 있음 — recipient='비거주자'"}
    ho = KINDS[income_kind][col]
    facts = {"payer_in_korea": payer_in_korea, "performed_in_korea": performed_in_korea, "asset_in_korea": asset_in_korea,
             "used_in_korea": used_in_korea, "paid_in_korea": paid_in_korea}
    verdict, reason, check = _source(income_kind, year, facts)
    J = [_j("국내원천 해당", verdict, reason, f"{law} {art}{ho}")]
    check = list(check)
    if verdict != "해당 없음":
        m, why, basis = _method(income_kind, recipient, year, has_pe, attributable_to_pe, payer_is_individual)
        J.append(_j("과세방식", m, why, basis))
        if m == "확인 필요" and (has_pe is None or (has_pe and attributable_to_pe is None)):
            check.append("국내사업장 유무(has_pe)와 그 사업장 귀속 여부(attributable_to_pe) — permanent_establishment_guide")
        if income_kind == "부동산등양도" and recipient == "비거주자" and (has_pe is None or (has_pe and attributable_to_pe is None)):
            check.append("국내사업장 유무(has_pe)와 그 사업장 귀속 여부(attributable_to_pe) — 귀속되면 원천징수 대상이 아님")
        # 인적용역·건설 등 용역은 국내사업장에 귀속돼도 사업자등록이 없으면 지급 때 원천징수(법인세법 제98조제8항·소득세법 제156조제7항)
        if income_kind in ("인적용역", "사업") and m in ("신고납부", "종합과세"):
            pe_basis = "법인세법 제98조제8항" if recipient == "외국법인" else "소득세법 제156조제7항"
            what = "인적용역소득" if income_kind == "인적용역" else "건축·건설, 기계장치 등의 설치·조립, 그 밖의 작업이나 그 지휘·감독 용역의 소득"
            J.append(_j("국내사업장 귀속분의 원천징수", "확인 필요", f"{what}은 국내사업장에 귀속돼도 지급하는 자가 원천징수 — 그 국내사업장(비거주자)이 사업자등록을 했으면 제외", pe_basis))
            check.append("국내사업장이 사업자등록을 했는지" + ("" if income_kind == "인적용역" else ", 소득이 건축·건설·설치·조립 등 작업이나 그 지휘·감독 용역의 대가인지"))
        if recipient == "비거주자" and income_kind in ("근로", "연금") and has_pe is False:
            check.append("국내원천 부동산소득이 있는 비거주자인지 — 있으면 국내사업장이 없어도 종합과세(소득세법 제121조제2항)")
        if income_kind == "부동산등양도" and payer_is_individual is None:
            check.append("양수자(지급자)가 개인인지 법인인지(payer_is_individual) — 개인이면 원천징수의무 없음")
    country = treaty_country or "상대국"
    if verdict == "국내원천소득":
        concl = f"국내원천 {income_kind}소득({law} {art}{ho}) — 과세방식: {J[1]['판정']}"
    elif verdict == "해당 없음":
        concl = f"국내원천 {income_kind}소득 아님(입력 사실 기준) — 다른 호에 해당하는지는 따로 확인"
        check.append("같은 지급이 다른 호(사용료·사업·기타소득 등)에 해당하지 않는지")
    else:
        concl = "확인 필요 — 아래 확인 필요 사항을 채우면 다시 판정"
    steps = [f"law_article(law_name='{law}', article='{art}', as_of='지급일 YYYYMMDD')로 그날 조문의 목까지 확인",
             f"treaty_withholding_rates(country='{country}')·tax_treaty(country='{country}')로 조약의 소득 구분·제한세율 확인"]
    if income_kind == "사용료":
        steps.insert(0, "royalty_withholding_guide로 사용료 해당 여부·조약 적용을 요건별로 확인")
    if income_kind == "이자":
        steps.insert(0, "interest_withholding_guide로 이자 원천징수·비과세 요건 확인")
    if income_kind in ("사업", "인적용역") or has_pe is None:
        steps.append(f"permanent_establishment_guide(year={year}, taxpayer='{recipient}')로 국내사업장 판정")
    steps.append("substance_attribution_guide로 받는 자가 실질 귀속자인지(도관·명의) 확인")
    calc = []
    rtype = "법인" if recipient == "외국법인" else "개인"
    method = J[1]["판정"] if len(J) > 1 else None
    pe_service = any(x["항목"] == "국내사업장 귀속분의 원천징수" for x in J)
    open_pe = has_pe is None or (has_pe and attributable_to_pe is None)
    if recipient == "비거주자" and income_kind == "부동산등양도":
        withheld = None if method is None else not (payer_is_individual or (has_pe and attributable_to_pe))   # 분류과세이되 법인 양수자면 원천징수
        unsure = payer_is_individual is None or open_pe
    else:
        withheld = None if method is None else method in ("원천징수", "분리과세(원천징수)", "확인 필요") or pe_service
        unsure = method == "확인 필요" or payer_is_individual is None and income_kind == "부동산등양도"
    tail = (" — 국내원천소득으로 정해지면" if verdict == "확인 필요" else "") + (" — 사업자등록이 없어 원천징수 대상이면" if pe_service else " — 원천징수 대상으로 정해지면" if unsure else "")
    if withheld:
        if income_kind in CALC_KIND:
            calc.append({"도구": "계산 MCP nonresident_withholding", "용도": "원천징수세액(국내 세율과 조약 제한세율 중 낮은 쪽, 지방소득세)" + tail,
                         "인자": {"income_kind": CALC_KIND[income_kind], "recipient_type": rtype, "year": year},
                         "채울 인자": ["amount", "residence_country", "treaty_rate"]})
        elif income_kind in CALC_ASSET:
            calc.append({"도구": "계산 MCP nonresident_capital_gains_withholding", "용도": "양도대가 원천징수세액(지급금액 10%와 양도차익 20% 중 적은 금액)" + tail,
                         "인자": {"seller_type": rtype, "asset_kind": CALC_ASSET[income_kind], "year": year},
                         "채울 인자": ["gross_price", "acquisition_cost", "transfer_expenses"]})
    if method in ("신고납부", "종합과세"):
        calc.append({"도구": "계산 MCP corporate_tax" if recipient == "외국법인" else "계산 MCP income_tax", "용도": "신고납부하는 국내원천소득의 세액" + (" — 국내원천소득으로 정해지면" if verdict == "확인 필요" else "")})
    return {"기준 연도": year, "적용 기준": APPLICATION, "수취인": recipient, "소득": income_kind, "결론": concl, "판정": J, "확인 필요": check,
            "기준": KINDS[income_kind][2], "연도별로 달라지는 것": CHANGES, "다음 단계": steps, "계산 다음 단계": calc,
            "한계": LIMITS, "확인 시행본": VERIFIED}
