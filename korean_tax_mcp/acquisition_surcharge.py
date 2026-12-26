"""취득세 중과 판정 — 지방세법 제13조(과밀억제권역 본점·공장, 대도시 법인, 사치성재산)·제13조의2(법인·다주택·무상취득 주택)·제13조의3(주택 수)에
사실을 대어 중과 대상인지와 세율 식을 돌려준다. 세액은 계산하지 않는다(2025년 이후 개인 주택 매매 세액은 계산 MCP calc_acquisition_house).

대조한 조문(법제처, 2026-12-25): 지방세법 제6조제19호·제11조·제13조·제13조의2·제13조의3·제16조(2026.7.1. 시행본),
제13조(2022.1.13.·2025.10.1. 시행본), 제13조의2(2020.8.12.·2022.1.13. 시행본 — 현행과 같은 문언),
같은 법 시행령 제27조·제28조의2·제28조의3·제28조의4·제28조의5·제28조의6(2026.12.3. 시행본), 제28조의2·제28조의5(2022.12.1. 시행본), 제28조의5(2025.11.25. 시행본).
"""
from datetime import date

from .rows import row as _j, won as _won

DATE_MIN, DATE_MAX = date(2020, 8, 12), date(2026, 12, 31)      # 제13조의2 신설(2020.8.12.)부터 대조
BASE = 2.0                       # 중과기준세율 1천분의 20(제6조제19호)
VILLA_REPEALED = date(2023, 3, 14)   # 제13조제5항제1호(별장) 삭제일 — 법률 제19230호 부칙 제1조(공포일 시행)·제2조(시행 이후 납세의무 성립분부터), 별도 적용례 없음
GIFT_MIN = 300_000_000           # 시행령 제28조의6제1항 — 시가표준액 3억원 이상
CASES = ("법인 주택", "다주택", "주택 무상취득", "대도시 법인", "본점·공장 신증설", "사치성재산",
         "본점·공장 신증설+대도시 법인", "대도시 법인+사치성재산", "주택 중과+사치성재산")
LUXURY = ("골프장", "고급주택", "고급오락장", "고급선박", "별장")
EVENTS = ("설립", "지점 설치", "전입")

VERIFIED = [
    "지방세법 제6조제19호, 제11조, 제13조, 제13조의2, 제13조의3, 제16조 — 2026.7.1. 시행본",
    "지방세법 제13조 — 2022.1.13. 시행본(별장 포함), 2025.10.1. 시행본(별장 삭제 뒤), 2026.1.1. 시행본(골프장 승계취득 문구 있음, 고급주택 67㎡ 부대시설 기준 있음), 법률 제21308호(2025.12.31.) 부칙 제1조·제4조·제5조",
    "지방세법 시행령 제28조의2 — 2023.12.21.·2024.9.15.·2025.11.25.·2026.1.1.·2026.6.1. 시행본 제1호, 제28조의6 — 2024.9.15. 시행본과 대통령령 제35177호(2024.12.31.) 부칙",
    "지방세법 제13조의2 — 2020.8.12. 시행본, 2022.1.13. 시행본(현행과 같은 문언)",
    "지방세법 시행령 제27조, 제28조의2~제28조의6 — 2026.12.3. 시행본",
    "지방세법 시행령 제28조의2 — 2022.12.1. 시행본(저가주택 예외가 지역 구분 없이 시가표준액 1억원 이하)",
    "지방세법 시행령 제28조의5 — 2022.12.1. 시행본(3년, 둘 다 조정대상지역이면 2년), 2025.11.25. 시행본(3년), 2026.12.3. 시행본(3년, 둘 다 조정대상지역이면 2년)",
]
LIMITS = [
    "법 제13조의2는 2020.8.12.~2026.7.1. 시행본의 문언이 같아 그 사이 취득일에 그대로 댄다 — 시행령(예외 주택, 세대, 주택 수, 일시적 2주택)은 위 시행본만 대조했고 개정이 잦아, 시행본 사이에 갈리는 곳은 '확인 필요'로 돌려준다",
    "제13조제5항의 별장은 2023.3.14. 삭제 — 부칙 제19230호 제2조(시행 이후 납세의무 성립분부터)에 따라 그 전 취득분은 삭제 전 규정으로 판정한다. 삭제 전 시행령의 별장 범위·적용기준은 대조하지 않았다",
    "시행령 제28조의2(중과 제외 주택)는 2022.12.1. 시행본 제1호~제12호, 2026.12.3. 시행본 제1호~제9호의 본문을 대조했다 — 2026.12.3. 시행본의 제10호 뒤(제18호까지)는 호 목록만 확인해 '확인 필요'의 예시에 2022.12.1. 시행본의 문언을 썼다",
    "과밀억제권역·대도시·조정대상지역에 해당하는지, 대도시 중과 제외 업종(시행령 제26조), 고급주택·고급오락장·고급선박의 면적·가액 기준(시행령 제28조)은 이 도구가 판정하지 않는다 — 입력한 사실을 그대로 쓴다",
    "표준세율(제11조·제12조)은 취득 원인·물건에 따라 다르다 — standard_rate를 넣지 않으면 식만 돌려준다(주택 중과의 12%·8%는 조문이 표준세율을 4%로 정해 숫자로 준다)",
    "지방세특례제한법의 감면과 겹치는 경우(생애최초 주택 구입은 제13조의2 세율을 적용하지 않음 등)는 local_tax_relief_guide로 본다",
    "세액은 계산하지 않는다 — 계산 MCP calc_acquisition_house는 2025년 이후 개인 주택 매매만 계산하므로 그때만 안내한다. 계산 MCP acquisition_tax(부동산 취득세 일반)는 표준세율 세액만 내고 중과는 계산하지 않는다",
]
APPLICATION = ("acquisition_date는 취득일(지방세법 시행령 제20조의 취득시기). 주택 유상·무상취득 중과(제13조의2)는 2020.8.12. 시행본부터 대조했고 그 전 취득분은 다루지 않는다. "
               "조정대상지역 지정고시일 이전(그날 포함)에 매매계약(공동주택 분양계약 포함)을 맺고 계약금을 낸 사실이 증빙으로 확인되면 지정 전에 취득한 것으로 본다(제13조의2제4항)")
# 법률 제21308호(2025.12.31.) 부칙 제6조 — 제20조제2항·제21조제1항제3호 개정규정(2026.1.1. 시행)은 그 전에 취득한 주택이 시행 이후 중과세율 적용대상이 된 경우에도 적용
REPORT_2026 = ("중과세율(제13조의2제1항) 적용대상이 된 때가 2026.1.1. 이후면, 대통령령으로 정하는 날부터 60일 이내에 중과세율로 산출한 세액에서 이미 낸 세액(가산세 제외)을 뺀 금액을 "
               "스스로 신고·납부함(지방세법 제20조제2항, 2025.12.31. 개정으로 제21조제1항제3호 삭제). 부칙은 '법인 등이' 2026.1.1. 전에 취득한 주택이 그 뒤 적용대상이 된 경우에도 적용한다고 정함"
               "(법률 제21308호 부칙 제6조) — 개인 세대가 '법인 등'에 드는지는 부칙 문언만으로 정해지지 않으니 확인. "
               "일시적 2주택 기간이 지난 것이 '적용대상이 된 때'에 해당하는지와 60일의 기산일은 시행령(대통령령으로 정하는 날)으로 확인(추정). "
               "적용대상이 된 때가 2025.12.31. 이전이면 개정 전 제20조제2항·제21조제1항으로 확인(그 문언은 대조하지 않음)")

# 법률 제17473호(2020.8.12.) 부칙 제6조 — 제13조제2항·제13조의2 개정규정의 경과조치(계약일 기준)
PRE_0710 = ("주택 매매계약(공동주택 분양계약 포함)을 2020.7.10. 이전에 체결했는지 — 법인이나 국내에 주택을 1개 이상 가진 1세대가 그날까지 계약하고 계약금 지급 등이 증빙되면, "
            "그 계약 당사자의 해당 주택 취득에는 제13조제2항·제13조의2의 개정규정(2020.8.12. 시행) 대신 종전 규정을 적용함(법률 제17473호 부칙 제6조)")
COUNT_RULES = [
    "신탁된 주택은 위탁자의 주택 수에 더함(제13조의3제1호)",
    "조합원입주권은 주거용 건축물이 멸실됐어도 소유자의 주택 수에 더함(제2호)",
    "주택분양권은 소유자의 주택 수에 더함(제3호) — 분양권으로 취득하는 주택은 분양권 취득일(분양계약일) 기준으로 주택 수를 셈(시행령 제28조의4제1항)",
    "주택으로 과세하는 오피스텔은 소유자의 주택 수에 더함(제4호)",
    "제2호~제4호(조합원입주권·주택분양권·오피스텔)는 2020.8.12. 이후 취득하는 분부터 더하고, 그 전에 매매계약(오피스텔 분양계약 포함)을 체결한 것은 더하지 않음(법률 제17473호 부칙 제3조·제7조)",
    "주택의 공유지분이나 부속토지만 가져도 주택을 소유·취득한 것으로 봄(제13조의2제1항)",
    "세대원이 공동으로 가진 1개는 1개로 셈(시행령 제28조의4제4항). 배우자, 미혼인 30세 미만 자녀, (취득자가 미혼이고 30세 미만이면) 부모는 주민등록이 달라도 같은 세대(시행령 제28조의3제1항)",
    "별도 세대로 보는 경우(시행령 제28조의3제2항): 부모와 주민등록이 다른 30세 미만 성년 자녀로 소득이 기준 중위소득의 40% 이상이고 독립 생계를 유지, 65세 이상 직계존속을 동거봉양하려고 합가, "
    "세대 전원이 90일 이상 출국하며 다른 가족 주소로 신고, 별도 세대를 구성할 수 있는 사람이 취득일부터 60일 이내에 취득 주택으로 주소를 옮겨 세대 분리",
]


def _pct(v):
    return f"{v:.4f}".rstrip("0").rstrip(".") + "%"


# 시행령 제28조의2제1호를 대조한 시행본의 시행 기간 — 그 밖의 날은 '확인 필요'
LOW_OLD = ((date(2022, 12, 1), date(2022, 12, 31)), (date(2023, 12, 21), date(2023, 12, 31)), (date(2024, 9, 15), date(2024, 12, 31)))   # 지역 구분 없이 1억원 이하만
LOW_NEW = ((date(2025, 8, 28), date(2026, 1, 1)), (date(2026, 6, 1), date(9999, 12, 31)))   # 수도권 1억원·수도권 밖 2억원 이하
LOW_NOTE = ("2022.12.1.·2023.12.21.·2024.9.15. 시행본은 지역 구분 없이 1억원 이하, 2025.8.28.(2025.11.25. 시행본까지 같은 문언)·2026.1.1.·2026.6.1.·2026.12.3. 시행본은 수도권 밖 2억원 이하 — "
            "1억원→2억원 개정의 시행일·적용례와 2026.1.2. 시행본은 대조하지 않음")


GOLF_SUCC = date(2026, 1, 1)    # 제13조제5항 후단(골프장 승계취득) — 법률 제21308호 부칙 제1조·제4조
LUX_HOUSE = date(2026, 7, 1)    # 제13조제5항제3호(고급주택) — 같은 부칙 제1조 단서·제5조


def _in(d, spans):
    return any(a <= d <= b for a, b in spans)


def _low_price(price, capital, d):
    """시행령 제28조의2제1호 저가주택 예외 — (판정, 사유). 대조한 두 시행본의 시행 기간 안이면 그 문언대로, 그 사이 취득분은 갈리는 곳을 '확인 필요'로."""
    if price is None:
        return None, None
    tail = " — 정비구역·사업시행구역에 있는 주택은 예외에서 빠짐"
    if price <= 100_000_000:
        return "예외", f"시가표준액 {_won(price)} — 1억원 이하라 대조한 두 시행본 모두에서 중과 제외 주택" + tail
    if price <= 200_000_000 and _in(d, LOW_OLD):
        return "아님", f"시가표준액 {_won(price)} — 취득일에 시행 중이던 시행본은 지역 구분 없이 1억원 이하만 저가주택 예외({LOW_NOTE})"
    if price <= 200_000_000 and _in(d, LOW_NEW) and capital is False:
        return "예외", f"시가표준액 {_won(price)}, 수도권 밖 — 취득일에 시행 중인 시행본은 수도권 밖 2억원 이하면 중과 제외 주택" + tail
    if price <= 200_000_000 and _in(d, LOW_NEW) and capital is None:
        return "확인 필요", f"시가표준액 {_won(price)} — 취득일에 시행 중인 시행본은 수도권 밖이면 2억원 이하까지 중과 제외(in_capital_area를 넣어야 판정)" + tail
    if price <= 200_000_000 and capital is False:
        return "확인 필요", (f"시가표준액 {_won(price)}, 수도권 밖 — {LOW_NOTE}. 취득일에 시행 중이던 시행령으로 확인") + tail
    if price <= 200_000_000 and capital is None:
        return "확인 필요", f"시가표준액 {_won(price)} — 수도권 밖이면 시행본에 따라 2억원 이하까지 중과 제외(in_capital_area를 넣어야 판정)" + tail
    return "아님", f"시가표준액 {_won(price)} — 저가주택 예외(수도권 1억원·수도권 밖 2억원 이하)에 해당하지 않음"


FAMILY_2026 = date(2026, 1, 1)  # 시행령 제28조의6제2항제1호 가·나·다목 — 2025.12.31. 개정, 부칙 제1조(2026.1.1. 시행)·제6조(시행 이후 납세의무 성립분부터)


def _family_scope(d):
    if d >= FAMILY_2026:
        return " — 사실혼 배우자는 아님. 직계존속과 혼인 중인 배우자, 주택소유자와 혼인 중인 배우자의 직계비속은 포함(2026.1.1. 이후 납세의무 성립분)"
    return (" — 2026.1.1. 전에 납세의무가 성립한 취득은 개정 전 문언 '배우자 또는 직계존비속'이 적용됨(사실혼 제외, 직계존속의 배우자·배우자의 직계비속 포함을 적은 가·나·다목은 2026.1.1. 이후 성립분부터). "
            "개정 전 문언에서 그 범위를 어떻게 보는지와 2020.12.31. 개정 전 시행령 문언(2020.8.12.~12.30. 취득분)은 이 도구가 대조하지 않음")


def guide(acquisition_date=None, case=None, standard_rate=None, house_count=None, adjusted_area=None, temporary_two_home=None,
          official_price=None, in_capital_area=None, donor_one_home_family=None, corp_event=None, years_since_event=None,
          excluded_industry=None, is_housing=None, luxury_kind=None, city_factory=None):
    if acquisition_date is None or case is None:
        return {"유형": list(CASES),
                "요소": {
                    "과밀억제권역 본점·공장(제13조제1항)": "과밀억제권역에서 본점·주사무소 사업용 건축물을 신축·증축하거나 공장을 신설·증설하려고 취득 — 표준세율 + 중과기준세율의 200%",
                    "대도시 법인(제13조제2항)": "대도시에서 법인 설립(휴면법인 인수 포함)·지점 설치·대도시로 전입에 따른 부동산 취득과 그 뒤 5년 이내의 모든 부동산 취득(시행령 제27조제3항, 수도권에서는 서울 밖에서 서울로의 전입도 전입으로 봄), "
                                        "또는 대도시(유치지역·공업지역 제외)에서 공장을 신설·증설함에 따른 부동산 취득(제2호, 5년 제한 없음) — "
                                        "표준세율의 300% − 중과기준세율의 200%(제11조제1항제8호의 주택 — 유상거래로 취득하는 주택 — 은 제13조의2제1항제1호 세율). 대도시 중과 제외 업종에 직접 쓰면 표준세율",
                    "사치성재산(제13조제5항)": "골프장·고급주택·고급오락장·고급선박 — 표준세율 + 중과기준세율의 400%. 별장은 2023.3.14. 삭제",
                    "법인·다주택 주택(제13조의2제1항)": "법인: 12%. 1세대 2주택(조정대상지역, 일시적 2주택 제외)·3주택(그 밖): 8%. 3주택 이상(조정대상지역)·4주택 이상(그 밖): 12%",
                    "주택 무상취득(제13조의2제2항)": "조정대상지역의 시가표준액 3억원 이상 주택을 무상취득(증여 등 제11조제1항제2호의 무상취득 — 상속은 대상 아님) — 12%. 1세대 1주택자의 주택을 배우자·직계존비속(사실혼 제외, 직계존속의 배우자와 배우자의 직계비속 포함)이 받는 경우 등은 제외",
                    "동시 적용": "제1항+제2항: 표준세율의 300%(제13조제6항). 제2항+제5항: 표준세율의 300% + 중과기준세율의 200%. 다만 제11조제1항제8호의 주택(유상거래로 취득하는 주택)이면 제11조제1항제8호의 해당 세율에 중과기준세율의 600%를 더함(제7항 단서 — 법인의 주택이라 제13조의2제3항과 함께 걸리면 어느 쪽이 적용되는지는 확인 필요). "
                             "제13조의2 + 제13조제5항: 그 세율 + 중과기준세율의 400%(제13조의2제3항). 그 밖에 둘 이상이면 높은 세율(제16조제5항). 추징할 때는 제16조제1항제1호·제2호(본점·공장)와 제4항(대도시 법인)이 함께 걸리면 제13조제6항 세율, 제1항제3호(사치성재산)와 제13조의2제1항·제2항이 함께 걸리면 제13조의2제3항 세율(제16조제6항) — 그 밖의 조합은 높은 세율(제5항)"},
                "중과기준세율": "2%(1천분의 20, 지방세법 제6조제19호)", "주택 수 판단": COUNT_RULES, "적용 기준": APPLICATION,
                "안내": "acquisition_date(취득일)와 case, 사실을 넣으면 중과 대상인지와 세율 식을 돌려줍니다.", "한계": LIMITS, "확인 시행본": VERIFIED}
    try:
        d = acquisition_date if isinstance(acquisition_date, date) else date.fromisoformat(str(acquisition_date))
    except ValueError:
        return {"error": "acquisition_date는 YYYY-MM-DD"}
    if not DATE_MIN <= d <= DATE_MAX:
        return {"error": f"acquisition_date는 {DATE_MIN.isoformat()}~{DATE_MAX.isoformat()}(제13조의2가 생긴 2020.8.12. 시행본부터 대조)"}
    if case not in CASES:
        return {"error": f"case는 {' | '.join(CASES)}"}
    if standard_rate is not None and not 0 < standard_rate <= 10:
        return {"error": "standard_rate는 표준세율(%) — 예: 유상 일반 4, 원시취득 2.8, 증여 3.5"}
    if standard_rate is not None and standard_rate < 2 and case not in ("법인 주택", "다주택", "주택 무상취득", "주택 중과+사치성재산") and not is_housing and not (
            case == "사치성재산" and luxury_kind in ("고급주택", "별장") and is_housing is not False):
        return {"error": "standard_rate 2% 미만은 주택 유상거래 세율(제11조제1항제8호, 1~3%)뿐 — 주택이면 is_housing=True로 넣거나 주택 유형(case)으로 판정"}
    if house_count is not None and house_count < 1:
        return {"error": "house_count는 1 이상(취득하는 주택을 포함한 세대의 주택 수)"}
    if official_price is not None and official_price < 0:
        return {"error": "official_price는 0 이상(원, 주택 전체의 시가표준액)"}
    if years_since_event is not None and years_since_event < 0:
        return {"error": "years_since_event는 0 이상(설립·설치·전입일부터 취득일까지의 햇수) — 설립·설치·전입 전에 본점·지점 용도로 직접 쓰려고 취득한 것은 0"}
    if luxury_kind is not None and luxury_kind not in LUXURY:
        return {"error": f"luxury_kind는 {' | '.join(LUXURY)}"}
    if corp_event is not None and corp_event not in EVENTS:
        return {"error": f"corp_event는 {' | '.join(EVENTS)}"}
    if case == "대도시 법인+사치성재산" and luxury_kind == "고급선박":
        return {"error": "고급선박은 부동산이 아니어서 대도시 법인 중과(제13조제2항 — 부동산 취득)와 함께 적용되지 않음 — case='사치성재산'으로 판정"}
    if case == "주택 중과+사치성재산" and luxury_kind in ("골프장", "고급오락장", "고급선박"):
        return {"error": f"{luxury_kind}은 주택이 아니어서 주택 중과(제13조의2)와 함께 적용되지 않음 — 주택이면 luxury_kind='고급주택', 아니면 case='사치성재산'"}
    if case == "대도시 법인+사치성재산" and luxury_kind in ("골프장", "고급오락장"):
        if is_housing:
            return {"error": f"{luxury_kind}은 주택이 아님 — is_housing=True와 함께 넣을 수 없음"}
        is_housing = False

    J, check, calc, recapture = [], [], [], []
    rate, formula, concl = None, None, None
    sr = standard_rate
    std = _pct(sr) if sr is not None else "표준세율"

    def housing_calc(excluded=False):
        """계산 MCP calc_acquisition_house는 2025년 이후 개인 주택 매매만 계산한다(법인·증여 제외)."""
        if d.year < 2025:
            return
        args = {"acquisition_date": d.isoformat(), "acquisition_type": "개인 주택 매매"}
        if house_count:
            args["house_count"] = house_count
        if adjusted_area is not None:
            args["adjusted_area"] = adjusted_area
        if excluded:
            args["surcharge_exception"] = True          # 저가주택 등 중과 제외 주택
        elif temporary_two_home and house_count == 2 and adjusted_area:
            args["surcharge_exception"] = True          # 일시적 2주택
        calc.append({"도구": "계산 MCP calc_acquisition_house", "용도": "개인 주택 매매의 취득세·지방교육세·농어촌특별세 세액",
                     "인자": args, "채울 인자": [k for k in ("acquisition_price", "house_count", "adjusted_area", "over_85sqm", "surcharge_exception") if k not in args],
                     "안내": None if "surcharge_exception" in args else "surcharge_exception(일시적 2주택이거나 시행령 제28조의2 각 호의 중과 제외 주택인지)은 확인되면 넣음 — 넣지 않으면 계산 도구가 조건별로 계산"})

    def head_office():
        J.append(_j("본점·공장 신증설", "해당", "과밀억제권역에서 본점·주사무소 사업용 건축물을 신축·증축하거나(그 부속토지 포함) 공장을 신설·증설하려고 사업용 과세물건을 취득한다고 보고 판정 — "
                    "공장은 산업단지·유치지역·공업지역이면 제외", "지방세법 제13조제1항"))
        check.append("부동산이 과밀억제권역 안인지, 본점·주사무소 사업용 신축·증축 또는 공장 신설·증설인지(범위는 시행령·시행규칙)")
        recapture.append("취득 후 5년 이내에 본점·주사무소 사업용 부동산(신축·증축과 그 부속토지)이나 공장 신설·증설용 부동산이 되면 그 세율로 추징(제16조제1항제1호·제2호)")

    def luxury():
        """사치성재산(제13조제5항) 해당 여부 — '해당'(2023.3.14. 전 별장 포함, 부칙 제19230호 제2조)·'확인'(종류 미입력)·'삭제'(2023.3.14. 뒤 별장)."""
        b5 = "지방세법 제13조제5항"
        if luxury_kind is None:
            J.append(_j("사치성재산", "확인 필요", "골프장·고급주택·고급오락장·고급선박 가운데 무엇인지(luxury_kind)", b5))
            check.append("취득 물건이 회원제 골프장, 고급주택(면적·가액 기준), 고급오락장, 고급선박의 기준(시행령 제28조)에 해당하는지(luxury_kind)")
            return "확인"
        if luxury_kind == "별장" and d >= VILLA_REPEALED:
            J.append(_j("사치성재산", "해당 없음", "별장은 2023.3.14. 삭제 — 그 뒤 취득분은 별장이라는 이유의 중과가 없음(고급주택 기준에 해당하면 고급주택으로 다시 판정)", b5 + "제1호(삭제 2023.3.14.)"))
            return "삭제"
        if luxury_kind == "별장":
            J.append(_j("사치성재산", "해당", "별장이라고 입력 — 2023.3.14. 전 취득분은 삭제 전 규정(별장 중과)이 적용됨: 삭제한 개정법은 시행 이후 납세의무가 성립하는 경우부터 적용하고(부칙 제19230호 제2조, 별장에 대한 별도 적용례·경과조치 없음), "
                        "취득세 납세의무는 과세물건을 취득하는 때 성립(지방세기본법 제34조제1항제1호). 별장: 주거용 건축물로서 늘 주거용으로 사용하지 않고 휴양·피서·놀이 등의 용도로 사용하는 건축물과 그 부속토지(읍·면에 있는 대통령령 기준의 농어촌주택과 그 부속토지는 제외, 2022.12.31. 기준 시행본) — 범위와 적용기준은 그때 시행령으로 확인",
                        b5 + "제1호(2023.3.14. 삭제 전), 부칙 제19230호 제2조, 지방세기본법 제34조제1항제1호"))
            check.append("취득 건축물이 삭제 전 제13조제5항제1호의 별장(범위는 그때 시행령)에 해당하는지 — 취득일의 조문으로 확인")
            return "해당"
        note = {"골프장": "회원제 골프장용 부동산 중 구분등록 대상 토지·건축물·입목 — 체육시설업 등록(증설 변경등록 포함)을 하거나 사실상 골프장으로 쓰는 경우"
                       + ("와 등록된 골프장업·사실상 쓰는 골프장을 승계취득하는 경우(2026.1.1. 이후 승계취득분 — 법률 제21308호 부칙 제4조)" if d >= GOLF_SUCC else ""),
                "고급주택": "면적과 가액이 대통령령 기준을 넘는 주거용 건축물과 부속토지 — 취득일부터 60일(상속은 상속개시일이 속하는 달의 말일부터, 실종은 실종선고일이 속하는 달의 말일부터 각각 6개월, 외국 주소 9개월) 이내에 주거용이 아닌 용도로 쓰거나 고급주택이 아닌 용도로 쓰려고 용도변경공사를 착공하면 제외",
                "고급오락장": "도박장·유흥주점영업장·특수목욕장 등 대통령령으로 정하는 건축물과 부속토지 — 취득일부터 60일(상속·실종은 상속개시일·실종선고일이 속하는 달의 말일부터 6개월, 외국 주소 9개월) 이내에 고급오락장이 아닌 용도로 쓰거나 그렇게 쓰려고 용도변경공사를 착공하면 제외",
                "고급선박": "비업무용 자가용 선박으로 대통령령 기준을 넘는 선박"}[luxury_kind]
        J.append(_j("사치성재산", "해당", f"{luxury_kind}이라고 입력 — {note}", b5))
        if luxury_kind in ("고급주택", "고급오락장"):
            use = "주거용이 아닌 용도로 쓰거나 고급주택이 아닌 용도로 쓰려고" if luxury_kind == "고급주택" else "고급오락장이 아닌 용도로 쓰거나 그렇게 쓰려고"
            check.append(f"취득일부터 60일(상속·실종은 상속개시일·실종선고일이 속하는 달의 말일부터 6개월, 외국 주소 9개월) 이내에 {use} 용도변경공사를 착공할 것인지 — 하면 중과 제외")
        if luxury_kind != "고급선박":
            recapture.append("취득 후 5년 이내에 골프장·고급주택·고급오락장이 되면 그 세율로 추징(제16조제1항제3호), 증축·개축·개수로 늘어난 건축물 가액에도 같은 세율(제16조제2항)")
        if d < GOLF_SUCC and luxury_kind == "골프장":
            check.append("2026.1.1. 전 취득분 — 골프장업·사실상 쓰는 골프장의 승계취득을 중과 대상으로 적은 제13조제5항 후단 개정규정은 2026.1.1. 이후 승계취득분부터(법률 제21308호 부칙 제4조). 승계취득이면 그 전 규정으로 중과되는지 확인")
        if d < LUX_HOUSE and luxury_kind == "고급주택":
            check.append("2026.7.1. 전 취득분 — 제13조제5항제3호 개정규정은 2026.7.1. 이후 취득(납세의무 성립)분부터(법률 제21308호 부칙 제1조 단서·제5조)라 개정 전 문언이 적용됨"
                         + ("(2026.1.1. 시행본에는 '67㎡ 이상 수영장 등 부대시설' 기준이 있음)" if d >= date(2022, 1, 13) else " — 2022.1.13. 전 취득분의 문언은 이 도구가 대조하지 않았으니 취득일의 조문(law_article as_of=취득일)으로 확인"))
        return "해당"

    if case in ("법인 주택", "다주택"):
        check.append(PRE_0710)
        low, why = _low_price(official_price, in_capital_area, d)
        if low:
            J.append(_j("저가주택 예외", {"예외": "해당", "아님": "해당 없음"}.get(low, low), why, "지방세법 시행령 제28조의2제1호"))
        else:
            check.append("주택 전체의 시가표준액(official_price)과 수도권 여부 — 저가주택 등 시행령 제28조의2의 중과 제외 주택인지")
        if low == "확인 필요":
            if in_capital_area is None:
                check.append("주택이 수도권에 있는지(in_capital_area) — 수도권이면 1억원 초과는 저가주택 예외가 아님")
            if not _in(d, LOW_NEW):
                check.append("취득일에 시행 중이던 지방세법 시행령 제28조의2제1호(law_article as_of=취득일)")
        normal = "제11조제1항제8호의 표준세율(취득당시가액 6억원 이하 1%, 6억원 초과 9억원 이하 계산식, 9억원 초과 3%)"
        if case == "법인 주택":
            J.append(_j("법인의 주택 유상취득", "해당", "법인(법인으로 보는 단체, 법인 아닌 사단·재단 등 개인이 아닌 자 포함)이 주택을 유상거래로 취득 — 제11조제1항제7호나목 세율(4%)에 중과기준세율의 400%를 더함",
                        "지방세법 제13조의2제1항제1호"))
            heavy, hv = "12%(4% + 2%×4)", 12.0
        else:
            heavy = hv = None
            if house_count is None:
                J.append(_j("주택 수", "확인 필요", "취득하는 주택을 포함한 1세대의 주택 수(house_count)를 넣어야 판정", "지방세법 제13조의2제1항제2호·제3호, 제13조의3"))
                check.append("취득일 현재 세대의 주택·조합원입주권·주택분양권·주택분 오피스텔 수(취득하는 주택 포함)")
            elif house_count == 1:
                J.append(_j("주택 수", "해당 없음", "1세대 1주택 — 다주택 중과 대상이 아님", "지방세법 제13조의2제1항제2호"))
            elif house_count >= 4 or (house_count == 3 and adjusted_area):
                J.append(_j("주택 수", "해당", f"1세대 {house_count}주택" + ("(조정대상지역)" if house_count == 3 else "") + " — 4% + 중과기준세율의 400%", "지방세법 제13조의2제1항제3호"))
                heavy, hv = "12%(4% + 2%×4)", 12.0
            elif house_count == 3 and adjusted_area is False:
                J.append(_j("주택 수", "해당", "1세대 3주택(조정대상지역 밖) — 4% + 중과기준세율의 200%", "지방세법 제13조의2제1항제2호"))
                heavy, hv = "8%(4% + 2%×2)", 8.0
            elif house_count == 3:
                J.append(_j("주택 수", "확인 필요", "1세대 3주택 — 조정대상지역이면 12%, 그 밖이면 8%(adjusted_area를 넣어야 판정)", "지방세법 제13조의2제1항제2호·제3호"))
                check.append("취득하는 주택이 조정대상지역에 있는지(지정고시일 이전 매매·분양계약과 계약금 지급이면 지정 전 취득으로 봄)")
            elif adjusted_area is False:
                J.append(_j("주택 수", "해당 없음", "1세대 2주택이지만 조정대상지역 밖 — 중과 대상이 아님", "지방세법 제13조의2제1항제2호"))
            elif adjusted_area is None and temporary_two_home:
                J.append(_j("주택 수", "해당 없음", "1세대 2주택이고 일시적 2주택이라고 입력 — 조정대상지역 밖이면 원래 대상이 아니고, 조정대상지역이면 일시적 2주택으로 제외(종전 주택등을 기간 안에 처분하지 않으면 추징)",
                            "지방세법 제13조의2제1항제2호, 시행령 제28조의5"))
                recapture.append("조정대상지역의 주택이면 일시적 2주택 기간 안에 종전 주택등을 처분하지 않을 때 8%와의 차액을 추징 — 기간은 대조한 시행본에서 3년 또는 '3년, 종전·신규 주택이 모두 조정대상지역이면 2년'으로 갈리므로 취득일의 시행령 제28조의5로 확인")
                recapture.append(REPORT_2026)
                check.append("취득일에 시행 중이던 시행령 제28조의5의 일시적 2주택 기간(law_article as_of=취득일) — 조정대상지역 밖이면 해당 없음")
            elif adjusted_area is None:
                J.append(_j("주택 수", "확인 필요", "1세대 2주택 — 조정대상지역이면 8%(일시적 2주택 제외), 그 밖이면 표준세율", "지방세법 제13조의2제1항제2호"))
                check.append("취득하는 주택이 조정대상지역에 있는지(지정고시일 이전 매매·분양계약과 계약금 지급이면 지정 전 취득으로 봄)")
            elif temporary_two_home:
                J.append(_j("주택 수", "해당 없음", "1세대 2주택(조정대상지역)이지만 일시적 2주택이라고 입력 — 종전 주택등을 기간 안에 처분하지 않으면 중과세율로 추징", "지방세법 제13조의2제1항제2호, 시행령 제28조의5"))
                recapture.append("일시적 2주택 기간 안에 종전 주택등을 처분하지 않으면 8%와의 차액을 추징 — 기간은 대조한 시행본에서 3년 또는 '3년, 종전·신규 주택이 모두 조정대상지역이면 2년'으로 갈리므로 취득일의 시행령 제28조의5로 확인")
                recapture.append(REPORT_2026)
                check.append("취득일에 시행 중이던 시행령 제28조의5의 일시적 2주택 기간(law_article as_of=취득일)")
            elif temporary_two_home is None:
                J.append(_j("주택 수", "확인 필요", "1세대 2주택(조정대상지역) — 이사·학업·취업 등으로 새 주택을 사고 종전 주택등을 기간 안에 처분하는 일시적 2주택이면 제외(temporary_two_home)", "지방세법 제13조의2제1항제2호, 시행령 제28조의5"))
                check.append("종전 주택등을 일시적 2주택 기간(취득일의 시행령 제28조의5) 안에 처분할 것인지")
            else:
                J.append(_j("주택 수", "해당", "1세대 2주택(조정대상지역), 일시적 2주택 아님 — 4% + 중과기준세율의 200%", "지방세법 제13조의2제1항제2호"))
                heavy, hv = "8%(4% + 2%×2)", 8.0
            if heavy or (J and J[-1]["판정"] == "확인 필요"):
                check.append("유상거래(매매·교환 등)를 원인으로 취득하는 주택인지 — 신축 같은 원시취득이나 상속·증여로 취득하면 제13조의2제1항의 다주택 중과가 아님(무상취득은 case='주택 무상취득')")
            if house_count == 2 and adjusted_area is not False and temporary_two_home is not False:
                check.append("일시적 2주택의 처분 대상과 기산일 — 신규 주택이 조합원입주권·주택분양권에 의한 주택이거나 종전 주택등이 입주권·분양권이면 신규 주택을 처분해도 되고(시행령 제28조의5제1항 괄호), "
                             "입주권·분양권 1개를 가진 채 신규 주택을 샀으면 그 입주권·분양권에 의한 주택을 취득한 날부터 기간을 셈(제2항)"
                             + (", 종전 주택등이 관리처분계획인가·사업시행계획인가를 받은 주택이고 인가 당시 그 사업구역에 살던 세대가 신규 주택으로 이주했으면 이주한 날에 처분한 것으로 봄(제3항, 2020.12.31. 신설)"
                                if d >= date(2020, 12, 31) else "") + " — 현행 시행령 문언이라 취득일의 시행령 제28조의5(law_article as_of=취득일)로 확인")
            if d >= date(2024, 1, 10) and house_count and house_count >= 2:
                check.append("취득하는 주택이 소형 신축·기축 주택(2024.1.10.~2027.12.31. 취득)" + ("이나 수도권 밖 준공 후 미분양 아파트(2024.1.10.~2025.12.31. 취득)" if d <= date(2025, 12, 31) else "")
                             + " 특례(시행령 제28조의4제2항)에 해당하면 주택 수를 그 주택을 빼고 셈")
        lux6 = "취득 후 5년 이내에 고급주택이 되면 제13조의2제3항의 세율(그 세율 + 2%×4)로 추징(제16조제1항제3호·제6항제2호)"
        pending = any(x["판정"] == "확인 필요" for x in J if x["항목"] == "주택 수")
        temp_case = case == "다주택" and house_count == 2 and adjusted_area is not False and bool(temporary_two_home)
        # 주택 수로 이미 대상이 아니면 저가주택 예외를 따질 필요가 없다 — 일시적 2주택은 처분 조건이 붙으므로 저가주택 예외가 먼저
        if case == "다주택" and heavy is None and not pending and not (low == "예외" and temp_case):
            concl, formula = f"중과 대상 아님(입력 사실 기준) — {normal}", normal
            if temp_case:       # 일시적 2주택은 처분 조건·추징과 이어짐 — 저가주택 예외면 그 조건이 없으므로 저가주택 질문은 남긴다
                check = [c for c in check if "일시적 2주택" in c or "저가주택" in c or "제28조의2제1호" in c]
                if adjusted_area is None:
                    check.append("취득하는 주택이 조정대상지역에 있는지 — 밖이면 일시적 2주택의 처분 조건과 추징이 없음")
            else:               # 결론을 바꾸지 못하는 질문과 판정 줄은 뺀다
                check = []
                J[:] = [x for x in J if x["항목"] != "저가주택 예외"]
        elif low == "예외":
            concl, formula = f"중과 제외 주택(입력 사실 기준) — {normal}", normal
            check, recapture = ["주택이 정비구역·사업시행구역 안에 있지 않은지(안에 있으면 저가주택 예외에서 빠짐)"], []
        elif pending:
            concl = "확인 필요 — 아래 확인 필요 사항을 채우면 다시 판정"
        elif low == "확인 필요":
            concl, formula = (f"확인 필요 — 저가주택 예외가 {'수도권 여부' if in_capital_area is None else ''}{'와 ' if in_capital_area is None and not _in(d, LOW_NEW) else ''}{'취득일 시행본' if not _in(d, LOW_NEW) else ''}에 따라 갈림. 예외가 아니면 {heavy}"), heavy
        else:
            concl, formula, rate = f"중과 대상(입력 사실 기준) — {heavy}. " + ("저가주택 밖의" if low else "저가주택 등") + " 중과 제외 주택(시행령 제28조의2)이 아닌 것을 전제", heavy, hv
        if heavy and not concl.startswith(("중과 제외 주택", "중과 대상 아님")):
            check.append("시행령 제28조의2제2호 이하 각 호의 중과 제외 주택(공공주택사업자의 공급용, 노인복지주택, 공공지원민간임대, 가정어린이집, 멸실 목적 취득, 시공자가 공사대금으로 받은 미분양, "
                         "금융기관이 저당권 실행·채권변제로 취득, 농어촌주택, 사원 임대용 60㎡ 이하 공동주택 등 — 호 목록은 취득일의 시행령으로 확인)에 해당하지 않는지")
            recapture.append(lux6)
        if case == "다주택":
            housing_calc(concl.startswith("중과 제외 주택"))
        if case == "다주택" and rate is not None:
            check.append("생애최초 주택 구입 감면(지방세특례제한법 제36조의3) 대상이면 제13조의2 세율을 적용하지 않음 — local_tax_relief_guide")
    elif case == "주택 무상취득":
        basis = "지방세법 제13조의2제2항, 시행령 제28조의6"
        if adjusted_area is False:
            J.append(_j("조정대상지역", "해당 없음", "조정대상지역 밖의 주택 — 무상취득 중과 대상이 아님", basis))
        elif official_price is not None and official_price < GIFT_MIN:
            J.append(_j("시가표준액", "해당 없음", f"시가표준액 {_won(official_price)} — 3억원 미만", basis))
        elif donor_one_home_family:
            J.append(_j("1세대 1주택자의 가족", "해당 없음", "1세대 1주택자가 가진 주택을 배우자·직계존속·직계비속이 무상취득한다고 입력 — 중과에서 제외" + _family_scope(d), "지방세법 제13조의2제2항 단서, 시행령 제28조의6제2항제1호" + ("" if d >= FAMILY_2026 else ", 대통령령 2025.12.31. 개정 부칙 제1조·제6조")))
        if J:
            concl, formula = "중과 대상 아님(입력 사실 기준) — 제11조제1항제2호의 표준세율(3.5%, 비영리사업자 2.8%)", "3.5%(제11조제1항제2호)"
        else:
            miss = []
            if adjusted_area is None:
                miss.append("주택이 조정대상지역에 있는지(adjusted_area)")
            if official_price is None:
                miss.append("취득 당시 주택 전체의 시가표준액(official_price) — 3억원 이상인지")
            if donor_one_home_family is None:
                miss.append(("1세대 1주택자가 가진 주택을 그 배우자(사실혼 제외)·직계존속(그와 혼인 중인 배우자 포함)·직계비속(주택소유자와 혼인 중인 배우자의 직계비속 포함)이 받는 것인지" if d >= FAMILY_2026 else "1세대 1주택자가 가진 주택을 그 배우자 또는 직계존비속이 받는 것인지")
                            + "(donor_one_home_family, 시행령 제28조의6제2항제1호)" + _family_scope(d))
            if miss:
                check += miss
                J.append(_j("무상취득 중과", "확인 필요", "조정대상지역, 시가표준액 3억원 이상, 제외 사유 없음이 모두 채워져야 판정", basis))
                concl = "확인 필요 — 아래 확인 필요 사항을 채우면 다시 판정"
            else:
                J.append(_j("무상취득 중과", "해당", f"조정대상지역의 시가표준액 {_won(official_price)} 주택을 무상취득, 1세대 1주택자의 가족이 받는 경우가 아님 — 4% + 중과기준세율의 400%", basis))
                concl, formula, rate = "중과 대상(입력 사실 기준) — 12%(4% + 2%×4). 상속이 아닌 무상취득(증여 등)이고 세율 특례(제15조제1항제6호) 대상이 아닌 것을 전제", "12%(4% + 2%×4)", 12.0
                recapture.append("취득 후 5년 이내에 고급주택이 되면 제13조의2제3항의 세율(그 세율 + 2%×4)로 추징(제16조제1항제3호·제6항제2호)")
            check.append("상속으로 취득한 것이 아닌지 — 중과 대상은 제11조제1항제2호의 무상취득(증여 등)이고 상속(제1호)은 대상이 아님")
            check.append("지방세법 제15조제1항제6호의 세율 특례 적용대상이 아닌지 — 대상이면 중과 제외(시행령 제28조의6제2항제2호)")
            if d < date(2025, 1, 1):
                check.append(("2024.9.15.~2024.12.31. 취득분은 개정 전 시행령 제28조의6제2항(2024.9.15. 시행본)" if d >= date(2024, 9, 15) else
                              "2024.9.15. 전 취득분은 그때 시행령으로 확인(대조한 것은 2024.9.15. 시행본), 참고로 2024.9.15. 시행본 문언") + " — 제2호는 '법 제15조제1항제3호 및 제6호'의 세율 특례 적용대상, 제3호는 적격분할로 분할신설법인이 분할법인에게서 취득하는 미분양 주택"
                             "(분할등기일부터 3년 이내 법인세법 제46조의3제3항 사유가 생기면 제외)도 중과 제외. 2024.12.31. 개정(대통령령 제35177호)은 2025.1.1. 시행이고 이 조에 대한 별도 적용례는 없음 — 그 미분양 주택이면 중과 제외인지 확인")
    elif case in ("대도시 법인", "본점·공장 신증설+대도시 법인", "대도시 법인+사치성재산"):
        if is_housing is not False:
            check.append(PRE_0710)
        b2 = "지방세법 제13조제2항, 시행령 제27조제3항"
        applies = None
        lux = luxury() if case == "대도시 법인+사치성재산" else None
        if case == "대도시 법인" and city_factory:
            case = "본점·공장 신증설+대도시 법인"      # 대도시 공장 신설·증설(제2항제2호)은 과밀억제권역 공장 신설·증설(제1항)과 같은 사실이라 함께 적용
        if case == "본점·공장 신증설+대도시 법인":
            head_office()
        eff = "대도시 법인" if lux == "삭제" else case     # 삭제된 별장이면 대도시 법인 중과만 남는다
        combo1 = case == "본점·공장 신증설+대도시 법인"
        if city_factory:
            J.append(_j("대도시 공장 신설·증설", "해당", "대도시(산업단지·유치지역·공업지역 제외)에서 공장을 신설·증설함에 따른 부동산 취득이라고 입력 — 설립·설치·전입 5년과 관계없이 대상", "지방세법 제13조제2항제2호"))
            applies = True
        elif years_since_event is not None and years_since_event > 5 and combo1 and city_factory is None:
            J.append(_j("5년 이내 취득", "해당 없음", f"설립·설치·전입 뒤 {years_since_event:g}년째 취득 — 제13조제2항제1호의 대상은 아님", b2))
            J.append(_j("대도시 공장 신설·증설", "확인 필요", "공장 신설·증설이 대도시(산업단지·유치지역·공업지역 제외)에서 이루어지면 5년과 관계없이 제13조제2항제2호 대상(city_factory)", "지방세법 제13조제2항제2호"))
            check.append("취득이 대도시(산업단지·유치지역·공업지역 제외)에서 공장을 신설·증설함에 따른 것인지(city_factory) — 본점·주사무소 신축·증축뿐이면 아님")
        elif years_since_event is not None and years_since_event > 5:
            J.append(_j("5년 이내 취득", "해당 없음", f"설립·설치·전입 뒤 {years_since_event:g}년째 취득 — 5년이 지난 뒤의 취득은 제13조제2항제1호의 대상이 아님"
                        + ("" if city_factory is False else "(대도시에서 공장을 신설·증설함에 따른 취득[제2호]이 아닌 것을 전제)"), b2))
            if city_factory is None:
                check.append("취득이 대도시(산업단지·유치지역·공업지역 제외)에서 공장을 신설·증설함에 따른 것이 아닌지(city_factory) — 맞으면 5년과 관계없이 대상이고 제13조제1항과 함께 표준세율의 300%")
            applies = False
        elif corp_event is None or years_since_event is None:
            J.append(_j("5년 이내 취득", "확인 필요", "대도시에서의 법인 설립(휴면법인 인수 포함)·지점 설치·대도시로의 전입과 그로부터 5년 이내의 취득인지(corp_event, years_since_event)", b2))
            check.append("법인 설립일·지점 설치일·대도시 전입일과 부동산 취득일 — 설립·설치·전입 전에 본점·지점 용도로 직접 쓰려고 취득한 것도 대상(years_since_event=0으로 넣음), "
                         "수도권에서는 서울 밖에서 서울로의 전입도 전입으로 봄")
        else:
            J.append(_j("5년 이내 취득", "해당", f"대도시 {corp_event} 뒤 {years_since_event:g}년째 취득 — 5년 이내의 업무용·비업무용 모든 부동산 취득이 대상", b2))
            applies = True
        if applies is not False:
            if excluded_industry:
                J.append(_j("대도시 중과 제외 업종", "해당", "대도시 중과 제외 업종에 직접 사용할 목적이라고 입력 — 제11조의 표준세율", "지방세법 제13조제2항 단서, 시행령 제26조"))
                recapture.append("정당한 사유 없이 취득일부터 1년이 지날 때까지 그 업종에 직접 쓰지 않거나 1년 이내에 다른 업종·용도로 쓰거나 겸용하면, 또는 2년 이상 직접 쓰지 않고 매각·다른 용도로 쓰거나 겸용하면 그 해당 부분에 중과세율 적용(제13조제3항 — 앞의 1년 기한·기간만 대통령령으로 정하는 업종에 3년 이내에서 달리 정함[제1호 단서]. 임대가 불가피한 업종은 임대해도 직접 사용으로 봄, 제4항)")
                applies = False
            elif excluded_industry is None:
                J.append(_j("대도시 중과 제외 업종", "확인 필요", "대도시 중과 제외 업종(시행령 제26조)에 직접 사용할 목적이면 표준세율(excluded_industry)", "지방세법 제13조제2항 단서"))
                check.append("취득 부동산을 대도시 중과 제외 업종(시행령 제26조)에 직접 쓰는지")
                applies = None
            else:
                J.append(_j("대도시 중과 제외 업종", "해당 없음", "대도시 중과 제외 업종에 쓰는 것이 아니라고 입력", "지방세법 제13조제2항 단서"))
        check.append("부동산이 과밀억제권역(산업단지 제외) 안에 있는지, 분할·합병 예외(시행령 제27조제4항·제5항)에 해당하는지, 채권을 보전하거나 행사할 목적의 취득(시행령 제27조제3항 — 대상에서 제외)이 아닌지")
        # 제13조제2항제2호(대도시 공장 신설·증설)는 5년과 관계없다 — 그 사실을 모르면 아니라고 단정하지 않는다
        factory_open = city_factory is None and not excluded_industry
        factory_ask = "확인 필요 — 설립·설치·전입(제13조제2항제1호)으로는 대상이 아니지만 대도시 공장 신설·증설(제2호)에 따른 취득인지(city_factory) 확인해야 함. 아니면 "
        if applies is False:
            h12 = "법인이 유상거래로 취득하는 주택이면 제13조의2제1항제1호의 12%(4% + 2%×4)가 따로 적용 — 중과 제외 주택 여부는 case='법인 주택'으로 판정"
            if eff == "대도시 법인" and is_housing:
                J.append(_j("법인의 주택 유상취득", "해당", h12, "지방세법 제13조의2제1항제1호"))
                concl, formula, rate = "대도시 법인 중과(제13조제2항) 대상은 아니지만 법인의 주택 유상취득 중과 — 12%(4% + 2%×4)", "12%(4% + 2%×4)", 12.0
            elif eff == "대도시 법인" and is_housing is None:
                concl, formula = f"대도시 법인 중과 대상 아님(입력 사실 기준) — 제11조의 표준세율. {h12}", std
                check.append("취득 부동산이 유상거래로 취득하는 주택(제11조제1항제8호)인지(is_housing) — 주택이면 12%")
                if factory_open:
                    concl = factory_ask + concl.replace("(입력 사실 기준)", "", 1)
            elif eff == "대도시 법인":
                concl, formula, rate = "대도시 법인 중과 대상 아님(입력 사실 기준) — 제11조의 표준세율", std, sr
                if factory_open:
                    concl, rate = factory_ask + concl.replace("(입력 사실 기준)", "", 1), None
            elif eff == "본점·공장 신증설+대도시 법인":
                formula = f"{std} + 2%×2" + (f" = {_pct(sr + 4)}" if sr is not None else "")
                rate = sr + 4 if sr is not None else None
                concl = f"대도시 법인 중과는 아니고 본점·공장 신증설 중과(제13조제1항)만 — {formula}"
            elif is_housing and lux == "해당":
                formula, rate = "12%(제13조의2제1항제1호) + 2%×4 = 20%", 20.0
                J.append(_j("동시 적용", "해당", "법인의 주택 유상취득(제13조의2제1항제1호)과 제13조제5항이 함께 적용 — 그 세율에 중과기준세율의 400%를 더함"
                            + ("(대도시 공장 신설·증설이 아니면)" if factory_open else ""), "지방세법 제13조의2제3항"))
                concl = f"대도시 법인 중과(제13조제2항)는 아니지만 법인의 주택 유상취득 중과와 사치성재산 중과가 함께 — {formula}"
                recapture.append("제16조제1항제3호와 제13조의2제1항이 함께 적용되면 제13조의2제3항의 세율로 추징(제16조제6항제2호)")
                if factory_open:        # 공장 신설·증설이면 제13조제7항 단서와 제13조의2제3항이 함께 걸려 어느 쪽인지 정해지지 않는다
                    concl, rate = factory_ask + concl, None
            elif is_housing:        # 사치성재산 해당 여부가 정해지지 않음 — 아래에서 '확인 필요'로 바뀐다
                formula = "12%(제13조의2제1항제1호) + 2%×4 = 20%(사치성재산이 아니면 법인의 주택 유상취득 12%)"
                concl = f"대도시 법인 중과(제13조제2항)는 아님 — {formula}"
            else:
                formula = f"{std} + 2%×4" + (f" = {_pct(sr + 8)}" if sr is not None else "")
                rate = sr + 8 if sr is not None and is_housing is False else None
                concl = f"대도시 법인 중과는 아니고 사치성재산 중과(제13조제5항)만 — {formula}" + ("" if is_housing is False else ". 유상거래로 취득하는 주택이면 제13조의2제3항의 20%(is_housing)")
                if factory_open:        # 공장 신설·증설이면 제13조제7항(대도시 법인+사치성재산)이라 세율이 달라진다
                    concl, rate = factory_ask + concl, None
                if is_housing is None:
                    check.append("취득 부동산이 유상거래로 취득하는 주택(제11조제1항제8호)인지(is_housing) — 주택이면 법인 주택 중과와 함께 20%")
        elif applies is None:
            concl = "확인 필요 — 아래 확인 필요 사항을 채우면 다시 판정"
        elif eff == "대도시 법인" and is_housing:
            concl, formula, rate = "중과 대상(입력 사실 기준) — 주택이라 제13조의2제1항제1호 세율 12%(4% + 2%×4)", "12%(4% + 2%×4)", 12.0
        elif eff == "대도시 법인" and is_housing is None:
            formula = f"{std}×3 − 2%×2" + (f" = {_pct(sr * 3 - 4)}" if sr is not None else "")
            concl = f"중과 대상(입력 사실 기준) — {formula}. 유상거래로 취득하는 주택이면 12%(is_housing)"
            check.append("취득 부동산이 유상거래로 취득하는 주택(제11조제1항제8호)인지")
        elif eff == "대도시 법인":
            formula = f"{std}×3 − 2%×2" + (f" = {_pct(sr * 3 - 4)}" if sr is not None else "")
            rate = sr * 3 - 4 if sr is not None else None
            concl = f"중과 대상(입력 사실 기준) — {formula}"
        elif eff == "본점·공장 신증설+대도시 법인":
            formula = f"{std}×3" + (f" = {_pct(sr * 3)}" if sr is not None else "")
            rate = sr * 3 if sr is not None else None
            J.append(_j("동시 적용", "해당", "제13조제1항과 제2항이 함께 적용 — 높은 세율(제16조제5항)이 아니라 표준세율의 300%", "지방세법 제13조제6항"))
            concl = f"중과 대상(입력 사실 기준) — {formula}"
        else:
            if lux == "해당":
                J.append(_j("동시 적용", "해당", "제13조제2항과 제5항이 함께 적용 — 표준세율의 300% + 중과기준세율의 200%. 주택(제11조제1항제8호)이면 그 세율에 중과기준세율의 600%를 더한 세율", "지방세법 제13조제7항"))
            if is_housing:
                formula = ("주택: 제11조제1항제8호의 해당 세율 + 2%×6(제13조제7항 단서)" + (f" = {_pct(sr)} + 12% = {_pct(sr + 12)}" if sr is not None else "")
                           + " 또는 12% + 2%×4 = 20%(제13조의2제3항)")
                J.append(_j("세율 규정", "확인 필요", "법인이 유상거래로 취득하는 고급주택은 문언상 제13조제7항 단서와 제13조의2제3항에 모두 해당 — 두 규정 모두 제16조제5항에도 불구하고 적용한다고 정해 어느 쪽이 적용되는지 이 도구가 정하지 않음",
                            "지방세법 제13조제7항 단서, 제13조의2제3항"))
                check.append("법인의 고급주택 유상취득에 제13조제7항 단서와 제13조의2제3항 가운데 어느 세율을 적용하는지 — 행정안전부 해석·심판례로 확인(search_tribunal_decisions)")
                recapture.append("제16조제1항제3호와 제13조의2제1항이 함께 적용되면 제13조의2제3항의 세율로 추징(제16조제6항제2호)")
                concl = f"중과 대상(입력 사실 기준) — 세율은 확인 필요: {formula}"
            else:
                formula = f"{std}×3 + 2%×2" + (f" = {_pct(sr * 3 + 4)}" if sr is not None else "")
                rate = sr * 3 + 4 if sr is not None and is_housing is False else None
                concl = f"중과 대상(입력 사실 기준) — {formula}" + ("" if is_housing is False else ". 주택이면 해당 세율 + 2%×6(is_housing)")
                if is_housing is None:
                    check.append("취득 부동산이 유상거래로 취득하는 주택(제11조제1항제8호)인지")
        if lux == "확인":     # 사치성재산 해당 여부가 정해지지 않으면 세율을 확정하지 않는다
            rate = None
            concl = ("확인 필요 — 사치성재산에 해당하는지가 정해져야 판정" + (f". 해당하면 {concl.split(' — ', 1)[1]}" if applies is not None and " — " in concl else ""))
        elif lux == "삭제":
            concl += " (별장 중과는 2023.3.14. 삭제 — 사치성재산 가산 없음)"
        recapture.append("취득한 부동산이 대통령령으로 정하는 기간에 제13조제2항의 과세대상이 되면 그 세율로 추징(제16조제4항)")
        if combo1:
            recapture.append("제16조제1항제1호·제2호와 제4항이 함께 적용되면 높은 세율(제5항)이 아니라 제13조제6항의 세율(표준세율의 300%)로 추징(제16조제6항제1호)")
    elif case == "본점·공장 신증설":
        head_office()
        check.append("공장 신설·증설이 대도시(산업단지·유치지역·공업지역 제외)에서 이루어지거나 대도시 법인의 설립·설치·전입 5년 이내 취득이면 제13조제2항과 함께 적용돼 표준세율의 300%(제13조제6항) — case='본점·공장 신증설+대도시 법인'으로 판정")
        formula = f"{std} + 2%×2" + (f" = {_pct(sr + 4)}" if sr is not None else "")
        rate = sr + 4 if sr is not None else None
        concl = f"중과 대상(입력한 유형 기준) — {formula}"
    else:       # 사치성재산, 주택 중과+사치성재산
        lux = luxury()
        both = case == "주택 중과+사치성재산"
        if both:
            check.append(PRE_0710)
        if lux == "확인":
            concl = "확인 필요 — 아래 확인 필요 사항을 채우면 다시 판정"
        elif lux == "삭제" and both:
            formula = "제13조의2의 세율(12% 또는 8%)"
            concl = f"사치성재산 가산은 없음(별장 중과는 2023.3.14. 삭제) — {formula}만. 그 세율은 case='법인 주택'·'다주택'·'주택 무상취득'으로 판정"
        elif lux == "삭제":
            concl, formula, rate = "중과 대상 아님(입력 사실 기준) — 별장 중과는 2023.3.14. 삭제", std, sr
        elif not both:
            if luxury_kind in ("고급주택", "별장"):
                check.append("법인의 유상취득, 다주택 세대의 유상취득, 조정대상지역 무상취득 중과(제13조의2)에도 해당하면 그 세율 + 2%×4(제13조의2제3항) — case='주택 중과+사치성재산'으로 판정")
            formula = f"{std} + 2%×4" + (f" = {_pct(sr + 8)}" if sr is not None else "")
            rate = sr + 8 if sr is not None else None
            concl = f"중과 대상(입력 사실 기준) — {formula}"
        else:
            J.append(_j("동시 적용", "해당", "제13조의2제1항 또는 제2항의 세율(12% 또는 8%)과 제13조제5항이 함께 적용 — 그 세율에 중과기준세율의 400%를 더함", "지방세법 제13조의2제3항"))
            formula = "제13조의2의 세율(12% 또는 8%) + 2%×4 → 20% 또는 16%"
            concl = f"중과 대상(입력 사실 기준) — {formula}. 제13조의2의 세율은 case='법인 주택'·'다주택'·'주택 무상취득'으로 먼저 판정(그 판정이 중과 대상이 아니면 사치성재산 중과만)"
            recapture.append("제16조제1항제3호(5년 이내 고급주택 등이 됨)와 제13조의2제1항·제2항이 함께 적용되면 제13조의2제3항의 세율로 추징(제16조제6항제2호)")

    out = {"기준일": d.isoformat(), "적용 기준": APPLICATION, "유형": case, "결론": concl, "판정": J, "확인 필요": list(dict.fromkeys(check)),
           "세율": {"식": formula, "값": (_pct(rate) if rate is not None else None), "중과기준세율": "2%(지방세법 제6조제19호)",
                  "안내": ("표준세율(제11조·제12조)을 standard_rate로 넣으면 숫자로 계산 — 넣지 않으면 식만"
                         if sr is None and case not in ("법인 주택", "다주택", "주택 무상취득", "주택 중과+사치성재산") and formula and "표준세율" in formula else None)},
           "추징": recapture}
    if case in ("법인 주택", "다주택", "주택 무상취득", "주택 중과+사치성재산"):
        out["주택 수 판단"] = COUNT_RULES
    out.update({"계산 다음 단계": calc,
                "다음 단계": [f"law_article(law_name='지방세법', article='{'제13조의2' if case in ('법인 주택', '다주택', '주택 무상취득') else '제13조'}', as_of='{d:%Y%m%d}')로 취득일의 조문 확인"
                          + ("(제13조의2도 함께)" if case == "주택 중과+사치성재산" else ""),
                          "search_tribunal_decisions로 같은 쟁점의 조세심판원 결정례 확인", "감면이 걸리면 local_tax_relief_guide"],
                "한계": LIMITS, "확인 시행본": VERIFIED})
    return out
