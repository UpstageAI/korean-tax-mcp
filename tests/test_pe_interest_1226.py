"""국내사업장 귀속 이자: 외국법인은 법인세법 제97조제1항의 제73조 준용을 안내하고, 개인은 '미확인'으로 둔다."""
import json

from korean_tax_mcp import interest_withholding as I


def _run(**kw):
    base = dict(payment_date="2026-06-30", payment_kind="차입금 이자", payer_type=I.PAYERS[0],
                for_overseas_branch=False, attributable_to_korean_pe=True)
    base.update(kw)
    return json.dumps(I.guide(**base), ensure_ascii=False)


def test_corporation_pe_cites_article_97():
    for day in ("2016-03-01", "2018-12-31", "2019-01-01", "2026-06-30"):
        s = _run(payment_date=day)
        assert "제97조제1항이 제73조" in s and "제91조제1항" in s, day
        assert "다른 원천징수 규정이 적용되는지는 미확인" not in s, day
        assert "지급일 시행본 제73조로 확인" in s, day  # 준용되는 제73조의 과거 세율 문언은 대조하지 않아 세율을 적지 않는다


def test_individual_pe_stays_unverified():
    s = _run(recipient_type="개인")
    assert "다른 원천징수 규정이 적용되는지는 미확인" in s
    assert "소득세법 대응 조를 대조하지 못함" in s


def test_limits_text_updated():
    s = _run(payment_date="2017-05-01", recipient_type="개인", attributable_to_korean_pe=False)
    assert "2026.4.21. 시행본만 대조" not in s
    assert "가목 괄호의 인용 호" in s and "가목이 정한 소득·나목·단서는" in s
