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


def test_percent_and_amount_are_not_confused():
    assert owner_memo._numbers("3%") != owner_memo._numbers("3원") and owner_memo._numbers("1억 원") == owner_memo._numbers("100,000,000원")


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
