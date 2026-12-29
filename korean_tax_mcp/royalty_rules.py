"""사용료 안내의 적용표. start·end는 date_basis에 적힌 입력 날짜의 구간이다.

첫 지급일은 안내 범위의 시작이다. 제공일·신청일·사업연도 개시일은 그보다
앞설 수 있어 종전 규정의 열린 시작을 date.min으로 표시한다.
새 행에 구분값을 추가하면 royalty_withholding의 해당 분기(예: _claim의 '말일'·'11일(경과조치)' 비교)도 확인한다.
"""
from datetime import date
from typing import NamedTuple

from .effective_dates import EffectiveRow as Row

FIRST_PAYMENT = date(2016, 1, 1)
PAYMENT = "지급일"
FISCAL_START = "과세연도 개시일(미입력 시 역년 전제로 지급일)"
STATEMENT_DUE = "제출기한 도래일(다음 연도 2월 말일 전제로 지급일을 대입)"
APPLICATION = "제한세율 적용 신청일(지급일 시행본을 먼저 고르고 신청일이 있으면 별도 확인)"

class DomesticRate(NamedTuple):
    national_percent: float
    local_share: float  # 본세에 곱하는 비율

    @property
    def local_percent(self) -> float:
        return round(self.national_percent * self.local_share, 4)


DOMESTIC_RATE = (
    Row(FIRST_PAYMENT, None, DomesticRate(20.0, 0.1),
        "법인세법 제98조제1항·소득세법 제156조제1항, 지방세법 제103조의52제1항·제103조의18제1항", PAYMENT),
)
TREATY_SERVICE_FROM = date(2017, 1, 1)
SERVICE_RATE = (
    Row(date.min, TREATY_SERVICE_FROM, 0, "법인세법 제93조제6호", "국외 용역 제공일(미입력 시 지급일)"),
    Row(TREATY_SERVICE_FROM, None, 3, "법인세법 제93조제6호·제98조제1항제2호 단서(2019.1.1.부터 제4호 단서)", "국외 용역 제공일(미입력 시 지급일)",
        "법률 제14386호(2016.12.20.), 부칙 제11조 — 시행 전 국외 제공분은 종전 규정"),
)
HO_RENUMBER_FROM = date(2019, 1, 1)
WITHHOLDING_ITEMS = (
    Row(FIRST_PAYMENT, HO_RENUMBER_FROM, ("제3호", "제2호",
        " 2018.12.31.까지 시행본은 제3호({group}의 소득: 100분의 20)이고 2019.1.1. 시행본부터 제6호({amendment}) — 세율은 같고 호 번호만 다름"),
        "법인세법 제98조제1항·소득세법 제156조제1항", PAYMENT),
    Row(HO_RENUMBER_FROM, None, ("제6호", "제4호", ""), "법인세법 제98조제1항·소득세법 제156조제1항", PAYMENT,
        "법률 제16008호(2018.12.24.)·법률 제16104호(2018.12.31.) — 세율은 같음"),
)
SOURCE_ITEM_C_FROM = date(2020, 1, 1)
SOURCE_ITEM_C = (
    Row(FIRST_PAYMENT, SOURCE_ITEM_C_FROM, False, "구 법인세법 제93조제8호·소득세법 제119조제10호 단서 후문", PAYMENT),
    Row(SOURCE_ITEM_C_FROM, None, True, "법인세법 제93조제8호·소득세법 제119조제10호 다목", PAYMENT,
        "부칙 <제16833호, 2019.12.31.> 제8조·<제16834호, 2019.12.31.> 제10조 — 2020.1.1. 이후 지급하는 소득분부터"),
)
RATE_SPECIAL_FROM = date(2021, 1, 1)
LOCAL_RATE_SPECIAL = (
    Row(FIRST_PAYMENT, RATE_SPECIAL_FROM, False, "구 국제조세조정에 관한 법률 제29조", PAYMENT),
    Row(RATE_SPECIAL_FROM, None, True, "법인세법 제98조의7·소득세법 제156조의8", PAYMENT, "신설(법률 제17652호·제17757호)"),
)
SUBSTANCE_ARTICLE = (
    Row(FIRST_PAYMENT, date(2021, 1, 1), "구 국제조세조정에 관한 법률 제2조의2(2021.1.1.부터 제3조)", "구 국제조세조정에 관한 법률 제2조의2", PAYMENT),
    Row(date(2021, 1, 1), None, "국제조세조정에 관한 법률 제3조", "국제조세조정에 관한 법률 제3조", PAYMENT, "2021.1.1. 전부개정(법률 제17651호)"),
)
PROOF_DOC_FROM = date(2023, 1, 1)
PROOF_DOCUMENTS = (
    Row(FIRST_PAYMENT, PROOF_DOC_FROM, False, "법인세법 제98조의6·소득세법 제156조의6", "신청일(안내는 지급일 기준)"),
    Row(PROOF_DOC_FROM, None, True, "법인세법 제98조의6·소득세법 제156조의6", "신청일(안내는 지급일 기준)",
        "법률 제19193호 부칙 제14조·제19196호 부칙 제9조 — 2023.1.1. 이후 신청분부터"),
)
FILING_DUTY_FROM = date(2026, 1, 1)
FILING_DUTY = (
    Row(date.min, FILING_DUTY_FROM, False, "법인세법 제98조의6·소득세법 제156조의6", APPLICATION),
    Row(FILING_DUTY_FROM, None, True, "법인세법 제98조의6제4항·소득세법 제156조의6제4항", APPLICATION,
        "부칙 <제21217호, 2025.12.23.> 제13조·<제21221호, 2025.12.23.> 제10조 — 2026.1.1. 이후 제한세율 적용을 신청하는 경우부터"),
)
EXEMPT_APP_SERVICE_FROM = date(2026, 1, 1)
SERVICE_EXEMPT_APPLICATION = (
    Row(FIRST_PAYMENT, EXEMPT_APP_SERVICE_FROM, False, "법인세법 제98조의4제1항", "소득 발생일(안내는 지급일 기준)"),
    Row(EXEMPT_APP_SERVICE_FROM, None, True, "법인세법 제98조의4제1항", "소득 발생일(안내는 지급일 기준)",
        "법률 제20613호 부칙 제10조 — 시행 전 발생분은 종전"),
)
CLAIM_11TH_FROM = date(2018, 12, 1)
CLAIM_START = (
    Row(FIRST_PAYMENT, CLAIM_11TH_FROM, "말일", "법인세법 제98조의6·소득세법 제156조의6", "원천징수일(지급일)"),
    Row(CLAIM_11TH_FROM, date(2024, 1, 1), "11일(경과조치)", "법인세법 제98조의6·소득세법 제156조의6", "원천징수일(지급일)",
        "법률 제19930호 부칙 제7조·제19933호 부칙 제9조 — 2024.1.1. 당시 '개정규정에 따른 기간'이 끝나지 않은 2018.12. 이후 원천징수분(2018.12.분: 2019.1.11.~2024.1.10.)"),
    Row(date(2024, 1, 1), None, "11일", "", "원천징수일(지급일)"),
)
CLAIM_LATE_CAUSE_FROM = date(2020, 1, 1)
CLAIM_LATE_CAUSE = (
    Row(FIRST_PAYMENT, CLAIM_LATE_CAUSE_FROM, False, "법인세법 제98조의6·소득세법 제156조의6", PAYMENT),
    Row(CLAIM_LATE_CAUSE_FROM, None, True, "법인세법 제98조의6·소득세법 제156조의6", PAYMENT,
        "법률 제16833호 부칙 제10조·제16834호 부칙 제12조 — 2020.1.1. 이후 지급분부터"),
)


class StatementRate(NamedTuple):
    missing: int
    late: float
    note: str
    corporate_basis: str = ""
    individual_basis: str = ""


_CORP_RATE_BASIS = "법률 제14386호 부칙 제1조 단서·제6조"
_INDIVIDUAL_RATE_BASIS = "법률 제14386호 부칙 제6조·제14389호 부칙 제7조"
_CORP_OLD_STATEMENT = "법인세법 제76조제7항"
_PERSONAL_OLD_STATEMENT = "소득세법 제81조제1항"
_CORP_STATEMENT = "법인세법 제75조의7제1항제1호가목"
_PERSONAL_STATEMENT = "소득세법 제81조의11제1항제1호가목"
_STATEMENT_RATE_ARTICLES = _CORP_OLD_STATEMENT + "·" + _PERSONAL_OLD_STATEMENT
_STATEMENT_RATE_CHANGE = "제출기한이 2018.1.1. 이후 도래하는 분부터(법률 제14386호 부칙 제1조 단서·제6조, 제14389호 부칙 제1조 단서·제7조) — 2017년 지급분의 기한이 2018.2.28."
STATEMENT_RATE = (
    Row(FIRST_PAYMENT, date(2017, 1, 1), StatementRate(2, 1, " — 제출기한이 2017.12.31.까지 도래하는 분의 율(2018.1.1. 이후 기한이 도래하는 분부터 1%·0.5%)",
        _CORP_RATE_BASIS, _INDIVIDUAL_RATE_BASIS),
        _STATEMENT_RATE_ARTICLES, STATEMENT_DUE, _STATEMENT_RATE_CHANGE),
    Row(date(2017, 1, 1), date(2018, 1, 1), StatementRate(1, 0.5, " — 제출기한이 2018.1.1. 이후 도래하는 분부터 적용(휴업·폐업으로 기한이 2017.12.31. 이전에 도래했으면 2%·1%)",
        _CORP_RATE_BASIS, _INDIVIDUAL_RATE_BASIS),
        _STATEMENT_RATE_ARTICLES, STATEMENT_DUE, _STATEMENT_RATE_CHANGE),
    Row(date(2018, 1, 1), date(2019, 1, 1), StatementRate(1, 0.5, ""),
        _CORP_STATEMENT + "·" + _PERSONAL_OLD_STATEMENT, STATEMENT_DUE, _STATEMENT_RATE_CHANGE),
    Row(date(2019, 1, 1), None, StatementRate(1, 0.5, ""),
        _CORP_STATEMENT + "·" + _PERSONAL_STATEMENT, STATEMENT_DUE, _STATEMENT_RATE_CHANGE),
)
CORP_STATEMENT_ARTICLE = (
    Row(FIRST_PAYMENT, date(2018, 1, 1), "법인세법 제76조제7항제1호(2018.12.31.까지 시행본)", _CORP_OLD_STATEMENT, STATEMENT_DUE),
    Row(date(2018, 1, 1), date(2019, 1, 1), _CORP_STATEMENT + "(2019.1.1. 신설, 법률 제16008호 — 2019.1.1. 전에 개시한 사업연도에는 제76조제7항제1호, 율 같음)",
        _CORP_STATEMENT, STATEMENT_DUE, "2019.1.1. 신설, 법률 제16008호 — 2018년 지급분의 제출기한(2019.2.28.)부터"),
    Row(date(2019, 1, 1), None, _CORP_STATEMENT, _CORP_STATEMENT, STATEMENT_DUE),
)
PERSONAL_STATEMENT_ARTICLE = (
    Row(FIRST_PAYMENT, date(2019, 1, 1), "소득세법 제81조제1항제1호(2019.12.31.까지 시행본)", _PERSONAL_OLD_STATEMENT, STATEMENT_DUE),
    Row(date(2019, 1, 1), date(2020, 1, 1), _PERSONAL_STATEMENT + "(2020.1.1. 신설, 법률 제16834호 — 부칙 제2조제1항이 '시행 이후 발생하는 소득분부터'라 2019년 발생 소득분은 제81조제1항제1호로 볼 여지, 율 같음)",
        _PERSONAL_STATEMENT, STATEMENT_DUE, "2020.1.1. 신설, 법률 제16834호 — 2019년 지급분의 제출기한(2020.2.29.)부터"),
    Row(date(2020, 1, 1), None, _PERSONAL_STATEMENT, _PERSONAL_STATEMENT, STATEMENT_DUE),
)

PENALTY_NAME = (
    Row(FIRST_PAYMENT, date(2021, 1, 1), "원천징수납부 등 불성실가산세(2021.1.1.부터 조 제목은 원천징수 등 납부지연가산세)", "국세기본법 제47조의5", PAYMENT),
    Row(date(2021, 1, 1), None, "원천징수 등 납부지연가산세", "국세기본법 제47조의5", PAYMENT,
        "2021.1.1. 시행본부터 — 제목을 바꾼 개정 법률 번호는 미확인. 법률 제17758호 부칙 제24조제7항은 '납부고지' 용어만 고침"),
)
PENALTY_CAP = (
    Row(FIRST_PAYMENT, date(2020, 1, 1), "두 금액 합계는 세액의 10% 한도(2019.12.31.까지 납세의무 성립분 — 50% 한도와 납부고지 뒤 기간분은 2020.1.1. 이후 성립분부터, 법률 제16841호 부칙 제21조)",
        "국세기본법 제47조의5제1항", "납세의무 성립일(안내는 지급일 기준)"),
    Row(date(2020, 1, 1), None, "두 금액 합계는 세액의 10% 한도이고, 납부고지 뒤 기간분까지 더한 전체는 50% 한도(2020.1.1. 이후 납세의무 성립분 — 법률 제16841호 부칙 제21조)",
        "국세기본법 제47조의5제1항", "납세의무 성립일(안내는 지급일 기준)", "2020.1.1. 이후 납세의무 성립분(법률 제16841호 부칙 제21조)"),
)
PENALTY_PERIOD = (
    Row(FIRST_PAYMENT, date(2026, 12, 1), False, "국세기본법 제47조의5제1항제2호", "법정납부기한 도래일(매월 납부 전제로 지급일을 대입)"),
    Row(date(2026, 12, 1), None, True, "국세기본법 제47조의5제1항제2호", "법정납부기한 도래일(매월 납부 전제로 지급일을 대입)",
        "법률 제22143호 부칙 제5조제1항 — 2027.1.1. 이후 법정납부기한이 도래하는 분부터. 원천징수세액의 법정납부기한은 지급일 다음 달 10일이므로 "
        "2026.12.1. 이후 지급분이 해당한다(반기별 납부 승인자는 반기 마지막 달의 다음 달 10일)."),
)

_OLD_LOCAL = "지방세기본법 제53조의5(2017.3.27.까지 — 2017.3.28.부터 제56조"
_HALF_YEAR = ". 반기별 납부가 이 원천징수세액에도 적용된다면(적용 여부는 해석례가 없어 '납부' 안내대로 미정) 2017.1.1.~3.27. 지급분의 납부기한이 2017.7.10.이 되어 제56조로 볼 여지(법률 제14474호 부칙 제9조, 율·한도 같음)"
_MONTHLY = ". 2017.3.1.~3.27. 지급분은 납부기한이 2017.4.10.이라 제56조로 볼 여지, 법률 제14474호 부칙 제9조 — 율·한도는 같음"
LOCAL_PENALTY = (
    Row(FIRST_PAYMENT, date(2017, 1, 1), _OLD_LOCAL + ")", "지방세기본법 제53조의5", PAYMENT),
    Row(date(2017, 1, 1), date(2017, 3, 1), _OLD_LOCAL + _HALF_YEAR + ")", "지방세기본법 제53조의5", PAYMENT, "법률 제14474호 부칙 제9조"),
    Row(date(2017, 3, 1), date(2017, 3, 28), _OLD_LOCAL + _MONTHLY + _HALF_YEAR + ")", "지방세기본법 제53조의5", PAYMENT, "법률 제14474호 부칙 제9조"),
    Row(date(2017, 3, 28), None, "지방세기본법 제56조", "지방세기본법 제56조", PAYMENT,
        "법률 제14474호 전부개정, 지방세법 제103조의29제4항·제103조의13제3항의 인용 조문"),
)
CUSTOMS_MIXED_ROYALTIES = (
    Row(FIRST_PAYMENT, date(2021, 1, 1), "2020.12.31.까지 시행본의 시행령 제19조제6항은 '권리사용료의 산출에 필요한 세부사항은 관세청장이 정한다'였고, 수입물품과 관련 없는 대가가 섞이면 관련분만 가산한다는 문언은 2021.1.1. 시행(대통령령 제31088호)부터 — "
        "관세는 수입신고일 기준이라 그 날짜의 시행본으로 확인", "관세법 시행령 제19조제6항", "수입신고일(안내는 지급일 기준)"),
    Row(date(2021, 1, 1), None, "권리사용료에 수입물품과 관련 없는 물품이나 국내 생산·그 밖의 사업 활동 대가가 섞여 있으면 수입물품과 관련된 권리사용료만큼만 가산(시행령 제19조제6항, 2021.1.1. 시행 — 대통령령 제31088호)",
        "관세법 시행령 제19조제6항", "수입신고일(안내는 지급일 기준)", "대통령령 제31088호, 2020.10.7., 부칙 제1조"),
)
ICTCA_NEW_FROM = date(2021, 1, 1)
TRANSFER_PRICING_REFORM = (
    Row(date.min, ICTCA_NEW_FROM, False, "구 국제조세조정에 관한 법률 제4조·제9조·제11조", FISCAL_START),
    Row(ICTCA_NEW_FROM, None, True, "국제조세조정에 관한 법률 제7조·제13조·제16조", FISCAL_START,
        "국제조세조정에 관한 법률 전부개정(법률 제17651호) — 2021.1.1. 이후 개시하는 과세연도분부터(부칙 제2조)"),
)
INTANGIBLE_METHOD = (
    Row(FIRST_PAYMENT, date(2019, 2, 12), False, "", PAYMENT),
    Row(date(2019, 2, 12), None, True, "구 시행령 제6조의3제4항", PAYMENT, "신설(대통령령 제29525호) → 2021년부터 제13조제3항"),
)
STATEMENT_EXEMPT_FROM = date(2023, 1, 1)
INITIAL_INTANGIBLE_LIMIT = 100_000_000
STATEMENT_EXEMPT_LIMIT = (
    Row(date.min, ICTCA_NEW_FROM, None, "구 국제조세조정에 관한 법률 제11조제1항", FISCAL_START),
    Row(ICTCA_NEW_FROM, STATEMENT_EXEMPT_FROM, None, "법 제16조제2항", FISCAL_START),
    Row(STATEMENT_EXEMPT_FROM, None, INITIAL_INTANGIBLE_LIMIT, "법 제16조제2항 단서·시행령 제36조", FISCAL_START,
        "국제거래명세서 금액 면제(5억·1억·1억): 2023.1.1. 이후 개시하는 과세연도(법률 제19191호 부칙 제2조, 대통령령 제33272호 부칙 제2조)"),
)

US_GENERAL = (
    Row(FIRST_PAYMENT, None, (15.0, "특허·노하우·상표 등 제14조(2)에 해당하지 않는 사용료 — 총액의 15퍼센트"), "한미 조세조약 제14조(1)", PAYMENT),
)
US_COPYRIGHT = (
    Row(FIRST_PAYMENT, None, (10.0, "저작권 또는 문학·연극·음악·예술작품의 생산·재생산권, 라디오·텔레비전 방송용 필름·테이프를 포함한 영화필름 사용료 — 총액의 10퍼센트"), "한미 조세조약 제14조(2)", PAYMENT),
)

# 전체 기간을 함께 안내하는 이자율. 지급일로 하나를 고르지 않는다.
_DAILY_INTEREST_ARTICLE = "국세기본법 시행령 제27조의4"
PENALTY_DAILY_INTEREST = (
    Row(FIRST_PAYMENT, date(2019, 2, 12), "1일 1만분의 3", _DAILY_INTEREST_ARTICLE, "가산세 경과일"),
    Row(date(2019, 2, 12), date(2022, 2, 15), "1일 10만분의 25", _DAILY_INTEREST_ARTICLE, "가산세 경과일", "부칙 <제29534호> 제9조"),
    Row(date(2022, 2, 15), None, "1일 10만분의 22", _DAILY_INTEREST_ARTICLE, "가산세 경과일", "부칙 <제32424호> 제6조"),
)
EDITION_WARNING = (
    Row(FIRST_PAYMENT, date(2026, 1, 1), True, "", "지급일(서식·기본통칙·고시의 대조 범위 안내)"),
    Row(date(2026, 1, 1), None, False, "", "지급일(서식·기본통칙·고시의 대조 범위 안내)"),
)
