import pytest

from korean_tax_mcp import law, server


CLAIM = "보관 담당자는 점검 기록을 12일 동안 보관한다."
CONTRARY = "보관 담당자는 점검 기록을 24일 동안 보관한다."
SUPPORTING_UNIT = ("제1조", "①", "", CLAIM)
OPPOSING_UNIT = ("제2조", "②", "1.", CONTRARY)
SUPPORTING_QUOTE = {"조": "기록규정 제1조", "위치": "제1조 ①", "원문": CLAIM}
OPPOSING_QUOTE = {"조": "기록규정 제2조", "위치": "제2조 ② 1호", "원문": CONTRARY}


def judge(monkeypatch, units, articles, **options):
    from drf_fake import FakeDrf
    from korean_tax_mcp import lawsource

    recorded = FakeDrf()
    recorded.structured("기록규정", units)
    with lawsource.use(source=recorded):
        return server.judge_options(
            law_name="기록규정", articles=articles, as_of="20260101", **options
        )


@pytest.mark.parametrize("articles", [["제1조", "제2조"], ["제2조", "제1조"]])
def test_opposite_articles_keep_both_quotes_and_withhold_answer(monkeypatch, articles):
    result = judge(monkeypatch, [SUPPORTING_UNIT, OPPOSING_UNIT], articles,
                   statements=[{"id": "가", "text": CLAIM}], selected_answer="가")
    assert result["보기별"][0]["원문 판정"] == {
        "판정": "판단 불가", "근거 문장": None,
        "사유": "서로 다른 원문이 상반된 판정을 뒷받침함",
        "상반 근거": {"맞음": SUPPORTING_QUOTE, "틀림": OPPOSING_QUOTE},
    }
    assert result["최종 답 검증"] == {
        "선택 답": "가", "요구 판정": "맞음", "상태": "판단 불가", "해당 보기": [],
    }


@pytest.mark.parametrize("sentences", [(CLAIM, CONTRARY), (CONTRARY, CLAIM)])
def test_opposite_sentences_in_one_unit_keep_the_exact_text(monkeypatch, sentences):
    units = [("제1조", "①", "", " ".join(sentences))]
    result = judge(monkeypatch, units, ["제1조"], statements=[CLAIM], check_options=True)
    check = result["보기별"][0]["원문 판정"]
    assert check["판정"] == "판단 불가"
    assert check["근거 문장"] is None
    assert check["상반 근거"] == {
        "맞음": SUPPORTING_QUOTE,
        "틀림": {"조": "기록규정 제1조", "위치": "제1조 ①", "원문": CONTRARY},
    }
    assert "최종 답 검증" not in result


@pytest.mark.parametrize("unit, verdict, quote", [
    (SUPPORTING_UNIT, "맞음", SUPPORTING_QUOTE),
    (OPPOSING_UNIT, "틀림", OPPOSING_QUOTE),
])
@pytest.mark.parametrize("duplicate", [False, True])
def test_one_sided_evidence_keeps_one_quote(monkeypatch, unit, verdict, quote, duplicate):
    units = [unit, unit] if duplicate else [unit]
    result = judge(monkeypatch, units, [unit[0]], statements=[CLAIM], check_options=True)
    assert result["보기별"][0]["원문 판정"] == {"판정": verdict, "근거 문장": quote}


def test_proviso_blocks_confirmation_even_with_an_opposing_article(monkeypatch):
    qualified = ("제1조", "①", "", CLAIM + " 다만, 임시 기록은 제외한다.")
    units = [qualified, OPPOSING_UNIT]
    result = judge(monkeypatch, units, ["제1조"], statements=[CLAIM], check_options=True)
    assert result["보기별"][0]["원문 판정"] == {
        "판정": "판단 불가", "근거 문장": SUPPORTING_QUOTE,
        "사유": "관련 문장은 있으나 진술 전체의 일치 또는 모순을 확인할 수 없음",
    }
    result = judge(monkeypatch, units, ["제1조", "제2조"], statements=[CLAIM], check_options=True)
    assert result["보기별"][0]["원문 판정"] == {"판정": "틀림", "근거 문장": OPPOSING_QUOTE}


def test_missing_article_has_no_evidence(monkeypatch):
    result = judge(monkeypatch, [], ["제1조"], statements=[CLAIM], selected_answer="①")
    assert result["보기별"][0]["원문 판정"] == {
        "판정": "판단 불가", "근거 문장": None, "사유": "대조할 원문 문장을 찾지 못함",
    }
    assert result["최종 답 검증"]["상태"] == "판단 불가"


def test_legacy_text_input_without_option_check(monkeypatch):
    units = [SUPPORTING_UNIT, OPPOSING_UNIT]
    articles = ["제1조", "제2조"]
    result = judge(monkeypatch, units, articles, statements="① " + CLAIM)
    assert result == judge(monkeypatch, units, articles, statements=[{"id": "①", "text": CLAIM}])
    row, = result["보기별"]
    assert row["id"] == "①"
    assert "원문 판정" not in row
    assert "최종 답 검증" not in result
