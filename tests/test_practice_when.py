"""실제 도구와 기록 조회원으로 기준일, 문언, 인용, 시행본 주소를 함께 대조한다."""

import asyncio
import json

import pytest

from drf_fake import fixture
from korean_tax_mcp import net, server

BASE = "https://www.law.go.kr/lsInfoP.do?"
TRANSFER = "제2조(양도에 관한 적용례)\n  제10조제1항제1호의 개정규정은 이 법 시행 이후 양도하는 분부터 적용한다."
PAYMENT = "제3조(지급에 관한 경과조치) 이 법 시행 전에 지급한 분에 대하여는 제12조의 개정규정에도 불구하고 종전의 규정에 따른다."
OLD = "「예시소득세법」(2023. 12. 20. 법률 제101호로 개정된 것, 2024. 1. 1. 시행) "
NEW = "「예시소득세법」(2024. 12. 20. 법률 제102호로 개정된 것, 2025. 1. 1. 시행) "


@pytest.fixture
def archive(drf, law_today):
    law_today("20261227")
    record = fixture("practice_when_law_articles.json")
    for row in record["연혁"]:
        drf.editions.setdefault(row["법령명한글"], []).append(row)
    drf.documents.update(record["시행본"])
    return drf


def call(tool, **args):
    result = asyncio.run(server.mcp.call_tool(tool, args))
    return json.loads(result.content[0].text)


@pytest.mark.parametrize(
    "name,article,when,day,citation,link,excerpt",
    [
        (
            "예시소득세법",
            "제10조제1항제1호",
            {"tax": "양도소득세", "date": "20241231"},
            "20241231",
            OLD + "제10조제1항제1호",
            "efYd=20240101&lsiSeq=101",
            TRANSFER,
        ),
        (
            "예시소득세법",
            "제10조제1항제1호",
            {"tax": "양도소득세", "date": "20250101"},
            "20250101",
            NEW + "제10조제1항제1호",
            "efYd=20250101&lsiSeq=102",
            None,
        ),
        (
            "예시증여세법",
            "제32조",
            {"tax": "증여세", "date": "20240605"},
            "20240605",
            "「예시증여세법」(2023. 12. 21. 법률 제201호로 개정된 것, 2024. 1. 1. 시행) 제32조",
            "efYd=20240101&lsiSeq=201",
            None,
        ),
        (
            "예시소득세법",
            "제12조",
            {"tax": "원천징수", "date": "20241125"},
            "20241125",
            OLD + "제12조",
            "efYd=20240101&lsiSeq=101",
            PAYMENT,
        ),
        (
            "예시법인세법",
            "제40조",
            {"tax": "법인세", "date": "2025", "fiscal_year_end": "0331"},
            "20250331",
            "「예시법인세법」(2024. 3. 20. 법률 제301호로 개정된 것, 2024. 4. 1. 시행) 제40조",
            "efYd=20240401&lsiSeq=301",
            None,
        ),
        (
            "예시소득세법",
            "제39조",
            {"tax": "소득세", "date": "2025"},
            "20251231",
            NEW + "제39조",
            "efYd=20250101&lsiSeq=102",
            None,
        ),
    ],
)
def test_practice_cases(archive, name, article, when, day, citation, link, excerpt):
    out = call("law_article", law_name=name, article=article, when=when)
    assert out["기준일 결정"]["기준일"] == day and out["기준일 결정"]["근거"]
    assert out["인용"] == citation
    assert out["링크"] == out["원문 위치"] == BASE + link
    assert out["뒤 개정 적용례"] == (
        [{"부칙": "부칙 <제102호>", "공포일": "20241220", "원문": excerpt}] if excerpt else "없음"
    )
    if article.startswith("제10조"):
        assert ("종전 양도분" if day == "20241231" else "개정 후 양도분") in out["본문"]


@pytest.mark.parametrize(
    "tax,reason",
    [
        ("양도소득세", "양도일"),
        ("증여세", "증여일"),
        ("상속세", "상속개시일"),
        ("취득세", "취득일"),
        ("원천징수", "지급일"),
        ("소득세", "과세기간 종료일"),
        ("부가가치세", "과세기간 종료일"),
        ("법인세", "사업연도 종료일"),
    ],
)
def test_tax_date_reason(archive, tax, reason):
    got = server.law_article("예시소득세법", "제10조", when={"date": "20240630", "tax": tax})
    assert got["기준일 결정"] == {"기준일": "20240630", "근거": f"{tax}는 {reason} 기준"}


def test_explicit_kind_and_legacy_arguments(archive):
    when = {"date": "2024", "kind": "사업연도", "tax": "증여세", "fiscal_year_end": "0229"}
    kwargs = dict(law_name="예시소득세법", article="제10조", when=when)
    out = call("law_article", **kwargs, as_of=20240229, event_date="2024-02-29", paragraph="제1항 제1호")
    assert out["기준일 결정"] == {"기준일": "20240229", "근거": "2024년 사업연도 종료일(2월 29일) 기준"}
    assert out["인용"] == OLD + "제10조제1항제1호"
    out = call("article_addenda", **kwargs, event_date="2024.02.29")
    assert out["기준일 결정"]["기준일"] == out["사건 일자"] == "20240229"
    assert [p["원문"] for p in out["뒤 개정 적용례"]] == [TRANSFER]
    filtered = call(
        "article_addenda",
        law_name="예시소득세법",
        article="제10조",
        when={"date": "20241220"},
        since="2024-12-20",
        promulgated="20241220",
    )
    assert filtered["부칙"][0]["공포일"] == filtered["기준일 결정"]["기준일"] == "20241220"
    assert TRANSFER.splitlines()[0] in filtered["부칙"][0]["전문"]


@pytest.mark.parametrize(
    "tool,key",
    [
        ("law_article", "as_of"),
        ("law_article", "event_date"),
        ("article_addenda", "promulgated"),
        ("article_addenda", "since"),
        ("article_addenda", "event_date"),
    ],
)
def test_date_conflict_before_lookup(archive, tool, key):
    error = call(tool, law_name="예시소득세법", article="제10조", when={"date": "20240229"}, **{key: "20240228"})
    assert set(error) == {"error", "오류 종류"} and error["오류 종류"] == "입력"
    assert key in error["error"] and "어느 날짜" in error["error"] and not archive.calls


@pytest.mark.parametrize(
    "when",
    [
        {"date": "20250229"},
        {"date": "2025", "kind": "사건일"},
        {"date": "2025", "tax": "법인세", "fiscal_year_end": "0230"},
        {"date": "20251001", "tax": "법인세", "fiscal_year_end": "0331"},
        {"date": "20241231", "tax": "미분류"},
    ],
)
def test_invalid_when_never_looks_up_today(archive, when):
    assert server.law_article("예시소득세법", "제10조", when=when).get("error") and not archive.calls


def test_no_new_fields_without_when(archive):
    for explicit in ({}, {"when": None}):
        article = call("law_article", law_name="예시소득세법", article="제10조", as_of="20241231", **explicit)
        addenda = call(
            "article_addenda", law_name="예시소득세법", article="제10조", event_date="20241231", **explicit
        )
        assert not ({"인용", "기준일 결정", "뒤 개정 적용례"} & (article.keys() | addenda.keys()))
        assert article["링크"] == BASE + "efYd=20240101&lsiSeq=101"


def test_incomplete_later_response_keeps_body_and_citation(archive):
    archive.documents["102"] = net.BudgetExceeded(45)
    out = call("law_article", law_name="예시소득세법", article="제10조", when={"date": "20241231"})
    assert out["인용"] == OLD + "제10조" and "종전 양도분" in out["본문"]
    assert "뒤 개정 적용례" in out["부분 결과"] and out["뒤 개정 적용례"].startswith("확인 불가")


def test_unconfirmed_number_scope_and_link(archive):
    out = server.law_article("예시소득세법", "제10조", when={"date": "20241231"}, paragraph="제1항 제9호")
    assert out["인용"].startswith("인용 보류")
    archive.editions["예시소득세법"][0].pop("공포번호")
    out = server.law_article("예시소득세법", "제10조", when={"date": "20241231"})
    assert "공포번호" in out["인용"] and "호로 개정" not in out["인용"]
    assert "/법령/" in out["링크"]


def test_recorded_local_tax_citation(archive):
    saved = fixture("local_tax_art7_20260101_law_articles.json")
    row = saved["연혁"]
    mst = row["법령일련번호"]
    archive.editions["지방세법"] = [{"법령명한글": "지방세법", **row}]
    para = fixture("local_tax_art7_law_articles.json")["11"]
    archive.document(
        mst,
        [{"조문여부": "조문", "조문번호": "7", "조문내용": "제7조(납세의무자 등)", "항": para}],
        부칙=saved["부칙"],
    )
    out = call(
        "law_article",
        law_name="지방세법",
        article="제7조",
        paragraph="제11항 제4호",
        when={"date": "20260102", "tax": "취득세"},
    )
    assert (
        out["인용"] == "「지방세법」(2025. 12. 31. 법률 제21308호로 개정된 것, 2026. 1. 1. 시행) 제7조제11항제4호"
    )
    assert out["링크"] == BASE + "efYd=20260101&lsiSeq=282559"
    assert para["호"][0]["호내용"] in out["본문"]


@pytest.mark.parametrize("suffix, kind", [("시행령", "대통령령"), ("시행규칙", "기획재정부령")])
def test_instrument_from_article_metadata(archive, suffix, kind):
    name = "예시법 " + suffix
    archive.edition(name, "401", "20241231", 공포일자="20241220")
    archive.article_response = lambda mst, ef, jo: {
        "법령": {
            "기본정보": {"법령명_한글": name, "시행일자": ef, "공포번호": "00456", "법종구분": {"content": kind}},
            "조문": {"조문단위": {"조문번호": "3", "조문내용": "제3조(금액) 금액을 정한다."}},
        }
    }
    got = server.law_article(name, "제3조", when={"date": "2025"})
    assert got["인용"] == f"「{name}」(2024. 12. 20. {kind} 제456호로 개정된 것, 2024. 12. 31. 시행) 제3조"
    assert got["링크"] == BASE + "efYd=20241231&lsiSeq=401"


def test_dated_administrative_rule(archive):
    from test_admrul_asof_1111 import NAME, _fake_get

    archive.fallback = _fake_get
    got = server.law_article(NAME, "제9-5조", paragraph="제1항", when={"date": "20171231"})
    assert (
        got["인용"]
        == "「외국환거래규정」(2016. 10. 5. 재정경제부고시 제2016-26호로 개정된 것, 2016. 10. 5. 시행) 제9-5조제1항"
    )
    assert got["링크"] == "https://www.law.go.kr/LSW/admRulInfoP.do?admRulSeq=100"
    assert "뒤 개정 적용례" in got["부분 결과"]


def test_later_search_preserves_all_sections_without_legacy_limits(archive):
    units = []
    for i in range(1, 26):
        day = f"202503{i:02}"
        no = str(400 + i)
        archive.edition("예시소득세법", no, day, 공포일자=day, 공포번호=no)
        units.append(
            {
                "부칙공포일자": day,
                "부칙공포번호": no,
                "부칙내용": [f"부칙 <제{no}호>", "제2조(제10조에 관한 경과조치)", "  종전의 규정에 따른다."],
            }
        )
    old = archive.documents["102"]["부칙"]["부칙단위"]
    archive.document("425", 부칙={"부칙단위": [old, *units]})
    out = call("law_article", law_name="예시소득세법", article="제10조", when={"date": "20241231"})
    rows = out["뒤 개정 적용례"]
    assert rows[0]["원문"] == TRANSFER
    assert [r["공포일"] for r in rows[1:]] == [u["부칙공포일자"] for u in units]
    assert all(r["원문"] == "제2조(제10조에 관한 경과조치)\n  종전의 규정에 따른다." for r in rows[1:])


@pytest.mark.parametrize("options", [{"with_delegation": True}, {"lang": "en"}])
def test_citation_uses_requested_korean_edition(archive, options):
    out = call(
        "law_article",
        law_name="예시소득세법",
        article="제10조",
        paragraph="제1항 제1호",
        when={"date": "20241231"},
        **options,
    )
    assert out.get("인용", out.get("citation")) == OLD + "제10조제1항제1호"
    assert out.get("링크", out.get("url")) == BASE + "efYd=20240101&lsiSeq=101"


def test_does_not_cite_missing_member_of_paragraph_list(archive):
    out = call("law_article", law_name="예시소득세법", article="제10조", paragraph="1,9", when={"date": "20241231"})
    assert out["인용"].startswith("인용 보류") and "제9항" not in out["인용"]


def test_incomplete_archive_returns_already_confirmed_clauses(archive):
    archive.edition("예시소득세법", "105", "20260101", 공포일자="20251220", 공포번호="105")
    archive.document("105", 부칙=archive.documents["102"]["부칙"])
    out = call("law_article", law_name="예시소득세법", article="제10조", when={"date": "20241231"})
    assert [row["원문"] for row in out["뒤 개정 적용례"]] == [TRANSFER]
    assert "뒤 개정 적용례" in out["부분 결과"]


def test_edition_addenda_and_later_provisions_are_distinct(archive):
    out = call(
        "law_article", law_name="예시소득세법", article="제10조", with_addenda=True, when={"date": "20241231"}
    )
    assert out["부칙 적용례"]["개정 식별 정보"] == {"공포일": "20231220", "공포번호": "101"}
    assert out["부칙 적용례"]["사건일"] == "20241231"
    assert [row["공포일"] for row in out["뒤 개정 적용례"]] == ["20241220"]


def test_administrative_rule_returns_only_matching_later_provision(archive):
    name = "예시고시"
    rows = [
        {
            "행정규칙명": name,
            "행정규칙일련번호": seq,
            "행정규칙종류": "고시",
            "소관부처명": "국세청",
            "시행일자": date,
            "발령일자": date,
            "발령번호": number,
        }
        for seq, date, number in [("501", "20240101", "2024-1"), ("502", "20250101", "2025-1")]
    ]
    section = "제2조(경과조치) 제9-5조의 개정규정에도 불구하고 종전의 규정에 따른다."
    addenda = {
        "부칙공포일자": ["20250101"],
        "부칙내용": [
            "부칙 <제2025-1호>제1조(시행일) 이 고시는 발령한 날부터 시행한다."
            + section
            + "제3조(경과조치) 제7조는 종전의 예에 따른다."
        ],
    }
    archive.recorded_target("admrul", {"AdmRulSearch": {"admrul": rows}}, {})
    for row in rows:
        path = "lawService.do?ID=" + row["행정규칙일련번호"] + "&target=admrul"
        archive.responses[path] = {
            "AdmRulService": {"행정규칙기본정보": row, "조문내용": ["제9-5조(신고) ① 신고한다."], "부칙": addenda}
        }
    result = call("law_article", law_name=name, article="제9-5조 제1항", when={"date": "20241231"})
    assert (
        result["인용"]
        == "「예시고시」(2024. 1. 1. 국세청고시 제2024-1호로 개정된 것, 2024. 1. 1. 시행) 제9-5조제1항"
    )
    assert result["뒤 개정 적용례"] == [{"공포일": "20250101", "원문": section}]
    separate = call("article_addenda", law_name=name, article="제9-5조", when={"date": "20241231"})
    assert separate["사건 일자 시행본"] == "20240101"
    assert separate["뒤 개정 적용례"] == result["뒤 개정 적용례"]


@pytest.mark.parametrize("tax", ["양도소득세", "증여세", "상속세", "취득세", "원천징수"])
def test_event_tax_needs_month_and_day_before_lookup(archive, tax):
    for tool in ("law_article", "article_addenda"):
        out = call(tool, law_name="예시소득세법", article="제10조", when={"date": "2025", "tax": tax})
        assert set(out) == {"error", "오류 종류"} and out["오류 종류"] == "입력"
        assert "월·일" in out["error"] and "20250630" in out["error"]
    assert not archive.calls


def test_vat_year_explains_first_half_and_simplified_period(archive):
    decision = call("law_article", law_name="예시소득세법", article="제10조",
                    when={"date": "2025", "tax": "부가가치세"})["기준일 결정"]
    assert decision["기준일"] == "20251231"
    assert "1기(1.1~6.30)는 date에 6월 30일 또는 사건일을 넣으세요" in decision["근거"]
    assert "간이과세자의 과세기간은 1년" in decision["근거"]


SAME_DAY = "제2조(적용례) 제10조는 2026년 1월 1일 이후 개시하는 과세연도부터 적용한다."
GENERAL = "제2조(적용례) 이 법은 2026년 1월 1일 이후 개시하는 과세연도분부터 적용한다."
COMMENCEMENT = "제1조(시행일) 이 법은 2025년 12월 31일부터 시행한다."


def practice_edition(archive, date, number, *sections, effective="20251231"):
    name = "예시소득세법"
    archive.edition(name, "103", effective, 공포일자=date, 공포번호=number, 법령구분명="법률")
    previous = archive.documents["102"]
    current = {"부칙공포일자": date, "부칙공포번호": number, "부칙내용": [f"부칙 <제{number}호>", *sections]}
    archive.document("103", previous["조문"]["조문단위"], 부칙={"부칙단위": [previous["부칙"]["부칙단위"], current]})
    return current


@pytest.mark.parametrize("tool", ["law_article", "article_addenda"])
def test_later_number_on_same_date(archive, tool):
    practice_edition(archive, "20241220", "0103", SAME_DAY, effective="20250701")
    got = call(tool, law_name="예시소득세법", article="제10조", when={"date": "20250101"})
    assert [r["원문"] for r in got["뒤 개정 적용례"]] == [SAME_DAY]
    assert got["뒤 개정 적용례"][0]["공포번호"] == "0103"
    assert got["선택 판 부칙"]["조문별 적용례·경과조치"] == [TRANSFER]
    assert "부분 결과" not in got


@pytest.mark.parametrize("selected_no,other_no", [("102", ""), ("", "103"), ("102", "별호"), ("102", "102")])
def test_indeterminate_same_day_reports_why(archive, selected_no, other_no):
    archive.editions["예시소득세법"][1]["공포번호"] = selected_no
    practice_edition(archive, "20241220", other_no, SAME_DAY)
    got = call("law_article", law_name="예시소득세법", article="제10조", when={"date": "20250101"})
    assert "같은 날" in got["부분 결과"] and "선후" in got["부분 결과"]
    assert got["뒤 개정 적용례"].startswith("확인 불가")


def test_same_day_compares_numbers_numerically_and_keeps_known_results(archive):
    archive.editions["예시소득세법"][1]["공포번호"] = "99"
    previous = archive.documents["102"]["부칙"]["부칙단위"]
    previous["부칙공포번호"] = "99"
    previous["부칙내용"][0][0] = "부칙 <제99호>"
    archive.edition("예시소득세법", "104", "20250702", 공포일자="20241220")
    practice_edition(archive, "20241220", "0103", SAME_DAY)
    got = call("law_article", law_name="예시소득세법", article="제10조", when={"date": "20250101"})
    assert [r["원문"] for r in got["뒤 개정 적용례"]] == [SAME_DAY]
    assert "선후" in got["부분 결과"]


@pytest.mark.parametrize("text", [
    GENERAL,
    "제2조(적용례) 이 법 시행 후 최초로 개시하는 과세연도분부터 적용한다.",
    "이 법은 시행 이후 개시하는 과세연도부터 적용한다.",
])
def test_general_provisions_are_labeled_and_commencement_is_separate(archive, text):
    practice_edition(archive, "20251220", "103", COMMENCEMENT, text)
    got = call("law_article", law_name="예시소득세법", article="제10조", when={"date": "20250101"})
    rows = got["뒤 개정 적용례"]
    assert [(row["구분"], row["원문"]) for row in rows] == [("일반 적용례", text)]
    assert [row["원문"] for row in got["뒤 개정 시행일"]] == [COMMENCEMENT]
    assert "부분 결과" not in got


def test_commencement_alone_does_not_count_as_application(archive):
    practice_edition(archive, "20251220", "103", COMMENCEMENT)
    got = call("law_article", law_name="예시소득세법", article="제10조", when={"date": "20250101"})
    assert got["뒤 개정 적용례"] == "없음" and "부분 결과" not in got
    assert [r["원문"] for r in got["뒤 개정 시행일"]] == [COMMENCEMENT]


@pytest.mark.parametrize("tool", ["law_article", "article_addenda"])
def test_in_force_at_year_end_has_own_later_applicability(archive, tool):
    transition = "제3조(경과조치) 제10조는 종전의 규정에 따른다."
    practice_edition(archive, "20251220", "103", COMMENCEMENT, GENERAL, transition)
    got = call(tool, law_name="예시소득세법", article="제10조", when={"date": "2025", "tax": "소득세"})
    assert got["기준일 결정"]["기준일"] == "20251231"
    own = got["선택 판 부칙"]
    assert own["공포번호"] == "103" and own["확인 상태"] == "원문 확인"
    assert own["일반 적용례"] == [GENERAL] and own["조문별 적용례·경과조치"] == [transition]
    assert got["뒤 개정 적용례"] == "없음" and "부분 결과" not in got


def test_unknown_own_addenda_are_distinct_from_absent_later_editions(archive):
    result = call("law_article", law_name="예시증여세법", article="제32조", when={"date": "20240605"})
    assert result["선택 판 부칙"]["확인 상태"] == "확인 불가"
    assert "선택 판 부칙" in result["부분 결과"]
    assert result["뒤 개정 적용례"] == "없음"


@pytest.mark.parametrize("suffix,raw_kind,ministry,change,citation_kind,verb", [
    ("시행규칙", "부령", {"소관부처": {"content": "기획재정부"}}, "전부개정", "기획재정부령", "전부개정"),
    ("시행규칙", "총리령", {"소관부처명": "기획재정부"}, "제정", "기획재정부령", "제정"),
    ("시행규칙", "부령", {}, None, "부령", "개정"),
    ("시행규칙", "총리령", {}, None, "총리령", "개정"),
    ("시행령", "대통령령", {"소관부처명": "기획재정부"}, "전부개정", "대통령령", "전부개정"),
])
def test_citation_from_generic_kind_and_recorded_change(archive, suffix, raw_kind, ministry, change, citation_kind, verb):
    name = "예시법 " + suffix
    archive.edition(name, "401", "20241231", 공포일자="20241220", 공포번호="00456", 법령구분명=raw_kind)
    basics = {"법령명_한글": name, **ministry}
    if change:
        basics["제개정구분"] = change
    archive.article_response = lambda mst, ef, jo: {"법령": {
        "기본정보": basics, "조문": {"조문단위": {"조문번호": "3", "조문내용": "제3조(금액) 금액을 정한다."}},
    }}
    got = call("law_article", law_name=name, article="제3조", when={"date": "20250101"})
    assert got["인용"] == f"「{name}」(2024. 12. 20. {citation_kind} 제456호로 {verb}된 것, 2024. 12. 31. 시행) 제3조"


@pytest.mark.parametrize("number", ["2024-10", ""])
def test_administrative_rules_on_same_date(archive, number):
    name, day = "예시고시", "20241220"
    rows = []
    section = "제2조(적용례) 제3조는 다음 해부터 적용한다."
    for seq, effective, no in [("501", "20241231", "2024-9"), ("502", "20250701", number)]:
        row = {"행정규칙명": name, "행정규칙일련번호": seq, "행정규칙종류": "고시", "소관부처명": "국세청",
               "시행일자": effective, "발령일자": day, "발령번호": no}
        rows.append(row)
        path = f"lawService.do?ID={seq}&target=admrul"
        body = section if seq == "502" else "제1조(시행일) 이 고시는 발령한 날부터 시행한다."
        archive.responses[path] = {"AdmRulService": {
            "행정규칙기본정보": {**row, "제개정구분명": "제정"},
            "조문내용": ["제3조(신고) 신고한다."],
            "부칙": {"부칙공포일자": [day], "부칙공포번호": [no], "부칙내용": [body]},
        }}
    archive.recorded_target("admrul", {"AdmRulSearch": {"admrul": rows}}, {})
    for tool in ("law_article", "article_addenda"):
        got = call(tool, law_name=name, article="제3조", when={"date": "20250101"})
        assert got["선택 판 부칙"]["공포번호"] == "2024-9"
        if tool == "law_article":
            assert "국세청고시 제2024-9호로 제정된 것" in got["인용"]
        if number:
            assert [r["원문"] for r in got["뒤 개정 적용례"]] == [section] and "부분 결과" not in got
        else:
            assert "선후" in got["부분 결과"] and got["뒤 개정 적용례"] == "확인 불가"


def test_new_addenda_fields_only_when_requested(archive):
    for tool, options in [("law_article", {"as_of": "20250101", "with_addenda": True}),
                          ("article_addenda", {"event_date": "20250101"})]:
        got = call(tool, law_name="예시소득세법", article="제10조", **options)
        assert "선택 판 부칙" not in got and "뒤 개정 시행일" not in got


@pytest.mark.parametrize("text", ["제1조(시행일)", "제2조(적용례) 생략", "제2조(특정 사업에 관한 적용례) 다음 해부터 적용한다."])
def test_unverified_provisions_never_report_absence(archive, text):
    practice_edition(archive, "20251220", "103", text)
    out = call("law_article", law_name="예시소득세법", article="제10조", when={"date": "20250101"})
    assert out["뒤 개정 적용례"] == "확인 불가" and "뒤 개정 적용례" in out["부분 결과"]


def test_foreign_law_general_clause_is_not_attributed_to_selected_law(archive):
    unit = practice_edition(archive, "20251220", "103", GENERAL)
    unit["부칙내용"][0] = "부칙(다른법) <제103호>"
    out = call("law_article", law_name="예시소득세법", article="제10조", when={"date": "20250101"})
    assert out["뒤 개정 적용례"] == "없음" and "부분 결과" not in out


def test_detailed_and_selected_addenda_agree_on_general_clause(archive):
    practice_edition(archive, "20251220", "103", GENERAL)
    got = call("law_article", law_name="예시소득세법", article="제10조", when={"date": "20251231"}, with_addenda=True)
    assert got["부칙 적용례"]["일반 적용례"] == got["선택 판 부칙"]["일반 적용례"] == [GENERAL]


def test_date_and_promulgation_without_article_include_selected_edition(archive):
    got = call("article_addenda", law_name="예시소득세법", when={"date": "20241220"}, promulgated="20241220")
    assert got["부칙"][0]["공포일"] == "20241220"
    assert got["선택 판 부칙"]["공포번호"] == "101" and got["선택 판 부칙"]["시행일"]


def simultaneous_statutes(archive, dates, numbers):
    """마지막 공포의 일련번호가 더 작고, 각 판에는 자기 부칙만 있다."""
    name, effective = "동시시행예시법", "20250101"
    for seq, date, number, section in zip(("900", "100"), dates, numbers, (GENERAL, COMMENCEMENT)):
        archive.edition(name, seq, effective, 공포일자=date, 공포번호=number, 법령구분명="법률")
        body = {"조문여부": "조문", "조문번호": "3", "조문내용": f"제3조(신고) 일련번호 {seq}의 본문."}
        unit = {"부칙공포일자": date, "부칙공포번호": number, "부칙내용": section}
        archive.document(seq, [body], 부칙={"부칙단위": unit})
    return name


@pytest.mark.parametrize("tool", ["law_article", "article_addenda"])
@pytest.mark.parametrize("dates,numbers", [
    (("20241210", "20241220"), ("102", "103")),
    (("20241220", "20241220"), ("99", "0103")),
])
def test_same_effective_date_returns_last_issue_and_reads_other_edition(archive, tool, dates, numbers):
    name = simultaneous_statutes(archive, dates, numbers)
    got = call(tool, law_name=name, article="제3조", when={"date": "20250101"})
    assert got["선택 판 부칙"]["공포번호"] == numbers[1]
    assert got["뒤 개정 적용례"] == "없음"
    assert "연혁 2개 확인, 마지막 공포 2024. 12. 20." in got["찾아본 범위"]
    peer, = got["같은 시행일 판"]
    assert (peer["공포일"], peer["공포번호"], peer["일반 적용례"]) == (dates[0], numbers[0], [GENERAL])
    assert "부분 결과" not in got
    if tool == "law_article":
        assert "법률 제103호로 개정된 것" in got["인용"] and "100의 본문" in got["본문"]
        assert got["링크"] == BASE + "efYd=20250101&lsiSeq=100"


@pytest.mark.parametrize("tool", ["law_article", "article_addenda"])
@pytest.mark.parametrize("missing", ["", "별호", "0103"])
def test_indeterminate_last_edition_withholds_citation_and_lists_candidates(archive, tool, missing):
    name = simultaneous_statutes(archive, ("20241220", "20241220"), (missing, "103"))
    got = call(tool, law_name=name, article="제3조", when={"date": "20250101"})
    assert "공포번호" in got["부분 결과"] and "선후" in got["부분 결과"]
    assert got["뒤 개정 적용례"].startswith("확인 불가")
    assert [r["공포일"] for r in got["같은 시행일 판"]] == ["20241220", "20241220"]
    assert sorted(r["공포번호"] for r in got["같은 시행일 판"]) == sorted([missing, "103"])
    if tool == "law_article":
        assert got["인용"].startswith("인용 보류") and "원문 위치" not in got


def test_unreadable_peer_is_identified_and_does_not_hide_verified_peers(archive):
    name = simultaneous_statutes(archive, ("20241210", "20241220"), ("102", "103"))
    archive.edition(name, "700", "20250101", 공포일자="20241201", 공포번호="101")
    archive.documents["700"] = net.BudgetExceeded(45)
    got = call("law_article", law_name=name, article="제3조", when={"date": "20250101"})
    failed, verified = got["같은 시행일 판"]
    assert failed["공포번호"] == "101" and failed["확인 상태"] == "확인 불가"
    assert "같은 시행일 판" in got["부분 결과"] and "시간 예산" in got["부분 결과"]
    assert verified["일반 적용례"] == [GENERAL]
    assert "제103호로" in got["인용"]


def test_legacy_call_still_uses_previous_edition_order_and_fields(archive):
    """기존 호출도 3판에서는 when과 같은 본문·링크를 받는다."""
    name = simultaneous_statutes(archive, ("20241220", "20241220"), ("99", "103"))
    out = call("law_article", law_name=name, article="제3조", as_of="20250101")
    assert "100의 본문" in out["본문"] and out["링크"].endswith("lsiSeq=100")
    legacy = call("article_addenda", law_name=name, article="제3조", event_date="20250101")
    assert not ({"찾아본 범위", "같은 시행일 판"} & (out.keys() | legacy.keys()))


@pytest.mark.parametrize("tool", ["law_article", "article_addenda"])
def test_absent_later_provisions_identify_both_ends_of_verified_archive(archive, tool):
    name = "예시소득세법"
    first = practice_edition(archive, "20250701", "103", COMMENCEMENT, effective="20250701")
    archive.edition(name, "104", "20260101", 공포일자="20251220", 공포번호="104", 법령구분명="법률")
    last = {"부칙공포일자": "20251220", "부칙공포번호": "104", "부칙내용": COMMENCEMENT}
    archive.document("104", 부칙={"부칙단위": [last, first]})
    got = call(tool, law_name=name, article="제10조", when={"date": "20250101"})
    assert got["뒤 개정 적용례"] == "없음"
    scope = got["찾아본 범위"]
    for label in ("선택 판(2024. 12. 20. 법률 제102호)", "공포된 판 2개", "2025. 7. 1. 법률 제103호",
                  "2025. 12. 20. 법률 제104호", "부칙 원문 전체", "제10조", "일반 적용례"):
        assert label in scope
    assert got["선택 판 부칙"]["찾아본 범위"].startswith("2024. 12. 20. 법률 제102호")


@pytest.mark.parametrize("tool", ["law_article", "article_addenda"])
def test_administrative_group_uses_numeric_issue_and_reports_search_scope(archive, tool):
    name, day, effective = "동시시행예시고시", "20241220", "20250101"
    rows = []
    for seq, no, text in (("501", "2024-10", COMMENCEMENT), ("599", "2024-9", SAME_DAY)):
        row = {"행정규칙명": name, "행정규칙일련번호": seq, "행정규칙종류": "고시",
               "소관부처명": "국세청", "시행일자": effective, "발령일자": day, "발령번호": no}
        rows.append(row)
        archive.responses[f"lawService.do?ID={seq}&target=admrul"] = {"AdmRulService": {
            "행정규칙기본정보": row, "조문내용": [f"제10조(신고) 일련번호 {seq}의 본문."],
            "부칙": {"부칙공포일자": day, "부칙공포번호": no, "부칙내용": text},
        }}
    archive.recorded_target("admrul", {"AdmRulSearch": {"admrul": rows}}, {})
    got = call(tool, law_name=name, article="제10조", when={"date": effective})
    assert got["뒤 개정 적용례"] == "없음"
    assert "연혁 2개 확인, 마지막 발령 2024. 12. 20." in got["찾아본 범위"]
    peer, = got["같은 시행일 판"]
    assert peer["공포번호"] == "2024-9" and peer["조문별 적용례·경과조치"] == [SAME_DAY]
    if tool == "law_article":
        assert "제2024-10호로" in got["인용"] and "501의 본문" in got["본문"]
        assert got["링크"].endswith("admRulSeq=501")


def test_english_keys_for_scope_and_other_edition(archive):
    name = simultaneous_statutes(archive, ("20241210", "20241220"), ("102", "103"))
    got = call("law_article", law_name=name, article="제3조", when={"date": "20250101"}, lang="en")
    assert got["search_scope"] and got["same_effective_date_editions"][0]["search_scope"]


@pytest.mark.parametrize("tool", ["law_article", "article_addenda"])
def test_year_without_event_date_returns_required_prefix(archive, tool):
    got = call(tool, law_name="예시소득세법", article="제10조", when={"date": "2025", "tax": "양도소득세"})
    assert got["error"].startswith("사건일 필요: ") and not archive.calls


def test_search_scopes_for_event_date_and_selected_edition_stay_distinct(archive):
    args = {"law_name": "예시소득세법", "article": "제10조"}
    got = call("article_addenda", **args, when={"date": "20250101"})
    legacy = call("article_addenda", **args, event_date="20250101")
    field = "사건 뒤 공포 부칙(이 조 언급)"
    assert got[field] == legacy[field] == "없음"
    assert "선택 판(" in got["찾아본 범위"] and "최근 최대 20건" in got["찾아본 범위"]
    assert field in got["찾아본 범위"] and "찾아본 범위" not in legacy


def test_missing_later_source_cannot_establish_negative_scope(archive):
    name = "예시소득세법"
    archive.edition(name, "103", "20251231", 공포일자="20250701", 공포번호="103")
    archive.document("103", 부칙=archive.documents["102"]["부칙"])
    got = call("law_article", law_name=name, article="제10조", when={"date": "20250101"})
    assert got["뒤 개정 적용례"] == "확인 불가"
    assert "일치하는 부칙 원문" in got["부분 결과"] and "찾아본 범위" not in got
