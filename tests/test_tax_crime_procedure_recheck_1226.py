"""조세범칙조사 절차 안내를 조문 원문과 다시 대조해 고친 것 — 통고 불이행 고발은 15일 기한과 견준다(조세범 처벌절차법 제17조②)."""
from korean_tax_mcp import tax_crime_procedure as P


def J(r):
    return {x["항목"]: x for x in r["판정"]}


def served(**kw):
    return J(P.guide("2026-12-01", notice_served_date="2026-11-02", **kw))["통고 불이행 고발"]     # 15일째 = 2026-11-17


def test_paid_within_15_days_is_never_unpaid():
    assert served(paid_date="2026-11-05")["판정"] == "고발하지 않음"
    r = served(paid_date="2026-11-05", accused_date="2026-11-05")      # 전에는 '고발 의무 — 15일 이내 미이행'
    assert r["판정"] == "확인 필요" and "고발 요건이 없는데" in r["사유"]
    assert served(paid_date="2026-11-17", accused_date="2026-11-10")["판정"] == "확인 필요"


def test_accusation_before_the_15_days_run_out_is_not_the_duty_yet():
    for day in ("2026-11-05", "2026-11-17"):                           # 15일째 되는 날까지는 '15일 이내'
        r = served(accused_date=day)
        assert r["판정"] == "확인 필요" and "제17조①" in r["사유"], day
    r = served(accused_date="2026-11-18")
    assert r["판정"] == "고발 의무" and "2026-11-17" in r["사유"]


def test_late_payment_before_or_after_the_accusation():
    assert served(paid_date="2026-11-20")["판정"] == "고발하지 않음"
    r = served(paid_date="2026-11-20", accused_date="2026-11-25")
    assert r["판정"] == "고발하지 않음" and "단서" in r["사유"]
    r = served(paid_date="2026-11-25", accused_date="2026-11-20")
    assert r["판정"] == "고발 의무" and "고발 뒤" in r["사유"]
    assert served()["판정"].startswith("기한 안이면")


def test_in_progress_and_limitation_period_are_answered():
    j = J(P.guide("2026-12-01", offense_article=10, in_progress=True, notice_date="2026-11-02", accused_date="2026-10-20"))
    assert j["영장 없는 압수·수색(1호)"]["판정"] == "가능" and "48시간" in j["영장 없는 압수·수색(1호)"]["사유"]
    assert j["공소시효 기간"]["판정"].startswith("7년") and "10년" in j["공소시효 기간"]["사유"]
    assert j["공소시효"]["판정"] == "확인 필요"                           # 고발일이 통고일보다 앞섬
    j = J(P.guide("2026-12-01", offense_article=3, evasion_proviso=True, flight_or_destroy_risk=True))
    assert "시간적 여유가 없는 경우" in j["영장 없는 압수·수색(2호)"]["사유"]
