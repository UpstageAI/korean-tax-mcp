"""기간·기한 셈 — 판정 도구가 함께 쓰는 날짜 계산.

이름에 첫날(초일)을 넣어 세는지를 적는다. 세법의 "n년 이상 보유"처럼 취득일을 넣어 세는 기간과,
"~한 날부터 n년 이내"처럼 민법 제157조에 따라 다음 날부터 세는 기간은 말일이 하루 다르다.
계산 MCP(korean-tax-calc-mcp)의 add_years·period_last_day·held_years와 뜻을 맞춘 이름이다(코드는 따로 둔다).
"""
import datetime as _dt
import json
from calendar import monthrange
from pathlib import Path

_CALENDAR = json.loads((Path(__file__).with_name("data") / "appeal_holidays.json").read_text(encoding="utf-8"))
# 관공서의 공휴일에 관한 규정에 따른 연도별 공휴일(표가 있는 해만)
HOLIDAYS = {
    int(year): {_dt.date.fromisoformat(f"{year}-{day}") for day in days}
    for year, days in _CALENDAR["연도"].items()
}


# ── 기한 말일이 쉬는 날일 때의 달력 — 판정 도구가 모두 여기 한 곳에서 읽는다 ──
# 표(data/kr_holidays.json, 2016~2027)는 계산 MCP(korean-tax-calc-mcp)의 공휴일표와 같은 파일이다.
_KR = json.loads((Path(__file__).with_name("data") / "kr_holidays.json").read_text(encoding="utf-8"))
KR_TABLE_RANGE = tuple(_KR["범위"])
KR_HOLIDAYS = {_dt.date.fromisoformat(e["날짜"]): f"{e['이름']}({e['구분']})" for rows in _KR["공휴일"].values() for e in rows}
_FIXED = {(1, 1): "1월 1일", (3, 1): "3·1절", (5, 5): "어린이날", (6, 6): "현충일", (8, 15): "광복절", (10, 3): "개천절", (12, 25): "기독탄신일"}
# 토·일요일과 겹치면 대체공휴일이 생기는 날짜 고정 공휴일(관공서의 공휴일에 관한 규정 제3조제1항제1호 — 국경일, 노동절, 어린이날, 기독탄신일)
_SUBSTITUTED = {(3, 1), (5, 1), (5, 5), (7, 17), (8, 15), (10, 3), (10, 9), (12, 25)}


def in_holiday_table(d):
    return KR_TABLE_RANGE[0] <= d.year <= KR_TABLE_RANGE[1]


def _fixed_holidays(year):
    """표 밖의 해 — 날짜가 고정된 공휴일만. 한글날은 2013년부터, 노동절·제헌절은 2026년부터 공휴일이다."""
    fixed = dict(_FIXED)
    if year >= 2013:
        fixed[(10, 9)] = "한글날"
    if year >= 2026:
        fixed[(5, 1)] = "노동절"
        fixed[(7, 17)] = "제헌절"
    return fixed


def _outside_table_holidays(year):
    """표 밖의 해의 공휴일 — 날짜 고정 공휴일과, 표 뒤의 해(2028년~)는 그 공휴일이 토·일요일과 겹칠 때의 대체공휴일.
    설·추석·부처님 오신 날과 그 대체공휴일, 선거일, 임시공휴일은 알 수 없어 넣지 않는다."""
    days = {_dt.date(year, m, d): name + "(공휴일)" for (m, d), name in _fixed_holidays(year).items()}
    if year > KR_TABLE_RANGE[1]:
        for (m, d) in sorted(_SUBSTITUTED):
            day = _dt.date(year, m, d)
            if day in days and day.weekday() >= 5:
                sub = day + _dt.timedelta(days=1)
                while sub.weekday() >= 5 or sub in days:      # 다음의 첫 번째 비공휴일(토요일이면 그다음 — 제3조제3항)
                    sub += _dt.timedelta(days=1)
                days[sub] = days[day].replace("(공휴일)", "") + " 대체공휴일(대체공휴일)"
    return days


def closed_reason(d, labor_day=True, extra=()):
    """d가 기한을 다음 날로 넘기는 날이면 그 사유, 아니면 None.
    labor_day=True: 국세기본법 제5조제1항(토·일요일, 공휴일·대체공휴일, 노동절 — 노동절은 모든 해).
    labor_day=False: 민법 제161조(토요일·공휴일 — 노동절은 공휴일이 된 2026년부터)."""
    if d.weekday() == 5:
        return "토요일"
    if d.weekday() == 6:
        return "일요일"
    if d in extra:
        return "입력한 공휴일"
    name = KR_HOLIDAYS.get(d) if in_holiday_table(d) else _outside_table_holidays(d.year).get(d)
    if name:
        return name
    if labor_day and (d.month, d.day) == (5, 1):
        return "노동절" if d >= _dt.date(2025, 11, 11) else "근로자의 날"
    return None


def roll_deadline(d, labor_day=True, extra=()):
    """기한이 쉬는 날이면 그 다음 날(반복). (넘긴 날, 건너뛴 날과 사유 목록, 공휴일표 밖이라 다 확인하지 못한 연도 목록)."""
    extra = set(extra)
    skipped, outside, day = [], set(), d
    while True:
        if not in_holiday_table(day):
            outside.add(day.year)
        why = closed_reason(day, labor_day, extra)
        if not why:
            return day, skipped, sorted(outside)
        skipped.append((day, why))
        day += _dt.timedelta(days=1)


HOLIDAY_TABLE_NOTE = ("공휴일표({}~{}년) 밖의 해 — 토·일요일, 날짜가 고정된 공휴일과 그 대체공휴일만 반영했고 설·추석·부처님 오신 날과 그 대체공휴일, "
                      "선거일, 임시공휴일은 확인하지 못했습니다.").format(*KR_TABLE_RANGE)


def add_years(d, n):
    """d의 n년 뒤 같은 날(2월 29일이고 그해에 없으면 2월 28일).
    '~한 날부터 n년'처럼 첫날을 빼고 세는 기간(초일 불산입)의 말일이다."""
    try:
        return d.replace(year=d.year + n)
    except ValueError:      # 2월 29일
        return d.replace(year=d.year + n, day=28)


def last_day_after_months(anchor: _dt.date, months: int) -> _dt.date:
    """초일 불산입 — 다음 날부터 n개월을 세어 해당일 전날, 해당일이 없으면 그 달 말일.
    국세기본법 제4조 → 민법 제157조(초일 불산입)·제160조(기산일에 해당한 날의 전날, 그 달에 해당일이 없으면 그 달 말일)."""
    start = anchor + _dt.timedelta(days=1)
    year, month = divmod(start.year * 12 + start.month - 1 + months, 12)
    month += 1
    last = monthrange(year, month)[1]
    if start.day > last:
        return _dt.date(year, month, last)
    return _dt.date(year, month, start.day) - _dt.timedelta(days=1)


def last_day_counting_first_day(start, n):
    """start를 넣어 세어(초일 산입) n년이 되는 날 — start의 n년 뒤 같은 날의 전날(해당일이 없으면 그 달 말일).
    보유기간·거주기간처럼 '취득일부터 양도일까지'로 세는 기간에 쓴다."""
    d = add_years(start, n)
    return d - _dt.timedelta(days=1) if d.day == start.day else d


def reached_counting_first_day(start, end, n):
    """start(취득일·전입일)를 넣어 세어 end에 n년이 찼는지."""
    return end >= last_day_counting_first_day(start, n)


def next_open_day(day, closed):
    """day가 쉬는 날이면 쉬지 않는 첫날까지 미룬다(기한의 말일이 휴일일 때 — 민법 제161조, 국세기본법 제5조).
    어느 날이 쉬는 날인지는 규정마다 달라 closed(날짜) 함수로 받는다."""
    while closed(day):
        day += _dt.timedelta(days=1)
    return day


def iso_date_or_problem(v, name, problems):
    """YYYY-MM-DD를 날짜로. 없으면(None) None, 형식이 틀리면 problems에 '이름=값 — YYYY-MM-DD'를 적고 None."""
    if v is None:
        return None
    try:
        return _dt.date.fromisoformat(str(v))
    except ValueError:
        problems.append(f"{name}={v!r} — YYYY-MM-DD")
        return None


def iso_text_or_problem(s, name, problems):
    """YYYY-MM-DD 문자열을 날짜로. 없으면(None) None, 문자열이 아니거나 형식이 틀리면 problems에 '이름 — YYYY-MM-DD'를 적고 None."""
    if s is None:
        return None
    try:
        return _dt.date.fromisoformat(s)
    except (TypeError, ValueError):
        problems.append(f"{name} — YYYY-MM-DD")
        return None


def dotted_date(s):
    """'2024-03-01'·'2024.3.1.' 꼴이나 날짜 객체를 날짜로(형식이 틀리면 ValueError)."""
    if isinstance(s, _dt.date):
        return s
    y, m, d = (int(x) for x in str(s).strip().replace(".", "-").split("-")[:3])
    return _dt.date(y, m, d)


def iso_date_or_none(s):
    """날짜 객체는 그대로 두고 ISO 문자열을 읽는다. 읽을 수 없으면 None."""
    if isinstance(s, _dt.date):
        return s
    try:
        return _dt.date.fromisoformat(str(s))
    except ValueError:
        return None


def iso_date_prefix(s, name):
    """앞 10글자를 날짜로 읽고, 틀리면 입력 이름을 담아 오류를 낸다."""
    try:
        return _dt.date.fromisoformat(str(s)[:10])
    except (TypeError, ValueError):
        raise ValueError(f"{name}는 YYYY-MM-DD")


def residence_period_dates(period, index, end):
    """주소·거소 한 구간의 입력 시작일, 종료일, 일수에 넣는 첫날을 돌려준다."""
    if not isinstance(period, dict) or period.get("kind") not in ("주소", "거소") or not period.get("start"):
        raise ValueError(f"residence_periods[{index}]는 {{kind: 주소|거소, start: YYYY-MM-DD, end?: YYYY-MM-DD}}")
    start = iso_date_prefix(period["start"], f"residence_periods[{index}].start")
    stop = iso_date_prefix(period["end"], f"residence_periods[{index}].end") if period.get("end") else end
    if stop < start:
        raise ValueError(f"residence_periods[{index}]의 end({stop})가 start({start})보다 앞섬")
    # 거소는 입국한 날의 다음 날부터 센다(소득세법 시행령 제4조제1항).
    first = start + _dt.timedelta(days=1) if period["kind"] == "거소" else start
    return start, stop, first


def residence_days_in_ten_years(end, periods):
    """기준일로 끝나는 10년 동안의 주소·거소를 세어 창 첫날, 구간 표, 겹침을 뺀 날짜 집합을 돌려준다."""
    window_start = add_years(end, -10)
    days, rows = set(), []
    for i, period in enumerate(periods):
        start, stop, first = residence_period_dates(period, i, end)
        lo, hi = max(first, window_start), min(stop, end)
        count = (hi - lo).days + 1 if hi >= lo else 0
        rows.append({
            "구분": period["kind"],
            "넣은 구간": f"{start.isoformat()}~{stop.isoformat()}",
            "센 구간": f"{lo.isoformat()}~{hi.isoformat()}" if count else "창 밖",
            "일수": count,
        })
        days.update(lo + _dt.timedelta(days=k) for k in range(count))
    return window_start, rows, days
