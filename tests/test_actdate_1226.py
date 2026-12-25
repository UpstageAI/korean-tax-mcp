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
    # 법인 2020 사업연도에 2019년 거래가 들어 있을 수 있음 — 그 거래분은 종전 기준
    e = _link4(2020, actor="법인", holdings=(), structures=("특수관계 거래",), fraud=True)["효과"]
    assert "2019년에 한 거래가 이 사업연도에 들어 있으면" in e
    assert "2019년에 한 거래가" not in _link4(2020, fraud=True)["효과"]
    assert "2019년에 한 거래가" not in _link4(2021, actor="법인", holdings=(), structures=("특수관계 거래",), fraud=True)["효과"]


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
    assert T.guide("2026-03-01", "외국법인", "비과세·면제", "인적용역", accrual_date="2026/01/01") == {"error": "accrual_date는 YYYY-MM-DD"}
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


# ── 사업연도가 역년과 다른 법인: 경계를 넘는 사업연도의 반대쪽 안내 ──
def test_offshore_noncalendar_corporate_notes():
    corp = dict(actor="법인", holdings=(), structures=("특수관계 거래",))
    e19 = _link4(2019, fraud=True, **corp)["효과"]
    assert "2020.1.1. 이후에 한 거래가 이 사업연도에 들어 있으면" in e19 and "'역외거래' 기준" in e19
    e18 = _link4(2018, fraud=True, **corp)["효과"]
    assert "2019.1.1. 이후에 끝나면 납세의무가 2019년에 성립" in e18
    assert "2019.1.1. 이후에 끝나면" in _link4(2018, no_return=True, **corp)["효과"]
    # 개인(역년 과세기간)과 경계가 아닌 연도에는 붙지 않음
    assert "이후에 끝나면" not in _link4(2018, fraud=True)["효과"] and "2020.1.1. 이후에 한 거래" not in _link4(2019, fraud=True)["효과"]
    assert "이후에 끝나면" not in _link4(2019, fraud=True, **corp)["효과"] and "2020.1.1. 이후에 한 거래" not in _link4(2018, fraud=True, **corp)["효과"]
