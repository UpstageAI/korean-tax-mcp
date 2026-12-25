"""국세기본법 제45조의2 경정청구 기한. 원문 대조 기준일 2026-12-03."""
from calendar import monthrange
from datetime import date, datetime, timedelta, timezone
from typing import Literal

from . import law as _law
from .periods import next_open_day

Reason = Literal[
    "과다 신고", "결손금·환급 과소", "세액공제 과소", "부칙 제6조제3항 이월세액공제 과소",
    "판결 등 확정", "불복 결정 확정", "제3자 귀속 변경", "조세조약 상호합의",
    "다른 과세기간 연동", "다른 세목 연동",
    "관청 처분 취소", "계약 해제·취소", "계산 불능 사유 소멸", "시행령상 유사 사유",
]
Filing = Literal["기한 내", "기한후", "미신고"]

LAW = "국세기본법 제45조의2"
DECREE = "국세기본법 시행령 제25조의2"
LAW_URL = "https://www.law.go.kr/lsInfoP.do?efYd=20261002&lsiSeq=289999"
DECREE_URL = "https://law.go.kr/LSW/lsLinkCommonInfo.do?chrClsCd=010202&lspttninfSeq=69653"
VERIFIED = date(2026, 12, 3)

ORDINARY_SHORTFALL = (
    "과세표준신고서 또는 기한후과세표준신고서에 기재된 결손금액, 세액공제액 또는 환급세액"
    "(각 세법에 따라 결정 또는 경정이 있는 경우에는 해당 결정 또는 경정 후의 결손금액, 세액공제액 또는 환급세액을 말한다)이 "
    "세법에 따라 신고하여야 할 결손금액, 세액공제액 또는 환급세액에 미치지 못할 때"
)
ORDINARY = {
    "과다 신고": (1, "과세표준신고서 또는 기한후과세표준신고서에 기재된 과세표준 및 세액(각 세법에 따라 결정 또는 경정이 있는 경우에는 해당 결정 또는 경정 후의 과세표준 및 세액을 말한다)이 세법에 따라 신고하여야 할 과세표준 및 세액을 초과할 때"),
    "결손금·환급 과소": (2, ORDINARY_SHORTFALL),
    "세액공제 과소": (2, ORDINARY_SHORTFALL),
    "부칙 제6조제3항 이월세액공제 과소": (2, ORDINARY_SHORTFALL),
}
ORDINARY_TEXT = (
    "과세표준신고서를 법정신고기한까지 제출한 자 및 제45조의3제1항에 따른 기한후과세표준신고서를 제출한 자는 "
    "다음 각 호의 어느 하나에 해당할 때에는 최초신고 및 수정신고한 국세의 과세표준 및 세액의 결정 또는 경정을 "
    "법정신고기한이 지난 후 5년 이내에 관할 세무서장에게 청구할 수 있다."
)
INCREASE_TEXT = (
    "다만, 결정 또는 경정으로 인하여 증가된 과세표준 및 세액에 대하여는 해당 처분이 있음을 안 날"
    "(처분의 통지를 받은 때에는 그 받은 날)부터 3개월 이내(법정신고기한이 지난 후 5년 이내로 한정한다)에 경정을 청구할 수 있다."
)
LATER_TEXT = (
    "과세표준신고서를 법정신고기한까지 제출한 자 또는 국세의 과세표준 및 세액의 결정을 받은 자는 "
    "다음 각 호의 어느 하나에 해당하는 사유가 발생하였을 때에는 제1항에서 규정하는 기간에도 불구하고 "
    "그 사유가 발생한 것을 안 날부터 3개월 이내에 결정 또는 경정을 청구할 수 있다."
)
FINAL_CHANGE = (
    "최초의 신고ㆍ결정 또는 경정에서 과세표준 및 세액의 계산 근거가 된 거래 또는 행위 등이 그에 관한 "
    "제7장에 따른 심사청구, 심판청구, 「감사원법」에 따른 심사청구에 대한 결정이나 소송에 대한 판결"
    "(판결과 같은 효력을 가지는 화해나 그 밖의 행위를 포함한다)에 의하여 다른 것으로 확정되었을 때"
)
LINKED_CHANGE = (
    "결정 또는 경정으로 인하여 그 결정 또는 경정의 대상이 된 과세표준 및 세액과 연동된 다른 세목"
    "(같은 과세기간으로 한정한다)이나 연동된 다른 과세기간(같은 세목으로 한정한다)의 과세표준 또는 세액이 "
    "세법에 따라 신고하여야 할 과세표준 또는 세액을 초과할 때"
)
LATER = {
    "판결 등 확정": (1, FINAL_CHANGE),
    "불복 결정 확정": (1, FINAL_CHANGE),
    "제3자 귀속 변경": (2, "소득이나 그 밖의 과세물건의 귀속을 제3자에게로 변경시키는 결정 또는 경정이 있을 때"),
    "조세조약 상호합의": (3, "조세조약에 따른 상호합의가 최초의 신고ㆍ결정 또는 경정의 내용과 다르게 이루어졌을 때"),
    "다른 과세기간 연동": (4, LINKED_CHANGE),
    "다른 세목 연동": (4, LINKED_CHANGE),
}
DELEGATION = "제1호부터 제4호까지와 유사한 사유로서 대통령령으로 정하는 사유가 해당 국세의 법정신고기한이 지난 후에 발생하였을 때"
DECREED = {
    "관청 처분 취소": (1, "최초의 신고ㆍ결정 또는 경정을 할 때 과세표준 및 세액의 계산 근거가 된 거래 또는 행위 등의 효력과 관계되는 관청의 허가나 그 밖의 처분이 취소된 경우"),
    "계약 해제·취소": (2, "최초의 신고ㆍ결정 또는 경정을 할 때 과세표준 및 세액의 계산 근거가 된 거래 또는 행위 등의 효력과 관계되는 계약이 해제권의 행사에 의하여 해제되거나 해당 계약의 성립 후 발생한 부득이한 사유로 해제되거나 취소된 경우"),
    "계산 불능 사유 소멸": (3, "최초의 신고ㆍ결정 또는 경정을 할 때 장부 및 증거서류의 압수, 그 밖의 부득이한 사유로 과세표준 및 세액을 계산할 수 없었으나 그 후 해당 사유가 소멸한 경우"),
    "시행령상 유사 사유": (4, "제1호부터 제3호까지의 규정과 유사한 사유에 해당하는 경우"),
}


def _calendar_end(anchor: date, months: int) -> date:
    # 국세기본법 제4조 및 민법 제157조·제160조. 다음 날을 기산일로 역산한다.
    start = anchor + timedelta(days=1)
    year, month = divmod(start.year * 12 + start.month - 1 + months, 12)
    month += 1
    if start.day > monthrange(year, month)[1]:
        return date(year, month, monthrange(year, month)[1])
    return date(year, month, start.day) - timedelta(days=1)


_FIXED_HOLIDAYS = {(1, 1), (3, 1), (5, 1), (5, 5), (6, 6), (8, 15), (10, 3), (12, 25)}


def _roll_deadline(day: date, holidays: set[date]) -> date:
    # 국세기본법 제5조제1항. 변동 공휴일은 확인한 달력에서 입력받는다.
    return next_open_day(day, lambda d: (
        d.weekday() >= 5 or d in holidays or (d.month, d.day) in _FIXED_HOLIDAYS
        or ((d.month, d.day) == (10, 9) and d.year >= 2013)
        or ((d.month, d.day) == (7, 17) and d.year >= 2026)
    ))


def assess(
    tax: str,
    filing_deadline: date,
    filing: Filing,
    reason: Reason,
    known_on: date | None = None,
    *,
    as_of: date | None = None,
    event_on: date | None = None,
    tax_determined: bool | None = None,
    increased_assessment: bool | None = None,
    additional_holidays: list[date] | None = None,
    jurisdiction: Literal["국세", "지방세"] = "국세",
) -> dict:
    if jurisdiction == "지방세" or any(name in tax for name in (
        "지방세", "취득세", "등록면허세", "재산세", "지방소득세", "주민세", "자동차세",
        "지역자원시설세", "지방교육세", "지방소비세", "레저세", "담배소비세",
    )):
        return {
            "세목": tax, "구분": "지방세", "근거": [{"조문": "지방세기본법 제50조"}],
            "기간 규칙": {
                "통상 청구(제1항)": "법정신고기한이 지난 후 5년 이내 — 지방세법에 따른 결정 또는 경정이 있으면 그 결정·경정이 있음을 안 날(통지를 받았으면 통지받은 날)부터 90일 이내(법정신고기한이 지난 후 5년 이내로 한정)",
                "후발적 사유(제2항)": "제1항의 기간에도 불구하고 그 사유가 발생한 것을 안 날부터 90일 이내",
            },
            "국세와 다른 점": [
                "기간 단위가 3개월이 아니라 90일(제1항 괄호·제2항)",
                "후발적 사유는 세 가지 — 심판청구·감사원법 심사청구에 대한 결정이나 소송의 판결로 다른 것으로 확정(제1호), 조세조약 상호합의(제2호), 이와 유사한 사유로서 대통령령으로 정하는 사유(제3호). 국세기본법의 제3자 귀속 변경·연동 세목/과세기간 호는 없음",
                "통상 청구 사유는 과세표준·세액 초과(제1호)와 환급세액 과소(제2호) — 결손금·세액공제 호는 없음",
                "지방소득세를 특별징수로 납부한 특별징수의무자·그 소득이 있는 자는 '특별징수세액의 납부기한이 지난 후'부터 셈(제6항)",
            ],
            "청구 뒤": "지방자치단체의 장은 청구받은 날부터 2개월 이내에 결정·경정하거나 이유 없다는 것을 통지(제3항) — 그 기간 안에 통지를 받지 못하면 2개월이 되는 날의 다음 날부터 이의신청·심판청구·감사원 심사청구 가능(제4항)",
            "확인 필요": ["이 도구는 지방세의 청구 마감일을 계산하지 않음 — 위 기간으로 직접 세고, 기한이 토·일요일·공휴일이면 지방세기본법의 기한 특례를 확인",
                       "law_article(law_name='지방세기본법', article='제50조', as_of=청구일)로 그날 조문과 시행령의 후발적 사유 확인"],
            "원문 대조": "지방세기본법 제50조 — 2026.10.2. 시행본",
        }

    today = as_of or _law.today_date()
    ordinary = reason in ORDINARY
    checks = ["선택한 사유의 원문 요건에 실제 사실관계와 증빙이 들어맞는지 확인."]
    result = {
        "세목": tax, "구분": "통상" if ordinary else "후발적", "기준일": today.isoformat(),
        "원문 대조 기준일": VERIFIED.isoformat(), "근거": [], "적용례": [],
        "기간 규칙": None, "달력상 말일": None, "청구 마감일": None, "기한 경과": None, "확인 필요": checks,
    }

    def cite(article: str, quote: str) -> None:
        result["근거"].append({
            "조문": article, "원문": quote, "출처": DECREE_URL if article.startswith(DECREE) else LAW_URL,
        })

    holidays = set(additional_holidays or ())
    # 국세기본법 제5조제1항 — 신고기한이 토·일요일·공휴일이면 그 다음 날이 기한이다. 달력 날짜를 그대로 넣어도 실제 법정신고기한으로 센다.
    entered = filing_deadline
    filing_deadline = _roll_deadline(entered, holidays)
    if filing_deadline != entered:
        result["신고기한 보정"] = (
            f"입력한 신고기한({entered.isoformat()})은 토·일요일 또는 공휴일이라 그 다음 날 {filing_deadline.isoformat()}을 법정신고기한으로 봄"
            "(국세기본법 제5조제1항)")
    if any(word in tax for word in ("원천징수", "연말정산", "원천세")):
        checks.append("원천징수·연말정산분은 제5항 준용 — 청구인은 지급명세서를 제출기한까지 제출한 원천징수의무자 또는 원천징수대상자"
                      "(비거주자·외국법인은 제외, 다만 원천징수의무자의 폐업 등 대통령령으로 정하는 사유가 있으면 청구 가능)이고, "
                      "기간은 '법정신고기한이 지난 후'가 아니라 연말정산세액 또는 원천징수세액의 납부기한이 지난 후부터 셈 — filing_deadline에 그 납부기한을 넣었는지 확인.")
    if "종합부동산세" in tax:
        checks.append("종합부동산세를 부과·고지받은 자는 제6항 준용 — 기간은 종합부동산세의 납부기한이 지난 후부터 세고(filing_deadline에 납부기한), "
                      "제1호의 '신고서에 기재된 과세표준 및 세액'은 납부고지서에 기재된 과세표준 및 세액으로 봄. "
                      "제6항은 2023.1.1. 시행 — 통상 청구(제1항 준용)는 그 전에 납세의무가 성립한 분이면 2023.1.1. 당시 납부기한이 지난 날부터 5년이 지나지 않은 경우에, "
                      "후발적 사유 청구(제2항 준용)는 2023.1.1. 당시 납부기한이 지난 날부터 5년이 지나지 않았고 2023.1.1. 이후 그 사유가 발생한 경우에 적용(법률 제19189호 부칙 제5조제3항제1호·제2호).")
    if today > VERIFIED:
        checks.append("원문 대조 기준일 이후 시행본과 부칙 확인.")
    if today < date(2010, 2, 18) or (ordinary and filing_deadline < date(2010, 1, 1)):
        checks.append("구법 시행본과 적용례 확인.")
        return result
    if any(day and day.year > 9993 for day in (filing_deadline, known_on)):
        checks.append("지원하는 날짜 범위 안의 법정신고기한과 안 날 입력.")
        return result
    if event_on and (event_on > today or (known_on and event_on > known_on)):
        checks.append("사유 발생일은 판정 기준일과 안 날보다 늦을 수 없음.")
        return result
    if known_on and known_on > today and (not ordinary or increased_assessment):
        checks.append("안 날이 판정 기준일보다 늦음.")
        return result

    if ordinary:
        number, quote = ORDINARY[reason]
        cite(f"{LAW} 제1항 본문", ORDINARY_TEXT)
        cite(f"{LAW} 제1항제{number}호", quote)
        if filing == "미신고":
            checks.append("기한 내 신고 또는 적법한 기한후신고 여부 확인. 원천징수·연말정산 또는 종합부동산세 부과·고지는 제5항·제6항 확인.")
            return result
        if filing == "기한후":
            if today < date(2020, 1, 1):
                checks.append("기한후신고자의 제1항 청구 적용 전임.")
                return result
            checks.append("제45조의3제1항에 따라 세무서의 결정 통지 전에 기한후과세표준신고서를 제출했는지 확인.")
            result["적용례"].append("법률 제16841호 부칙 제5조")
        if today <= filing_deadline:
            checks.append("제1항의 청구기간은 법정신고기한이 지난 뒤 시작.")
        limit = _calendar_end(filing_deadline, 60)
        old_limit = _calendar_end(filing_deadline, 36)
        if today < date(2015, 1, 1) or _roll_deadline(old_limit, holidays) < date(2015, 1, 1):
            limit = old_limit
        result["기간 규칙"] = "법정신고기한 경과 후 3년" if limit == old_limit else "법정신고기한 경과 후 5년"
        result["적용례"].append("법률 제12848호 부칙 제7조")
        if reason in ("세액공제 과소", "부칙 제6조제3항 이월세액공제 과소"):
            result["적용례"].append("법률 제20611호 부칙 제6조제2항·제3항")
            if today < date(2025, 1, 1):
                checks.append("세액공제액을 포함한 개정 제1항제2호는 2025-01-01 이후 청구분부터 적용.")
                return result
            if reason == "부칙 제6조제3항 이월세액공제 과소":
                checks.append("조세특례제한법 제144조제1항, 법인세법 제57조제2항 본문 또는 소득세법 제57조제2항 본문의 이월세액공제액인지 확인.")
                if limit < date(2025, 12, 31):
                    limit = date(2025, 12, 31)
                    result["기간 규칙"] = "부칙에 따라 2025-12-31까지"
            else:
                checks.append("2025년 말 한시 적용례의 이월세액공제액이면 해당 사유 유형을 선택.")
        if increased_assessment is None:
            checks.append("증액 결정·경정분이면 제1항 단서가 적용되므로 처분 통지 수령일(통지가 없으면 처분을 안 날) 확인.")
        if increased_assessment:
            cite(f"{LAW} 제1항 단서", INCREASE_TEXT)
            result["적용례"].append("법률 제20611호 부칙 제6조제1항")
            if known_on is None:
                checks.append("통지를 받은 날 또는 처분을 안 날 입력.")
                return result
            three_months = _calendar_end(known_on, 3)
            use_three_months = today >= date(2025, 1, 1) and three_months >= date(2025, 1, 1)
            short_limit = three_months if use_three_months else known_on + timedelta(days=90)
            limit = min(limit, short_limit)
            short_term = "3개월" if use_three_months else "90일"
            result["기간 규칙"] += f" 상한과 처분을 안 날부터 {short_term} 중 먼저 도래하는 기한"
    else:
        cite(f"{LAW} 제2항 본문", LATER_TEXT)
        if reason in DECREED:
            number, quote = DECREED[reason]
            cite(f"{LAW} 제2항제5호", DELEGATION)
            cite(f"{DECREE} 제{number}호", quote)
            if reason == "시행령상 유사 사유":
                if (event_on or known_on or today) < date(2019, 2, 12):
                    checks.append("2019-02-12 전 시행령상 유사 사유는 당시 호 번호와 범위 확인.")
                checks.append("시행령 제1호부터 제3호까지와의 유사성은 구체적 사실관계로 확인.")
            if (event_on or known_on) and (event_on or known_on) <= filing_deadline:
                checks.append("제2항제5호는 법정신고기한 후에 발생한 사유에 적용.")
                return result
            if event_on is None:
                checks.append("실제 사유 발생일이 법정신고기한 후인지 확인.")
        else:
            number, quote = LATER[reason]
            cite(f"{LAW} 제2항제{number}호", quote)
            if number in (1, 4):
                result["적용례"].append("법률 제19189호 부칙 제5조")
            if reason == "불복 결정 확정":
                checks.append("제2항제1호의 결정은 심사청구·심판청구·감사원법에 따른 심사청구에 대한 결정 — 이의신청에 대한 결정은 열거되어 있지 않음.")
            if reason in ("불복 결정 확정", "다른 세목 연동"):
                if (event_on or known_on or today) < date(2023, 1, 1):
                    checks.append("2023-01-01 이후 불복 결정 확정 또는 과세표준·세액 결정·경정부터 적용.")
                    return result
                if event_on is None:
                    checks.append("확정일 또는 결정·경정일이 2023-01-01 이후인지 확인.")
        if filing != "기한 내" and tax_determined is not True:
            checks.append("기한 내 신고자 외에는 국세의 과세표준 및 세액의 결정을 받았는지 확인.")
            if tax_determined is False:
                return result
        if known_on is None:
            checks.append("사유가 발생한 것을 안 날 입력.")
            return result
        old_limit = _calendar_end(known_on, 2)
        if today < date(2016, 1, 1) or _roll_deadline(old_limit, holidays) < date(2016, 1, 1):
            limit = old_limit
            result["기간 규칙"] = "사유를 안 날부터 2개월"
        else:
            limit = _calendar_end(known_on, 3)
            result["기간 규칙"] = "사유를 안 날부터 3개월"
        result["적용례"].append("법률 제13552호 부칙 제2조")
        if filing_deadline >= date(2010, 1, 1) and (filing == "기한 내" or (filing == "기한후" and today >= date(2020, 1, 1))):
            end3 = _roll_deadline(_calendar_end(filing_deadline, 36), holidays)
            three = today < date(2015, 1, 1) or end3 < date(2015, 1, 1)          # 제1항 경로와 같은 조건(법률 제12848호 부칙 제7조)
            ordinary_end = end3 if three else _roll_deadline(_calendar_end(filing_deadline, 60), holidays)
            result["제1항 통상 청구"] = (
                f"제2항의 기간은 '제1항에서 규정하는 기간에도 불구하고' 더해지는 기간 — 위 마감일이 지났어도 법정신고기한이 지난 후 {3 if three else 5}년({ordinary_end.isoformat()}"
                + ("까지, 이미 지남)" if today > ordinary_end else "까지)")
                + " 안이고 제1항 각 호(과세표준·세액 과다 신고 등)에 해당하면 제1항의 통상 청구를 할 수 있음. 결정·경정을 받았으면 제1항 단서의 기간을, "
                  "원천징수·연말정산분(제5항)과 종합부동산세 부과·고지분(제6항)은 납부기한이 지난 후부터 세는 기간을 따로 확인")

    deadline = _roll_deadline(limit, holidays)
    if additional_holidays is None:
        checks.append("음력·대체·선거·임시 공휴일을 확인해 추가 공휴일을 입력하면 제5조 보정이 반영됨.")
    checks.append("개별 기한 연장(제6조)이 있는지, 신고기한·납부기한 만료일에 국세정보통신망이 대통령령으로 정하는 장애로 가동이 정지되어 전자신고·전자납부를 할 수 없었는지(장애가 복구되어 신고·납부할 수 있게 된 날의 다음 날이 기한, 제5조제3항) 확인.")
    result["기간 계산 근거"] = ("국세기본법 제4조(기간의 계산은 민법에 따름), 민법 제157조(초일 불산입)·제160조(역에 의한 계산), "
                          "국세기본법 제5조제1항(기한이 토·일요일·공휴일·대체공휴일·노동절이면 그 다음 날 — 2026.10.2. 시행본 문언)")
    result.update({
        "달력상 말일": limit.isoformat(),
        "청구 마감일": deadline.isoformat(),
        "기한 경과": today > deadline,
    })
    return result
