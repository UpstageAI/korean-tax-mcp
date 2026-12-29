"""기준일의 조 제목·시행본·원문과 계산 경로를 보관 자료에서 독립 대조한다."""
import asyncio
import hashlib
import json
import re
from bisect import bisect_right
from datetime import date, timedelta
from itertools import product
from pathlib import Path

import pytest

from korean_tax_mcp import tp_adjustment_followup as tp
from korean_tax_mcp.server import mcp
from scripts.pack_tp_adjustment_followup import build

FIX = Path(__file__).parent / "fixtures"
NAME = "tp_adjustment_followup_guide"
TARGET = "정상가격 조정 익금산입액의 국외특수관계인 이전"
RESERVE = "과세당국의 결정·경정에 따른 임시유보 처분 대상"
FILING_RESERVE = "내국법인의 신고에 따른 임시유보 처분 대상"
EXCLUSION = "임시유보 적용 배제 사유 해당"
RETURN = "기한 안 반환·확인서 제출로 처분하지 않는 요건"
RELATION = "미반환 금액 처분을 위한 상대방 구분"
MAP = "상호합의 개시에 따른 반환 확인 기한 특례"
CORRELATIVE = "대응조정 신청 요건"
MAP_START_NOTE = ("임시유보 처분 통지서를 받은 날부터 90일 안에 상호합의절차가 개시된 경우에는 "
                  "결과를 통보받은 날(map_notice_date)을 확인한 뒤 계산한다.")


def load(name):
    return json.loads((FIX / name).read_text(encoding="utf-8"))


def findings(result):
    return {r["요건"]: r for r in result["요건별 판정"]}


def verdicts(result):
    return {k: v["판정"] for k, v in findings(result).items()}


def test_every_event_day_matches_official_calendar_title_and_archived_text():
    assert build() == tp._archive()
    calendars = {law: sorted({r[0] for r in rows})
                 for law, rows in load("tp_adjustment_followup_editions.json").items()}
    received = {}
    for r in load("tp_adjustment_followup_law_articles.json"):
        received.setdefault(r["법령"] + " " + r["조"], {})[r["판 시행일"]] = r
    sorted_days = {k: sorted(v) for k, v in received.items()}
    start, end = date(2016, 1, 1), date(2027, 12, 31)
    assert (end - start).days + 1 == 4383
    for offset in range((end - start).days + 1):
        day = (start + timedelta(days=offset)).isoformat()
        compact = day.replace("-", "")
        law = ("9조", "10조") if day < "2021-01-01" else ("12조", "13조")
        decree = (("15조", "15조의2", "16조", "17조") if day < "2021-02-17"
                  else ("21조", "22조", "23조", "24조", "25조"))
        articles = {tp.ACT + n for n in law} | {tp.DECREE + n for n in decree}
        result = tp.guide(day)
        sources = result["판정 근거(행위시점)"]
        assert {r["근거"] for r in sources} == articles
        assert all(r["기준 날짜"] == day for r in sources)
        for row in sources + result["요건별 판정"]:
            article = re.match(r".*? 제\d+조(?:의\d+)?", row["근거"]).group()
            statute, number = article.rsplit(" ", 1)
            calendar = calendars[statute]
            edition = calendar[bisect_right(calendar, compact) - 1]
            records = received[article]
            if edition in records:
                reference = records[edition]
                assert row["확인 방법"] == "기준일 시행본 원문 확인"
            else:
                ordered = sorted_days[article]
                split = bisect_right(ordered, edition)
                assert 0 < split < len(ordered)
                reference = records[ordered[split - 1]]
                after = records[ordered[split]]
                assert re.sub(r"[\s\u2500-\u257f]", "", reference["본문"]) == re.sub(r"[\s\u2500-\u257f]", "", after["본문"])
                assert row["확인 방법"].startswith("이분 탐색")
            assert row["적용 시행본"].replace("-", "") == edition
            assert "대조 범위" not in row
            assert row["같은 문언 판"].replace("-", "") == reference["판 시행일"]
            assert row["원문 위치"] == reference["원문 위치"]
            assert reference["본문"].splitlines()[0] == f"{number}({row['제목']})"
            assert row["원문 발췌"] and all(q and q in reference["본문"] for q in row["원문 발췌"])
        assert set(verdicts(result).values()) == {"확인 필요"}


def test_reform_uses_separate_calendars_and_reserves_findings():
    facts = dict(related_party_confirmed=True, income_transferred=True, basis="결정·경정", exclusion="폐업",
                 counterparty="주주", counterparty_relation="내국법인의 주주", returned_in_time=True,
                 map_started=True, map_started_in_time=True, correlative_conditions_met=True)
    for day, law, decree, pending in [
        ("2020-12-31", "2020-06-09", "2020-08-12", False), ("2021-01-01", "2021-01-01", "2020-08-12", True),
        ("2021-02-16", "2021-01-01", "2020-08-12", True), ("2021-02-17", "2021-01-01", "2021-02-17", False),
    ]:
        result = tp.guide(day, **facts)
        assert {r["적용 시행본"] for r in result["판정 근거(행위시점)"]} == {law, decree}
        assert (tp.TRANSITION in result["주의·한계"]) == pending
        assert set(verdicts(result).values()) == ({"확인 필요"} if pending else {"충족"})
        if pending:
            assert "계산 다음 단계" not in result
            assert "법 제9조" in str(findings(result)[RESERVE]["원문 발췌"])


def test_amendment_changes_the_available_exclusion_and_its_effect():
    election = "신고 때 바로 처분 선택"
    for day, expected in (("2023-02-27", "확인 필요"), ("2023-02-28", "충족")):
        result = tp.guide(day, basis="신고", exclusion=election)
        row = findings(result)[EXCLUSION]
        assert row["판정"] == expected
        assert (election in row["확인할 사실"]) == (day == "2023-02-28")
        assert ("조정하기를 원하는 경우" in str(row["원문 발췌"])) == (day == "2023-02-28")
        assert ("계산 다음 단계" in result) == (expected == "충족")
        if expected == "확인 필요":
            assert "exclusion" in result["채울 인자"]
    for reason, basis, item in [("처분 요청서 제출", "신고", 1), ("폐업", "결정·경정", 2),
                                ("부과제척기간 4개월 내 만료", "결정·경정", 3), (election, "신고", 4)]:
        result = tp.guide("2025-12-31", basis=basis, exclusion=reason)
        row = findings(result)[EXCLUSION]
        assert row["판정"] == "충족" and row["근거"].endswith(f"제25조제1항제{item}호")
        step = result["계산 다음 단계"]
        assert step["도구"] == tp.CALC and step["인자"] == result["계산 MCP 입력"]
        assert step["인자"]["exclusion"] == reason and "임시유보 없이 바로 처분" in step["용도"]
        assert ("15일 통지 기한" in step["용도"]) == (basis == "결정·경정")
        assert ("90일 확인서 기한" in step["용도"]) == (basis == "결정·경정")
        assert ("배당이면 지급시기" in step["용도"]) == (basis == "결정·경정")
        assert step["채울 인자"] == result["채울 인자"]
        assert not {"map_start_date", "map_notice_date"}.intersection(step["채울 인자"])
        assert ("assessment_period_end" in step["채울 인자"]) == (reason == "부과제척기간 4개월 내 만료")
        assert ("transfer_notice_date" in step["채울 인자"]) == (basis == "결정·경정")
        assert ("처분 요청서 제출·폐업은 처음부터 임시유보를 하지 않는 경우(시행령 제25조제1항)만 계산 MCP가 다룬다. "
                "임시유보 뒤에 생긴 경우(제2항)는 계산 밖이다.") in result["주의·한계"]
    assert verdicts(tp.guide("2025-01-01", basis="신고", exclusion="부과제척기간 4개월 내 만료"))[EXCLUSION] == "미충족"
    assert verdicts(tp.guide("2025-01-01", exclusion=election))[EXCLUSION] == "확인 필요"


def test_return_confirmation_and_correlative_application_amendments():
    facts = dict(basis="결정·경정", map_started=True, map_started_in_time=True)
    old, new = (findings(tp.guide(d, **facts)) for d in ("2020-02-10", "2020-02-11"))
    assert MAP not in old and new[MAP]["판정"] == "충족"
    assert "수정신고한 날" in old[RETURN]["원문 발췌"][0]
    assert "상호합의절차가 개시된 경우" in new[RETURN]["원문 발췌"][0]
    for d, term in (("2019-02-11", "2개월"), ("2019-02-12", "3개월")):
        assert term in findings(tp.guide(d))[CORRELATIVE]["원문 발췌"][0]


def test_filing_reserve_follows_the_subject_in_the_archived_decree():
    old = findings(tp.guide("2020-02-10", basis="신고"))
    assert FILING_RESERVE not in old and old[RESERVE]["판정"] == "미충족"
    assert "과세당국은" in old[RESERVE]["원문 발췌"][0]
    for day, article, verdict in (("2020-02-11", "15조", "충족"), ("2021-02-16", "15조", "확인 필요"),
                                  ("2021-02-17", "24조", "충족")):
        rows = findings(tp.guide(day, basis="신고"))
        assert RESERVE not in rows
        assert rows[FILING_RESERVE]["판정"] == verdict
        assert rows[FILING_RESERVE]["근거"] == tp.DECREE + article + "제1항"
        assert "내국법인" in rows[FILING_RESERVE]["원문 발췌"][0]


def test_independent_verdicts_and_ambiguous_facts():
    result = tp.guide("2027-12-31", basis="결정·경정", related_party_confirmed=False, returned_in_time=True,
                      counterparty="주주", counterparty_relation="관계 확인 중", exclusion="", map_started=True)
    assert verdicts(result) == {TARGET: "미충족", RESERVE: "충족", EXCLUSION: "확인 필요", RETURN: "충족",
                                RELATION: "확인 필요", MAP: "확인 필요", CORRELATIVE: "확인 필요"}
    assert "계산 다음 단계" not in result
    assert sum("이자율" in r.get("안내", "") for r in result["판정 근거(행위시점)"]) == 1
    assert all("이자율" not in k for k in findings(result))
    for facts in (dict(related_party_confirmed=True), dict(income_transferred=True)):
        assert verdicts(tp.guide("2025-01-01", **facts))[TARGET] == "확인 필요"
    for relation in (None, "", "  ", "모름"):
        assert verdicts(tp.guide("2025-01-01", counterparty="주주", counterparty_relation=relation))[RELATION] == "확인 필요"
    assert verdicts(tp.guide("2025-01-01", basis="결정·경정", map_started=False))[MAP] == "미충족"
    separate = verdicts(tp.guide("2025-01-01", map_started=False, correlative_conditions_met=True))
    assert separate[MAP] == "미충족" and separate[CORRELATIVE] == "충족"
    assert verdicts(tp.guide("2025-01-01", counterparty="주주", counterparty_relation="미확인",
                            relation_confirmed=True))[RELATION] == "확인 필요"
    assert verdicts(tp.guide("2025-01-01", correlative_notice_date="2025-02-01"))[CORRELATIVE] == "확인 필요"


@pytest.mark.parametrize("party,fact,word", [
    ("출자한 법인", "내국법인이 출자한 법인", "출자의 증가"), ("주주", "내국법인의 주주", "귀속되는 배당"),
    ("그 밖", "출자한 법인과 주주 모두에 해당하지 않음", "귀속되는 배당")])
def test_disposition_uses_item_in_the_historical_order(party, fact, word):
    for day in ("2016-01-01", "2026-01-02"):
        row = findings(tp.guide(day, counterparty=party, counterparty_relation=fact))[RELATION]
        assert row["판정"] == "충족" and word in row["원문 발췌"][0]
    r = tp.guide("2026-01-02", counterparty="그 밖", counterparty_relation="내국법인의 주주")
    assert verdicts(r)[RELATION] == "미충족" and "계산 다음 단계" not in r
    assert "counterparty" in r["채울 인자"]


def test_uncertain_edition_does_not_resolve_dependent_finding(monkeypatch):
    archive = build()
    data = archive["조문"][tp.DECREE + "25조"]
    data["시행본"] = [data["시행본"][0], data["시행본"][-1]]
    data["시행본"][0]["다음 판과 같은 문언"] = False
    monkeypatch.setattr(tp, "_archive", lambda: archive)
    result = tp.guide("2024-01-01", basis="결정·경정", exclusion="폐업")
    row = findings(result)[EXCLUSION]
    assert row["적용 시행본"] is None and row["판정"] == "확인 필요"
    assert all(day in row["대조 범위"] for day in ("2021-02-17", "2026-02-27", "2024-01-01"))
    assert verdicts(result)[RESERVE] == "충족" and "계산 다음 단계" not in result
    assert not any("배제 사유가 확인" in note for note in result["주의·한계"])


def test_calc_inputs_and_enums_match_contract_exactly():
    schema = load("calc_tool_inputs.json")["tools"]["tp_adjustment_followup"]
    day = "2027-12-31"
    args = dict(adjustment=20, basis="결정·경정", counterparty="출자한 법인", start_date=day, exclusion="",
                returned=7, interest_rate=0.031, fiscal_year_end="2026-12-31", assessment_period_end="2028-02-01",
                map_start_date="2027-12-31", map_notice_date="2028-02-02", correlative_notice_date="2028-02-03",
                return_date="2028-01-01", transfer_notice_date="2028-01-02")
    assert set(args) == set(schema["properties"])
    for key, kind in (("basis", tp.Basis), ("counterparty", tp.Counterparty), ("exclusion", tp.Exclusion)):
        assert list(tp.get_args(kind)) == schema["properties"][key]["enum"]
    result = tp.guide(**args)
    exclusion_dates = {"assessment_period_end", "transfer_notice_date"}
    reserve_args = {k: v for k, v in args.items() if k not in exclusion_dates}
    assert result["계산 MCP 입력"] == result["계산 다음 단계"]["인자"] == reserve_args
    assert result["채울 인자"] == []
    empty = tp.guide(day)
    assert set(empty["채울 인자"]) == set(args) - {"start_date"} - exclusion_dates
    for exclusion, basis, expected_dates in (
        ("", "결정·경정", {"map_start_date", "map_notice_date"}),
        ("", "신고", set()),
        ("부과제척기간 4개월 내 만료", "결정·경정", exclusion_dates),
        ("폐업", "결정·경정", {"transfer_notice_date"}),
        ("처분 요청서 제출", "신고", set()),
    ):
        supplied = dict(args, exclusion=exclusion, basis=basis)
        branch_dates = exclusion_dates | {"map_start_date", "map_notice_date"}
        expected = {k: v for k, v in supplied.items() if k not in branch_dates - expected_dates}
        populated = tp.guide(**supplied)
        assert populated["계산 MCP 입력"] == populated["계산 다음 단계"]["인자"] == expected
        assert populated["채울 인자"] == []
        missing = tp.guide(**{k: v for k, v in supplied.items() if k not in branch_dates})
        assert set(missing["채울 인자"]) == set(missing["계산 다음 단계"]["채울 인자"]) == expected_dates
    tools = result["다음에 부를 도구"]
    assert "assessment_limitation" in str(tools)
    for law_name in ("국제조세조정에 관한 법률", "국제조세조정에 관한 법률 시행령"):
        assert any(tool.startswith(f"law_article(law_name='{law_name}', article='제2조', as_of='20271231')") for tool in tools)
    assert "transfer_pricing_guide" not in str(tools)
    for day in ("2016-01-01", "2020-12-31"):
        old = tp.guide(day)
        assert "계산 다음 단계" not in old and "계산 지원 기간 밖" in str(old["주의·한계"])


def test_calc_handoff_combinations_respect_input_rules():
    election = "신고 때 바로 처분 선택"
    limitation = "부과제척기간 4개월 내 만료"
    periods = [
        ("2021-01-01", "2021-05-01"), ("2021-02-16", "2021-06-16"), ("2021-02-17", "2021-06-17"),
        ("2023-02-27", "2023-06-27"), ("2023-02-28", "2023-06-28"), ("2025-01-01", "2025-05-01"),
        ("2027-12-31", "2028-04-30"),
    ]
    map_start, map_notice = "map_start_date", "map_notice_date"
    transfer, assessment = "transfer_notice_date", "assessment_period_end"
    date_fields = [(), (map_start,), (map_notice,), (map_start, map_notice), (transfer,), (assessment,),
                   (map_start, map_notice, transfer, assessment)]
    for (day, period_end), basis, party, exclusion, in_time, amounts, fields in product(
        periods, (None, "신고", "결정·경정"), (None, "주주", "출자한 법인", "그 밖"),
        (None, "", "폐업", "처분 요청서 제출", limitation, election), (None, False, True),
        ({}, {"adjustment": 100}, {"adjustment": 100, "returned": 10}, {"adjustment": 100, "returned": 100}),
        date_fields,
    ):
        dates = {key: period_end if key == assessment else day for key in fields}
        result = tp.guide(day, basis=basis, counterparty=party, exclusion=exclusion,
                          returned_in_time=in_time, **amounts, **dates)
        args, fill = result["계산 MCP 입력"], result["채울 인자"]
        if "계산 다음 단계" in result:
            assert result["계산 다음 단계"]["인자"] == args
            assert result["계산 다음 단계"]["채울 인자"] == fill

        # 계산 호출 전에 빈 필수 인자는 선택한 경로와 맞는 값으로 채운다.
        reason = args.get("exclusion", "")
        route = args.get("basis", "신고" if reason == election else "결정·경정")
        assert args.keys().isdisjoint(fill)
        assert args.get("adjustment", 100) > 0
        assert 0 <= args.get("returned", 0) <= args.get("adjustment", 100)
        assert args.get("counterparty", "주주") in ("주주", "출자한 법인", "그 밖")
        assert route in ("신고", "결정·경정")
        assert reason in ("", "폐업", "처분 요청서 제출", limitation, election)
        assert "2021-01-01" <= args["start_date"] <= "2027-12-31"
        assert reason != election or (route == "신고" and day >= "2023-02-28")
        assert reason != limitation or route == "결정·경정"
        assert (assessment in args or assessment in fill) == (reason == limitation)
        if assessment in args:
            assert day <= args[assessment] <= period_end
        if transfer in args:
            assert reason and route == "결정·경정" and args[transfer] >= day
        if exclusion == election:
            assert transfer not in args and transfer not in fill
        if map_notice in args:
            assert map_start in args and args[map_notice] >= day and route == "결정·경정"
        if map_start in args:
            assert route == "결정·경정" and not reason
            assert day <= args[map_start] <= args.get(map_notice, "2027-12-31")

        invalid_election = exclusion == election and (basis == "결정·경정" or day < "2023-02-28")
        map_path = basis != "신고" and (not exclusion or invalid_election)
        notice_only = map_path and map_notice in fields and map_start not in fields
        start_only = map_path and map_start in fields and map_notice not in fields
        notes = result["주의·한계"]
        assert any("개시일(map_start_date)을 확인한 뒤" in note for note in notes) == notice_only
        assert (MAP_START_NOTE in notes) == start_only
        if notice_only:
            assert map_notice not in args and map_start in fill
        if start_only:
            assert args[map_start] == day and map_notice in fill


@pytest.mark.parametrize("day,start,notice,accepted", [
    ("2025-01-01", "2024-12-31", None, False),
    ("2025-01-01", "2024-12-31", "2024-12-31", False),
    ("2025-01-01", "2025-01-01", "2024-12-31", False),
    ("2025-01-01", "2025-01-16", "2025-01-15", False),
    ("2025-01-01", "2025-01-15", "2025-01-15", True),
    ("2025-01-01", "2025-04-01", None, True),
    ("2025-01-01", "2025-04-02", None, True),
    ("2025-01-01", "2025-04-02", "2025-04-03", True),
    ("2027-12-31", "2027-12-31", None, True),
    ("2027-12-31", "2028-01-01", None, False),
    ("2027-12-31", "2028-01-01", "2028-01-02", True),
])
def test_map_handoff_date_order(day, start, notice, accepted):
    result = tp.guide(day, basis="결정·경정", exclusion="", map_start_date=start, map_notice_date=notice)
    args, fill = result["계산 MCP 입력"], result["채울 인자"]
    assert result["계산 다음 단계"]["인자"] == args
    assert result["계산 다음 단계"]["채울 인자"] == fill
    for key, value in (("map_start_date", start), ("map_notice_date", notice)):
        if accepted and value is not None:
            assert args[key] == value and key not in fill
        else:
            assert key not in args and key in fill
    assert (MAP_START_NOTE in result["주의·한계"]) == (accepted and notice is None)
    assert any("계산 인자에서 뺐다" in note for note in result["주의·한계"]) == (not accepted)


@pytest.mark.parametrize("args,kind", [
    ({"start_date": "2025-02-29"}, "입력"), ({"start_date": "2015-12-31"}, "범위 밖"),
    ({"start_date": "2028-01-01"}, "범위 밖"), ({"return_date": "20250201"}, "입력"),
    ({"adjustment": 0}, "입력"), ({"returned": -1}, "입력"), ({"counterparty": "기타"}, "입력")])
def test_invalid_inputs(args, kind):
    assert tp.guide(**{"start_date": "2025-01-01", **args})["오류 종류"] == kind


def test_no_case_conclusions_outside_statutory_excerpts():
    def prose(obj):
        if isinstance(obj, dict):
            return " ".join(prose(v) for k, v in obj.items() if k != "원문 발췌")
        if isinstance(obj, list):
            return " ".join(prose(v) for v in obj)
        return str(obj)

    for facts in ({}, dict(basis="결정·경정", exclusion="폐업"), dict(counterparty="주주", related_party_confirmed=False)):
        assert not re.search(r"(?:과세|배당|처분|조정)(?:됩니다|합니다|된다|한다)|납세의무가 (?:있|없)다",
                             prose(tp.guide("2026-12-31", **facts)))


def test_english_response_keeps_calc_enums_and_verbatim_sources():
    args = dict(start_date="2026-01-02", basis="결정·경정", counterparty="주주", counterparty_relation="내국법인의 주주")
    ko = tp.guide(**args)
    result = asyncio.run(mcp.call_tool(NAME, {**args, "lang": "en"}))
    en = json.loads(result.content[0].text)
    assert en["calculation_inputs"] == en["next_calculation"]["arguments"] == ko["계산 MCP 입력"]
    assert {r["verdict"] for r in en["requirement_findings"]} == {"met", "needs confirmation"}
    for row, original in zip(en["transfer_pricing_basis_at_event"], ko["판정 근거(행위시점)"], strict=True):
        assert row["source_excerpt"] == original["원문 발췌"]
        assert row["edition_with_matching_excerpt"] == original["같은 문언 판"]


@pytest.mark.parametrize("name,digest", [
    ("majority_shareholder_acquisition_guide", "fd28723f54ff3e89dee8e2b2658b85947d2840767da3d833c169e3014d8b19ea"),
    ("local_business_tax_guide", "5da9dce6d60b80beb7c24719869d326fba199d8237587b7e5dad874ac3f8414d"),
    ("transfer_pricing_guide", "ad0b792aef6e2f44343eac93d74cd29b6027053515915e57e8784d1b202f82df"),
    ("transfer_pricing_far", "d62cea702181df58c0773d824199e71d6357b4f8e4e566a148c0d260b151d593"),
    ("transfer_pricing_cases", "22cd13ab33d3f1ab1be8ad6ed1caa708345f37042feec9486122cf5786011f7d"),
    ("transfer_pricing_report", "6b0ac72550c5fc0c27218a3f6b2f261bf65a41626d74a8e4a5db035e304b0845"),
    ("tp_comparability_review", "8bee9156a2fef4e99916a2f151a5889f9829ef531dd0bdb776c55d9e08f38f91"),
    ("oecd_tp_guidelines", "54ee78cec1a7df056a502e18a8fa088904354a3c2340bd080cd1226910d1fdc8")])
def test_existing_tool_response_bytes(name, digest, monkeypatch):
    # 기준 가지의 같은 오프라인 입력으로 기록한 한국어·영어 MCP 본문.
    for key in ("LAW_OC", "UPSTAGE_API_KEY", "KOREAN_TAX_MCP_SOLAR_BASE_URL"):
        monkeypatch.delenv(key, raising=False)
    samples = load("tool_io_samples.json")[name]
    if name == "local_business_tax_guide":
        samples.extend([
            dict(kind="법인지방소득세 안분", fiscal_start="2025-01-01", sites_confirmed=True,
                 sites=[dict(name="본점", employees=2, floor_area=40)]),
            dict(kind="종업원분", pay_month="2025-01", employees=40, avg_monthly_payroll=180_000_000,
                 employee_types=["육아휴직 기간 급여"]),
        ])
    hashed = hashlib.sha256()
    for case in samples if isinstance(samples, list) else [samples]:
        for lang in ("ko", "en"):
            result = asyncio.run(mcp.call_tool(name, {**case, "lang": lang}))
            hashed.update(result.content[0].text.encode())
    assert hashed.hexdigest() == digest


def test_full_and_partial_return_handoff():
    facts = dict(adjustment=100, returned_in_time=True)
    full = tp.guide("2024-01-01", returned=100, **facts)
    assert "계산 다음 단계" not in full and "전액" in str(full["주의·한계"])
    assert "반환이자와 확인서 기한은 계산 MCP tp_adjustment_followup으로 셀 수 있다." in full["주의·한계"]
    partial = tp.guide("2024-01-01", returned=90, **facts)
    assert partial["계산 다음 단계"]["인자"]["returned"] == 90
