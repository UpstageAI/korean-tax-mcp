"""사후 검토에서 나온 것(2026-12-26) — 국제조세조정에 관한 법률 시행령 제3조제2항, 법 제27조제2항."""
from datetime import date

from korean_tax_mcp import substance_attribution as S
from korean_tax_mcp import tax_appeal, tax_audit_procedure


def J(r):
    return {p["항목"]: p for p in r["판정"]}


def test_small_amount_exclusion_needs_both_amounts():
    g = lambda **k: J(S.guide(2025, "우회거래", multi_step=True, tax_burden_ratio=0.3, **k))["우회거래 추정"]
    assert g(transaction_amount=5_000_000_000)["판정"] == "추정됨"                 # 거래금액만으로 제외가 아님이 확정
    assert g(tax_reduction=400_000_000)["판정"] == "추정됨"
    assert g(transaction_amount=900_000_000)["판정"] == "확인 필요"               # 감소액을 모르면 제외인지 알 수 없음
    assert g(tax_reduction=100_000_000)["판정"] == "확인 필요"
    assert g(transaction_amount=1_000_000_000, tax_reduction=100_000_000)["판정"] == "해당 없음"
    assert g(transaction_amount=1_000_000_000, tax_reduction=100_000_001)["판정"] == "추정됨"
    r = J(S.guide(2025, "우회거래", multi_step=True, tax_burden_ratio=0.3, transaction_amount=5_000_000_000, business_purpose_proven=True))
    assert r["정당한 사업 목적"]["판정"] == "추정 번복"


def test_cfc_ten_percent_counts_related_parties():
    assert "특수관계인이 직접 보유한 지분을 포함" in str(S.guide(2025, "기지회사")["함께 걸리는 규정"])
    assert "그 해 조문으로 확인" in str(S.guide(2019, "기지회사")["함께 걸리는 규정"])


def test_appeal_deadline_reads_the_shared_calendar():
    # 2024-02-12(설 대체공휴일)이 90일째 — 공휴일표로 다음 날로 넘긴다(종전에는 2026~2027년만 답함)
    assert tax_appeal._last_day(date(2023, 11, 14), 90, set()) == date(2024, 2, 13)
    # 노동절: 국세기본법 제5조제1항은 모든 해, 민법 제161조(행정소송)는 공휴일이 된 2026년부터
    assert tax_appeal._last_day(date(2025, 1, 31), 90, set()) == date(2025, 5, 2)
    assert tax_appeal._last_day(date(2025, 1, 31), 90, set(), labor_day=False) == date(2025, 5, 1)
    assert tax_appeal._last_day(date(2028, 1, 10), 90, set()) is None          # 표 밖의 해는 답하지 않음


def test_audit_result_notice_deadline_rolls_over_public_holidays():
    facts = tax_audit_procedure.AuditFacts.model_validate({
        "audit_end": "2026-09-19", "result_notice": "2026-10-12", "result_stage": "전체", "result_exception": False,
        "public_service_case": False, "result_deadline_nonbusiness_days": []})
    # 20일째 2026-10-09(한글날, 금) → 토·일을 지나 10-12(월)까지 — 입력한 휴일이 없어도 공휴일표로 넘긴다
    assert tax_audit_procedure.check(["결과통지"], facts, date(2026, 12, 3))["판정"][0]["판정"] == "요건 충족"


def test_offshore_account_due_date_rolls_over_a_weekend():
    from korean_tax_mcp import offshore_case as O
    judged = lambda r: {p["항목"]: p for p in r["신고·자료 제출 판정"]}
    crime = lambda r: [t for t in r["고리"][3]["부를 도구"] if t["도구"] == "tax_crime_guide"]
    kw = dict(unreported_account_amount=6_000_000_000)
    # 2023년분: 2024.6.30.이 일요일 → 기한 2024.7.1., 지난 날은 7.2.
    r = O.guide(2023, "개인", "거주자·내국법인", today=date(2024, 7, 1), **kw)
    assert judged(r)["해외금융계좌"]["판정"] == "확인 필요" and "2024.7.1.까지" in judged(r)["해외금융계좌"]["사유"] and not crime(r)
    r = O.guide(2023, "개인", "거주자·내국법인", today=date(2024, 7, 2), **kw)
    assert judged(r)["해외금융계좌"]["판정"] == "미이행" and crime(r)[0]["인자"]["act_date"] == "2024-07-02"
    # 2017년분: 2018.6.30.이 토요일 → 기한 2018.7.2., 지난 날은 7.3.
    r = O.guide(2017, "개인", "거주자·내국법인", today=date(2026, 12, 26), **kw)
    assert crime(r)[0]["인자"]["act_date"] == "2018-07-03"
    # 평일이면 그대로
    r = O.guide(2024, "개인", "거주자·내국법인", today=date(2026, 12, 26), **kw)
    assert crime(r)[0]["인자"]["act_date"] == "2025-07-01"


def test_audit_result_notice_outside_the_holiday_table_is_not_called_late_within_a_week():
    def verdict(notice, days):
        facts = tax_audit_procedure.AuditFacts.model_validate({
            "audit_end": "2028-01-07", "result_notice": notice, "result_stage": "전체", "result_exception": False,
            "public_service_case": False, "result_deadline_nonbusiness_days": days})
        # 기준일이 확인 범위 뒤면 check가 먼저 막으므로(그 판정은 다른 시험) 기한 계산만 따로 본다
        return tax_audit_procedure._result(facts, date(2028, 3, 2))["판정"]
    # 20일째 2028-01-27 — 표(2016~2027) 밖이라 설 연휴를 알 수 없다
    assert verdict("2028-01-27", []) == "요건 충족"
    assert verdict("2028-01-31", []) == "판단 불가"
    assert verdict("2028-02-03", []) == "판단 불가"                  # 기한 뒤 7일째
    assert verdict("2028-02-04", []) == "요건 불충족"
    assert verdict("2028-01-31", ["2028-01-27", "2028-01-28"]) == "요건 충족"      # 확인한 휴일을 넣으면 그대로 넘긴다
    assert verdict("2028-02-01", ["2028-01-27", "2028-01-28"]) == "요건 불충족"


def test_acquisition_surcharge_wording_follows_the_text():
    from korean_tax_mcp import acquisition_surcharge as A
    text = str(A.guide())
    for must in ("지정고시일 이전(그날 포함)", "공동주택 분양계약 포함", "제7항 단서", "제1항제3호(사치성재산)와 제13조의2제1항·제2항이 함께 걸리면 제13조의2제3항 세율", "사실혼 제외"):
        assert must in text, must
    assert "추징도 같은 세율" not in text and "지정고시일 전에" not in text
    r = A.guide(acquisition_date="2026-03-02", case="다주택", house_count=2, adjusted_area=True)
    assert "이주한 날에 처분한 것으로 봄" in " ".join(r["확인 필요"])
    r = A.guide(acquisition_date="2026-03-02", case="다주택", house_count=3, adjusted_area=True)
    assert r["세율"]["값"] == "12%" and "유상거래(매매·교환 등)를 원인으로" in " ".join(r["확인 필요"])
    r = A.guide(acquisition_date="2026-03-02", case="다주택", house_count=2, adjusted_area=False)
    assert "이주한 날에 처분한 것으로 봄" not in " ".join(r["확인 필요"])


def test_first_home_relief_wording_follows_the_text():
    from korean_tax_mcp import local_tax_relief as R
    text = open(R.__file__, encoding="utf-8").read()
    for must in ("전용 60㎡ 이하인 호수 부분만", "연부로 취득하면 매회 세액을", "인구감소지역에 있는 주택도 300만원까지"):
        assert must in text, must
    assert "어느 쪽이든 85% 감면율로 줄지 않음" not in text


def test_acquisition_surcharge_review_followups():
    from korean_tax_mcp import acquisition_surcharge as A
    # 안내하는 case 값은 실제로 받는 값이어야 한다
    r = A.guide(acquisition_date="2026-03-02", case="다주택", house_count=3, adjusted_area=True)
    asked = [c for c in r["확인 필요"] if "case='" in c]
    assert asked and all(c.split("case='")[1].split("'")[0] in A.CASES for c in asked)
    # 주택 수 판정이 열려 있어도 유상거래 여부를 묻는다
    r = A.guide(acquisition_date="2026-03-02", case="다주택", house_count=3)
    assert any("유상거래(매매·교환 등)" in c for c in r["확인 필요"])
    # 제28조의5제3항은 2020.12.31. 신설
    two = lambda d: " ".join(A.guide(acquisition_date=d, case="다주택", house_count=2, adjusted_area=True)["확인 필요"])
    assert "인가 당시 그 사업구역에 살던 세대" in two("2026-03-02") and "이주한 날" not in two("2020-10-01") and "제2항" in two("2020-10-01")
    # 사치성재산·제외 업종·무상취득 문구
    r = A.guide(acquisition_date="2026-03-02", case="사치성재산", luxury_kind="고급주택")
    assert any("실종선고일" in c and "주거용이 아닌 용도로 쓰거나 고급주택이 아닌 용도로 쓰려고" in c for c in r["확인 필요"])
    r = A.guide(acquisition_date="2026-03-02", case="대도시 법인", corp_event="설립", years_since_event=1, excluded_industry=True)
    assert any("겸용" in x and "제1호 단서" in x for x in r["추징"])
    r = A.guide(acquisition_date="2026-03-02", case="주택 무상취득", adjusted_area=True, official_price=400_000_000)
    assert any("사실혼 제외" in c and "2026.1.1. 이후 납세의무 성립분" in c for c in r["확인 필요"])
    # 대도시 법인+사치성재산도 공장 신설·증설 여부를 모르면 세율을 단정하지 않는다
    kw = dict(acquisition_date="2026-03-02", case="대도시 법인+사치성재산", luxury_kind="골프장", standard_rate=4, is_housing=False, corp_event="설립", years_since_event=6)
    r = A.guide(**kw)
    assert r["결론"].startswith("확인 필요") and r["세율"]["값"] is None
    assert A.guide(city_factory=False, **kw)["세율"]["값"] == "12%"
    # 고급주택 갈래도 공장 여부를 모르면 20%로 단정하지 않는다
    kw = dict(acquisition_date="2026-03-02", case="대도시 법인+사치성재산", luxury_kind="고급주택", is_housing=True, corp_event="설립", years_since_event=6)
    assert A.guide(**kw)["세율"]["값"] is None and A.guide(city_factory=False, **kw)["세율"]["값"] == "20%"


def test_claim_boundary_wording_is_december_2018_everywhere():
    import pathlib
    from korean_tax_mcp import royalty_withholding as R
    root = pathlib.Path(R.__file__).parent
    # 도구 설명은 server.py에서 tools/ 아래 모듈로 옮겨졌다 — 그쪽도 본다
    names = ["royalty_withholding.py", "treaty_benefit.py", "server.py"] + [f"tools/{p.name}" for p in sorted((root / "tools").glob("*.py"))]
    for name in names:
        assert "2019.1. 이후 원천징수분" not in (root / name).read_text(encoding="utf-8"), name
