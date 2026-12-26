"""국외전출세(거주자의 출국 시 납세의무) 요건 판정 — 소득세법 제118조의9, 시행령 제178조의8.

대조한 조문(법제처 연혁본, 2026-12-26): 법 제118조의9 — 2018.4.1.·2020.1.1.·2024.1.1.·2026.12.24.·2027.1.1. 시행본,
시행령 제178조의8 — 2018.4.1.·2020.1.1.·2026.12.24.·2027.1.1. 시행본, 시행령 제2조의2·제4조 — 2026.12.24. 시행본,
법률 제14389호(2016.12.20.) 부칙 제1조 단서·제9조, 법률 제21221호(2025.12.23.) 부칙 제1조제2호·제8조.
요건은 출국일로 가른다(두 부칙 모두 '거주자가 출국하는 경우부터'). 거주기간은 주소·거소 구간을 날짜로 세어 합계 연수로 바꿔
계산 MCP emigration_exit_tax의 residence_years_in_10으로 넘긴다.
"""
import calendar
from datetime import date, timedelta

from .periods import add_years
from .rows import row as _j

START = date(2018, 1, 1)        # 법률 제14389호 부칙 제1조 단서·제9조 — 2018.1.1. 이후 출국하는 경우부터
NEW = date(2027, 1, 1)          # 법률 제21221호 부칙 제1조제2호·제8조 — 국외주식등 포함 개정규정은 2027.1.1. 이후 출국분부터
LAST = date(2027, 12, 31)       # 대조한 시행본(2027.1.1.)과 계산 MCP가 받는 출국일의 끝
FOREIGN_FLOOR = 500_000_000     # 시행령 제178조의8제2항제1호(2027.1.1. 시행본) — 국외주식등 양도가액 합계 5억원 이하는 제외
FIVE_YEARS_MIN, FIVE_YEARS_MAX = 5 * 365, 5 * 366   # 합계 일수를 '5년'과 견줄 때 해의 길이에 따라 갈리는 폭
L = "소득세법"
REQ_BASIS = f"{L} 제118조의9제1항"
SHARES = {
    "2018": "제94조제1항제3호 주식등의 평가이익(양도소득으로 보아 계산, 2018 시행본 제118조의9제1항·제2항)",
    "2020": "제94조제1항제3호가목·나목, 같은 항 제4호다목·라목 주식등을 출국일에 양도한 것으로 봄(2020.1.1.~2026.12.31. 시행본 제118조의9제1항)",
    "2027": "제94조제1항제3호가목부터 다목까지(다목 국외주식등 포함), 같은 항 제4호다목·라목 주식등(국외전출자 주식등) — "
            "국외주식등 가운데 양도가액 합계 5억원 이하, 외국인근로자 소유분, 그 배우자·20세 이하 직계비속이 근로 시작 전에 취득한 것은 제외"
            "(2027.1.1. 시행본 제118조의9제1항, 시행령 제178조의8제2항)",
}
COUNTING = ("출국일 10년 전 같은 날부터 출국일까지(양 끝 포함)를 창으로 잡고, 주소 구간은 주소를 둔 날부터(시행령 제2조의2제1항제1호), "
            "거소 구간은 입국한 날의 다음 날부터 출국하는 날까지(시행령 제4조제1항) 세어 겹친 날은 한 번만 더한다. "
            "합계 연수 = 합계 일수 ÷ 365(소수 넷째 자리에서 버림, 10년을 넘지 않음)")
COUNTING_BASIS = (f"{L} 제118조의9제1항제1호('출국일 10년 전부터 출국일까지의 기간 중 국내에 주소나 거소를 둔 기간의 합계'), "
                  f"{L} 시행령 제2조의2제1항·제4조제1항·제2항")
VERIFIED = [
    f"{L} 제118조의9 — 2018.4.1. 시행본(평가이익 과세), 2020.1.1.·2024.1.1.·2026.12.24. 시행본(같은 문언), 2027.1.1. 시행본(국외주식등 포함, 대주주 판정에서 국외주식등 제외)",
    f"{L} 시행령 제178조의8 — 2018.4.1.·2020.1.1.·2026.12.24. 시행본(대주주 = 제167조의8제1항), 2027.1.1. 시행본(제2항 국외주식등 제외 신설)",
    f"{L} 시행령 제2조의2·제4조 — 2026.12.24. 시행본(제4조제1항은 개정 표시가 없어 2018년 이후 출국일에도 같은 문언으로 봄 — 추정)",
    "법률 제14389호(2016.12.20.) 부칙 제1조 단서·제9조, 법률 제16104호(2018.12.31.) 부칙 제1조·제13조제1항, 법률 제16834호(2019.12.31.) 부칙(제118조의9 적용례 없음), 법률 제21221호(2025.12.23.) 부칙 제1조제2호·제8조, 대통령령 제36129호(2026.2.27.) 부칙 제1조제1호",
]
ADDENDA = [
    {"부칙": "법률 제14389호 부칙 제1조 단서·제9조", "기준": "2018.1.1. 이후 거주자가 출국하는 경우부터", "내용": "제118조의9~제118조의18 신설(국외전출세)"},
    {"부칙": "법률 제16104호 부칙 제1조·제13조제1항", "기준": "2019.1.1. 이후 거주자가 출국하는 경우부터",
     "내용": "제118조의9제1항 개정 — 개정 문언은 2020.1.1. 시행본(제94조제1항제3호가목·나목, 같은 항 제4호다목·라목)과 같은 것으로 봄(추정)"},
    {"부칙": "법률 제21221호 부칙 제1조제2호·제8조", "기준": "2027.1.1. 이후 거주자가 출국하는 경우부터",
     "내용": "제118조의9~제118조의18 개정 — 국외주식등(제94조제1항제3호다목) 포함, 대주주 판정에서 국외주식등 제외"},
    {"부칙": "대통령령 제36129호 부칙 제1조제1호", "기준": "2027.1.1. 시행",
     "내용": "시행령 제178조의8 개정 — 제2항 국외주식등 제외(5억원 이하, 외국인근로자 소유분, 그 가족이 근로 시작 전 취득분) 신설"},
]
APPLICATION = "출국일(departure_date)로 시행본을 고른다 — 두 부칙 모두 '거주자가 출국하는 경우부터' 적용"
LIMITS = [
    "대주주 여부(출국일이 속하는 연도의 직전 연도 종료일 현재, 시행령 제167조의8제1항)는 넣은 값을 쓴다 — 지분율·시가총액 기준은 그해 시행령으로 확인",
    "주소·거소가 언제 생기고 끝났는지(생계를 같이하는 가족·자산·직업 등)는 판정하지 않는다 — 넣은 구간을 그대로 센다(거주자 여부는 residency_check)",
    "관광·질병 치료 등 명백히 일시적인 출국 기간을 거소 기간으로 보는 것(시행령 제4조제2항)은 판정하지 않는다 — 그런 출국이면 앞뒤 거소 구간을 이어서 한 구간으로 넣는다",
    "흩어진 구간의 합계 일수를 '5년'과 견주는 셈법은 법령에 없다 — 1,825일(365일×5) 미만은 미충족, 1,830일(366일×5) 이상은 충족으로 보고 그 사이는 확인 필요로 둔다",
    "2019년 출국분은 법률 제16104호(2019.1.1. 이후 출국분부터 개정 제118조의9제1항 적용)로 바뀐 문언을 2020.1.1. 시행본으로 대조했다 — 2019.1.1. 시행본 원문은 직접 보지 않음(법률 제16834호 부칙에 제118조의9 적용례가 없어 같은 문언으로 봄 — 추정)",
    "2018.1.1.~3.31. 출국분은 2018.4.1. 시행본 문언으로 본다 — 그 사이 시행본은 대조하지 않음(추정)",
    "세액·신고기한·납부유예·조정공제는 계산하지 않는다 — 계산 MCP emigration_exit_tax",
]


def _d(s, name):
    try:
        return date.fromisoformat(str(s)[:10])
    except (TypeError, ValueError):
        raise ValueError(f"{name}는 YYYY-MM-DD")


def _months_after(d, n):
    """d의 다음 날부터 n개월이 되는 날(국세기본법 제4조 → 민법 제157조 초일 불산입, 제160조: 기산일에 해당한 날의 전날,
    그 달에 해당일이 없으면 그 달 말일)."""
    start = d + timedelta(days=1)
    m = start.month - 1 + n
    y, m = start.year + m // 12, m % 12 + 1
    last = calendar.monthrange(y, m)[1]
    return date(y, m, last) if start.day > last else date(y, m, start.day) - timedelta(days=1)


def _years_end(first, n):
    """first(넣는 첫날)부터 n년이 되는 날 — 기산일에 해당한 날의 전날, 그 달에 해당일이 없으면(2월 29일) 그 달 말일(민법 제160조제2항·제3항)."""
    y = first.year + n
    if first.month == 2 and first.day == 29 and not calendar.isleap(y):
        return date(y, 2, 28)
    return date(y, first.month, first.day) - timedelta(days=1)


def residence_days(departure, periods):
    """출국일 10년 창 안의 주소·거소 날짜를 센다 → (창 첫날, 구간 표, 합계 일수)."""
    start, rows, days = _count(departure, periods)
    return start, rows, len(days)


def _count(departure, periods):
    start = add_years(departure, -10)
    days, rows = set(), []
    for i, p in enumerate(periods):
        if not isinstance(p, dict) or p.get("kind") not in ("주소", "거소") or not p.get("start"):
            raise ValueError(f"residence_periods[{i}]는 {{kind: 주소|거소, start: YYYY-MM-DD, end?: YYYY-MM-DD}}")
        a = _d(p["start"], f"residence_periods[{i}].start")
        b = _d(p["end"], f"residence_periods[{i}].end") if p.get("end") else departure
        if b < a:
            raise ValueError(f"residence_periods[{i}]의 end({b})가 start({a})보다 앞섬")
        first = a + timedelta(days=1) if p["kind"] == "거소" else a     # 거소는 입국한 날의 다음 날부터(시행령 제4조제1항)
        lo, hi = max(first, start), min(b, departure)
        n = (hi - lo).days + 1 if hi >= lo else 0
        rows.append({"구분": p["kind"], "넣은 구간": f"{a.isoformat()}~{b.isoformat()}", "센 구간": f"{lo.isoformat()}~{hi.isoformat()}" if n else "창 밖",
                     "일수": n})
        days.update(lo + timedelta(days=k) for k in range(n))
    return start, rows, days


def guide(departure_date=None, residence_periods=None, residence_years_in_10=None, major_shareholder=None,
          foreign_shares_value=None, foreign_worker=None, work_days_in_korea=None, work_end_date=None, daily_worker=None,
          family_of_foreign_worker_acquired_before_work=None):
    if departure_date is None:
        return {"요건": ["출국일 10년 전부터 출국일까지 국내에 주소나 거소를 둔 기간의 합계 5년 이상(제118조의9제1항제1호)",
                       "출국일이 속하는 연도의 직전 연도 종료일 현재 대주주(제118조의9제1항제2호, 시행령 제178조의8 → 제167조의8제1항)"],
                "대상 주식등": SHARES, "거주기간 셈법": COUNTING, "부칙별 적용 시점": ADDENDA, "적용 기준": APPLICATION,
                "안내": "departure_date와 residence_periods(또는 residence_years_in_10)·major_shareholder를 넣으면 요건별 판정과 계산 MCP 인자를 돌려줍니다.",
                "다음 단계": ["출국일과 주소·거소 구간을 넣어 다시 부름"], "한계": LIMITS, "확인 시행본": VERIFIED}
    try:
        d = _d(departure_date, "departure_date")
        if d > LAST:
            raise ValueError("departure_date는 2027-12-31까지 — 2027.1.1. 시행본까지만 대조")
        if residence_years_in_10 is not None and not 0 <= float(residence_years_in_10) <= 10:
            raise ValueError("residence_years_in_10은 0~10")
        win, rows_p, dayset = _count(d, residence_periods) if residence_periods else (add_years(d, -10), None, None)
        total = len(dayset) if dayset is not None else None
        wend = _d(work_end_date, "work_end_date") if work_end_date else None
        if work_days_in_korea is not None and (int(work_days_in_korea) < 0 or (total is not None and int(work_days_in_korea) > total)):
            raise ValueError(f"work_days_in_korea({work_days_in_korea})는 0 이상, 주소·거소 합계 일수({total}) 이하 — 창 안에서 국내 근로를 제공한 기간의 날수")
    except ValueError as e:
        return {"error": "입력 확인 필요", "문제": [str(e)]}

    J, check, args = [], [], {"departure_date": d.isoformat()}
    if d < START:
        J.append(_j("시행 시기", "해당 없음", f"출국일 {d} — 국외전출세는 2018.1.1. 이후 거주자가 출국하는 경우부터", "법률 제14389호 부칙 제1조 단서·제9조"))
        return {"출국일": d.isoformat(), "적용 기준": APPLICATION, "결론": "납세의무 없음 — 2018.1.1. 전 출국(국외전출세 시행 전)", "판정": J,
                "확인 필요": [], "다음 단계": ["국내주식 실제 양도는 양도소득세(제94조) — 계산 MCP capital_gains_tax"], "부칙별 적용 시점": ADDENDA,
                "한계": LIMITS, "확인 시행본": VERIFIED}
    era = "2027" if d >= NEW else "2020" if d >= date(2020, 1, 1) else "2018" if d < date(2019, 1, 1) else "2019"
    J.append(_j("시행 시기", "해당", f"출국일 {d} — " + ("2027.1.1. 이후 출국분(법률 제21221호 개정규정)" if era == "2027" else "2018.1.1. 이후 출국분"),
                "법률 제14389호 부칙 제1조 단서·제9조" + (", 법률 제21221호 부칙 제1조제2호·제8조" if era == "2027" else "")))

    # 1호 거주기간 — 날짜로 센 합계(넣었으면) 또는 넣은 연수
    calc = {"창": f"{win.isoformat()}~{d.isoformat()}", "셈법": COUNTING, "근거": COUNTING_BASIS}
    if total is not None:
        years = min(10.0, int(total / 365 * 10_000) / 10_000)
        calc |= {"구간별 일수": rows_p, "합계 일수": total, "합계 연수": years}
        if residence_years_in_10 is not None and abs(float(residence_years_in_10) - years) >= 0.01:
            check.append(f"넣은 residence_years_in_10({residence_years_in_10})과 구간으로 센 {years}년이 다름 — 구간으로 센 값을 씀")
        if total < FIVE_YEARS_MIN:
            v1, why = "미충족", f"합계 {total:,}일(약 {years}년) — 5년(1,825일) 미만"
        elif total >= FIVE_YEARS_MAX:
            v1, why = "충족", f"합계 {total:,}일(약 {years}년) — 5년 이상"
        elif max(dayset) - min(dayset) == timedelta(days=total - 1):    # 겹친 날을 합치면 끊김 없는 한 구간 — 역(曆)으로 5년을 셈
            lo, hi = min(dayset), max(dayset)
            five = _years_end(lo, 5)
            v1 = "충족" if hi >= five else "미충족"
            why = f"끊김 없는 한 구간 {lo}~{hi}({total:,}일) — 첫날부터 역으로 5년이 되는 날 {five}{'까지 채움' if v1 == '충족' else '에 못 미침'}"
        else:
            v1, why = "확인 필요", f"합계 {total:,}일 — 365일×5(1,825일) 이상 366일×5(1,830일) 미만이라 '5년'을 어떤 해 길이로 보느냐에 따라 갈림"
            check.append(f"흩어진 주소·거소 구간의 합계 {total:,}일을 '5년'과 견주는 셈법(일수 환산)을 법령이 정하지 않음 — 국세청 해석으로 확인한 뒤 "
                         f"계산 MCP residence_years_in_10에 넣기(5년으로 보면 5 이상, 아니면 5 미만)")
        if v1 != "확인 필요":
            # 계산 MCP는 5 이상이면 충족으로 본다 — 판정과 어긋나지 않게 넘김(역으로 센 판정이 일수 환산과 다를 때)
            args["residence_years_in_10"] = max(years, 5.0) if v1 == "충족" else min(years, 4.9999)
    elif residence_years_in_10 is not None:
        years = float(residence_years_in_10)
        args["residence_years_in_10"] = years
        v1, why = ("충족" if years >= 5 else "미충족"), f"넣은 합계 {years}년"
        check.append("거주기간은 넣은 연수를 그대로 씀 — residence_periods로 주소·거소 구간을 넣으면 날짜로 센다")
    else:
        v1, why = "확인 필요", "residence_periods(주소·거소 구간) 또는 residence_years_in_10이 필요"
        check.append("출국일 10년 전부터 출국일까지 국내에 주소·거소를 둔 구간(residence_periods)")
    if date(2018, 1, 1) <= d <= date(2018, 3, 31):
        check.append("2018.1.1.~3.31. 출국분 — 그 기간 시행본은 대조하지 않고 2018.4.1. 시행본 문언으로 봄(추정)")
    if d.month == 2 and d.day == 29:
        check.append(f"2월 29일 출국 — 10년 전 같은 날이 없어 창 첫날을 {win}로 잡음(3월 1일로 볼지는 확인)")
    J.append(_j("거주기간 5년(제118조의9제1항제1호)", v1, why, f"{REQ_BASIS}제1호, 시행령 제2조의2·제4조"))
    check.append("관광·질병 치료 등으로 명백하게 일시적인 출국 기간은 거소 기간으로 봄(시행령 제4조제2항) — 그 기간도 거소 구간으로 넣기, "
                 "재외동포의 일시적 입국 기간은 거소 기간으로 보지 않음(제4조제4항)")

    # 2호 대주주
    dd = date(d.year - 1, 12, 31)
    tail = " — 2027.1.1. 이후 출국분은 국외주식등(제94조제1항제3호다목)을 빼고 판정" if era == "2027" else ""
    if major_shareholder is None:
        v2, why2 = "확인 필요", f"{dd} 현재 시행령 제167조의8제1항 대주주인지 넣지 않음{tail}"
        check.append(f"{dd} 현재 대주주 여부(major_shareholder) — 그날 시행 중인 시행령 제167조의8제1항의 지분율·시가총액 기준{tail}")
    else:
        args["major_shareholder"] = bool(major_shareholder)
        v2, why2 = ("충족" if major_shareholder else "미충족"), f"{dd} 현재 대주주 {'예' if major_shareholder else '아님'}(넣은 값){tail}"
    J.append(_j("대주주(제118조의9제1항제2호)", v2, why2, f"{REQ_BASIS}제2호, 시행령 제178조의8" + ("제1항" if era == "2027" else "") + " → 제167조의8제1항"))

    # 대상 주식등 — 2027.1.1. 이후는 국외주식등 제외 사유
    if era == "2019":   # 법률 제16104호 부칙 제1조·제13조제1항: 개정 제118조의9제1항은 2019.1.1. 이후 출국분부터
        shares = SHARES["2020"].replace("(2020.1.1.~2026.12.31. 시행본 ", "(2019.1.1. 이후 출국분 — 법률 제16104호 개정, 2020.1.1. 시행본 문언으로 봄 — ")
        check.append("2019년 출국분 대상 주식등 — 2019.1.1. 시행본 원문은 대조하지 않고 2020.1.1. 시행본 문언으로 봄(법률 제16834호 부칙에 제118조의9 적용례 없음 — 추정)")
    else:
        shares = SHARES[era]
    if era == "2027":
        fw = _foreign_worker(d, total, foreign_worker, work_days_in_korea, wend, daily_worker, family_of_foreign_worker_acquired_before_work, J, check)
        if fw is not None:
            args["foreign_worker_exempt"] = fw
        if foreign_shares_value is None:
            check.append("국외주식등 5억원 이하 제외(시행령 제178조의8제2항제1호) — foreign_shares_value로 여기서 보거나, 계산 MCP holdings의 foreign 종목 출국일 시가 합계로 계산 MCP가 봄")
        else:
            out = foreign_shares_value <= FOREIGN_FLOOR
            J.append(_j("국외주식등 5억원 이하 제외(시행령 제178조의8제2항제1호)", "해당" if out else "해당 없음",
                        f"출국 당시 국외주식등 양도가액 합계 {foreign_shares_value:,}원 — 5억원 {'이하라 국외주식등은 대상에서 뺌' if out else '초과라 국외주식등도 대상'}",
                        f"{L} 시행령 제178조의8제2항제1호(2027.1.1. 시행본)"))
    elif foreign_worker or foreign_shares_value is not None:
        check.append("국외주식등·외국인근로자 제외는 2027.1.1. 이후 출국분부터 — 이 출국일에는 국외주식등이 대상 주식등이 아님")

    vals = [r["판정"] for r in J[1:3]]
    if "미충족" in vals:
        concl = "납세의무 없음(입력 사실 기준) — " + " · ".join(r["항목"] for r in J[1:3] if r["판정"] == "미충족") + " 미충족"
    elif all(v == "충족" for v in vals):
        concl = "국외전출세 납세의무 있음(입력 사실 기준) — 계산 MCP emigration_exit_tax로 세액"
    else:
        concl = "확인 필요 — 아래 사항을 채우면 다시 판정"

    nxt = {"도구": "계산 MCP emigration_exit_tax", "인자": args, "채울 인자": ["holdings"] + [k for k in ("residence_years_in_10", "major_shareholder") if k not in args]}
    dflt = ["holdings_reported=true", "unreported_face_value=0", "manager_reported=false"] + (["foreign_worker_exempt=false"] if "foreign_worker_exempt" not in args else [])
    nxt["기본값으로 계산되는 칸"] = dflt
    return {"출국일": d.isoformat(), "적용 기준": APPLICATION, "결론": concl, "판정": J, "거주기간 계산": calc, "대상 주식등": shares,
            "확인 필요": check, "계산 다음 단계": nxt,
            "다음 단계": [f"원문: law_article(law_name='소득세법', article='제118조의9', as_of='{d:%Y%m%d}')",
                      f"대주주 기준: law_article(law_name='소득세법 시행령', article='제167조의8', as_of='{dd:%Y%m%d}')",
                      "출국 당시 거주자인지: residency_check", "세액·신고기한·납부유예: 계산 MCP emigration_exit_tax"],
            "부칙별 적용 시점": ADDENDA, "한계": LIMITS, "확인 시행본": VERIFIED}


def _foreign_worker(d, total, foreign_worker, work_days, wend, daily, family_before, J, check):
    """시행령 제178조의8제2항제2호·제3호(2027.1.1. 시행본) — 외국인근로자 소유 국외주식등 제외. 정해지면 True/False, 모르면 None."""
    basis = f"{L} 시행령 제178조의8제2항제2호·제3호(2027.1.1. 시행본)"
    if family_before is True:   # 제3호 — 외국인근로자의 배우자·20세 이하 직계비속이 근로 시작 전에 취득한 것
        J.append(_j("외국인근로자 가족 국외주식등 제외(시행령 제178조의8제2항제3호)", "확인 필요",
                    "배우자·20세 이하 직계비속인 그 외국인근로자가 제2호 요건(거주기간의 80% 이상 국내 근로, 일용근로자 아님, 근로 종료일부터 6개월 안 출국)을 "
                    "갖췄는지는 이 도구가 그 근로자의 사실로 판정하지 않음 — 갖췄다면 근로 시작 전에 취득한 국외주식등만 대상에서 빠짐", basis))
        check.append("제3호: 그 외국인근로자가 제2호 요건을 갖췄는지(그 근로자의 주소·거소 기간과 근로 기간으로 따로 확인)")
        check.append("제3호로 빠지는 것은 근로 시작 전에 취득한 국외주식등뿐 — 국외주식등 전부가 그렇다면 계산 MCP foreign_worker_exempt=true, "
                     "일부만이면 foreign_worker_exempt=true로 넣으면 그 뒤 취득분까지 빠져 세액이 적게 나옴(계산 MCP 한 번으로 정확히 넣을 수 없음)")
        return None
    if foreign_worker is None:
        return None
    if not foreign_worker:
        J.append(_j("외국인근로자 국외주식등 제외(시행령 제178조의8제2항제2호)", "해당 없음", "외국인인 임원·사용인이 아님(넣은 값)", basis))
        return False
    miss, why = [], []
    if daily is True:
        J.append(_j("외국인근로자 국외주식등 제외(시행령 제178조의8제2항제2호)", "해당 없음", "일용근로자는 외국인근로자에서 제외", basis))
        return False
    if daily is None:
        miss.append("일용근로자인지(daily_worker)")
    if work_days is None or total is None:
        miss.append("국내 근로 제공 일수(work_days_in_korea)와 주소·거소 구간(residence_periods) — 거주기간의 80% 이상 근로인지")
        ratio = None
    else:
        ratio = 1 if total and int(work_days) * 5 >= total * 4 else 0     # 100분의 80 이상(정수로 비교), 주소·거소 0일이면 해당 없음
        pct = int(work_days) * 1000 // total / 10 if total else 0         # 표시도 버림(79.96%를 80.0%로 보이지 않게)
        why.append(f"근로 {int(work_days):,}일 ÷ 주소·거소 {total:,}일 = {pct}%")
    if wend is None:
        miss.append("국내 근로 제공이 끝난 날(work_end_date) — 그날부터 6개월 안에 출국했는지")
        in6 = None
    else:
        last6 = _months_after(wend, 6)
        in6 = d <= last6 if d >= wend else None
        if in6 is None:
            miss.append(f"출국일 {d}이 넣은 국내 근로 종료일 {wend}보다 앞섬 — 근로 제공이 끝난 날 확인")
            why.append(f"근로 종료 {wend}보다 출국 {d}이 앞섬")
        else:
            why.append(f"근로 종료 {wend} → 6개월이 되는 날 {last6}(국세기본법 제4조, 민법 제157조·제160조) → 출국 {d}: 6개월 {'안' if in6 else '뒤'}")
    if ratio == 0 or in6 is False:
        J.append(_j("외국인근로자 국외주식등 제외(시행령 제178조의8제2항제2호)", "해당 없음", "; ".join(why), basis))
        return False
    if miss:
        J.append(_j("외국인근로자 국외주식등 제외(시행령 제178조의8제2항제2호)", "확인 필요", "; ".join(why) or "사실 부족", basis))
        check.extend(miss)
        return None
    J.append(_j("외국인근로자 국외주식등 제외(시행령 제178조의8제2항제2호)", "해당", "; ".join(why) + " — 외국인근로자가 소유한 국외주식등은 대상에서 뺌", basis))
    return True
