"""역외 사안 안내가 입력 연도별로 쓰는 값. 구간은 시작일 포함, 끝일 제외다.

행의 날짜는 안내를 고르는 기준이다. 실제 성립일·거래일의 조문은 판정 근거 칸에서
별도로 다룬다. 전부개정 전후에만 쓰는 표는 해당 연도 범위에서 시작하거나 끝난다.
"""
from datetime import date
from typing import NamedTuple

from .effective_dates import EffectiveRow as Row

FIRST_YEAR = date(2016, 1, 1)
REFORM = date(2021, 1, 1)
HOLDING_YEAR = "소득·보유가 속하는 과세기간(사업연도)의 연도"
ACCRUAL = "납세의무 성립분(안내는 입력 연도 기준)"
TRADE = "거래분(안내는 입력 연도 기준)"
RETURN_YEAR = "신고 대상 연도(신고기한은 다음 연도 6월 30일, 휴일이면 그 다음 날)"


def dotted(day: date) -> str:
    return f"{day.year}.{day.month}.{day.day}."


class Periods(NamedTuple):
    regular: int
    unfiled: int
    fraud: int


DOMESTIC_PERIODS = Periods(5, 7, 10)


class Limitation(NamedTuple):
    periods: Periods
    international_only: bool  # 부정행위 장기는 국제거래만 적용
    domestic: Periods = DOMESTIC_PERIODS


_OLD_PERIODS = Periods(DOMESTIC_PERIODS.regular, DOMESTIC_PERIODS.unfiled, 15)
PERIOD_CHANGE = date(2019, 1, 1)
_PERIOD_ADDENDUM = "법률 제16097호 부칙 제10조"
PRIOR_LIMITATION = Row(FIRST_YEAR, PERIOD_CHANGE, Limitation(_OLD_PERIODS, True),
                       "국세기본법 제26조의2제1항제1호(2016.7.1.·2018.1.1. 시행본)", ACCRUAL, _PERIOD_ADDENDUM)
OFFSHORE_LIMITATION = Row(PERIOD_CHANGE, None, Limitation(Periods(7, 10, _OLD_PERIODS.fraud), False),
                          "국세기본법 제26조의2제1항·제2항", ACCRUAL, _PERIOD_ADDENDUM)
LIMITATION = (PRIOR_LIMITATION, OFFSHORE_LIMITATION)


class Penalties(NamedTuple):
    international_only: bool  # 부정행위의 높은 율을 적용하는 거래
    underreported: int = 10
    unfiled: int = 20
    fraud: int = 40
    offshore_fraud: int = 60
    revenue_unfiled: int = 7  # 법인 수입금액 1만분의 비율
    revenue_fraud: int = 14


PENALTY_CHANGE = date(2020, 1, 1)
_PENALTY_ADDENDUM = "법률 제16841호 부칙 제7조"
PRIOR_PENALTY = Row(FIRST_YEAR, PENALTY_CHANGE, Penalties(True),
                    "국세기본법 제47조의2·제47조의3(2016.7.1.·2019.1.1. 시행본)", TRADE, _PENALTY_ADDENDUM)
OFFSHORE_PENALTY = Row(PENALTY_CHANGE, None, Penalties(False),
                       "국세기본법 제47조의2제1항·제47조의3제1항", TRADE, _PENALTY_ADDENDUM)
PENALTY = (PRIOR_PENALTY, OFFSHORE_PENALTY)

# 사업연도가 역년과 다를 때 두 개정의 기준일을 함께 안내하는 입력 연도.
FISCAL_YEAR_NOTICE = (
    Row(FIRST_YEAR, date(2018, 1, 1), False, "", HOLDING_YEAR),
    Row(date(2018, 1, 1), date(2021, 1, 1), True, "국세기본법 제26조의2·제47조의2·제47조의3", HOLDING_YEAR,
        "법률 제16097호 부칙 제10조, 법률 제16841호 부칙 제7조"),
    Row(date(2021, 1, 1), None, False, "", HOLDING_YEAR),
)


class AccountReporting(NamedTuple):
    pre_reform: bool
    balance_limit_eok: int | None

    @property
    def balance_limit(self) -> str:
        if self.balance_limit_eok is None:
            return "대통령령으로 정하는 금액"
        return f"{self.balance_limit_eok}억원"


PRIOR_REPORTING = Row(FIRST_YEAR, REFORM, AccountReporting(True, None),
                      "국제조세조정에 관한 법률 제34조제1항·제4항(2021.1.1. 전부개정 전)", HOLDING_YEAR,
                      "법률 제17651호 부칙 제2조: 2021.1.1. 이후 개시 과세연도분부터 새 조문")
CURRENT_REPORTING = Row(REFORM, None, AccountReporting(False, 5),
                        "국제조세조정에 관한 법률 제52조·제53조제1항·제2항, 시행령 제92조제2항·제3항·제6항",
                        HOLDING_YEAR, "법률 제17651호 부칙 제2조: 2021.1.1. 이후 개시 과세연도분부터 새 조문")
ACCOUNT_REPORTING = (PRIOR_REPORTING, CURRENT_REPORTING)

# 2020년분까지는 미신고액으로 처벌 여부를 단정하지 않는다. 연결 도구 안내에는
# 그때도 제16조의 기준금액을 표시한다. 한도 단위는 억원이고 초과해야 한다.
CRIME_ARTICLE_16 = Row(REFORM, None, 50, "조세범 처벌법 제16조제1항", RETURN_YEAR)
ACCOUNT_CRIME_LIMIT = (CRIME_ARTICLE_16,)

TRUST_START = date(2025, 1, 1)
_TRUST_ADDENDUM = "국제조세조정에 관한 법률 부칙 제19928호 제1조·제3조"
TRUST_FILING = (
    Row(FIRST_YEAR, TRUST_START, False, "", HOLDING_YEAR, _TRUST_ADDENDUM),
    Row(TRUST_START, None, True, "국제조세조정에 관한 법률 제58조제3항·제4항", HOLDING_YEAR, _TRUST_ADDENDUM),
)

_TRUST_CAP_BASIS = "기한 경과 위반일(역년이면 다음 해 6.30.이 제출기한인 연도분)"
TRUST_CAP_CHANGE = date(2027, 1, 1)
# 역년 2026년분의 제출기한은 2027.6.30.이므로 2027.1.1. 시행 후 기한 경과 위반은 2026년분부터 안내한다.
_TRUST_CAP_YEAR = date(TRUST_CAP_CHANGE.year - 1, 1, 1)
PRIOR_TRUST_CAP = Row(REFORM, _TRUST_CAP_YEAR, 1, "제91조제4항", _TRUST_CAP_BASIS, "부칙 제22146호 제4조")
NEW_TRUST_CAP = Row(_TRUST_CAP_YEAR, None, 10, "제91조제4항", _TRUST_CAP_BASIS, "부칙 제22146호 제4조")
TRUST_CAP = (PRIOR_TRUST_CAP, NEW_TRUST_CAP)

TRUST_CFC = (
    Row(FIRST_YEAR, date(2022, 1, 1), False, "", "판정 도구에 넘길 연도"),
    Row(date(2022, 1, 1), None, True, "제27조제3항(2021.12.21. 개정)", "판정 도구에 넘길 연도"),
)

# 해외현지법인·해외부동산은 2020년 시행본부터 자료 제출 조문을 대조했다.
STATEMENT_CHECKED = (
    Row(FIRST_YEAR, date(2020, 1, 1), False, "", HOLDING_YEAR),
    Row(date(2020, 1, 1), REFORM, True, "소득세법 제165조의2·법인세법 제121조의2", HOLDING_YEAR, "국제조세조정에 관한 법률 부칙 제17651호 제17조"),
    Row(REFORM, None, True, "국제조세조정에 관한 법률 제58조", HOLDING_YEAR, "법률 제17651호 부칙 제2조"),
)


class PropertyStatement(NamedTuple):
    limit_eok: int
    transitional: bool = False


# 2016~2019년 안내에도 2020년 시행본의 기준금액을 싣고, 해당 연도 판정은 확인 필요로 둔다.
PRIOR_PROPERTY = Row(FIRST_YEAR, REFORM, PropertyStatement(2),
                     "소득세법 제165조의2(2020.8.28. 시행본), 법인세법 제121조의2(2020.1.1. 시행본)", HOLDING_YEAR)
PROPERTY_HOLDING_FROM = date(2022, 1, 1)
TRANSITIONAL_PROPERTY = Row(REFORM, PROPERTY_HOLDING_FROM, PropertyStatement(2, transitional=True),
                            "국제조세조정에 관한 법률 제58조제1항(2021.1.1. 시행본)", HOLDING_YEAR, "부칙 제18588호 제5조·제6조")
PROPERTY_STATEMENT = (
    PRIOR_PROPERTY, TRANSITIONAL_PROPERTY,
    Row(PROPERTY_HOLDING_FROM, None, PropertyStatement(2), "국제조세조정에 관한 법률 제58조제2항",
        HOLDING_YEAR, "부칙 제18588호 제5조·제6조"),
)


class CrimeNotice(NamedTuple):
    article_note: str
    fine_note: str


OLD_ACCOUNT_CRIME = (
    Row(FIRST_YEAR, date(2018, 1, 1), CrimeNotice(
        "2019.1.1. 전 위반행위(2017년분까지 — 신고기한 2018.6.30.)의 벌칙은 구 국제조세조정에 관한 법률 제34조의2 등(법률 제17651호 부칙 제29조)",
        ". 구 제35조제4항(조세범 처벌법 제16조제1항으로 처벌되면 과태료 없음)은 2019.1.1. 시행본부터 있는 규정이라 2019.1.1. 전 위반행위에 적용되는지는 대조하지 않음. "),
        "구 국제조세조정에 관한 법률 제34조의2 등", RETURN_YEAR, "법률 제17651호 부칙 제29조"),
    Row(date(2018, 1, 1), REFORM, CrimeNotice(
        "벌칙은 조세범 처벌법 제16조(구 제34조의2는 2018.12.31. 삭제)",
        ". 조세범 처벌법 제16조제1항으로 처벌되면 제1항 과태료를 부과하지 않고(구 제35조제4항, 2019.1.1. 시행본부터), 2019.1.1. 이후 통고처분을 받고 그대로 이행한 경우도 같음(2019.12.31. 개정, 법률 제17651호 부칙 제20조). "),
        "조세범 처벌법 제16조, 구 제35조제4항", RETURN_YEAR, "법률 제17651호 부칙 제20조"),
)

OLD_ACCOUNT_SOURCE = (
    Row(FIRST_YEAR, date(2019, 1, 1), ". 소명 요구 요건(구 제34조의3제1항)은 2018.12.31. 개정 전 문언이라 그해 시행본으로 확인",
        "구 제34조의3제1항", HOLDING_YEAR),
    Row(date(2019, 1, 1), REFORM, ". 2019.1.1. 전부터 보유한 계좌를 신고하는 경우 소명 요구 요건은 2018.12.31. 개정 전 제34조의3제1항 문언(법률 제17651호 부칙 제27조) — law_article(as_of='20181231')로 확인",
        "구 제34조의3제1항", HOLDING_YEAR, "법률 제17651호 부칙 제27조"),
)

OLD_ACCOUNT_DEADLINE = (
    Row(FIRST_YEAR, date(2020, 1, 1), ". ",
        "", RETURN_YEAR),
    Row(date(2020, 1, 1), REFORM, " — 다만 2020년분의 미신고는 신고기한 2021.6.30. 뒤에 생겨 과태료(제90조)와 소명 요건(제56조제1항)에 새 조문이 적용되는지 확인(소명 요구 주체는 위 부칙 제16조대로 과세당국). ",
        "제90조, 제56조제1항", RETURN_YEAR, "법률 제17651호 부칙 제2조·제16조"),
)

SUBMISSION_REQUEST = (
    Row(REFORM, date(2022, 1, 1),
        "2021.1.1. 시행본 제58조제2항·제3항(2022.1.1. 시행본은 제3항·제4항)은 기한 다음 날부터 2년 이내에만 요구 — 2년 제한을 없앤 현행 제58조제5항은 '이 법 시행 당시 그 기한의 다음 날부터 2년이 지나지 아니한 경우'에도 적용"
        "(부칙 제19928호 제3조의2)되는데, 법은 2024.1.1. 시행이고 제58조제3항~제8항 개정규정은 2025.1.1. 시행(같은 부칙 제1조)이라 역년 2021년분(2년이 차는 날 2024.6.30.)은 '시행 당시'를 어느 날로 보느냐에 따라 갈림 — 확인 필요",
        "제58조제2항·제3항", HOLDING_YEAR, "부칙 제19928호 제1조·제3조의2"),
    Row(date(2022, 1, 1), date(2025, 1, 1), "제58조제5항·제6항 — 이 법 시행 당시(부칙 제19928호 제1조: 법 2024.1.1., 제58조제5항 개정규정 2025.1.1. 시행) 기한 다음 날부터 2년이 지나지 않았으면 2년 제한이 없는 현행 규정을 적용(부칙 제3조의2)",
        "제58조제5항·제6항", HOLDING_YEAR, "부칙 제19928호 제1조·제3조의2"),
    Row(date(2025, 1, 1), None, "제58조제5항·제6항",
        "제58조제5항·제6항", HOLDING_YEAR),
)

VIRTUAL_ACCOUNT = (
    Row(REFORM, date(2022, 1, 1), "",
        "", HOLDING_YEAR),
    Row(date(2022, 1, 1), None, ". 국외 가상자산사업자 등에 개설한 가상자산 거래 계좌도 해외금융계좌(제52조제2호라목 — 가상자산 부분은 2022.1.1. 시행, 부칙 제17651호 제1조 단서)",
        "제52조제2호라목", HOLDING_YEAR, "부칙 제17651호 제1조 단서"),
)

ACCOUNT_DECREE_NOTE = (
    Row(REFORM, date(2027, 1, 1), "",
        "시행령 제92조제2항·제3항·제6항", HOLDING_YEAR),
    Row(date(2027, 1, 1), None, "(시행령은 2026.2.27. 시행본 — 2027년 개정 여부 확인 필요)",
        "시행령 제92조제2항·제3항·제6항", HOLDING_YEAR),
)

INTERNATIONAL_STAFF = (
    Row(REFORM, date(2023, 1, 1), "",
        "", HOLDING_YEAR),
    Row(date(2023, 1, 1), None, ", 대통령령으로 정하는 국제기관 근무자(제1호다목 — 2023년 보유분부터, 부칙 제19928호 제2조)",
        "제54조제1호다목", HOLDING_YEAR, "부칙 제19928호 제2조"),
)

INTERNATIONAL_ORG_NOTE = (
    Row(REFORM, date(2024, 1, 1), " — 2024.7.19. 시행본에서 확인, 이 연도에 있었는지는 그해 조문으로 확인",
        "제54조제2호나목", HOLDING_YEAR),
    Row(date(2024, 1, 1), None, "",
        "제54조제2호나목", HOLDING_YEAR),
)


class ExpatExemption(NamedTuple):
    days: int
    note: str


ACCOUNT_EXEMPTION = (
    Row(REFORM, date(2025, 1, 1), ExpatExemption(183,
        " — 2024년분까지는 재외국민 기준이 {days}일이고 해외신탁명세 동시 제출·조약상 체약상대국 거주자 면제는 없음(2025.1.1. 이후 개시 과세기간 보유분부터, 부칙 제20612호 제5조)"),
        "제54조", HOLDING_YEAR, "부칙 제20612호 제5조"),
    Row(date(2025, 1, 1), None, ExpatExemption(182,
        ", 해외신탁명세를 낼 때 해외금융계좌정보를 함께 낸 자(제6호), 조세조약에 따라 체약상대국 거주자로 인정된 자(제7호) — {days}일과 제6호·제7호는 2025.1.1. 이후 개시하는 과세기간·사업연도에 보유하는 계좌부터(부칙 제20612호 제5조 — 역년이 아닌 사업연도의 법인은 2025.1.1. 이후 개시 사업연도 보유분부터)"),
        "제54조제1호·제6호·제7호", HOLDING_YEAR, "부칙 제20612호 제5조"),
)

SUBSIDIARY_DISPOSAL = (
    Row(REFORM, date(2023, 1, 1), "",
        "국제조세조정에 관한 법률 제58조제1항", HOLDING_YEAR),
    Row(date(2023, 1, 1), None, ". 주식을 양도하거나 청산해 해외직접투자에 해당하지 않게 된 과세기간·사업연도분도 같음(2022.12.31. 개정으로 더해짐)",
        "국제조세조정에 관한 법률 제58조제1항", HOLDING_YEAR),
)
