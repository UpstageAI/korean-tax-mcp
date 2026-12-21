import asyncio
import json
from datetime import date, timedelta
from pathlib import Path

import pytest

from korean_tax_mcp import tax_appeal
from korean_tax_mcp.server import mcp


def _call(disposition="고지", **kwargs):
    args = {"disposition": disposition, "as_of": "2026-12-03", **kwargs}
    output = asyncio.run(mcp.call_tool("tax_appeal_path", args))
    return json.loads(output.content[0].text)


def _route(result, name):
    return next(row for row in result["경로"] if row["경로"] == name)


@pytest.mark.parametrize(
    ("jurisdiction", "scope", "tax_item", "authority"),
    [
        ("서울특별시", None, "취득세", "서울특별시장"),
        ("경기도", "도세", "취득세", "경기도지사"),
        ("세종특별자치시", "특별자치시세", "취득세", "세종특별자치시장"),
        ("서울특별시 강남구", "구세", "재산세", "서울특별시 강남구청장"),
        ("성남시", "시세", "재산세", "성남시장"),
        ("경기도 성남시", "시세", "재산세", "성남시장"),
        ("양평군", "군세", "재산세", "양평군수"),
        ("경기도 양평군", "군세", "재산세", "양평군수"),
    ],
)
def test_local_objection_returns_filing_authority_and_deadline(jurisdiction, scope, tax_item, authority):
    result = _call(
        tax_system="지방세", local_jurisdiction=jurisdiction, local_tax_scope=scope,
        local_tax_item=tax_item, received_on="2026-10-03", extra_holidays=[],
    )
    fixture_path = Path(__file__).with_name("fixtures") / "local_objection_law_articles.json"
    fixture = json.loads(fixture_path.read_text(encoding="utf-8"))
    assert result["법령 시행본"] == {"시행일": "2026-10-02", "공포번호": fixture["공포번호"]}
    assert result["접수처"] == authority
    assert result["기한 일수"] == 90
    assert result["마지막 날"] == "2027-01-04"
    assert result["상태"] == "기한 내"
    assert result["접수처 근거"][0]["원문 발췌"] == fixture["조문"]["90"]["조문내용"]
    deadline, calculation, rollover = result["기한 근거"]
    assert deadline["원문 발췌"] in fixture["조문"]["90"]["조문내용"]
    assert calculation["원문 발췌"] == fixture["조문"]["23"]["조문내용"]
    paragraph = fixture["조문"]["24"]["항"][0]
    assert rollover["원문 발췌"].splitlines() == [
        paragraph["항내용"], *(item["호내용"] for item in paragraph["호"]),
    ]
    if scope is None:
        assert result["접수처 근거"][1]["조문"] == "지방세기본법 제8조제1항제1호가목"


def test_local_objection_requests_missing_authority_facts():
    result = _call(tax_system="지방세", local_tax_item="취득세", received_on="2026-10-03", extra_holidays=[])
    assert result["접수처"] is None
    assert result["마지막 날"] == "2027-01-04"
    assert result["상태"] == "추가 사실 필요"
    assert any("지방자치단체" in fact and "세목 구분" in fact for fact in result["필요 사실"])


@pytest.mark.parametrize("dates", [
    {"as_of": "2026-10-01"}, {"as_of": "2026-12-22"}, {"received_on": "2026-10-01"},
])
def test_local_objection_leaves_values_empty_for_unverified_edition(dates):
    result = _call(tax_system="지방세", local_jurisdiction="서울특별시", local_tax_item="취득세", **dates)
    assert result["상태"] == "미지원 시행본"
    assert result["접수처"] is result["마지막 날"] is result["법령 시행본"] is None
    assert "부칙" in result["이유"]


@pytest.mark.parametrize("day", ["2026-12-02", "2026-12-03", "2026-12-04", "2026-12-21"])
def test_local_objection_verified_through_review_date(day):
    result = _call(as_of=day, tax_system="지방세", local_jurisdiction="서울특별시",
                   local_tax_item="취득세", received_on="2026-10-03", extra_holidays=[])
    assert result["확인 기준일"] >= "2026-12-21"
    assert result["법령 시행본"] == {"시행일": "2026-10-02", "공포번호": "22017"}
    assert (result["상태"], result["접수처"], result["마지막 날"]) == ("기한 내", "서울특별시장", "2027-01-04")


@pytest.mark.parametrize(("args", "status", "law"), [
    ({"tax_system": "지방세", "local_jurisdiction": "서울특별시", "local_tax_item": "취득세",
      "received_on": "2026-10-03"}, "미지원 시행본", "지방세기본법"),
    ({"received_on": "2026-10-01"}, "판단 불가", "국세기본법"),
])
def test_appeal_after_verification_explains_how_to_check(args, status, law):
    verified = _call(**args, as_of="2026-12-21")["확인 기준일"]
    day = (date.fromisoformat(verified) + timedelta(days=1)).isoformat()
    result = _call(**args, as_of=day, extra_holidays=[])
    assert result["확인 기준일"] == verified
    assert result["상태"] == status
    assert result["마지막 날"] is result["법령 시행본"] is None
    if law == "지방세기본법":
        assert result["접수처"] is None
    else:
        assert result["경로"] == []
    assert "이후" in result["이유"] and "부칙" in result["이유"]
    assert all(word in result["다시 조회"] for word in (day, law, "수령일", "부칙"))


def test_local_objection_checks_variable_holidays_before_confirming_deadline():
    args = dict(tax_system="지방세", local_jurisdiction="서울특별시", local_tax_item="취득세", received_on="2026-10-03")
    preliminary = _call(**args)
    assert preliminary["마지막 날"] is None
    assert preliminary["변동 공휴일 확인 전 예상 마지막 날"] == "2027-01-04"
    assert _call(**args, extra_holidays=["2027-01-04"])["마지막 날"] == "2027-01-05"


def test_national_appeal_call_keeps_existing_response():
    implicit = _call(received_on="2026-10-05", nts_commissioner_case=False)
    assert implicit == _call(received_on="2026-10-05", nts_commissioner_case=False, tax_system="국세")
    assert implicit == tax_appeal.appeal_path(
        "고지", "2026-12-03", "2026-10-05", nts_commissioner_case=False,
    )
    assert _route(implicit, "이의신청")["마지막 날"] == "2027-01-04"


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
        pytest.param({"as_of": "2026-08-10"}, "기준일", id="as-of"),
        pytest.param({"received_on": "2026-08-10"}, "처분 수령일", id="received-on"),
        pytest.param(
            {"stage": "이의신청 결정 받음", "decision_received_on": "2026-08-10"},
            "결정 수령일",
            id="decision-received-on",
        ),
    ],
)
def test_unsupported_period_names_articles_to_check(date_inputs, field):
    result = _call(**date_inputs)
    assert result["상태"] == "지원 시기 밖"
    assert result["지원 시기 밖 날짜"] == {field: "2026-08-10"}
    assert result["지원 시작일"] == "2026-08-11"
    assert result["법령 시행본"] is None
    assert result["확인할 조"] == {
        "직접 심판청구": ["국세기본법 제68조제1항"],
        "이의신청 후 심판청구": ["국세기본법 제68조제2항", "국세기본법 제61조제2항"],
    }
    assert result["확인할 부칙"] == "국세기본법 부칙"
    assert result["경로"] == []
    assert result["마지막 날"] is None


@pytest.mark.parametrize(("received", "today", "deadline", "status"), [
    ("2026-08-11", "2026-08-11", "2026-11-09", "기한 내"),
    ("2026-08-11", "2026-11-09", "2026-11-09", "기한 내"),
    ("2026-08-11", "2026-11-10", "2026-11-09", "기한 지남"),
    ("2026-10-01", "2026-10-01", "2026-12-30", "기한 내"),
    ("2026-10-01", "2026-12-03", "2026-12-30", "기한 내"),
    ("2026-10-01", "2026-12-17", "2026-12-30", "기한 내"),
    ("2026-10-01", "2026-12-18", "2026-12-30", "기한 내"),
    ("2026-10-01", "2026-12-19", "2026-12-30", "기한 내"),
    ("2026-10-01", "2026-12-21", "2026-12-30", "기한 내"),
])
def test_prior_notice_uses_receipt_edition(received, today, deadline, status):
    result = _call(received_on=received, as_of=today, extra_holidays=[])
    route, = result["경로"]
    assert (route["경로"], route["기산사실일"], route["기한 일수"]) == ("심판청구", received, 90)
    assert (route["마지막 날"], route["상태"]) == (deadline, status)
    assert result["법령 시행본"] == "2026-08-11"
    assert result["공포번호"] == "제21860호"
    assert result["기준일 시행본"] == ("2026-08-11" if today < "2026-10-02" else "2026-10-02")
    basis, = route["근거"]
    assert basis["조문"] == "국세기본법 제68조제1항"
    assert basis["원문 발췌"] in "심판청구는 해당 처분이 있음을 안 날(처분의 통지를 받은 때에는 그 받은 날)부터 90일 이내에 제기하여야 한다."
    assert "90일" in basis["원문 발췌"]
    assert basis["링크"].endswith("efYd=20260811&lsiSeq=288571")
    delivery, = result["송달 근거"]
    assert delivery["조문"] == "국세기본법 제12조제1항"
    assert "도달한 때부터" in delivery["원문 발췌"]
    assert delivery["링크"] == basis["링크"]
    assert [row["조문"] for row in result["기간 계산 근거"]] == [
        "국세기본법 제4조", "국세기본법 제5조제1항", "민법 제157조",
    ]
    assert [row["원문 발췌"] for row in result["부칙 근거"]] == [
        "이 법은 공포한 날부터 시행한다.", "이 법은 2026년 10월 2일부터 시행한다.",
    ]


@pytest.mark.parametrize(("decision", "edition", "deadline"), [
    ("2026-10-01", "2026-08-11", "2026-12-30"),
    ("2026-10-02", "2026-10-02", "2026-12-31"),
])
def test_prior_objection_uses_decision_receipt(decision, edition, deadline):
    result = _call(received_on="2026-09-14", stage="이의신청 결정 받음",
                   decision_received_on=decision, extra_holidays=[])
    route = _route(result, "심판청구")
    assert (route["기산사실일"], route["마지막 날"]) == (decision, deadline)
    assert result["고지 수령일 시행본"] == "2026-08-11"
    assert result["법령 시행본"] == edition
    assert [row["조문"] for row in route["근거"]] == ["국세기본법 제68조제2항", "국세기본법 제61조제2항"]
    assert all(edition.replace("-", "") in row["링크"] for row in route["근거"])


def test_prior_notice_rolls_over_confirmed_holidays():
    # 9월 27~30일 4일 + 10월 31일 + 11월 30일 + 12월 25일 = 90일.
    args = {"received_on": "2026-09-26", "as_of": "2026-10-01"}
    preliminary = _route(_call(**args), "심판청구")
    assert preliminary["마지막 날"] is None
    assert preliminary["변동 공휴일 확인 전 예상 마지막 날"] == "2026-12-28"
    assert _route(_call(**args, extra_holidays=[]), "심판청구")["마지막 날"] == "2026-12-28"
    result = _call(**args, extra_holidays=["2026-12-28"])
    assert _route(result, "심판청구")["마지막 날"] == "2026-12-29"


@pytest.mark.parametrize(("dates", "fact"), [
    ({"as_of": "2026-10-01"}, "고지 통지 수령일"),
    ({"received_on": "2026-09-01", "stage": "이의신청 결정 받음"}, "결정 통지 수령일"),
    ({"as_of": "2026-09-01", "received_on": "2026-09-02"}, "실제 통지일"),
    ({"received_on": "2026-10-01", "decision_received_on": "2026-09-30",
      "stage": "이의신청 결정 받음"}, "통지 순서"),
    ({"received_on": "2026-09-01", "decision_received_on": "2026-09-20"}, "절차 종류"),
    ({"received_on": "2026-09-01", "special_case": True}, "특례"),
    ({"received_on": "2026-09-01", "as_of": "2027-06-01"}, "시행본·부칙"),
])
def test_prior_notice_with_unverified_facts_leaves_deadline_empty(dates, fact):
    result = _call(**dates)
    assert result["상태"] == "판단 불가"
    assert result["법령 시행본"] is result["마지막 날"] is None
    assert result["경로"] == []
    assert any(fact in needed for needed in result["필요 사실"])


def test_prior_preassessment_keeps_original_support_boundary():
    result = _call("과세예고 통지", received_on="2026-10-01")
    assert result["상태"] == "지원 시기 밖"
    assert result["지원 시작일"] == "2026-10-02"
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


def test_preassessment_notice_cites_verified_item():
    article = json.loads(
        (Path(__file__).parent / "fixtures" / "preassessment_law_articles.json").read_text(
            encoding="utf-8"
        )
    )
    unit = article["조문단위"]
    paragraph, = (row for row in unit["항"] if row["항번호"] == "②")
    for disposition, notice_text in (
        ("과세예고 통지", "제1항 각 호에 따른 과세예고통지"),
        ("세무조사 결과 서면통지", "제81조의12에 따른 세무조사 결과에 대한 서면통지"),
    ):
        item, = (row for row in paragraph["호"] if row["호내용"].partition(". ")[2] == notice_text)
        number = item["호번호"].rstrip(".")
        result = _call(disposition)
        assert result["법령 시행본"].replace("-", "") == article["시행일자"]
        article_no = f'제{unit["조문번호"]}조의{unit["조문가지번호"]}'
        assert _route(result, "과세전적부심사")["근거"][1] == {
            "조문": f'{article["법령명"]} {article_no}제2항제{number}호',
            "원문 발췌": item["호내용"],
            "링크": f'https://www.law.go.kr/법령/{article["법령명"]}/{article_no}',
        }


def test_preassessment_notice_omits_item_without_source(monkeypatch):
    monkeypatch.setitem(tax_appeal.PREASSESSMENT_NOTICE_ITEMS, "과세예고 통지", ("2", ""))
    basis = _route(_call("과세예고 통지"), "과세전적부심사")["근거"][1]
    assert basis["조문"] == "국세기본법 제81조의15제2항"
    assert basis["원문 발췌"] == "원문 확인 필요"


def test_preassessment_notice_item_keeps_deadline_and_period_basis():
    for disposition in ("과세예고 통지", "세무조사 결과 서면통지"):
        result = _call(disposition, received_on="2026-11-01", as_of="2026-12-01",
                       preassessment_excluded=False)
        route = _route(result, "과세전적부심사")
        assert route["기산사실일"] == "2026-11-01"
        assert route["마지막 날"] == "2026-12-01"
        assert route["상태"] == "기한 내"
        assert route["근거"][0] == {
            "조문": "국세기본법 제81조의15②",
            "원문 발췌": "통지를 받은 날부터 30일 이내에",
            "링크": "https://www.law.go.kr/법령/국세기본법/제81조의15",
        }
