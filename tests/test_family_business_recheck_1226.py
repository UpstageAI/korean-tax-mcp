"""가업상속공제 원문 재대조(2026-12-26) — 상속세 및 증여세법 제18조의2, 시행령 제15조(현행), 대통령령 제30391호 부칙 제2조·제3조·제17조."""
from korean_tax_mcp import family_business_succession as G


def J(r):
    return {p["항목"]: p for p in r["판정"]}


def test_last_day_of_the_period_is_inside():
    ev = lambda when: J(G.guide("2023-03-10", post_events=[{"event": "가업 미종사", "date": when}]))[f"사후관리 — 가업 미종사({when})"]
    assert ev("2028-03-10")["판정"] == "추징 사유"
    out = ev("2028-03-11")
    assert out["판정"] == "해당 없음" and "2028-03-10까지" in out["사유"]


def test_ceo_tenure_needs_all_three_before_saying_no():
    one = J(G.guide("2024-05-01", ceo_ratio=0.3))["피상속인 대표이사 재직"]
    assert one["판정"] == "확인 필요" and "ceo_years_in_last10" in one["사유"]
    assert J(G.guide("2024-05-01", ceo_ratio=0.3, ceo_years=9, ceo_years_in_last10=4))["피상속인 대표이사 재직"]["판정"] == "미충족"
    assert J(G.guide("2024-05-01", ceo_ratio=0.3, ceo_years_in_last10=5))["피상속인 대표이사 재직"]["판정"] == "충족"


def test_spouse_who_qualifies_stands_in_for_the_heir():
    assert J(G.guide("2024-05-01", spouse_qualifies=True))["상속인 요건"]["판정"] == "충족"
    assert J(G.guide("2024-05-01", heir_age=40, spouse_qualifies=True))["상속인 요건"]["판정"] == "충족"
    assert J(G.guide("2024-05-01", heir_age=40))["상속인 요건"]["판정"] == "확인 필요"


def test_death_at_sixty_five_is_not_decided_from_the_age_alone():
    k = dict(heir_age=40, heir_years_in_business=1, heir_officer_by_deadline=True, heir_ceo_within_2y=True)
    assert J(G.guide("2024-05-01", decedent_age_at_death=64, **k))["상속인 요건"]["판정"] == "충족"
    at = J(G.guide("2024-05-01", decedent_age_at_death=65, **k))["상속인 요건"]
    assert at["판정"] == "확인 필요" and "65세 이전" in at["사유"]
    assert J(G.guide("2024-05-01", decedent_age_at_death=66, **k))["상속인 요건"]["판정"] == "미충족"
    assert J(G.guide("2024-05-01", decedent_age_at_death=65, unavoidable_death=True, **k))["상속인 요건"]["판정"] == "충족"


def test_conviction_is_not_called_a_clawback_without_the_facts():
    p = J(G.guide("2024-05-01", post_events=[{"event": "조세포탈·회계부정 형 확정"}]))["사후관리 — 조세포탈·회계부정 형 확정"]
    assert p["판정"] == "확인 필요" and "가업의 경영과 관련" in p["사유"] and "상속인의 형이 확정된 경우에만" in p["사유"]


def test_2020_decree_reaches_heirs_already_under_follow_up():
    row = lambda d: G.guide(d)["시행령 개정(2020~2025)"][0]["이 상속개시일"]
    assert row("2020-02-11") == "적용"
    assert "부칙 제3조" in row("2018-06-01") and "정규직 근로자 정의와 기간별추징율 표는 적용 안 됨" in row("2018-06-01")
    assert row("2020-01-15").startswith("확인 필요")


def test_notes_that_were_missing():
    r = G.guide("2024-05-01")
    text = str(r["요건"]) + str(r["함께 확인"])
    for must in ("거주자", "말일부터 6개월 이내", "제97조의2제4항", "대분류 안의 다른 업종", "종사한 기간으로 봄", "65세 이전", "200% 초과"):
        assert must in text, must
    assert "별표에 따른 업종으로 바꾸는 경우만" in str(r["시행령 개정(2020~2025)"]) and "60시간 미만" in str(r["시행령 개정(2020~2025)"])
