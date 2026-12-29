"""과점주주 간주취득의 취득일별 요건과 계산 MCP deemed_acquisition_majority_shareholder 입력."""
import json
from bisect import bisect_right
from datetime import date
from functools import lru_cache
from pathlib import Path
from typing import Literal, get_args

from .errors import input_error, out_of_scope

ACQUISITION = "지방세법 제7조"
BASE = "지방세법 제10조의6"
SHARES = "지방세법 시행령 제11조"
SCOPE = "지방세법 시행령 제10조의2"
DEFINITION = "지방세기본법 제46조"
RELATIONS = "지방세기본법 시행령 제2조"
MARKET = "지방세기본법 시행령 제24조"
OLD_DEFINITION = "지방세기본법 제47조"
OLD_RELATIONS = "지방세기본법 시행령 제2조의2"
OLD_BASE = "지방세법 제10조"
CALCULATOR = "계산 MCP deemed_acquisition_majority_shareholder"
CALC_FIELDS = ("acquired_on", "case", "property_total", "ratio_after", "ratio_before_max", "at_incorporation")
Relation = Literal["친족관계", "경제적 연관관계", "경영지배관계",
                   "경제적 연관관계(주주·유한책임사원인 임원·사용인)", "경제적 연관관계(생계 관계만)"]
BeforeStatus = Literal["과점주주", "그 밖의 주주·유한책임사원", "주주·유한책임사원 아님"]
REFORM = "2023-03-14"
RENUMBERED = "2017-03-28"
MATCH_METHOD = "이분 탐색: 앞뒤 받은 판의 문언이 같아 사이 판도 같다고 봄"


@lru_cache(maxsize=1)
def _archive():
    return json.loads((Path(__file__).with_name("data") / "majority_shareholder.json").read_text(encoding="utf-8"))


def _source(article, location, day):
    archive = _archive()
    data = archive["조문"][article]
    editions = archive["법령별 시행일"][article.rsplit(" ", 1)[0]]
    effective = editions[bisect_right(editions, day) - 1]
    records = data["시행본"]
    index = bisect_right(records, day, key=lambda r: r["시행일"])
    previous = records[index - 1] if index else None
    following = records[index] if index < len(records) else None
    ref = previous or following
    wording = ref["문언"]
    row = {"근거": article + (location if wording else ""), "기준 날짜": day, "적용 시행본": None,
           "원문 위치": ref["원문 위치"], "원문 발췌": list(data["문언"][wording]) if wording else []}
    direct = ref["시행일"] == effective
    if direct or (previous and following and previous["다음 판과 같은 문언"]):
        row.update({"적용 시행본": effective, "같은 문언 판": ref["시행일"],
                    "확인 방법": "취득일 시행본 원문 확인" if direct else MATCH_METHOD})
        if wording is None:
            row["조문 상태"] = "조문 없음"
        return row
    bounds = []
    for label, record in (("앞 원문", previous), ("뒤 원문", following)):
        bounds.append(f"{label}(시행일 {record['시행일']}, 조회 기준일 {record['확인일']})" if record else f"{label} 없음")
    note = f"{day} 시행본 미확인. " + ", ".join(bounds) + "."
    if article == SHARES and following and following["시행일"] == "2026-12-03":
        note += " 2026-12-03 판 제1항에 <개정 2010.12.30, 2017.3.27, 2023.3.14> 표시가 있다. 중간 판 미확인."
    row.update({"대조 시행본": ref["시행일"], "대조 범위": note})
    return row


def _case(prior, status):
    if status == "과점주주":
        return "지분 증가"
    if prior is False:
        return "최초"
    if prior and status is not None:
        return "다시 과점주주"
    return None


def _share_test(case, ratio, maximum, prior_entry, status):
    if case == "최초":
        return True if status == "그 밖의 주주·유한책임사원" else None
    if case == "지분 증가" and ratio is not None and maximum is not None:
        return ratio > maximum
    if case == "다시 과점주주" and ratio is not None and prior_entry is not None:
        return ratio > prior_entry
    return None


def guide(acquired_on, listed=None, ratio_after=None, ratio_before_max=None, prior_majority=None,
          related_parties=None, exercises_rights=None, at_incorporation=None, voting_excluded_shares=None,
          status_before=None, ratio_at_prior_entry=None):
    try:
        day = date.fromisoformat(acquired_on)
        if day.isoformat() != acquired_on:
            raise ValueError
    except (TypeError, ValueError):
        return input_error("acquired_on은 실제 취득일을 YYYY-MM-DD로 입력")
    if not "2016-01-01" <= acquired_on <= "2027-12-31":
        return out_of_scope("취득일 대조 범위는 2016-01-01~2027-12-31. 계산 MCP 취득일 범위는 2023-03-14~2027-12-31.")
    for name, ratio in (("ratio_after", ratio_after), ("ratio_before_max", ratio_before_max),
                        ("ratio_at_prior_entry", ratio_at_prior_entry)):
        if ratio is not None and (isinstance(ratio, bool) or not isinstance(ratio, (int, float)) or not 0 <= ratio <= 1):
            return input_error(f"{name}는 0~1 비율")
    if related_parties is not None and (not isinstance(related_parties, list)
                                        or any(rel not in get_args(Relation) for rel in related_parties)):
        return input_error("related_parties에는 합산한 사람마다 취득일 당시의 친족관계·경제적 연관관계·경영지배관계를 입력")
    if status_before is not None and status_before not in get_args(BeforeStatus):
        return input_error("status_before는 " + " | ".join(get_args(BeforeStatus)))
    if prior_majority is False and status_before == "과점주주":
        return input_error("prior_majority와 취득 직전 과점주주 이력을 다시 확인")

    old = acquired_on < RENUMBERED
    narrowed = acquired_on >= REFORM
    act = _source(ACQUISITION, "제5항", acquired_on)
    shares = _source(SHARES, "제1항~제3항", acquired_on)
    if old:
        definition = _source(OLD_DEFINITION, "제2호 및 각 호 외의 부분(현 제46조제2호 및 각 호 외의 부분)", acquired_on)
        relations = _source(OLD_RELATIONS, "제1항~제4항(현 제2조제1항~제4항)", acquired_on)
    else:
        definition = _source(DEFINITION, " 각 호 외의 부분 및 제2호", acquired_on)
        relations = _source(RELATIONS, "제1항~제4항", acquired_on)
    scope = _source(SCOPE, "제1항·제2항", acquired_on)
    base_article = _source(BASE, "제4항", acquired_on)
    base = (_source(OLD_BASE, "제4항(현 제10조의6제4항)", acquired_on)
            if acquired_on < "2023-01-01" else base_article)
    sources = [act, definition, relations, scope, shares, base]
    if acquired_on < "2023-01-01":
        sources.append(base_article)
    if old:
        sources.append(_source(MARKET, "제1항·제2항(구 법 제47조제2호(현 법 제46조제2호)의 위임, 구 영 제2조의2(현 영 제2조) 인용)", acquired_on))
    rows = []

    def add(title, source, verdict, check, excerpts=None):
        evidence = {k: v for k, v in source.items() if k != "기준 날짜"}
        if excerpts is not None:
            evidence["원문 발췌"] = excerpts
        rows.append({**evidence, "요건": title, "판정": {True: "충족", False: "미충족", None: "확인 필요"}[verdict],
                     "확인할 사실": check})

    unlisted = None if listed is None else not listed
    add("상장법인 제외", definition, unlisted, "취득일 당시 대통령령으로 정하는 증권시장 상장 여부",
        definition["원문 발췌"][:1])
    majority = None
    if exercises_rights is False or (ratio_after is not None and ratio_after <= 0.5):
        majority = False
    elif ratio_after is not None and exercises_rights is True:
        majority = True
    vote_note = {True: "의결권 없는 주식을 분모와 보유 주식 수에서 제외한 비율인지 확인",
                 False: "주주명부상 발행주식 총수 또는 출자총액 확인",
                 None: "의결권 없는 주식 유무와 제외 후 비율 확인"}[voting_excluded_shares]
    add("과점주주 비율과 실질적 권리 행사", definition, majority,
        vote_note + ". 합산한 주식 또는 출자에 관한 실질적 권리 행사 여부.", definition["원문 발췌"][1:])
    employee = "경제적 연관관계(주주·유한책임사원인 임원·사용인)"
    relation_verdict = None
    if (relations["적용 시행본"] and related_parties and all(rel == employee for rel in related_parties)
            and any("1. 임원과 그 밖의 사용인" in quote.splitlines() for quote in relations["원문 발췌"])):
        relation_verdict = True
    add("특수관계인 범위", relations, relation_verdict,
        "합산한 사람별로 취득일의 촌수·혼인, 고용·생계 또는 지배 관계를 발췌와 대조")
    special = None
    if narrowed:
        if related_parties is not None:
            if "경제적 연관관계(생계 관계만)" in related_parties:
                special = False
            elif all(rel in ("친족관계", employee) for rel in related_parties):
                special = True
        add("시행령 제10조의2의 과점주주 범위", scope, special,
            "제1항제1호의 친족인지, 임원·사용인이 주주 또는 유한책임사원인지, 경영지배 경로와 제2항 기준을 충족하는지 확인")
    add("설립 시 취득 제외", act, None if at_incorporation is None else not at_incorporation,
        "법인설립 시 발행하는 주식 또는 지분을 취득하여 과점주주가 되었는지")

    case = _case(prior_majority, status_before)
    share_check = "취득 직전 주주·유한책임사원 지위와 과점주주 이력 확인. 계속 보유는 종전 최고비율, 재진입은 종전 과점주주가 된 당시 비율과 비교."
    if shares["적용 시행본"] is None:
        share_verdict = case = None
    elif status_before == "주주·유한책임사원 아님" and (
        case == "최초" or (case == "다시 과점주주" and acquired_on >= "2018-01-01")
    ):
        share_verdict = None
        paragraph = "제1항" if case == "최초" else "제3항"
        share_check = (f"지방세법 시행령 제11조{paragraph}은 ‘주주 또는 유한책임사원’의 지위를 전제로 한다. "
                       "지방세법 제7조제5항은 ‘법인의 주식 또는 지분을 취득함으로써’라고 하여 취득 전 주주 지위를 명시하지 않는다. "
                       "취득 직전에 그 지위가 없었던 사람에게 두 규정을 어떻게 적용하는지 확인.")
    else:
        share_verdict = _share_test(case, ratio_after, ratio_before_max, ratio_at_prior_entry, status_before)
    if case:
        share_check = f"{case} — " + share_check
    index = {"최초": 0, "지분 증가": 1, "다시 과점주주": 2}
    quotes = shares["원문 발췌"]
    add("취득으로 보는 지분의 구분", shares, share_verdict, share_check, [quotes[index[case]]] if case else quotes)

    # case는 사실관계가 정해진 경우에만 전달한다. 취득 여부·감면에 대한 결론은 내리지 않는다.
    handoff_case = case if (majority is True and unlisted is True and related_parties is not None
                            and (not narrowed or special is True) and share_verdict is True) else None
    args = {k: v for k, v in (("acquired_on", acquired_on), ("case", handoff_case), ("ratio_after", ratio_after),
                               ("ratio_before_max", ratio_before_max), ("at_incorporation", at_incorporation)) if v is not None}
    fill = [key for key in CALC_FIELDS if key not in args]
    if case == "다시 과점주주" and ratio_at_prior_entry is not None and ratio_before_max is None:
        fill[fill.index("ratio_before_max")] = f"ratio_before_max — 종전에 과점주주가 된 당시 비율(ratio_at_prior_entry 값 {ratio_at_prior_entry})"
    limits = [_archive()["설명"], "적용 시행본은 취득일에 시행 중인 법령의 시행일이다. 같은 문언 판과 원문 위치는 발췌 근거로 삼은 판을 가리킨다.",
              "감면(지방세특례제한법)과 취득세 중과는 별도로 확인한다. 개별 부칙의 적용례·경과조치는 보관 자료에 없다."]
    if not old:
        limits.append("보관한 지방세기본법 시행령 제24조는 구 제47조의 위임 규정이다. 제46조가 위임한 증권시장의 범위는 취득일 당시 시행령에서 별도로 확인한다.")
    limits.extend(f"{s['근거']} — {s['대조 범위']}" for s in sources if "대조 범위" in s)
    result = {"기준일": acquired_on, "요건별 판정": rows, "판정 근거(행위시점)": sources,
              "계산 MCP 입력": args, "채울 인자": fill, "주의·한계": limits}
    if not narrowed:
        limits.append("계산 MCP의 acquired_on 범위는 2023-03-14~2027-12-31이다.")
    reasons = []
    if listed is True:
        reasons.append("취득일에 상장된 법인")
    if ratio_after is not None and ratio_after <= 0.5:
        reasons.append("취득 후 합산 비율 50% 이하")
    if reasons:
        limits.append("계산 인계 보류 사유 — " + ", ".join(reasons) + ".")
    elif handoff_case == "다시 과점주주" and ratio_before_max is not None and ratio_before_max != ratio_at_prior_entry and narrowed:
        limits.append("제11조제3항의 종전 과점주주가 된 당시 비율과 이전 최고비율이 다르다. 계산 MCP에는 ratio_before_max만 있어 계산 인계를 보류한다.")
    elif narrowed:
        result["계산 다음 단계"] = {"도구": CALCULATOR, "인자": args, "채울 인자": fill,
                               "용도": "요건 및 미확인 사실 확인 후 계산. property_total은 계산 도구에서 입력."}
    return result
