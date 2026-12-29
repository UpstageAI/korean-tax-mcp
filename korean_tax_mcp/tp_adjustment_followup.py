"""이전가격 조정 후의 소득처분·반환·대응조정 요건을 기준일 시행본과 대조한다."""
import json
from datetime import date
from functools import lru_cache
from math import isfinite
from pathlib import Path
from typing import Literal, get_args

from .article_editions import edition_source
from .errors import input_error, out_of_scope

Basis = Literal["신고", "결정·경정"]
Counterparty = Literal["출자한 법인", "주주", "그 밖"]
Exclusion = Literal["", "처분 요청서 제출", "폐업", "부과제척기간 4개월 내 만료", "신고 때 바로 처분 선택"]
ACT = "국제조세조정에 관한 법률 제"
DECREE = "국제조세조정에 관한 법률 시행령 제"
LAW_REFORM = "2021-01-01"
DECREE_REFORM = "2021-02-17"
TRANSITION = ("법은 신 조문, 시행령은 구 조문 번호로 시행 중 — "
              "구 시행령이 신법 아래에서 계속 적용되는지는 2021년 전부개정 법 부칙에서 확인")
CALC = "계산 MCP tp_adjustment_followup"
CALC_LAST_DATE = "2027-12-31"  # 계산 MCP 지원 끝과 맞춤. test_map_handoff_date_order에서 개시일 상한을 확인한다.
STATES = {True: "충족", False: "미충족", None: "확인 필요"}


@lru_cache(maxsize=1)
def _archive():
    return json.loads((Path(__file__).with_name("data") / "tp_adjustment_followup.json").read_text(encoding="utf-8"))


def _all(*facts):
    if False in facts:
        return False
    return None if None in facts else True


def _matches(value, target):
    return None if value is None else value == target


def _date_ok(value):
    try:
        return date.fromisoformat(value).isoformat() == value
    except (TypeError, ValueError):
        return False


def _relation(counterparty, relation, confirmed):
    # 명시적인 관계 진술만 자동 대조한다. 다른 서술은 사용자가 분류와 근거의 일치를 확인한다.
    statements = {"내국법인이 출자한 법인": "출자한 법인", "내국법인의 주주": "주주",
                  "출자한 법인과 주주 모두에 해당하지 않음": "그 밖"}
    if not counterparty or not isinstance(relation, str) or not relation.strip():
        return None
    description = relation.strip()
    if description in {"모름", "불명", "미확인", "확인 중", "확인 필요", "관계 확인 중", "?"}:
        return None
    stated = statements.get(description)
    if stated is not None:
        return stated == counterparty and confirmed is not False
    return confirmed


def guide(start_date, *, basis=None, counterparty=None, exclusion=None, related_party_confirmed=None,
          income_transferred=None, counterparty_relation=None, relation_confirmed=None, returned_in_time=None,
          map_started=None, map_started_in_time=None, correlative_conditions_met=None,
          adjustment=None, returned=None, fiscal_year_end=None, return_date=None, interest_rate=None,
          assessment_period_end=None, map_notice_date=None, map_start_date=None, transfer_notice_date=None,
          correlative_notice_date=None):
    dates = dict(start_date=start_date, fiscal_year_end=fiscal_year_end, return_date=return_date,
                 assessment_period_end=assessment_period_end, map_notice_date=map_notice_date,
                 map_start_date=map_start_date, transfer_notice_date=transfer_notice_date,
                 correlative_notice_date=correlative_notice_date)
    for name, value in dates.items():
        if (value is not None or name == "start_date") and not _date_ok(value):
            return input_error(f"{name}는 YYYY-MM-DD")
    if not "2016-01-01" <= start_date <= "2027-12-31":
        return out_of_scope("기준일 원문 대조 기간은 2016-01-01~2027-12-31")
    for name, value, choices in (("basis", basis, Basis), ("counterparty", counterparty, Counterparty),
                                 ("exclusion", exclusion, Exclusion)):
        if value is not None and value not in get_args(choices):
            return input_error(f"{name}에 쓸 수 있는 값은 {get_args(choices)}")
    if adjustment is not None and (type(adjustment) is not int or adjustment <= 0):
        return input_error("adjustment는 0보다 큰 정수")
    if returned is not None and (type(returned) is not int or returned < 0):
        return input_error("returned는 0 이상의 정수")
    if interest_rate is not None and (type(interest_rate) not in (float, int) or not isfinite(interest_rate)):
        return input_error("interest_rate는 유한한 수")

    new_law = start_date >= LAW_REFORM
    new_decree = start_date >= DECREE_REFORM
    transition = new_law and not new_decree
    tax, agreement = (ACT + "13조", ACT + "12조") if new_law else (ACT + "9조", ACT + "10조")
    numbers = ("21조", "22조", "23조", "24조", "25조") if new_decree else ("17조", "15조의2", "16조", "15조", "15조")
    proc, refund, disposal, reserve, exclude = (DECREE + n for n in numbers)
    archive = _archive()
    sources = {}
    limits = ["부칙의 적용례·경과조치는 별도 확인한다. 금액과 기한은 계산 MCP에서 확인한다."]
    for article in dict.fromkeys((tax, agreement, reserve, exclude, refund, disposal, proc)):
        source = edition_source(archive, article, "", start_date, "기준일 시행본 원문 확인")
        source["제목"] = archive["조문"][article]["제목"]
        sources[article] = source
        if "대조 범위" in source:
            limits.append(source["대조 범위"])
    sources[refund]["안내"] = (("제2항" if new_decree else "제1항") +
                            " 반환이자 산식에서 위임한 시행규칙의 이자율을 확인한다. 시행규칙 원문은 보관 범위 밖이다.")
    if transition:
        limits.append(TRANSITION)

    rows = []

    def add(title, article, paragraph, location, verdict, check, *, also=(), quote=None):
        source = sources[article]
        if transition or any(sources[a]["적용 시행본"] is None for a in (article, *also)):
            verdict = None
        row = {k: v for k, v in source.items() if k not in ("안내", "기준 날짜")}
        row.update({"근거": article + location, "원문 발췌": [quote or source["원문 발췌"][paragraph - 1]],
                    "요건": title, "판정": STATES[verdict], "확인할 사실": check})
        rows.append(row)

    target = _all(related_party_confirmed, income_transferred)
    assessed = _matches(basis, "결정·경정")
    add("정상가격 조정 익금산입액의 국외특수관계인 이전", tax, 1, "제1항", target,
        "해당 조정으로 내국법인의 익금에 산입된 금액이 이전되었는지와 상대방의 국외특수관계인 해당 여부")
    filing_reserve = "내국법인" in sources[reserve]["원문 발췌"][0]
    if basis != "신고" or not filing_reserve:
        add("과세당국의 결정·경정에 따른 임시유보 처분 대상", reserve, 1, "제1항", assessed,
            "반환 여부 확인 전 과세당국의 결정·경정 경로인지 확인. 배제 사유는 별도 확인", also=(tax,))
    if filing_reserve and basis != "결정·경정":
        add("내국법인의 신고에 따른 임시유보 처분 대상", reserve, 1, "제1항", _matches(basis, "신고"),
            "반환 여부 확인 전 내국법인의 신고 경로인지 확인. 배제 사유는 별도 확인", also=(tax,))

    exclusion_para = 1 if new_decree else 3
    rules = sources[exclude]["원문 발췌"][exclusion_para - 1].splitlines()
    reasons = (["처분 요청서 제출", "폐업", "부과제척기간 4개월 내 만료"] if new_decree
               else ["부과제척기간 4개월 내 만료", "처분 요청서 제출", "폐업"])
    if any(line.startswith("4. ") for line in rules):
        reasons.append("신고 때 바로 처분 선택")
    supported_reason = exclusion in reasons
    reason_met = None
    location = f"제{exclusion_para}항"
    reason_quote = None
    if supported_reason:
        index = reasons.index(exclusion) + 1
        reason_quote = rules[index]
        location += f"제{index}호"
        reason_met = {"부과제척기간 4개월 내 만료": assessed,
                      "신고 때 바로 처분 선택": _matches(basis, "신고")}.get(exclusion, True)
        if not new_decree and start_date < "2020-02-11":
            reason_met = _all(reason_met, assessed)
    add("임시유보 적용 배제 사유 해당", exclude, exclusion_para, location, reason_met,
        "당시 사유 중 확인한 사실과 조정 경로를 대조한다. " + " / ".join(reasons), quote=reason_quote)
    add("기한 안 반환·확인서 제출로 처분하지 않는 요건", refund, 1, "제1항", returned_in_time,
        "해당 금액과 반환이자를 반환하고 해당 기산일부터 기한 안에 확인서를 제출했는지 확인. "
        "배제 사유로 처분 후 통지된 경우에는 " + (exclude + "제5항" if new_decree else disposal + "제3항") + "도 확인",
        also=(exclude, disposal, tax))

    relation_ok = _relation(counterparty, counterparty_relation, relation_confirmed)
    order = ("출자한 법인", "주주", "그 밖") if new_decree else ("주주", "출자한 법인", "그 밖")
    location = "제1항"
    quote = None
    check = "국제거래 상대방과 내국법인 사이의 출자 방향 및 주주 해당 여부"
    if counterparty:
        item = order.index(counterparty) + 1
        location += f"제{item}호"
        quote = sources[disposal]["원문 발췌"][0].splitlines()[item]
        check += f". 선택한 구분은 {counterparty}, 조문상 처분·조정 구분은 " + ("출자의 증가" if counterparty == "출자한 법인" else "배당")
    if counterparty and relation_ok is None:
        check += ". counterparty_relation에 관계를 적고, 자료로 해당 분류를 확인했다면 relation_confirmed에 표시"
    add("미반환 금액 처분을 위한 상대방 구분", disposal, 1, location, relation_ok, check, quote=quote)
    if "상호합의절차" in sources[refund]["원문 발췌"][0]:
        add("상호합의 개시에 따른 반환 확인 기한 특례", refund, 1, "제1항" + ("제2호" if new_decree else ""),
            _all(assessed, map_started, map_started_in_time),
            "임시유보 처분 통지서 수령 후 법정 기간 안에 상호합의절차가 개시되었는지 확인")
    add("대응조정 신청 요건", proc, 1, "제1항", correlative_conditions_met,
        f"{agreement}제1항의 체약상대국 정상가격 조정과 상호합의 종결, 신청서·종결 통보서를 갖춘 기한 내 수정신고 또는 경정청구",
        also=(agreement,))
    values = dict(**dates, adjustment=adjustment, basis=basis, counterparty=counterparty,
                  returned=returned, interest_rate=interest_rate, exclusion=exclusion)
    if exclusion and (not supported_reason or reason_met is False):
        values["exclusion"] = None
    if relation_ok is False:
        values["counterparty"] = None
    if values["exclusion"] or basis == "신고":
        del values["map_start_date"], values["map_notice_date"]
    elif map_notice_date is not None and map_start_date is None:
        del values["map_notice_date"]
        limits.append("상호합의 결과 통보일(map_notice_date)만 입력해 계산 인자에서 뺐다. 개시일(map_start_date)을 확인한 뒤 두 날짜를 함께 입력한다.")
    elif (new_law and not exclusion and map_start_date is not None
          and not start_date <= map_start_date <= (map_notice_date or CALC_LAST_DATE)):
        values["map_start_date"] = values["map_notice_date"] = None
        limits.append("상호합의 날짜를 계산 인자에서 뺐다. 개시일(map_start_date)은 기준일 당일 또는 그 이후이고 "
                      "결과 통보일(map_notice_date)보다 늦지 않아야 한다. 결과 통보일을 생략하면 계산 도구가 "
                      f"받는 개시일은 {CALC_LAST_DATE}까지다. 날짜를 확인한 뒤 다시 입력한다.")
    elif map_start_date is not None and map_notice_date is None:
        limits.append("임시유보 처분 통지서를 받은 날부터 90일 안에 상호합의절차가 개시된 경우에는 "
                      "결과를 통보받은 날(map_notice_date)을 확인한 뒤 계산한다.")
    if values["exclusion"] != "부과제척기간 4개월 내 만료":
        del values["assessment_period_end"]
    if not values["exclusion"] or basis == "신고" or values["exclusion"] == "신고 때 바로 처분 선택":
        del values["transfer_notice_date"]
    args = {k: v for k, v in values.items() if v is not None}
    fill = [k for k in values if k not in args]
    as_of = start_date.replace("-", "")
    result = {"기준일": start_date, "요건별 판정": rows, "판정 근거(행위시점)": list(sources.values()),
              "계산 MCP 입력": args, "채울 인자": fill, "주의·한계": limits,
              "다음에 부를 도구": [
                  f"law_article(law_name='국제조세조정에 관한 법률', article='제2조', as_of='{as_of}') — 국외특수관계인의 정의",
                  f"law_article(law_name='국제조세조정에 관한 법률 시행령', article='제2조', as_of='{as_of}') — 특수관계의 세부 기준",
                  "계산 MCP assessment_limitation — 부과제척기간 만료일"]}
    if not new_law:
        limits.append(f"계산 지원 기간 밖이다. start_date는 2021-01-01~{CALC_LAST_DATE}만 지원한다.")
        return result
    if transition or any(s["적용 시행본"] is None for s in sources.values()):
        return result
    limits.append("처분 요청서 제출·폐업은 처음부터 임시유보를 하지 않는 경우(시행령 제25조제1항)만 계산 MCP가 다룬다. "
                  "임시유보 뒤에 생긴 경우(제2항)는 계산 밖이다.")
    if target is False:
        limits.append("조정 대상 요건이 미충족이어서 후속 계산을 안내하지 않는다.")
    elif exclusion and not supported_reason:
        limits.append("선택한 배제 사유가 기준일 시행본에 없어 계산 인계 전에 exclusion을 다시 확인한다.")
    elif reason_met is False or relation_ok is False:
        limits.append("입력한 분류가 확인한 사실과 맞지 않아 계산 인계 전에 다시 확인한다.")
    elif returned_in_time is True and adjustment is not None and returned == adjustment:
        limits.append("익금산입액 전액의 기한 내 반환과 확인서 제출을 확인하여 미반환 금액 처분 계산을 생략한다.")
        limits.append("반환이자와 확인서 기한은 계산 MCP tp_adjustment_followup으로 셀 수 있다.")
    else:
        purpose = "미확인 요건과 필요한 인자를 확인한 뒤 반환 금액·기한 계산"
        if reason_met is True:
            purpose = "임시유보 없이 바로 처분하는 경로의 처분 계산"
            if basis != "신고":
                purpose += ". 결정·경정 시 15일 통지 기한, 통지서 수령일 기준 90일 확인서 기한 확인. 배당이면 지급시기도 확인"
        result["계산 다음 단계"] = {"도구": CALC, "인자": args, "채울 인자": fill,
                                   "용도": purpose}
    return result
