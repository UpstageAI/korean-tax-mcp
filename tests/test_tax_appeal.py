import asyncio
import json

import pytest

from korean_tax_mcp.server import mcp


def _call(disposition="고지", **kwargs):
    args = {"disposition": disposition, "as_of": "2026-12-03", **kwargs}
    output = asyncio.run(mcp.call_tool("tax_appeal_path", args))
    return json.loads(output.content[0].text)


def _route(result, name):
    return next(row for row in result["경로"] if row["경로"] == name)


def test_tribunal_deadline_after_notice():
    result = _call(received_on="2026-10-05")
    route = _route(result, "심판청구")
    assert route["마지막 날"] == "2027-01-04"
    assert route["상태"] == "기한 내"
    assert any(basis["조문"] == "국세기본법 제68조①" for basis in route["근거"])


def test_deadlines_after_objection_decision():
    result = _call("경정청구 거부", received_on="2026-10-05",
                   stage="이의신청 결정 받음", decision_received_on="2026-11-02")
    assert [row["경로"] for row in result["경로"]] == ["심사청구", "심판청구", "행정소송"]
    for name in ("심사청구", "심판청구"):
        assert _route(result, name)["마지막 날"] == "2027-02-01"


@pytest.mark.parametrize(
    ("received_on", "deadline"),
    [
        ("2026-10-09", "2027-01-07"),  # 한글날 통지, 토요일이 제1일
        ("2026-10-10", "2027-01-08"),  # 토요일 통지, 일요일이 제1일
        ("2026-10-03", "2027-01-04"),  # 제90일인 신정부터 주말까지 연장
    ],
)
def test_tribunal_deadline_after_weekend_or_holiday_notice(received_on, deadline):
    result = _call(received_on=received_on, as_of=deadline)
    route = _route(result, "심판청구")
    assert route["기산사실일"] == received_on
    assert route["마지막 날"] == deadline
    assert route["상태"] == "기한 내"


def test_preassessment_deadline_and_consecutive_holidays():
    result = _call("과세예고 통지", received_on="2026-11-25", preassessment_excluded=False,
                   extra_holidays=["2026-12-28"])
    route = _route(result, "과세전적부심사")
    assert route["마지막 날"] == "2026-12-29"
    assert route["상태"] == "기한 내"


def test_deadline_expired():
    result = _call(received_on="2026-10-05", as_of="2027-01-05", nts_commissioner_case=False)
    for name in ("이의신청", "심사청구", "심판청구"):
        assert _route(result, name)["상태"] == "기한 지남"


def test_missing_notice_date():
    route = _route(_call(), "심사청구")
    assert route["상태"] == "판단 불가"
    assert route["마지막 날"] is None
    assert route["필요 사실"]


def test_litigation_exhaustion_and_deadline():
    before = _route(_call(received_on="2026-10-05"), "행정소송")
    assert before["상태"] == "전치 필요"
    assert before["마지막 날"] is None
    result = _call(stage="심판청구 결정 받음", decision_received_on="2026-12-01")
    assert len(result["경로"]) == 1
    assert _route(result, "행정소송")["마지막 날"] == "2027-03-02"


def test_registered_immediately_after_tribunal():
    tools = asyncio.run(mcp.list_tools())
    names = [tool.name for tool in tools]
    assert names.index("tax_appeal_path") == names.index("get_tribunal_decision") + 1
    assert tools[names.index("tax_appeal_path")].annotations.read_only_hint


@pytest.mark.parametrize(
    ("date_inputs", "field"),
    [
        pytest.param({"as_of": "2026-10-01"}, "기준일", id="as-of"),
        pytest.param({"received_on": "2026-10-01"}, "처분 수령일", id="received-on"),
        pytest.param(
            {"stage": "이의신청 결정 받음", "decision_received_on": "2026-10-01"},
            "결정 수령일",
            id="decision-received-on",
        ),
    ],
)
def test_unsupported_period_names_articles_to_check(date_inputs, field):
    result = _call(**date_inputs)
    assert result["상태"] == "지원 시기 밖"
    assert result["지원 시기 밖 날짜"] == {field: "2026-10-01"}
    assert result["지원 시작일"] == "2026-10-02"
    assert result["확인할 조"] == {
        "직접 심판청구": ["국세기본법 제68조제1항"],
        "이의신청 후 심판청구": ["국세기본법 제68조제2항", "국세기본법 제61조제2항"],
    }
    assert result["확인할 부칙"] == "국세기본법 부칙"
    assert result["경로"] == []
    assert result["마지막 날"] is None


@pytest.mark.parametrize(
    ("date_inputs", "expected_routes"),
    [
        pytest.param(
            {
                "as_of": "2026-10-02",
                "received_on": "2026-10-02",
                "stage": "이의신청 결정 받음",
                "decision_received_on": "2026-10-02",
            },
            [
                ("심사청구", "기한 내", "2026-12-31"),
                ("심판청구", "기한 내", "2026-12-31"),
                ("행정소송", "전치 필요", None),
            ],
            id="first-supported-day",
        ),
        pytest.param(
            {"received_on": "2026-10-05"},
            [
                ("이의신청", "판단 불가", "2027-01-04"),
                ("심사청구", "기한 내", "2027-01-04"),
                ("심판청구", "기한 내", "2027-01-04"),
                ("행정소송", "전치 필요", None),
            ],
            id="within-supported-period",
        ),
    ],
)
def test_supported_period_keeps_appeal_routes(date_inputs, expected_routes):
    result = _call(**date_inputs)
    assert "상태" not in result
    assert [
        (route["경로"], route["상태"], route["마지막 날"])
        for route in result["경로"]
    ] == expected_routes
