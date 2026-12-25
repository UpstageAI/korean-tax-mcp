"""사용료 도구: 구 국제거래명세서 단서와 개인사업자 2019년 지급분 가산세 조문 안내."""
import datetime as dt
import json

from korean_tax_mcp import royalty_withholding as R


def test_old_itr_statement_mentions_substitution_proviso():
    old = json.dumps(R.guide(payment_date="2020-06-30", related_party=True), ensure_ascii=False)
    new = json.dumps(R.guide(payment_date="2024-06-30", related_party=True), ensure_ascii=False)
    assert "통합기업보고서·개별기업보고서 제출 대상자는 대통령령으로 정하는 방법에 따라 그 보고서 제출로 국제거래명세서 제출을 갈음" in old
    assert "단서가 적용되기 시작한 과세연도는 미확인" in old
    assert "갈음" not in new


def test_individual_payer_2019_statement_penalty_article():
    p19 = R._proc(dt.date(2019, 6, 30), False)["명세서 개인사업자"]
    assert "부칙 제2조제1항" in p19 and "제81조제1항제1호로 볼 여지" in p19
    assert "볼 여지" not in R._proc(dt.date(2020, 6, 30), False)["명세서 개인사업자"]
    assert "제81조제1항제1호(2019.12.31.까지 시행본)" in R._proc(dt.date(2018, 6, 30), False)["명세서 개인사업자"]
    assert "볼 여지" in json.dumps(R.guide(payment_date="2019-06-30", recipient_type="개인"), ensure_ascii=False)
    assert "볼 여지" not in json.dumps(R.guide(payment_date="2019-06-30", recipient_type="법인"), ensure_ascii=False)


def test_local_penalty_article_around_2017_03_28():
    assert R._proc(dt.date(2017, 3, 28), False)["지방 가산세"] == "지방세기본법 제56조"
    mar = R._proc(dt.date(2017, 3, 15), False)["지방 가산세"]
    assert mar.startswith("지방세기본법 제53조의5") and "제56조로 볼 여지" in mar and "부칙 제9조" in mar
    feb = R._proc(dt.date(2017, 2, 15), False)["지방 가산세"]
    assert feb.startswith("지방세기본법 제53조의5") and "2017.4.10." not in feb
    assert "반기별 납부가 이 원천징수세액에도 적용된다면" in feb and "2017.7.10." in feb and "반기별 납부가" in mar
    assert "반기별 납부 승인을 받은 원천징수의무자는 2017.1.1." not in feb  # 반기별 납부 적용 여부는 도구가 미정으로 둔다
    assert "법률 제14474호 부칙 제9조" in feb and "같은 부칙" not in feb
    y16 = R._proc(dt.date(2016, 12, 31), False)["지방 가산세"]
    assert y16 == "지방세기본법 제53조의5(2017.3.27.까지 — 2017.3.28.부터 제56조)"
