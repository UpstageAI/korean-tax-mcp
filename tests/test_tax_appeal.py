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
def test_local_objection_at_prior_edition_and_after_verification(dates):
    result = _call(tax_system="지방세", local_jurisdiction="서울특별시", local_tax_item="취득세", **dates)
    if "2026-10-01" in dates.values():
        assert result["법령 시행본"] == {"시행일": "2026-02-05", "공포번호": "21326"}
        assert result["접수처"] == "서울특별시장"
        assert result["상태"] == "추가 사실 필요"
        assert result["마지막 날"] is None
        return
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
    result = _call(received_on=received_on, as_of="2026-12-21")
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
    result = _call("경정청구 거부", received_on="2026-08-11", as_of="2026-11-10",
                   nts_commissioner_case=False, extra_holidays=[])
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
        pytest.param({"as_of": "2026-06-01"}, "기준일", id="as-of"),
        pytest.param({"received_on": "2026-06-01"}, "처분 수령일", id="received-on"),
        pytest.param(
            {"stage": "이의신청 결정 받음", "decision_received_on": "2026-06-01"},
            "결정 수령일",
            id="decision-received-on",
        ),
    ],
)
def test_unsupported_period_names_articles_to_check(date_inputs, field):
    result = _call(**date_inputs)
    assert result["상태"] == "지원 시기 밖"
    assert result["지원 시기 밖 날짜"] == {field: "2026-06-01"}
    assert result["지원 시작일"] == "2026-07-01"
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


def test_prior_preassessment_requires_calendar_confirmation():
    result = _call("과세예고 통지", received_on="2026-10-01")
    route = _route(result, "과세전적부심사")
    assert result["법령 시행본"] == "2026-08-11"
    assert route["상태"] == "판단 불가"
    assert route["마지막 날"] is None
    assert route["변동 공휴일 확인 전 예상 마지막 날"] == "2026-11-02"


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


@pytest.mark.parametrize(("received", "edition", "seq", "deadline"), [
    ("2026-08-10", "2026-07-01", "280373", "2026-11-09"),
    ("2026-08-11", "2026-08-11", "288571", "2026-11-09"),
])
@pytest.mark.parametrize("kind", ["고지", "경정청구 거부"])
def test_historical_tribunal_on_both_sides_of_amendment(received, edition, seq, deadline, kind):
    args = dict(disposition=kind, received_on=received, extra_holidays=[])
    result = _call(as_of=deadline, **args)
    route = _route(result, "심판청구")
    assert result["법령 시행본"] == edition
    assert route["기산사실일"] == received
    assert (route["상태"], route["마지막 날"]) == ("기한 내", deadline)
    assert all(seq in row["링크"] for row in route["근거"])
    assert _route(_call(as_of="2026-11-10", **args), "심판청구")["상태"] == "기한 지남"


@pytest.mark.parametrize(("received", "edition", "deadline"), [
    ("2026-08-10", "2026-07-01", "2026-09-09"),
    ("2026-08-11", "2026-08-11", "2026-09-10"),
    ("2026-07-16", "2026-07-01", "2026-08-18"),
])
@pytest.mark.parametrize("kind", ["과세예고 통지", "세무조사 결과 서면통지"])
def test_historical_preassessment_uses_notice_item_and_calendar(kind, received, edition, deadline):
    result = _call(kind, as_of="2026-09-10", received_on=received, preassessment_excluded=False,
                   extra_holidays=[])
    route = _route(result, "과세전적부심사")
    assert result["법령 시행본"] == edition
    assert (route["기산사실일"], route["마지막 날"]) == (received, deadline)
    assert route["근거"][1]["조문"].endswith("제2호" if kind == "과세예고 통지" else "제1호")
    assert all(edition.replace("-", "") in row["링크"] for row in route["근거"])


def test_decision_after_amendment_restarts_tribunal_clock():
    result = _call(received_on="2026-08-10", stage="이의신청 결정 받음",
                   decision_received_on="2026-10-03", extra_holidays=[])
    route = _route(result, "심판청구")
    assert result["고지 수령일 시행본"] == "2026-07-01"
    assert result["법령 시행본"] == "2026-10-02"
    assert (route["기산사실일"], route["마지막 날"]) == ("2026-10-03", "2027-01-04")


@pytest.mark.parametrize(("received", "edition", "number", "deadline"), [
    ("2026-02-05", "2026-02-05", "21326", "2026-05-06"),
    ("2026-10-01", "2026-02-05", "21326", "2026-12-30"),
    ("2026-10-02", "2026-10-02", "22017", "2026-12-31"),
])
@pytest.mark.parametrize("kind", ["고지", "경정청구 거부"])
def test_local_deadline_and_authority_by_receipt(kind, received, edition, number, deadline):
    result = _call(kind, tax_system="지방세", local_jurisdiction="서울특별시", local_tax_item="취득세",
                   received_on=received, extra_holidays=[])
    assert result["법령 시행본"] == {"시행일": edition, "공포번호": number}
    assert (result["기산사실일"], result["기한 일수"], result["마지막 날"]) == (received, 90, deadline)
    assert result["접수처"] == "서울특별시장"
    if number == "21326":
        assert all("lsiSeq=283257" in row["링크"] for row in result["기한 근거"] + result["접수처 근거"])
        assert "제22017호" in result["부칙 근거"]["적용례"]


def test_local_before_first_verified_edition():
    result = _call(tax_system="지방세", received_on="2026-02-04", extra_holidays=[])
    assert result["상태"] == "미지원 시행본"
    assert result["마지막 날"] is result["법령 시행본"] is result["접수처"] is None


def test_local_unconfirmed_calendar_is_distinct_from_expiry():
    args = dict(tax_system="지방세", local_jurisdiction="서울특별시", local_tax_item="취득세",
                received_on="2026-06-26", as_of="2026-10-01")
    preliminary = _call(**args)
    assert (preliminary["상태"], preliminary["마지막 날"]) == ("추가 사실 필요", None)
    assert preliminary["변동 공휴일 확인 전 예상 마지막 날"] == "2026-09-28"
    confirmed = _call(**args, extra_holidays=[])
    assert (confirmed["상태"], confirmed["마지막 날"]) == ("기한 지남", "2026-09-28")


def test_deadline_uses_following_years_lunar_and_substitute_holidays():
    args = dict(received_on="2026-11-08", as_of="2026-12-03")
    assert _route(_call(**args), "심판청구")["마지막 날"] == "2027-02-10"
    local = _call(**args, tax_system="지방세", local_jurisdiction="서울특별시", local_tax_item="취득세",
                  extra_holidays=["2027-02-10"])
    assert local["마지막 날"] == "2027-02-11"


def test_rollover_into_year_without_calendar_does_not_declare_expiry():
    # 추가 휴일이 연이어 표의 마지막 해를 넘는 경우도 이월 단계마다 검사한다.
    first = date(2026, 12, 21) + timedelta(days=90)
    extra = [(first + timedelta(days=i)).isoformat() for i in range((date(2028, 1, 1) - first).days)]
    result = _call(received_on="2026-12-21", as_of="2026-12-21", extra_holidays=extra)
    route = _route(result, "심판청구")
    assert (route["상태"], route["마지막 날"]) == ("판단 불가", None)
    assert any("공휴일 자료가 미확인" in fact for fact in route["필요 사실"])


def test_historical_preassessment_leaves_edition_open_when_notice_date_is_unknown():
    result = _call("세무조사 결과 서면통지", as_of="2026-08-10", preassessment_excluded=False)
    assert result["법령 시행본"] is None
    assert result["상태"] == "판단 불가"
    assert result["경로"] == []
    assert any("수령일" in fact for fact in result["필요 사실"])


def test_expired_verification_points_to_preassessment_article():
    result = _call("과세예고 통지", received_on="2026-08-10", as_of="2026-12-22")
    assert result["법령 시행본"] is result["마지막 날"] is None
    assert result["상태"] == "판단 불가"
    assert all(word in result["이유"] for word in ("이후", "부칙"))
    assert all(word in result["다시 조회"] for word in ("제81조의15", "수령일", "2026-12-22"))

@pytest.mark.parametrize(("nominal", "last"), [
    ("2027-05-02", "2027-05-04"), ("2027-05-03", "2027-05-04"), ("2027-05-04", "2027-05-04"),
    ("2027-07-18", "2027-07-20"), ("2027-07-19", "2027-07-20"), ("2027-07-20", "2027-07-20"),
    ("2027-06-06", "2027-06-07"),  # 제3조제1항제1호에서 현충일은 제외
])
def test_2027_holiday_boundaries(nominal, last):
    # 우주항공청 2027년 월력요항의 연휴 문단과 제36290호 제3조제1항제1호.
    received = date.fromisoformat(nominal) - timedelta(days=90)
    assert tax_appeal._last_day(received, 90, set()) == date.fromisoformat(last)
    result = _call(received_on=received.isoformat(), as_of=nominal, extra_holidays=[])
    assert result["마지막 날"] is result["법령 시행본"] is None
    assert any("수령일" in fact and "부칙" in fact for fact in result["필요 사실"])


@pytest.mark.parametrize("received", ["2026-06-02", "2026-06-30"])
def test_june_unverified_text_withholds_deadline(received):
    result = _call(received_on=received, extra_holidays=[])
    assert result["경로"] == []
    assert result["상태"] == "판단 불가"
    assert result["법령 시행본"] is result["마지막 날"] is None
    assert "제21712호" in result["필요 사실"][0]
    assert "286425" in result["다시 조회"]


def test_july_split_effective_date_and_notice_quote():
    result = _call(received_on="2026-07-01", as_of="2026-07-01", extra_holidays=[])
    assert result["법령 시행본"] == result["기준일 시행본"] == "2026-07-01"
    assert result["공포번호"] == "제21212호"
    assert "2026년 7월 1일부터 시행" in result["부칙 근거"][0]["원문 발췌"]
    route = _route(result, "심판청구")
    assert route["마지막 날"] == "2026-09-29"
    assert "90일 이내에" in route["근거"][0]["원문 발췌"]


def test_local_prior_edition_holiday_name():
    result = _call(tax_system="지방세", received_on="2026-03-01", extra_holidays=[])
    assert "제24조(기한의 특례)" in result["부칙 근거"]["원문 위치"]
    assert "「노동절 제정에 관한 법률」에 따른 노동절" in result["기한 근거"][2]["원문 발췌"]
    assert "lsiSeq=283257" in result["부칙 근거"]["제24조 원문"]


def test_tool_calendar_argument_and_result():
    tool = next(t for t in asyncio.run(mcp.list_tools()) if t.name == "tax_appeal_path")
    description = tool.description
    assert all(s in description for s in ("2026-07-01", "2026-08-11", "2026-02-05", "과세전적부심사"))
    arg = tool.input_schema["properties"]["extra_holidays"]
    assert arg["default"] is None
    assert all(s in arg["description"] for s in ("추가 휴일", "생략", "예상일", "[]"))
    args = dict(received_on="2026-08-11", as_of="2026-11-10")
    pending = _route(_call(**args), "심판청구")
    assert pending["마지막 날"] is None
    assert pending["변동 공휴일 확인 전 예상 마지막 날"] == "2026-11-09"
    assert "기본표 외" in pending["필요 사실"][0]
    assert _route(_call(**args, extra_holidays=[]), "심판청구")["마지막 날"] == "2026-11-09"
    assert _route(_call(**args, extra_holidays=["2026-11-09"]), "심판청구")["마지막 날"] == "2026-11-10"


def test_historical_exclusion_must_be_checked_before_confirming_deadline():
    result = _call("과세예고 통지", received_on="2026-08-11", extra_holidays=[])
    route = _route(result, "과세전적부심사")
    assert route["상태"] == "판단 불가"
    assert route["마지막 날"] is None
    assert any("제외 여부" in fact for fact in route["필요 사실"])


@pytest.mark.parametrize("as_of", ["2026-12-22", "2027-01-05", "2028-02-01"])
def test_unverified_as_of_with_verified_receipt(as_of):
    result = _call(received_on="2026-10-05", as_of=as_of, extra_holidays=[])
    assert result["확인 기준일"] == "2026-12-21"
    assert result["경로"] == [] and result["상태"] == "판단 불가"
    assert result["마지막 날"] is result["법령 시행본"] is None
    assert as_of in result["다시 조회"] and "부칙" in result["다시 조회"]


@pytest.mark.parametrize(("nominal", "last"), [
    ("2026-04-30", "2026-04-30"), ("2026-05-01", "2026-05-04"), ("2026-05-02", "2026-05-04"),
    ("2026-05-10", "2026-05-11"), ("2026-05-11", "2026-05-11"), ("2026-05-12", "2026-05-12"),
    ("2026-07-16", "2026-07-16"), ("2026-07-17", "2026-07-20"), ("2026-07-18", "2026-07-20"),
])
def test_calendar_at_split_commencement(nominal, last):
    # 제36290호 부칙 본문(5월 1일)·단서(5월 11일). 국경일 규정 시행일 자체는 평일이다.
    receipt = date.fromisoformat(nominal) - timedelta(days=30)
    assert tax_appeal._last_day(receipt, 30, set()) == date.fromisoformat(last)


@pytest.mark.parametrize("as_of,status", [("2026-11-02", "기한 내"), ("2026-11-03", "판단 불가")])
def test_unchecked_calendar_can_only_push_the_deadline_later(as_of, status):
    """공휴일을 더하면 마지막 날은 늦어지기만 한다 — 예상 마지막 날(2026-11-02)까지는 확인 전에도 기한 안."""
    route = _route(_call("과세예고 통지", received_on="2026-10-01", as_of=as_of, preassessment_excluded=False), "과세전적부심사")
    assert route["변동 공휴일 확인 전 예상 마지막 날"] == "2026-11-02"
    assert route["상태"] == status and route["마지막 날"] is None
