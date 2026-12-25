"""사용료 도구: 구 국제거래명세서 단서와 개인사업자 2019년 지급분 가산세 조문 안내."""
import datetime as dt
import json

from korean_tax_mcp import royalty_withholding as R


def test_old_itr_statement_mentions_substitution_proviso():
    old = json.dumps(R.guide(payment_date="2020-06-30", related_party=True), ensure_ascii=False)
    new = json.dumps(R.guide(payment_date="2024-06-30", related_party=True), ensure_ascii=False)
    assert "통합기업보고서·개별기업보고서 제출 대상자는 그 보고서 제출로 국제거래명세서 제출을 갈음" in old
    assert "단서가 적용되기 시작한 과세연도는 미확인" in old
    assert "갈음" not in new


def test_individual_payer_2019_statement_penalty_article():
    p19 = R._proc(dt.date(2019, 6, 30), False)["명세서 개인사업자"]
    assert "부칙 제2조제1항" in p19 and "제81조제1항제1호로 볼 여지" in p19
    assert "볼 여지" not in R._proc(dt.date(2020, 6, 30), False)["명세서 개인사업자"]
    assert "제81조제1항제1호(2019.12.31.까지 시행본)" in R._proc(dt.date(2018, 6, 30), False)["명세서 개인사업자"]
