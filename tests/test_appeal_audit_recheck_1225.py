"""불복 경로·세무조사 절차를 조문 원문과 다시 대조해 고친 것."""
from korean_tax_mcp import _tax_audit_text, tax_appeal, tax_audit_procedure as audit

AS_OF = "2026-12-15"


def test_objection_decided_claim_does_not_cite_the_fourteen_day_rule():
    r = tax_appeal.appeal_path("고지", AS_OF, "2026-10-12", "이의신청 결정 받음", "2026-11-20", extra_holidays=[])
    cited = [x["조문"] for x in r["제출 특례"]]
    assert not any("제61조④" in c for c in cited) and "제2항" in r["제출 특례 안내"]
    r = tax_appeal.appeal_path("고지", AS_OF, "2026-11-20", extra_holidays=[])
    assert any("제61조④" in x["조문"] for x in r["제출 특례"])


def test_national_routes_carry_office_arrival_and_audit_board():
    r = tax_appeal.appeal_path("고지", AS_OF, "2026-11-20", extra_holidays=[], nts_commissioner_case=False)
    assert "입력된 때" in r["받은 날 안내"] and "제66조제1항" in r["접수처 안내"]["이의신청"]
    board = r["그 밖의 경로"][0]
    assert board["경로"] == "감사원 심사청구" and "180일" in board["기한"] and "제56조제5항" in board["효과"]
    assert "불변기간" in r["행정소송 안내"]
    r = tax_appeal.appeal_path("고지", AS_OF, "2026-10-12", "이의신청 결정 대기")
    assert "30일 이내" in r["결정기간 경과 안내"] and "제61조제2항제1호" in r["결정기간 경과 안내"]
    assert "그 밖의 경로" not in r
    r = tax_appeal.appeal_path("과세예고 통지", AS_OF, "2026-12-01", extra_holidays=[], preassessment_excluded=False)
    assert "국세청장에게 청구" in r["접수처 안내"]["과세전적부심사"] and "그 밖의 경로" not in r


def test_historical_notice_says_other_routes_exist():
    r = tax_appeal.appeal_path("고지", "2026-09-20", "2026-08-20", extra_holidays=[])
    assert [x["경로"] for x in r["경로"]] == ["심판청구"]
    assert "이의신청(국세청장이" in r["다른 경로 안내"]
    r = tax_appeal.appeal_path("고지", "2026-09-28", "2026-07-10", "이의신청 결정 받음", "2026-08-20", extra_holidays=[])
    assert [x["경로"] for x in r["경로"]] == ["심판청구"]
    assert "다시 이의신청을 할 수 없습니다" in r["다른 경로 안내"] and "제61조제2항" in r["다른 경로 안내"]
    assert "같은 처분에 이의신청" not in r["다른 경로 안내"]


def test_no_office_for_a_route_that_is_closed():
    r = tax_appeal.appeal_path("고지", AS_OF, "2026-11-20", extra_holidays=[], nts_commissioner_case=True)
    assert "이의신청" not in r["접수처 안내"]
    r = tax_appeal.appeal_path("과세예고 통지", AS_OF, "2026-12-01", extra_holidays=[], preassessment_excluded=True)
    assert "접수처 안내" not in r


def test_local_tax_lists_tribunal_and_suit():
    r = tax_appeal.local_objection("2026-12-15", "2026-11-20", jurisdiction="서울특별시 강남구", tax_scope="구세", tax_item="재산세",
                                   extra_holidays=[], special_case=False)
    routes = {x["경로"]: x for x in r["다른 경로"]}
    assert routes["심판청구(이의신청을 거치지 않음)"]["접수처"] == "조세심판원장"
    assert "거치지 않으면 제기할 수 없습니다" in routes["행정소송"]["전제"] and "감사원법에 따른 심사청구" in routes["행정소송"]["전제"]


def test_audit_text_and_also_check():
    assert "질병, 장기출장 등으로 세무조사가 곤란" in _tax_audit_text.DECREE_DELAY and "…" not in _tax_audit_text.DECREE_DELAY
    assert set(audit.ALSO_CHECK) == set(audit._CHECKS)
    assert "조세범칙조사" in audit.ALSO_CHECK["중복조사"][0] and "5일 전" in audit.ALSO_CHECK["연기"][1]
