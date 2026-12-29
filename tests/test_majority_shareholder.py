"""취득일의 요건·원문·계산 계약을 보관한 판과 대조한다."""
import asyncio
import json
import re
from collections import defaultdict
from datetime import date, timedelta
from pathlib import Path

import pytest

from korean_tax_mcp import majority_shareholder as law
from korean_tax_mcp.server import mcp
from scripts.pack_majority_shareholder import comparison_key, pack_article

FIX = Path(__file__).parent / "fixtures"
ORIGINALS = json.loads((FIX / "majority_shareholder_law_articles.json").read_text())
CALC = json.loads((FIX / "calc_tool_inputs.json").read_text())["tools"]["deemed_acquisition_majority_shareholder"]
FACTS = {"listed": False, "exercises_rights": True, "ratio_after": 0.7, "related_parties": [],
         "at_incorporation": False, "prior_majority": False, "status_before": "그 밖의 주주·유한책임사원"}
MODERN = "2026-12-03"


def requirement(day, name, **facts):
    return next(row for row in law.guide(day, **facts)["요건별 판정"] if row["요건"] == name)


def test_tax_base_location_and_amendment():
    def base_at(day, article):
        result = law.guide(day)
        assert all(r["요건"] != "과세표준 규정 위치" for r in result["요건별 판정"])
        row, = [r for r in result["판정 근거(행위시점)"] if article_name(r) == article]
        assert "판정" not in row
        return row

    old, new = base_at("2022-12-31", law.OLD_BASE), base_at("2023-01-01", law.BASE)
    assert old["근거"].startswith("지방세법 제10조제4항") and old["적용 시행본"] == "2022-01-13"
    assert old["원문 발췌"][0].startswith("④ 제7조제5항 본문")
    assert new["근거"] == "지방세법 제10조의6제4항" and new["적용 시행본"] == "2023-01-01"
    before, after = [base_at(d, law.BASE) for d in ("2025-12-31", "2026-01-01")]
    assert (before["적용 시행본"], after["적용 시행본"]) == ("2025-10-01", "2026-01-01")
    assert before["원문 발췌"] == after["원문 발췌"] == new["원문 발췌"]
    raw = {r["판 시행일"]: r["본문"] for r in ORIGINALS["조문"] if r["조"] == "제10조의6"}
    assert raw["20251001"].split("②")[1].split("③")[0] != raw["20260101"].split("②")[1].split("③")[0]
    assert raw["20251001"].split("④")[1] == raw["20260101"].split("④")[1]


def test_delegated_scope_from_march_2023():
    old, new = [law.guide(d) for d in ("2023-03-13", "2023-03-14")]
    for result, edition in ((old, "2023-01-01"), (new, "2023-03-14")):
        row = next(r for r in result["요건별 판정"] if r["요건"] == "설립 시 취득 제외")
        assert row["적용 시행본"] == edition
        text, = row["원문 발췌"]
        assert "제46조제2호에 따른 과점주주" in text
        assert ("중 대통령령으로 정하는 과점주주" in text) == (result is new)
        scope, = [r for r in result["판정 근거(행위시점)"] if r["근거"].startswith(law.SCOPE)]
        assert (scope.get("조문 상태") == "조문 없음") == (result is old)
        assert any(r["근거"].startswith(law.SCOPE) for r in result["요건별 판정"]) == (result is new)


def test_old_article_numbers_and_supplementary_decree():
    old, new = [requirement(d, "과점주주 비율과 실질적 권리 행사") for d in ("2017-03-27", "2017-03-28")]
    assert old["근거"].startswith(law.OLD_DEFINITION + "제2호") and "현 제46조제2호" in old["근거"]
    assert old["적용 시행본"] == "2016-11-30" and "대조 범위" not in old
    assert old["원문 발췌"] == new["원문 발췌"] and new["적용 시행본"] == "2017-03-28"
    assert "제46조" in new["근거"] and "100분의 50을 초과" in new["원문 발췌"][-1]
    relations = requirement("2017-03-27", "특수관계인 범위")
    assert relations["근거"].startswith(law.OLD_RELATIONS) and "현 제2조" in relations["근거"]
    assert relations["적용 시행본"] == "2017-01-20" and "6촌 이내의 혈족" in relations["원문 발췌"][0]
    market = next(r for r in law.guide("2016-01-01")["판정 근거(행위시점)"] if r["근거"].startswith(law.MARKET))
    assert "유가증권시장" in market["원문 발췌"][0] and "제2조의2" in market["원문 발췌"][0]
    assert market["적용 시행본"] == "2016-01-01"


def test_historic_relations_and_share_wording():
    for day, text in (("2024-03-25", "6촌 이내의 혈족"), ("2024-03-26", "4촌 이내의 혈족")):
        assert text in requirement(day, "특수관계인 범위")["원문 발췌"][0]
    for day, text in (("2017-12-31", "해당하지 아니하게 되었다가"), ("2018-01-01", "해당되지 아니하는 주주 또는 유한책임사원")):
        assert text in requirement(day, "취득으로 보는 지분의 구분")["원문 발췌"][2]


def test_old_definition_edition_changes_with_identical_wording():
    name = "과점주주 비율과 실질적 권리 행사"
    before, after = [requirement(d, name, **FACTS) for d in ("2016-11-29", "2016-11-30")]
    assert (before["적용 시행본"], after["적용 시행본"]) == ("2016-01-01", "2016-11-30")
    assert before["원문 위치"] != after["원문 위치"] and before["원문 발췌"] == after["원문 발췌"]
    assert before["판정"] == after["판정"] == "충족"
    assert requirement("2016-11-30", name, ratio_after=0.5)["판정"] == "미충족"


def test_share_decree_march_boundary():
    name = "취득으로 보는 지분의 구분"
    for day, edition, reference in (("2023-03-13", "2023-02-28", "제46조제2호"),
                                    ("2023-03-14", "2023-03-14", "제10조의2")):
        row = requirement(day, name, **FACTS)
        assert row["적용 시행본"] == row["같은 문언 판"] == edition
        assert reference + "에 따른 과점주주" in row["원문 발췌"][0]
        assert row["판정"] == "충족" and law.guide(day, **FACTS)["계산 MCP 입력"]["case"] == "최초"
    for day in ("2021-06-01", "2026-12-02"):
        row = requirement(day, name, **FACTS)
        assert row["확인 방법"] == law.MATCH_METHOD and "대조 범위" not in row
    assert requirement(MODERN, name)["적용 시행본"] == MODERN


def test_unverified_share_decree_is_not_backfilled(monkeypatch):
    # 경계를 확정한 중간 원문을 빼면 서로 다른 두 판 사이를 다시 대조 범위로 둔다.
    archive = dict(law._archive())
    articles = dict(archive["조문"])
    original = [r for r in ORIGINALS["조문"] if r["법령"] + " " + r["조"] == law.SHARES
                and not "20210427" < r["판 시행일"] < "20261203"]
    articles[law.SHARES] = pack_article(original)
    monkeypatch.setattr(law, "_archive", lambda: {**archive, "조문": articles})
    for day in ("2021-06-01", "2023-03-14", "2026-12-02"):
        row = requirement(day, "취득으로 보는 지분의 구분", **FACTS)
        assert row["적용 시행본"] is None and row["대조 시행본"] == "2021-04-27"
        assert all(s in row["대조 범위"] for s in ("2021-05-31", "2023.3.14", "2026-12-03"))
        assert row["판정"] == "확인 필요" and "case" not in law.guide(day, **FACTS)["계산 MCP 입력"]


@pytest.mark.parametrize("facts,requirement_name,verdict", [
    ({"listed": True}, "상장법인 제외", "미충족"), ({"listed": False}, "상장법인 제외", "충족"),
    ({}, "상장법인 제외", "확인 필요"), ({"ratio_after": 0.5}, "과점주주 비율과 실질적 권리 행사", "미충족"),
    ({"ratio_after": 0.49}, "과점주주 비율과 실질적 권리 행사", "미충족"),
    ({"ratio_after": 0.51}, "과점주주 비율과 실질적 권리 행사", "확인 필요"),
    ({"exercises_rights": False}, "과점주주 비율과 실질적 권리 행사", "미충족"),
    ({"ratio_after": 0.51, "exercises_rights": True}, "과점주주 비율과 실질적 권리 행사", "충족"),
    ({"related_parties": []}, "특수관계인 범위", "확인 필요"),
    ({"related_parties": []}, "시행령 제10조의2의 과점주주 범위", "충족"),
    ({"related_parties": ["친족관계", "경제적 연관관계"]}, "시행령 제10조의2의 과점주주 범위", "확인 필요"),
    ({"related_parties": ["경제적 연관관계(생계 관계만)"]}, "시행령 제10조의2의 과점주주 범위", "미충족"),
    ({"related_parties": ["경제적 연관관계(주주·유한책임사원인 임원·사용인)"]}, "시행령 제10조의2의 과점주주 범위", "충족"),
    ({"at_incorporation": True}, "설립 시 취득 제외", "미충족"),
])
def test_qualified_facts(facts, requirement_name, verdict):
    assert requirement(MODERN, requirement_name, **facts)["판정"] == verdict


@pytest.mark.parametrize("day", ["2017-03-27", "2024-03-25", "2024-03-26"])
@pytest.mark.parametrize("relations,verdict", [
    (None, "확인 필요"), ([], "확인 필요"), (["친족관계"], "확인 필요"),
    (["경제적 연관관계"], "확인 필요"), (["경영지배관계"], "확인 필요"),
    (["경제적 연관관계(생계 관계만)"], "확인 필요"),
    (["경제적 연관관계(주주·유한책임사원인 임원·사용인)"], "충족"),
    (["경제적 연관관계(주주·유한책임사원인 임원·사용인)", "친족관계"], "확인 필요"),
])
def test_relations_match_each_person_to_acquisition_date_wording(day, relations, verdict):
    row = requirement(day, "특수관계인 범위", related_parties=relations)
    assert row["판정"] == verdict
    if verdict == "충족":
        assert any("1. 임원과 그 밖의 사용인" in quote for quote in row["원문 발췌"])


@pytest.mark.parametrize("day,prior,paragraph", [
    ("2024-05-01", False, "제1항"), ("2018-01-01", True, "제3항"), ("2024-05-01", True, "제3항"),
])
def test_acquirer_without_prior_shares_needs_interpretation(day, prior, paragraph):
    facts = {"status_before": "주주·유한책임사원 아님", "prior_majority": prior, "ratio_after": 0.7}
    if prior:
        facts["ratio_at_prior_entry"] = 0.6
    row = requirement(day, "취득으로 보는 지분의 구분", **facts)
    assert row["판정"] == "확인 필요"
    assert "주주 또는 유한책임사원" in row["원문 발췌"][0]
    assert all(text in row["확인할 사실"] for text in ("제11조" + paragraph, "제7조제5항", "취득 전 주주 지위를 명시하지 않는다"))
    assert "case" not in law.guide(day, **{**FACTS, **facts})["계산 MCP 입력"]


def test_reentry_before_2018_can_compare_shares_without_prior_membership():
    row = requirement("2017-12-31", "취득으로 보는 지분의 구분", status_before="주주·유한책임사원 아님",
                      prior_majority=True, ratio_after=0.7, ratio_at_prior_entry=0.6)
    assert row["판정"] == "충족" and row["원문 발췌"][0].startswith("③")


@pytest.mark.parametrize("facts,other_row", [
    ({"listed": True, "prior_majority": True, "status_before": "과점주주", "ratio_before_max": 0.6}, "상장법인 제외"),
    ({"ratio_after": 0.5}, "과점주주 비율과 실질적 권리 행사"),
    ({"related_parties": ["경제적 연관관계(생계 관계만)"], "prior_majority": True, "ratio_at_prior_entry": 0.6},
     "시행령 제10조의2의 과점주주 범위"),
])
def test_article_11_is_independent_of_other_requirements(facts, other_row):
    result = law.guide(MODERN, **{**FACTS, **facts})
    rows = {r["요건"]: r["판정"] for r in result["요건별 판정"]}
    assert rows[other_row] == "미충족"
    assert rows["취득으로 보는 지분의 구분"] == "충족"
    assert "case" not in result["계산 MCP 입력"]
    unknown = requirement(MODERN, "취득으로 보는 지분의 구분", **facts)
    assert unknown["판정"] == "확인 필요"


@pytest.mark.parametrize("facts,reasons", [
    ({"listed": True}, ["상장"]), ({"ratio_after": 0.5}, ["50% 이하"]),
    ({"listed": True, "ratio_after": 0.49}, ["상장", "50% 이하"]),
])
def test_no_calculation_for_listed_or_insufficient_ratio(facts, reasons):
    result = law.guide(MODERN, **facts)
    assert "계산 다음 단계" not in result
    assert any(all(reason in line for reason in reasons) for line in result["주의·한계"])


def test_reentry_missing_maximum_explains_which_ratio_to_fill():
    facts = {"prior_majority": True, "status_before": "그 밖의 주주·유한책임사원", "ratio_at_prior_entry": 0.6}
    result = law.guide("2024-05-01", **facts)
    assert "ratio_before_max" not in result["계산 MCP 입력"]
    assert result["채울 인자"] == result["계산 다음 단계"]["채울 인자"]
    assert "ratio_before_max — 종전에 과점주주가 된 당시 비율(ratio_at_prior_entry 값 0.6)" in result["채울 인자"]


def test_calculation_contract_and_unknown_facts():
    known = []
    for additions in ({}, {"status_before": "과점주주", "prior_majority": True, "ratio_before_max": 0.6},
                      {"prior_majority": True, "ratio_at_prior_entry": 0.6, "ratio_before_max": 0.6}):
        data = law.guide(MODERN, **{**FACTS, **additions})
        step = data["계산 다음 단계"]
        assert step["인자"] == data["계산 MCP 입력"] and step["채울 인자"] == data["채울 인자"]
        assert set(step["인자"]) | set(step["채울 인자"]) == CALC["properties"].keys()
        assert "property_total" in step["채울 인자"] and set(CALC["required"]) <= set(step["인자"]) | set(step["채울 인자"])
        known.append(step["인자"]["case"])
    assert known == CALC["properties"]["case"]["enum"]
    blank = law.guide(MODERN)
    assert blank["계산 MCP 입력"] == {"acquired_on": MODERN}
    assert set(blank["채울 인자"]) == set(CALC["properties"]) - {"acquired_on"}
    for also_unknown in ({"prior_majority": True, "status_before": None, "ratio_before_max": 0.6},
                         {"prior_majority": True, "ratio_before_max": 0.6}):
        assert "case" not in law.guide(MODERN, **{**FACTS, **also_unknown})["계산 MCP 입력"]


def test_date_window_and_validation():
    assert "계산 다음 단계" not in law.guide("2023-03-13") and "2023-03-14" in str(law.guide("2023-03-13")["주의·한계"])
    for day in ("2023-03-14", "2027-12-31"):
        assert "계산 다음 단계" in law.guide(day)
    for day in ("2015-12-31", "2028-01-01"):
        assert law.guide(day)["오류 종류"] == "범위 밖" and "2027-12-31" in law.guide(day)["error"]
    for day in ("2023-02-29", "20230314", "2023-W12-1"):
        assert law.guide(day)["오류 종류"] == "입력"
    for key in ("ratio_after", "ratio_before_max", "ratio_at_prior_entry"):
        assert law.guide(MODERN, **{key: 1.01})["오류 종류"] == "입력"


def _iso(compact):
    return f"{compact[:4]}-{compact[4:6]}-{compact[6:]}"


def _comparison_text(record):
    if not record["항"]:
        return comparison_key(record["본문"])
    parts = re.split(r"(?=^[①-⑳])", record["본문"], flags=re.MULTILINE)
    paragraph, = [part for part in parts if part.startswith(record["항"])]
    return comparison_key(paragraph)


def test_comparison_ignores_only_spacing_and_box_drawing():
    decorated = "① 가\t" + "".join(chr(c) for c in range(0x2500, 0x2580)) + "\n나"
    plain = "① 가나"
    assert comparison_key(decorated) == comparison_key(plain)
    assert comparison_key("① 가·나") != comparison_key(plain)
    assert comparison_key("② 가나") != comparison_key(plain)
    records = [{"조": "제24조", "항": "", "판 시행일": day, "기준일": day,
                "원문 위치": day, "본문": "제24조\n" + wording}
               for day, wording in (("20160101", decorated), ("20170120", plain))]
    packed = pack_article(records)
    first, second = packed["시행본"]
    assert first["다음 판과 같은 문언"]
    assert packed["문언"][first["문언"]] == [decorated]
    assert packed["문언"][second["문언"]] == [plain]


def test_packaged_comparisons_use_the_received_paragraph_or_whole_article():
    for name, data in law._archive()["조문"].items():
        raw = {_iso(r["판 시행일"]): r for r in ORIGINALS["조문"] if r["법령"] + " " + r["조"] == name}
        if name in (law.DEFINITION, law.RELATIONS):
            raw = {start: r for start, r in raw.items() if start >= law.RENUMBERED}
        records = data["시행본"]
        assert [r["시행일"] for r in records] == sorted(raw)
        for a, b in zip(records, records[1:]):
            assert a["다음 판과 같은 문언"] == (_comparison_text(raw[a["시행일"]]) == _comparison_text(raw[b["시행일"]]))


def _check_evidence(row, records, calendar, day):
    compact = day.replace("-", "")
    covered = [r for r in records if r["판 시행일"] <= compact <= r["기준일"]]
    assert len(covered) <= 1
    if covered:
        candidates = covered
        method = "취득일 시행본 원문 확인"
    else:
        before = max((r for r in records if r["기준일"] < compact), key=lambda r: r["기준일"])
        after = next((r for r in records if r["판 시행일"] > compact), None)
        if after and _comparison_text(before) == _comparison_text(after):
            candidates = [before, after]
            method = "이분 탐색: 앞뒤 받은 판의 문언이 같아 사이 판도 같다고 봄"
        else:
            if after:
                assert any(_iso(before["판 시행일"]) < d < _iso(after["판 시행일"]) for d in calendar)
                for endpoint in (before, after):
                    assert _iso(endpoint["판 시행일"]) in row["대조 범위"]
                    assert _iso(endpoint["기준일"]) in row["대조 범위"]
            else:
                assert row["근거"].startswith(law.MARKET) and day < law.RENUMBERED
            assert row["적용 시행본"] is None and day in row["대조 범위"]
            assert row["대조 시행본"] == _iso(before["판 시행일"])
            candidates = [before]
            method = None

    source, = [r for r in candidates if r["원문 위치"] == row["원문 위치"]]
    if method:
        assert "대조 범위" not in row and row["확인 방법"] == method
        assert row["적용 시행본"] == max(d for d in calendar if d <= day)
        assert row["같은 문언 판"] == _iso(source["판 시행일"])
    if source["본문"].startswith("조문 없음"):
        assert row["조문 상태"] == "조문 없음" and row["원문 발췌"] == []
    else:
        assert row["원문 발췌"] and all(q and q in source["본문"] for q in row["원문 발췌"])


def article_name(row):
    return re.match(r"^.+? 제[0-9]+조(?:의[0-9]+)?", row["근거"]).group()


def test_each_day_has_one_edition_and_verbatim_excerpts():
    editions = json.loads((FIX / "editions.json").read_text())
    calendars = {name: sorted({_iso(r[0]) for r in rows}) for name, rows in editions.items()}
    originals = defaultdict(list)
    for record in sorted(ORIGINALS["조문"], key=lambda r: r["판 시행일"]):
        originals[record["법령"] + " " + record["조"]].append(record)

    assert ORIGINALS["설명"] in law.guide(MODERN)["주의·한계"]
    start = date(2016, 1, 1)
    for delta in range((date(2027, 12, 31) - start).days + 1):
        day = (start + timedelta(days=delta)).isoformat()
        result = law.guide(day)
        expected = {law.ACQUISITION, law.SHARES, law.SCOPE, law.BASE}
        if day < "2023-01-01":
            expected.add(law.OLD_BASE)
        if day < law.RENUMBERED:
            expected.update((law.OLD_DEFINITION, law.OLD_RELATIONS, law.MARKET))
        else:
            expected.update((law.DEFINITION, law.RELATIONS))
        evidence = result["판정 근거(행위시점)"]
        assert len(evidence) == len(expected)
        assert {article_name(row) for row in evidence} == expected
        for row in evidence + result["요건별 판정"]:
            article = article_name(row)
            assert row["적용 시행본"] is not None and "대조 범위" not in row
            records = originals[article]
            _check_evidence(row, records, calendars[records[0]["법령"]], day)
        assert set(r["판정"] for r in result["요건별 판정"]) <= {"충족", "미충족", "확인 필요"}


def _prose(value):
    if isinstance(value, str):
        yield value
    elif isinstance(value, list):
        for item in value:
            yield from _prose(item)
    elif isinstance(value, dict):
        for key, item in value.items():
            if key != "원문 발췌":
                yield from _prose(item)


CASE_VERDICT = re.compile(
    r"(?:과세|부과)(?:가?\s*(?:된|안|되[지며]|한|합|됩|하지))|(?:취득세|세액)(?:를|가)?\s*부과"
    r"|해당(?:한다|합니다|된다|됩니다|하지\s*않|되지\s*않)"
    r"|(?:내|납부해|납부하여)야\s*(?:한다|합니다)"
    r"|납세\s*의무(?:가|는)?\s*(?:있|없)"
)


def test_verdict_filter_catches_conclusions_and_excludes_quotations():
    for sentence in ("과세된다", "부과된다", "해당한다", "내야 한다", "납세의무가 있다"):
        assert CASE_VERDICT.search(sentence)
        sample = {"요건별 판정": [{"원문 발췌": [sentence], "확인할 사실": "취득일 확인"}]}
        assert list(_prose(sample)) == ["취득일 확인"]


@pytest.mark.parametrize("day", ["2016-01-01", "2017-03-28", "2023-03-14", MODERN])
def test_no_case_verdict_outside_quotations(day):
    for facts in ({}, FACTS, {**FACTS, "listed": True}, {**FACTS, "status_before": "주주·유한책임사원 아님"},
                  {**FACTS, "prior_majority": True, "ratio_at_prior_entry": 0.6}):
        assert not any(CASE_VERDICT.search(s) for s in _prose(law.guide(day, **facts)))


def test_english_call_preserves_case_and_archived_quotations():
    response = asyncio.run(mcp.call_tool("majority_shareholder_acquisition_guide", {**FACTS, "acquired_on": MODERN, "lang": "en"}))
    english = json.loads(response.content[0].text)
    assert english["calculation_inputs"]["case"] == english["next_calculation"]["arguments"]["case"] == "최초"
    korean = law.guide(MODERN, **FACTS)
    for en, ko in zip(english["acquisition_basis_at_event"], korean["판정 근거(행위시점)"]):
        assert en["source_excerpt"] == ko["원문 발췌"]
        assert en["edition_with_matching_excerpt"] == ko["같은 문언 판"]
        assert "verification_method" in en


def test_increase_and_reentry_use_distinct_prior_ratios():
    inputs = {**FACTS, "prior_majority": True, "ratio_before_max": 0.8, "ratio_at_prior_entry": 0.6}
    name = "취득으로 보는 지분의 구분"
    increase = requirement(MODERN, name, **{**inputs, "status_before": "과점주주"})
    again = requirement(MODERN, name, **inputs)
    assert increase["판정"] == "미충족" and increase["원문 발췌"][0].startswith("②")
    assert again["판정"] == "충족" and again["원문 발췌"][0].startswith("③")
    equal = requirement(MODERN, name, **{**inputs, "ratio_after": 0.6})
    assert equal["판정"] == "미충족"
    handoff = law.guide(MODERN, **inputs)
    assert "계산 다음 단계" not in handoff and handoff["계산 MCP 입력"]["case"] == "다시 과점주주"
    assert any("이전 최고비율이 다르다" in item for item in handoff["주의·한계"])


@pytest.mark.parametrize("facts,reason", [
    ({"exercises_rights": False}, "과점주주 비율과 실질적 권리 행사 요건 미충족"),
    ({"at_incorporation": True}, "설립 시 취득 제외 해당"),
    ({"related_parties": ["경제적 연관관계(생계 관계만)"]}, "시행령 제10조의2의 과점주주 범위 미충족"),
])
def test_each_failed_condition_withholds_calculation(facts, reason):
    result = law.guide(MODERN, **{**FACTS, **facts})
    assert "계산 다음 단계" not in result
    assert f"계산 인계 보류 사유 — {reason}." in result["주의·한계"]


def test_all_three_reasons_are_separate_and_empty_relations_explained():
    result = law.guide(MODERN, exercises_rights=False, at_incorporation=True, related_parties=["경제적 연관관계(생계 관계만)"])
    assert [s for s in result["주의·한계"] if s.startswith("계산 인계 보류 사유")] == [
        "계산 인계 보류 사유 — 과점주주 비율과 실질적 권리 행사 요건 미충족.",
        "계산 인계 보류 사유 — 설립 시 취득 제외 해당.",
        "계산 인계 보류 사유 — 시행령 제10조의2의 과점주주 범위 미충족.",
    ]
    for relations in (None, [], ["친족관계"]):
        row = requirement(MODERN, "특수관계인 범위", related_parties=relations)
        assert ("합산할 특수관계인 없음으로 입력됨 — 본인 지분만으로 비율 판단" in row["확인할 사실"].splitlines()) == (relations == [])
