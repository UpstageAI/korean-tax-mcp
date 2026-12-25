"""명의신탁 증여의제 안내를 조문 원문과 다시 대조해 고친 것 — 신고기한의 휴일 넘김, 주주명부 없는 법인의 증여일, 제척기간 안내."""
import datetime

from korean_tax_mcp import nominee_trust as N


def test_due_date_moves_past_a_weekend():
    # 2022-04-01 명의개서 → 달력상 말일 2022-07-31(일) → 법정신고기한 2022-08-01(국세기본법 제5조①)
    r = N.guide("타인명의", "비상장주식", "2022-04-01")["부과제척기간"]
    assert r["법정신고기한"].startswith("2022-08-01") and r["달력상 말일"].startswith("2022-07-31")
    assert r["기산일"] == "2022-08-02" and "2022-08-02" in r["부과제척기간"]
    assert "휴일 확인" not in r


def test_due_date_on_a_working_day_stays():
    r = N.guide("타인명의", "비상장주식", "2019-03-15")["부과제척기간"]
    assert r["법정신고기한"].startswith("2019-06-30") is False      # 2019-06-30은 일요일
    assert r["법정신고기한"].startswith("2019-07-01")
    r = N.guide("타인명의", "비상장주식", "2021-03-15")["부과제척기간"]
    assert r["법정신고기한"].startswith("2021-06-30") and "달력상 말일" not in r
    assert N.due_date(datetime.date(2019, 11, 5)).isoformat() == "2020-02-29"     # 달력상 말일 계산은 그대로


def test_unrolled_deadline_uses_fixed_and_given_holidays():
    # 명의개서 해태는 늘 1.1. 의제 → 4.30. 2022-04-30(토) → 5.1.(일·노동절) → 5.2.
    r = N.guide("명의개서해태", "비상장주식", acquisition_date="2020-03-10")["부과제척기간"]
    assert r["법정신고기한"].startswith("2022-05-02")
    # 2023-09-30(토) → 10.1.(일) → 10.2.(임시공휴일) → 10.3.(개천절) → 10.4.
    r = N.guide("타인명의", "비상장주식", "2023-06-10")["부과제척기간"]
    assert r["법정신고기한"].startswith("2023-10-04") and r["기산일"] == "2023-10-05" and "휴일 확인" not in r
    assert N.guide("타인명의", "비상장주식", "2023-06-10", additional_holidays=["10월 2일"])["error"] == "입력 확인 필요"
    # 입력한 휴일도 반영: 2021-06-30(수)을 쉬는 날로 넣으면 7.1.
    assert N.guide("타인명의", "비상장주식", "2021-03-15", additional_holidays=["2021-06-30"])["부과제척기간"]["법정신고기한"].startswith("2021-07-01")


def test_past_month_ends_that_fall_in_a_holiday_run():
    D = datetime.date
    for deemed, want in ((D(2017, 6, 5), D(2017, 10, 10)),      # 9.30.(토) → 임시공휴일·개천절·추석·한글날
                         (D(2020, 1, 5), D(2020, 5, 4)),        # 4.30.(부처님오신날) → 노동절 → 주말
                         (D(2020, 6, 5), D(2020, 10, 5)),       # 9.30.(추석 연휴) → 주말
                         (D(2021, 10, 5), D(2022, 2, 3)),       # 1.31.(설 연휴)
                         (D(2022, 9, 5), D(2023, 1, 2)),        # 12.31.(토) → 1.1.(일)
                         (D(2020, 11, 5), D(2021, 3, 2)),       # 2.28.(일) → 3.1.
                         (D(2023, 1, 5), D(2023, 5, 2))):       # 4.30.(일) → 노동절
        assert N.statutory_due(deemed)[0] == want, deemed
    # 2028년은 공휴일표가 없어 확인 안내를 붙인다
    assert N.statutory_due(D(2027, 11, 10))[2] is False
    assert "additional_holidays" in N._limitation(D(2027, 11, 10), None)["휴일 확인"]


def test_holiday_table_year_needs_no_extra_input():
    r = N.guide("타인명의", "비상장주식", "2026-02-10")["부과제척기간"]     # 2026-05-31(일) → 6.1.
    assert r["법정신고기한"].startswith("2026-06-01") and "휴일 확인" not in r


def test_no_register_company_uses_the_transfer_date():
    r = N.guide("타인명의", "비상장주식", "2022-03-05", no_shareholder_register=True, transfer_date="2022-05-20")
    assert r["증여의제일"] == "2022-05-20" and r["증여시기"]["평가기준일"] == "2022-05-20"
    assert "시행령 제34조의2" in r["증여시기"]["근거"] and r["부과제척기간"]["법정신고기한"].startswith("2022-08-31")
    assert r["계산 다음 단계"]["인자"]["deemed_gift_date"] == "2022-05-20" and "주의" not in r["계산 다음 단계"]


def test_no_register_company_without_the_date_is_left_open():
    r = N.guide("타인명의", "비상장주식", "2022-03-05", no_shareholder_register=True)
    assert r["증여시기"]["증여의제일 확정 여부"].startswith("확인 필요") and "transfer_date" in r["증여시기"]["증여의제일 확정 여부"]
    assert "확정 전" in r["계산 다음 단계"]["주의"] and "주의" not in r["계산 다음 단계"]["인자"]
    r = N.guide("명의개서해태", "비상장주식", acquisition_date="2021-03-10", no_shareholder_register=True)
    assert r["증여의제일"] == "2023-01-01" and r["증여시기"]["증여의제일 확정 여부"].startswith("확인 필요")
    # 2019.12.31. 이전분은 법률에 증여일 규정이 없어 열어 두지 않는다
    r = N.guide("타인명의", "비상장주식", "2019-03-05", no_shareholder_register=True, transfer_date="2019-05-20")
    assert r["증여의제일"] == "2019-03-05" and "증여의제일 확정 여부" not in r["증여시기"]
    # 주주명부가 있으면 transfer_date를 쓰지 않는다
    r = N.guide("타인명의", "비상장주식", "2022-03-05", transfer_date="2022-05-20")
    assert r["증여의제일"] == "2022-03-05" and "쓰지 않았습니다" in r["증여시기"]["transfer_date 안내"]


def test_limitation_notes_follow_the_statute():
    r = N.guide("타인명의", "비상장주식", "2021-03-15", filed=True, asset_value=6_000_000_000)["부과제척기간"]
    assert r["부과제척기간"].startswith("10년") and "거짓신고·누락신고를 한 부분은 15년" in r["부과제척기간"]
    assert "제21조②3호" in r["납세의무 성립"] and "법정신고기한이 경과하는 때" in r["납세의무 성립"]
    assert "해당 명의신탁과 관련한 국세 포함" in r["안 날부터 1년 특례"] and "증여자 및 수증자가 사망" in r["안 날부터 1년 특례"]
    assert "50억원 초과" in r["50억원 기준"] and "합쳐서" in r["50억원 기준"]
    assert "확정된 날부터 1년" in r["불복·판결 뒤"]
    r = N.guide("타인명의", "비상장주식", "2021-03-15", filed=False)["부과제척기간"]
    assert r["부과제척기간"].startswith("15년")
    old = N.guide("타인명의", "비상장주식", "2017-03-15")
    assert "1천만원 이상" in old["납세의무"]["합산"] and "직계존속의 배우자" in old["납세의무"]["합산"]
