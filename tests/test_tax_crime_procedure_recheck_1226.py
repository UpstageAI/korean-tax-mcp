"""조세범칙조사 절차 안내를 조문 원문과 다시 대조해 고친 것 — 통고 불이행 고발은 15일 기한과 견준다(조세범 처벌절차법 제17조②)."""
from korean_tax_mcp import tax_crime_procedure as P


def J(r):
    return {x["항목"]: x for x in r["판정"]}


def served(**kw):
    return J(P.guide("2026-12-01", notice_served_date="2026-11-02", **kw))["통고 불이행 고발"]     # 15일째 = 2026-11-17


def test_paid_within_15_days_is_never_unpaid():
    assert served(paid_date="2026-11-05")["판정"] == "고발하지 않음"
    r = served(paid_date="2026-11-05", accused_date="2026-11-05")      # 전에는 '고발 의무 — 15일 이내 미이행'
    assert r["판정"] == "확인 필요(고발 요건 없음)" and "제15조③" in r["사유"]
    assert served(paid_date="2026-11-17")["판정"] == "고발하지 않음" and "안)" in served(paid_date="2026-11-17")["사유"]     # 15일째 되는 날 이행
    assert "단서" in served(paid_date="2026-11-18")["사유"]                                                            # 16일째는 단서로
    assert served(paid_date="2026-11-17", accused_date="2026-11-10")["판정"].startswith("확인 필요")
    assert served(paid_date="2026-11-05", accused_date="2026-11-25")["판정"] == "확인 필요(고발 요건 없음)"              # 이행 뒤 늦은 고발일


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
    r = served(paid_date="2026-11-20", accused_date="2026-11-20")      # 같은 날 — 순서를 알 수 없다
    assert r["판정"] == "확인 필요" and "같은 날" in r["사유"]


def test_in_progress_and_limitation_period_are_answered():
    j = J(P.guide("2026-12-01", offense_article=10, in_progress=True, notice_date="2026-11-02", accused_date="2026-10-20"))
    assert j["영장 없는 압수·수색(1호)"]["판정"] == "가능" and "48시간" in j["영장 없는 압수·수색(1호)"]["사유"]
    assert j["공소시효 기간"]["판정"].startswith("7년") and "10년" in j["공소시효 기간"]["사유"]
    assert j["공소시효"]["판정"] == "확인 필요"                           # 고발일이 통고일보다 앞섬
    j = J(P.guide("2026-12-01", offense_article=3, evasion_proviso=True, flight_or_destroy_risk=True))
    assert "시간적 여유가 없는 경우" in j["영장 없는 압수·수색(2호)"]["사유"]
    # 통고일과 고발일이 같은 날은 '앞섬'이 아니다
    assert J(P.guide("2026-12-01", notice_date="2026-11-02", accused_date="2026-11-02"))["공소시효"]["판정"] == "정지"
    # 제15·16조는 제22조(7년) 대상이 아니다
    assert J(P.guide("2026-12-01", offense_article=16, notice_date="2026-11-02"))["공소시효 기간"]["판정"].endswith("적용 대상 아님")
    lim = lambda a: J(P.guide("2026-12-01", offense_article=a, notice_date="2026-11-02"))["공소시효 기간"]["판정"]
    assert lim(14).startswith("7년") and lim(15).endswith("적용 대상 아님")
    one = lambda day, a=None: "영장 없는 압수·수색(1호)" in J(P.guide(day, offense_article=a, in_progress=True))
    assert one("2018-12-31", 14) and not one("2018-12-31", 15) and one("2019-01-01", 15) and one("2019-01-01", 16) and one("2018-06-01")
    # 범칙행위 범위 밖이면 1호도 답하지 않는다(2018년의 제16조)
    assert "영장 없는 압수·수색(1호)" not in J(P.guide("2018-06-01", offense_article=16, in_progress=True))


def test_added_statutory_details():
    r = P.guide("2026-12-01", offense_article=10)
    assert r["날짜별 규정"]["세무공무원 지명권자"].startswith("소속 지방국세청장의 제청으로 관할 지방공소청장")
    assert P.guide("2026-06-01")["날짜별 규정"]["세무공무원 지명권자"].startswith("소속 지방국세청장의 제청으로 관할 지방검찰청의 검사장")
    assert "제5조①5호" in J(r)["선정 심의"]["사유"]
    assert "납부신청" in str(r["절차"]) and "보관증" in str(r["절차"])
