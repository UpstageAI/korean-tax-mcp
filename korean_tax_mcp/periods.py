"""기간·기한 셈 — 판정 도구가 함께 쓰는 날짜 계산.

이름에 첫날(초일)을 넣어 세는지를 적는다. 세법의 "n년 이상 보유"처럼 취득일을 넣어 세는 기간과,
"~한 날부터 n년 이내"처럼 민법 제157조에 따라 다음 날부터 세는 기간은 말일이 하루 다르다.
계산 MCP(korean-tax-calc-mcp)의 add_years·period_last_day·held_years와 뜻을 맞춘 이름이다(코드는 따로 둔다).
"""
import datetime as _dt
import json
from pathlib import Path

_CALENDAR = json.loads((Path(__file__).with_name("data") / "appeal_holidays.json").read_text(encoding="utf-8"))
# 관공서의 공휴일에 관한 규정에 따른 연도별 공휴일(표가 있는 해만)
HOLIDAYS = {
    int(year): {_dt.date.fromisoformat(f"{year}-{day}") for day in days}
    for year, days in _CALENDAR["연도"].items()
}


def add_years(d, n):
    """d의 n년 뒤 같은 날(2월 29일이고 그해에 없으면 2월 28일).
    '~한 날부터 n년'처럼 첫날을 빼고 세는 기간(초일 불산입)의 말일이다."""
    try:
        return d.replace(year=d.year + n)
    except ValueError:      # 2월 29일
        return d.replace(year=d.year + n, day=28)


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
