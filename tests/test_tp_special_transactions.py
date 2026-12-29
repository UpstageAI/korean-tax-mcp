"""거래 유형별 조·항·호, 기준일 시행본, 인용문과 세 값 판정을 독립적으로 대조한다."""
import asyncio
import hashlib
import json
import re
from bisect import bisect_right
from datetime import date, timedelta
from pathlib import Path

import pytest
from mcp.server.mcpserver.exceptions import ToolError

from korean_tax_mcp import tp_special_transactions as tp
from korean_tax_mcp.server import mcp
from scripts.pack_tp_special_transactions import build

FIX = Path(__file__).parent / "fixtures"
ACT = "국제조세조정에 관한 법률 제"
DECREE = "국제조세조정에 관한 법률 시행령 제"
KINDS = ("정상원가분담", "제3자 개입 거래", "상계거래")
NAME = "tp_special_transactions_guide"


def load(name):
    return json.loads((FIX / name).read_text(encoding="utf-8"))


def findings(result):
    return {r["인자"]: r for r in result["요건별 판정"]}


def test_all_event_dates_match_archived_articles_and_independent_calendars():
    assert build() == tp._archive()
    calendars = {law: sorted({r[0] for r in rows})
                 for law, rows in load("tp_special_transactions_editions.json").items()}
    originals = {}
    for r in load("tp_special_transactions_law_articles.json"):
        originals.setdefault(r["법령"] + " " + r["조"], {})[r["판 시행일"]] = r
    start, end = date(2016, 1, 1), date(2027, 12, 31)
    assert (end - start).days + 1 == 4383
    for offset in range((end - start).days + 1):
        day = (start + timedelta(days=offset)).isoformat()
        compact = day.replace("-", "")
        law = ("6조의2", "7조", "8조") if day < "2021-01-01" else ("9조", "10조", "11조")
        decree = (["14조의2", "14조의3", "14조의4", "14조의5", "14조의6"] if day < "2021-02-17"
                  else ["17조", "18조", "19조", "20조"])
        for kind, number in zip(KINDS, law):
            result = tp.guide(kind, day)
            sources = result["판정 근거(행위시점)"]
            expected = [ACT + number] + ([DECREE + n for n in decree] if kind == "정상원가분담" else [])
            assert [s["근거"] for s in sources] == expected
            rows = result["요건별 판정"]
            assert rows and all(r["판정"] == "확인 필요" for r in rows)
            assert len(set(result["채울 인자"])) == len(rows)
            for row in sources + rows:
                article = re.match(r".*? 제\d+조(?:의\d+)?", row["근거"]).group()
                assert article in expected
                statute, provision = article.rsplit(" ", 1)
                calendar = calendars[statute]
                effective = calendar[bisect_right(calendar, compact) - 1]
                records = originals[article]
                if effective in records:
                    ref = records[effective]
                    assert row["확인 방법"] == "기준일 시행본 원문 확인"
                else:
                    editions = sorted(records)
                    pos = bisect_right(editions, effective)
                    assert 0 < pos < len(editions)
                    ref, after = records[editions[pos - 1]], records[editions[pos]]
                    assert ref["본문"] == after["본문"]
                    assert row["확인 방법"].startswith("이분 탐색")
                assert row["기준 날짜"] == day
                assert row["적용 시행본"].replace("-", "") == effective
                assert row["같은 문언 판"].replace("-", "") == ref["판 시행일"]
                assert row["원문 위치"] == ref["원문 위치"]
                header = f"{provision}({row['제목']})"
                assert ref["본문"].startswith(header)
                body = ref["본문"][len(header):].lstrip()
                paragraph = re.search(r"제(\d+)항", row["근거"])
                if paragraph:
                    marker = chr(ord("①") + int(paragraph[1]) - 1)
                    body, = (p for p in re.split(r"\n(?=[①-⑳])", body) if p.startswith(marker))
                item = re.search(r"제(\d+)호", row["근거"])
                if item:
                    body, = (line for line in body.splitlines() if line.startswith(item[1] + ". "))
                assert row["원문 발췌"] and all(q and q in body for q in row["원문 발췌"])


@pytest.mark.parametrize("day,law,decree,pending", [
    ("2020-12-31", "2020-06-09", "2020-08-12", False), ("2021-01-01", "2021-01-01", "2020-08-12", True),
    ("2021-02-16", "2021-01-01", "2020-08-12", True), ("2021-02-17", "2021-01-01", "2021-02-17", False)])
def test_transition_with_all_facts_known(day, law, decree, pending):
    for kind in KINDS:
        facts = dict.fromkeys(tp.guide(kind, day)["채울 인자"], True)
        result = tp.guide(kind, day, **facts)
        hold = kind == "정상원가분담" and pending
        assert {r["판정"] for r in result["요건별 판정"]} == ({"확인 필요"} if hold else {"충족"})
        assert (tp.TRANSITION in result["주의·한계"]) == hold
        for row in result["판정 근거(행위시점)"]:
            assert row["적용 시행본"] == (decree if "시행령" in row["근거"] else law)
        if hold:
            assert "법 제6조의2" in findings(result)["benefit_ratio_changed"]["원문 발췌"][0]


@pytest.mark.parametrize("kind,boundary,article,before_len,after_len,added,removed", [
    ("상계거래", "2025-01-01", ACT + "11조", 392, 408, "제156조의9까지", "제156조의7까지"),
    ("정상원가분담", "2022-01-01", ACT + "9조", 715, 831, "천재지변", None),
    ("정상원가분담", "2019-02-12", DECREE + "14조의2", 637, 446, "제6조의3제1항", "특허권")])
def test_changed_text_starts_on_its_effective_date(kind, boundary, article, before_len, after_len, added, removed):
    before = (date.fromisoformat(boundary) - timedelta(days=1)).isoformat()
    for day, size in [(before, before_len), (boundary, after_len)]:
        result = tp.guide(kind, day, force_majeure=True)
        source, = (s for s in result["판정 근거(행위시점)"] if s["근거"] == article)
        body = "\n".join(source["원문 발췌"])
        assert len(f"{article.split()[-1]}({source['제목']})\n{body}") == size
        assert (added in body) == (day == boundary)
        if removed:
            assert (removed in body) == (day == before)
        if article == ACT + "9조":
            assert ("force_majeure" in findings(result)) == (day == boundary)
            if day == boundary:
                assert findings(result)["force_majeure"]["판정"] == "충족"


@pytest.mark.parametrize("kind", KINDS)
def test_independent_three_way_findings_and_only_applicable_missing_facts(kind):
    day = "2025-01-01"
    empty = tp.guide(kind, day)
    keys = list(findings(empty))
    assert keys == empty["채울 인자"]
    for key in keys:
        for value, state in ((None, "확인 필요"), (True, "충족"), (False, "미충족")):
            result = tp.guide(kind, day, **{key: value})
            assert {k: r["판정"] for k, r in findings(result).items()} == {
                k: state if k == key else "확인 필요" for k in keys}
            assert result["채울 인자"] == [k for k in keys if k != key or value is None]
            assert set(result) == {"기준일", "요건별 판정", "판정 근거(행위시점)", "채울 인자", "주의·한계", "다음에 부를 도구"}
        for bad in (0, 1, "", "미확인", "false", {}):
            assert tp.guide(kind, day, **{key: bad})["오류 종류"] == "입력"


@pytest.mark.parametrize("kind,day,expected", [("", "2025-01-01", "입력"), ("상계거래", "20230229", "입력"),
    ("상계거래", "2025-02-29", "입력"), ("상계거래", "2015-12-31", "범위 밖"), ("상계거래", "2028-01-01", "범위 밖")])
def test_input_date_and_scope(kind, day, expected):
    assert tp.guide(kind, day)["오류 종류"] == expected


def test_mcp_rejects_boolean_coercion():
    for bad in (1, 0, "true", "false", ""):
        with pytest.raises(ToolError, match="prior_contract"):
            asyncio.run(mcp.call_tool(NAME, {"kind": KINDS[1], "base_date": "2026-01-01", "prior_contract": bad}))


@pytest.mark.parametrize("kind", KINDS)
def test_english_verdicts_quotes_and_next_tools(kind):
    day = "2025-01-01"
    keys = tp.guide(kind, day)["채울 인자"]
    args = {"kind": kind, "base_date": day, keys[0]: True, keys[1]: False}
    ko = tp.guide(**args)
    response = asyncio.run(mcp.call_tool(NAME, {**args, "lang": "en"}))
    en = json.loads(response.content[0].text)
    assert en["arguments_to_fill"] == ko["채울 인자"]
    assert {r["verdict"] for r in en["requirement_findings"]} == {"met", "not met", "needs confirmation"}
    for english, korean in zip(en["transfer_pricing_basis_at_event"] + en["requirement_findings"],
                               ko["판정 근거(행위시점)"] + ko["요건별 판정"], strict=True):
        assert english["source_excerpt"] == korean["원문 발췌"]
        assert english["applied_edition"] == korean["적용 시행본"]
    assert all(not re.search("[가-힣]", r["requirements"]) for r in en["requirement_findings"])
    assert {"transfer_pricing_guide", "tp_comparability_review"} <= {s.split()[0] for s in en["next_tools"]}


def test_unverified_edition_leaves_only_affected_findings_open(monkeypatch):
    archive = build()
    data = archive["조문"][DECREE + "18조"]
    data["시행본"] = [data["시행본"][0], data["시행본"][-1]]
    data["시행본"][0]["다음 판과 같은 문언"] = False
    monkeypatch.setattr(tp, "_archive", lambda: archive)
    result = tp.guide(KINDS[0], "2024-01-01", benefit_ratio_changed=True, statement_filed=True)
    row = findings(result)["benefit_ratio_changed"]
    assert row["판정"] == "확인 필요" and row["적용 시행본"] is None
    assert row["대조 범위"] in result["주의·한계"]
    assert findings(result)["statement_filed"]["판정"] == "충족"


def test_no_case_conclusions_outside_quotes():
    def prose(obj):
        if isinstance(obj, dict):
            return " ".join(prose(v) for k, v in obj.items() if k != "원문 발췌")
        if isinstance(obj, list):
            return " ".join(prose(v) for v in obj)
        return str(obj)

    for kind in KINDS:
        for value in (None, True, False):
            keys = tp.guide(kind, "2026-01-01")["채울 인자"]
            result = tp.guide(kind, "2026-01-01", **dict.fromkeys(keys, value))
            assert not re.search(r"(?:과세|인정|상계|경정|조정|적용)(?:됩니다|합니다|된다|한다)|납세의무가 (?:있|없)다", prose(result))


def test_followup_response_bytes_from_parent_revision(monkeypatch):
    name = "tp_adjustment_followup_guide"
    for key in ("LAW_OC", "UPSTAGE_API_KEY", "KOREAN_TAX_MCP_SOLAR_BASE_URL"):
        monkeypatch.delenv(key, raising=False)
    digest = hashlib.sha256()
    for args in load("tool_io_samples.json")[name]:
        for lang in ("ko", "en"):
            response = asyncio.run(mcp.call_tool(name, {**args, "lang": lang}))
            digest.update(response.content[0].text.encode())
    assert digest.hexdigest() == "93ee129ba6d4bcebcec8112b4d7357584b7b9088e293a90b9f98fd61b6b9de13"
