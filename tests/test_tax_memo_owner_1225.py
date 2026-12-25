"""일반 세무 메모의 대표용 한 장 — build_tax_memo(audience=...)에 payment_review 없이. 외부 호출 없음."""
import copy
import re
import zipfile

import pytest

from korean_tax_mcp import owner_memo, tax_memo


def _memo(**change):
    s = copy.deepcopy(tax_memo.example("ko"))
    s.update(change)
    return s


def _full():
    """선택 블록까지 넣은 구조."""
    return _memo(**{k: v for k, v in tax_memo.optional_blocks("ko")["example"].items() if k in ("key_figures", "review", "action_list", "limitations")})


def _text(path):
    return re.sub(r"<[^>]+>", "", zipfile.ZipFile(path).read("word/document.xml").decode("utf-8"))


def test_both_writes_the_ordinary_memo_and_one_owner_page(tmp_path):
    r = tax_memo.build(_memo(), audience="both")
    assert r["errors"] == [] and r["warnings"] == [] and list(r["paths"]) == ["세무사용", "대표용"] and r["대표용 분량"]["세무사용으로 넘긴 것"] == []
    plain = tax_memo.build(_memo(), filename="보통")
    assert _text(r["paths"]["세무사용"]) == _text(plain["path"])                       # 세무사용은 지금의 메모 그대로
    mine = _text(r["paths"]["대표용"])
    assert "330,000원" in mine and "제10조" not in mine and "[^" not in mine and "근거 규정" not in mine


def test_empty_audience_is_the_same_as_before():
    r = tax_memo.build(_memo(), check_only=True)
    assert not {"대표용", "paths", "대표용 분량"} & set(r) and r["ok"]


@pytest.mark.parametrize("audience, made", [("adviser", ["세무사용"]), ("owner", ["대표용"])])
def test_one_version(audience, made):
    assert list(tax_memo.build(_memo(), audience=audience)["paths"]) == made


def test_owner_page_carries_every_action_check_and_unconfirmed_point():
    s = _full()
    r = tax_memo.build(s, audience="owner", check_only=True)
    assert r["errors"] == [], r
    norm, _ = tax_memo.normalize(s, "ko")
    text = r["대표용 글"]
    for it in norm["action_list"] or norm["next_steps"]: assert tax_memo.plain(it["action"]) in text
    for it in norm["risks"]: assert tax_memo.plain(it["check"]) in text
    for f in norm["review"]["findings"]: assert tax_memo.plain(f["finding"]) in text and (not f["amount"] or tax_memo.plain(f["amount"]) in text)
    assert tax_memo.plain(norm["review"]["verdict"]) in text
    lim = norm["limitations"]
    if r["대표용 분량"]["세무사용으로 넘긴 것"] == []:
        for x in lim["items"]: assert tax_memo.plain(x) in text
    for row in norm["key_figures"]["rows"]:
        for c in row["cells"]: assert not c or tax_memo.plain(c) in text


def test_plain_replaces_the_sentence_only_in_the_owner_version():
    s = _memo()
    s["summary"][0]["plain"] = "늦게 내서 33만원을 더 내야 합니다."                    # 330,000원과 같은 값
    s["short_answer"]["plain"] = "330,000원을 더 냅니다."
    r = tax_memo.build(s, audience="both")
    assert r["errors"] == [], r["errors"]
    assert "33만원" in _text(r["paths"]["대표용"]) and "33만원" not in _text(r["paths"]["세무사용"])


@pytest.mark.parametrize("plain, bad", [("350,000원을 더 냅니다.", "350,000"), ("세금의 4%를 더 냅니다.", "4%"), ("34만원을 더 냅니다.", "340,000")])
def test_a_number_that_is_not_in_the_item_stops_the_file(plain, bad, tmp_path):
    s = _memo()
    s["summary"][0]["plain"] = plain
    r = tax_memo.build(s, audience="both")
    assert any(bad in e for e in r["errors"]) and "paths" not in r and not list(tmp_path.rglob("*.docx"))


@pytest.mark.parametrize("plain, source, missing", [
    ("3천만원", "30,000,000원", False), ("1억 5,000만원", "150,000,000원", False), ("1억 5천만원", "150,000,000원", False), ("3백만원", "3,000,000원", False),
    ("33만원", "330,000", False), ("1억 원", "100,000,000원", False), ("3조원", "3,000,000,000,000원", False), ("3퍼센트", "3%", False),
    ("3천만원", "예시세법 제3조, 3일 안에", True), ("1억원", "1억 5,000만원", True), ("3%", "3원", True), ("3원", "3%", True), ("12%", "제12조에 따라", True),
    ("-330,000원", "330,000원", True), ("30%", "30일 늦게", True), ("10일", "10개월", True), ("300만원", "30만원", True),
    ("1천5백만원", "15,000,000원", False), ("3천500만원", "35,000,000원", False), ("1억 2천5백만원", "125,000,000원", False), ("3천억원", "300,000,000,000원", False),
    ("5백억원", "50,000,000,000원", False), ("33만원 항목", "330,000원", False), ("1억원은 항상 과세", "1원", True), ("3천억원", "3,000원", True), ("십만", "", False),
    ("보증금 1억 10% 감면", "보증금 100,000,000원, 10%", False), ("매출 1억 3년 연속", "매출 1억원이 3년", False), ("330,000원", "△ 330,000원", True), ("-330,000원", "△ 330,000원", False),
    ("1조 2,000억원", "1,200,000,000,000원", False), ("12.5%", "12.5%", False), ("1.5억원", "150,000,000원", False)])
def test_numbers_are_compared_by_value_and_unit(plain, source, missing):
    assert bool(owner_memo._missing(plain, source)) is missing


def test_the_condition_of_the_answer_is_never_dropped():
    s = _memo()
    s["short_answer"]["plain"] = "330,000원을 더 냅니다."
    text = tax_memo.build(s, audience="owner", check_only=True)["대표용 글"]
    assert "감면을 받지 않은 경우이다" in text
    s["short_answer"]["conditions_plain"] = "30일 늦게 냈고 감면을 받지 않은 경우입니다."
    text = tax_memo.build(s, audience="owner", check_only=True)["대표용 글"]
    assert "감면을 받지 않은 경우입니다" in text and "경우이다" not in text


@pytest.mark.parametrize("amount, shown", [("330,000", "330,000원"), ("₩330,000", "₩330,000"), ("$1,000", "$1,000"), ("—", "—"), ("330,000원", "330,000원")])
def test_unit_is_added_only_to_a_bare_number(amount, shown):
    s = _memo()
    norm, _ = tax_memo.normalize(s, "ko")
    norm["calculation"]["rows"] = [{"item": "합계", "basis": "", "amount": amount, "role": "total"}]
    assert owner_memo.owner(norm, s)[0]["금액"] == [{"항목": "합계", "금액": shown}]


def test_every_printed_field_is_checked_for_citations():
    s = _full()
    s["risks"][0]["point"] = "예시세법 제9조 해당 여부"
    s["review"]["findings"][0]["action"] = "예시세법 제8조에 따라 고친다."
    w = tax_memo.build(s, audience="owner", check_only=True)["warnings"]
    assert any("risks[1].point" in x for x in w) and any("findings[1].action" in x for x in w)


def test_citation_or_jargon_in_the_owner_text_is_flagged_and_plain_clears_it():
    s = _memo()
    s["next_steps"][0] = {"action": "예시세법 제12조에 따라 원천징수 내역을 확인한다.", "owner": "담당"}
    r = tax_memo.build(s, audience="owner", check_only=True)
    assert any("조문" in w for w in r["warnings"]) and any("원천징수" in w for w in r["warnings"]) and not r["ok"]
    s["next_steps"][0]["plain"] = "세금을 뗀 내역을 확인합니다."
    assert tax_memo.build(s, audience="owner", check_only=True)["ok"]


def test_over_one_page_moves_and_says_so(monkeypatch):
    from korean_tax_mcp import payment_memo
    monkeypatch.setattr(payment_memo, "OWNER_PAGES", 0.2)
    r = tax_memo.build(_full(), audience="owner", check_only=True)
    assert r["대표용 분량"]["세무사용으로 넘긴 것"] and "세무사용 메모에만 있는 것" in r["대표용 글"]
    assert any("한 장을 넘을 수 있습니다" in w for w in r["warnings"]) and "확인하지 못한 것(" in r["대표용 글"]      # 건수는 남긴다


def test_english_memo_is_refused_with_a_reason():
    r = tax_memo.build(tax_memo.example("en"), audience="both")
    assert "국문" in r["error"] and tax_memo.build(tax_memo.example("en"), check_only=True)["lang"] == "en"


@pytest.mark.parametrize("text, expected", [
    ("매출 1억 세금 330,000 세금", {(1e8, ""), (330000, "")}), ("1억 배당, 1억 회사", {(1e8, "")}), ("1억 원금 2억 원", {(1e8, ""), (2e8, "원")}),
    ("1억 2억원", {(1e8, ""), (2e8, "원")}), ("500만 1억원", {(5e6, ""), (1e8, "원")}), ("100만 200만원", {(1e6, ""), (2e6, "원")}), ("3천 10% 감면", {(3000, ""), (10, "%")}),
    ("세액공제 1조원", {(1e12, "원")}), ("실제 1조 5천억원", {(1.5e12, "원")}), ("면제 2조원", {(2e12, "원")}), ("소득세법 제127조제1항제3호", set()), ("제18조의2 제1항", set()),
    ("1억 500원", {(100000500, "원")}), ("3천500만원", {(3.5e7, "원")}), ("1억 2천5백만 원", {(1.25e8, "원")}), ("2천 5백 원", {(2500, "원")}), ("3천 500원", {(3500, "원")}),
    ("2026-12-25", {(2026, ""), (12, ""), (25, "")}), ("△ 330,000원, -5%", {(-330000, "원"), (-5, "%")}), ("10 만료, 3 개월간, 10일부터", {(10, ""), (3, "개월"), (10, "일")}),
    ("330,000, 2원", {(330000, ""), (2, "원")}), ("1.5억원 12.5퍼센트", {(1.5e8, "원"), (12.5, "%")}), ("수백만원", set()),
    ("3천 500만원", {(3.5e7, "원")}), ("1억 2천 500만원", {(1.25e8, "원")}), ("2백 50만원", {(2.5e6, "원")}), ("3천 500억 원", {(3.5e11, "원")})])
def test_korean_amounts_are_read_as_written(text, expected):
    assert owner_memo._numbers(text) == expected


def test_source_fields_are_read_apart():
    assert owner_memo._missing("500만원", "매출 1억", "500만원") == [] and owner_memo._missing("1억 500만원", "매출 1억", "500만원") != []
