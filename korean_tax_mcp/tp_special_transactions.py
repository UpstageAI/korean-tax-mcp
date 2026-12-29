"""정상원가분담·제3자 개입 거래·상계거래의 개별 사실을 행위일 조문과 대조한다."""
import json
from datetime import date
from functools import lru_cache
from pathlib import Path
from typing import Literal, get_args

from . import i18n
from .article_editions import MATCH_METHOD, edition_source
from .errors import input_error, out_of_scope

Kind = Literal["정상원가분담", "제3자 개입 거래", "상계거래"]
ACT = "국제조세조정에 관한 법률 제"
DECREE = "국제조세조정에 관한 법률 시행령 제"
TRANSITION = "법은 신 조문, 시행령은 구 조문 번호로 시행 중 — 2021년 전부개정 법 부칙에서 확인"
LABELS = {
    "joint_development_agreement": ("사전 원가분담 약정에 따른 무형자산 공동개발 또는 확보",
                                    "Joint development or acquisition of an intangible under a prior cost-sharing agreement"),
    "foreign_related_participant": ("거주자와 국외특수관계인의 공동 참여", "Participation by the resident and a foreign related party"),
    "contribution_differs": ("거주자의 실제 분담액이 정상원가분담액보다 적거나 많음",
                             "Resident’s actual contribution below or above the arm’s-length contribution"),
    "benefit_proportionate_share": ("독립 당사자 간 통상적인 약정을 기준으로 한 기대편익 비례 배분",
                                    "Allocation in proportion to expected benefits under an arm’s-length agreement"),
    "force_majeure": ("천재지변 등 불가항력으로 약정대로 분담하지 못한 사정의 인정",
                      "Recognized inability to share costs as agreed due to force majeure"),
    "excluded_costs_removed": ("참여자 소유 무형자산 사용대가와 분담액 차입 지급이자 제외",
                               "Exclusion of charges for participants’ intangibles and interest on borrowing to fund contributions"),
    "costs_shared_as_agreed": ("약정 체결과 실제 원가등의 분담", "Conclusion of an agreement and actual sharing of costs"),
    "expected_benefit_measure": ("개발 후 예상되는 원가 절감 또는 매출액·영업이익·사용량·생산량·판매량 증가로 기대편익 산정",
                                 "Use of projected cost savings or increases in sales, operating profit, usage, output or sales volume"),
    "benefit_ratio_changed": ("개발 후 거주자의 기대편익 비율이 당초 예상 비율보다 20% 이상 증가 또는 감소",
                              "Increase or decrease of at least 20% in the resident’s expected-benefit ratio compared with the initial estimate"),
    "entry_or_withdrawal": ("원가분담 약정에 중도 참여 또는 중도 탈퇴", "Entry into or withdrawal from the cost-sharing agreement"),
    "consideration_differs": ("중도 참여·탈퇴 시 수수한 기대편익 대가와 정상가격의 차이",
                              "Difference between the consideration exchanged for expected benefits on entry or withdrawal and its arm’s-length price"),
    "statement_filed": ("신고 시 원가등의 분담액 조정 명세서 제출", "Filing of the cost contribution adjustment statement with the tax return"),
    "unrelated_international_transaction": ("거주자와 국외특수관계인이 아닌 자 사이의 국제거래",
                                            "International transaction between the resident and a party other than a foreign related party"),
    "prior_contract": ("거주자와 국외특수관계인 간 사전계약 또는 거래 증거로 인정되는 사전 실질 합의",
                       "Prior contract between the resident and the foreign related party, including a prior substantive agreement established by evidence"),
    "terms_determined": ("거주자와 국외특수관계인 간 거래 조건의 실질적 결정",
                         "Substantive determination of the transaction terms by the resident and the foreign related party"),
    "price_differs": ("국제거래의 거래가격과 정상가격의 차이", "Difference between the transaction price and the arm’s-length price"),
    "same_foreign_related_party": ("같은 국외특수관계인과의 다른 국제거래", "Another international transaction with the same foreign related party"),
    "same_tax_year": ("두 국제거래의 과세연도 일치", "Both international transactions in the same tax year"),
    "prior_offset_agreement": ("다른 국제거래로 차액을 상계하기로 한 사전 합의", "Prior agreement to offset the price difference through the other transaction"),
    "offset_proven": ("거주자가 사전 합의 사실과 상계거래 내용을 증명", "Evidence from the resident establishing the prior agreement and the offsetting transaction"),
    "withholding_transaction": ("상계거래 중 해당 조문이 열거한 원천징수 대상 거래 존재",
                                "Presence of a transaction subject to the withholding provisions listed in the article"),
}


@lru_cache(maxsize=1)
def _archive():
    path = Path(__file__).with_name("data") / "tp_special_transactions.json"
    return json.loads(path.read_text(encoding="utf-8"))


def _requirements(kind, day):
    """각 인자에 해당하는 조·항·호. 항 번호 0은 항 번호가 없는 본문이다."""
    new_act = day >= "2021-01-01"
    if kind == "제3자 개입 거래":
        act = ACT + ("10조" if new_act else "7조")
        yield "unrelated_international_transaction", act, 0, 0
        yield "prior_contract", act, 0, 1
        yield "terms_determined", act, 0, 2
    elif kind == "상계거래":
        act = ACT + ("11조" if new_act else "8조")
        yield "price_differs", act, 1, 0
        for key in ("same_foreign_related_party", "same_tax_year", "prior_offset_agreement"):
            yield key, act, 1, 1 if new_act else 0
        yield "offset_proven", act, 1, 2 if new_act else 0
        yield "withholding_transaction", act, 2, 0
    else:
        act = ACT + ("9조" if new_act else "6조의2")
        new_decree = day >= "2021-02-17"
        numbers = (("17조", "17조", "18조", "19조", "20조") if new_decree
                   else ("14조의2", "14조의3", "14조의4", "14조의5", "14조의6"))
        share, benefit, change, entry, filing = (DECREE + n for n in numbers)
        yield "joint_development_agreement", act, 1, 0
        yield "foreign_related_participant", act, 1, 0
        yield "contribution_differs", act, 1, 0
        yield "benefit_proportionate_share", act if new_act else share, 2, 0
        if day >= "2022-01-01":
            yield "force_majeure", act, 2, 0
        yield "excluded_costs_removed", share, 2, 0
        yield "costs_shared_as_agreed", share, 3, 0
        yield "expected_benefit_measure", benefit, 4 if new_decree else 1, 0
        yield "benefit_ratio_changed", change, 1, 0
        yield "entry_or_withdrawal", entry, 0, 0
        yield "consideration_differs", entry, 0, 0
        yield "statement_filed", filing, 1, 0


def guide(kind, base_date, *, lang="ko", **facts):
    english = lang == "en"
    if kind not in get_args(Kind):
        return input_error("kind must be one of " + ", ".join(get_args(Kind)) if english else "kind는 " + " | ".join(get_args(Kind)))
    try:
        if date.fromisoformat(base_date).isoformat() != base_date:
            raise ValueError
    except (TypeError, ValueError):
        return input_error("base_date must be YYYY-MM-DD" if english else "base_date는 YYYY-MM-DD")
    if not "2016-01-01" <= base_date <= "2027-12-31":
        return out_of_scope("Source coverage: 2016-01-01 to 2027-12-31" if english else "원문 대조 기간은 2016-01-01~2027-12-31")
    for key, value in facts.items():
        if key not in LABELS or (value is not None and type(value) is not bool):
            return input_error(f"{key}: use true, false or null" if english else f"{key}는 true, false 또는 null")

    transition = kind == "정상원가분담" and "2021-01-01" <= base_date < "2021-02-17"
    limits = ["Check the application and transitional provisions in the addenda separately." if english
              else "부칙의 적용례·경과조치는 별도로 확인한다."]
    if transition:
        limits.append("The Act uses the new numbers and the Decree still uses the old numbers. Check the addenda to the 2021 revision."
                      if english else TRANSITION)

    archive = _archive()
    sources = {}
    rows = []
    missing = []
    states = {True: "met", False: "not met", None: "needs confirmation"} if english else {True: "충족", False: "미충족", None: "확인 필요"}
    for key, article, paragraph, item in _requirements(kind, base_date):
        if article not in sources:
            source = edition_source(archive, article, "", base_date, "기준일 시행본 원문 확인")
            source["제목"] = archive["조문"][article]["제목"]
            if "대조 범위" in source:
                limits.append(source["대조 범위"])
            if english and "확인 방법" in source:
                source["확인 방법"] = ("Matching text in archived editions on either side" if source["확인 방법"] == MATCH_METHOD
                                     else "Archived text of the edition in force")
            sources[article] = source
        source = sources[article]
        quote = source["원문 발췌"][max(paragraph - 1, 0)]
        location = f"제{paragraph}항" if paragraph else ""
        if item:
            quote = next(line for line in quote.splitlines() if line.startswith(f"{item}. "))
            location += f"제{item}호"
        elif key in ("unrelated_international_transaction", "price_differs"):
            quote = quote.splitlines()[0]
        value = facts.get(key)
        if value is None:
            missing.append(key)
        verdict = None if transition or source["적용 시행본"] is None else value
        rows.append({**source, "근거": article + location, "원문 발췌": [quote], "요건": LABELS[key][int(english)],
                     "인자": key, "판정": states[verdict]})

    next_tools = (["transfer_pricing_guide — arm’s-length methods and ranges", "tp_comparability_review — review of comparable transactions"]
                  if english else ["transfer_pricing_guide — 정상가격 산출방법과 범위", "tp_comparability_review — 비교대상 후보의 비교가능성 검토"])
    result = {"기준일": base_date, "요건별 판정": rows, "판정 근거(행위시점)": list(sources.values()),
              "채울 인자": missing, "주의·한계": limits, "다음에 부를 도구": next_tools}
    if english:
        result["transfer_pricing_basis_at_event"] = result.pop("판정 근거(행위시점)")
        return i18n.english(result, translate=False)
    return result
