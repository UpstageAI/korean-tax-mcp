"""행위시점 대조 — 부칙 적용례(거래분·성립분·발생분·신고분)대로 경계 앞뒤 연도의 답이 갈리는지."""
import json

from korean_tax_mcp import domestic_source_income as D
from korean_tax_mcp import global_minimum_tax as G
from korean_tax_mcp import offshore_case as O
from korean_tax_mcp import substance_attribution as S
from korean_tax_mcp import treaty_benefit as T


def _link4(year, actor="개인", holdings=("해외금융계좌",), structures=(), **kw):
    r = O.guide(year=year, actor=actor, holdings=list(holdings), structures=list(structures), **kw)
    return [x for x in r["고리"] if x["고리"].startswith("4.")][0]


def _intl_fact(l4):
    return [x for x in l4["확인할 사실"] if x.startswith("부정행위가 국제거래에서 발생했는지")]


def _calc_use(l4):
    return [t for t in l4["부를 도구"] if t["도구"] == "계산 MCP assessment_limitation"][0]["용도"]


# ── 역외 부정행위: 제척기간 15년(2018년 성립분까지 국제거래만)·가산세 60%(2019년 거래분까지 국제거래만) ──
def test_offshore_fraud_2018_shows_both_cases():
    for y in (2016, 2018):
        l4 = _link4(y, fraud=True)
        e = l4["효과"]
        assert "국제거래에서 발생한 부정행위면 15년, 국제거래가 아니면" in e and "10년" in e and "법률 제16097호 부칙 제10조" in e
        assert "국제거래에서 발생한 부정행위면 60%, 국제거래가 아니면 40%" in e and "법률 제16841호 부칙 제7조" in e
        assert "부과제척기간 15년(" not in e and "가산세 60%(" not in e      # 15년·60%를 단정하지 않음
        f = _intl_fact(l4)
        assert len(f) == 1 and "15년·가산세 60%" in f[0] and "10년·40%" in f[0] and "제2조제1항제1호" in f[0]
        assert "국제거래에서 발생한 것일 때만 offshore=true" in _calc_use(l4)


def test_offshore_fraud_2019_period_fixed_penalty_split():
    l4 = _link4(2019, fraud=True)
    e = l4["효과"]
    assert "부과제척기간 15년(" in e                                   # 2019년 성립분은 역외거래 15년
    assert "국제거래에서 발생한 부정행위면 60%, 국제거래가 아니면 40%" in e   # 2019년 거래분 가산세는 아직 국제거래 기준
    f = _intl_fact(l4)
    assert len(f) == 1 and "15년" not in f[0] and "가산세 60%" in f[0] and "40%" in f[0]
    assert "offshore=true" not in _calc_use(l4)


def test_offshore_fraud_2020_onward_offshore_basis():
    for y in (2020, 2021, 2026):
        l4 = _link4(y, fraud=True)
        e = l4["효과"]
        assert "부과제척기간 15년(" in e and "가산세 60%(" in e and "국제거래에서 발생한 부정행위면" not in e
        assert _intl_fact(l4) == []


def test_offshore_non_fraud_and_domestic_unchanged():
    for y in (2018, 2019):
        e = _link4(y, no_return=True)["효과"]
        assert "국제거래에서 발생한 부정행위면" not in e
        assert ("무신고 — 부과제척기간 7년" in e) if y == 2018 else ("무신고 — 부과제척기간 10년" in e)
    # 2018년 성립분 무신고·일반 안내의 '부정행위 15년'도 국제거래만이라고 적음
    assert "부정행위 15년도 그때는 '국제거래에서 발생한 부정행위'만" in _link4(2018, no_return=True)["효과"]
    # 역외가 아니면(차명재산만) 10년·40%, 국제거래 확인 항목 없음
    l4 = _link4(2018, holdings=(), structures=("차명재산",), fraud=True)
    assert "부과제척기간 10년(" in l4["효과"] and "가산세 40%(" in l4["효과"] and _intl_fact(l4) == []


# ── 실질과세 명의위장 사업자: 역외 15년의 연도 구분 ──
def _nominee_limit(year):
    r = S.guide(year=year, scenario="명의위장 사업자")
    return [x for x in r["함께 걸리는 규정"] if x["규정"] == "부과제척기간"][0]["내용"]


def test_substance_nominee_offshore_15y_by_year():
    assert "국제거래" in _nominee_limit(2018) and "법률 제16097호 부칙 제10조" in _nominee_limit(2018)
    assert "국제거래" not in _nominee_limit(2019) and _nominee_limit(2019).endswith("이후 성립분부터)")


# ── 조약 혜택: 인적용역소득의 비과세·면제 신청 대상(2026.1.1.)은 발생 기준 ──
def _service(pay, recipient="외국법인", accrual=None):
    r = T.guide(pay, recipient, "비과세·면제", "인적용역", accrual_date=accrual)
    return [x for x in r["판정"] if x["항목"] == "신청 절차 대상 소득"][0], r


def test_treaty_service_income_accrual_basis():
    for rec, addenda in (("외국법인", "법률 제20613호 부칙 제1조제1호·제10조"), ("비거주자", "법률 제20615호 부칙 제1조제3호·제15조")):
        row, r = _service("2025-12-31", rec)
        assert row["판정"] == "해당 없음" and addenda in row["근거"]
        row, r = _service("2025-12-20", rec, "2026-02-01")              # 지급 때 개정규정 시행 전
        assert row["판정"] == "해당 없음"
        row, r = _service("2026-03-01", rec)                             # 발생일 모름
        assert row["판정"] == "확인 필요" and any("accrual_date" in c for c in r["확인 필요"]) and r["결론"].startswith("확인 필요")
        row, r = _service("2026-03-01", rec, "2025-12-31")              # 2025년 발생 → 종전
        assert row["판정"] == "해당 없음" and r["결론"].startswith("비과세·면제 신청 절차의 대상 소득이 아님") and addenda in row["근거"]
        row, r = _service("2026-01-01", rec, "2026-01-01")
        assert row["판정"] == "충족"
    assert T.guide("2026-03-01", "외국법인", "비과세·면제", "인적용역", accrual_date="2026/01/01") == {"error": "accrual_date는 YYYY-MM-DD", "오류 종류": "입력"}
    # 다른 소득은 발생일과 관계없음
    r = T.guide("2026-03-01", "외국법인", "비과세·면제", "이자", accrual_date="2025-01-01")
    assert [x for x in r["판정"] if x["항목"] == "신청 절차 대상 소득"][0]["판정"] == "충족"


def test_treaty_server_passes_accrual_date():
    import asyncio

    from korean_tax_mcp.server import mcp
    res = asyncio.run(mcp.call_tool("treaty_benefit_guide", {"payment_date": "2026-03-01", "recipient": "외국법인", "benefit": "비과세·면제",
                                                             "income_kind": "인적용역", "accrual_date": "2025-11-30"}))
    res = res[0] if isinstance(res, tuple) else res
    text = "\n".join(getattr(x, "text", str(x)) for x in getattr(res, "content", res))
    assert json.loads(text)["결론"].startswith("비과세·면제 신청 절차의 대상 소득이 아님")


# ── 글로벌최저한세: 연결매출액 조정사항은 2025.1.1. 이후 신고분부터 — 2024년 개시분 포함 ──
def test_gmt_revenue_adjustment_2024_start():
    for st in ("2024-01-01", "2024-07-01", "2025-01-01", "2026-01-01"):
        row = [x for x in G.guide(st)["판정"] if x["항목"] == "연결매출액"][0]
        assert "조정사항" in row["사유"] and "부칙 제20612호 제6조제1호" in row["근거"]
    assert G.guide("2023-12-31")["결론"].startswith("적용 대상 아님")


# ── 국내원천: 제121조② 단서의 제89조①4호는 2020.1.1. 이후 양도분부터 ──
def test_domestic_121_proviso_item4_by_year():
    w = lambda y: json.dumps(D.guide(year=y, recipient="비거주자", income_kind="부동산등양도"), ensure_ascii=False)
    assert "제89조제1항제3호·제4호" in w(2020) and "제89조제1항제3호·제4호" in w(2026)
    assert "제89조제1항제3호·제4호" not in w(2019) and "2020.1.1. 이후 양도분부터" in w(2019)


# ── 사업연도가 역년과 다른 법인: 연도 라벨을 가정하지 않고 날짜 조건으로 안내 ──
FY = "사업연도가 역년과 다르면 연도가 아니라 날짜로 가름"


def test_offshore_noncalendar_corporate_notes():
    corp = dict(actor="법인", holdings=(), structures=("특수관계 거래",))
    for y in (2018, 2019, 2020):
        e = _link4(y, fraud=True, **corp)["효과"]
        assert FY in e and "사업연도 종료일(법인세 납세의무 성립)이 2019.1.1. 이후면" in e and "거래일이 2020.1.1. 이후인 거래분이면" in e
        for kw in (dict(no_return=True), {}):
            e = _link4(y, **kw, **corp)["효과"]
            assert FY in e and "부정행위 가산세는 거래일" not in e      # 부정행위가 아니면 가산세 쪽은 붙이지 않음
    for y in (2017, 2021):
        assert FY not in _link4(y, fraud=True, **corp)["효과"]
    assert FY not in _link4(2019, fraud=True)["효과"]                                          # 개인(역년 과세기간)
    assert FY not in _link4(2019, actor="법인", holdings=(), structures=("차명재산",), fraud=True)["효과"]   # 역외 아님
    assert "2019년에 한 거래가" not in _link4(2020, fraud=True, **corp)["효과"]                   # 연도 라벨을 가정한 옛 안내는 없앰


# ── transfer_pricing_guide: 2021.1.1. 전부개정은 과세연도 개시일 기준(법률 제17651호 부칙 제2조) ──
def test_transfer_pricing_fiscal_year_start_note():
    from korean_tax_mcp import transfer_pricing as T
    fy = "2020년에 개시한 과세연도"
    assert fy in T.guide("재화", as_of="20210630")["기준일 주의"]
    r = T.guide("금전대차", as_of="20210630")["기준일 주의"]
    assert "2022.2.15. 개정 전" in r and fy in r                     # 둘 다 붙음
    assert fy not in T.guide("재화", as_of="20201231")["기준일 주의"]  # 2020년 이전은 원래 안내
    assert "기준일 주의" not in T.guide("재화", as_of="20220101")
    assert "기준일 주의" not in T.guide("재화")


# ── local_tax_relief_guide: 생애최초 감면 추징은 추징사유가 생긴 날로 신·구 규정을 가름(법률 제21309호 부칙 제5조제2항) ──
def test_first_home_recapture_by_event_date():
    from korean_tax_mcp import local_tax_relief as L
    kw = dict(acquisition_price=300_000_000, no_prior_home=True, paid_transfer=True, minor=False)
    r = L.guide("2025-06-01", **kw)["추징"]
    assert r[0].startswith("2026.1.1. 전에 추징사유가 생긴 경우") and "3개월 이내에 상시 거주" in r[0]
    assert r[-1].startswith("2026.1.1. 이후에 추징사유가 생기면 이 취득분에도 개정 제36조의3제4항") and len(r) == 4
    r = L.guide("2026-03-01", citizen=True, live_in=True, **kw)["추징"]
    assert len(r) == 1 and "부칙 제5조제2항" not in r[0]
    assert len(L.guide("2025-09-30", **kw)["추징"]) == 5 and len(L.guide("2025-09-29", **kw)["추징"]) == 4   # 3개월 시한이 2026.1.1. 이후에 끝나는 취득분
    c = lambda x: [y for y in L.guide(x, citizen=True, live_in=True, **kw)["확인 필요"] if "부칙 제5조제1항" in y]
    assert c("2026-06-01") and not c("2026-06-02")                                                        # 대조한 2026.6.2. 시행본부터는 문언 확인 안내 없음


# ── transfer_pricing_guide: 2021년 기준일 안내는 대조한 법률 부칙만 단정하고 시행령 부칙은 확인으로 남김 ──
def test_tp_2021_note_does_not_assert_decree():
    from korean_tax_mcp import transfer_pricing as T
    n = T.guide("재화", as_of="20210601")["기준일 주의"]
    assert "법률 제17651호 부칙 제2조" in n and "구 시행령)이 적용됨" not in n and "시행령 부칙의 적용례도 확인" in n


# ── 부칙·시행본 대조로 닫은 곳(12/26): 외국법인 기준 제3호, 우회거래 시행령, 국외투자기구 문언, 취득세 중과 ──
def test_guards_closed_by_addenda_1226():
    from korean_tax_mcp import corporate_residence as C, substance_attribution as S, acquisition_surcharge as A
    # 법인세법 시행령 제2조제2항제3호 삭제는 2020.1.1. 시행(대통령령 제29529호 부칙 제1조 단서) — 2019년까지는 제3호
    kw = dict(head_office_in_korea=False, main_office_in_korea=False, foreign_entity_criteria=["독립한 권리·의무 주체"])
    r = C.guide(2019, **kw)
    assert [x for x in r["판정"] if x["항목"] == "외국법인 기준"][0]["판정"] == "충족"
    assert "제3호 구성원과 독립하여" in C.guide(2019, **kw)["요소"]["외국법인 기준"] and "2020.1.1. 시행" in C.guide(2020, **kw)["요소"]["외국법인 기준"]
    # 우회거래 시행령: 2020.1.1. 이후 개시 과세연도분부터(대통령령 제30405호 부칙 제2조, 제31448호 부칙 제4조) — 2021년 시행일 사이 안내는 없앰
    k = dict(multi_step=True, tax_burden_ratio=0.3, transaction_amount=5_000_000_000, tax_reduction=400_000_000)
    assert not any("2021.2.17." in c for c in S.guide(2021, "우회거래", **k)["확인 필요"])
    assert any("제30405호 부칙 제2조" in c for c in S.guide(2020, "우회거래", **k)["확인 필요"])
    # 골프장 승계취득 중과는 2026.1.1. 이후 승계취득분부터(법률 제21308호 부칙 제4조), 고급주택 개정은 2026.7.1.(제5조)
    g = lambda d: A.guide(d, "사치성재산", standard_rate=4, luxury_kind="골프장")
    assert "승계취득" in str(g("2026-03-01")["판정"]) and "제21308호 부칙 제4조" in str(g("2026-03-01")["판정"])
    assert any("부칙 제4조" in c for c in g("2025-12-31")["확인 필요"]) and not any("부칙 제4조" in c for c in g("2026-01-01")["확인 필요"])
    h = A.guide("2026-03-01", "사치성재산", luxury_kind="고급주택")["확인 필요"]
    assert any("67㎡" in c and "부칙 제1조 단서·제5조" in c for c in h)
    # 저가주택 예외(시행령 제28조의2제1호): 대조한 시행본 기간만 판정
    low = lambda d: [x for x in A.guide(d, "다주택", house_count=2, adjusted_area=True, official_price=150_000_000, in_capital_area=False)["판정"] if x["항목"] == "저가주택 예외"][0]["판정"]
    assert low("2024-10-01") == "해당 없음" and low("2025-09-01") == "해당" and low("2025-03-01") == "해당" and low("2025-01-01") == "확인 필요" and low("2026-03-01") == "확인 필요" and low("2026-06-01") == "해당"


def test_low_price_window_boundaries_1226():
    from korean_tax_mcp import acquisition_surcharge as A
    low = lambda d: [x for x in A.guide(d, "다주택", house_count=2, adjusted_area=True, official_price=150_000_000, in_capital_area=False)["판정"] if x["항목"] == "저가주택 예외"][0]["판정"]
    exp = {"2024-12-31": "해당 없음", "2025-01-01": "확인 필요", "2025-01-02": "해당", "2025-08-27": "해당", "2025-08-28": "해당", "2026-01-01": "해당",
           "2026-01-02": "확인 필요", "2026-05-31": "확인 필요", "2026-06-01": "해당"}
    assert {d: low(d) for d in exp} == exp
    h = lambda d: [c for c in A.guide(d, "사치성재산", luxury_kind="고급주택")["확인 필요"] if "부칙 제1조 단서·제5조" in c][0]
    assert "67㎡" in h("2024-03-01") and "67㎡" not in h("2021-03-01") and "대조하지 않았으니" in h("2021-03-01")
# ── residency: 시행령 제4조②(2025.2.28. 개정 — 2025년 출국분부터) 사유 한정, 제4조④ 재외동포 일시 입국 기간 제외 ──
def test_residency_temporary_exit_and_diaspora_notes():
    from korean_tax_mcp.residency.models import ResidencyInput
    from korean_tax_mcp.residency.judgment import stage1
    p = lambda **k: stage1(ResidencyInput(**k)).pending_items
    a = p(judgment_year=2025, domestic_stay_days=200, temporary_exit_days=10)
    assert any("제35349호 부칙 제2조①" in x for x in a) and any("§4④" in x for x in a)
    assert not any("제35349호" in x for x in p(judgment_year=2024, domestic_stay_days=200, temporary_exit_days=10))
    assert not any("§4④" in x for x in p(judgment_year=2024, domestic_stay_days=100))       # 183일 미만이면 뺄 기간이 판정을 바꾸지 않음
    assert not any("§4④" in x for x in p(judgment_year=2015, domestic_stay_days=200))       # 2016.2.17. 신설 전
    assert not any("§4④" in x for x in p(judgment_year=2025, domestic_stay_days=200, family_in_korea=True))   # 주소 있음이면 거소 일수가 판정을 가르지 않음
# ── one_house_exemption_guide: 양도일 경계와 부칙 조 번호(원문 대조 12/26) ──
def test_one_house_boundaries_and_addenda_citations():
    from korean_tax_mcp import one_house_exemption as O
    j = lambda r, k: [x for x in r["판정"] if x["항목"] == k][0]
    base = dict(acquisition_date="2015-01-01", adjusted_area_at_acquisition=False)
    lux = lambda t: j(O.guide(transfer_date=t, transfer_price=1_000_000_000, **base), "고가주택")
    assert lux("2021-12-07")["판정"] == "고가주택" and lux("2021-12-08")["판정"] == "해당 없음" and "법률 제18578호 부칙 제1조제3호·제7조제4항" in lux("2021-12-08")["근거"]
    assert "대통령령 제32654호 제2조" in j(O.guide(transfer_date="2022-05-10", transfer_price=500_000_000, other_houses_disposed_date="2020-06-01", **base), "보유기간 기산일")["근거"]
    m = lambda t: j(O.guide(transfer_date=t, transfer_price=500_000_000, special="혼인", special_date="2016-01-01", **base), "혼인 합가 특례")
    assert m("2024-11-11")["판정"] == "미충족" and m("2024-11-12")["판정"] == "충족" and "대통령령 제34990호 제2조" in m("2024-11-12")["근거"]
    assert "대통령령 제33267호 부칙 제8조" in O.deadline_years(O.D(2023, 1, 12), O.D(2021, 6, 1), True)[2]


# ── family_business_succession_guide: 법률 제19195호 부칙 제7조제2항 단서(원문 대조 12/26) ──
def test_family_business_asset_only_assessment_keeps_five_year_rule():
    from korean_tax_mcp import family_business_succession as G
    ev = [{"event": "가업용 자산 처분", "date": "2025-03-01", "ratio": 30}]
    row = lambda a: [p for p in G.guide("2018-05-01", assessed_before_2023=a, post_events=ev)["판정"] if p["항목"].startswith("사후관리 — 가업용 자산 처분")][0]
    only = G.guide("2018-05-01", assessed_before_2023="자산 처분만", post_events=ev)
    assert only["사후관리 적용"]["구간"] == "5년" and "단서" in only["사후관리 적용"]["설명"] and row("자산 처분만")["판정"] == "해당 없음"
    yes = row(True)
    assert yes["판정"] == "추징 사유" and "자산 처분만" in yes["사유"] and "2023-05-01" in yes["사유"]
    assert "자산 처분만" not in row(None)["사유"]


# ── timing_rules: 지적재조사 증가 면적 취득시기(대통령령 제36129호 부칙 제9조, 12/26 대조) ──
def test_timing_cadastral_area_addenda():
    import json
    from korean_tax_mcp import timing_rules as T
    rows = [r for r in json.load(open(T._DATA_PATH))["규칙"] if r.get("근거", "").endswith("제9호·제9호의2")]
    assert rows and "대통령령 제36129호 부칙 제9조" in rows[0]["예외"] and "신고하거나 결정·경정하는 경우부터" in rows[0]["예외"]
# ── domestic_source_income_guide: 원천징수 호·세율 2020~2025(12/26 대조) ──
def test_domestic_source_withholding_2020_2025_closed():
    from korean_tax_mcp import domestic_source_income as S
    lim = " ".join(S.LIMITS)
    assert "2020~2025 시행본은 대조하지 않음" not in lim and "2019.12.31. 개정에서 끝나" in lim
    assert S._withholding("기타", 2022)[1] == S._withholding("기타", 2026)[1]


# ── offshore_case_guide: 2020년분까지 해외금융계좌 과태료·소명(구 제35조·제34조의3, 12/26 대조) ──
def test_offshore_pre2021_account_sanctions():
    from korean_tax_mcp import offshore_case as O
    d = lambda y: O._duties(y)["해외금융계좌"]["미이행"]
    assert "100분의 20 이하" in d(2019) and "90일" in d(2019) and "구 제35조제4항" in d(2019)
    assert "부칙 제29조" in d(2017) and "조세범 처벌법 제16조(구 제34조의2는 2018.12.31. 삭제)" in d(2018)
    assert "2018.12.31. 개정 전 문언" in d(2018) and "2018.12.31. 개정 전 문언" not in d(2019)
    assert "대조하지 않음" not in d(2020) and "과태료(제90조)와 소명 요건(제56조제1항)" in d(2020) and "부칙 제16조" in d(2020)
    assert "부칙 제27조" in d(2019) and "2019.1.1. 전 위반행위에 적용되는지는 대조하지 않음" in d(2016) and "구 제35조제4항, 2019.1.1." not in d(2016)


# ── vat_exempt_zero_rate_guide: 2019.1.1.~2.11. 관광 여객운송(대통령령 제29535호 부칙 대조 12/26) ──
def test_vat_passenger_gap_cites_decree_addenda():
    from korean_tax_mcp import vat_exempt_zero_rate as V
    r = [x for x in V.guide("2019-01-20", "여객운송", {"transport": "삭도"})["판정"] if x["항목"] == "여객운송"][0]
    assert r["판정"] == "확인 필요" and "대통령령 제29535호 부칙 제2조" in r["근거"] and "2019.2.12. 이후 공급분부터" in r["사유"] and "범위가 적용되지 않는 기간" in r["사유"]


def test_offshore_addenda_16_27_read_together():
    from korean_tax_mcp import offshore_case as O
    for y in (2017, 2020):
        t = O._duties(y)["해외금융계좌"]["미이행"]
        assert "부칙 제16조에 따라 새 조문(제56조)이 적용되는 것은 요구 주체(과세당국) 부분뿐" in t
    assert "2019.1.1. 전부터 보유한 계좌를 신고하는 경우" in O._duties(2020)["해외금융계좌"]["미이행"]
    assert "2019.1.1. 전부터 보유한 계좌" not in O._duties(2017)["해외금융계좌"]["미이행"]


def test_rnd_grant_purpose_limit_by_year():
    from korean_tax_mcp import rnd_requirements as R
    def req(y):
        o = R.guide(y, grant_funded=True)
        return [r for r in o["요건"] if r["요건"].startswith("정부")][0]["내용"], [r for r in o["판정"] if r["항목"] == "정부 출연금 등"][0]["사유"]
    for y in (2020, 2021, 2022):          # 시행령 제9조제1항제2호 2020.2.11. 신설 문언 — 목적 한정
        text, why = req(y)
        assert "연구개발 또는 인력개발 등을 목적으로 받은" in text and "목적으로 받은 것만" in why
    text, why = req(2023)                 # 2023.2.28. 개정, 그 전 발생분은 종전(대통령령 제33264호 부칙 제11조)
    assert "부칙 제11조" in text and "2023.2.28. 전 발생분" in why
    for y in (2019, 2024, 2026):
        text, why = req(y)
        assert "목적으로" not in text and "목적으로" not in why


def test_rnd_fiscal_year_not_calendar():
    from korean_tax_mcp import rnd_requirements as R
    def cost(y, c, m=None):
        return [r for r in R.guide(y, costs=[c], fiscal_start_month=m)["판정"] if c in r["항목"]][0]["판정"]
    # 역년(기본값)은 그대로
    assert R.guide(2021) == R.guide(2021, fiscal_start_month=1)
    # 2020.7.1.~2021.6.30. 사업연도: 2021.1.1. 이후 개시가 아니라 2021 개정(연구전담요원) 전 — 대통령령 제31444호 부칙 제2조
    o = R.guide(2021, fiscal_start_month=7, staff=[{"role": "연구요원"}])
    assert "연구요원과 그 연구업무를" in [r for r in o["요건"] if r["요건"] == "인건비 대상자"][0]["내용"] and "2020-07-01~2021-06-30" in o["사업연도"]
    # 사회보험료: 2024.2.29.이 속하는 과세연도부터(대통령령 제34263호 부칙 제14조) — 2023.7.1.~2024.6.30.은 대상, 2023.2.1.~2024.1.31.은 아님
    assert cost(2024, "사회보험료", 7) == "대상" and cost(2024, "사회보험료", 2) == "대상 아님" and cost(2024, "사회보험료", 3) == "대상"
    # 인공지능 학습용 데이터: 2026.1.1. 이후 발생분(대통령령 제36127호 부칙 제3조) — 2025.7.1.~2026.6.30.은 일부
    assert cost(2026, "인공지능 학습용 데이터", 7) == "조건부" and cost(2026, "인공지능 학습용 데이터") == "대상"
    # 출연금 목적 한정: 2022.7.1.~2023.6.30.은 2023.2.28. 전 발생분만 종전
    g = [r for r in R.guide(2023, grant_funded=True, fiscal_start_month=7)["요건"] if r["요건"].startswith("정부")][0]["내용"]
    assert "부칙 제11조" in g and "목적으로 받은" not in g
    g = [r for r in R.guide(2023, grant_funded=True, fiscal_start_month=2)["요건"] if r["요건"].startswith("정부")][0]["내용"]
    assert "연구개발 또는 인력개발 등을 목적으로 받은" in g
    assert "error" in R.guide(2021, fiscal_start_month=13)


def test_rnd_fiscal_year_review_points():
    from korean_tax_mcp import rnd_requirements as R
    def cost(y, c, m=None):
        return [r for r in R.guide(y, costs=[c], fiscal_start_month=m)["판정"] if c in r["항목"]][0]["판정"]
    # 소프트웨어·클라우드: 2025.2.28.이 속하는 과세연도(대통령령 제35347호 부칙 제3조제1항) — 2024.3.1.~2025.2.28.은 대상, 2024.2.1.~2025.1.31.은 아님
    assert cost(2025, "클라우드 이용료", 3) == "대상" and cost(2025, "클라우드 이용료", 2) == "대상 아님"
    assert cost(2025, "연구용 소프트웨어", 3) == "대상" and cost(2025, "연구용 소프트웨어", 2) == "조건부"
    # 12월 시작(2025.12.1.~2026.11.30.)은 인공지능 데이터 일부, 1월 시작과 미입력은 같음
    assert cost(2026, "인공지능 학습용 데이터", 12) == "조건부"
    assert R.guide(2024, costs=["사회보험료"]) == R.guide(2024, costs=["사회보험료"], fiscal_start_month=1)
    # 2022.3.1.~2023.2.28.: 말일이 2023.2.28.(시행일)이라 걸침 — 부칙 제11조 안내
    g = [r for r in R.guide(2023, grant_funded=True, fiscal_start_month=3)["요건"] if r["요건"].startswith("정부")][0]["내용"]
    assert "부칙 제11조" in g
    # 문구는 실제 쓴 규정의 연도로
    o = R.guide(2021, fiscal_start_month=7, staff=[{"role": "연구요원"}])
    assert "2020년 시행본의 대상자(연구요원)" in o["판정"][0]["사유"]
    # 2015년 개시 사업연도는 막음, 2026 과세연도는 2027년에 끝나는 사업연도가 범위 밖이라고 안내
    assert "error" in R.guide(2016, fiscal_start_month=7) and "error" not in R.guide(2016)
    assert any("2027년에 끝나는" in x for x in R.guide(2026, fiscal_start_month=7)["한계"])


def test_employment_fiscal_year_not_calendar():
    from korean_tax_mcp import employment_requirements as E
    carry = lambda o: [x for x in o["요건"] if x["요건"] == "이월공제"][0]["내용"]
    assert E.guide(2024) == E.guide(2024, fiscal_start_month=1)
    # 2024.7.1.~2025.6.30.은 '2024.12.31.이 속하는 과세연도'(제29조의7제1항) — 새 증가분도 고용증대 선택 가능
    o = E.guide(2025, fiscal_start_month=7)
    assert "고용증대(제29조의7)와 통합고용(제29조의8) 중 선택" in o["그 해에 쓸 수 있는 제도"] and o["과세연도"] == 2025
    assert "만" in E.guide(2025)["그 해에 쓸 수 있는 제도"].split(".")[0]
    # 2025.7.1.~2026.6.30.은 '2025.12.31.이 속하는 과세연도' — 법률 제21223호 부칙 제34조로 종전 규정(직전 과세연도 대비)
    assert "2026년부터의 통합고용" not in E.guide(2026, credit="통합고용", fiscal_start_month=7)["그 해에 쓸 수 있는 제도"]
    assert "2026년부터의 통합고용" in E.guide(2026, credit="통합고용")["그 해에 쓸 수 있는 제도"]
    # 2020.7.1.~2021.6.30.은 2020년에 시작 — 2021.1.1. 이후 개시가 아니라 60세 이상 청년등 범위 전(시행령 일반적 적용례)
    w = [{"age": 62, "age_at_contract": 62}]
    y20 = E.guide(2021, credit="고용증대", workers=w, fiscal_start_month=7)["판정"]
    y21 = E.guide(2021, credit="고용증대", workers=w)["판정"]
    assert y20 != y21
    # 이월공제 10년은 2021.1.1. 이후 신고분(법률 제17759호 부칙 제35조) — 2019.7.1.~2020.6.30.은 기한(2020.9.30.) 안 신고면 5년
    assert "5년(법정신고기한 2020-09-30" in carry(E.guide(2020, credit="고용증대", fiscal_start_month=7))
    assert "신고일이 2021.1.1. 이후면 10년" in carry(E.guide(2020, credit="고용증대", fiscal_start_month=12))
    assert "error" in E.guide(2018, fiscal_start_month=7) and "error" not in E.guide(2018)
    assert any("2027년에 끝나는" in x for x in E.guide(2026, fiscal_start_month=7)["한계"])


def test_employment_fiscal_year_review_points():
    from korean_tax_mcp import employment_requirements as E
    # 2022.7.1.~2023.6.30.은 2022년 개시 — 통합고용 전(법률 제19199호 부칙 제2조)
    assert "error" in E.guide(2023, credit="통합고용", fiscal_start_month=7) and "error" not in E.guide(2023, credit="통합고용")
    # 창업감면 배제 확대는 창업일 기준(법률 제20617호 부칙 제2조) — 2024.7.1.~2025.6.30. 중 2025.2.1. 창업
    o = E.guide(2025, credit="고용증대", fiscal_start_month=7, startup_reduction=True, founded="2025-02-01")
    assert [r for r in o["판정"] if r["항목"] == "창업감면과의 관계"][0]["판정"] == "함께 적용하지 않음"
    assert "2025.1.1. 이후 창업한 경우" in [r for r in o["요건"] if r["요건"] == "다른 감면·공제와의 관계"][0]["내용"]
    o = E.guide(2025, credit="고용증대", fiscal_start_month=7, startup_reduction=True)
    assert [r for r in o["판정"] if r["항목"] == "창업감면과의 관계"][0]["판정"] == "확인 필요"
def test_royalty_service_date_for_3pct_transition():
    from korean_tax_mcp import royalty_withholding as G
    kw = dict(recipient_country="독일", licensed=["용역"], services_performed_in_korea=False)
    # 법률 제14386호 부칙 제11조: 2017.1.1. 전에 국외에서 제공한 인적용역은 종전(국내원천 아님) — 지급일이 2017년이어도 0%
    assert G.guide(payment_date="2017-03-01", services_provided_on="2016-11-30", **kw)["결정"]["구분"] == "0%"
    o = G.guide(payment_date="2017-03-01", **kw)
    assert o["결정"]["구분"] == "확인 필요" and any("services_provided_on" in p for p in o["결정"]["전제"])
    assert G.guide(payment_date="2017-03-01", services_provided_on="2017-01-15", **kw)["결정"]["구분"] == "확인 필요"
    # 선급(2016.12. 지급, 2017.2. 제공)은 부칙이 정하지 않음 — 두 해석을 적고 확인 필요
    pre = G.guide(payment_date="2016-12-01", services_provided_on="2017-02-01", **kw)["결정"]
    assert pre["구분"] == "확인 필요" and any("두 해석" in p for p in pre["전제"])
    assert G.guide(payment_date="2017-03-01", services_provided_on="", **kw)["결정"]["구분"] == "확인 필요"
    assert G.guide(payment_date="2016-12-01", **kw)["결정"]["구분"] == "0%"
    assert "error" in G.guide(payment_date="2017-03-01", services_provided_on="2017/01/15", **kw)


def test_interest_thin_cap_by_fiscal_year_start():
    from korean_tax_mcp import interest_withholding as I
    kw = dict(payment_kind="차입금 이자", payer_type="domestic", related_party=True)
    row = lambda o: [x for x in o["판정"] if x["항목"] == "과소자본·정상이자율·과다이자"][0]
    # 법률 제17651호 부칙 제2조: 2021.1.1. 이후 개시하는 과세연도분부터 — 2020.7.1. 개시 사업연도 중 2021.3. 지급은 구법
    assert row(I.guide("2021-03-01", **kw))["근거"].startswith("국제조세조정에 관한 법률 제22조")
    old = row(I.guide("2021-03-01", fiscal_start_month=7, **kw))
    assert old["근거"].startswith("구 국제조세조정에 관한 법률 제14조·제15조의2") and "구 국제조세조정에 관한 법률 제4조" in old["근거"] and "2020-07-01 개시" in old["사유"]
    assert row(I.guide("2021-08-01", fiscal_start_month=7, **kw))["근거"].startswith("국제조세조정에 관한 법률 제22조")
    # 같은 부칙 제6조: 과다이자는 2019.1.1. 이후 개시 — 2018.7.1. 개시 사업연도 중 2019.3. 지급은 없음
    r = row(I.guide("2019-03-01", fiscal_start_month=7, **kw))
    assert "제15조의2" not in r["근거"] and "2018-07-01 개시 사업연도" in r["사유"]
    assert "제15조의2" in row(I.guide("2019-03-01", **kw))["근거"]
    assert "대조하지 않음" in row(I.guide("2016-03-01", fiscal_start_month=4, **kw))["사유"]
    assert row(I.guide("2021-03-01", fiscal_start_month=1, **kw)) == row(I.guide("2021-03-01", **kw))
    assert "error" in I.guide("2021-03-01", fiscal_start_month=0, **kw) and "error" in I.guide("2021-03-01", fiscal_start_month=True, **kw)


def test_royalty_transfer_pricing_by_fiscal_year_start():
    from korean_tax_mcp import royalty_withholding as G
    kw = dict(recipient_country="독일", licensed=["특허"], related_party=True, amount_krw=50_000_000)
    tp = lambda o: [x for x in o["판정"] if x["항목"] == "이전가격"][0]
    # 법률 제17651호 부칙 제2조: 2021.1.1. 이후 개시 과세연도분부터 — 7월 시작 법인의 2021.3. 지급은 구 제4조·제9조·제11조
    assert tp(G.guide(payment_date="2021-03-01", **kw))["근거"].startswith("국제조세조정에 관한 법률 제7조")
    old = tp(G.guide(payment_date="2021-03-01", fiscal_start_month=7, **kw))
    assert old["근거"].startswith("구 국제조세조정에 관한 법률 제4조") and "2020-07-01 개시 사업연도" in old["사유"]
    # 법률 제19191호 부칙 제2조: 국제거래명세서 금액 면제는 2023.1.1. 이후 개시 — 2022.7.1. 개시 사업연도 중 2023.3. 지급은 면제 없음
    assert "충족(경계값" in tp(G.guide(payment_date="2023-03-01", **kw))["사유"]
    r = tp(G.guide(payment_date="2023-03-01", fiscal_start_month=7, **kw))
    assert "충족(경계값" not in r["사유"] and "금액 면제 기준이 없음" in r["사유"]
    assert "충족(경계값" in tp(G.guide(payment_date="2023-08-01", fiscal_start_month=7, **kw))["사유"]
    assert "대조하지 않음" in tp(G.guide(payment_date="2016-03-01", fiscal_start_month=4, **kw))["사유"]
    assert G.guide(payment_date="2021-03-01", fiscal_start_month=1, **kw) == G.guide(payment_date="2021-03-01", **kw)
    assert "error" in G.guide(payment_date="2021-03-01", fiscal_start_month=13, **kw)


def test_business_income_asset_sale_by_submission_date():
    from korean_tax_mcp import business_income as B
    row = lambda o: [r for r in o["판정"] if r["항목"] == "성실신고확인"][0]
    # 대통령령 제30395호 부칙 제12조: 2020.2.11. 이후 제출하는 성실신고확인서부터 — 2018 과세기간은 기한 안 신고면 포함, 뒤늦게 처음 내면 제외
    r = row(B.guide(2018, "제조업", revenue_curr=800_000_000, asset_sale_curr=100_000_000))
    assert r["판정"] == "대상" and "기한후신고" in r["사유"] and "부칙 제12조" in r["근거"]
    r = row(B.guide(2019, "제조업", revenue_curr=800_000_000, asset_sale_curr=100_000_000))
    assert r["판정"] == "대상 아님" and "부칙 제12조" in r["근거"]


def test_interest_insurance_change_addenda_in_limits():
    from korean_tax_mcp import interest_income as I
    lim = " ".join(I.guide(payment_date="2024-03-01", income_type="저축성보험 보험차익", facts={})["한계"])
    # 대통령령 제25193호 부칙 제3조제2항(2014.2.21. 이후 변경 계약분), 제24356호 부칙 제5조 단서(2013.2.15. 이후 변경분), 제35608호 부칙 제3조
    assert "제25193호 부칙 제3조제2항" in lim and "제24356호 부칙 제5조 단서" in lim and "제35608호 부칙 제3조" in lim
    assert "2025.6.30.까지 체결" in lim and "종신형 연금보험에는 적용하지 않음" in lim
def test_acquisition_surcharge_2020_transition_addenda():
    from korean_tax_mcp import acquisition_surcharge as A
    for case in ("법인 주택", "다주택"):
        out = A.guide("2021-03-02", case, house_count=2, adjusted_area=True)
        joined = " ".join(out["확인 필요"])
        # 법률 제17473호 부칙 제6조: 2020.7.10. 이전 매매계약(계약금 증빙)은 종전 규정
        assert "2020.7.10." in joined and "법률 제17473호 부칙 제6조" in joined
    rules = " ".join(A.guide("2021-03-02", "다주택", house_count=2)["주택 수 판단"])
    # 같은 부칙 제3조·제7조: 2020.8.12. 전 계약한 입주권·분양권·오피스텔은 주택 수에서 제외
    assert "법률 제17473호 부칙 제3조·제7조" in rules
    gift = A.guide("2021-03-02", "주택 무상취득", official_price=500_000_000, adjusted_area=True)
    assert "부칙 제6조" not in " ".join(gift.get("확인 필요", []))
    city = A.guide("2021-03-02", "대도시 법인", is_housing=True, corp_event="설립", years_since_event=1)
    assert "제13조제2항·제13조의2" in " ".join(city["확인 필요"])
    land = A.guide("2021-03-02", "대도시 법인", is_housing=False, corp_event="설립", years_since_event=1)
    assert "부칙 제6조" not in " ".join(land.get("확인 필요", []))
    both = A.guide("2021-03-02", "주택 중과+사치성재산", luxury_kind="고급주택")
    assert "부칙 제6조" in " ".join(both.get("확인 필요", []))


def test_acquisition_surcharge_addenda_do_not_change_verdicts():
    from korean_tax_mcp import acquisition_surcharge as A
    # 부칙 줄은 확인 필요·주택 수 판단에만 더함 — 결론·세율은 그대로(시행일 2020.8.12. 이후 취득분 기준)
    out = A.guide("2021-03-02", "다주택", standard_rate=4, house_count=3, adjusted_area=True)
    assert out["세율"]["값"] == "12%" and out["결론"].startswith("중과 대상")
    corp = A.guide("2024-05-02", "법인 주택", standard_rate=4)
    assert corp["세율"]["값"] == "12%"


def test_acquisition_surcharge_2026_self_report_addenda():
    from korean_tax_mcp import acquisition_surcharge as A
    # 법률 제21308호 부칙 제6조: 2026.1.1. 전에 취득한 주택이 그 뒤 중과세율 적용대상이 되면 제20조제2항(60일 신고·납부)
    for d in ("2024-05-02", "2026-03-02"):
        out = A.guide(d, "다주택", house_count=2, adjusted_area=True, temporary_two_home=True)
        rec = " ".join(out["추징"])
        assert "법률 제21308호 부칙 제6조" in rec and "60일" in rec and "제20조제2항" in rec
    plain = A.guide("2024-05-02", "다주택", house_count=3, adjusted_area=True)
    assert "부칙 제6조" not in " ".join(plain.get("추징") or [])
    assert "'법인 등이'" in rec and "추정" in rec
    outside = A.guide("2024-05-02", "다주택", house_count=2, adjusted_area=False)
    assert "제21308호" not in " ".join(outside.get("추징") or [])
    assert plain["세율"]["값"] == "12%"
def test_timing_local_tax_2024_addenda():
    from korean_tax_mcp import timing_rules as T
    out = T.lookup(tax="지방", kind="징수권 소멸시효 기산일")
    rows = [r for r in (out.get("규칙") or out.get("결과") or []) if "제39조" in r.get("근거", "")]
    # 법률 제17768호 부칙 제1조제5호(제39조제1항~제4항 2024.1.1. 시행)·제2조(제1항·제3항·제4항은 그 이후 성립분부터)
    assert rows and all("법률 제17768호" in r.get("예외 적용", "") and "부칙 제1조제5호" in r["예외 적용"] for r in rows)
    pen = T.lookup(tax="지방", kind="납세의무 성립", keyword="가산세")
    prow = [r for r in (pen.get("규칙") or pen.get("결과") or []) if "제34조제1항제12호" in r.get("근거", "")]
    assert len(prow) == 3 and all("부칙 제7조" in r["예외 적용"] for r in prow)
    assert all("제1항·제3항·제4항은 그 이후 납세의무가 성립하는 분부터 적용(부칙 제2조)" in r["예외 적용"] for r in rows)
    late = [r for r in prow if "제56조제1항제2호의2" in r.get("시기", "")]
    assert late and "같은 부칙 제6조" in late[0]["예외 적용"] and "법률 제20629호 부칙 제3조" in late[0]["예외 적용"]
    fix = T.lookup(tax="지방", kind="납세의무 확정")
    frow = [r for r in (fix.get("규칙") or fix.get("결과") or []) if r.get("근거", "") == "지방세기본법 제35조제2항"]
    assert frow and "부칙 제8조" in frow[0]["예외 적용"] and "제1호(특별징수하는 지방소득세)는 이 부칙들과 무관" in frow[0]["예외 적용"]


def test_acquisition_surcharge_decree_addenda_2025_2026():
    from korean_tax_mcp import acquisition_surcharge as A
    # 대통령령 제35477호 부칙 제2조: 수도권 밖 2억원 이하 저가주택 예외는 2025.1.2. 이후 취득분부터
    early = A._low_price(150_000_000, False, A.date(2025, 2, 3))
    assert early[0] == "예외" and "제35477호" in early[1] and "부칙 제2조" in early[1]
    later = A._low_price(150_000_000, False, A.date(2025, 9, 1))
    assert later[0] == "예외" and "제35477호" not in later[1]
    assert A._low_price(150_000_000, False, A.date(2025, 1, 1))[0] == "확인 필요"
    assert A._low_price(150_000_000, True, A.date(2025, 2, 3))[0] == "아님"
    # 대통령령 제36736호 부칙 제2조: 2026.10.1. 이후 성립분은 개정 제28조의5제1항, 2026.8.26. 이전 계약은 종전
    new = " ".join(A.guide("2026-10-05", "다주택", house_count=2, adjusted_area=True, temporary_two_home=True)["추징"])
    assert "제36736호 부칙 제2조제1항" in new and "2026.8.26." in new
    old = " ".join(A.guide("2026-09-15", "다주택", house_count=2, adjusted_area=True, temporary_two_home=True)["추징"])
    assert "제36736호" not in old
    edge = lambda d: "제36736호" in " ".join(A.guide(d, "다주택", house_count=2, adjusted_area=True, temporary_two_home=True)["추징"])
    assert not edge("2026-09-30") and edge("2026-10-01")
def test_acquisition_surcharge_count_low_price_addenda():
    from korean_tax_mcp import acquisition_surcharge as A
    # 대통령령 제35477호 부칙 제2조: 제28조의4제6항제1호가목(주택 수에서 빼는 저가주택) 개정규정도 2025.1.2. 이후 취득분부터
    chk = lambda d, n: " ".join(A.guide(d, "다주택", house_count=n, adjusted_area=True)["확인 필요"])
    assert A.COUNT_LOW_NEW in chk("2025-01-02", 3) and A.COUNT_LOW_OLD not in chk("2025-01-02", 3)
    assert A.COUNT_LOW_OLD in chk("2025-01-01", 3) and A.COUNT_LOW_NEW not in chk("2025-01-01", 3)
    assert A.COUNT_LOW_NEW in chk("2026-12-01", 2)
    assert "2026.1.2. 시행본" in chk("2026-03-01", 3) and "2026.1.2. 시행본" not in chk("2026-06-01", 3) and "2026.1.2. 시행본" not in chk("2026-01-01", 3)
    assert "제28조의4제6항" not in chk("2025-03-01", 1)
    assert "수도권 밖 2억원" in A.COUNT_LOW_NEW and "as_of=취득일" in A.COUNT_LOW_OLD
    assert any("제28조의4제6항제1호가목" in x for x in A.COUNT_RULES)
def test_substance_cfc_threshold_2027_filing():
    from korean_tax_mcp import substance_attribution as S
    # 법률 제22146호 부칙 제2조: 제27조제1항제1호(15% 미만)는 2027.1.1. 이후 신고분부터 — 과세연도가 아니라 신고일로 가름
    for y in (2021, 2022, 2024, 2026):
        t = S._cfc(y)[1]
        assert "제22146호 부칙 제2조" in t and "신고일로 가름" in t and "2026.12.31.까지 신고했으면 위 기준" in t
    # 제31조: 배당간주금액은 사업연도 종료일 다음 날부터 60일이 되는 날이 속하는 내국인 과세연도 — 역년 2025 사업연도는 2026 과세연도분, 신고 2027년
    assert "신고가 대개 2027년이어서 15% 미만" in S._cfc(2025)[1] and "기한후신고·수정신고" not in S._cfc(2025)[1]
    assert "신고가 대개 2028년이어서 15% 미만" in S._cfc(2026)[1]
    assert "신고가 대개 2026년 — 제31조" in S._cfc(2024)[1] and "기한후신고·수정신고" in S._cfc(2024)[1]
    assert "15% 이하" in S._cfc(2021)[1] and "70%" in S._cfc(2022)[1]
    assert "제22146호" not in S._cfc(2020)[1] and "제22146호" not in S._cfc(2016)[1]
