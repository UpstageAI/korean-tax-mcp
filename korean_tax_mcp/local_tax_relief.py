"""지방세 감면 판정 — 생애최초 주택 구입 취득세 감면(지방세특례제한법 제36조의3)의 요건·감면액 한도·추징 사유와,
감면 전반에 걸리는 공통 규칙(최소납부 제177조의2, 추징 제178조, 중복 배제 제180조)을 돌려준다.

대조한 조문(법제처, 2026-12-25): 지방세특례제한법 제36조의3(2024.5.17.·2025.1.1.·2026.6.2. 시행본), 제177조의2(2025.1.1.·2026.6.2. 시행본),
제178조·제180조(2026.6.2. 시행본). 그 밖의 감면 조문(농업·산업단지·창업 등)은 다루지 않는다.
"""
from datetime import date

from .errors import input_error, out_of_scope
from .rows import row as _j, won as _won

DATE_MIN, DATE_MAX = date(2024, 5, 17), date(2026, 12, 31)
V2025, V2026 = date(2025, 1, 1), date(2026, 1, 1)
PRICE_CAP = 1_200_000_000
A = "지방세특례제한법 제36조의3"

VERIFIED = [
    "지방세특례제한법 제36조의3 — 2024.5.17. 시행본(감면 한도 200만원), 2025.1.1. 시행본(소형주택 300만원 신설, 추징 사유 3가지), 2026.6.2. 시행본(국민 한정·거주 목적·인구감소지역, 2028.12.31.까지, 추징은 3년 이내 매각·증여·다른 용도)",
    "지방세특례제한법 제177조의2 — 2025.1.1. 시행본, 2026.6.2. 시행본",
    "지방세특례제한법 제178조, 제180조 — 2026.6.2. 시행본",
]
LIMITS = [
    "2025.12.31. 개정(법률 제21309호 — 국민 한정, 거주 목적, 인구감소지역, 기한 2028.12.31., 추징 사유)은 2026.1.1. 시행(부칙 제1조), 제36조의3제1항은 시행 이후 납세의무 성립분부터(부칙 제5조제1항), 추징은 시행 전에 종전 제4항의 추징사유가 생긴 경우만 종전 규정(부칙 제5조제2항) — 문언은 2026.6.2. 시행본으로 대조했고 2026.1.1.~6.1. 사이 시행본은 대조하지 않음",
    "2024.5.17. 전 취득분(소득 요건·가액 요건이 달랐던 때 포함)은 다루지 않는다",
    "주택을 소유한 사실이 없는 것으로 보는 예외(제3항: 상속 지분 처분, 비도시지역 노후 단독주택, 20㎡ 이하, 시가표준액 100만원 이하, 전세사기피해주택 등)는 입력한 사실을 그대로 쓴다 — 세부 기준은 행정안전부 고시(제5항)",
    "생애최초 감면 밖의 감면(농업·중소기업·산업단지·임대주택 등)과 지방자치단체 감면조례는 다루지 않는다 — law_article·find_article로 조문 확인",
    "산출세액(제11조제1항제8호 세율 기준)은 계산하지 않는다 — 2025년 이후 취득분은 계산 MCP calc_acquisition_house",
]
COMMON = [
    {"규칙": "최소납부(감면 특례의 제한)", "내용": "취득세·재산세가 면제(감면율 100%)되는 경우에도 85% 감면율을 적용 — 취득세 산출세액 200만원 이하(1년 이내 같은 소유자·연접 부동산은 합산), 재산세 50만원 이하이거나 제외 조문의 감면이면 그대로 면제. "
                                "생애최초 감면 가운데 소형주택(제36조의3제1항제1호)은 제외 조문에 들어 있음", "근거": "지방세특례제한법 제177조의2제1항"},
    {"규칙": "감면된 취득세의 추징", "내용": "개별 조문에 따로 정한 것이 없으면, 정당한 사유 없이 취득일부터 1년이 지날 때까지 해당 용도로 직접 쓰지 않거나 직접 쓴 기간이 2년 미만인 상태에서 매각·증여·다른 용도로 쓰면 추징. "
                                "추징세액에는 이자상당액을 더해 납부(파산 등 부득이한 사유는 제외)", "근거": "지방세특례제한법 제178조"},
    {"규칙": "중복 특례의 배제", "내용": "같은 과세대상·같은 세목에 둘 이상의 특례가 걸리면 감면세액이 큰 것 하나만 적용(제66조제1항·제73조·제74조의2제1항·제92조·제92조의2는 다른 특례와 함께 적용)", "근거": "지방세특례제한법 제180조"},
]


def _recapture(d):
    if d >= V2026:
        return ["취득일부터 3년 이내에 매각·증여(배우자에게 지분을 매각·증여하는 것은 제외)하거나 다른 용도(임대 포함)로 쓰면 추징 — 임대인 지위를 승계했고 남은 임대차기간이 1년 이내면 그 임대차기간 만료일부터 3년(제36조의3제4항, 2026.6.2. 시행본)"]
    old = ["정당한 사유 없이 취득일부터 3개월 이내에 상시 거주(전입신고 후 계속 거주)를 시작하지 않으면 추징(제36조의3제4항제1호)",
           "취득일부터 3개월 이내에 주택(부속토지만 취득 포함)을 추가로 취득하면 추징 — 상속으로 인한 추가 취득은 제외(제2호)",
           "상시 거주한 기간이 3년 미만인 상태에서 매각·증여(배우자에게 지분을 매각·증여하는 것은 제외)하거나 다른 용도(임대 포함)로 쓰면 추징(제3호)"]
    # 법률 제21309호 부칙 제5조②: 시행(2026.1.1.) 전에 종전 제4항의 추징사유가 생긴 경우만 종전 규정 — 그 뒤 생긴 추징사유는 개정 제4항
    return ["2026.1.1. 전에 추징사유가 생긴 경우(종전 제36조의3제4항 — 법률 제21309호 부칙 제5조제2항): " + old[0]] + old[1:] + [
        "2026.1.1. 이후에 추징사유가 생기면 이 취득분에도 개정 제36조의3제4항이 적용 — 취득일부터 3년 이내에 매각·증여(배우자에게 지분을 매각·증여하는 것은 제외)하거나 다른 용도(임대 포함)로 쓰면 추징, "
        "임대인 지위를 승계했고 남은 임대차기간이 1년 이내면 그 임대차기간 만료일부터 3년(2026.6.2. 시행본 — 법률 제21309호 부칙 제5조제2항이 시행 전 발생 추징사유만 종전 규정으로 두므로 그 반대로 읽은 것)"] + (
        ["취득일부터 3개월 이내 전입·추가 취득 시한의 끝 무렵이 2026.1.1.에 걸치는 취득분 — 추징사유가 생긴 날(시한이 끝나는 날과 다를 수 있음)이 2026.1.1. 이후면 개정 제4항, 그 전이면 종전 제4항이니 그 날을 확인"] if d >= date(2025, 9, 30) else [])


def guide(acquisition_date=None, acquisition_price=None, no_prior_home=None, paid_transfer=None, minor=None, small_home=None,
          computed_tax=None, citizen=None, live_in=None):
    if acquisition_date is None:
        return {"다루는 감면": "생애최초 주택 구입 취득세 감면(지방세특례제한법 제36조의3)",
                "요건": ["취득일 현재 본인과 배우자가 주택을 소유한 사실이 없을 것", "취득당시가액 12억원 이하인 주택을 유상거래로 취득(부담부증여 제외)", "취득자가 미성년자가 아닐 것",
                       "2026.6.2. 시행본: 본인이 대한민국 국민이고 본인이 거주할 목적일 것"],
                "감면": "산출세액(제11조제1항제8호 세율 기준)에서 200만원까지 — 2025.1.1. 시행본부터 소형주택(전용 60㎡ 이하·3억원[수도권 6억원] 이하 공동주택[아파트 제외]·도시형 생활주택, 3억원[수도권 6억원] 이하 다가구주택의 전용 60㎡ 이하 호수 부분)은 300만원까지, 2026.6.2. 시행본부터는 인구감소지역에 있는 주택도 300만원까지. 제13조의2 중과세율은 적용하지 않음",
                "공통 규칙": COMMON, "안내": "acquisition_date(취득일)와 사실을 넣으면 요건별 판정과 감면 한도를 돌려줍니다.", "한계": LIMITS, "확인 시행본": VERIFIED}
    try:
        d = acquisition_date if isinstance(acquisition_date, date) else date.fromisoformat(str(acquisition_date))
    except ValueError:
        return input_error("acquisition_date는 YYYY-MM-DD")
    if not DATE_MIN <= d <= DATE_MAX:
        return out_of_scope(f"acquisition_date는 {DATE_MIN.isoformat()}~{DATE_MAX.isoformat()}(대조한 시행본 범위)")
    if acquisition_price is not None and acquisition_price <= 0:
        return input_error("acquisition_price는 0보다 큰 금액(원)")
    if computed_tax is not None and computed_tax < 0:
        return input_error("computed_tax는 0 이상(원) — 제11조제1항제8호 세율로 산출한 취득세액")

    J, check, fail = [], [], []
    b1 = f"{A}제1항"

    def req(name, value, ok, no, ask, basis=b1, bad=False):
        """value가 bad와 같으면 미충족."""
        if value is None:
            J.append(_j(name, "확인 필요", ask, basis)); check.append(ask)
        elif value == bad:
            J.append(_j(name, "미충족", no, basis)); fail.append(name)
        else:
            J.append(_j(name, "충족", ok, basis))

    req("주택 소유 사실 없음", no_prior_home, "본인과 배우자가 주택을 소유한 사실이 없다고 입력(제3항의 예외에 해당하는 경우 포함)", "본인 또는 배우자가 주택을 소유한 사실이 있다고 입력",
        "취득일 현재 본인과 배우자가 주택을 소유한 사실이 없는지 — 제3항의 예외(상속 지분 처분, 20㎡ 이하 등) 포함(no_prior_home)", f"{A}제1항·제3항")
    req("유상거래", paid_transfer, "유상거래로 취득한다고 입력", "유상거래가 아니거나 부담부증여라고 입력", "유상거래(부담부증여 제외)로 취득하는지(paid_transfer)")
    if acquisition_price is None:
        J.append(_j("취득당시가액", "확인 필요", "12억원 이하인지", b1)); check.append("주택의 취득당시가액(acquisition_price) — 12억원 이하인지")
    elif acquisition_price > PRICE_CAP:
        J.append(_j("취득당시가액", "미충족", f"{_won(acquisition_price)} — 12억원 초과", b1)); fail.append("취득당시가액")
    else:
        J.append(_j("취득당시가액", "충족", f"{_won(acquisition_price)} — 12억원 이하", b1))
    req("미성년자 아님", minor, "취득자가 미성년자가 아니라고 입력", "취득자가 미성년자라고 입력", "취득자가 미성년자인지(minor)", f"{A}제1항 단서", bad=True)
    if d >= V2026:
        req("대한민국 국민", citizen, "본인이 대한민국 국민이라고 입력", "본인이 대한민국 국민이 아니라고 입력", "본인이 대한민국 국민인지(citizen)", f"{b1}(2026.6.2. 시행본)")
        req("거주 목적", live_in, "본인이 거주할 목적이라고 입력", "본인이 거주할 목적이 아니라고 입력", "본인이 거주할 목적으로 취득하는지(live_in)", f"{b1}(2026.6.2. 시행본)")
        if d < date(2026, 6, 2):    # 부칙 제21309호 제5조①로 2026.1.1. 이후 취득분에 개정 제1항 — 그 사이 시행본 문언은 대조하지 않음
            check.append("2025.12.31. 개정 제36조의3제1항은 2026.1.1. 이후 납세의무 성립분부터 적용(법률 제21309호 부칙 제5조제1항) — 2026.1.1.~6.1. 시행본 문언은 대조하지 않았으니 law_article(law_name='지방세특례제한법', article='제36조의3', as_of=취득일)로 확인")

    # 감면 한도
    small_on = d >= V2025
    # 소형주택(제1항제1호 가~다목)은 취득당시가액 3억원(수도권 6억원) 이하 — 6억원을 넘으면 어느 지역이든 아님. 2026.6.2. 시행본의 인구감소지역 주택(라목)은 가액 기준이 없다
    over_small_cap = acquisition_price is not None and acquisition_price > 600_000_000
    if not fail and small_on and over_small_cap and d < V2026 and small_home is not False:
        J.append(_j("소형주택", "미충족", f"취득당시가액 {_won(acquisition_price)} — 수도권 기준 6억원도 넘어 소형주택(제1항제1호)이 아님. 한도는 200만원", f"{A}제1항제1호"))
        small_home = False
    elif not fail and small_on and over_small_cap and small_home is True:
        check.append("취득당시가액이 6억원을 넘어 가~다목의 소형주택은 아님 — 인구감소지역에 있는 주택(제1항제1호라목)인지 확인. 아니면 한도는 200만원")
    if fail:
        cap = cap_note = None
    elif not small_on:
        cap, cap_note = 2_000_000, "200만원(2024.5.17. 시행본 — 소형주택 300만원은 2025.1.1. 시행본부터)"
    elif small_home is True:
        cap, cap_note = 3_000_000, "300만원(소형주택, 제1항제1호)"
    elif small_home is False:
        cap, cap_note = 2_000_000, "200만원(제1항제2호)"
    else:
        cap, cap_note = None, "소형주택이면 300만원, 아니면 200만원"
        check.append("소형주택인지(small_home) — 전용 60㎡ 이하이고 취득당시가액 3억원(수도권 6억원) 이하인 공동주택(아파트 제외)·도시형 생활주택, 취득당시가액 3억원(수도권 6억원) 이하인 다가구주택(건축물대장에 호수별 전용면적이 구분 기재된 것 — 전용 60㎡ 이하인 호수 부분만)"
                     + (", 인구감소지역에 있는 주택" if d >= V2026 else ""))
    relief = None
    if cap is not None and computed_tax is not None:
        relief = {"산출세액": _won(computed_tax), "감면액": _won(min(computed_tax, cap)), "납부할 취득세": _won(max(computed_tax - cap, 0)),
                  "안내": "2인 이상이 공동으로 취득해도 그 주택의 총 감면액은 한도까지(제2항). 산출세액은 제11조제1항제8호 세율(1~3%) 기준이고 제13조의2 중과세율은 적용하지 않음"}

    pending = any(x["판정"] == "확인 필요" for x in J)
    if fail:
        concl = f"감면 대상 아님(입력 사실 기준) — {', '.join(fail)} 미충족"
        # 2025.12.31. 개정으로 생긴 요건만으로 탈락했으면 그 개정의 적용례 확인은 남긴다(결론이 바뀔 수 있음)
        only_new = d >= V2026 and set(fail) <= {"대한민국 국민", "거주 목적"}
        check = [c for c in check if "2025.12.31. 개정" in c] if only_new else []
        if only_new:
            concl += " — 2025.12.31. 개정으로 생긴 요건이라 이 취득일의 시행본 문언 확인"
    elif pending:
        concl = "확인 필요 — 아래 확인 필요 사항을 채우면 다시 판정" + (f". 요건을 갖추면 감면 한도는 {cap_note}" if cap_note else "")
    else:
        concl = f"감면 대상(입력 사실 기준) — 산출세액에서 {cap_note}까지 감면, 제13조의2 중과세율은 적용하지 않음"
    min_pay = None
    if not fail:
        if small_on and small_home is None:
            min_pay = ("소형주택(제36조의3제1항제1호)이면 최소납부 제외 조문이라 산출세액 300만원 이하까지 전액 면제(제177조의2제1항제2호), "
                       "아니면 면제되는 경우가 산출세액 200만원 이하일 때뿐이라 최소납부의 예외(제177조의2제1항제1호가목) — 다만 연부 취득은 매회 세액을, 1년 이내 같은 소유자·연접 부동산 취득은 각 세액을 합산해 200만원을 넘으면 예외가 아님")
        elif small_on and small_home is True:
            min_pay = "소형주택 감면(제36조의3제1항제1호)은 최소납부 제외 조문 — 산출세액 300만원 이하면 전액 면제(제177조의2제1항제2호)"
        else:
            min_pay = "면제되는 경우는 산출세액 200만원 이하일 때뿐이라 최소납부의 예외(취득세 200만원 이하, 제177조의2제1항제1호가목)에 해당. 다만 연부로 취득하면 매회 세액을, 1년 이내 같은 소유자에게서 취득하거나 연접한 부동산을 취득하면 각 세액을 합산해 200만원을 넘는지 봄 — 넘으면 85% 감면율이 적용됨"
    out = {"기준일": d.isoformat(), "적용 기준": "acquisition_date는 주택 취득일. 대조한 세 시행본(2024.5.17., 2025.1.1., 2026.6.2.)을 취득일로 가름", "감면": "생애최초 주택 구입 취득세 감면",
           "결론": concl, "판정": J, "확인 필요": list(dict.fromkeys(check)), "감면 한도": cap_note, "감면 계산": relief, "최소납부": min_pay,
           "추징": [] if fail else _recapture(d), "공통 규칙": COMMON,
           "계산 다음 단계": [] if fail or d.year < 2025 else [{
               "도구": "계산 MCP calc_acquisition_house", "용도": "감면을 반영한 취득세와 지방교육세·농어촌특별세" + (" — 요건이 모두 확인되면" if pending else ""),
               "인자": {"acquisition_date": d.isoformat(), "acquisition_type": "개인 주택 매매", "house_count": 1, "first_home_eligible": True,
                      **({"first_home_special": small_home} if small_home is not None else {}),
                      **({"acquisition_price": acquisition_price} if acquisition_price else {})},
               "채울 인자": ([] if acquisition_price else ["acquisition_price"]) + ([] if small_home is not None else ["first_home_special"]) + ["adjusted_area", "over_85sqm"]}],
           "다음 단계": [f"law_article(law_name='지방세특례제한법', article='제36조의3', as_of='{d:%Y%m%d}')로 취득일의 조문 확인", "다주택·법인 중과가 걸리면 acquisition_surcharge_guide"],
           "한계": LIMITS, "확인 시행본": VERIFIED}
    return out
