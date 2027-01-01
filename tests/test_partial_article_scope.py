"""조문을 일부만 실은 답이 빠진 호와 실제로 실은 범위를 밝히는지 본다. 네트워크 없이 돈다."""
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
        drf.article("7", number, body)

        def ask(**options):
            return server.law_article(NAME, number, DAY, **options)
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


def test_response_length_limit_is_stated(article, monkeypatch):
    monkeypatch.setattr(server, "RESP_MAX_CHARS", 30)
    ask = article(CARD)
    assert ask()["확인 범위"] == "제10조 일부: 앞 30자"
    assert ask(paragraph="제4항")["확인 범위"] == "제10조 일부: 제4항 가운데 앞 30자"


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
