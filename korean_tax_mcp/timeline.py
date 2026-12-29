"""그 해 기준 묶음 조회 — 사실 발생 시점의 조문·3단 위임·기본통칙·집행기준·당시 해석을 한 번에.

AI에 맡기면 자주 틀리는 시점 판단을 코드로 고정한다.
- 기준일: 법인·소득은 사업연도(과세기간) 종료일, 부가는 과세기간(1기 6/30, 2기 12/31) 종료일, 날짜를 주면 그 날
  양도=양도일(잔금일·등기접수일 중 빠른 날), 상속=상속개시일, 증여=증여일, 원천=지급일
- 조문 변경: 기준일 조문과 현행 조문을 비교
- 해석 시점: 해석·판례 등록일에 시행되던 조문이 기준일 조문과 같은지 표시(같은 시행본이면 '같음', 본문이 바뀌었으면 '개정 후')
"""
import re

from . import _mask_oc, law, net, ntis
from .lawcore.edition import concurrent_version_searches
from .lawcore.law_text import body_comparison_key


EVENTS = {   # 세목별 기준일 — 납세의무 성립·적용 법령을 가르는 날
    "양도": ("양도일", "양도시기: 원칙 대금청산일(잔금일), 그 전에 소유권이전등기를 접수했으면 등기접수일(소득세법 제98조, 영 제162조)"),
    "상속": ("상속개시일", "상속개시일(사망일)에 납세의무 성립 — 그날 시행 법 적용(국세기본법 제21조②, 상증법 제1조)"),
    "증여": ("증여일", "증여재산 취득시기에 납세의무 성립. 부동산 등 등기 대상은 소유권이전등기 접수일(상증법 제32조, 영 제24조)"),
    "원천": ("지급일", "원천징수 대상 소득을 지급하는 때 납세의무 성립(국세기본법 제21조③1호). 귀속시기와 다를 수 있음 — 배당·상여 처분은 지급 의제일 확인"),
}


def _ymd(p):
    m = re.fullmatch(r"\s*(\d{4})\s*[-./]?\s*(\d{1,2})\s*[-./]?\s*(\d{1,2})\.?\s*", p or "")
    if not m: return None
    y, mo, d = m.groups()
    return f"{y}{int(mo):02d}{int(d):02d}" if 1 <= int(mo) <= 12 and 1 <= int(d) <= 31 else None


def base_date(period, tax=None, event=None, registered=None):
    """'2023'·'2023-2'·'2023-12-31'·'20231231' → (YYYYMMDD, 설명).
    event(양도·상속·증여·원천)면 연도가 아니라 그 사건의 날짜가 기준 — 날짜 필수. 양도는 registered(등기접수일)가 잔금일보다 빠르면 그날."""
    p = (period or "").strip()
    event = event or ("양도" if tax == "양도" else None)
    if event:
        if event not in EVENTS: raise ValueError(f"event는 {tuple(EVENTS)} 중 하나")
        name, rule = EVENTS[event]
        d = _ymd(p)
        if not d: raise ValueError(f"{event}은(는) 연도가 아니라 {name}로 기준일을 정함 — period에 날짜(YYYY-MM-DD) 입력. {rule}")
        if event == "양도":
            r = _ymd(registered or "")
            if r and r < d: return r, f"양도일 {r[:4]}.{r[4:6]}.{r[6:]}. — 잔금일({d[:4]}.{d[4:6]}.{d[6:]}.)보다 등기접수일이 빨라 등기접수일. {rule}"
            return d, f"양도일 {d[:4]}.{d[4:6]}.{d[6:]}. (잔금일{'' if r else ' — 등기접수일이 더 빠르면 registered로 입력'}). {rule}"
        return d, f"{name} {d[:4]}.{d[4:6]}.{d[6:]}. {rule}"
    if _ymd(p):
        d = _ymd(p); return d, f"사실 발생일 {d[:4]}.{d[4:6]}.{d[6:]}."
    m = re.fullmatch(r"(\d{4})\s*-?\s*([12])\s*기?", p)
    if m:
        y, h = m.groups(); d = f"{y}0630" if h == "1" else f"{y}1231"
        return d, f"부가가치세 {y}년 제{h}기 과세기간 종료일"
    m = re.fullmatch(r"(\d{4})", p)
    if m:
        if tax == "상증": raise ValueError("상속·증여는 연도가 아니라 상속개시일·증여일 기준 — event='상속'|'증여'와 날짜 입력")
        what = {"부가": "부가가치세 과세기간(2기) 종료일"}.get(tax, "사업연도·과세기간 종료일(1.1.~12.31. 가정 — 사업연도가 다르면 날짜로 입력)")
        return f"{p}1231", f"{p} {what}"
    raise ValueError("period는 '2023'(사업연도), '2023-1'(부가 과세기간) 또는 '2023-12-31'(날짜)")


_NO_ARTICLE = "조문 없음"


def _body(row):
    """조회 오류·'조문 없음' 표시를 뺀, 실제로 확인한 조문 본문만."""
    if not isinstance(row, dict) or row.get("error"):
        return None
    body = row.get("본문")
    if not isinstance(body, str) or not body.strip() or body.startswith(_NO_ARTICLE):
        return None
    return body


def _edition_date(row):
    """판본 비교용 시행일과 확인하지 못한 사유. 결측일을 오늘로 대체하지 않는다."""
    raw = row.get("적용 시행일")
    if raw is None or not str(raw).strip():
        return None, "적용 시행일 없음"
    try:
        return law.as_of_or_today(raw), None
    except ValueError:
        return None, "적용 시행일이 유효하지 않음"


def _checked(row, failed=False):
    """그 시점 조문을 어디까지 확보했는지 — 확인·조회 실패·조문 없음·확인 불가."""
    if failed:
        return "조회 실패"
    if _body(row):
        return "확인"
    if isinstance(row, dict) and str(row.get("본문") or "").startswith(_NO_ARTICLE):
        return _NO_ARTICLE
    return "확인 불가"


def _vs_base(then_row, then_body, row):
    """등록일 조문과 기준일 조문 비교 → (판정, 상세). 판본은 양쪽 시행일을 모두 확인한 경우에만 같다고 본다."""
    body = _body(row)
    if not then_body or not body:
        return "확인 불가", None
    same_text = body_comparison_key(body) == body_comparison_key(then_body)
    base_date, base_issue = _edition_date(then_row)
    ruling_date, ruling_issue = _edition_date(row)
    if base_issue or ruling_issue:
        if base_issue == ruling_issue:
            reason = f"기준일 조문·등록일 조문 모두 {base_issue}"
        else:
            issues = (("기준일 조문", base_issue), ("등록일 조문", ruling_issue))
            reason = ", ".join(f"{side} {issue}" for side, issue in issues if issue)
        if same_text:
            return "확인 불가", f"{reason} — 이 조 본문은 동일하나 같은 시행본인지 확인하지 못함"
        return "확인 불가", f"{reason} — 본문이 달라 개정 여부 확인 필요, 인용 전 차이 확인"

    # 원문 위치(시행본 일련번호 포함)는 양쪽에 다 있을 때만 비교한다 — 이전 형태 행에는 없다.
    base_place, ruling_place = then_row.get("원문 위치"), row.get("원문 위치")
    same_place = not (base_place and ruling_place) or base_place == ruling_place
    if base_date == ruling_date and same_place:
        if same_text:
            return "같은 시행본", None
        return "확인 불가", "같은 시행본으로 표시됐으나 본문이 달라 판단 보류 — 인용 전 원문 대조"
    if same_text:
        return f"다른 시행본({ruling_date})이나 이 조 본문 동일", None
    return f"조문 개정 후({ruling_date}) — 인용 전 차이 확인", None


def research(law_name, article, period, tax=None, n=8, event=None, registered=None):
    day, why = base_date(period, tax, event, registered)
    today = law.today()
    tier_notes = []
    jobs = {
        "그 해 조문(3단)": lambda: law.tiers(law_name, article, day, tier_notes),
        "현행과 비교": lambda: law.article(law_name, article, today),
        "기본통칙": lambda: ntis.basic_rules(law_name, article),
        "집행기준": lambda: ntis.exec_standards(law_name, article),
        "해석·판례": lambda: ntis.search(law_name.split()[0], ("해석", "판례"), tax, "최신", n, "", "", article, law_name),
    }
    with concurrent_version_searches(law_name):
        results = dict(zip(jobs, net.batch(lambda job: job(), jobs.values())))

    def dated_articles(dates):
        return net.batch(lambda d: law.article(law_name, article, d), dates)

    return _research_result(law_name, article, day, why, results, tier_notes, dated_articles)


def _research_result(law_name, article, day, why, results, tier_notes, dated_articles):
    """조사한 자료를 비교한다. 등록일 조문은 기준일 본문을 확보한 경우에만 읽는다."""
    out = {"기준일": day, "기준일 근거": why, "법령": law_name, "조": article}
    partial = {}

    def recover(result, key, default):
        value, error = result
        if error is None:
            return value
        if not isinstance(error, (*net.REQUEST_ERRORS, net.CallBudgetExceeded)):
            raise error
        partial[key] = _mask_oc(str(error))
        return default

    tier_result = results["그 해 조문(3단)"]
    now_result = results["현행과 비교"]
    tier_error, now_error = tier_result[1], now_result[1]
    tiers = None if isinstance(tier_error, law.NoKey) else recover(tier_result, "그 해 조문(3단)", None)
    now = {} if isinstance(now_error, law.NoKey) else recover(now_result, "현행과 비교", {})
    then_body = None
    requested = {}
    compared = False
    now_failed = "현행과 비교" in partial
    if tiers is None or isinstance(now_error, law.NoKey):
        out["그 해 조문(3단)"] = {"error": _mask_oc(str(tier_error or now_error))}
        if not isinstance(tier_error, law.NoKey) and not isinstance(now_error, law.NoKey):
            # 기준일 조회만 실패해도 현행 조문을 어디까지 확보했는지는 남긴다.
            out["현행과 비교"] = {"기준일 시행본": None, "현행 시행본": now.get("적용 시행일"),
                              "조문 변경": "확인 불가",
                              "확인": {"기준일 시행본": "조회 실패", "현행 시행본": _checked(now, now_failed)}}
    else:
        out["그 해 조문(3단)"] = tiers
        compared = True
        if tier_notes:
            partial["그 해 조문(3단)"] = ", ".join(tier_notes)
        norm, _ = law.normalize_article(article)
        stage = next((s for s in ("시행령", "시행규칙") if law_name.endswith(" " + s)), "법률")
        requested = next((t for t in tiers if t.get("단계") == stage and t.get("조") == norm), {})
        then_body = _body(requested)
        # law.tiers는 연결 실패로 못 받은 단계를 notes에 '위임체계: 법령 조'로 적는다.
        then_failed = f"위임체계: {requested.get('법령')} {norm}" in tier_notes
        now_body = _body(now)
        if not then_body or not now_body:
            change = "확인 불가"
        elif body_comparison_key(then_body) == body_comparison_key(now_body):
            change = "없음(요청 조문 본문 동일)"
        else:
            change = "있음 — 현행 조문을 그대로 적용하면 안 됨"
        out["현행과 비교"] = {"기준일 시행본": requested.get("적용 시행일"),
                          "현행 시행본": now.get("적용 시행일"), "조문 변경": change}
        checked = {"기준일 시행본": _checked(requested, then_failed), "현행 시행본": _checked(now, now_failed)}
        if set(checked.values()) != {"확인"}:
            # 한쪽 조회가 실패해도 어느 시점 조문을 확보했는지 따로 남긴다(둘 다 확인이면 기존 응답 그대로).
            out["현행과 비교"]["확인"] = checked
    rulings = recover(results["해석·판례"], "해석·판례", [])
    out["기본통칙"] = recover(results["기본통칙"], "기본통칙", {}).get("통칙", [])
    out["집행기준"] = recover(results["집행기준"], "집행기준", {}).get("항목", [])
    # 등록일이 같은 문서는 시행본 조회를 한 번만 한다.
    if compared:
        dates = [re.sub(r"\D", "", r.get("일자", ""))[:8] for r in rulings]
        # 기준일 본문을 확보하지 못했으면 등록일 조문을 받아도 비교할 수 없다.
        unique_dates = list(dict.fromkeys(d for d in dates if d)) if then_body else []
        versions = dict(zip(unique_dates, dated_articles(unique_dates)))
        for r, d in zip(rulings, dates):
            if not d:
                r["기준일 조문과"] = "등록일 미상"
                continue
            v = recover(versions[d], d + " 등록일 조문", {}) if d in versions else {}
            r["기준일 조문과"], detail = _vs_base(requested, then_body, v)
            if detail:
                r["기준일 조문과 상세"] = detail
    if partial:
        out["부분 결과"] = partial
    out["해석·판례"] = rulings
    out["주의"] = "요청 조문 본문 기준 비교. 시행령·시행규칙 개정 여부는 3단 결과에서 확인. 판정은 사용자 몫"
    return out
