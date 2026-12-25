"""기준일(2026-12-25): 경정청구 기한의 휴일 신고기한, '말일로 다시 조회' 안내."""
from datetime import date

from korean_tax_mcp import correction_claim, timing_rules
from korean_tax_mcp import server


def _claim(deadline, **kw):
    return correction_claim.assess("부가가치세", deadline, "기한 내", "과다 신고",
                                   as_of=date(2025, 7, 1), additional_holidays=[], **kw)


def test_saturday_filing_deadline_is_rolled_before_counting_five_years():
    # 2020년 제1기 부가가치세: 7.25.(토) → 법정신고기한 7.27.(월)(국세기본법 제5조제1항)
    # 그 다음 날부터 5년 = 2025.7.27.(일) → 청구 마감 7.28.(월)
    r = _claim(date(2020, 7, 25))
    assert r["달력상 말일"] == "2025-07-27" and r["청구 마감일"] == "2025-07-28"
    assert "2020-07-27" in r["신고기한 보정"] and "제5조제1항" in r["신고기한 보정"]


def test_rolled_and_calendar_deadline_give_the_same_answer():
    a, b = _claim(date(2020, 7, 25)), _claim(date(2020, 7, 27))
    assert a["청구 마감일"] == b["청구 마감일"] and "신고기한 보정" not in b


def test_weekday_filing_deadline_is_unchanged():
    r = _claim(date(2021, 7, 26))   # 월요일
    assert "신고기한 보정" not in r and r["달력상 말일"] == "2026-07-26"


def test_holiday_given_by_caller_rolls_the_filing_deadline():
    r = correction_claim.assess("법인세", date(2021, 3, 31), "기한 내", "과다 신고",
                                as_of=date(2025, 7, 1), additional_holidays=[date(2021, 3, 31)])
    assert "2021-04-01" in r["신고기한 보정"] and r["달력상 말일"] == "2026-04-01"


def test_timing_rules_warning_does_not_push_year_end():
    w = timing_rules.lookup("부가")["주의"]
    assert "말일" not in w and "사건일" in w and "과세기간 종료일" in w


def test_law_article_guidance_names_event_date_before_period_end():
    assert "말일" not in server._AS_OF_PICK
    assert server._AS_OF_PICK.index("사건일") < server._AS_OF_PICK.index("과세기간 종료일")
    doc = server.law_article.__doc__ if hasattr(server.law_article, "__doc__") else ""
    assert "그 기간 말일" not in (doc or "")


def test_adjustment_note_has_an_english_key():
    import asyncio, json
    from korean_tax_mcp.server import mcp
    r = asyncio.run(mcp.call_tool("correction_claim_deadline", {"tax": "부가가치세", "filing_deadline": "2020-07-25", "filing": "기한 내", "reason": "과다 신고", "lang": "en"}))
    body = json.loads(r.content[0].text)
    assert "2020-07-27" in body["filing_deadline_adjusted"] and "신고기한 보정" not in body
