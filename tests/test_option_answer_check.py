from korean_tax_mcp import law, server


DAY = "20240501"


def test_meal_allowance_condition_is_checked_against_quoted_text(monkeypatch):
    sentence = "식사를 제공받지 아니하는 근로자에게 지급하는 식사대"
    monkeypatch.setattr(law, "_full_units", lambda *_: [("제12조", "", "3.", sentence)])
    result = server.judge_options(
        ["식사를 제공받는 근로자에게 지급하는 식사대", sentence],
        "소득세법", ["제12조"], DAY, selected_answer="1",
    )
    first, second = result["보기별"]
    assert first["원문 판정"] == {
        "판정": "틀림",
        "근거 문장": {"조": "소득세법 제12조", "위치": "제12조 3호", "원문": sentence},
    }
    assert second["원문 판정"]["판정"] == "맞음"
    assert result["최종 답 검증"]["상태"] == "불일치"


def test_selected_number_disagrees_with_wrong_deadline_option(monkeypatch):
    sentence = "신고기한은 3개월 이내로 한다."
    monkeypatch.setattr(law, "_full_units", lambda *_: [("제4조", "①", "", sentence)])
    for answer, expected in [("⑤", "불일치"), ("③", "일치")]:
        result = server.judge_options(
            ["③ 신고기한은 2개월 이내로 한다.", "⑤ " + sentence],
            "법인세법 시행령", ["제4조"], DAY, selected_answer=answer, answer_target="incorrect",
        )
        assert result["최종 답 검증"]["해당 보기"] == ["③"]
        assert result["최종 답 검증"]["상태"] == expected


def test_profit_definition_omitting_reserve_remains_undetermined(monkeypatch):
    sentence = "배당가능이익은 당기순이익에서 이익준비금을 차감한 금액으로 한다."
    monkeypatch.setattr(law, "_full_units", lambda *_: [("제86조의3", "①", "", sentence)])
    result = server.judge_options(
        ["배당가능이익은 당기순이익으로 한다."],
        "법인세법 시행령", ["제86조의3"], DAY, selected_answer="①",
    )
    check = result["보기별"][0]["원문 판정"]
    assert check["판정"] == "판단 불가"
    assert check["근거 문장"]["원문"] == sentence
    assert check["사유"]
    assert result["최종 답 검증"]["상태"] == "판단 불가"


def test_no_matching_sentence_returns_no_quote(monkeypatch):
    monkeypatch.setattr(law, "_full_units", lambda *_: [
        ("제18조", "", "", "해당 배당금은 익금에 산입한다."),
    ])
    result = server.judge_options(
        ["업무용 승용차 비용을 손금으로 처리한다."],
        "법인세법", ["제18조"], DAY, selected_answer="①",
    )
    check = result["보기별"][0]["원문 판정"]
    assert check == {"판정": "판단 불가", "근거 문장": None, "사유": "대조할 원문 문장을 찾지 못함"}
    assert result["최종 답 검증"]["상태"] == "판단 불가"


def test_specific_item_wins_over_general_asset_rule(monkeypatch):
    sentence = "휴대용 전화기와 개인용 컴퓨터는 장부에 계상한 경우 손금에 산입한다."
    statement = "대량으로 취득한 휴대용 전화기와 개인용 컴퓨터는 장부에 계상한 경우 손금에 산입한다."
    monkeypatch.setattr(law, "_full_units", lambda *_: [
        ("제31조", "④", "1.", "고유업무에 대량으로 보유하는 자산은 제외한다."),
        ("제31조", "⑥", "4.", sentence + " 다음 사업연도에도 같다."),
    ])
    result = server.judge_options(
        [statement], "법인세법 시행령", ["제31조"], DAY, check_options=True,
    )
    item = result["보기별"][0]
    assert item["근거"]["위치"] == "제31조 ⑥ 4호"
    assert item["원문 판정"]["근거 문장"]["원문"] == sentence
    assert item["원문 판정"]["판정"] == "판단 불가"
    assert "최종 답 검증" not in result


def test_missing_article_has_undetermined_rows(monkeypatch):
    monkeypatch.setattr(law, "_full_units", lambda *_: [])
    result = server.judge_options(
        ["해당 자산은 손금에 산입한다."], "법인세법 시행령", ["제31조"], DAY,
        check_options=True, selected_answer="①",
    )
    assert result["보기별"][0]["원문 판정"]["근거 문장"] is None
    assert result["최종 답 검증"]["상태"] == "판단 불가"
