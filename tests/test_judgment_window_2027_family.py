"""가업상속공제 — 2027.7.1. 이후 상속개시분(법률 제22150호로 바뀐 상속세 및 증여세법 제18조의2). 법이 직접 정한 것만 판정한다.

값은 법제처 2027.7.1. 시행 예정본과 부칙 제1조제1호·제2조제2항 대조(2026-12-25). 외부 호출 없음(연혁은 고정 응답).
"""
import json

import pytest

from korean_tax_mcp import family_business_succession as f
from test_judgment_window_2027_estate_vat import history  # noqa: F401

D = "2027-07-01"
EOK = 100_000_000


def _judged(r):
    assert "판정" in r, r
    return {p["항목"]: p for p in r["판정"]}


@pytest.mark.parametrize("years, limit", [(19.9, None), (20, 400), (25.9, 500), (30, 600), (49.99, 980), (50, 1000), (63, 1000)])
def test_limit_is_years_times_two_billion(years, limit):
    assert f.limit_from_july_2027(years) == (None if limit is None else limit * EOK)


@pytest.mark.parametrize("years, period", [(19, None), (20, 20), (25.9, 15), (29.5, 11), (30, 10), (55, 10)])
def test_follow_up_period_adds_the_years_short_of_thirty(years, period):
    assert f.post_years_from_july_2027(years) == period


def test_the_day_before_keeps_the_old_rule(history):  # noqa: F811
    old, new = f.guide("2027-06-30", "중소기업", years_managed=12), f.guide(D, "중소기업", years_managed=12)
    assert _judged(old)["피상속인 계속 경영기간"]["판정"] == "충족" and "300억원" in _judged(old)["피상속인 계속 경영기간"]["사유"]
    assert _judged(new)["피상속인 계속 경영기간"]["판정"] == "미충족" and "20년 미만" in _judged(new)["피상속인 계속 경영기간"]["사유"]
    assert "제2조제2항" in new["적용례"]["근거"] and any("2027.7.1. 이후 상속개시분부터" in x for x in old["한계"])


def test_only_what_the_act_fixes_is_judged(history):  # noqa: F811
    r = f.guide(D, "중견기업", avg_revenue=300_000_000_000, years_managed=30, business_property_value=700 * EOK)
    j = _judged(r)
    assert r["공제액(한도 적용)"]["공제액"] == 600 * EOK and "상한" in r["공제액(한도 적용)"]["주의"]
    for k in ("기업 규모", "업종", "전문 기술·경영상 노하우", "피상속인 지분·대표이사 재직, 상속인 요건"):
        assert j[k]["판정"] == "확인 필요", k                                              # 대통령령·심사위원회에 맡긴 것은 충족이라고 하지 않는다
    assert r["시행령을 기다리는 것"] and r["사후관리 적용"]["기간 종료"] == "2037-07-01"
    assert _judged(f.guide(D, "중견기업", avg_revenue=500_000_000_000))["기업 규모"]["판정"] == "미충족"
    assert _judged(f.guide(D, "일반"))["기업 규모"]["판정"] == "미충족"
    text = json.dumps(r["요건"], ensure_ascii=False)
    for cite in ("제1항제1호가목", "제1항제1호라목", "제1항제2호", "제3항", "제5항", "제8항", "제14항", "제87조"): assert cite in text


def test_events_inside_and_outside_the_period(history):  # noqa: F811
    r = f.guide(D, years_managed=22, post_events=[{"event": "지분 감소", "date": "2045-06-30"}, {"event": "지분 감소", "date": "2045-07-02"},
                                                 {"event": "조세포탈·회계부정 형 확정", "date": "2030-01-01"}])
    rows = [(p["판정"], p["사유"]) for p in r["판정"] if p["항목"].startswith("사후관리")]
    assert rows[0][0] == "확인 필요" and "18년) 안" in rows[0][1]                        # 10년 + (30 − 22)
    assert rows[1][0] == "해당 없음" and rows[2][0] == "확인 필요" and "5년 이내" in rows[2][1] and "상속인의 형" in rows[2][1]
    last = f.guide(D, years_managed=22, post_events=[{"event": "지분 감소", "date": "2045-07-01"}])["판정"][-1]
    assert last["판정"] == "확인 필요" and "안" in last["사유"]                              # 만료일 당일은 기간 안


def test_a_new_decree_blocks_until_it_is_read(history):  # noqa: F811
    from test_sponsorship_1224 import _rows
    history["상속세 및 증여세법 시행령"] += _rows([("20270701", "20270628", "37200")])
    assert "확인되지 않았습니다" in str(f.guide(D))
