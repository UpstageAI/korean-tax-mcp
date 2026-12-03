"""국세 불복과 지방세 이의신청의 통상 경로 및 기간 계산."""

import json
from datetime import date, timedelta
from pathlib import Path
from typing import Literal

Disposition = Literal["고지", "경정청구 거부", "과세예고 통지", "세무조사 결과 서면통지", "기타"]
Stage = Literal[
    "없음", "과세전적부심사 결정 받음", "이의신청 결정 받음",
    "심사청구 결정 받음", "심판청구 결정 받음", "이의신청 결정 대기",
    "심사청구 결정 대기", "심판청구 결정 대기", "재조사 결정",
]
LAW_DATE = date(2026, 10, 2)
ONE_DAY = timedelta(days=1)
FIXED_HOLIDAYS = {(1, 1), (3, 1), (5, 1), (5, 5), (6, 6), (7, 17),
                  (8, 15), (10, 3), (10, 9), (12, 25)}

LocalTaxScope = Literal["특별시세", "광역시세", "도세", "특별자치시세", "특별자치도세", "시세", "군세", "구세"]
_LOCAL_RULES = json.loads(
    (Path(__file__).with_name("data") / "local_objection.json").read_text(encoding="utf-8")
)

# 법률 제21987호 시행본. 필요한 구절만 발췌한다.
ARTICLES = {
    "55①": ("55", "그 처분의 취소 또는 변경을 청구하거나 필요한 처분을 청구할 수 있다."),
    "55③": ("55", "심사청구 또는 심판청구에 앞서 이 장의 규정에 따른 이의신청을 할 수 있다."),
    "55⑨": ("55", "동일한 처분에 대해서는 심사청구와 심판청구를 중복하여 제기할 수 없다."),
    "56②": ("56", "심사청구 또는 심판청구와 그에 대한 결정을 거치지 아니하면 제기할 수 없다."),
    "56③": ("56", "심사청구 또는 심판청구에 대한 결정의 통지를 받은 날부터 90일 이내에 제기하여야 한다."),
    "56③ 단서": ("56", "그 결정기간이 지난 날부터 행정소송을 제기할 수 있다."),
    "56④1호": ("56", "처분청의 처분의 결과 통지를 받은 날부터 90일 이내"),
    "61①": ("61", "심사청구는 해당 처분이 있음을 안 날(처분의 통지를 받은 때에는 그 받은 날)부터 90일 이내에 제기하여야 한다."),
    "61②": ("61", "이의신청을 거친 후 심사청구를 하려면 이의신청에 대한 결정의 통지를 받은 날부터 90일 이내에 제기하여야 한다."),
    "61②1호": ("61", "제66조제7항에 따른 결정기간 내에 결정의 통지를 받지 못한 경우: 그 결정기간이 지난 날"),
    "66⑥": ("66", "이의신청에 관하여는 제61조제1항ㆍ제3항 및 제4항"),
    "68①": ("68", "심판청구는 해당 처분이 있음을 안 날(처분의 통지를 받은 때에는 그 받은 날)부터 90일 이내에 제기하여야 한다."),
    "68②": ("68", "이의신청을 거친 후 심판청구를 하는 경우의 청구기간에 관하여는 제61조제2항을 준용한다."),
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


def _basis(*keys: str) -> list[dict]:
    result = []
    for key in keys:
        number, quote = ARTICLES[key]
        article = number if "조" in number else f"{number}조"
        paragraph = key[len(number):]
        result.append({
            "조문": f"국세기본법 제{article}{paragraph}",
            "원문 발췌": quote,
            "링크": f"https://www.law.go.kr/법령/국세기본법/제{article}",
        })
    return result


def _date(value: str) -> date:
    parsed = date.fromisoformat(value)
    if parsed.isoformat() != value or parsed.year == 9999:
        raise ValueError("YYYY-MM-DD 형식 필요")
    return parsed


def _last_day(event_date: date, days: int, holidays: set[date]) -> date:
    # 민법 제157조: 통지 등 기산 사실이 발생한 날의 다음 달력일이 제1일이다.
    first_day = event_date + ONE_DAY
    last = first_day + timedelta(days=days - 1)
    while last.weekday() >= 5 or (last.month, last.day) in FIXED_HOLIDAYS or last in holidays:
        last += ONE_DAY
    return last


def local_objection(
    as_of: str,
    received_on: str | None,
    *,
    jurisdiction: str | None,
    tax_scope: LocalTaxScope | None,
    tax_item: str | None,
    extra_holidays: list[str] | None,
    special_case: bool,
) -> dict:
    rules = _LOCAL_RULES
    needed: list[str] = []
    result = {
        "기준일": as_of, "경로": "지방세 이의신청", "법령 시행본": None,
        "접수처": None, "마지막 날": None, "필요 사실": needed,
    }
    try:
        today = _date(as_of)
        received = _date(received_on) if received_on is not None else None
        holidays = {_date(day) for day in extra_holidays or []}
    except ValueError:
        return {**result, "상태": "판단 불가", "이유": "유효한 YYYY-MM-DD 날짜를 입력하세요."}
    start = _date(rules["시행일"])
    verified = _date(rules["확인 기준일"])
    if not start <= today <= verified or (received and received < start):
        return {
            **result, "상태": "미지원 시행본",
            "이유": f"{start} 시행본을 {verified}까지 확인했습니다. 해당 기준일과 처분의 적용 시행본·부칙을 확인하세요.",
        }
    result["법령 시행본"] = {"시행일": rules["시행일"], "공포번호": rules["공포번호"]}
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

    if received is None or received > today:
        needed.append("기준일 이전 또는 당일에 처분 통지를 받은 날은 언제인가요? 통지가 없었다면 처분을 안 날을 알려 주세요.")
    else:
        result["기산사실일"] = received.isoformat()
        last = _last_day(received, rules["기간 일수"], holidays)
        result["기간 계산 안내"] = "민법 제157조에 따라 기산사실 다음 날부터 세고, 제90일이 법정 휴일이면 휴일이 끝날 때까지 이월합니다."
        if extra_holidays is None:
            result["변동 공휴일 확인 전 예상 마지막 날"] = last.isoformat()
            needed.append("말일 무렵의 음력·대체·임시 공휴일과 선거일을 확인해 알려 주세요. 해당일이 없으면 빈 목록을 입력하세요.")
        else:
            result["마지막 날"] = last.isoformat()
    result["상태"] = "추가 사실 필요" if needed else "기한 지남" if today > last else "기한 내"
    return result


def appeal_path(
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
) -> dict:
    """국세의 일반 처분과 일반 결정 통지에 대한 불복 안내."""
    routes: list[dict] = []
    result = {"기준일": as_of, "법령 시행본": LAW_DATE.isoformat(), "경로": routes}

    def undetermined(*facts: str) -> dict:
        return {**result, "상태": "판단 불가", "필요 사실": list(facts)}

    try:
        today = _date(as_of)
        received = _date(received_on) if received_on is not None else None
        decision = _date(decision_received_on) if decision_received_on is not None else None
        holidays = {_date(day) for day in extra_holidays or []}
    except ValueError:
        return undetermined("모든 날짜를 유효한 YYYY-MM-DD로 입력")
    unsupported_dates = {
        label: day.isoformat()
        for label, day in (
            ("기준일", today), ("처분 수령일", received), ("결정 수령일", decision),
        )
        if day is not None and day < LAW_DATE
    }
    if unsupported_dates:
        return {
            **result,
            "상태": "지원 시기 밖",
            "지원 시기 밖 날짜": unsupported_dates,
            "지원 시작일": LAW_DATE.isoformat(),
            "확인할 조": {
                "직접 심판청구": ["국세기본법 제68조제1항"],
                "이의신청 후 심판청구": ["국세기본법 제68조제2항", "국세기본법 제61조제2항"],
            },
            "확인할 부칙": "국세기본법 부칙",
            "안내": "해당 날짜에 적용되는 국세기본법 시행본과 부칙을 확인하세요.",
            "마지막 날": None,
        }
    if any(day and day > today for day in (received, decision)):
        return undetermined("기준일 이전 또는 당일의 실제 통지일")
    if received and decision and decision < received:
        return undetermined("처분과 해당 불복 결정의 통지 순서")
    if special_case:
        return undetermined("원문 확인 필요 — 별도 특례의 적용 조문과 기산일 또는 연장 통지의 기한")
    if disposition == "기타":
        return undetermined("처분의 내용과 제55조제1항의 불복 제외 대상 해당 여부")

    result["기간 계산 근거"] = _basis("4", "5①")
    result["기간 계산 안내"] = (
        "민법 제157조에 따라 통지 등 기산 사실이 발생한 날의 다음 달력일을 제1일로 셉니다. "
        "말일이 토·일요일이나 공휴일이면 그 다음 평일까지 미룹니다. "
        "음력·대체·임시공휴일 및 선거일은 말일 부근의 해당 날짜를 extra_holidays에 입력하세요."
    )

    def add(
        name: str, start: date | None, days: int, keys: tuple[str, ...], next_step: str,
        requires: list[str] | None = None, blocked: str | None = None,
    ) -> None:
        last = _last_day(start, days, holidays) if start and not blocked else None
        status = blocked or (
            "판단 불가" if not last or requires else "기한 지남" if today > last else "기한 내"
        )
        routes.append({
            "경로": name, "상태": status, "근거": _basis(*keys),
            "기산사실일": start.isoformat() if start else None,
            "마지막 날": last.isoformat() if last else None,
            "다음 단계": next_step, "필요 사실": requires or [],
        })

    choice = "동일 처분에 대해 심사청구와 심판청구 중 하나를 선택합니다."
    after_appeal = "적법한 심사청구 또는 심판청구의 결정 통지를 받으면 90일 이내에 행정소송을 제기할 수 있습니다."
    preassessment = disposition in ("과세예고 통지", "세무조사 결과 서면통지")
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
        routes[-1]["근거"].append(_preassessment_notice_basis(disposition))
        result["우편 제출"] = _basis("81조의15⑥", "61③", "5조의2①")
        return result

    if stage == "재조사 결정":
        result["근거"] = _basis("56②", "56④1호")
        return undetermined("재조사 결정을 한 절차", "재조사 후 처분 결과 통지일 또는 처분기간 경과 여부")
    if stage == "이의신청 결정 대기":
        result["근거"] = _basis("61②1호", "68②")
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
        add("이의신청", start, 90, ("55③", "66⑥", "61①"),
            f"이의신청 결정 통지 후 90일 이내에 후속 불복을 제기할 수 있습니다. {choice}",
            missing + (["국세청장이 조사·결정·처리했거나 했어야 하는 처분인지"] if nts_commissioner_case is None else []),
            "적용 제외" if nts_commissioner_case else None)
    add("심사청구", start, 90, ("55①", "61②" if after_objection else "61①", "55⑨"),
        after_appeal, missing)
    add("심판청구", start, 90, ("55①", "68②", "61②", "55⑨") if after_objection else ("55①", "68①", "55⑨"),
        after_appeal, missing)
    add("행정소송", None, 90, ("56②", "56③"),
        "심사청구 또는 심판청구와 그 결정을 거쳐야 합니다.",
        ["심사청구 또는 심판청구 결정 통지 수령일"], "전치 필요")
    result["제출 특례"] = _basis("5조의2①", "61③", "66⑥", "80조의2", "6", "61④")
    result["제출 특례 안내"] = (
        "우편 제출은 제61조제3항 및 각 절차의 준용 규정에 따라 우편날짜도장 등을 확인합니다. "
        "제6조 연장 통지 또는 제61조제4항의 사유가 있으면 적용 요건과 소멸일을 확인합니다."
    )
    return result
