"""고용 세액공제 안내가 사용하는 적용표. 과세연도는 사업연도가 시작한 해로 고른다."""
from datetime import date, timedelta
from typing import NamedTuple

from .effective_dates import EffectiveRow as Row

FISCAL = "과세연도 개시일"
FIRST = date(2018, 1, 1)
DISABILITY_FROM = date(2019, 1, 1)
SENIOR_FROM = date(2021, 1, 1)
INTEGRATED_FROM = date(2023, 1, 1)
TRANSITION = date(2025, 1, 1)
GROWTH_END = TRANSITION - timedelta(days=1)
REFORM = date(2026, 1, 1)
INTEGRATED_END = date(2028, 12, 31)
FILING_CHANGE = date(2021, 1, 1)
STARTUP_CHANGE = date(2025, 1, 1)
STARTUP_PRIOR_END = STARTUP_CHANGE - timedelta(days=1)

_L = "조세특례제한법"
_D = "조세특례제한법 시행령"
_STARTUP_ART = f"{_L} 제127조제4항 단서"
_STARTUP_ADD = "법률 제20617호 부칙 제2조"
_FOLLOW_ADD = "법률 2025.12.23. 개정 부칙 제34조"
RETENTION_ADD = "시행령 2026.2.27. 개정 부칙 제11조"


def dotted(day: date) -> str:
    return f"{day.year}.{day.month}.{day.day}."


class GrowthMinimum(NamedTuple):
    lookback_years: int
    exclude_before: date
    medium: int
    other: int


REFORM_MINIMUM = GrowthMinimum(lookback_years=3, exclude_before=date(2024, 12, 31), medium=5, other=10)
MINIMUM_GROWTH = (
    Row(INTEGRATED_FROM, REFORM, None, f"{_L} 제29조의8제1항", FISCAL),
    Row(REFORM, None, REFORM_MINIMUM, f"{_L} 제29조의8제1항 단서, 시행령 제26조의8제3항", FISCAL),
)


class Schemes(NamedTuple):
    choices: tuple[str, ...]
    description: str


SCHEMES = (
    Row(FIRST, INTEGRATED_FROM, Schemes(("고용증대",), "새로 늘어난 인원은 고용증대(제29조의7)만"),
        f"{_L} 제29조의7제1항", FISCAL),
    Row(INTEGRATED_FROM, TRANSITION, Schemes(("고용증대", "통합고용"),
        "새로 늘어난 인원은 고용증대(제29조의7)와 통합고용(제29조의8) 중 선택 — 통합고용은 고용증대 공제를 받지 않은 경우만(제127조제11항)"),
        f"{_L} 제29조의7·제29조의8·제127조제11항", FISCAL, "법률 제19199호 부칙 제2조"),
    Row(TRANSITION, REFORM, Schemes(("통합고용",),
        f"새로 늘어난 인원은 통합고용(제29조의8)만. 고용증대는 {INTEGRATED_FROM.year}·{GROWTH_END.year} 과세연도 증가분의 2차·3차 공제만 남음(적용기한 {dotted(GROWTH_END)}이 속하는 과세연도)"),
        f"{_L} 제29조의7제1항·제29조의8제1항", FISCAL),
    Row(REFORM, None, Schemes(("통합고용",),
        f"새로 늘어난 인원은 {REFORM.year}년부터의 통합고용(직전 {REFORM_MINIMUM.lookback_years}개 과세연도 대비 증가, {dotted(INTEGRATED_END)}이 속하는 과세연도까지). "
        f"{GROWTH_END.year}·{TRANSITION.year} 과세연도 증가분의 2차·3차 공제와 추가 납부는 종전 규정"
        f"({_FOLLOW_ADD}), 고용증대는 {GROWTH_END.year} 과세연도 증가분의 3차 공제(중소·중견기업)만 남음"),
        f"{_L} 제29조의7제1항·제29조의8제1항", FISCAL, _FOLLOW_ADD),
)

EXECUTIVE = (
    Row(FIRST, date(2019, 1, 1), None, "법인세법 시행령 제42조제1항", FISCAL),
    Row(date(2019, 1, 1), None, None, "법인세법 시행령 제40조제1항", FISCAL),
)


GROWTH_YOUTH_AGE = 29
INTEGRATED_YOUTH_AGE = 34


class YouthGroups(NamedTuple):
    max_age: int
    extended_disabilities: bool
    seniors: bool
    expanded_career_and_defectors: bool = False


GROWTH_YOUTH = (
    Row(FIRST, DISABILITY_FROM, YouthGroups(GROWTH_YOUTH_AGE, False, False), f"{_D} 제26조의7제3항", FISCAL),
    Row(DISABILITY_FROM, SENIOR_FROM, YouthGroups(GROWTH_YOUTH_AGE, True, False), f"{_D} 제26조의7제3항", FISCAL,
        "시행령 2019.2.12. 개정 부칙 제2조"),
    Row(SENIOR_FROM, None, YouthGroups(GROWTH_YOUTH_AGE, True, True), f"{_D} 제26조의7제3항", FISCAL,
        "시행령 2021.2.17. 개정 부칙 제2조"),
)

# 경력단절 근로자·북한이탈주민과 청년 유지 기간을 안내하는 최초 공제연도.
INTEGRATED_YOUTH = (
    Row(INTEGRATED_FROM, TRANSITION, YouthGroups(INTEGRATED_YOUTH_AGE, True, True), f"{_D} 제26조의8제3항", FISCAL),
    Row(TRANSITION, REFORM, YouthGroups(INTEGRATED_YOUTH_AGE, True, True, True), f"{_D} 제26조의8제3항(청년 유지 기간은 2026.2.27. 개정 제4항제1호 후단, 부칙 제11조제1항·제2항)",
        FISCAL, f"시행령 2025.2.28. 개정 부칙 제9조, {RETENTION_ADD}"),
    Row(REFORM, None, YouthGroups(INTEGRATED_YOUTH_AGE, True, True, True), f"{_D} 제26조의8제4항", FISCAL),
)


class YearsBySize(NamedTuple):
    small_or_medium: int
    other: int


TRANSITION_YEARS = YearsBySize(3, 2)
STANDARD_YEARS = YearsBySize(4, 3)
CONTRACT_RETENTION = (
    Row(date.min, TRANSITION, None, "2026.2.27. 개정 시행령 제26조의8제4항제1호를 적용할 수 없음(사전-2026-법규법인-0729)", "근로계약 체결일", RETENTION_ADD),
    Row(TRANSITION, REFORM, TRANSITION_YEARS, "시행령 제26조의8제4항제1호 후단", "근로계약 체결일", RETENTION_ADD + "제2항"),
    Row(REFORM, None, STANDARD_YEARS, "시행령 제26조의8제4항제1호 후단", "근로계약 체결일"),
)
RETENTION_NOTE = (
    f". 근로계약 체결 당시 {INTEGRATED_YOUTH_AGE}세 이하였으면 근로기간 중 {INTEGRATED_YOUTH_AGE}세를 넘어도 체결일부터 {STANDARD_YEARS.small_or_medium}년간(중소·중견기업이 아니면 {STANDARD_YEARS.other}년간) 청년등으로 봄. "
    f"{TRANSITION.year}년에 체결한 계약은 {TRANSITION_YEARS.small_or_medium}년간(중소·중견기업이 아니면 {TRANSITION_YEARS.other}년간). "
    f"{dotted(TRANSITION)} 이후 개시하는 과세연도를 최초 공제연도로 신청하는 경우부터 적용하고, {TRANSITION.year - 1}년 이전에 체결한 계약에는 적용하지 않음({RETENTION_ADD}, 사전-2026-법규법인-0729)"
)


INTEGRATED_COUNT = (
    Row(INTEGRATED_FROM, TRANSITION, "월말 인원", f"{_D} 제26조의8제6항~제8항, 제23조제11항·제13항", FISCAL),
    Row(TRANSITION, REFORM, "사람별 절사", f"{_D} 제26조의8제6항(2026.2.27. 개정)·제11조의2제8항(2026.5.22. 개정)",
        FISCAL, "시행령 2026.2.27. 개정 부칙 제11조제1항(2026.5.22. 개정), 대통령령 제36342호 부칙 제2조제2항"),
    Row(REFORM, None, "합계 절사", f"{_D} 제26조의8제6항, 제11조의2제8항(2026.5.22. 개정)", FISCAL,
        "대통령령 제36342호 부칙 제2조제2항"),
)
INTEGRATED_DOCUMENTS = (
    Row(INTEGRATED_FROM, TRANSITION, "", f"{_D} 제26조의8제11항", FISCAL),
    Row(TRANSITION, None, ", 상시근로자 명세서(시행령 2025.2.28. 개정)", f"{_D} 제26조의8제11항", FISCAL),
)


class FollowUp(NamedTuple):
    further_years: YearsBySize | None
    monitoring_years: int
    comparison: str
    note: str = ""
    cite_addendum: bool = False


_FURTHER = YearsBySize(2, 1)
_MONITOR = 2
_FIRST_CREDIT = "최초로 공제받은 과세연도"
_USUAL = FollowUp(_FURTHER, _MONITOR, _FIRST_CREDIT)
_GROWTH_FOLLOW = f"{_L} 제29조의7제1항·제2항, 시행령 제26조의7제5항·제6항"
GROWTH_FOLLOW_UP = (
    Row(FIRST, date(2019, 1, 1), FollowUp(_FURTHER, _MONITOR, "공제받은 직전 과세연도",
        ". 2018.12.24. 개정(금액 상향, 공제 기간 1년 연장)은 2019.1.1. 이후 신고분부터 적용되어 2018 과세연도에도 적용", cite_addendum=True),
        _GROWTH_FOLLOW, FISCAL, "법률 제16009호 부칙 제13조"),
    Row(date(2019, 1, 1), date(2020, 1, 1), _USUAL, _GROWTH_FOLLOW, FISCAL),
    Row(date(2020, 1, 1), INTEGRATED_FROM, FollowUp(_FURTHER, _MONITOR, _FIRST_CREDIT,
        ". 2020 과세연도에 인원이 줄어든 경우는 사후관리 유예 특례(제5항~제7항, 2021.3.16. 신설)"),
        _GROWTH_FOLLOW, FISCAL, "2021.3.16. 제2조"),
    Row(INTEGRATED_FROM, None, _USUAL, _GROWTH_FOLLOW, FISCAL),
)
INTEGRATED_FOLLOW_UP = (
    Row(INTEGRATED_FROM, TRANSITION, _USUAL, f"{_L} 제29조의8제1항·제2항, 시행령 제26조의8제4항·제5항", FISCAL),
    Row(TRANSITION, REFORM, _USUAL, f"{_L} 제29조의8제1항·제3항, 시행령 제26조의8제4항·제5항", FISCAL),
    Row(REFORM, None, FollowUp(None, 0, "",
        f"해당 과세연도에 공제. {REFORM.year - 1}년까지의 '{_MONITOR}년 안에 줄면 공제 중단·추가 납부' 항은 삭제됨(2025.12.23.). "
        f"{GROWTH_END.year}·{TRANSITION.year} 과세연도 증가분의 2차·3차 공제와 추가 납부는 종전 규정", cite_addendum=True),
        f"{_L} 제29조의8제1항·제3항(삭제)", FISCAL, _FOLLOW_ADD + ", 시행령 2025.12.31. 개정 부칙 제2조"),
)

_BOTH = "통합고용은 고용증대(제29조의7) 또는 제30조의4 공제를 받지 않은 경우에만 적용"
OVERLAP = (
    Row(FIRST, INTEGRATED_FROM, "창업중소기업 감면 중 제6조제7항(고용 증가에 따른 추가 감면)을 받는 경우에는 고용증대를 함께 적용하지 않음. 제6조의 다른 항 감면과는 함께 적용",
        _STARTUP_ART, FISCAL),
    Row(INTEGRATED_FROM, STARTUP_CHANGE, "제6조제7항 감면을 받는 경우에는 고용증대와 통합고용(제29조의8제1항)을 함께 적용하지 않음. " + _BOTH,
        _STARTUP_ART + "·제11항", FISCAL),
    Row(STARTUP_CHANGE, None, f"제6조 감면을 받는 경우에는 고용증대와 통합고용을 함께 적용하지 않음 — {dotted(STARTUP_CHANGE)} 이후 창업분부터이고, "
        f"{dotted(STARTUP_PRIOR_END)}까지 창업한 기업은 종전대로 제6조제7항 감면만 배제({_STARTUP_ADD}). " + _BOTH,
        _STARTUP_ART + "·제11항", FISCAL, _STARTUP_ADD),
)
STARTUP = (
    Row(date.min, STARTUP_CHANGE, False, _STARTUP_ART, "창업일(해당 사업연도 종료일까지의 개정 여부도 확인)"),
    Row(STARTUP_CHANGE, None, True, _STARTUP_ART, "창업일(해당 사업연도 종료일까지의 개정 여부도 확인)", _STARTUP_ADD),
)
PRIOR_CARRY_YEARS = 5
EXTENDED_CARRY_YEARS = 10
CARRY_FORWARD = (
    Row(date.min, FILING_CHANGE, PRIOR_CARRY_YEARS, f"{_L} 제144조제1항", "과세표준 신고일"),
    Row(FILING_CHANGE, None, EXTENDED_CARRY_YEARS, f"{_L} 제144조제1항", "과세표준 신고일", "법률 2020.12.29. 개정 부칙 제35조"),
)

REGULAR_EMPLOYMENT = (
    Row(INTEGRATED_FROM, REFORM, False, f"{_D} 제23조제10항(제26조의8제2항에서 준용)", FISCAL),
    Row(REFORM, None, True, f"{_D} 제26조의8제2항(2026.2.27. 개정)", FISCAL),
)
FUTURE_GUIDANCE = (
    Row(date(2027, 1, 1), INTEGRATED_END + timedelta(days=1), "", f"{_L} 제29조의8제1항", FISCAL,
        "법률 제22152호 2026.12.22. 개정, 부칙 제1조·제11조제1항"),
    Row(INTEGRATED_END + timedelta(days=1), None,
        f". 통합고용세액공제의 적용기간은 {dotted(INTEGRATED_END)}이 속하는 과세연도까지(2027.1.1. 시행본 제29조의8제1항)",
        f"{_L} 제29조의8제1항", FISCAL),
)

# 연도 생략 시 보여 주는 제도 변화. 인용한 시행본·해석례의 날짜는 원문 표기다.
OVERVIEW = (
    f"· 제도: {FIRST.year}~{INTEGRATED_FROM.year - 1}년 고용증대만, {INTEGRATED_FROM.year}·{GROWTH_END.year}년 고용증대와 통합고용 중 선택(통합고용은 고용증대 공제를 받지 않은 경우만 — 제127조제11항), {TRANSITION.year}년 새 증가분은 통합고용만, {REFORM.year}년부터 통합고용 계산 방식 변경(직전 {REFORM_MINIMUM.lookback_years}개 과세연도 대비)",
    f"· 청년 나이: 고용증대 15~{GROWTH_YOUTH_AGE}세, 통합고용 15~{INTEGRATED_YOUTH_AGE}세(병역 기간은 6년까지 빼고 계산). 기간제·단시간·파견 근로자와 청소년유해업소 청소년은 청년에서 제외",
    f"· 청년등 범위: {FIRST.year}년 청년·장애인·상이자, {DISABILITY_FROM.year}년부터 5·18민주화운동부상자·고엽제후유의증환자(장애등급 판정), {SENIOR_FROM.year}년부터 근로계약 체결일 현재 60세 이상, {INTEGRATED_FROM.year}년 통합고용에 경력단절 여성, {TRANSITION.year}년부터 경력단절 근로자·북한이탈주민",
    f"· 상시근로자 범위: {REFORM.year - 1}년까지 시행령 제23조제10항(근로계약기간 1년 미만, 1개월 소정근로시간 60시간 미만 단시간근로자, 임원, 최대주주와 그 가족 등 제외). {REFORM.year}년 통합고용은 시행령 제26조의8제2항(근로기간 1년 미만, 월 평균 근로시간 60시간 미만 단시간근로자 등 제외)",
    f"· 인원 계산: {REFORM.year - 1}년까지 매월 말 현재 인원의 합 ÷ 과세연도 개월 수. {REFORM.year}년 통합고용은 근로자별 근무개월 수 ÷ 과세연도 개월 수의 합",
    f"· 창업감면과의 관계(제127조제4항 단서): {INTEGRATED_FROM.year - 1}년까지 제6조제7항 감면과 고용증대 배제, {INTEGRATED_FROM.year}년부터 통합고용(제29조의8제1항)도 배제, {dotted(STARTUP_CHANGE)} 이후 창업분은 제6조 감면 전체와 배제",
    f"· 이월공제: {FILING_CHANGE.year - 2}년까지 신고분 {PRIOR_CARRY_YEARS}년, {dotted(FILING_CHANGE)} 이후 신고분부터 {EXTENDED_CARRY_YEARS}년(제144조제1항, 2020.12.29. 개정 부칙 제35조)",
    "· 외국인 근로자: 소득세법의 거주자이면 상시근로자에 포함(서면-2024-소득-0033, 법규과-803)",
    f"· {TRANSITION.year}년 통합고용 최초 공제분: 청년 유지 기간({TRANSITION.year}년 계약 {TRANSITION_YEARS.small_or_medium}년, 중소·중견기업이 아니면 {TRANSITION_YEARS.other}년)과 근무개월 수 방식 인원 계산을 적용(시행령 2026.2.27. 개정 부칙 제11조)",
    f"· {REFORM.year}년 통합고용: 중소기업이 아니면 최소고용증가인원수(중견기업 {REFORM_MINIMUM.medium}명, 그 밖 {REFORM_MINIMUM.other}명)를 넘게 늘어야 공제. {GROWTH_END.year}·{TRANSITION.year}년 증가분의 2차·3차 공제와 추가 납부는 종전 규정(2025.12.23. 개정 부칙 제34조)",
)
