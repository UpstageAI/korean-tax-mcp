"""외국인 거주자의 과세 범위 판정 — 소득세법 제3조제1항 단서(과세기간 종료일 10년 전부터 국내 주소·거소 합계 5년 이하).

대조한 조문(법제처 연혁본, 2026-12-26):
- 소득세법 제3조 — 2016.1.25. 시행본(조회), 2026.12.24.·2027.1.1. 시행본: 제1항 단서가 같은 문언.
- 소득세법 제5조(과세기간 — 출국하면 1.1.~출국일), 시행령 제2조의2·제4조 — 2026.12.24. 시행본.
- 국제조세조정에 관한 법률 제54조 — 2021.1.1.·2024.1.1. 시행본(조회), 2026.12.24. 시행본. 2024.1.1. 시행본부터 '외국인 거주자'가
  제1호가목으로 따로 서고, 그 전(2021.1.1. 시행본 제54조제1호, 2020.1.1. 시행본 구 제34조제5항제1호)은 재외국민과 한 호에 묶여
  '해당 신고대상 연도 종료일 1년 전부터 국내에 거소를 둔 기간의 합계가 183일 이하인' 조건 뒤에 놓임.
- 국제조세조정에 관한 법률 제58조제1항 괄호(외국인 거주자 제외) — 2021.1.1. 시행본(조회, 해외현지법인·해외부동산), 2026.12.24.·2027.1.1. 시행본('이하 이 절에서 같다' — 해외신탁명세 포함).
기준은 과세기간(연도)이다. 해외금융계좌 신고 면제 판정에 쓰는 값은 계산 MCP overseas_account_reporting에 넘긴다.
"""
import math
from datetime import date, timedelta

from .exit_tax_requirements import _d, _years_end
from .periods import add_years
from .rows import row as _j

L = "소득세법"
LCITA = "국제조세조정에 관한 법률"
YEAR_MIN, YEAR_MAX = 2016, 2027
SPLIT_YEAR = 2024               # 제54조제1호가목으로 따로 선 시행본(2024.1.1.)의 해
NEW_LCITA_YEAR = 2021           # 법률 제17651호 전부개정(2021.1.1.) — 제53조~제58조 체계
SHORT_MAX, LONG_MIN = 1825, 1828   # 5년은 윤일 수에 따라 1,826일 또는 1,827일 — 1,825일 이하는 5년 미만, 1,828일 이상은 5년 초과
BASIS = f"{L} 제3조제1항 단서"

VERIFIED = [
    f"{L} 제3조 — 2016.1.25. 시행본(조회), 2026.12.24.·2027.1.1. 시행본 — 제1항 단서 같은 문언",
    f"{L} 제5조, 시행령 제2조의2·제4조 — 2026.12.24. 시행본",
    f"{LCITA} 제54조 — 2021.1.1.·2024.1.1. 시행본(조회), 2026.12.24. 시행본, 구 제34조 — 2020.1.1. 시행본(조회)",
    f"{LCITA} 제58조제1항 — 2021.1.1. 시행본(조회), 2026.12.24.·2027.1.1. 시행본",
]
LIMITS = [
    "외국인인지, 그 과세기간에 거주자인지는 넣은 값을 쓴다 — 거주자 판정은 residency_check",
    "소득이 국외에서 발생했는지(소득의 원천)는 판정하지 않는다 — domestic_source_income_guide",
    "국내로 송금된 돈이 국외 발생 소득에서 나온 것인지는 사실 판단이라 판정하지 않는다",
    "흩어진 구간의 합계가 1,826일·1,827일이면 '5년'을 어떤 해 길이로 보느냐에 따라 갈려 확인 필요로 둔다(끊김 없는 한 구간이면 역으로 셈)",
    "2016~2019년분의 해외금융계좌 면제 조문(구 제34조제5항제1호)은 2020.1.1. 시행본만 대조했다 — 그 전 시행본은 보지 않음",
    "사망한 해의 과세기간(제5조제2항 — 1.1.~사망일)은 받지 않는다",
    "제5조, 시행령 제2조의2·제4조제1항은 2026.12.24. 시행본 문언으로 본다(제5조·시행령 제4조제1항에는 개정 표시가 없고 시행령 제2조의2는 2015.2.3. 개정 — 그 전 시행본은 대조하지 않음, 추정)",
    "10년 창의 첫날은 과세기간 종료일의 10년 전 같은 날로 잡는다(국외전출세 판정 도구와 같은 셈 — 그 다음 날로 보는 셈과 하루 차이, 추정)",
    "2024.1.1. 시행본(제54조제1호가목)은 2024년분부터 적용한다고 본다 — 개정 부칙의 적용례를 대조하지 않아 2023년분(2024년 6월 신고)은 확인 필요로 둔다(추정)",
    "관광·질병 치료 등으로 명백하게 일시적인 출국 기간은 거소 기간으로 본다(시행령 제4조제2항) — 그 기간도 구간 안에 넣는다",
    "2022~2024년분의 제58조제1항 외국인 거주자 제외는 2021.1.1.·2026.12.24. 시행본이 같은 내용이라 같다고 본다(추정)",
    "재외동포가 관광·질병 치료 등으로 명백하게 일시적으로 입국한 기간은 거소 기간으로 보지 않는다(시행령 제4조제4항) — 그 기간은 구간에서 빼고 넣는다",
]


def _count(end, periods):
    start = add_years(end, -10)
    days, rows = set(), []
    for i, p in enumerate(periods):
        if not isinstance(p, dict) or p.get("kind") not in ("주소", "거소") or not p.get("start"):
            raise ValueError(f"residence_periods[{i}]는 {{kind: 주소|거소, start: YYYY-MM-DD, end?: YYYY-MM-DD}}")
        a = _d(p["start"], f"residence_periods[{i}].start")
        b = _d(p["end"], f"residence_periods[{i}].end") if p.get("end") else end
        if b < a:
            raise ValueError(f"residence_periods[{i}]의 end({b})가 start({a})보다 앞섬")
        first = a + timedelta(days=1) if p["kind"] == "거소" else a     # 거소는 입국한 날의 다음 날부터(시행령 제4조제1항)
        lo, hi = max(first, start), min(b, end)
        n = (hi - lo).days + 1 if hi >= lo else 0
        rows.append({"구분": p["kind"], "넣은 구간": f"{a.isoformat()}~{b.isoformat()}", "센 구간": f"{lo.isoformat()}~{hi.isoformat()}" if n else "창 밖",
                     "일수": n})
        days.update(lo + timedelta(days=k) for k in range(n))
    return start, rows, days


def _account_exemption(year, short):
    """해외금융계좌 신고 면제 — 외국인 거주자 부분만. → (판정, 사유, 근거)."""
    if not short:
        return "해당 없음", "제3조제1항 단서의 외국인 거주자가 아님 — 외국인이라는 이유만으로는 면제되지 않음(다른 면제 사유는 offshore_case_guide)", \
               f"{LCITA} 제54조" if year >= NEW_LCITA_YEAR else f"구 {LCITA} 제34조제5항"
    if year >= SPLIT_YEAR:
        return "면제", "제3조제1항 단서에 따른 외국인 거주자 — 해외금융계좌 신고의무 면제", f"{LCITA} 제54조제1호가목(2024.1.1. 시행본부터)"
    art = f"{LCITA} 제54조제1호(2021.1.1. 시행본)" if year >= NEW_LCITA_YEAR else f"구 {LCITA} 제34조제5항제1호(2020.1.1. 시행본)"
    return "확인 필요", (f"{year}년분 조문은 외국인 거주자와 재외국민을 한 호에 묶고 '신고대상 연도 종료일 1년 전부터 국내 거소 합계 183일 이하인' 조건을 붙임 — "
                        "이 조건이 외국인 거주자에게도 걸리는지 문언으로 갈림: 걸리지 않으면 면제, 걸리면 그 183일 조건까지 채워야 면제(2024.1.1. 시행본은 가목으로 나눠 조건 없이 면제)"
                        + ("" if year >= NEW_LCITA_YEAR else f" — {year}년분 시행본은 보지 않고 2020.1.1. 시행본 문언으로 적음" if year < 2020 else "")), art


def guide(tax_year=None, foreigner=None, resident=None, residence_periods=None, residence_years_in_10=None, departure_date=None):
    if tax_year is None:
        return {"요건": [f"외국인 거주자({L} 제1조의2 거주자이면서 외국인)",
                       f"과세기간 종료일 10년 전부터 국내에 주소나 거소를 둔 기간의 합계가 5년 이하({BASIS})"],
                "효과": "국외에서 발생한 소득은 국내에서 지급되거나 국내로 송금된 것만 과세, 국내에서 발생한 소득은 모두 과세",
                "함께 바뀌는 것": [f"해외금융계좌 신고 면제({LCITA} 제54조제1호가목 — 2024.1.1. 시행본부터 따로 섬)",
                              f"해외현지법인·해외부동산·해외신탁 자료 제출 의무자에서 제외({LCITA} 제58조제1항 괄호)"],
                "적용 기준": "과세기간(tax_year)의 종료일로 10년 창을 잡는다 — 출국해 비거주자가 된 해는 출국일이 종료일(제5조제3항)",
                "안내": "tax_year와 foreigner·resident, residence_periods(또는 residence_years_in_10)를 넣으면 판정과 계산 MCP 인자를 돌려줍니다.",
                "다음 단계": ["과세기간·주소·거소 구간을 넣어 다시 부름"], "한계": LIMITS, "확인 시행본": VERIFIED}
    try:
        year = int(tax_year)
        if not YEAR_MIN <= year <= YEAR_MAX:
            raise ValueError(f"tax_year는 {YEAR_MIN}~{YEAR_MAX}")
        end = date(year, 12, 31)
        if departure_date:
            dep = _d(departure_date, "departure_date")
            if dep.year != year:
                raise ValueError(f"departure_date({dep})는 tax_year({year}) 안의 날 — 그해에 출국해 비거주자가 된 경우만")
            end = dep
        if residence_years_in_10 is not None and not 0 <= float(residence_years_in_10) <= 10:
            raise ValueError("residence_years_in_10은 0~10")
        win, rows_p, dayset = _count(end, residence_periods) if residence_periods else (add_years(end, -10), None, None)
    except (TypeError, ValueError) as e:
        return {"error": "입력 확인 필요", "문제": [str(e)]}

    J, check = [], []
    J.append(_j("외국인", "확인 필요" if foreigner is None else "해당" if foreigner else "해당 없음",
                "foreigner를 넣지 않음" if foreigner is None else "외국인(넣은 값)" if foreigner else "대한민국 국민(넣은 값) — 단서는 외국인만", BASIS))
    J.append(_j("그 과세기간 거주자", "확인 필요" if resident is None else "해당" if resident else "해당 없음",
                "resident를 넣지 않음" if resident is None else "거주자(넣은 값)" if resident else f"비거주자(넣은 값) — 국내원천소득만 과세({L} 제3조제2항)",
                f"{L} 제1조의2, 제3조"))
    if foreigner is None:
        check.append("외국인인지(foreigner)")
    if resident is None:
        check.append("그 과세기간에 거주자인지(resident) — residency_check")

    calc = {"창": f"{win.isoformat()}~{end.isoformat()}",
            "셈법": "과세기간 종료일 10년 전 같은 날부터 종료일까지를 창으로 잡고, 주소는 둔 날부터(시행령 제2조의2제1항제1호), 거소는 입국한 날의 다음 날부터(시행령 제4조제1항) 세어 겹친 날은 한 번만 더함",
            "근거": f"{BASIS}, {L} 제5조, 시행령 제2조의2·제4조"}
    years = None
    if dayset is not None:
        total = len(dayset)
        years = min(10.0, int(total / 365 * 10_000) / 10_000)
        calc |= {"구간별 일수": rows_p, "합계 일수": total, "합계 연수": years}
        if residence_years_in_10 is not None and abs(float(residence_years_in_10) - years) >= 0.01:
            check.append(f"넣은 residence_years_in_10({residence_years_in_10})과 구간으로 센 {years}년이 다름 — 구간으로 센 값을 씀")
        if total <= SHORT_MAX:
            v, why = "해당", f"합계 {total:,}일 — 5년(1,826일 이상) 미만"
        elif total >= LONG_MIN:
            v, why = "해당 없음", f"합계 {total:,}일 — 5년(많아야 1,827일) 초과"
        elif max(dayset) - min(dayset) == timedelta(days=total - 1):
            lo, hi = min(dayset), max(dayset)
            five = _years_end(lo, 5)
            v = "해당" if hi <= five else "해당 없음"
            why = f"끊김 없는 한 구간 {lo}~{hi}({total:,}일) — 첫날부터 5년이 되는 날 {five}" + ("을 넘지 않아 5년 이하" if v == "해당" else "을 넘어 5년 초과")
        else:
            v, why = "확인 필요", f"합계 {total:,}일 — 흩어진 구간의 합계가 5년(1,826일·1,827일)에 걸려 해 길이에 따라 갈림"
            check.append("흩어진 구간의 합계를 '5년'과 견주는 셈법을 법령이 정하지 않음 — 국세청 해석으로 확인")
    elif residence_years_in_10 is not None:
        years = float(residence_years_in_10)
        v, why = ("해당" if years <= 5 else "해당 없음"), f"넣은 합계 {years}년"
        check.append("거주기간은 넣은 연수를 그대로 씀 — residence_periods로 구간을 넣으면 날짜로 센다")
    else:
        v, why = "확인 필요", "residence_periods(주소·거소 구간) 또는 residence_years_in_10이 필요"
        check.append(f"과세기간 종료일({end}) 10년 전부터 국내에 주소·거소를 둔 구간(residence_periods)")
    J.append(_j("10년 중 국내 주소·거소 합계 5년 이하", v, why, f"{BASIS}, 시행령 제2조의2·제4조"))

    if resident is False:
        concl, scope = "비거주자 — 국내원천소득만 과세", f"국내원천소득(제119조)만 과세({L} 제3조제2항)"
    elif foreigner is False and resident:
        concl, scope = "거주자(국민) — 모든 소득 과세", f"국내외 모든 소득 과세({L} 제3조제1항 본문)"
    elif resident and foreigner and v == "해당":
        concl = "외국인 단기 거주자 — 국외 발생 소득은 국내 지급·송금분만 과세"
        scope = (f"국내에서 발생한 소득은 모두, 국외에서 발생한 소득은 국내에서 지급되거나 국내로 송금된 것만 과세({BASIS}) — "
                 "국내에서 근로를 제공하고 국외 회사에서 받은 급여가 '국외에서 발생한 소득'인지는 원천 판정 몫 — 비거주자 국내원천 근로소득을 '국내에서 제공하는 근로'의 대가로 정한 제119조제7호를 참고해 원천부터 확인")
    elif resident and foreigner and v == "해당 없음":
        concl, scope = "외국인 거주자(10년 중 5년 초과) — 모든 소득 과세", f"국내외 모든 소득 과세({L} 제3조제1항 본문 — 단서의 5년 이하가 아님)"
    else:
        concl, scope = "확인 필요 — 아래 사항을 채우면 다시 판정", "판정 전"

    short = bool(resident and foreigner and v == "해당")
    decided = bool(resident and foreigner and v in ("해당", "해당 없음"))
    notes = []
    if decided:
        a_v, a_why, a_basis = _account_exemption(year, short)
        notes.append(_j("해외금융계좌 신고 면제(외국인 거주자)", a_v, a_why, a_basis))
        if a_v == "확인 필요":
            check.append(f"{year}년분 해외금융계좌 신고 면제 — 외국인 거주자에게도 '1년 전부터 국내 거소 183일 이하' 조건이 걸리는지 그해 조문·해석으로 확인")
        if year >= NEW_LCITA_YEAR:
            what = "해외현지법인·해외부동산·해외신탁" if year >= 2025 else "해외현지법인·해외부동산"
            est = " — 2022~2024년분은 2021.1.1.·2026.12.24. 시행본이 같은 내용이라 같다고 봄(추정)" if 2022 <= year <= 2024 else ""
            notes.append(_j(f"{what} 자료 제출", "의무자 아님" if short else "해당 없음",
                            "외국인 거주자는 자료 제출 의무를 지는 '거주자'에서 빠짐" if short else "외국인 거주자가 아니라 일반 거주자와 같은 기준(offshore_case_guide)",
                            f"{LCITA} 제58조제1항 괄호(" + ("2026.12.24. 시행본 — '이하 이 절에서 같다'로 해외신탁명세도, 해외신탁명세는 2025.1.1. 이후 개시 과세기간부터(법률 제19928호 부칙 제3조)" if year >= 2025 else "2021.1.1. 시행본") + ")" + est))
        else:
            notes.append(_j("해외현지법인·해외부동산 자료 제출", "확인 필요", f"{year}년분은 국제조세조정에 관한 법률 전부개정(2021.1.1.) 전 조문 — 외국인 거주자 제외 여부를 그해 조문으로 확인",
                            "offshore_case_guide"))
    notes.append(_j("국외자산 양도", "참고", "국외 부동산·국외주식 양도의 납세의무는 '양도일까지 계속 5년 이상 국내 주소·거소'로 따로 가름(제118조의2)",
                    "foreign_asset_transfer_guide"))

    out = {"과세기간": f"{year}.1.1.~{end.isoformat()}", "적용 기준": "과세기간 종료일로 10년 창을 잡음(출국한 해는 출국일, 제5조제3항)",
           "결론": concl, "과세 범위": scope, "판정": J, "거주기간 계산": calc, "함께 볼 것": notes, "확인 필요": check}
    if decided and year >= SPLIT_YEAR and years is not None:
        n = int(years) if short else max(6, math.ceil(years))
        out["계산 다음 단계"] = {"도구": "계산 MCP overseas_account_reporting",
                                "인자": {"year": year, "holder": "거주자", "foreigner_resident_years_in_korea_last10": min(n, 10)},
                                "채울 인자": ["month_end_totals_krw"],
                                "안내": "연수는 판정과 맞춘 정수(5년 이하면 넘지 않게 내림, 초과면 6 이상으로 올림) — 월말 잔액은 month_end_totals_krw 또는 accounts"}
    out |= {"다음 단계": [f"원문: law_article(law_name='소득세법', article='제3조', as_of='{end:%Y%m%d}')", "거주자인지: residency_check",
                      "소득의 원천: domestic_source_income_guide", "해외 자산 신고 전체: offshore_case_guide"],
            "한계": LIMITS, "확인 시행본": VERIFIED}
    return out
