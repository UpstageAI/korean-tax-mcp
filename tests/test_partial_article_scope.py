"""조문을 일부만 실은 답이 빠진 호와 실제로 실은 범위를 밝히는지 본다. 네트워크 없이 돈다."""
import re
from urllib.parse import parse_qsl, urlsplit

import pytest

from korean_tax_mcp import practice_law, server

NAME = "지방세법"
DAY = "20260101"
SOURCE = {"공포일자": "20251201", "공포번호": "100", "법령구분명": "법률", "제개정구분명": "일부개정"}

CARD = """제10조(사용금액 공제)
① 다음 각 호의 금액이 급여액의 일정 비율을 넘으면 공제한다. <개정 2025.12.1>
1. 신용카드 금액
2. 현금영수증 금액
② 공제금액은 제1호부터 제4호까지의 합계액으로 하되, 제4항 및 제5항에 따른 금액을 한도로 한다. 급여액이 큰 경우는 따로 정한다.
1. 전통시장 사용분
1의2. 도서 사용분
2. 급여액이 7천만원 이하인 경우의 사용분
3. 삭제 <2023.12.31>
4. 그 밖의 사용분
③ 신청 방법은 대통령령으로 정한다.
④ 공제금액은 급여액에 따라 다음 각 호의 금액을 한도로 한다.
1. 급여액이 7천만원 이하인 경우: 300만원
2. 제1호 외의 경우: 250만원
⑤ 한도를 넘으면 다음 각 호의 합계액을 더한다.
1. 급여액이 7천만원 이하인 경우의 전통시장 사용분
2. 대중교통 이용분"""


@pytest.fixture
def article(drf, monkeypatch):
    monkeypatch.setenv("LAW_OC", "offline")

    def load(body, number="제10조"):
        drf.edition(NAME, "7", DAY, **SOURCE)
        drf.edition(NAME, "6", "20250101", **{**SOURCE, "공포일자": "20241201", "공포번호": "99"})   # 링크가 잘못 가리킬 수 있는 앞 시행본
        drf.article("6", number, f"{number}(옛 조문)")
        # 법제처 응답처럼 조 제목과 항을 다른 칸에 담는다. 제목 칸에서는 개정 표시가 지워진다
        title, _, text = body.partition("\n")
        drf.article("7", number, title)
        drf.articles["7", number]["항"] = [{"항내용": text}]

        def ask(**options):
            return server.law_article(NAME, number, DAY, **options)

        def open_link(url):
            """링크의 시행본 번호와 시행일로 시험용 원문을 열어 이 조의 글을 돌려준다. 그 시행본이 없는 주소면 실패한다."""
            parts = urlsplit(url)
            assert (parts.scheme, parts.netloc, parts.path) == ("https", "www.law.go.kr", "/lsInfoP.do"), url
            query = dict(parse_qsl(parts.query))
            assert any((row["법령일련번호"], row["시행일자"]) == (query["lsiSeq"], query["efYd"]) for row in drf.editions[NAME]), url
            unit = drf.articles[query["lsiSeq"], number]
            return "\n".join([unit["조문내용"], *(row["항내용"] for row in unit.get("항", []))])
        ask.open = open_link
        return ask
    return load


def test_keyword_names_missing_items_and_how_to_get_them(article):
    ask = article(CARD)
    result = ask(keyword="7천만원")
    assert "2. 대중교통" not in result["본문"]
    assert result["빠진 호"] == [
        "제2항 제1호~제1호의2, 제4호, 제3호(삭제)", "제4항 제2호", "제5항 제2호"]
    assert "paragraph='제2항, 제4항, 제5항'" in result["안내"]
    again = ask(paragraph="제2항, 제4항, 제5항")
    assert "1의2. 도서" in again["본문"] and "2. 대중교통" in again["본문"]
    assert "빠진 호" not in again


def test_paragraph_with_every_item_is_not_reported(article):
    # '급여액'은 제4항의 각 호 앞 문장에도 있어 두 호가 모두 붙는다.
    result = article(CARD)(keyword="급여액")
    assert "제4항 제2호" in result["맥락_위치"]
    assert not [x for x in result["빠진 호"] if x.startswith(("제1항", "제4항"))]


def test_paragraph_without_items_is_whole(article):
    result = article(CARD)(keyword="신청 방법")
    assert "빠진 호" not in result and "안내" not in result
    assert result["확인 범위"] == "제10조 일부: 제3항"


def test_subitems_come_with_their_item(article):
    body = """제10조(구분)
① 구분은 다음 각 호와 같다.
1. 다음 각 목의 것
가. 토지
나. 건물
2. 그 밖의 것
② 다음 각 목의 것은 뺀다.
가. 임야
나. 묘지"""
    ask = article(body)
    first = ask(keyword="건물")
    assert "가. 토지" in first["본문"]
    assert first["빠진 호"] == ["제1항 제2호"]
    assert first["확인 범위"] == "제10조 일부: 제1항 각 호 외의 부분·제1호"
    second = ask(keyword="묘지")
    assert "가. 임야" in second["본문"] and "빠진 호" not in second
    assert second["확인 범위"] == "제10조 일부: 제2항"


def test_article_with_items_only(article):
    body = """제10조(비과세)
다음 각 목록의 소득에는 과세하지 아니한다.
1. 이자
1의2. 배당
2. 연금"""
    ask = article(body)
    result = ask(keyword="배당")
    assert result["빠진 호"] == ["제10조 제1호, 제2호"]
    assert result["확인 범위"].startswith("제10조 일부: ") and result["확인 범위"].endswith("제1호의2")
    assert "paragraph='제1호,제2호'" in result["안내"]
    again = ask(paragraph="제1호,제2호")
    assert "1. 이자" in again["본문"] and "2. 연금" in again["본문"]


def test_paragraphs_after_twenty_do_not_get_item_numbers(article):
    """제21항부터는 '<21>'로 와서 제20항에 묶인다. 어느 항의 호인지 모르는 번호를 적지 않는다."""
    body = "제10조(특례)\n⑲ 신고한다.\n⑳ 다음 각 호와 같다.\n1. 토지\n2. 건물\n<21> 다음 각 호는 뺀다.\n1. 임야\n2. 묘지"
    ask = article(body)
    result = ask(keyword="묘지")
    assert result["빠진 호"] == ["제20항~제21항의 일부 호"]
    assert result["확인 범위"] == "제10조 일부: 제20항~제21항 일부"
    assert "1. 임야" in ask(paragraph="제20항")["본문"]


def test_joined_paragraphs_with_one_of_each_number_are_still_partial(article):
    """묶인 두 항의 제1호와 제2호가 하나씩만 와도 번호로는 다 온 것처럼 보인다."""
    body = "제10조(특례)\n⑳ 다음 각 호와 같다.\n1. 토지 대상\n2. 건물\n<21> 다음 각 호는 뺀다.\n1. 임야\n2. 묘지 대상"
    result = article(body)(keyword="대상")
    assert result["빠진 호"] == ["제20항~제21항의 일부 호"]


def test_only_deleted_item_left_needs_no_second_lookup(article):
    result = article("제10조(대상)\n① 대상은 다음과 같다.\n1. 토지 양도\n2. 삭제 <2020.1.1>\n② 절차를 정한다.")(keyword="토지")
    assert result["빠진 호"] == ["제1항 제2호(삭제)"]
    assert "안내" not in result


@pytest.mark.parametrize("live", ["삭제된 자료의 복구 비용", "삭제", "삭제 <2020.1.1>", "삭제<2020.1.1, 2021.1.1>",
                                  "삭제 <2020.1.1>\n가. 삭제 <2018.1.1>\n나. 삭제 <2018.1.1>", "삭제 <2020.1.1>\n가. 건물",
                                  "삭제(폐기를 포함한다) 비용"])
def test_only_a_whole_deletion_mark_is_a_deleted_item(article, live):
    """'삭제'로 시작해도 내용이 있는 호는 삭제된 호가 아니므로 다시 조회하도록 안내한다."""
    result = article(f"제10조(대상)\n① 대상은 다음과 같다.\n1. 토지 양도\n2. {live}\n② 절차를 정한다.")(keyword="토지")
    deleted = "비용" not in live and "건물" not in live
    assert result["빠진 호"] == ["제1항 제2호(삭제)" if deleted else "제1항 제2호"]
    assert ("paragraph='제1항'" in result.get("안내", "")) is not deleted


@pytest.mark.parametrize(("first", "second", "missing", "again"), [
    ("2. 삭제 <2020.1.1>\n3. 건물 대상", "1. 임야 대상", "제20항~제21항의 일부 호(삭제)", False),
    ("2. 건물 대상", "1. 임야 대상\n2. 삭제 <2020.1.1>", "제20항~제21항의 일부 호(삭제)", False),
    ("2. 건물 대상", "1. 임야 대상\n2. 삭제된 자료", "제20항~제21항의 일부 호", True),
    ("2. 삭제 <2020.1.1>\n3. 건물", "1. 임야 대상", "제20항~제21항의 일부 호", True),
    # 삭제된 호에 제21항의 앞 문장이 이어져 있으면 그 문장도 싣지 못했으므로 다시 조회해야 한다
    ("2. 삭제 <2020.1.1>", "1. 임야 대상", "제20항~제21항의 일부 호", True),
])
def test_joined_paragraphs_with_only_deleted_items_left_need_no_second_lookup(article, first, second, missing, again):
    result = article(f"제10조(특례)\n⑳ 다음 각 호와 같다.\n1. 토지 대상\n{first}\n<21> 다음은 뺀다.\n{second}")(keyword="대상")
    assert result["빠진 호"] == [missing]
    assert ("paragraph='제20항'" in result.get("안내", "")) is again
    assert result["확인 범위"] == "제10조 일부: 제20항~제21항 일부"


def test_scope_states_what_was_given(article):
    ask = article(CARD)
    assert ask()["확인 범위"] == "제10조 본문"
    assert ask(keyword="7천만원")["확인 범위"] == (
        "제10조 일부: 제2항 각 호 외의 부분·제2호, 제4항 각 호 외의 부분·제1호, 제5항 각 호 외의 부분·제1호")
    assert ask(paragraph="제4항")["확인 범위"] == "제10조 일부: 제4항"
    assert ask(paragraph="제5항 제2호")["확인 범위"] == "제10조 일부: 제5항 제2호"
    assert ask(paragraph="제2항 제1호,제2호")["확인 범위"] == "제10조 일부: 제2항 제1호, 제2호"
    assert ask(paragraph="제3항, 제4항")["확인 범위"] == "제10조 일부: 제3항, 제4항"
    assert ask(keyword="확인되지않는말")["확인 범위"] == "제10조 본문"
    assert "본문 범위" not in ask(paragraph="제4항")


@pytest.mark.parametrize(("spec", "scope", "absent"), [
    ("제3항, 제15항", "제10조 일부: 제3항", "제15항"),
    ("3,15", "제10조 일부: 제3항", "제15항"),
    ("제4항~제7항", "제10조 일부: 제4항, 제5항", "제6항, 제7항"),
    ("제1항~제6항", "제10조 본문", "제6항"),
])
def test_requested_paragraphs_not_in_the_article_are_not_in_the_scope(article, spec, scope, absent):
    result = article(CARD)(paragraph=spec)
    assert result["확인 범위"] == scope
    assert absent not in result["반환 범위"]
    assert f"없는 항: {absent}. 이 조의 항: 제1항, 제2항, 제3항, 제4항, 제5항" in result["안내"]


def test_no_notice_when_every_requested_paragraph_is_given(article):
    assert "안내" not in article(CARD)(paragraph="제3항~제5항")


def test_citation_is_still_withheld_when_a_requested_paragraph_is_absent(article):
    result = article(CARD)(paragraph="제3항, 제15항", when=practice_law.When(date="20260101", kind="사건일"))
    assert result["인용"] == "인용 보류 — 요청한 항을 모두 원문에서 확인할 수 없습니다."


def test_selecting_the_whole_article_keeps_the_whole_label(article):
    ask = article("제10조(신고)\n① 사업자는 신고한다. <개정 2025.12.1>")
    assert ask(paragraph="제1항")["확인 범위"] == "제10조 본문"
    assert ask(keyword="신고한다")["확인 범위"] == "제10조 본문"


def test_long_article_states_the_paragraphs_given(article):
    body = CARD.replace("③ 신청", "③ " + "자료를 낸다. " * 500 + "신청")
    result = article(body)()
    assert result["생략된 항"] == ["제3항", "제4항", "제5항"]
    assert result["확인 범위"] == "제10조 일부: 제1항~제2항"


def test_first_paragraph_cut_in_the_middle_is_a_part(article):
    result = article("제10조(신고)\n① " + "신고한다.\n" * 900 + "② 납부한다.")()
    assert result["확인 범위"] == "제10조 일부: 제1항 앞부분"


def test_paragraphs_after_twenty_are_not_called_absent(article):
    """제21항부터는 제20항에 묶여 온다. 있는 항을 없다고 하거나 이 조의 항에서 빼지 않는다."""
    ask = article("제10조(특례)\n① 정한다.\n⑳ 다음과 같다.\n1. 토지\n<21> 다음은 뺀다.\n1. 임야\n<22> 신고한다.")
    assert "없는 항" not in ask(paragraph="제20항, 제21항").get("안내", "")
    result = ask(paragraph="제15항, 제20항")
    assert "1. 임야" in result["본문"]
    assert "없는 항: 제15항. 이 조의 항: 제1항, 제20항, 제21항, 제22항" in result["안내"]


AFTER_TWENTY = ("제10조(특례)\n① 정한다.\n⑲ 신고한다.\n⑳ 다음과 같다.\n1. 토지\n"
                "<21> 다음은 뺀다.\n1. 임야\n<22> 납부한다.")


@pytest.mark.parametrize(("spec", "scope"), [
    ("제20항", "제20항~제22항"),
    ("⑳", "제20항~제22항"),
    ("제20항 제9호", "제20항~제22항"),   # 없는 호를 물으면 항 전체를 싣는다
    ("제15항, 제20항", "제20항~제22항"),
    ("제19항, 제20항", "제19항, 제20항~제22항"),
    ("제19항~제20항", "제19항, 제20항~제22항"),
    ("제1항, 제19항", "제1항, 제19항"),
])
def test_scope_includes_paragraphs_joined_after_twenty(article, spec, scope):
    result = article(AFTER_TWENTY)(paragraph=spec)
    assert ("<22> 납부한다." in result["본문"]) == scope.endswith("제22항")
    assert result["반환 범위"] == scope
    assert result["확인 범위"] == f"제10조 일부: {scope}"


@pytest.mark.parametrize(("spec", "scope", "notice"), [
    ("제15항", "제15항~제16항", ""),
    ("제15항, 제16항", "제15항~제16항", ""),
    ("제1항, 제16항", "제1항", "제16항은 제15항에 이어져 있어 싣지 못했습니다. paragraph='제15항'으로 조회하세요."),
    ("제1항, 제18항", "제1항", "요청한 항 가운데 이 조문 본문에 없는 항: 제18항. 이 조의 항: 제1항, 제15항, 제16항, 제17항"),
])
def test_paragraph_sixteen_without_a_space_is_joined_to_fifteen(article, spec, scope, notice):
    """소득세법 시행령 제155조처럼 '<16>' 뒤에 빈칸이 없으면 원문자로 바뀌지 않아 제15항에 묶여 온다."""
    result = article("제10조(특례)\n① 정한다.\n⑮ 신고한다.\n<16>제1항을 적용한다.\n⑰ 납부한다.")(paragraph=spec)
    assert ("<16>제1항" in result["본문"]) == scope.endswith("제16항")
    assert result["반환 범위"] == scope
    assert result["확인 범위"] == f"제10조 일부: {scope}"
    assert result.get("안내", "") == notice


@pytest.mark.parametrize(("spec", "location"), [
    ("제20항", "제10조제20항"),
    ("제19항, 제20항", "제10조제19항, 제20항"),
])
def test_citation_names_only_the_requested_paragraph(article, spec, location):
    result = article(AFTER_TWENTY)(paragraph=spec, when=practice_law.When(date="20260101", kind="사건일"))
    assert result["인용"].endswith(f" 시행) {location}"), result["인용"]


@pytest.mark.parametrize(("spec", "location"), [
    ("제15항", "제10조제15항"),
    ("제15항, 제16항", "제10조제15항, 제16항"),
    ("제15항~제17항", "제10조제15항, 제16항, 제17항"),
    ("제1항, 제15항", "제10조제1항, 제15항"),
    ("제1항, 제16항", None),          # 제15항 없이는 제16항이 실리지 않는다
    ("제15항, 제18항", None),
])
def test_citation_keeps_a_joined_paragraph_that_was_requested(article, spec, location):
    ask = article("제10조(특례)\n① 정한다.\n⑮ 신고한다.\n<16>제1항을 적용한다.\n⑰ 납부한다.")
    cited = ask(paragraph=spec, when=practice_law.When(date="20260101", kind="사건일"))["인용"]
    if location:
        assert cited.endswith(f" 시행) {location}"), cited
    else:
        assert cited == "인용 보류 — 요청한 항을 모두 원문에서 확인할 수 없습니다."


@pytest.mark.parametrize(("spec", "location"), [
    ("제15항, 제17항, 제18항", "제10조제15항, 제17항, 제18항"),
    ("제17항, 제18항", None),         # 바로 앞 항이 아니라 묶음의 첫 항(제15항)이 있어야 실린다
    ("제1항, 제17항, 제18항", None),
])
def test_citation_needs_the_first_paragraph_of_the_joined_run(article, spec, location):
    ask = article("제10조(특례)\n① 정한다.\n⑮ 신고한다.\n<16>제1항을 적용한다.\n<17>제2항을 적용한다.\n<18>제3항을 적용한다.")
    cited = ask(paragraph=spec, when=practice_law.When(date="20260101", kind="사건일"))["인용"]
    assert cited.endswith(f" 시행) {location}") if location else cited.startswith("인용 보류"), cited


@pytest.mark.parametrize(("spec", "location"), [
    ("제2항 제1호, 2", "제10조제2항제1호, 제2호"),
    ("제2항 제1호, 4", "제10조제2항제1호, 제4호"),   # '4'는 제4항이 아니라 제2항의 제4호다
    ("제2항 제1호, 제2호", "제10조제2항제1호, 제2호"),
    ("제2항 제1호~제2호", "제10조제2항제1호, 제1호의2, 제2호"),
    ("제2항 제1호, 9", None),                     # 제9호가 없다
    ("제2항 제8호, 9", None),
    ("제3항 제1호, 4", None),                     # 제3항에는 호가 없다
    ("2,3", "제10조제2항, 제3항"),
])
def test_citation_of_an_item_list_names_the_items_given(article, spec, location):
    cited = article(CARD)(paragraph=spec, when=practice_law.When(date="20260101", kind="사건일"))["인용"]
    assert cited.endswith(f" 시행) {location}") if location else cited.startswith("인용 보류"), cited


SPLIT_ITEMS = "제10조(특례)\n① 정한다.\n⑳ 다음과 같다.\n1. 토지\n<21> 다음은 뺀다.\n2. 임야\n3. 묘지\n<22> 납부한다."


@pytest.mark.parametrize(("spec", "location"), [
    ("제20항 제1호", "제10조제20항제1호"),
    ("제20항 제1호, 2", None),                    # 제2호는 이어 실린 제21항의 호다
    ("제20항 제1호, 제2호", None),
    ("제20항 제2호, 3", None),                    # 고른 본문에 '<21>'이 남지 않아도 원문의 항 경계를 본다
    ("제20항 제2호", None),
    ("제2호", None),                              # 항을 주지 않아도 제20항의 호로 보지 않는다
])
def test_citation_does_not_give_the_next_paragraphs_item_to_this_one(article, spec, location):
    result = article(SPLIT_ITEMS)(paragraph=spec, when=practice_law.When(date="20260101", kind="사건일"))
    assert result["인용"].endswith(f" 시행) {location}") if location else result["인용"].startswith("인용 보류"), result["인용"]
    for field in ("반환 범위", "확인 범위"):
        assert not re.search(r"제20항 (?:제1호, )?제[23]호", result[field]), result[field]


def test_item_range_stops_at_the_paragraph_boundary(article):
    """구간은 그 항에 있는 호만 고른다. 제21항의 제2호·제3호는 넣지 않는다."""
    result = article(SPLIT_ITEMS)(paragraph="제20항 제1호~제3호", when=practice_law.When(date="20260101", kind="사건일"))
    assert result["반환 범위"] == "제20항 제1호"
    assert "3. 묘지" not in result["본문"]
    assert result["인용"].endswith(" 시행) 제10조제20항제1호")


def test_item_of_the_joined_paragraph_is_reported_as_absent(article):
    ask = article(SPLIT_ITEMS)
    both = ask(paragraph="제20항 제1호, 2")
    assert both["반환 범위"] == "제20항 제1호"
    assert both["안내"] == "제2호가 제20항에 없음 — 호 목록: 1"
    one = ask(paragraph="제20항 제2호")                # 없는 호를 물으면 항 전체를 싣는다
    assert one["반환 범위"] == "제20항~제22항" and "2. 임야" in one["본문"]
    assert one["안내"] == "제2호가 없음. 호 목록: 1"


@pytest.mark.parametrize("gap", ["\n", " "])                  # 첫 호 앞 글이 제목 다음 줄에 있는 꼴, 제목 줄에 이어진 꼴
@pytest.mark.parametrize(("spec", "items", "location"), [
    ("제20항 제1호, 2", "제1호, 2", "제1호, 제2호"),
    ("제20항 제1호~제2호", "제1호~제2호", "제1호, 제2호"),
    ("제20항 제2호", "제2호", "제2호"),
    ("⑳2호", "2호", "제2호"),
    ("제1항 제1호, 2", "제1호, 2", "제1호, 제2호"),        # 제1항도 원문에 없는 항이다
    ("제1항 제2호", "제2호", "제2호"),
])
def test_items_are_not_given_to_a_paragraph_the_article_does_not_have(article, gap, spec, items, location):
    ask = article(f"제10조(비과세){gap}다음 소득은 비과세한다.\n1. 이자\n2. 배당")
    when = practice_law.When(date="20260101", kind="사건일")
    result = ask(paragraph=spec, when=when)
    assert result["반환 범위"] == "전체" and result["확인 범위"] == "제10조 본문"
    assert result["인용"].startswith("인용 보류")
    assert result["안내"] == f"이 조에는 항이 없어 '{spec}'의 호를 고르지 않음 — 항을 빼고 paragraph='{items}'로 조회하세요."
    again = ask(paragraph=items, when=when)                   # 안내가 적은 값으로 조회하면 호를 고르고 인용한다
    assert again["반환 범위"] == location and "안내" not in again
    assert again["인용"].endswith(f" 시행) 제10조{location}")


@pytest.mark.parametrize("gap", ["\n", " "])
@pytest.mark.parametrize(("hang", "items", "location"), [
    ("제20항", "제1호, 2", "제1호, 제2호"),
    ("제20항", "제1호~제2호", "제1호, 제2호"),
    ("제20항", "제2호", "제2호"),
    ("⑳", "2호", "제2호"),
    ("제1항", "제1호, 2", "제1호, 제2호"),
])
def test_paragraph_in_the_article_argument_applies_to_separately_given_items(article, gap, hang, items, location):
    """'제10조 제20항'과 '제1호, 2'로 나누어 지정해도 한 칸에 적은 것과 같이 읽는다."""
    article(f"제10조(비과세){gap}다음 소득은 비과세한다.\n1. 이자\n2. 배당")
    when = practice_law.When(date="20260101", kind="사건일")
    result = server.law_article(NAME, f"제10조 {hang}", DAY, paragraph=items, when=when)
    assert result["반환 범위"] == "전체" and result["확인 범위"] == "제10조 본문"
    assert result["인용"].startswith("인용 보류")
    # 안내가 적은 두 값으로 조회하면 호를 고르고 인용한다
    again = dict(re.findall(r"(article|paragraph)='([^']*)'", result["안내"]))
    assert again == {"article": "제10조", "paragraph": items}
    result = server.law_article(NAME, as_of=DAY, when=when, **again)
    assert result["반환 범위"] == location and "안내" not in result
    assert result["인용"].endswith(f" 시행) 제10조{location}")


def test_notice_for_a_paragraph_only_in_the_article_argument_can_be_followed(article):
    article("제10조(비과세)\n다음 소득은 비과세한다.\n1. 이자\n2. 배당")
    notice = server.law_article(NAME, "제10조 제20항 제2호", DAY)["안내"]
    assert "article='제10조', paragraph='제2호'" in notice


@pytest.mark.parametrize("options", [{}, {"with_delegation": True}, {"lang": "en"}])
@pytest.mark.parametrize(("hang", "items", "location"), [
    ("제4항", "제1호, 2", "제4항제1호, 제2호"),        # 제1항에도 제1호·제2호가 있다
    ("제4항", "제2호", "제4항제2호"),
    ("④", "제1호~제2호", "제4항제1호, 제2호"),
    ("제4항", "제1호, 3", None),                      # 제3호는 제2항에만 있다
    ("제3항", "제1호", None),                         # 제3항에는 호가 없다
    ("제4항", "제2항 제3호", "제2항제3호"),            # paragraph에 항까지 적으면 그 항을 본다
    ("제4항", "2,3", "제2항, 제3항"),                 # '호'가 없는 숫자는 항이다
])
def test_separately_given_items_come_from_the_paragraph_of_the_article_argument(article, options, hang, items, location):
    article(CARD)
    result = server.law_article(NAME, f"제10조 {hang}", DAY, paragraph=items, when=practice_law.When(date="20260101", kind="사건일"), **options)
    cited = result.get("인용") or result["citation"]
    assert cited.endswith(f" 시행) 제10조{location}") if location else cited.startswith("인용 보류"), cited


@pytest.mark.parametrize(("number", "items", "location"), [
    ("제5조 제2항", "제1호, 2", "제5조제2항제1호, 제2호"),
    ("제5조 제2항", "제2호", "제5조제2항제2호"),
    ("제5조 제2항", "제1호, 3", None),                 # 제3호는 제1항에만 있다
    ("제6조 제20항", "제1호, 2", None),                # 항이 없는 조
    ("제6조", "제1호, 2", "제6조제1호, 제2호"),
])
def test_administrative_rule_citation_keeps_the_paragraph_of_the_article_argument(drf, monkeypatch, number, items, location):
    monkeypatch.setenv("LAW_OC", "offline")
    row = {"행정규칙명": "예시고시", "행정규칙일련번호": "501", "행정규칙종류": "고시", "소관부처명": "국세청",
           "시행일자": "20240101", "발령일자": "20240101", "발령번호": "2024-1"}
    drf.recorded_target("admrul", {"AdmRulSearch": {"admrul": [row]}}, {})
    drf.responses["lawService.do?ID=501&target=admrul"] = {"AdmRulService": {"행정규칙기본정보": row, "조문내용": [
        "제5조(신고)\n① 다음과 같다.\n1. 토지\n2. 건물\n3. 선박\n② 다음은 뺀다.\n1. 임야\n2. 묘지",
        "제6조(비과세) 다음과 같다.\n1. 이자\n2. 배당"]}}
    cited = server.law_article("예시고시", number, paragraph=items, when=practice_law.When(date="20241231", kind="사건일"))["인용"]
    assert cited.endswith(f" 시행) {location}") if location else cited.startswith("인용 보류"), cited


def test_separately_given_item_after_an_item_in_the_article_argument(article):
    """조 번호에 호만 있으면 이을 항이 없으므로 paragraph의 호를 그대로 본다."""
    article("제10조(비과세)\n다음 소득은 비과세한다.\n1. 이자\n2. 배당")
    assert server.law_article(NAME, "제10조 제1호", DAY, paragraph="제2호")["반환 범위"] == "제2호"


@pytest.mark.parametrize(("ho", "text"), [("제1호", "1. 토지"), ("제2호", None)])
def test_requested_item_in_the_article_argument_stays_in_its_paragraph(article, ho, text):
    article(SPLIT_ITEMS)
    result = server.law_article(NAME, f"제10조 제20항 {ho}", DAY)
    assert result.get("요청 호", "").startswith(text) if text else "요청 호" not in result


@pytest.mark.parametrize(("title", "given"), [
    ("제10조(비과세) 다음 소득은 비과세한다.", "각 호 외의 부분·제1호"),
    ("제10조(비과세(특례를 포함한다)) 다음 소득은 비과세한다.", "각 호 외의 부분·제1호"),
    ("제10조(비과세)\n다음 소득은 비과세한다.", "각 호 외의 부분·제1호"),
    ("제10조(비과세)", "제1호"),                       # 첫 호 앞에 글이 없다
    ("제10조(비과세(특례를 포함한다))", "제1호"),
])
def test_scope_names_the_text_before_the_first_item_on_the_title_line(article, title, given):
    result = article(f"{title}\n1. 이자\n2. 배당")(keyword="이자")
    assert ("다음 소득은 비과세한다." in result["본문"]) == ("각 호 외의 부분" in given)
    assert "1. 이자" in result["본문"] and "2. 배당" not in result["본문"]
    assert result["확인 범위"] == f"제10조 일부: {given}"
    assert result["빠진 호"] == ["제10조 제2호"]


@pytest.mark.parametrize("lang", ["ko", "en"])
def test_delegation_rows_state_the_response_limit(drf, monkeypatch, lang):
    """위임체계의 줄마다 한도에 꼭 맞는 본문은 전체로, 한 글자 넘는 본문은 앞부분으로 적는다."""
    monkeypatch.setenv("LAW_OC", "offline")
    limit = 200
    monkeypatch.setattr(server, "RESP_MAX_CHARS", limit)

    def text(number, size):
        head = f"{number}(대상) 신고한다."
        return head + "가" * (size - len(head))
    rows = [(NAME, "7", "제10조", limit), (NAME + " 시행령", "8", "제11조", limit + 1), (NAME + " 시행규칙", "9", "제12조", limit - 1)]
    for name, mst, number, size in rows:
        drf.edition(name, mst, DAY, **SOURCE)
        drf.article(mst, number, text(number, size))
        drf.document(mst)
    drf.delegations["7"] = [{"조번호": "0010", "시행령조문": {"조번호": "0011"}, "시행규칙조문": {"조번호": "0012"}}]
    result = server.law_article(NAME, "제10조", DAY, with_delegation=True, lang=lang)
    chain, body, scope = (("위임체계", "본문", "확인 범위") if lang == "ko" else ("delegation_chain", "text", "verification_scope"))
    assert len(result[chain]) == 3
    for row, (_, _, number, size) in zip(result[chain], rows):
        full = text(number, size)
        assert row[body] == (full if size <= limit else full[:limit] + CUT)
        assert row[scope] == (f"{number} 본문" if size <= limit else f"{number} 일부: 앞 {limit}자")


def test_response_length_limit_is_stated(article, monkeypatch):
    monkeypatch.setattr(server, "RESP_MAX_CHARS", 30)
    ask = article(CARD)
    assert ask()["확인 범위"] == "제10조 일부: 앞 30자"
    assert ask(paragraph="제4항")["확인 범위"] == "제10조 일부: 제4항 가운데 앞 30자"


def follow(ask, result):
    """'안내'가 적은 값 그대로 다시 조회한 본문들과, 원문 링크에서 보라고 한 항. 다시 받은 본문은 잘리지 않아야 한다."""
    note, specs = result["안내"], []
    for values in re.findall(r"((?:(?:, )?paragraph='[^']+')+)으로 (?:한 항씩 따로 )?(?:다시 )?조회", note):
        specs += re.findall(r"'([^']+)'", values)
    given = len(specs)                                       # 여기까지는 안내에 적힌 값 그대로다. 아래는 예로 든 호의 번호만 바꾼 것이라 없는 호도 있다
    for example in re.findall(r"한 번에 다 실리지 않으니 paragraph='([^']+)'처럼", note):
        assert ask(paragraph=example)["반환 범위"] == example     # 예로 든 호가 정말 있는가
        specs += [re.sub(r"제\d+호(?:의\d+)?$", f"제{n}호{branch}", example) for n in range(1, 10) for branch in ("", "의2")
                  if f"제{n}호{branch}(삭제)" not in str(result.get("빠진 호"))]
    answers = [(spec, ask(paragraph=spec)) for spec in specs]
    assert not [spec for spec, a in answers[:given] if "찾지 못함" in a.get("안내", "")]
    texts = [a["본문"] for i, (spec, a) in enumerate(answers) if i < given or a["반환 범위"] == spec]   # 없는 호를 물은 답은 뺀다
    assert not [text for text in texts if text.endswith(CUT)]
    linked = re.search(r"((?:(?:, )?제\d+항(?:~제\d+항)?)+|이 조)[은는] paragraph로 나눠 조회해도", note)
    if linked:
        for hang in re.findall(r"제\d+항", re.sub(r"~제\d+항", "", linked[1])):
            again = ask(paragraph=hang)["본문"]
            assert again.endswith(CUT)                         # 다시 조회해도 정말 잘리는 항만 링크로 보낸다
            assert again.removesuffix(CUT) in ask.open(result["링크"])
    return texts, linked[1] if linked else ""


ALL_CUT = ["제2항 제1호~제2호, 제4호, 제3호(삭제)", "제4항 제1호~제2호", "제5항 제1호~제2호"]
NOT_CUT = ["제2항 제1호~제1호의2, 제4호, 제3호(삭제)", "제4항 제2호", "제5항 제2호"]


CUT = "\n[이하 생략됨 — 전체 본문은 링크 참조]"


@pytest.mark.parametrize(("last", "short", "sent"), [   # 한도를 last의 끝(0) 또는 한 글자 앞(1)에 둔다. sent = 끝까지 실린 호의 수
    ("제10조(사용금액 공제)", 0, 0),
    ("2. 급여액이 7천만원 이하인 경우의 사용분", 1, 0),
    ("2. 급여액이 7천만원 이하인 경우의 사용분", 0, 1),
    ("1. 급여액이 7천만원 이하인 경우: 300만원", 1, 1),
    ("1. 급여액이 7천만원 이하인 경우: 300만원", 0, 2),
    ("1. 급여액이 7천만원 이하인 경우의 전통시장 사용분", 1, 2),
    ("1. 급여액이 7천만원 이하인 경우의 전통시장 사용분", 0, 3),
])
def test_items_lost_to_the_response_limit_are_missing_items(article, monkeypatch, last, short, sent):
    ask = article(CARD)
    full = ask(keyword="7천만원")["본문"]
    limit = full.index(last) + len(last) - short
    monkeypatch.setattr(server, "RESP_MAX_CHARS", limit)
    result = ask(keyword="7천만원")
    assert result["본문"] == (full[:limit] + CUT if limit < len(full) else full)
    assert result["빠진 호"] == NOT_CUT[:sent] + ALL_CUT[sent:]
    assert ("한도에서 잘렸습니다" in result["안내"]) == (limit < len(full))
    texts, linked = follow(ask, result)
    if limit < 20:                                       # 조 제목만 실리는 한도에서는 호 하나도 다시 받을 수 없다
        assert not texts and linked == "제2항, 제4항, 제5항"
    else:
        assert not linked
        seen = "\n".join(texts)
        assert not [line for line in CARD.split("\n")[4:10] + CARD.split("\n")[11:] if line not in seen and "삭제" not in line]


def test_limit_counts_the_formula_text_that_is_added_to_the_body(article, monkeypatch):
    """본문에는 계산식 그림의 설명이 더해져 길어진다. 늘어난 글자까지 세어 잘린 호를 찾는다."""
    ask = article("제10조(계산)\n① 세액은 다음 계산식에 따른다.\n1. 세액 계산식\n<img src=\"a.gif\" alt=\"과세표준 × 세율 - 누진공제액\"></img>\n2. 세액 공제\n3. 그 밖의 금액")
    full = ask(keyword="세액")["본문"]
    assert "누진공제액" in full
    monkeypatch.setattr(server, "RESP_MAX_CHARS", full.index("2. 세액 공제") + 3)
    assert ask(keyword="세액")["빠진 호"] == ["제1항 제2호~제3호"]
    monkeypatch.setattr(server, "RESP_MAX_CHARS", full.index("2. 세액 공제") - 3)
    assert ask(keyword="세액")["빠진 호"] == ["제1항 제1호~제3호"]


def test_paragraph_without_items_lost_to_the_limit_can_be_asked_again(article, monkeypatch):
    ask = article("제10조(신고)\n① 사업자는 신고한다.\n② 법인도 신고한다.\n③ 납부한다.")
    full = ask(keyword="신고한다")["본문"]
    monkeypatch.setattr(server, "RESP_MAX_CHARS", full.index("② 법인"))
    result = ask(keyword="신고한다")
    assert "② 법인" not in result["본문"] and "빠진 호" not in result
    assert "paragraph='제2항'으로 다시 조회" in result["안내"]


def test_every_item_sent_but_cut_is_reported(article, monkeypatch):
    """검색어가 각 호 앞 문장에 있어 호를 모두 골랐어도 한도에 잘린 호는 빠진 호다."""
    ask = article("제10조(대상)\n① 대상은 다음 각 호와 같다.\n1. 토지\n2. 건물\n3. 삭제 <2020.1.1>\n② 절차를 정한다.")
    full = ask(keyword="대상은")
    assert "빠진 호" not in full
    for last, missing, again in (("1. 토지", "제1항 제2호, 제3호(삭제)", True), ("2. 건물", "제1항 제3호(삭제)", False)):
        monkeypatch.setattr(server, "RESP_MAX_CHARS", full["본문"].index(last) + len(last))
        result = ask(keyword="대상은")
        assert result["빠진 호"] == [missing]
        # 한도가 제1항 전체보다 짧으므로 항이 아니라 호를 안내한다
        assert ("paragraph='제1항 제1호'처럼 한 호씩" in result.get("안내", "")) is again
        assert not again or any("2. 건물" in text for text in follow(ask, result)[0])


JOINED = ("제10조(특례)\n⑲ 신고한다.\n⑳ 다음 각 호와 같다.\n1. 토지\n2. 건물\n<21> 다음 각 호의 자산은 뺀다.\n1. 임야\n2. 묘지\n"
          "가. 봉분\n나. 비석\n<22> 대장을 갖춘다.\n<23> 서류는 다음과 같다.\n1. 등본\n<24> 기한을 정한다.")


@pytest.mark.parametrize(("keyword", "locations"), [
    ("토지", ["제20항 제1호"]),
    ("건물", ["제20항 제2호"]),
    ("자산", ["제21항 각 호 외의 부분"]),
    ("임야", ["제21항 제1호"]),
    ("묘지", ["제21항 제2호"]),
    ("비석", ["제21항 제2호 나목"]),
    ("대장", ["제22항"]),                         # 호가 없는 항
    ("서류", ["제23항 각 호 외의 부분"]),
    ("등본", ["제23항 제1호"]),
    ("기한", ["제24항"]),
    ("다음", ["제20항 각 호 외의 부분", "제21항 각 호 외의 부분", "제23항 각 호 외의 부분"]),
    ("건물 <21> 다음", ["제20항~제21항"]),          # 두 항에 걸친 말
])
def test_match_in_a_joined_paragraph_names_that_paragraph(article, keyword, locations):
    result = article(JOINED)(keyword=keyword)
    assert result["일치_위치"] == locations
    assert result["반환 범위"].split(" / ")[0] == f"keyword 일치: {', '.join(locations)}"


def test_items_sent_as_context_name_their_own_paragraph(article):
    result = article(JOINED)(keyword="다음")
    assert result["맥락_위치"] == ["제20항 제1호~제2호", "제21항 제1호~제2호", "제23항 제1호"]


@pytest.mark.parametrize(("keyword", "location"), [("신고", "제20항"), ("납부", "제21항"), ("서류", "제22항 각 호 외의 부분")])
def test_match_before_the_first_item_of_joined_paragraphs(article, keyword, location):
    """묶인 앞 항들에 호가 없어 첫 호 앞에 여러 항이 함께 있는 때."""
    ask = article("제10조(특례)\n① 정한다.\n⑳ 신고한다.\n<21> 납부한다.\n<22> 서류는 다음과 같다.\n1. 등본")
    assert ask(keyword=keyword)["일치_위치"] == [location]


def test_match_in_joined_paragraphs_without_items(article):
    ask = article("제10조(특례)\n① 정한다.\n⑳ 신고한다.\n<21> 납부한다.")
    assert ask(keyword="납부")["일치_위치"] == ["제21항"]


@pytest.mark.parametrize(("keyword", "locations"), [
    ("갖춘다. <23> 서류는", ["제22항~제23항"]),
    ("비석 <22> 대장", ["제21항~제22항"]),
    ("등본 <24> 기한", ["제23항~제24항"]),
    ("비석 <22> 대장을 갖춘다. <23> 서류는", ["제21항~제23항"]),   # 세 항에 걸친 말
])
def test_match_across_joined_paragraphs_names_only_those_paragraphs(article, keyword, locations):
    result = article(JOINED)(keyword=keyword)
    assert result["일치_위치"] == locations
    assert result["반환 범위"].split(" / ")[0] == f"keyword 일치: {locations[0]}"


def test_every_boundary_the_keyword_crosses_is_named(article):
    ask = article("제10조(특례)\n① 정한다.\n⑳ 신고한다.\n<21> 납부한다.\n<22> 보관한다.")
    assert ask(keyword="다. <")["일치_위치"] == ["제20항~제21항", "제21항~제22항"]


@pytest.mark.parametrize("mark", ["<개정 2025.12.1>", "<개정 2020.2.11, 2025.12.1>"])
def test_amendment_mark_before_the_first_item_does_not_shift_the_location(article, mark):
    """첫 호 앞 글의 가운데에 개정 표시가 있어도 그 글이 끝까지 실리고 호는 제 항에 붙는다."""
    ask = article(f"제10조(특례)\n① 정한다.\n⑳ 신고한다. {mark}\n<21> 다음 각 호의 서류를 낸다.\n1. 등본\n2. 초본")
    result = ask(keyword="등본")
    assert result["일치_위치"] == ["제21항 제1호"]
    assert result["반환 범위"] == "keyword 일치: 제21항 제1호"
    assert "<21> 다음 각 호의 서류를 낸다.\n1. 등본" in result["본문"]
    result = ask(keyword="서류")
    assert result["일치_위치"] == ["제21항 각 호 외의 부분"]
    assert result["맥락_위치"] == ["제21항 제1호~제2호"]


def test_text_after_an_amendment_mark_is_searched_and_sent(article):
    ask = article("제10조(제출)\n① 신고한다. <개정 2025.12.1> 이 경우 다음 각 호의 서류를 낸다.\n1. 등본\n2. 초본\n② 보관한다.")
    result = ask(keyword="서류")
    assert result["일치_위치"] == ["제1항 각 호 외의 부분"]
    assert "다음 각 호의 서류를 낸다.\n1. 등본\n2. 초본" in result["본문"]


@pytest.mark.parametrize(("last", "short", "missing"), [
    ("1. 등본", 0, None),                                # 호는 다 실렸고 제24항의 글만 잘렸다
    ("1. 등본", 1, ["제20항~제24항의 일부 호"]),
    ("<24> 기한을", 0, None),
    ("나. 비석", 0, ["제20항~제24항의 일부 호"]),          # 제23항 제1호가 잘렸다
])
def test_item_is_whole_when_only_the_next_paragraph_is_cut(article, monkeypatch, last, short, missing):
    ask = article(JOINED)
    full = ask(keyword="다음")["본문"]
    limit = full.index(last) + len(last) - short
    monkeypatch.setattr(server, "RESP_MAX_CHARS", limit)
    result = ask(keyword="다음")
    assert result["본문"] == full[:limit] + CUT
    assert result.get("빠진 호") == missing
    assert "한도에서 잘렸습니다" in result["안내"]
    texts, linked = follow(ask, result)
    if last == "<24> 기한을":                             # 조 제목을 빼면 묶음이 한도에 든다
        assert "paragraph='제20항'으로 다시 조회" in result["안내"]
        assert texts[0].endswith("<24> 기한을 정한다.") and not linked
    else:                                                 # 제20항을 다시 조회해도 묶음이 함께 와서 또 잘린다
        assert not texts and linked == "제20항~제24항"


def test_next_paragraph_cut_at_the_default_limit(article):
    ask = article(JOINED + " 기한을 지킨다." * 3000 + " 끝 문장이다.")
    result = ask(keyword="다음")
    assert result["본문"].endswith(CUT)
    assert "빠진 호" not in result
    assert "paragraph='" not in result["안내"]
    assert follow(ask, result) == ([], "제20항~제24항")
    assert "끝 문장이다." not in result["본문"] + ask(paragraph="제20항")["본문"]
    assert ask.open(result["링크"]).endswith("끝 문장이다.")   # 잘린 제24항의 끝을 링크의 시행본에서 읽는다


def test_joined_paragraphs_that_fit_alone_are_asked_again(article):
    """앞 항 때문에 잘렸을 뿐 묶음이 한도에 들면 첫 항으로 다시 받는다."""
    ask = article(JOINED.replace("⑲ 신고한다.", "⑲ 다음에 신고한다." + " 자료를 낸다." * 2490))
    result = ask(keyword="다음")
    assert result["본문"].endswith(CUT)
    texts, linked = follow(ask, result)
    assert "paragraph='제20항'으로 다시 조회" in result["안내"] and not linked
    assert texts[0].endswith("<24> 기한을 정한다.")


LONG = " 자료를 낸다." * 1500                                 # 12,000자


@pytest.mark.parametrize("keyword", ["대상", "토지"])         # 한도에 잘린 답, 한도에 들고 호만 빠진 답
def test_paragraph_over_the_limit_is_asked_item_by_item(article, keyword):
    ask = article(f"제10조(특례)\n① 대상은 다음 각 호와 같다.\n1. 토지{LONG}\n2. 건물{LONG} 끝\n② 정한다.")
    result = ask(keyword=keyword)
    assert result["본문"].endswith(CUT) == (keyword == "대상")
    assert result["빠진 호"] == ["제1항 제2호"]
    texts, linked = follow(ask, result)
    assert "paragraph='제1항 제1호'처럼 한 호씩" in result["안내"] and not linked
    assert [text[-1] for text in texts] == [".", "끝"]


@pytest.mark.parametrize("rest", [
    f"2. 건물{LONG}{LONG}\n② 정한다.",                        # 호 하나가 한도를 넘는다
    f"2. 건물{LONG}\n② 정한다.\n⑳ 토지는 다음과 같다.\n1. 밭{LONG}\n<21> 다음은 뺀다.\n1. 임야{LONG}",   # 묶인 항에 같은 번호의 호
])
def test_what_no_paragraph_value_can_return_is_sent_to_the_link(article, rest):
    ask = article(f"제10조(특례)\n① 대상은 다음과 같다.\n1. 토지\n{rest}")
    result = ask(keyword="토지")
    _, linked = follow(ask, result)
    assert linked == ("제20항~제21항" if "⑳" in rest else "제1항")


@pytest.mark.parametrize("keyword", ["부속", "자산"])         # 한도에 들고 호만 빠진 답, 한도에 잘린 답
def test_same_lines_in_joined_paragraphs_do_not_hide_a_lost_item(article, keyword):
    """제20항과 제21항에 같은 줄이 있어도 제21항 제1호는 호를 지정해 받을 수 없으므로 링크로 보낸다."""
    ask = article(f"제10조(특례)\n⑳ 다음과 같다.\n1. 대상 자산\n가. 토지{LONG}\n2. 부속 자산{LONG}\n가. 건물\n"
                  "<21> 다음은 뺀다.\n1. 대상 자산\n가. 건물")
    result = ask(keyword=keyword)
    assert result["본문"].endswith(CUT) == (keyword == "자산")
    assert "1. 대상 자산\n가. 건물" not in ask(paragraph="제20항 제1호")["본문"] + ask(paragraph="제20항 제2호")["본문"]
    assert follow(ask, result) == ([], "제20항~제21항")
    assert ask.open(result["링크"]).endswith("1. 대상 자산\n가. 건물")


def test_paragraphs_that_do_not_fit_together_are_given_one_by_one(article, monkeypatch):
    ask = article(CARD)
    monkeypatch.setattr(server, "RESP_MAX_CHARS", 170)
    result = ask(keyword="7천만원")
    assert "paragraph='제2항', paragraph='제4항', paragraph='제5항'으로 한 항씩 따로 다시 조회하세요." in result["안내"]
    assert "제2항, 제4항" not in result["안내"]
    texts, linked = follow(ask, result)
    assert [text[0] for text in texts] == ["②", "④", "⑤"] and not linked


@pytest.mark.parametrize(("fifteen", "sixteen", "note"), [
    (LONG, "", "paragraph='제15항'으로 조회하세요."),
    (LONG + LONG, "", "제15항~제16항은 paragraph로 나눠 조회해도 다 실리지 않으니 '링크'의 원문에서 확인하세요."),
    (f" 다음과 같다.\n1. 토지{LONG}\n2. 건물{LONG}", "", "제15항은 한 번에 다 실리지 않으니 paragraph='제15항 제1호'처럼 한 호씩 조회하세요."),
    (f" 다음과 같다.\n1. 토지{LONG}", f"\n1. 임야{LONG}", "제15항~제16항은 paragraph로 나눠 조회해도 다 실리지 않으니 '링크'의 원문에서 확인하세요."),
])
def test_requested_paragraph_joined_to_a_long_one_is_reachable(article, fifteen, sixteen, note):
    """제16항이 묶인 제15항이 한도를 넘으면 제15항으로 조회하라고 하지 않는다."""
    ask = article(f"제10조(특례)\n① 정한다.\n⑮ 신고한다.{fifteen}\n<16>제1항을 적용한다.{sixteen} 끝 문장이다.\n⑰ 납부한다.")
    result = ask(paragraph="제1항, 제16항")
    assert result["안내"] == f"제16항은 제15항에 이어져 있어 싣지 못했습니다. {note}"
    texts, linked = follow(ask, result)
    assert "끝 문장이다." in (ask.open(result["링크"]) if linked else "\n".join(texts))


def test_article_with_items_only_over_the_limit(article):
    ask = article(f"제10조(비과세)\n다음 소득에는 과세하지 아니한다.\n1. 이자\n2. 배당{LONG}\n3. 연금{LONG} 끝")
    note = ask(keyword="이자")["안내"]
    assert "paragraph='제2호'처럼 한 호씩" in note
    assert ask(paragraph="제3호")["본문"].endswith("끝")


@pytest.mark.parametrize("gap", ["\n", " "])                  # 첫 호 앞 글이 제목 다음 줄에 있는 꼴, 제목 줄에 이어진 꼴
@pytest.mark.parametrize("items", ["1. 이자\n2. 배당", "1. 삭제 <2020.1.1>"])
def test_text_before_the_first_item_cut_without_paragraphs_is_sent_to_the_link(article, gap, items):
    """항이 없는 조의 첫 호 앞 글은 호를 모두 다시 조회해도 오지 않는다."""
    ask = article(f"제10조(비과세){gap}다음 소득에는 과세하지 아니한다.{LONG}{LONG} 다만, 단서는 따로 정한다.\n{items}")
    result = ask(keyword="소득")
    assert result["본문"].endswith(CUT) and "단서는" not in result["본문"]
    assert "단서는" not in ask(paragraph="제1호~제2호" if "2." in items else "제1호")["본문"]
    assert follow(ask, result) == ([], "이 조") and "paragraph='" not in result["안내"]
    assert "단서는 따로 정한다." in ask.open(result["링크"])


@pytest.mark.parametrize("gap", ["\n", " "])
def test_text_before_the_first_item_that_fits_keeps_the_item_guidance(article, monkeypatch, gap):
    """첫 호 앞 글이 꼭 끝까지 실리면 빠진 호만 다시 조회하면 된다. 한 글자라도 모자라면 링크로 보낸다."""
    ask = article(f"제10조(비과세){gap}다음 각 호의 소득에는 과세하지 아니한다.\n1. 이자\n2. 배당")
    full = ask(keyword="소득")["본문"]
    for short, linked in ((0, ""), (1, "이 조")):
        monkeypatch.setattr(server, "RESP_MAX_CHARS", full.index("\n1. 이자") - short)
        result = ask(keyword="소득")
        assert result["빠진 호"] == ["제10조 제1호~제2호"]
        texts, where = follow(ask, result)
        assert where == linked and bool(texts) is not bool(linked)
        assert linked or "1. 이자" in texts[0] and "2. 배당" in texts[0]


@pytest.mark.parametrize("gap", ["\n", " "])
def test_article_without_paragraphs_or_items_cut_at_the_limit_is_sent_to_the_link(article, gap):
    ask = article(f"제10조(신고){gap}사업자는 신고한다.{LONG}{LONG} 끝 문장이다.")
    result = ask(keyword="사업자")
    assert result["본문"].endswith(CUT) and "빠진 호" not in result
    assert follow(ask, result) == ([], "이 조")
    assert ask.open(result["링크"]).rstrip().endswith("끝 문장이다.")


@pytest.mark.parametrize("last", [99, 100, 101, 999])
def test_joined_paragraph_numbers_may_have_three_digits(article, last):
    later = "\n".join(f"<{n}> {n}번째를 정한다." for n in range(21, last + 1))
    ask = article(f"제10조(특례)\n① 정한다.\n⑳ 신고한다.\n{later}")
    result = ask(paragraph="제20항")
    assert f"<{last}> " in result["본문"]
    assert result["반환 범위"] == f"제20항~제{last}항"
    assert result["확인 범위"] == f"제10조 일부: 제20항~제{last}항"
    assert ask(keyword=f"{last}번째")["일치_위치"] == [f"제{last}항"]


def test_citation_results_still_use_the_source_label(article):
    ask = article(CARD)
    ask(keyword="7천만원")
    rows = server.verify_citations(f"{NAME} 제10조제5항제2호, {NAME} 제10조제5항제3호", as_of=DAY)["조문"]
    assert [row["결과"] for row in rows] == ["확인", "호 없음"]
    assert all(row["반환 범위"] == "제10조 본문" for row in rows)


def test_citation_line_is_not_withheld_for_a_part(article):
    result = article(CARD)(paragraph="제5항 제2호", when=practice_law.When(date="20260101", kind="사건일"))
    assert result["인용"].endswith("제10조제5항제2호"), result["인용"]
    assert result["확인 범위"] == "제10조 일부: 제5항 제2호"
