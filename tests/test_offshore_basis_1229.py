"""행위일·보유 연도별로 조문, 항·호, 시행일과 부칙 발췌를 보관 원문과 대조한다."""
import asyncio
import hashlib
import json
import re
from datetime import date, timedelta
from pathlib import Path

import pytest

from korean_tax_mcp import i18n, offshore_basis, offshore_case
from korean_tax_mcp.server import mcp

FIXTURES = Path(__file__).parent / "fixtures" / "offshore_basis"
ORIGINALS = json.loads((FIXTURES / "originals_1229.json").read_text(encoding="utf-8"))
ARTICLES = ORIGINALS["조문"] + [
    {**record, "본문": ORIGINALS["연도별 본문"][record["본문 참조"]]} for record in ORIGINALS["연도별 판"]
]
FIRST, LAST = date(2016, 1, 1), date(2027, 12, 31)
FIELD = "판정 근거(행위시점)"
INPUTS = set("fraud fraud_tax offshore offshore_kind traded_on accrued_on due_date tax filing "
             "unreported_account_amount account_filing_due".split())


def rows(year, **dates):
    return offshore_case.guide(year, "개인", **dates)[FIELD]


def article(rows, name):
    return [r for r in rows if r["그 판의 조문 위치"].startswith(name)]


@pytest.mark.parametrize("day,edition,term", [
    ("2018-01-01", "2018-01-01", "국제거래"),
    ("2018-12-31", "2018-04-01", "국제거래"),
    ("2019-01-01", "2019-01-01", "역외거래{"),
])
def test_accrual_selects_limitation(day, edition, term):
    row, = article(rows(2021, accrued_on=day), "국세기본법 제26조의2")
    assert day in row["기준 날짜"] and row["적용 시행본"] == edition
    assert term in row["원문 발췌"][0]
    assert {"accrued_on", "offshore", "offshore_kind"} <= row["계산 MCP 입력"].keys()
    assert "제16097호" in str(row["적용 부칙"]) and "종전의 규정" in str(row["적용 부칙"])
    if day == "2018-12-31":
        assert "대조 범위" not in row and row["같은 문언 판"] == "2018-01-01"
        january = next(r for r in ARTICLES if r["조"] == "제26조의2" and r["적용 시행일"] == "20180101")
        april = next(r for r in ARTICLES if r["조"] == "제26조의2" and r["적용 시행일"] == "20180401")
        # 원문에 조 제목이 앞 또는 뒤에 붙어 있다.
        title = "제26조의2(국세 부과의 제척기간)"
        assert january["본문"].splitlines()[0] == april["본문"].splitlines()[-1] == title
        assert january["본문"].splitlines()[1:] == april["본문"].splitlines()[:-1]
        assert all(text in january["본문"] for text in row["원문 발췌"])


@pytest.mark.parametrize("day,edition,term", [
    ("2018-12-31", "2018-04-01", "국제거래"),
    ("2019-12-31", "2019-01-01", "국제거래"), ("2020-01-01", "2020-01-01", "역외거래"),
])
def test_trade_date_selects_both_penalties(day, edition, term):
    for name in ("제47조의2", "제47조의3"):
        row, = article(rows(2018, accrued_on="2019-01-01", traded_on=day), "국세기본법 " + name)
        assert day in row["기준 날짜"] and row["적용 시행본"] == edition
        assert term in row["원문 발췌"][0] and "100분의 60" in row["원문 발췌"][0]
        assert {"fraud", "offshore", "offshore_kind", "traded_on"} <= row["계산 MCP 입력"].keys()
        assert "제16841호" in str(row["적용 부칙"])
        if day < "2020":
            assert "제12848호" in str(row["적용 부칙"])


@pytest.mark.parametrize("year", [2019, 2020])
def test_missing_dates_explain_assumption_and_both_trade_periods(year):
    result = rows(year)
    assert f"{year}-12-31" in result[0]["기준 날짜"] and "과세기간의 끝 날로 가정" in result[0]["기준 날짜"]
    for name in ("제47조의2", "제47조의3"):
        old, new = article(result, "국세기본법 " + name)
        assert "2019-12-31까지" in old["기준 날짜"] and "국제거래" in old["원문 발췌"][0]
        assert "2020-01-01부터" in new["기준 날짜"] and "역외거래" in new["원문 발췌"][0]


@pytest.mark.parametrize("day,decree,ref,crime", [
    ("2016-12-31", "2016-09-01", "제1항제1호", "2016-03-02"),
    ("2018-12-31", "2018-06-26", "제1항제1호", "2016-03-02"),
    ("2020-02-10", "2020-01-01", "제1항제1호", "2019-01-01"),
    ("2020-02-11", "2020-02-11", "제2항제2호", "2019-01-01"),
    ("2021-01-01", "2020-10-05", "제2항제2호", "2021-01-01"),
])
def test_fraud_referral_and_seven_acts(day, decree, ref, crime):
    result = rows(2018, accrued_on=day)
    link, = article(result, "국세기본법 시행령 제12조의2제1항")
    acts, = article(result, "조세범 처벌법 제3조제6항")
    assert link["적용 시행본"] == decree and acts["적용 시행본"] == crime
    assert "대조 시행본" not in link and "대조 시행본" not in acts
    assert "법 제26조의2" + ref in link["원문 발췌"][0]
    assert "「조세범 처벌법」 제3조제6항" in link["원문 발췌"][0]
    assert "적극적 행위" in acts["원문 발췌"][0] and "\n7. " in acts["원문 발췌"][0]
    assert "fraud" in acts["계산 MCP 입력"]


@pytest.mark.parametrize("year,law,decree,threshold", [
    (2017, "제34조제1항", "제49조제1항", "10억원"), (2018, "제34조제1항", "제49조제1항", "5억원"),
    (2020, "제34조제1항", "제49조제1항", "5억원"), (2021, "제53조제1항", "제92조제3항", "5억원"),
])
def test_account_uses_holding_year(year, law, decree, threshold):
    result = rows(year, accrued_on="2025-12-31", traded_on="2016-07-01")
    duty, amount = article(result, "국제조세조정에 관한 법률")
    assert duty["그 판의 조문 위치"].endswith(law) and amount["그 판의 조문 위치"].endswith(decree)
    assert f"보유 연도 {year}년" in amount["기준 날짜"] and threshold in amount["원문 발췌"][0]
    assert "다음 연도 6월 1일부터 30일까지" in duty["원문 발췌"][0]
    assert set(duty["계산 MCP 입력"]) == {"unreported_account_amount", "account_filing_due"}
    if year == 2018:
        assert duty["적용 시행본"] == "2018-07-01"
        assert "제28643호" in str(amount["적용 부칙"]) and "시행일이 속하는 연도" in str(amount["적용 부칙"])


def _matches_location(body, article_number, row):
    # 법령 원문은 항·호를 줄 앞의 ①, 1., 가.로 표시한다. 해당 발췌가 시작하는 줄에서 위치를 복원한다.
    positions = []
    for excerpt in row["원문 발췌"]:
        if not excerpt or excerpt not in body:
            return False
        offset = body.index(excerpt)
        preceding = body[:offset] + excerpt.splitlines()[0]
        paragraphs = re.findall(r"^([①②③④⑤⑥])", preceding, re.M)
        para = "제" + str("①②③④⑤⑥".index(paragraphs[-1]) + 1) + "항"
        last = preceding.splitlines()[-1]
        item = re.match(r"(\d+)(?:의(\d+))?\.", last)
        if item:
            para += "제" + item.group(1) + "호"
            if item.group(2):
                para += "의" + item.group(2)
        elif last.startswith(("가.", "나.")):
            number = re.findall(r"^(\d+)\.", preceding, re.M)[-1]
            para += "제" + number + "호" + last[0] + "목"
        if "\n7. " in excerpt:
            para += "제1호~제7호"
        positions.append(para)
    # 축약된 위치 표기의 같은 항·호 접두사를 보충한다.
    location = row["그 판의 조문 위치"].split(article_number, 1)[1].split("·")
    full = []
    for part in location:
        if re.match(r"제\d+호", part):
            part = full[-1].split("항")[0] + "항" + part
        elif part.endswith("목") and not part.startswith("제"):
            part = full[-1].split("호")[0] + "호" + part
        full.append(part)
    return positions == full


def test_each_excerpt_is_from_named_edition_and_provision():
    # 연도 말 외에 시행일과 조회일도 모두 거쳐 연중 바뀐 시행본과 미보관 구간을 검사한다.
    dates = {f"{year}-12-31" for year in range(2016, 2028)}
    for source in ARTICLES:
        for key in ("기준일", "적용 시행일"):
            raw = source[key]
            if raw >= "20160101":
                dates.add(f"{raw[:4]}-{raw[4:6]}-{raw[6:]}")
    addenda = {r["부칙"]: r["전문"] for law in ORIGINALS["부칙"] for r in law["부칙"]}
    for day in sorted(dates):
        result = rows(int(day[:4]), accrued_on=day, traded_on=day)
        for value in _outside_excerpts(result):
            assert not any(term in value for term in ("해당한다", "부정행위다", "역외거래다", "판정:"))
        for row in result + [r["국제거래 정의"] for r in result if "국제거래 정의" in r]:
            law, position = row["그 판의 조문 위치"].rsplit(" ", 1)
            number = re.match(r"제\d+조(?:의\d+)?", position).group()
            edition = row["적용 시행본"] or row["대조 시행본"]
            originals = [r["본문"] for r in ARTICLES if (r["법령"], r["조"], r["적용 시행일"]) ==
                         (law, number, edition.replace("-", ""))]
            assert law == row["근거"] and row["원문 발췌"] and row["계산 MCP 입력"].keys() <= INPUTS
            assert any(_matches_location(body, number, row) for body in originals), row
            assert ("대조 범위" in row) == (row["적용 시행본"] is None)
            for provision in row["적용 부칙"]:
                assert all(text in addenda[provision["부칙"]] for text in provision["원문 발췌"])
                effective = next(line for line in addenda[provision["부칙"]] if line.startswith("제1조(시행일)"))
                assert effective in provision["원문 발췌"]


def _outside_excerpts(obj):
    if isinstance(obj, dict):
        for key, value in obj.items():
            if key != "원문 발췌":
                yield key
                yield from _outside_excerpts(value)
    elif isinstance(obj, list):
        for value in obj:
            yield from _outside_excerpts(value)
    elif isinstance(obj, str):
        yield obj


def test_no_case_verdict_outside_quotations():
    verdict = re.compile(r"이다\s*\.|해당\s*(?:한다|합니다|함|된다|됩니다|됨)|아니다|에\s*해당|판정|부정행위다|역외거래다")
    allowed = {
        "적용 시행본은 보관 원문이 기준 날짜를 덮을 때 표시한다. 비어 있으면 발췌한 판은 대조 범위에서 확인한다. "
        "기존 제척기간·가산세 안내의 조문 번호는 현행 기준이다.",
    }
    for year in range(2016, 2028):
        for dates in ({}, {"accrued_on": f"{year}-01-01", "traded_on": f"{year}-12-31"},
                      {"accrued_on": f"{year}-12-31", "traded_on": f"{year}-01-01"}):
            for value in _outside_excerpts(rows(year, holdings=["해외금융계좌"], **dates)):
                if verdict.search(value):
                    assert value in allowed, value


@pytest.mark.parametrize("year,inputs,expected", [
    (2016, {}, "경과"), (2017, {}, "경과"), (2018, {}, "경과"), (2019, {}, None),
    (2020, {}, "전환"), (2021, {"holdings": ["해외금융계좌"]}, "전환"),
    (2022, {"holdings": ["해외금융계좌"]}, "가상자산"), (2027, {"unreported": ["해외금융계좌"]}, "가상자산"),
    (2023, {"unreported_account_amount": 100}, "가상자산"), (2022, {"holdings": ["해외부동산"]}, None),
    (2022, {}, None),
])
def test_account_addenda_by_holding_period(year, inputs, expected):
    duty, amount = article(rows(year, **inputs), "국제조세조정에 관한 법률")
    full, = [r["전문"] for law in ORIGINALS["부칙"] for r in law["부칙"] if "제17651호" in r["부칙"]]
    def provision(number):
        return next(line for line in full if line.startswith(f"제{number}조("))
    cases = {
        "경과": [provision(1), full[full.index(provision(26)) + 1], provision(27)],
        "전환": [provision(1), provision(2)],
        "가상자산": [provision(1), provision(15)],
    }
    if expected:
        addendum, = duty["적용 부칙"]
        assert "제17651호" in addendum["부칙"]
        assert addendum["원문 발췌"] == cases[expected]
        if expected == "경과":
            assert "제26조제2항" in addendum["발췌 위치"]
        if expected == "가상자산":
            assert "가상자산 거래 계좌인 경우" in addendum["요건"]
    else:
        assert duty["적용 부칙"] == []
    assert ("제28643호" in str(amount["적용 부칙"])) == (2018 <= year <= 2020)
    if year < 2018:
        assert "10억원" in amount["안내"] and "2018년 보유분부터 5억원" in amount["안내"]


@pytest.mark.parametrize("accrued,traded", [
    ("2018-12-31", "2020-01-01"), ("2019-01-01", "2019-12-31"),
])
def test_offshore_kind_values_and_scope(accrued, traded):
    result = rows(2021, accrued_on=accrued, traded_on=traded)
    for number, limit, restricted in (("제26조의2", "15년", accrued < "2019-01-01"),
                                       ("제47조의2", "60%", traded < "2020-01-01"),
                                       ("제47조의3", "60%", traded < "2020-01-01")):
        row, = article(result, "국세기본법 " + number)
        kind = row["계산 MCP 입력"]["offshore_kind"]
        assert kind["값"] == ["국제거래", "국외자산·용역"]
        assert set(kind["요건"]) == set(kind["값"])
        localized = i18n.localize(row)["calculation_inputs"]["offshore_kind"]
        assert localized["value"] == kind["값"] and localized["requirements"] == kind["요건"]
        assert "비거주자·외국법인" in kind["요건"]["국제거래"]
        assets = kind["요건"]["국외자산·용역"]
        assert "양쪽이 거주자" in assets
        assert (limit + " 문언은 국제거래에 한정" in assets) == restricted
        if "국제거래 정의" in row:
            assert row["국제거래 정의"]["계산 MCP 입력"]["offshore_kind"] == kind


def test_cross_referenced_item_in_limitation_excerpt():
    for day in ("2016-07-01", "2018-12-31", "2019-01-01"):
        row, = article(rows(2019, accrued_on=day), "국세기본법 제26조의2")
        assert "제1호의2" in row["그 판의 조문 위치"]
        item, = [text for text in row["원문 발췌"] if text.startswith("1의2.")]
        assert "해당 가산세" in item and "\n다. " in item


@pytest.mark.parametrize("name", ["accrued_on", "traded_on"])
@pytest.mark.parametrize("invalid", ["20190231", "2020-02-30", "20200101", "2020-W01-1", ""])
def test_invalid_date_is_an_input_error(name, invalid):
    assert name in offshore_case.guide(2020, "개인", **{name: invalid})["error"]


@pytest.mark.parametrize("day", [FIRST - timedelta(days=1), LAST + timedelta(days=1)])
def test_dates_outside_archive_are_identified(day):
    year = FIRST.year if day < FIRST else LAST.year
    result = rows(year, accrued_on=str(day), traded_on=str(day))
    for name in ("국세기본법 시행령 제12조의2", "국세기본법 제47조의2"):
        row, = article(result, name)
        assert row["적용 시행본"] is None and row["대조 시행본"] and str(day) in row["대조 범위"]
    amount, = article(result, "국제조세조정에 관한 법률 시행령")
    assert amount["적용 시행본"] and f"{year}-12-31" in amount["기준 날짜"]


def _original_date(raw):
    return date(int(raw[:4]), int(raw[4:6]), int(raw[6:]))


def _editions_on(records, day):
    raw = day.strftime("%Y%m%d")
    return {str(_original_date(r["적용 시행일"])) for r in records if r["적용 시행일"] <= raw <= r["기준일"]}


@pytest.mark.parametrize("year", range(FIRST.year, LAST.year + 1))
@pytest.mark.parametrize("month,dom", [(1, 1), (6, 30), (12, 31)])
def test_evidence_on_representative_dates(year, month, dom):
    day = date(year, month, dom)
    result = offshore_basis.evidence(year, day, day)
    for row in result + [r["국제거래 정의"] for r in result if "국제거래 정의" in r]:
        law, position = row["그 판의 조문 위치"].rsplit(" ", 1)
        number = re.match(r"제\d+조(?:의\d+)?", position).group()
        records = [r for r in ARTICLES if (r["법령"], r["조"]) == (law, number)]
        event = date(year, 12, 31) if number in ("제34조", "제53조", "제49조", "제92조") else day
        assert _editions_on(records, event) == {row["적용 시행본"]}, (number, event)


@pytest.mark.parametrize("number", [
    "제26조의2", "제12조의2", "제3조", "제47조의2", "제47조의3", "제2조", "제34조", "제53조", "제49조", "제92조",
])
def test_applied_edition_at_every_archive_boundary(number):
    records = [r for r in ARTICLES if r["조"] == number]
    intervals = [(_original_date(r["적용 시행일"]), _original_date(r["기준일"])) for r in records]
    assert intervals
    first = {"제53조": date(2021, 1, 1), "제92조": date(2021, 2, 17)}.get(number, FIRST)
    last = {"제34조": date(2020, 12, 31), "제49조": date(2021, 2, 16)}.get(number, LAST)
    for record, (start, end) in zip(records, intervals):
        row = offshore_basis._row(number, end, str(end), "", {})
        assert row["근거"] == record["법령"]
        assert (row["적용 시행본"] or row["대조 시행본"]) == str(start)
        assert _matches_location(record["본문"], number, row), (number, start)
    # 존속 기간 안에 공백이나 서로 다른 판의 겹침이 하루라도 있으면 실패한다.
    for offset in range((last - first).days + 1):
        day = first + timedelta(days=offset)
        row = offshore_basis._row(number, day, str(day), "", {})
        assert _editions_on(records, day) == {row["적용 시행본"]}, (number, day)
    for day in sorted({edge + timedelta(days=n) for interval in intervals for edge in interval for n in (-1, 0, 1)}):
        row = offshore_basis._row(number, day, str(day), "", {})
        covered = {str(start) for start, end in intervals if start <= day <= end}
        if covered:
            if first <= day <= last:
                assert covered == {row["적용 시행본"]}, (number, day)
            else:
                assert row["적용 시행본"] is None and row["대조 시행본"] in covered
                assert str(day) in row["대조 범위"]
            continue
        assert row["적용 시행본"] is None, (number, day)
        previous = max(((d, e) for e, d in intervals if d < day), default=None)
        # 같은 시행본을 여러 번 조회한 경우 그 판의 마지막 조회일까지 대조할 수 있다.
        following_start = min((start for start, end in intervals if day < start), default=None)
        following = max(((e, d) for e, d in intervals if e == following_start), default=None)
        coverage = row["대조 범위"]
        if previous:
            end, start = previous
            assert f"앞 원문(시행일 {start}, 조회 기준일 {end})" in coverage
            assert row["대조 시행본"] == str(start) and "앞 원문에서 가져왔다" in coverage
        else:
            assert "앞 원문 없음" in coverage and "뒤 원문에서 가져왔다" in coverage
            assert row["대조 시행본"] == str(following[0])
        if following:
            start, end = following
            assert f"뒤 원문(시행일 {start}, 조회 기준일 {end})" in coverage
        else:
            assert "뒤 원문 없음" in coverage


@pytest.mark.parametrize("accrued,traded", [
    ("2018-12-31", "2019-12-31"), ("2019-01-01", "2018-12-31"),
    ("2018-06-30", "2020-01-01"),
])
def test_definition_follows_each_event_date(accrued, traded):
    result = rows(2021, accrued_on=accrued, traded_on=traded)
    for number, day, cutoff in (("제26조의2", accrued, "2019-01-01"), ("제47조의2", traded, "2020-01-01"),
                                ("제47조의3", traded, "2020-01-01")):
        parent, = article(result, "국세기본법 " + number)
        assert "한계" not in parent
        if day >= cutoff:
            assert "국제거래 정의" not in parent
            continue
        definition = parent["국제거래 정의"]
        assert definition["기준 날짜"] == parent["기준 날짜"] and day in definition["기준 날짜"]
        assert definition["그 판의 조문 위치"] == "국제조세조정에 관한 법률 제2조제1항제1호"
        records = [r for r in ARTICLES if r["조"] == "제2조"]
        expected, = _editions_on(records, date.fromisoformat(day))
        original = next(r for r in records if r["적용 시행일"] == expected.replace("-", ""))
        assert definition["원문 발췌"] == [next(line for line in original["본문"].splitlines() if line.startswith("1."))]
        assert definition["적용 시행본"] == expected
        assert "대조 시행본" not in definition and "대조 범위" not in definition


def test_existing_successful_mcp_samples_match_release_bytes(monkeypatch):
    monkeypatch.setenv("KOREAN_TAX_MCP_TODAY", "20261227")
    monkeypatch.setenv("KOREAN_TAX_MCP_BLOCK_NET", "1")
    monkeypatch.delenv("UPSTAGE_API_KEY", raising=False)
    monkeypatch.delenv("KOREAN_TAX_MCP_SOLAR_BASE_URL", raising=False)
    samples = json.loads((FIXTURES / "outputs_1_3_3.json").read_text(encoding="utf-8"))
    for sample in samples:
        args = sample["args"]
        response = asyncio.run(mcp.call_tool("offshore_case_guide", args))
        body = json.loads(response.content[0].text)
        key = "offshore_basis_at_event" if args.get("lang") == "en" else FIELD
        assert list(body)[-1] == key
        assert isinstance(body.pop(key), list)
        original = json.dumps(body, ensure_ascii=False, separators=(",", ":")).encode()
        assert hashlib.sha256(original).hexdigest() == sample["sha256"], args


def test_unknown_argument_preserves_legacy_help_and_accepts_date_hints():
    from mcp.server.mcpserver.exceptions import ToolError

    legacy = ("offshore_case_guide: 모르는 인자 no_such_arg_x — 계산하지 않음. 쓸 수 있는 인자: "
              "actor, fraud, holdings, lang, no_return, status, structures, treaty_country, "
              "unreported, unreported_account_amount, year")
    with pytest.raises(ToolError) as exc:
        asyncio.run(mcp.call_tool("offshore_case_guide", {"no_such_arg_x": 1}))
    assert str(exc.value) == legacy
    with pytest.raises(ToolError) as exc:
        asyncio.run(mcp.call_tool("offshore_case_guide", {"traded_on": "2020-01-01", "accrued_onn": "2020-02-11"}))
    assert "accrued_onn → accrued_on" in str(exc.value) and "traded_on" in str(exc.value)
