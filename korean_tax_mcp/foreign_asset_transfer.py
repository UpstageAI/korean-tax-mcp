"""국외자산 양도소득 납세의무·과세 방식 판정 — 소득세법 제118조의2~제118조의8, 제118조제2항(2020.1.1. 이후 양도한 국외주식).

대조한 조문(법제처 연혁본, 2026-12-26 — 조회한 시행본과 받아 둔 2026.12.24.·2027.1.1. 시행본 전문):
- 제118조의2 — 2016.1.25.·2019.1.1. 시행본(조회), 2026.12.24.·2027.1.1. 시행본: 본문 괄호 '해당 자산의 양도일까지 계속 5년 이상
  국내에 주소 또는 거소를 둔 자만 해당'과 단서(외화차입금 환차익 제외)가 모두 같은 문언. 제3호(주식등)는 2019.12.31. 삭제.
- 제118조 — 2022.2.18. 시행본(조회)·2026.12.24.·2027.1.1. 시행본: 제2항 '제94조제1항제3호다목 … 양도소득세액의 계산에 관하여는
  제118조의2부터 제118조의4까지 및 제118조의6을 준용'(<신설 2017.12.19, 2019.12.31> — 제1호 국외주식은 2019.12.31. 개정으로 들어감).
- 제118조의5·제118조의7 — 2019.1.1. 시행본(조회, 국외주식 10%·20%와 호별 기본공제), 2026.12.24.·2027.1.1. 시행본.
- 제118조의8 — 2016.1.25. 시행본(조회, 국외 주식등은 예정신고 준용에서 제외, 장기보유 특별공제 배제), 2026.12.24.·2027.1.1. 시행본.
- 제105조제1항 — 2022.2.18. 시행본(조회), 2026.12.24.·2027.1.1. 시행본. 제103조제1항 — 2022.2.18.·2026.12.24. 시행본(2027.1.1. 시행본은 제1항 단서에
  장기거주주택 공제가 더해졌으나 제2호 주식등 칸은 같음). 제104조제1항제12호·제110조제1항 — 2026.12.24. 시행본.
- 시행령 제154조제1항·제178조의2~제178조의5 — 2026.12.24.·2027.1.1. 시행본, 제178조의7 — 2025.6.1.(조회)·2026.12.24.·2027.1.1. 시행본.
- 법률 제16834호(2019.12.31.) 부칙 제1조·제18조 — 2020.1.1. 전에 양도한 국외 주식등은 종전 규정.
- 국세청 사전-2024-법규재산-0409(2024.6.27.) — 2023.10.20. 해외상장 ETF를 양도한 귀국 5년 미만 거주자에 대해 '국외자산 양도에 대한
  납세의무는 해당 자산의 양도일까지 계속 5년 이상 국내에 주소 또는 거소를 둔 거주자에게 있는 것'이라고 회신(회신 이유는 보지 않음).
요건은 양도일로 가른다. 국외주식 세액은 계산 MCP stock_capital_gains_tax(2020.1.1. 이후 양도분)로 넘긴다.
"""
import calendar
from datetime import date, timedelta

from .exit_tax_requirements import _d, _years_end
from .rows import row as _j

L = "소득세법"
START = date(2016, 1, 1)         # 2016.1.1.~1.24. 양도분은 2016.1.25. 시행본 문언으로 봄(추정 — 한계에 적음)
SHARES_MOVED = date(2020, 1, 1)  # 법률 제16834호 부칙 제1조·제18조 — 국외 주식등은 2020.1.1. 이후 양도분부터 제94조제1항제3호다목
LAST = date(2027, 12, 31)        # 대조한 시행본(2027.1.1.)의 끝
KINDS = ("토지·건물", "부동산에 관한 권리", "기타자산", "국외주식")
ITEM = {"토지·건물": "제1호", "부동산에 관한 권리": "제2호", "기타자산": "제5호"}
RULING = "국세청 사전-2024-법규재산-0409(2024.6.27.)"
RULING_NOTE = RULING + "는 2023.10.20. 양도한 해외상장 ETF에 5년 요건을 적용함"

ADDENDA = [
    {"부칙": "법률 제16834호(2019.12.31.) 부칙 제1조·제18조", "기준": "양도일 2020.1.1. 이후",
     "내용": "국외 주식등이 국외자산(구 제118조의2제3호)에서 빠져 제94조제1항제3호다목 주식등으로 — 세율 제104조제1항제12호, 기본공제는 국내 주식과 같은 칸(제103조제1항제2호). "
            "그 전에 양도한 국외 주식등은 종전 규정(구 제118조의5제1항제2호 10%·20%, 구 제118조의7제1항제2호)"},
    {"부칙": "법률 제16834호(2019.12.31.) — 제118조제2항제1호(국외주식)를 더함", "기준": "양도일 2020.1.1. 이후",
     "내용": "국외주식의 양도소득세액 계산에 제118조의2~제118조의4·제118조의6 준용 — " + RULING_NOTE},
]
VERIFIED = [
    f"{L} 제118조의2 — 2016.1.25.·2019.1.1. 시행본(조회), 2026.12.24.·2027.1.1. 시행본 — 5년 거주 괄호와 환차익 단서 같은 문언",
    f"{L} 제118조 — 2022.2.18. 시행본(조회), 2026.12.24.·2027.1.1. 시행본 — 제2항 국외주식 준용",
    f"{L} 제118조의5·제118조의7 — 2019.1.1. 시행본(조회), 2026.12.24.·2027.1.1. 시행본",
    f"{L} 제118조의8 — 2016.1.25. 시행본(조회), 2026.12.24.·2027.1.1. 시행본",
    f"{L} 제105조제1항 — 2022.2.18. 시행본(조회), 2026.12.24.·2027.1.1. 시행본",
    f"{L} 제103조제1항 — 2022.2.18. 시행본(조회), 2026.12.24. 시행본(2027.1.1. 시행본은 제1항 단서에 장기거주주택 공제가 더해졌고 제2호 주식등 칸은 같음)",
    f"{L} 제104조제1항제12호·제110조제1항 — 2026.12.24. 시행본(해마다의 세율은 계산 MCP 몫)",
    f"{L} 시행령 제154조제1항·제178조의2~제178조의5 — 2026.12.24.·2027.1.1. 시행본, 제178조의7 — 2025.6.1.(조회)·2026.12.24.·2027.1.1. 시행본",
    "법률 제16834호(2019.12.31.) 부칙 제1조·제18조",
    RULING + " — 사실관계·질의·회신 요지 확인(회신 이유는 보지 않음)",
]
LIMITS = [
    "양도일 현재 거주자인지는 넣은 값을 쓴다 — 판정은 residency_check",
    "주소·거소 구간은 넣은 대로 센다 — 관광·질병 치료 등 명백하게 일시적인 출국 기간은 거소 기간으로 보므로(시행령 제4조제2항) 그 기간을 구간 안에 넣어야 끊기지 않는다",
    "2017.1.1.~2018.12.31. 양도분의 5년 괄호·환차익 단서는 2016.1.25.·2019.1.1. 시행본과 같은 문언으로 본다(두 시행본이 같음 — 그 사이 시행본은 대조하지 않음, 추정). "
    "2016~2018년 양도분의 세율·기본공제(제118조의5·제118조의7)는 2019.1.1. 시행본 문언으로 본다(추정)",
    "국외 부동산 등의 세액은 계산하지 않는다 — 계산 MCP 0.106.0에는 국외 부동산 등 양도소득 계산 도구가 없어 기본세율(제55조제1항)·기본공제로 따로 계산",
    "2020~2021년 양도한 국외주식의 기본공제 칸(제103조제1항제2호)·예정신고 제외(제105조제1항 괄호)는 2022.2.18. 시행본 문언으로 본다(추정)",
    "2017~2019년 양도한 국외 주식등이 예정신고 대상에서 빠지는지는 2016.1.25. 시행본 제118조의8 괄호로 본다(추정)",
    "국외 부동산 등의 예정신고 기한(양도일이 속하는 달의 말일부터 2개월, 제105조제1항제1호)과 확정신고 기간(제110조제1항)은 2022.2.18.·2026.12.24. 시행본 문언으로 보며 그 밖의 해는 같은 기한으로 본다(추정). 공휴일로 기한이 늦춰지는 것은 반영하지 않는다",
    "2020.1.1. 이후 양도한 국외주식에 5년 요건을 적용하는 근거는 제118조제2항 준용 문언과 국세청 사전답변 한 건(2023년 양도 해외상장 ETF)이다 — 다른 해·다른 종류의 국외주식도 같다고 본다(추정)",
    "2016.1.1.~1.24. 양도분은 2016.1.25. 시행본 문언으로 본다(추정)",
    "재외동포가 관광·질병 치료 등으로 명백하게 일시적으로 입국한 기간은 거소 기간으로 보지 않는다(시행령 제4조제4항) — 그 기간은 구간에서 빼고 넣는다",
    "국외 주택에 1세대1주택 비과세가 적용되지 않는지는 판정하지 않는다 — 비과세 요건 문언('국내에 1주택', 시행령 제154조제1항)만 보여 준다",
    "외국에 낸 세금이 공제 대상 세액(시행령 제178조의7제1항 — 개인의 양도소득금액을 과세표준으로 과세된 세액·그 부가세액)인지는 판정하지 않는다",
]


def _run_start(transfer, periods):
    """양도일까지 끊김 없이 이어진 주소·거소의 첫날 → (첫날 또는 None, 구간 표)."""
    days, rows = set(), []
    for i, p in enumerate(periods):
        if not isinstance(p, dict) or p.get("kind") not in ("주소", "거소") or not p.get("start"):
            raise ValueError(f"residence_periods[{i}]는 {{kind: 주소|거소, start: YYYY-MM-DD, end?: YYYY-MM-DD}}")
        a = _d(p["start"], f"residence_periods[{i}].start")
        b = _d(p["end"], f"residence_periods[{i}].end") if p.get("end") else transfer
        if b < a:
            raise ValueError(f"residence_periods[{i}]의 end({b})가 start({a})보다 앞섬")
        first = a + timedelta(days=1) if p["kind"] == "거소" else a     # 거소는 입국한 날의 다음 날부터(시행령 제4조제1항)
        hi = min(b, transfer)
        n = (hi - first).days + 1 if hi >= first else 0
        rows.append({"구분": p["kind"], "넣은 구간": f"{a.isoformat()}~{b.isoformat()}",
                     "센 구간": f"{first.isoformat()}~{hi.isoformat()}" if n else "양도일 뒤", "일수": n})
        days.update(first + timedelta(days=k) for k in range(n))
    if transfer not in days:
        return None, rows
    lo = transfer
    while lo - timedelta(days=1) in days:
        lo -= timedelta(days=1)
    return lo, rows


def _preliminary_due(d):
    """양도일이 속하는 달의 말일부터 2개월 — 그 2개월 뒤 달의 말일(공휴일 연장은 하지 않음)."""
    m = d.month + 2
    y, m = d.year + (m - 1) // 12, (m - 1) % 12 + 1
    return date(y, m, calendar.monthrange(y, m)[1])


def _regime(d, kind):
    """양도일·자산 종류별 소득 구분·세율·기본공제·신고."""
    final = f"다음 해 5월 1일~5월 31일 확정신고({d.year + 1}.5.1.~5.31., {L} 제110조제1항 — 국외자산은 제118조의8로 준용)"
    if kind != "국외주식":
        due = _preliminary_due(d)
        return {"소득 구분": f"국외자산 양도소득 — {L} 제118조의2{ITEM[kind]}"
                          + (" (기타자산·미등기 부동산에 관한 권리, 시행령 제178조의2제4항)" if kind == "기타자산" else ""),
                "세율": f"제55조제1항 기본세율({L} 제118조의5제1항 — 2019.1.1. 시행본 제1호, 2026.12.24. 시행본 같은 내용)",
                "기본공제": f"국외자산 양도소득금액에서 연 250만원({L} 제118조의7제1항) — 국내 자산의 기본공제(제103조)와 따로 정한 조문",
                "장기보유 특별공제": f"공제하지 않음({L} 제118조의8 단서 — 2016.1.25.·2026.12.24. 시행본)",
                "예정신고": f"양도일이 속하는 달의 말일부터 2개월 — {due.isoformat()}까지({L} 제118조의8 → 제105조제1항제1호, 공휴일로 늦춰지는 것은 반영하지 않음)",
                "확정신고": final}
    if d < SHARES_MOVED:
        return {"소득 구분": f"국외자산 양도소득 — 구 {L} 제118조의2제3호(주식등, 2019.12.31. 삭제 전 — 법률 제16834호 부칙 제18조로 종전 규정)",
                "세율": f"구 {L} 제118조의5제1항제2호 — 중소기업 주식등 10%, 그 밖의 주식등 20%(2019.1.1. 시행본)",
                "기본공제": f"구 {L} 제118조의7제1항제2호 — 국외 주식등 양도소득금액에서 연 250만원(국외 부동산 등과 따로, 2019.1.1. 시행본)",
                "예정신고": f"없음 — 제118조의8이 국외 주식등을 예정신고 준용에서 뺌(2016.1.25. 시행본 괄호, 2017~2019년 양도분은 같은 문언으로 봄 — 추정)",
                "확정신고": final}
    return {"소득 구분": f"주식등 양도소득 — {L} 제94조제1항제3호다목(외국법인이 발행했거나 외국 시장에 상장된 주식등), "
                      f"세액 계산은 제118조의2~제118조의4·제118조의6 준용({L} 제118조제2항)",
            "세율": f"{L} 제104조제1항제12호 — 중소기업 주식등과 그 밖의 주식등으로 나뉨(계산 MCP stock_capital_gains_tax)",
            "기본공제": f"국내 주식등과 같은 칸에서 연 250만원({L} 제103조제1항제2호, 2022.2.18.·2026.12.24. 시행본 — 같은 해 국내 주식 양도에서 쓴 공제가 있으면 그만큼 줄어듦)",
            "예정신고": f"없음 — {L} 제105조제1항 괄호(제94조제1항제3호다목 제외, 2022.2.18.·2026.12.24. 시행본)",
            "확정신고": final}


def guide(transfer_date=None, asset_kind=None, resident=None, residence_periods=None, residence_start=None, foreigner=None,
          house=None, fx_loan=None, foreign_tax=None, sme=None, transfer_price=None, acquisition_price=None, expenses=None):
    if transfer_date is None:
        return {"요건": [f"양도일 현재 거주자({L} 제1조의2)",
                       f"양도일까지 계속 5년 이상 국내에 주소 또는 거소를 둠({L} 제118조의2 본문 괄호 — 2020.1.1. 이후 양도한 국외주식도 제118조제2항 준용, {RULING})"],
                "자산 종류": list(KINDS),
                "과세 방식": [{"구분": "국외 부동산 등(2026년 양도 예)", **_regime(date(2026, 6, 1), "토지·건물")},
                           {"구분": "국외주식(2019.12.31. 전 양도)", **_regime(date(2019, 6, 1), "국외주식")},
                           {"구분": "국외주식(2020.1.1. 이후 양도)", **_regime(date(2026, 6, 1), "국외주식")}],
                "부칙별 적용 시점": ADDENDA, "적용 기준": "양도일(transfer_date)로 조문을 고른다",
                "안내": "transfer_date·asset_kind와 resident, residence_periods(또는 residence_start)를 넣으면 납세의무와 과세 방식, 계산 MCP 인자를 돌려줍니다.",
                "다음 단계": ["양도일·자산 종류·주소·거소 구간을 넣어 다시 부름"], "한계": LIMITS, "확인 시행본": VERIFIED}
    try:
        d = _d(transfer_date, "transfer_date")
        if not START <= d <= LAST:
            raise ValueError("transfer_date는 2016-01-01~2027-12-31 — 그 밖의 시행본은 대조하지 않음")
        if asset_kind not in KINDS:
            raise ValueError(f"asset_kind는 {' | '.join(KINDS)}")
        given = _d(residence_start, "residence_start") if residence_start else None
        if given and given > d:
            raise ValueError(f"residence_start({given})가 양도일({d})보다 뒤")
        lo, rows_p = _run_start(d, residence_periods) if residence_periods else (given, None)
        for k, v in (("transfer_price", transfer_price), ("acquisition_price", acquisition_price), ("expenses", expenses)):
            if v is not None and int(v) < 0:
                raise ValueError(f"{k}는 0 이상")
    except ValueError as e:
        return {"error": "입력 확인 필요", "문제": [str(e)]}

    share_new = asset_kind == "국외주식" and d >= SHARES_MOVED
    J, check = [], []
    basis5 = f"{L} 제118조의2 본문 괄호" + (f", 제118조제2항(세액 계산 준용) — {RULING_NOTE}" if share_new else "")
    J.append(_j("적용 조문", "해당", _regime(d, asset_kind)["소득 구분"],
                "법률 제16834호 부칙 제18조" if asset_kind == "국외주식" else f"{L} 제118조의2"))

    if resident is None:
        J.append(_j("양도일 현재 거주자", "확인 필요", "resident를 넣지 않음", f"{L} 제1조의2"))
        check.append("양도일 현재 거주자인지(resident) — residency_check로 판정")
    else:
        J.append(_j("양도일 현재 거주자", "충족" if resident else "미충족",
                    "거주자(넣은 값)" if resident else f"비거주자(넣은 값) — 비거주자는 국내원천소득만 과세({L} 제3조제2항)", f"{L} 제1조의2, 제3조"))

    calc = None
    if lo is None and residence_periods and resident:
        v5, why = "확인 필요", f"거주자라고 넣었는데 넣은 주소·거소 구간이 양도일 {d}에 닿지 않음"
        check.append("주소·거소 구간의 끝(end)이 양도일 전이면 양도일까지 이어지는지 확인 — 거주자라면 양도일에도 국내 주소·거소가 있어야 함")
    elif lo is None and residence_periods:
        v5, why = "미충족", f"양도일 {d}에 국내 주소·거소 구간이 없음 — '양도일까지 계속'을 채우지 못함"
    elif lo is None:
        v5, why = "확인 필요", "residence_periods(주소·거소 구간) 또는 residence_start(끊김 없이 이어진 첫날)가 필요"
        check.append("양도일까지 끊김 없이 국내에 주소·거소를 둔 구간(residence_periods) 또는 그 첫날(residence_start)")
    else:
        five = _years_end(lo, 5)
        v5 = "충족" if d >= five else "미충족"
        why = (f"끊김 없는 주소·거소 {lo}~{d} — 첫날부터 5년이 되는 날 {five}" + ("까지 채움" if v5 == "충족" else "에 못 미침"))
        calc = {"이어진 첫날": lo.isoformat(), "5년이 되는 날": five.isoformat(),
                "셈법": "주소는 둔 날부터(시행령 제2조의2제1항제1호), 거소는 입국한 날의 다음 날부터(시행령 제4조제1항) 세어 양도일에서 거꾸로 끊김 없이 이어진 첫날을 찾고, "
                       "그날을 넣어 5년이 되는 날(민법 제160조)까지 양도일이 닿는지 봄"}
        if rows_p is not None:
            calc["구간별 일수"] = rows_p
            if given and given != lo:
                check.append(f"넣은 residence_start({given})와 구간으로 찾은 첫날({lo})이 다름 — 구간으로 찾은 값을 씀")
        elif given:
            check.append("residence_start를 그대로 씀 — residence_periods로 구간을 넣으면 날짜로 센다")
    J.append(_j("양도일까지 계속 5년 이상 국내 주소·거소", v5, why, basis5 + ", 시행령 제2조의2·제4조"))
    if v5 != "충족":
        check.append("관광·질병 치료 등으로 명백하게 일시적인 출국 기간은 거소 기간으로 봄(시행령 제4조제2항) — 그런 출국이 있었다면 구간을 이어 넣기")

    vals = [r["판정"] for r in J[1:]]
    regime = _regime(d, asset_kind)
    if "미충족" in vals:
        concl = "납세의무 없음(입력 사실 기준) — " + " · ".join(r["항목"] for r in J[1:] if r["판정"] == "미충족") + " 미충족"
        if resident is False and asset_kind == "국외주식":
            check.append("비거주자가 양도한 국외주식이 내국법인 발행 주식(외국 시장 상장)이면 국내원천소득인지 따로 봄 — domestic_source_income_guide")
    elif all(v == "충족" for v in vals):
        concl = "국외자산 양도소득 납세의무 있음(입력 사실 기준)" if not share_new else "국외주식 양도소득 납세의무 있음(입력 사실 기준)"
    else:
        concl = "확인 필요 — 아래 사항을 채우면 다시 판정"

    notes = []
    if foreigner:
        notes.append(_j("외국인 거주자", "참고", f"과세기간 종료일 10년 전부터 국내 주소·거소 합계가 5년 이하인 외국인 거주자는 국외에서 발생한 소득을 국내에서 지급받거나 국내로 송금한 것만 과세({L} 제3조제1항 단서) — "
                                         "국외자산 양도소득에 이 단서가 함께 걸리는지는 이 도구가 판정하지 않음", f"{L} 제3조제1항"))
        check.append("외국인 거주자 — 제3조제1항 단서(10년 중 5년 이하, 국내 지급·송금분만 과세)와의 관계는 그해 해석으로 확인")
    if house and asset_kind == "토지·건물":
        notes.append(_j("1세대1주택 비과세", "확인 필요", "제118조의8이 제89조를 준용하지만 비과세 요건 문언은 '1세대가 양도일 현재 국내에 1주택을 보유'(시행령 제154조제1항) — 국외 주택에 적용되는지는 판례·해석으로 확인",
                        f"{L} 제89조제1항제3호·제118조의8, 시행령 제154조제1항(2026.12.24. 시행본)"))
        check.append("국외 주택의 1세대1주택 비과세 — 시행령 제154조제1항 '국내에 1주택' 문언과 판례·해석으로 확인")
    if fx_loan:
        notes.append(_j("외화차입금 환차익", "제외", "국외에서 외화를 빌려 취득한 자산의 양도소득에 들어 있는 외화차입금 환율변동 이익은 양도소득에서 뺌",
                        f"{L} 제118조의2 단서" + (" — 제118조제2항 준용" if share_new else "")))
    if foreign_tax:
        notes.append(_j("외국납부세액", "선택", "외국에서 그 양도소득에 세금을 냈거나 낼 것이 있으면 세액공제(한도: 국외자산 양도소득 산출세액 × 해당 자산 소득금액 ÷ 국외자산 소득금액 합계) 또는 필요경비 산입 가운데 하나를 고름 — "
                                       "신청서는 확정신고(예정신고 포함) 기한 안에 냄. 계산 MCP individual_foreign_tax_credit은 종합소득(제57조)용이라 여기에 쓰지 않음",
                        f"{L} 제118조의6제1항" + (" — 제118조제2항 준용" if share_new else "") + ", 시행령 제178조의7"))
    notes.append(_j("양도가액·취득가액과 환산", "참고", "실지거래가액, 확인할 수 없으면 그 나라의 시가(시행령 제178조의3) — 원화 환산은 대금을 받거나 낸 날의 기준환율·재정환율(시행령 제178조의5제1항)",
                    f"{L} 제118조의3·제118조의4" + (" — 제118조제2항 준용" if share_new else "")))

    out = {"양도일": d.isoformat(), "자산 종류": asset_kind, "적용 기준": "양도일로 조문을 고름(국외 주식등은 2020.1.1. 이후 양도분부터 제94조제1항제3호다목)",
           "결론": concl, "판정": J, "과세 방식": regime, "함께 볼 것": notes}
    if calc:
        out["거주기간 계산"] = calc
    out["확인 필요"] = check
    if share_new and "미충족" not in vals:
        args = {"transfer_date": d.isoformat(), "market": "국외"}
        for k, v in (("sme", sme), ("transfer_price", transfer_price), ("acquisition_price", acquisition_price), ("expenses", expenses)):
            if v is not None:
                args[k] = bool(v) if k == "sme" else int(v)
        fill = [k for k in ("sme", "transfer_price", "acquisition_price") if k not in args]
        out["계산 다음 단계"] = {"도구": "계산 MCP stock_capital_gains_tax", "인자": args, "채울 인자": fill,
                            "안내": "같은 해 국내 주식 양도에서 쓴 기본공제는 prior_basic_deduction" + ("" if all(v == "충족" for v in vals) else " — 위 확인 필요를 채운 뒤 부르기")}
    elif asset_kind == "국외주식" and d < SHARES_MOVED and "미충족" not in vals:
        check.append("2019.12.31. 전 양도한 국외 주식등은 계산 MCP stock_capital_gains_tax가 계산하지 않음 — 구 제118조의5제1항제2호 세율로 따로 계산")
    nxt = [f"원문: law_article(law_name='소득세법', article='{'제118조' if share_new else '제118조의2'}', as_of='{d:%Y%m%d}')", "양도일 현재 거주자인지: residency_check"]
    if asset_kind == "국외주식" and d >= SHARES_MOVED:
        nxt.append("세액: 계산 MCP stock_capital_gains_tax(market='국외')")
    out |= {"다음 단계": nxt, "부칙별 적용 시점": ADDENDA, "한계": LIMITS, "확인 시행본": VERIFIED}
    return out
