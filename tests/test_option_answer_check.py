import json
from copy import deepcopy
from pathlib import Path
from urllib.parse import quote

import pytest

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


@pytest.fixture
def option_source(monkeypatch):
    fixture = Path(__file__).parent / "fixtures" / "vat_46_raw.json"
    current = json.loads(fixture.read_text(encoding="utf-8"))["법령"]
    current_unit = current["조문"]["조문단위"][1]
    first_paragraph = current_unit["항"][0]
    first_item, _, third_item = first_paragraph["호"]
    old_day, current_day = "20260101", "20260102"
    name = current["기본정보"]["법령명_한글"]
    old = deepcopy(current)
    old["기본정보"]["시행일자"] = old_day
    del old["조문"]["조문단위"][1]["항"][0]["호"][2]
    # 연혁 번호와 이전 시행본 구성은 조회 동작을 재현하는 테스트 값이다.
    payloads = {("100", old_day): old, ("200", current_day): current}
    versions = [{"법령명한글": name, "법령일련번호": mst, "시행일자": day} for mst, day in payloads]
    calls = []

    def get(path, query):
        if path == "lawSearch.do":
            calls.append("search")
            return {"LawSearch": {"law": versions if f"query={quote(name)}" in query else []}}
        for (mst, day), payload in payloads.items():
            if (path, query) == ("lawService.do", f"target=eflaw&MST={mst}&efYd={day}"):
                calls.append((mst, day))
                return {"법령": payload}
        pytest.fail("픽스처에 없는 법령 요청")

    def unexpected(*args, **kwargs):
        pytest.fail("원문 모드에서 외부 전송 또는 자동 판정 시도")

    monkeypatch.setattr(law, "_get", get)
    monkeypatch.setattr(law.net, "request", unexpected)
    monkeypatch.setattr(law.urllib.request, "urlopen", unexpected)
    monkeypatch.setattr(server.claims, "judge", unexpected)
    law.clear_caches()

    args = {
        "mode": "evidence",
        "as_of": current_day,
        "statements": [
            {"id": "ㄴ", "text": "공제금액에는 연간 한도가 적용된다."},
            {"id": "ㄱ", "text": "사업자 요건에는 제외되는 사업자가 있다."},
        ],
        "references": {
            "ㄴ": [{"law_name": name, "article": "제46조 제1항 제3호"}],
            "ㄱ": [{"law_name": name, "article": "제46조 제1항 제1호"}],
        },
    }
    head = [current_unit["조문내용"], first_paragraph["항내용"]]
    expected = {
        code: "\n".join([*head, item["호내용"], *(mok["목내용"] for mok in item["목"])])
        for code, item in [("ㄴ", third_item), ("ㄱ", first_item)]
    }
    yield args, calls, expected, first_item
    law.clear_caches()


def test_option_evidence_preserves_source_context_without_verdict(option_source):
    args, calls, expected, _ = option_source
    result = server.judge_options(**args)
    assert [row["id"] for row in result["보기별"]] == ["ㄴ", "ㄱ"]
    for row, statement in zip(result["보기별"], args["statements"]):
        assert row["text"] == statement["text"]
        assert row["판정"] is None
        assert row["상태"] == "원문 확인"
        ref = args["references"][row["id"]][0]
        assert row["근거"] == [{
            "법령": ref["law_name"], "위치": ref["article"], "원문": expected[row["id"]],
            "적용 시행일": "20260102", "시행본": "200",
            "출처": "https://www.law.go.kr/lsInfoP.do?efYd=20260102&lsiSeq=200",
        }]
    assert "한도로 하되" in result["보기별"][0]["근거"][0]["원문"]
    assert "개인사업자는 제외한다" in result["보기별"][1]["근거"][0]["원문"]
    assert calls == ["search", ("200", "20260102")]


def test_option_evidence_returns_partial_when_reference_is_unverified(option_source, monkeypatch):
    args, _, expected, first_item = option_source
    first_item["목"][0]["목내용"] *= 100
    args["statements"].extend([
        {"id": "ㄷ", "text": "별도 법령의 적용을 받는다."},
        {"id": "ㄹ", "text": "같은 법령의 조문에 다른 요건이 있다."},
    ])
    failed = {**args["references"]["ㄴ"][0], "law_name": "미조회 법령"}
    missing = {**args["references"]["ㄴ"][0], "article": "제46조 제1항 제99호"}
    args["references"]["ㄷ"] = [failed]
    args["references"]["ㄹ"] = [args["references"]["ㄴ"][0], missing]
    select_version = law.evidence_version

    def lookup(name, as_of):
        if name == failed["law_name"]:
            raise TimeoutError
        return select_version(name, as_of)

    monkeypatch.setattr(law, "evidence_version", lookup)
    success, clipped, failed_row, mixed = server.judge_options(**args)["보기별"]
    assert success["상태"] == "원문 확인"
    assert success["근거"][0]["원문"] == expected["ㄴ"]
    for row in (clipped, failed_row, mixed):
        assert row["상태"] == "원문 미확인"
        assert row["판정"] is None
    assert clipped["근거"] == failed_row["근거"] == []
    assert clipped["미확인 참조"] == [{**args["references"]["ㄱ"][0], "사유": "잘림"}]
    assert failed_row["미확인 참조"] == [failed]
    assert mixed["미확인 참조"] == [missing]
    assert mixed["근거"] == success["근거"]


def test_option_evidence_counts_unicode_characters_per_statement(option_source, monkeypatch):
    args, _, _, _ = option_source
    first = args["references"]["ㄴ"][0]
    second = args["references"]["ㄱ"][0]
    args["references"]["ㄴ"] = [first, second]
    excerpts = {first["article"]: "가" * 12000, second["article"]: "나"}
    monkeypatch.setattr(law, "evidence_excerpt", lambda units, article: excerpts[article])

    full, fresh = server.judge_options(**args)["보기별"]
    assert full["상태"] == "원문 미확인"
    assert [item["원문"] for item in full["근거"]] == [excerpts[first["article"]]]
    assert full["미확인 참조"] == [{**second, "사유": "잘림"}]
    assert fresh["상태"] == "원문 확인"
    assert [item["원문"] for item in fresh["근거"]] == [excerpts[second["article"]]]


def test_option_evidence_validates_date_and_keeps_version_pinned(option_source, monkeypatch):
    args, calls, expected, _ = option_source
    select = law.version_row
    selections = []

    def select_once(name, day):
        selections.append(day)
        return select(name, day)

    monkeypatch.setattr(law, "version_row", select_once)
    undated = {key: value for key, value in args.items() if key != "as_of"}
    assert "error" in server.judge_options(**undated)
    for day in (" ", "20260230", "2026-01"):
        assert "error" in server.judge_options(**{**args, "as_of": day})
    assert calls == []
    assert selections == []

    before, after = [
        server.judge_options(**{**args, "as_of": day})["보기별"]
        for day in ("20260101", "2026-01-02")
    ]
    assert before[0]["상태"] == "원문 미확인"
    for rows, mst, day in ((before, "100", "20260101"), (after, "200", "20260102")):
        evidence = rows[1]["근거"][0]
        assert evidence["원문"] == expected["ㄱ"]
        assert (evidence["시행본"], evidence["적용 시행일"]) == (mst, day)
        assert evidence["출처"].endswith(f"efYd={day}&lsiSeq={mst}")
    assert after[0]["근거"][0]["원문"] == expected["ㄴ"]
    assert selections == ["20260101", "20260102"]
    assert calls == ["search", ("100", "20260101"), ("200", "20260102")]


def test_option_evidence_rejects_ambiguous_ids_and_legacy_flags(option_source):
    args, calls, _, _ = option_source
    first = args["statements"][0]
    changes = [
        {"statements": [first, {**first, "text": "다른 진술이다."}]},
        {"statements": [{**first, "text": "ㄱ, ㄴ"}]},
        {"statements": [{**first, "text": "②"}]},
        {"references": {**args["references"], "ㄹ": args["references"]["ㄴ"]}},
        {"check_options": True},
        {"also_decree": False},
        {"selected_answer": "ㄴ"},
        {"answer_target": "correct"},
    ]
    for change in changes:
        assert "error" in server.judge_options(**{**args, **change})
    assert calls == []


def test_option_evidence_exposes_final_answer_checks_over_mcp(option_source):
    import asyncio

    from mcp import Client

    args, _, expected, _ = option_source

    async def run():
        async with Client(server.mcp) as client:
            auto_args = {
                **args, "mode": "auto", "law_name": "부가가치세법", "articles": ["제46조"],
            }
            auto_response = await client.call_tool("judge_options", auto_args)
            assert not auto_response.is_error
            assert json.loads(auto_response.content[0].text) == {
                "error": "references는 원문 모드에서 사용하세요",
            }
            response = await client.call_tool("judge_options", {**args, "lang": "en"})
            assert not response.is_error
            return client.instructions, json.loads(response.content[0].text)

    instructions, result = asyncio.run(run())
    assert "judge_options 원문 모드" not in instructions
    assert "답변 직전에 응답 끝 확인 목록을 따르세요" not in instructions
    assert result["보기별"][0]["근거"][0]["원문"] == expected["ㄴ"]
    assert list(result)[-1] == "final_checklist"
    direction, combination, agreement, missing = result["final_checklist"]
    assert "옳은 것" in direction and "틀린 것" in direction
    assert "조합" in combination and "개수" in combination
    assert "설명" in agreement and "최종 선택" in agreement
    assert "원문 미확인" in missing and "다시 찾고" in missing
