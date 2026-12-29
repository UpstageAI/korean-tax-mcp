"""주민세와 법인지방소득세 안분의 요건을 기준일 원문과 대조한다."""
import json
from datetime import date
from functools import lru_cache
from math import isfinite
from pathlib import Path
from typing import Literal, get_args

from . import law
from .article_editions import edition_source
from .errors import input_error, out_of_scope

Kind = Literal["사업소분", "종업원분", "법인지방소득세 안분"]
Owner = Literal["개인", "법인"]
EmployeeType = Literal["임원", "일용", "국내 고용계약 종사자", "국외근무자", "비과세 급여",
                       "근로소득 급여", "제외 항목 없는 근로소득 급여", "육아휴직 급여", "출산전후휴가 급여", "대체인력 급여", "근속수당"]
ACT = "지방세법 제"
DECREE = "지방세법 시행령 제"
PLACE, PAYER, EXEMPT, SME = (ACT + n for n in ("74조", "75조", "84조의4", "84조의5"))
PAY, STAFF, AVERAGE, COUNT, SITES = (DECREE + n for n in ("78조의2", "78조의3", "85조의2", "85조의3", "100조의13"))
PAY_ARTICLES = (PLACE, PAYER, STAFF, PAY, EXEMPT, AVERAGE, SME, COUNT)
RESIDENT_CALC = "계산 MCP resident_tax_business"
CORPORATE_CALC = "계산 MCP corporate_local_income_tax"
BUSINESS_FIELDS = ("kind", "year", "owner", "area", "capital", "polluter", "big_city")
EMPLOYEE_FIELDS = ("kind", "pay_month", "payroll", "avg_monthly_payroll", "deduction", "employees", "prior_avg_employees")
CORPORATE_FIELDS = ("fiscal_start", "fiscal_end", "tax_base", "sites", "months", "credits", "foreign_tax",
                    "withheld", "preliminary", "occasional", "sincere_filing", "small_sincere", "no_withheld_credit")
REFORM = "2021-01-01"
# 제84조의4제1항과 영 제85조의2제2항의 월평균 면세점(원). 입력된 월평균과 비교만 한다.
PAYROLL_LIMITS = (("2016-01-01", 135_000_000), ("2020-01-01", 150_000_000), ("2025-01-01", 180_000_000))


@lru_cache(maxsize=1)
def _archive():
    return json.loads((Path(__file__).with_name("data") / "local_business_tax.json").read_text(encoding="utf-8"))


def _all(*conditions):
    if False in conditions:
        return False
    return None if None in conditions else True


class Evidence:
    def __init__(self, day, articles, month_only, limits):
        self.sources = []
        self.rows = []
        self.first = {}
        self.uncertain = set()
        self.day = day
        archive = _archive()
        for article in articles:
            days = [day]
            if month_only:
                calendar = archive["법령별 시행일"][article.rsplit(" ", 1)[0]]
                days.extend(d for d in calendar if d > day and d[:7] == day[:7])
            previous = None
            for d in days:
                source = edition_source(archive, article, "", d, "기준일 시행본 원문 확인")
                state = (source["원문 발췌"], source.get("대조 시행본"))
                if state == previous:
                    continue
                previous = state
                if d == day:
                    self.first[article] = source
                else:
                    self.uncertain.add(article)
                    limits.append(f"{article}의 {d} 시행본도 확인한다. 지급일(pay_date)을 입력하면 해당 판을 고른다.")
                if source["적용 시행본"] is None:
                    self.uncertain.add(article)
                    limits.append(source["대조 범위"])
                self.sources.append(source)

    def add(self, title, article, location, verdict, check, *, indices=None, also=()):
        source = self.first[article]
        row = {k: v for k, v in source.items() if k != "기준 날짜"}
        row["근거"] += location
        if indices is not None:
            row["원문 발췌"] = [source["원문 발췌"][i] for i in indices]
        if self.uncertain.intersection((article, *also)):
            verdict = None
        row.update({"요건": title, "판정": {True: "충족", False: "미충족", None: "확인 필요"}[verdict],
                    "확인할 사실": check})
        self.rows.append(row)


def _business(ev, owner, place, suspended, scale, registered):
    ev.add("사업소 범위", PLACE, "제4호", place, "인적·물적 설비와 계속적인 사업 또는 사무", indices=[3])
    active = None if suspended is None else not suspended
    owner_ok = True if owner == "법인" else scale if owner == "개인" else None
    if ev.day < REFORM:
        ev.add("구 균등분의 사업주 요건", PAYER, "제1항(현 사업소분 개편 전)", _all(place, owner_ok),
               "사업소를 둔 법인인지, 개인이면 당시 대통령령의 규모 요건에 맞는지 확인", indices=[0], also=(PLACE,))
        ev.add("구 재산분 납세의무자", PAYER, "제2항(현 사업소분 개편 전)",
               _all(place, active, registered if ev.day < "2019-01-01" else True),
               "7월 1일 현재 사업주와 1년 이상 휴업 여부. 2019년 전은 과세대장 등재도 확인", indices=[1], also=(PLACE,))
    else:
        ev.add("사업소분 납세의무자", PAYER, "제2항", _all(place, active, owner_ok),
               "과세기준일의 사업주와 1년 이상 계속 휴업 여부. 개인은 대통령령상 규모도 확인", indices=[1], also=(PLACE,))


def _employees(ev, place, pays_wages, suspended, types, sme, employees, prior, average, hired, special_start):
    ev.add("사업소 범위", PLACE, "제4호", place, "사업소의 인적·물적 설비와 계속적인 사업 또는 사무", indices=[3])
    active = None if suspended is None else not suspended
    ev.add("종업원분 납세의무자", PAYER, "제3항",
           _all(place, pays_wages, active if ev.day < "2019-01-01" else True),
           "그 사업소 종업원에게 급여를 지급한 사업주인지 확인. 구 제74조제5호의 휴업 제외도 대조",
           indices=[2], also=(PLACE,))
    staff = {"임원", "일용", "국내 고용계약 종사자", "국외근무자"}
    for category in [t for t in types if t in staff] or [None]:
        verdict = {"국내 고용계약 종사자": True, "국외근무자": False}.get(category)
        label = f"종업원 범위({category})" if category else "종업원 범위"
        ev.add(label, STAFF, "제1항·제2항", verdict, "계약 명칭과 무관하게 고용계약·종사 사실, 국외근무 여부 확인. 일시 미근무 시 급여 지급 여부 확인", also=(PLACE,))
    for category in [t for t in types if t not in staff] or [None]:
        label = f"급여총액 산입({category})" if category else "급여총액 범위"
        excluded_since = {"비과세 급여": "2016-01-01", "육아휴직 급여": "2020-01-01", "출산전후휴가 급여": REFORM}
        excluded = category in excluded_since and ev.day >= excluded_since[category]
        taxable_pay = True if category == "제외 항목 없는 근로소득 급여" else None
        ev.add(label, PAY, "", False if excluded else taxable_pay,
               "소득세법상 근로소득인지와 기준일 발췌의 제외 항목에 드는지 확인",
               also=(PLACE,))
    limit = next(value for start, value in reversed(PAYROLL_LIMITS) if start <= ev.day)
    ev.add("종업원분 면세점", EXEMPT, "제1항", average <= limit if average is not None else None,
           "영 제85조의2에 따라 산정한 해당 사업소의 최근 1년 급여총액 월평균이 기준 이하인지 확인. 영업일 15일 미만인 달의 제외 요건도 확인",
           indices=[0], also=(AVERAGE, PAY))
    ev.add("중소기업 추가 고용", SME, "제1항·제4항", _all(sme, hired, employees > 50 if employees is not None else None,
           employees > prior if employees is not None and prior is not None else None),
           "중소기업기본법 제2조 해당 사실, 추가 고용, 월 통상인원 50명 초과와 직전 평균 대비 증가 확인. "
           + ("직전 사업연도" if ev.day < "2017-01-01" else "직전 연도") + " 평균 50명 이하는 50명으로 본다. 휴업 후 재개는 제4항 확인",
           indices=[0, 2], also=(COUNT,))
    within_year = None
    if special_start is not None:
        current = date.fromisoformat(ev.day)
        elapsed = (current.year - special_start.year) * 12 + current.month - special_start.month
        within_year = 0 <= elapsed < 12
    month_condition = True
    if ev.day < "2017-01-01":
        # 구 제2항은 제1항을 적용할 때의 직전 평균 인원 특례였다.
        month_condition = _all(hired, employees > 50 if employees is not None else None)
    elif ev.day >= "2025-01-01":
        month_condition = employees > 50 if employees is not None else None
    ev.add("중소기업 신설·추가 고용 특례", SME, "제2항", _all(sme, within_year, month_condition),
           "신설 시 고용 또는 직전 1년의 월별 인원·과거 5년 이력, 특례 시작 월과 적용 기간을 확인",
           indices=[1], also=(COUNT,))


def _nonnegative(value):
    return (type(value) is int or (type(value) is float and isfinite(value))) and value >= 0


def _valid_site(site):
    return (isinstance(site, dict) and site.keys() <= {"name", "employees", "floor_area"}
            and isinstance(site.get("name"), str) and bool(site["name"].strip())
            and all(site.get(k) is None or _nonnegative(site[k]) for k in ("employees", "floor_area")))


def guide(kind, base_date=None, pay_month=None, fiscal_start=None, owner=None, has_business_place=None,
          employee_types=None, sme=None, employees=None, prior_avg_employees=None, avg_monthly_payroll=None,
          sites=None, pay_date=None, suspended_year=None, individual_scale_met=None, registered_owner=None,
          pays_wages=None, hired_more=None, sites_confirmed=None, special_start_month=None):
    if kind not in get_args(Kind):
        return input_error("kind는 사업소분, 종업원분, 법인지방소득세 안분 중 하나")
    if owner is not None and owner not in get_args(Owner):
        return input_error("owner는 개인 또는 법인")
    if employee_types is not None and (not isinstance(employee_types, list)
                                       or any(t not in get_args(EmployeeType) for t in employee_types)):
        return input_error("employee_types에는 확인할 종사자·급여 유형을 목록으로 입력")
    for key, number in (("employees", employees), ("avg_monthly_payroll", avg_monthly_payroll)):
        if number is not None and (type(number) is not int or number < 0):
            return input_error(f"{key}는 0 이상의 정수")
    if prior_avg_employees is not None and not _nonnegative(prior_avg_employees):
        return input_error("prior_avg_employees는 0 이상의 수")
    if sites is not None and (not isinstance(sites, list) or not all(_valid_site(s) for s in sites)):
        return input_error("sites에는 사업장 이름(name)과 확인한 종업원 수(employees)·연면적(floor_area)을 입력")
    limits = ["앞뒤 받은 판의 조문 전체가 공백·테두리를 제외하고 같으면 사이 판도 같은 문언으로 본다. "
              "같은 문언 판과 원문 위치는 발췌의 출처다. 개별 부칙의 적용례·경과조치와 지방자치단체 조례는 별도로 확인한다."]
    if ((kind != "사업소분" and base_date is not None)
            or (kind != "종업원분" and any(v is not None for v in (pay_month, pay_date, special_start_month)))
            or (kind != "법인지방소득세 안분" and fiscal_start is not None)):
        return input_error("kind에 맞는 기준 날짜만 입력한다")
    special_start = None
    if special_start_month is not None:
        try:
            special_start = date.fromisoformat(special_start_month + "-01")
            if special_start.isoformat()[:7] != special_start_month:
                raise ValueError
        except (TypeError, ValueError):
            return input_error("special_start_month는 제84조의5제2항 요건을 확인한 특례 시작 달 YYYY-MM")
    if kind == "종업원분":
        if not isinstance(pay_month, str) or len(pay_month) != 7 or (pay_date is not None and (not isinstance(pay_date, str) or not pay_date.startswith(pay_month + "-"))):
            return input_error("pay_month는 YYYY-MM, pay_date는 같은 달의 실제 지급일")
        day = pay_date if pay_date is not None else pay_month + "-01"
        if pay_date is None:
            limits.append("지급일을 생략하여 지급 달 첫날을 기준일로 표시한다. 같은 달에 문언이 바뀌면 바뀐 판도 함께 표시한다.")
    elif kind == "사업소분":
        day = f"{law.today_date().year}-07-01" if base_date is None else base_date
        limits.append("사업소분 기준일 기본값은 그해 7월 1일이다. 개편 후 제75조제2항에는 ‘과세기준일’로만 적혀 있어 해당 연도 과세기준일 조문을 별도로 확인한다.")
    else:
        day = fiscal_start
    try:
        parsed = date.fromisoformat(day)
        if parsed.isoformat() != day:
            raise ValueError
    except (TypeError, ValueError):
        return input_error("유형별 기준 날짜를 입력한다. base_date·pay_date·fiscal_start는 YYYY-MM-DD, pay_month는 YYYY-MM")
    if not "2016-01-01" <= day <= "2027-12-31":
        return out_of_scope("보관 원문 대조 기간은 2016-01-01~2027-12-31")
    if kind == "사업소분":
        ev = Evidence(day, (PLACE, PAYER), False, limits)
        _business(ev, owner, has_business_place, suspended_year, individual_scale_met, registered_owner)
        args = {"kind": kind, "year": parsed.year, "owner": owner}
        fields, tool, supported = BUSINESS_FIELDS, RESIDENT_CALC, day >= REFORM
        window = "사업소분 year는 2021~2027년"
    elif kind == "종업원분":
        ev = Evidence(day, PAY_ARTICLES, pay_date is None, limits)
        _employees(ev, has_business_place, pays_wages, suspended_year, list(dict.fromkeys(employee_types or [])),
                   sme, employees, prior_avg_employees, avg_monthly_payroll, hired_more, special_start)
        args = {"kind": kind, "pay_month": pay_month, "employees": employees,
                "prior_avg_employees": prior_avg_employees, "avg_monthly_payroll": avg_monthly_payroll}
        fields, tool, supported = EMPLOYEE_FIELDS, RESIDENT_CALC, day >= "2025-01-01"
        window = "종업원분 pay_month는 2025-01~2027-12"
    else:
        ev = Evidence(day, (SITES,), False, limits)
        if sites_confirmed and sites == []:
            return input_error("안분 대상 사업장을 확인한 경우 sites에 해당 사업장을 적거나 목록을 생략한다")
        ev.add("안분 대상 사업장", SITES, "제1항", sites_confirmed,
               "내국법인의 본점 또는 주사무소와 사업장별 내역을 확인한다. 영 제88조에 따른 사업장 범위와 관할은 별도 확인",
               indices=[0])
        limits.append("사업연도 개시일 판을 제시한다. 신고 시 적용할 부칙도 확인한다. 영 제100조의13은 내국법인의 안분 신고 절차를 정한다. 영 제88조 본문과 small_sincere 요건은 보관 자료에 없다. 사업장 이름·수만으로 관할이나 특례를 정할 수 없다.")
        complete = sites and all(site.get("employees") is not None and site.get("floor_area") is not None for site in sites)
        args = {"fiscal_start": day, "sites": sites if complete and sites_confirmed is not False else None}
        if sites is not None and not complete:
            limits.append("sites에는 사업장별 종업원 수와 연면적을 모두 확인한 뒤 입력한다.")
        fields, tool, supported = CORPORATE_FIELDS, CORPORATE_CALC, day >= "2023-01-01"
        window = "법인지방소득세 fiscal_start는 2023-01-01~2027-12-31"
    args = {key: value for key, value in args.items() if value is not None}
    fill = [key for key in fields if key not in args]
    result = {"기준일": day, "요건별 판정": ev.rows, "판정 근거(행위시점)": ev.sources,
              "계산 MCP 입력": args, "채울 인자": fill, "주의·한계": limits}
    if supported:
        result["계산 다음 단계"] = {"도구": tool, "인자": args, "채울 인자": fill, "용도": "미확인 요건과 계산 인자를 채운 뒤 계산"}
    else:
        limits.append(f"계산 도구의 지원 기간 밖이다. {window}.")
    return result
