"""국세 불복과 지방세 이의신청의 통상 경로 및 기간 계산."""

import json
from datetime import date, timedelta
from pathlib import Path
from typing import Literal

from . import periods
from .verified_window import extended_through as _extended

Disposition = Literal["고지", "경정청구 거부", "과세예고 통지", "세무조사 결과 서면통지", "기타"]
Stage = Literal[
    "없음", "과세전적부심사 결정 받음", "이의신청 결정 받음",
    "심사청구 결정 받음", "심판청구 결정 받음", "이의신청 결정 대기",
    "심사청구 결정 대기", "심판청구 결정 대기", "재조사 결정",
]
CURRENT_LAW_VERIFIED_THROUGH = date(2026, 12, 21)
LAW_DATE = date(2026, 10, 2)
PRIOR_LAW_DATE = date(2026, 8, 11)
TRIBUNAL_VERIFIED_THROUGH = date(2026, 12, 21)
TRIBUNAL_EDITIONS = {
    date(2026, 6, 2): ("제21712호", "https://www.law.go.kr/LSW/lsInfoP.do?efYd=20260602&lsiSeq=286425",
                       "이 법은 공포한 날부터 시행한다."),
    date(2026, 7, 1): ("제21212호", "https://www.law.go.kr/LSW/lsInfoP.do?efYd=20260701&lsiSeq=280373",
                       "제21조제2항, 제22조제4항, 제35조제2항, 제47조의4 및 제47조의5의 개정규정은 2026년 7월 1일부터 시행하고"),
    PRIOR_LAW_DATE: ("제21860호", "https://www.law.go.kr/LSW/lsInfoP.do?efYd=20260811&lsiSeq=288571",
                     "이 법은 공포한 날부터 시행한다."),
    LAW_DATE: ("제21987호", "https://www.law.go.kr/LSW/lsInfoP.do?efYd=20261002&lsiSeq=289999",
               "이 법은 2026년 10월 2일부터 시행한다."),
}
ONE_DAY = timedelta(days=1)
_DATA = Path(__file__).with_name("data")
_EXTRA_HOLIDAY_PROMPT = (
    "기본표 외에 말일을 미루는 임시공휴일 등 추가 휴일을 extra_holidays에 입력하세요. "
    "확인한 추가 휴일이 없으면 빈 목록을 입력하세요."
)
_UNKNOWN_YEAR = "말일이 속한 연도의 공휴일 자료가 미확인입니다. 해당 연도의 공휴일을 확인하세요."


LocalTaxScope = Literal["특별시세", "광역시세", "도세", "특별자치시세", "특별자치도세", "시세", "군세", "구세"]
_LOCAL_RULES = json.loads(
    (_DATA / "local_objection.json").read_text(encoding="utf-8")
)

# 법률 제21987호 시행본. 필요한 구절만 발췌한다.
ARTICLES = {
    "55①": ("55", "그 처분의 취소 또는 변경을 청구하거나 필요한 처분을 청구할 수 있다."),
    "55③": ("55", "심사청구 또는 심판청구에 앞서 이 장의 규정에 따른 이의신청을 할 수 있다."),
    "55③ 제외": ("55", "제1항과 제2항에 따른 처분이 국세청장이 조사ㆍ결정 또는 처리하거나 하였어야 할 것인 경우를 제외하고는"),
    "55⑨": ("55", "동일한 처분에 대해서는 심사청구와 심판청구를 중복하여 제기할 수 없다."),
    "56②": ("56", "심사청구 또는 심판청구와 그에 대한 결정을 거치지 아니하면 제기할 수 없다."),
    "56③": ("56", "심사청구 또는 심판청구에 대한 결정의 통지를 받은 날부터 90일 이내에 제기하여야 한다."),
    "56③ 단서": ("56", "그 결정기간이 지난 날부터 행정소송을 제기할 수 있다."),
    "56④1호": ("56", "처분청의 처분의 결과 통지를 받은 날부터 90일 이내"),
    "61①": ("61", "심사청구는 해당 처분이 있음을 안 날(처분의 통지를 받은 때에는 그 받은 날)부터 90일 이내에 제기하여야 한다."),
    "61②": ("61", "이의신청을 거친 후 심사청구를 하려면 이의신청에 대한 결정의 통지를 받은 날부터 90일 이내에 제기하여야 한다."),
    "61②1호": ("61", "제66조제7항에 따른 결정기간 내에 결정의 통지를 받지 못한 경우: 그 결정기간이 지난 날"),
    "62①": ("62", "해당 처분을 하였거나 하였어야 할 세무서장을 거쳐 국세청장에게 하여야 한다."),
    "66①": ("66", "해당 처분을 하였거나 하였어야 할 세무서장에게 하거나 세무서장을 거쳐 관할 지방국세청장에게 하여야 한다."),
    "66⑥": ("66", "이의신청에 관하여는 제61조제1항ㆍ제3항 및 제4항"),
    "68①": ("68", "심판청구는 해당 처분이 있음을 안 날(처분의 통지를 받은 때에는 그 받은 날)부터 90일 이내에 제기하여야 한다."),
    "68②": ("68", "이의신청을 거친 후 심판청구를 하는 경우의 청구기간에 관하여는 제61조제2항을 준용한다."),
    "69①": ("69", "불복의 사유 등이 기재된 심판청구서를 그 처분을 하였거나 하였어야 할 세무서장이나 조세심판원장에게 제출하여야 한다."),
    "81조의15②": ("81조의15", "통지를 받은 날부터 30일 이내에"),
    "81조의15⑥": ("81조의15", "제61조제3항"),
    "80조의2": ("80조의2", "심판청구에 관하여는 제61조제3항ㆍ제4항"),
    "4": ("4", "특별한 규정이 있는 것을 제외하고는 「민법」에 따른다."),
    "5①": ("5", "그 다음날을 기한으로 한다."),
    "5조의2①": ("5조의2", "우편날짜도장이 찍힌 날"),
    "6": ("6", "대통령령으로 정하는 바에 따라 그 기한을 연장할 수 있다."),
    "61③": ("61", "그 기간의 만료일에 적법한 청구를 한 것으로 본다."),
    "61④": ("61", "그 사유가 소멸한 날부터 14일 이내에 심사청구를 할 수 있다."),
}


# 국세기본법 제81조의15제2항의 통지 유형별 원문.
# tests/fixtures/preassessment_law_articles.json의 시행본과 대조한다.
PREASSESSMENT_NOTICE_ITEMS = {
    "과세예고 통지": ("2", "2. 제1항 각 호에 따른 과세예고통지"),
    "세무조사 결과 서면통지": ("1", "1. 제81조의12에 따른 세무조사 결과에 대한 서면통지"),
}


def _preassessment_notice_basis(disposition: Disposition) -> dict:
    basis = {
        "조문": "국세기본법 제81조의15제2항",
        "원문 발췌": "원문 확인 필요",
        "링크": "https://www.law.go.kr/법령/국세기본법/제81조의15",
    }
    item = PREASSESSMENT_NOTICE_ITEMS.get(disposition)
    if item and all(item):
        number, quote = item
        basis["조문"] += f"제{number}호"
        basis["원문 발췌"] = quote
    return basis


def _basis(*keys: str, edition_link: str | None = None) -> list[dict]:
    result = []
    for key in keys:
        number, quote = ARTICLES[key]
        article = number if "조" in number else f"{number}조"
        paragraph = key[len(number):]
        link = edition_link or f"https://www.law.go.kr/법령/국세기본법/제{article}"
        if not edition_link and key in ("55③ 제외", "62①", "66①", "69①"):
            link = TRIBUNAL_EDITIONS[LAW_DATE][1]
        result.append({
            "조문": f"국세기본법 제{article}{paragraph}",
            "원문 발췌": quote,
            "링크": link,
        })
    return result


def _date(value: str) -> date:
    parsed = date.fromisoformat(value)
    if parsed.isoformat() != value or parsed.year == 9999:
        raise ValueError("YYYY-MM-DD 형식 필요")
    return parsed


def _edition(day: date) -> date:
    return max(effective for effective in TRIBUNAL_EDITIONS if effective <= day)


def _last_day(event_date: date, days: int, holidays: set[date], labor_day: bool = True) -> date | None:
    # 민법 제157조: 통지 등 기산 사실이 발생한 날의 다음 달력일이 제1일이다.
    # 쉬는 날은 다른 기한 도구와 같은 달력(periods.closed_reason, 공휴일표 2016~2027)으로 읽는다. 표 밖의 해로 넘어가면 답하지 않는다.
    first_day = event_date + ONE_DAY
    last = first_day + timedelta(days=days - 1)
    while periods.in_holiday_table(last):
        if not periods.closed_reason(last, labor_day, holidays):
            return last
        last += ONE_DAY
    return None


def _notice_tribunal(
    today: date, received: date | None, decision: date | None, stage: Stage,
    holidays: set[date], calendar_checked: bool, special_case: bool,
) -> dict:
    """직전 시행본에 걸친 국세 고지의 통상 심판청구. 기산 사실과 조회 기준일을 구분한다."""
    after_objection = stage == "이의신청 결정 받음"
    start = decision if after_objection else received
    first_edition = _edition(min(day for day in (today, received, decision) if day))
    result = {
        "기준일": today.isoformat(), "법령 시행본": None, "경로": [], "마지막 날": None,
        "확인 기준일": TRIBUNAL_VERIFIED_THROUGH.isoformat(),
        "기준일 시행본": (PRIOR_LAW_DATE if today < LAW_DATE else LAW_DATE).isoformat(),
        "부칙 근거": [
            {"조문": f"국세기본법 부칙(법률 {number})", "시행일": effective.isoformat(),
             "원문 발췌": quote, "링크": link}
            for effective, (number, link, quote) in TRIBUNAL_EDITIONS.items()
            if effective >= first_edition
        ],
    }
    if today < PRIOR_LAW_DATE:
        result["기준일 시행본"] = _edition(today).isoformat()
    missing = []
    if any(day and day > today for day in (received, decision)):
        missing.append("기준일 이전 또는 당일의 실제 통지일")
    if received and decision and decision < received:
        missing.append("고지와 이의신청 결정의 통지 순서")
    if decision and not after_objection:
        missing.append("통지받은 결정의 절차 종류")
    if start is None:
        missing.append("이의신청 결정 통지 수령일" if after_objection else "고지 통지 수령일 또는 통지가 없으면 처분을 안 날")
    if special_case:
        missing.append("송달·기한 연장 등 특례에 적용되는 조문과 기산 사실")
    if missing or start is None:
        return {**result, "상태": "판단 불가", "필요 사실": missing}

    edition = _edition(start)
    number, link, _ = TRIBUNAL_EDITIONS[edition]

    # 해당 시행본에서 대조한 청구기간과 기간 계산 조항만 사용한다.
    def basis(article: str, quote: str) -> dict:
        return {"조문": f"국세기본법 {article}", "원문 발췌": quote, "링크": link}

    if after_objection:
        trigger = "이의신청 결정 통지를 받은 날"
        grounds = [
            basis("제68조제2항", "제61조제2항을 준용한다."),
            basis("제61조제2항", "이의신청에 대한 결정의 통지를 받은 날부터 90일 이내에"),
        ]
    else:
        trigger = "고지 통지를 받은 날(통지가 없으면 처분을 안 날)"
        grounds = [basis("제68조제1항", "해당 처분이 있음을 안 날(처분의 통지를 받은 때에는 그 받은 날)부터 90일 이내에")]
    last = _last_day(start, 90, holidays)
    if last is None:
        return {**result, "법령 시행본": edition.isoformat(), "상태": "판단 불가", "필요 사실": [_UNKNOWN_YEAR]}
    route: dict = {
        "경로": "심판청구", "기산사실일": start.isoformat(), "기한 일수": 90, "근거": grounds,
        "마지막 날": last.isoformat() if calendar_checked else None,
        # 공휴일을 더하면 마지막 날은 늦어지기만 하므로, 예상 마지막 날까지는 확인 전에도 기한 안이다.
        "상태": "기한 내" if today <= last else "기한 지남" if calendar_checked else "판단 불가",
        "필요 사실": [], "다음 단계": "심판청구서 제출일과 기한을 대조하세요.",
    }
    if not calendar_checked:
        route["변동 공휴일 확인 전 예상 마지막 날"] = last.isoformat()
        route["필요 사실"].append(_EXTRA_HOLIDAY_PROMPT)
    if received:
        result["고지 수령일 시행본"] = _edition(received).isoformat()
    return {
        **result, "법령 시행본": edition.isoformat(), "공포번호": number, "경로": [route],
        "마지막 날": route["마지막 날"], "기간 계산 근거": [
            basis("제4조", "특별한 규정이 있는 것을 제외하고는 「민법」에 따른다."),
            basis("제5조제1항", "그 다음날을 기한으로 한다."),
            {"조문": "민법 제157조", "원문 발췌": "기간의 초일은 산입하지 아니한다.",
             "링크": "https://www.law.go.kr/LSW/lsLinkCommonInfo.do?lsJoLnkSeq=1025680807"},
        ],
        "송달 근거": [basis("제12조제1항", "송달받아야 할 자에게 도달한 때부터 효력이 발생한다.")],
        "기간 계산 안내": f"{trigger}의 다음 날을 제1일로 셉니다. 말일이 법정 휴일이면 다음 평일까지 미룹니다.",
    }


def _local_rules_on(day: date) -> dict:
    prior = _LOCAL_RULES["직전 시행본"]
    if day >= _date(_LOCAL_RULES["시행일"]):
        return _LOCAL_RULES
    # 제22017호는 제28·113·125조만 개정했다. 공통인 인용문을 수령일 시행본에 연결한다.

    def citation(row: dict) -> dict:
        return {**row, "링크": prior["링크"]}

    return {
        **_LOCAL_RULES, **prior,
        "기한 근거": [citation(row) for row in _LOCAL_RULES["기한 근거"]],
        "접수처 근거": citation(_LOCAL_RULES["접수처 근거"]),
        "특별시 취득세 근거": citation(_LOCAL_RULES["특별시 취득세 근거"]),
    }


def _local_objection(
    as_of: str,
    received_on: str | None,
    *,
    jurisdiction: str | None,
    tax_scope: LocalTaxScope | None,
    tax_item: str | None,
    extra_holidays: list[str] | None,
    special_case: bool,
    rechecked: tuple[date, date] | None = None,
) -> dict:
    """rechecked: (시작일, 끝일) — 시작일 뒤 끝일까지 법령 연혁에 새 시행본이 없음을 확인한 구간."""
    rules = _LOCAL_RULES
    needed: list[str] = []
    result = {
        "기준일": as_of, "경로": "지방세 이의신청", "법령 시행본": None,
        "확인 기준일": rules["확인 기준일"],
        "접수처": None, "마지막 날": None, "필요 사실": needed,
    }
    try:
        today = _date(as_of)
        received = _date(received_on) if received_on is not None else None
        holidays = {_date(day) for day in extra_holidays or []}
    except ValueError:
        return {**result, "상태": "판단 불가", "이유": "유효한 YYYY-MM-DD 날짜를 입력하세요."}
    rules = _local_rules_on(min(today, received or today))
    start = _date(rules["시행일"])
    verified = _date(rules["확인 기준일"])
    # 재확인 구간이 이 시행본의 확인 기준일에서 끊김 없이 이어질 때만 넓힌다.
    if today > _extended(verified, rechecked):
        return {
            **result, "상태": "미지원 시행본",
            "이유": f"{verified} 이후의 지방세기본법 개정 및 부칙 적용 여부를 확인하지 못했습니다.",
            "다시 조회": f"국가법령정보센터의 지방세기본법 연혁에서 처분을 안 날(통지받았다면 수령일)과 {today}에 "
                         "적용되는 제8·23·24·90조 및 부칙을 확인하세요.",
        }
    if today < start or (received and received < start):
        return {
            **result, "상태": "미지원 시행본",
            "이유": f"{start} 시행본을 {verified}까지 확인했습니다. 해당 기준일과 처분의 적용 시행본·부칙을 확인하세요.",
        }
    result["법령 시행본"] = {"시행일": rules["시행일"], "공포번호": rules["공포번호"]}
    if "부칙 근거" in rules:
        result["부칙 근거"] = rules["부칙 근거"]
    if special_case:
        return {**result, "상태": "개별 확인 필요", "이유": "기간 연장 등 특례의 적용 조문과 처분 사실을 확인하세요."}

    result.update({
        "기한 일수": rules["기간 일수"],
        "기한 근거": rules["기한 근거"],
        "접수처 근거": [rules["접수처 근거"]],
    })
    place = " ".join((jurisdiction or "").split())
    special_city_acquisition = tax_item == "취득세" and place == "서울특별시"
    if special_city_acquisition:
        tax_scope = tax_scope or "특별시세"
        result["접수처 근거"].append(rules["특별시 취득세 근거"])
    rule = rules["접수처 구분"].get(tax_scope)
    parts = place.split()
    authority_place = place
    if tax_scope in ("시세", "군세"):
        authority_place = parts[-1] if 1 <= len(parts) <= 2 else ""
        if authority_place.endswith(("특별시", "광역시", "특별자치시")):
            authority_place = ""
    matches = rule and authority_place.endswith(rule[0]) and len(parts[-1]) > len(rule[0])
    if tax_scope == "구세":
        matches = matches and len(parts) == 2
    if tax_scope == "도세" and place.endswith("특별자치도"):
        matches = False
    if matches:
        result["접수처"] = authority_place.removesuffix(rule[0]) + rule[1]
    else:
        needed.append("제90조 예외를 반영한 세목 구분과 해당 지방자치단체의 정식 명칭은 무엇인가요? 구는 상위 시 명칭도 알려 주세요.")
        result["접수처 구분 기준"] = rules["접수처 구분 기준"]

    last = None
    if received is None or received > today:
        needed.append("기준일 이전 또는 당일에 처분 통지를 받은 날은 언제인가요? 통지가 없었다면 처분을 안 날을 알려 주세요.")
    else:
        result["기산사실일"] = received.isoformat()
        last = _last_day(received, rules["기간 일수"], holidays)
        result["기간 계산 안내"] = "민법 제157조에 따라 기산사실 다음 날부터 세고, 제90일이 법정 휴일이면 휴일이 끝날 때까지 이월합니다."
        if last is None:
            needed.append(_UNKNOWN_YEAR)
        elif extra_holidays is None:
            result["변동 공휴일 확인 전 예상 마지막 날"] = last.isoformat()
            needed.append(_EXTRA_HOLIDAY_PROMPT)
        else:
            result["마지막 날"] = last.isoformat()
    result["상태"] = "추가 사실 필요" if needed or last is None else "기한 지남" if today > last else "기한 내"
    return result


def _appeal_path(
    disposition: Disposition,
    as_of: str,
    received_on: str | None = None,
    stage: Stage = "없음",
    decision_received_on: str | None = None,
    *,
    nts_commissioner_case: bool | None = None,
    preassessment_excluded: bool | None = None,
    extra_holidays: list[str] | None = None,
    special_case: bool = False,
    rechecked: tuple[date, date] | None = None,
) -> dict:
    """국세의 일반 처분과 일반 결정 통지에 대한 불복 안내.

    rechecked: (시작일, 끝일) — 시작일 뒤 끝일까지 법령 연혁에 새 시행본이 없음을 확인한 구간."""
    tribunal_verified = _extended(TRIBUNAL_VERIFIED_THROUGH, rechecked)
    current_verified = _extended(CURRENT_LAW_VERIFIED_THROUGH, rechecked)
    routes: list[dict] = []
    result: dict = {"기준일": as_of, "법령 시행본": LAW_DATE.isoformat(), "경로": routes}

    def undetermined(*facts: str) -> dict:
        return {**result, "상태": "판단 불가", "필요 사실": list(facts)}

    try:
        today = _date(as_of)
        received = _date(received_on) if received_on is not None else None
        decision = _date(decision_received_on) if decision_received_on is not None else None
        holidays = {_date(day) for day in extra_holidays or []}
    except ValueError:
        result["법령 시행본"] = None
        return undetermined("모든 날짜를 유효한 YYYY-MM-DD로 입력")
    dates = {"기준일": today, "처분 수령일": received, "결정 수령일": decision}
    notice_tribunal = disposition == "고지" and stage in ("없음", "이의신청 결정 받음")
    preassessment = disposition in ("과세예고 통지", "세무조사 결과 서면통지")
    prior_supported = (
        disposition in ("고지", "경정청구 거부") and stage in ("없음", "이의신청 결정 받음")
        or preassessment and stage == "없음"
    )
    earliest = min(TRIBUNAL_EDITIONS) if prior_supported else LAW_DATE
    unsupported_dates = {name: day.isoformat() for name, day in dates.items() if day and day < earliest}
    if unsupported_dates:
        return {
            **result, "법령 시행본": None,
            "상태": "지원 시기 밖",
            "지원 시기 밖 날짜": unsupported_dates,
            "지원 시작일": (date(2026, 7, 1) if prior_supported else earliest).isoformat(),
            "확인할 조": {"과세전적부심사": ["국세기본법 제81조의15"]} if preassessment else {
                "직접 심판청구": ["국세기본법 제68조제1항"],
                "이의신청 후 심판청구": ["국세기본법 제68조제2항", "국세기본법 제61조제2항"],
            },
            "확인할 부칙": "국세기본법 부칙",
            "안내": "해당 날짜에 적용되는 국세기본법 시행본과 부칙을 확인하세요.",
            "마지막 날": None,
        }
    # 제21712호 개정문과 부칙만으로 통지 당시 본문 인용을 확정하지 않는다.
    if today <= tribunal_verified and any(
        day and _edition(day) == date(2026, 6, 2) for day in dates.values()
    ):
        return {**result, "법령 시행본": None, "마지막 날": None, "상태": "판단 불가",
                "필요 사실": ["2026-06-02~06-30 통지에 적용되는 제21712호 본문과 부칙"],
                "다시 조회": TRIBUNAL_EDITIONS[date(2026, 6, 2)][1]}
    historical = any(day and day < LAW_DATE for day in dates.values())
    if historical:
        result["법령 시행본"] = None
    if historical and not notice_tribunal and today > tribunal_verified:
        articles = "제81조의15" if preassessment else "제55·61·66·68조"
        return {
            **result, "상태": "판단 불가", "법령 시행본": None, "마지막 날": None,
            "확인 기준일": TRIBUNAL_VERIFIED_THROUGH.isoformat(),
            "이유": f"확인 기준일 이후의 국세기본법 {articles} 및 부칙 적용 여부를 확인하지 못했습니다.",
            "필요 사실": [f"{today} 기준 국세기본법 {articles} 및 부칙의 적용 여부"],
            "다시 조회": f"국가법령정보센터에서 수령일과 {today}의 {articles} 및 부칙을 확인하세요.",
        }
    if historical and notice_tribunal:
        if today > tribunal_verified:
            return {**result, "법령 시행본": None, "마지막 날": None, "상태": "판단 불가",
                    "확인 기준일": TRIBUNAL_VERIFIED_THROUGH.isoformat(),
                    "이유": "확인 기준일 이후의 국세기본법 개정 및 부칙 적용 여부를 확인하지 못했습니다.",
                    "필요 사실": [f"{TRIBUNAL_VERIFIED_THROUGH} 이후 기준일에 적용되는 시행본·부칙"],
                    "다시 조회": "국가법령정보센터의 국세기본법 연혁에서 고지 또는 이의신청 결정 "
                                 f"수령일과 {today}에 적용되는 제61·68조 및 부칙을 확인하세요."}
        return _notice_tribunal(today, received, decision, stage, holidays, extra_holidays is not None, special_case)
    if not historical and today > current_verified:
        return {**result, "법령 시행본": None, "마지막 날": None, "상태": "판단 불가",
                "확인 기준일": CURRENT_LAW_VERIFIED_THROUGH.isoformat(),
                "필요 사실": [f"{today} 기준 국세기본법 시행본·부칙과 처분 또는 결정 통지 수령일"],
                "다시 조회": f"국가법령정보센터에서 수령일과 {today}에 적용되는 국세기본법 및 부칙을 확인하세요."}
    if any(day and day > today for day in (received, decision)):
        return undetermined("기준일 이전 또는 당일의 실제 통지일")
    if received and decision and decision < received:
        return undetermined("처분과 해당 불복 결정의 통지 순서")
    if special_case:
        return undetermined("원문 확인 필요 — 별도 특례의 적용 조문과 기산일 또는 연장 통지의 기한")
    if disposition == "기타":
        return undetermined("처분의 내용과 제55조제1항의 불복 제외 대상 해당 여부")

    event = decision if stage == "이의신청 결정 받음" else received
    link = None
    if historical:
        if event is None:
            return undetermined("이의신청 결정 통지 수령일" if stage == "이의신청 결정 받음" else "처분·사전 통지 수령일")
        edition = _edition(event)
        number, link, quote = TRIBUNAL_EDITIONS[edition]
        result.update({
            "법령 시행본": edition.isoformat(), "공포번호": number,
            "기준일 시행본": _edition(today).isoformat(), "확인 기준일": TRIBUNAL_VERIFIED_THROUGH.isoformat(),
            "부칙 근거": [{"조문": f"국세기본법 부칙(법률 {number})", "시행일": edition.isoformat(),
                         "링크": link, "원문 발췌": quote}],
        })

    def basis(*keys: str) -> list[dict]:
        return _basis(*keys, edition_link=link)

    result["기간 계산 근거"] = basis("4", "5①")
    result["기간 계산 안내"] = (
        "민법 제157조에 따라 통지 등 기산 사실이 발생한 날의 다음 달력일을 제1일로 셉니다. "
        "말일이 토·일요일이나 공휴일이면 그 다음 평일까지 미룹니다. "
        "연도별 공휴일을 반영합니다. 추가로 지정된 임시공휴일·선거일은 extra_holidays에 입력하세요."
    )

    def add(
        name: str, start: date | None, days: int, keys: tuple[str, ...], next_step: str,
        requires: list[str] | None = None, blocked: str | None = None,
    ) -> None:
        # 행정소송 제소기간은 민법 제161조로 읽는다(노동절은 공휴일이 된 2026년부터) — 그 밖의 불복 청구는 국세기본법 제5조제1항
        last = _last_day(start, days, holidays, labor_day=name != "행정소송") if start and not blocked else None
        needs_calendar = historical and extra_holidays is None and last is not None
        requires = list(requires or [])
        if start and not blocked and last is None:
            requires.append(_UNKNOWN_YEAR)
        if needs_calendar:
            requires.append(_EXTRA_HOLIDAY_PROMPT)
        pending = historical and bool(requires)
        # 공휴일을 더하면 마지막 날은 늦어지기만 하므로, 그 확인만 남았고 예상 마지막 날 전이면 기한 안이다.
        only_calendar = needs_calendar and len(requires) == 1
        status = blocked or (
            "기한 내" if only_calendar and last is not None and today <= last else
            "판단 불가" if not last or requires else "기한 지남" if today > last else "기한 내"
        )
        routes.append({
            "경로": name, "상태": status, "근거": basis(*keys),
            "기산사실일": start.isoformat() if start else None,
            "마지막 날": last.isoformat() if last and not pending else None,
            "다음 단계": next_step, "필요 사실": requires or [],
        })
        if historical and start and not blocked:
            routes[-1]["기한 일수"] = days
        if needs_calendar and last is not None:
            routes[-1]["변동 공휴일 확인 전 예상 마지막 날"] = last.isoformat()

    choice = "동일 처분에 대해 심사청구와 심판청구 중 하나를 선택합니다."
    after_appeal = "적법한 심사청구 또는 심판청구의 결정 통지를 받으면 90일 이내에 행정소송을 제기할 수 있습니다."
    if preassessment:
        if stage == "과세전적부심사 결정 받음":
            return undetermined("후속 국세 고지 또는 처분의 내용과 수령일")
        if stage != "없음" or decision:
            return undetermined("어느 처분에 대해 불복 절차를 밟았는지 확인")
        add("과세전적부심사", received, 30, ("81조의15②",),
            "후속 국세 고지를 받으면 그 고지의 수령일을 기준으로 불복을 검토합니다.",
            ([] if received else ["통지 수령일"]) +
            (["제81조의15제3항 및 시행령상 적용 제외 여부"] if preassessment_excluded is None else []),
            "적용 제외" if preassessment_excluded else None)
        item = _preassessment_notice_basis(disposition)
        if link:
            item["링크"] = link
        routes[-1]["근거"].append(item)
        result["우편 제출"] = basis("81조의15⑥", "61③", "5조의2①")
        return result

    if stage == "재조사 결정":
        result["근거"] = basis("56②", "56④1호")
        return undetermined("재조사 결정을 한 절차", "재조사 후 처분 결과 통지일 또는 처분기간 경과 여부")
    if stage == "이의신청 결정 대기":
        result["근거"] = basis("61②1호", "68②")
        return undetermined("이의신청 접수일, 결정기간 내 항변 여부, 결정 통지 여부")
    if stage in ("심사청구 결정 대기", "심판청구 결정 대기"):
        add("행정소송", None, 90, ("56②", "56③ 단서"),
            "결정기간이 지날 때까지 통지받지 못했다면 결정 통지 전에도 소를 제기할 수 있습니다.",
            ["청구 접수일과 결정기간 만료 여부", "결정 통지 여부"])
        return result
    if stage in ("심사청구 결정 받음", "심판청구 결정 받음"):
        add("행정소송", decision, 90, ("56②", "56③"),
            "적법하게 청구해 결정을 거쳤다면 통상 전치 요건을 충족합니다. 재조사 결정에는 제56조제2항 단서 및 제4항이 적용됩니다.",
            [] if decision else ["심사청구 또는 심판청구 결정 통지 수령일"])
        result["기간 계산 안내"] += " 소송은 행정소송법 제8조제2항, 민사소송법 제170조 및 민법 제157조·제161조에 따릅니다."
        result["기간 계산 근거"] = [
            {"조문": law, "링크": f"https://www.law.go.kr/법령/{law.replace(' ', '/')}"}
            for law in ("행정소송법 제8조", "민사소송법 제170조", "민법 제157조", "민법 제161조")
        ]
        return result

    after_objection = stage == "이의신청 결정 받음"
    if stage == "없음" and decision:
        return undetermined("통지받은 결정의 절차 종류")
    start = decision if after_objection else received
    missing = [] if start else ["이의신청 결정 통지 수령일" if after_objection else "처분 통지 수령일 또는 처분이 있음을 안 날"]
    if not after_objection:
        exception = "국세청장이 조사·결정·처리했거나 했어야 하는 처분인지"
        objection_basis: tuple[str, ...] = ("55③", "66⑥", "61①")
        step = f"이의신청 결정 통지 후 90일 이내에 후속 불복을 제기할 수 있습니다. {choice}"
        if not historical:
            objection_basis += ("55③ 제외", "66①")
            if nts_commissioner_case is None:
                step = "세무서장·지방국세청장의 일반 처분이면 이의신청이 가능합니다. 국세청장 소관 처분은 제외됩니다. " + step
        add("이의신청", start, 90, objection_basis, step,
            missing + ([exception] if historical and nts_commissioner_case is None else []),
            "적용 제외" if nts_commissioner_case else None)
        if not historical and nts_commissioner_case is None:
            routes[-1]["필요 사실"].append(exception)
    add("심사청구", start, 90, ("55①", "61②" if after_objection else "61①", "55⑨") + (() if historical else ("62①",)),
        after_appeal, missing)
    tribunal_basis = ("55①", "68②", "61②", "55⑨") if after_objection else ("55①", "68①", "55⑨")
    add("심판청구", start, 90, tribunal_basis + (() if historical else ("69①",)), after_appeal, missing)
    add("행정소송", None, 90, ("56②", "56③"),
        "심사청구 또는 심판청구와 그 결정을 거쳐야 합니다.",
        ["심사청구 또는 심판청구 결정 통지 수령일"], "전치 필요")
    if after_objection:
        result["제출 특례"] = basis("5조의2①", "61③", "80조의2", "6")
        result["제출 특례 안내"] = (
            "우편 제출은 제61조제3항(제1항과 제2항 본문의 기한) 및 각 절차의 준용 규정에 따라 우편날짜도장 등을 확인합니다. "
            "천재지변 등으로 기한까지 낼 수 없으면 제6조의 기한 연장을 확인합니다. "
            "제61조제4항의 14일 특례는 '제1항에서 정한 기간'에 청구할 수 없었던 경우의 규정이라 이의신청을 거친 뒤의 청구기간(제2항)에는 근거로 쓰지 않습니다."
        )
    else:
        result["제출 특례"] = basis("5조의2①", "61③", "66⑥", "80조의2", "6", "61④")
        result["제출 특례 안내"] = (
            "우편 제출은 제61조제3항 및 각 절차의 준용 규정에 따라 우편날짜도장 등을 확인합니다. "
            "제6조 연장 통지 또는 제61조제4항의 사유가 있으면 적용 요건과 소멸일을 확인합니다."
        )
    return result


# ── 조문 원문 대조로 더한 안내(국세기본법 제12·55·56·61·66·81조의15 2026.10.2. 시행본, 감사원법 제43·44·46조의2 2020.10.20. 시행본, 지방세기본법 제91·98조 현행) ──
RECEIVED_NOTE = (
    "받은 날은 서류가 도달한 날입니다. 전자송달은 열람한 날이 아니라 지정한 전자우편주소에 입력된 때"
    "(국세정보통신망에 저장하는 경우에는 저장된 때)에 도달한 것으로 봅니다(국세기본법 제12조제1항 단서)."
)
FILING_OFFICE = {
    "이의신청": "처분을 하였거나 하였어야 할 세무서장에게, 또는 세무서장을 거쳐 관할 지방국세청장에게 합니다. 지방국세청장의 조사에 따른 과세처분이거나 "
              "세무서장에게 과세전적부심사를 청구했던 경우에는 관할 지방국세청장에게 하며, 세무서장에게 한 이의신청은 관할 지방국세청장에게 한 것으로 봅니다(국세기본법 제66조제1항).",
    "과세전적부심사": "통지를 한 세무서장이나 지방국세청장에게 청구합니다. 국세청장의 유권해석을 변경해야 하거나 새로운 해석이 필요한 경우 등 "
                 "대통령령으로 정하는 사항은 국세청장에게 청구할 수 있습니다(국세기본법 제81조의15제2항).",
    "심사청구·심판청구": "심사청구는 해당 처분을 하였거나 하였어야 할 세무서장을 거쳐 국세청장에게 합니다(국세기본법 제62조제1항). "
                    "심판청구서는 그 처분을 하였거나 하였어야 할 세무서장 또는 조세심판원장에게 제출합니다(제69조제1항).",
}
AUDIT_BOARD_ROUTE = {
    "경로": "감사원 심사청구",
    "기한": "심사청구의 원인이 되는 행위가 있음을 안 날부터 90일 이내, 그 행위가 있은 날부터 180일 이내(불변기간) — 이 도구는 이 기한의 마지막 날을 계산하지 않습니다.",
    "접수처": "처분을 한 기관의 장을 거쳐 감사원에 냅니다(감사원법 제43조제2항). 그 기관의 장이 1개월 이내에 감사원에 보내지 않으면 감사원에 직접 청구할 수 있습니다(제3항).",
    "효과": "감사원법에 따라 심사청구를 한 처분은 국세기본법상 이의신청·심사청구·심판청구의 대상에서 빠집니다(국세기본법 제55조제1항제2호). "
          "감사원 심사청구를 거치면 국세기본법상 심사청구·심판청구를 거친 것으로 보며(제56조제5항), 그 결정의 통지를 받은 날부터 90일 이내에 행정소송을 낼 수 있습니다(감사원법 제46조의2).",
    "필요 사실": ["처분이 있은 날(180일 계산)", "처분이 있음을 안 날(90일 계산)"],
    "근거": ["국세기본법 제55조제1항제2호", "국세기본법 제56조제5항", "감사원법 제43조", "감사원법 제44조", "감사원법 제46조의2"],
}
PENDING_OBJECTION_NOTE = (
    "이의신청 결정은 이의신청을 받은 날부터 30일 이내(송부받은 의견서에 결정기간 안에 항변하면 60일 이내)에 해야 합니다(국세기본법 제66조제7항). "
    "그 결정기간 안에 결정의 통지를 받지 못하면 결정기간이 지난 날부터 90일 이내에 심사청구를 할 수 있습니다(제61조제2항제1호, 심판청구는 제68조제2항이 준용). "
    "이의신청을 받은 날과 항변 여부로 결정기간 말일을 세어 그 다음 날부터 90일을 확인하세요 — 이 도구는 이 날짜를 계산하지 않습니다."
)
SUIT_NOTE = (
    "행정소송의 90일은 불변기간입니다(국세기본법 제56조제6항). 심사청구·심판청구의 결정기간 안에 결정의 통지를 받지 못하면 "
    "통지를 받기 전이라도 그 결정기간이 지난 날부터 소를 낼 수 있습니다(제56조제3항 단서)."
)
OTHER_ROUTES_HISTORICAL = (
    "이 결과는 그 시행본으로 대조한 심판청구 기한만 계산했습니다. 같은 처분에 이의신청(국세청장이 조사·결정·처리하였거나 하였어야 할 처분 제외)과 심사청구의 길도 있으며 "
    "심사청구와 심판청구는 하나만 고릅니다 — 그 기한은 통지받은 날의 시행본 제61조·제66조로 확인하세요."
)
OTHER_ROUTES_HISTORICAL_AFTER_OBJECTION = (
    "이 결과는 그 시행본으로 대조한 심판청구 기한만 계산했습니다. 이의신청 결정을 받은 뒤에는 심사청구의 길도 있으며 심사청구와 심판청구는 하나만 고릅니다 — "
    "그 기한은 결정 통지를 받은 날의 시행본 제61조제2항으로 확인하세요. 이의신청에 대한 처분에는 다시 이의신청을 할 수 없습니다(제55조제6항)."
)
LOCAL_OTHER_ROUTES = [
    {"경로": "심판청구(이의신청을 거치지 않음)", "기한": "처분이 있은 것을 안 날(처분의 통지를 받았을 때에는 통지받은 날)부터 90일 이내", "접수처": "조세심판원장",
     "근거": "지방세기본법 제91조제3항"},
    {"경로": "심판청구(이의신청을 거친 뒤)", "기한": "이의신청에 대한 결정 통지를 받은 날부터 90일 이내. 결정기간 안에 결정의 통지를 받지 못하면 그 결정기간이 지난 날부터 90일 이내",
     "접수처": "조세심판원장", "그 밖": "이의신청에 대한 재조사 결정 뒤 처분기간 안에 처분 결과의 통지를 받지 못하면 그 처분기간이 지난 날부터 90일 이내(제91조제2항제2호)",
     "근거": "지방세기본법 제91조제1항·제2항. 결정기간·처분기간은 지방세기본법 제96조 원문 대조 안 함."},
    {"경로": "행정소송", "기한": "심판청구에 대한 결정의 통지를 받은 날부터 90일 이내(불변기간 — 제7항). 결정기간 안에 통지를 받지 못하면 그 결정기간이 지난 날부터 제기 가능",
     "전제": "지방세기본법에 따른 심판청구와 그에 대한 결정을 거치지 않으면 제기할 수 없습니다(심판청구에 대한 재조사 결정에 따른 처분청의 처분은 예외). "
           "감사원법에 따른 심사청구를 거친 경우에는 심판청구를 거친 것으로 봅니다(제6항) — 그때의 소송은 감사원 결정의 통지를 받은 날부터 90일 이내(감사원법 제46조의2).",
     "근거": "지방세기본법 제98조제3항·제4항·제6항·제7항, 감사원법 제46조의2"},
]
LOCAL_NOTE = ("아래 경로의 마지막 날은 이 도구가 계산하지 않습니다 — 통지를 받은 날부터 세는 경우는 위 이의신청과 같은 방식(기산 사실 다음 날부터 90일, 말일이 휴일이면 다음 평일)으로, "
              "결정기간·처분기간이 지난 날부터 세는 경우와 행정소송은 해당 조문과 기간 계산 규정으로 확인하세요.")


def appeal_path(disposition, as_of, received_on=None, stage="없음", decision_received_on=None, **options) -> dict:
    """국세 불복 안내 — 기한 계산 결과에 조문 원문 대조로 확인한 접수처·도달 시점·다른 경로 안내를 붙인다."""
    result = _appeal_path(disposition, as_of, received_on, stage, decision_received_on, **options)
    if result.get("상태") == "지원 시기 밖" or result.get("법령 시행본") is None and not result.get("경로"):
        return result
    preassessment = disposition in ("과세예고 통지", "세무조사 결과 서면통지")
    routes = result.get("경로") or []
    names = [route.get("경로") for route in routes]
    open_names = [route.get("경로") for route in routes if route.get("상태") != "적용 제외"]      # 할 수 없는 경로에는 접수처를 붙이지 않는다
    result["받은 날 안내"] = RECEIVED_NOTE
    if preassessment:
        if "과세전적부심사" in open_names:
            result["접수처 안내"] = {"과세전적부심사": FILING_OFFICE["과세전적부심사"]}
        return result
    if stage == "이의신청 결정 대기":
        result["결정기간 경과 안내"] = PENDING_OBJECTION_NOTE
    if "행정소송" in names:
        result["행정소송 안내"] = SUIT_NOTE
    office = {key: FILING_OFFICE[key] for key in ("이의신청",) if key in open_names}
    if "심사청구" in names or "심판청구" in names:
        key = "심사청구·심판청구"
        office[key] = (FILING_OFFICE[key] if result["법령 시행본"] == LAW_DATE.isoformat() else
                       "접수처는 국세기본법 제62조(심사청구)·제69조(심판청구)를 확인하세요 — 이 도구가 원문을 대조하지 않았습니다.")
        if disposition == "고지":
            result["받은 날 안내"] += (" 법인세 경정과 함께 대표자 상여 등 소득처분이 있으면 소득금액변동통지서도 확인하세요. "
                                 "원천징수의무자인 법인에 대한 소득금액변동통지는 별도로 다툴 수 있는 처분입니다(대법원 2006. 4. 20. 선고 2002두1878 전원합의체 판결). "
                                 "국세기본법 제55조제1항·제61조제1항·제68조제1항에 따라 법인이 통지받은 날을 확인해 불복 기한을 따로 계산하세요.")
    if office:
        result["접수처 안내"] = office
    if names == ["심판청구"]:                      # 직전 시행본에 걸친 고지 — 심판청구 기한만 대조했다
        result["다른 경로 안내"] = OTHER_ROUTES_HISTORICAL_AFTER_OBJECTION if stage == "이의신청 결정 받음" else OTHER_ROUTES_HISTORICAL
    if stage == "없음" and disposition != "기타" and names:
        result["그 밖의 경로"] = [AUDIT_BOARD_ROUTE]
    return result


def local_objection(as_of, received_on=None, **options) -> dict:
    """지방세 이의신청 안내 — 이의신청 기한 계산에 심판청구·행정소송 경로(지방세기본법 제91조·제98조)를 붙인다."""
    result = _local_objection(as_of, received_on, **options)
    if "기산사실일" in result or result.get("상태") in ("기한 내", "기한 지남", "추가 사실 필요"):
        routes = [dict(route) for route in LOCAL_OTHER_ROUTES]
        if result["법령 시행본"]["공포번호"] == _LOCAL_RULES["공포번호"]:
            routes[1]["근거"] = "지방세기본법 제91조제1항·제2항, 제96조제1항·제4항."
            routes[1]["근거 조문"] = _LOCAL_RULES["결정기간 근거"]
        result["다른 경로"] = routes
        result["다른 경로 안내"] = LOCAL_NOTE
    return result
