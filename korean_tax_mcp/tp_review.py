"""이전가격 비교대상 후보 기능 유사성 검토 — AI가 신호별 판정·이유·근거 문장을 채우고, 도구가 근거를 대조해 권고를 낸다. 사람은 승인·수정만.

Claude 작성(2026-11-17). 판정 신호와 판례는 data/tp_review_signals.json(판례 본문 판단 부분과 대조).
- 숫자 신호(광고·연구개발·특수관계·규모·수출·재고)는 숫자가 양쪽에 있으면 도구가 기준값으로 판정한다(관행 기본값, rules로 바꿈).
- 문장 신호(품목·거래단계·사업부문, 숫자가 없을 때의 광고·연구개발)는 모델이 판정한다 — Solar 설정이 있으면 Solar, 없으면 사용자 AI(host_ai).
- 모델이 낸 근거 문장은 입력 원문(후보 설명·매출 구성, 분석대상 입력 칸)과 대조한다. 원문 문장에 주어를 붙이거나 줄여 옮긴 것은 판정을 두고 확신도만 낮추고, 새로 쓴 문장·질문 문장·다른 후보 문장이면 판정을 '불명'으로 낮추며 모델의 원래 판정을 'AI 원래 판정'에 남긴다(지어낸 근거 차단).
- 권고(포함·사람 확인·제외 후보)는 신호 판정에서 규칙으로 정한다 — 핵심 신호(품목·거래단계·마케팅·연구개발) 둘 이상이 다르면 제외 후보, 하나라도 다르면 사람 확인.
"""
import contextvars
import json
import os
import re

from . import _mask_oc
from . import ntis as _ntis
from . import related_share as _rel
from . import solar
from . import tp_report as _tp

_DATA_PATH = os.path.join(os.path.dirname(__file__), "data", "tp_review_signals.json")
with open(_DATA_PATH, encoding="utf-8") as _f:
    _DATA = json.load(_f)
SIGNALS = {s["id"]: s for s in _DATA["신호"]}
DEFAULT_RULES = {k: v["값"] for k, v in _DATA["숫자 기준"].items() if isinstance(v, dict)}
DEFAULT_RULES["related_total_max"] = _rel.TOTAL            # 합산 기준 25% — 숫자는 data/related_share.json 한 곳(선별 S9c·transfer_pricing_guide와 같은 값)
TEXT_SIGNALS = ("R1", "R2", "R3", "R4", "R8", "R12", "R15", "R16", "R17")       # 모델이 문장으로 판정할 수 있는 신호
CORE = tuple(k for k, s in SIGNALS.items() if s["핵심"])
VERDICTS = ("가까움", "다름", "불명")
CONF = ("높음", "보통", "낮음")
MAX_CANDIDATES = 20
SOLAR_CHUNK = 3            # Solar 한 번에 판정할 후보 수 — 10개(문장 신호 60개)면 답이 1만 자를 넘어 JSON이 잘렸음(2026-11-17 실제 공시 46개)
SOLAR_MAX_TOKENS = 6000
SIGNAL_GROUPS = (("R1", "R2", "R3", "R4"), ("R8", "R12", "R15", "R16", "R17"))   # Solar에 따로 물을 신호 묶음(핵심 / 나머지)
_TESTED_KEYS = ("role", "function", "limited_risk", "products", "channel", "description", "product_words", "advert", "rnd", "related", "sales", "export", "inv")
_CAND_KEYS = ("name", "sources", "related_note", "related_amounts", "product_rows", "description", "sales_lines", "advert", "rnd", "related_sales", "related_purchase", "sales", "export", "inv", "calc", "production", "mix", "goods_merch_ratio", "industry_code", "sales_channel",
              "company_size")
_RATIO_KEYS = ("advert", "rnd", "related", "related_sales", "related_purchase", "sales", "export", "inv")


def _case_index():
    """판례 번호 → 사례(심급이 있는 사건의 원심·앞 단계 심판은 '관련 문서'에서, 결과는 본 사건 것)."""
    idx = {}
    for v in _tp.cases()["쟁점"].values():
        for c in v["사례"]:
            idx.setdefault(c["문서번호"], c)
            for r in c.get("관련 문서", []):
                idx.setdefault(r["문서번호"], {"문서번호": r["문서번호"], "결과": f"{c['결과']}({c['문서번호']}의 관련 심급)", "링크": r.get("링크", "")})
    return idx


def _cases_for(sig, idx):
    out = []
    for no in SIGNALS[sig]["판례"]:
        c = idx.get(no)
        out.append({"문서번호": no, "결과": c["결과"], "링크": c.get("링크", "")} if c else {"문서번호": no})
    return out


def _norm(s):
    return re.sub(r"[\s\"'“”‘’·.,()\[\]*]", "", str(s or ""))


def _num(x):
    if isinstance(x, bool) or x is None:
        return None
    try:
        return float(x)
    except (TypeError, ValueError):
        return None


def _validate(tested, candidates, rules):
    if not isinstance(tested, dict):
        return "tested는 객체여야 합니다(분석대상 — role, products, channel, description 등)"
    bad = [k for k in tested if k not in _TESTED_KEYS]
    if bad:
        return f"tested의 키 {bad} — 허용 키: {list(_TESTED_KEYS)}"
    pw = tested.get("product_words")
    if pw is not None and not (isinstance(pw, dict) and set(pw) <= {"same", "other"} and all(isinstance(v, list) and all(isinstance(w, str) and w.strip() for w in v) for v in pw.values())):
        return "tested.product_words는 {same: [같은 제품군 낱말], other: [다른 제품군 낱말]} — 낱말은 빈 값이 아닌 글자"
    if tested.get("role") not in (None, "판매", "제조", "용역"):
        return f"tested.role={tested.get('role')!r} — 허용값: 판매·제조·용역"
    if not isinstance(candidates, list) or not candidates:
        return "candidates에 후보를 1개 이상 넣으세요 — [{name, description, ...}]"
    if len(candidates) > MAX_CANDIDATES:
        return f"후보는 한 번에 {MAX_CANDIDATES}개까지 — 나눠서 부르세요"
    names = set()
    for i, c in enumerate(candidates):
        if not isinstance(c, dict) or not str(c.get("name", "")).strip():
            return f"candidates[{i}]에 name이 필요합니다"
        bad = [k for k in c if k not in _CAND_KEYS]
        if bad:
            return f"candidates[{i}]의 키 {bad} — 허용 키: {list(_CAND_KEYS)}"
        if c["name"] in names:
            return f"후보 이름 {c['name']!r}이 겹칩니다 — 이름으로 판정을 맞추므로 서로 다르게"
        names.add(c["name"])
        for k in _RATIO_KEYS:
            if k in c and c[k] is not None and _num(c[k]) is None:
                return f"candidates[{i}].{k}는 숫자(비율은 0~1)여야 합니다"
    for k in _RATIO_KEYS:
        if k in tested and tested[k] is not None and _num(tested[k]) is None:
            return f"tested.{k}는 숫자(비율은 0~1)여야 합니다"
        if c.get("company_size") is not None and c["company_size"] not in _rel.SIZES:
            return f"candidates[{i}].company_size={c['company_size']!r} — 허용값: {list(_rel.SIZES)}(모르면 빼기 — 참고선은 일반 30%로 표시)"
    bad = [k for k in (rules or {}) if k not in DEFAULT_RULES]
    if bad:
        return f"rules의 키 {bad} — 허용 키: {list(DEFAULT_RULES)}"
    rr = (rules or {}).get("related_review")
    if rr is not None and (_num(rr) is None or not 0 < _num(rr) <= 1):
        return "rules.related_review는 0~1 비율(사용자 검토선, 기본값 없음 — 빼면 한쪽 50%를 실질 지배 신호로 봄)"
    rt = (rules or {}).get("related_total_max")
    if rt is not None and (_num(rt) is None or not 0 < _num(rt) <= 2):
        return "rules.related_total_max는 0보다 크고 2 이하인 비율(특수관계 수익·비용 합산 ÷ 매출, 기본 0.25 — 끄려면 null)"
    for i, c in enumerate(candidates):
        a = c.get("related_amounts")
        if a is not None and (not isinstance(a, dict) or any(not isinstance(v, (int, float)) or isinstance(v, bool) for v in a.values() if v is not None)):
            return f"candidates[{i}].related_amounts는 {{매출액, 특수관계 매출, 특수관계 매입}} 금액(원) 묶음(계산 MCP 프로필의 related_amounts 그대로)"
    return None


def _r5(rs, rp, size, R, total):
    """R5 특수관계 거래 비중 — 2026-12-26 결정: 합산(수익+비용) ÷ 매출이 기준(기본 25%, 해외 통례) 이상이면 다름(사람 확인; 선별에서는 기본 제외).
    한 갈래라도 모르면 아는 것만 더한 값이 기준 이상일 때만 다름, 아니면 불명. 한쪽 50%(시행령 제2조②3호 다목)는 실질 지배 신호로 따로 다름(사람 확인)."""
    tm = R.get("related_total_max")
    a = _rel.assess(rs, rp, size, R.get("related_review"), total, tm)
    comb, dep = a["합산 기준"], a["의존 신호"]
    lb, miss = comb["합산"], comb["빠진 갈래"]
    parts = [f"{k} {comb[k]:.1%}" for k in ("매출 쪽", "비용 쪽", "방향 모름") if comb[k] is not None]
    ctext = (f"특수관계 거래 합산 {lb:.1%}(÷ 매출 — " + ", ".join(parts) + (f"; 빠진 갈래 {', '.join(miss)} — 아는 것만 더한 값" if miss else "") + ")") if lb is not None else "특수관계 거래 합산 못 냄(매출 쪽 금액·비율 없음)"
    hits = []
    if comb["해당"]:
        hits.append(f"{ctext} ≥ {tm:.0%}")
    if dep["해당"]:
        hits.append(_rel.summary(rs, rp) + f" ≥ {dep['기준']:.0%}" + (" — 실질 지배 신호(표시)" if R.get("related_review") is None else " — 사용자 검토선"))
    if hits:
        verdict, why = "다름", "; ".join(hits)
    elif tm is None:                                   # 합산 기준을 끔 — 한쪽 사용자 검토선(related_review)만 있으면 그 선 아래라 가까움
        verdict, why = "가까움", f"{ctext} — 합산 기준 꺼짐(rules.related_total_max=null)" + (f", 한쪽 비중은 사용자 검토선 {dep['기준']:.0%} 미만" if R.get("related_review") is not None else "")
    elif miss:
        verdict, why = "불명", f"{ctext}, 기준 {tm:.0%} 미만 — 빠진 갈래를 알기 전에는 독립성 확인 못 함"
    else:
        verdict, why = "가까움", f"{ctext} — 기준 {tm:.0%} 미만"
    why += " — 거래 비중만으로 법정 특수관계는 아님"
    basis = (f"합산 기준 {tm:.0%}(" + ("해외 통례 — 법령 기준 아님" if tm == _rel.TOTAL else "사용자 입력") + "). 이 도구는 사람 확인으로 두고, 선별(계산 MCP tp_comparable_screen S9c)은 기본으로 빼되 사유와 함께 되살릴 수 있음"
             if tm is not None else "합산 기준 꺼짐")
    basis += (f" · related_review={dep['기준']}(사용자 입력)" if R.get("related_review") is not None else f" · 한쪽 {dep['기준']:.0%}는 실질 지배 신호(국조법 시행령 제2조제2항제3호 다목)로 표시만")
    return {"판정": verdict, "이유": why, "기준": basis, "판정 주체": "도구(숫자)", "특수관계 거래 비중": a,
            **({"선별에서": REL_REVIVE} if comb["해당"] else {})}


def _numeric(tested, cand, R, total=None):
    """양쪽 숫자가 있을 때만 도구가 판정. 반환 {신호: {판정, 이유, 기준}}. total은 특수관계 거래 합산(_rel_total)."""
    out = {}

    def put(sig, verdict, why, key):
        out[sig] = {"판정": verdict, "이유": why, "기준": f"{key}={R[key]}(관행 기본값 — 법령 숫자 아님)", "판정 주체": "도구(숫자)"}

    for sig, key, tol in (("R3", "advert", "advert_abs_tol"), ("R4", "rnd", "rnd_abs_tol"), ("R8", "export", "export_abs_tol")):
        t, c = _num(tested.get(key)), _num(cand.get(key))
        if t is not None and c is not None:
            d = abs(c - t)
            put(sig, "다름" if d > R[tol] else "가까움", f"분석대상 {t:.1%} vs 후보 {c:.1%}(차이 {d:.1%}p)", tol)
    rs, rp = _num(cand.get("related_sales")), _num(cand.get("related_purchase"))
    if rs is not None or rp is not None or total:     # 숫자는 data/related_share.json 한 곳(선별 S9c·transfer_pricing_guide와 같은 값)
        out["R5"] = _r5(rs, rp, cand.get("company_size"), R, total)
    t, c = _num(tested.get("sales")), _num(cand.get("sales"))
    if t and c and t > 0 and c > 0:
        m = c / t
        put("R7", "다름" if m > R["size_ratio"] or m < 1 / R["size_ratio"] else "가까움", f"후보 매출이 분석대상의 {m:.2f}배", "size_ratio")
    t, c = _num(tested.get("inv")), _num(cand.get("inv"))
    if t is not None and c is not None and t > 0:
        m = c / t
        put("R14", "다름" if m < R["ratio_low"] or m > R["ratio_high"] else "가까움", f"재고/매출 분석대상 {t:.1%} vs 후보 {c:.1%}({m:.2f}배)", "ratio_low")
    return out


def _signals_for(role):
    return [k for k, s in SIGNALS.items() if role is None or role in s["역할"]]


def _model_targets(tested, cand, numeric, role):
    return [k for k in TEXT_SIGNALS if k in _signals_for(role) and k not in numeric and k not in FACT_SIGNALS]   # 권고를 정하는 신호는 모델에 묻지 않음(사실 규칙)


def _schema():
    return {"판정": [{"후보": "후보 name 그대로", "신호": "R1 등", "판정": "가까움|다름|불명", "이유": "1~2문장",
                    "근거 문장": "후보 description·sales_lines·sales_channel에서 글자 그대로 옮긴 한 문장 — 없으면 빈 값",
                    "분석대상 근거": "분석대상 products·channel·description에서 글자 그대로 옮긴 말(선택)", "확신도": "높음|보통|낮음"}]}




_R2_NOT_MFG = re.compile(r"외주|위탁\s*생산|무공장|시설\s*없이|공장[^.。]{0,15}(?:보유하고\s*있지\s*(?:않|아니)|보유하지\s*(?:않|아니)|없)|(?:OEM|ODM)[\s/·]*(?:OEM|ODM)?\s*업체(?:를|에|와)|협력\s*업체를\s*통해|아웃소싱")
_R2_MFG = re.compile(r"(?:OEM|ODM)\s*제조|공장|생산\s*설비|생산\s*시설|생산\s*능력|CGMP|제조소|생산\s*라인|자체\s*생산|(?:OEM|ODM)[\s/·]*(?:OEM|ODM)?\s*(?:기업|전문|사업|방식으로\s*제조)")


def _snip(t, m):
    return t[max(0, m.start() - 20):m.end() + 20].strip()


_R2_PURPOSE = re.compile(r"제조\s*(?:및|와|·|ㆍ|,)\s*(?:판매|도소매|도매|유통|공급|수출입)|제조\s*판매|제조업(?!체에)|제조를\s*(?:주된|주요)")


# 비상장 후보 직접 제조 기준: 기계장치 취득원가(상각 전)가 매출의 3% 이상(2026-11-18 결정).
# 근거: 화장품 업종 비상장 33곳 실측에서 제조사·ODM은 4.1% 이상, 브랜드·유통사는 1.9% 이하로 2~4% 사이에 회사가 없었음.
# 장부가액(상각 후)은 쓰지 않음 — 상각은 원가 배분일 뿐 설비는 처분 전까지 남아 오래된 공장일수록 작게 읽힘.
MACHINERY_COST_TO_SALES = 0.03


def _cand_mfg(c):
    """후보가 직접 제조하는지 원문 낱말로(2026-11-18 결정) — 반환 (직접 제조|안 함|불명|언급 없음, 근거).
    외주·무공장·생산시설 없음 → 안 함, 공장·생산설비·CGMP·OEM·ODM 수탁 → 직접 제조, 둘 다면 불명,
    '제조 및 판매업 영위' 같은 사업 목적 문구만 있으면 불명(실제 제조인지 원문으로 알 수 없음 — 2차 자료로 확인), 제조 말이 없으면 언급 없음.
    2차 자료(후보 production: 사업보고서 '원재료 및 생산설비'의 외주 문장·생산능력 원문)가 있으면 먼저 쓴다 — 외주만 안 함, 생산능력만 직접 제조, 둘 다면 불명(2026-11-18). 비상장 감사보고서는 기계장치 계정이 없으면 안 함, 있으면 취득원가가 매출의 3% 이상 직접 제조·미만 또는 0원 안 함, 취득원가를 못 읽었으면 글 규칙으로."""
    pr = c.get("production")                            # 2차 자료: 사업보고서 '원재료 및 생산설비' 절의 단서(계산 MCP kr_comparable_candidates의 production) — 있으면 먼저 씀
    if isinstance(pr, dict):
        no_own = [str(x) for x in (pr.get("no_own_facility") or []) if str(x).strip()]
        own = [str(x) for x in (pr.get("own_production") or []) if str(x).strip()]
        if no_own and own:
            return "불명", f"[사업보고서 원재료 및 생산설비] 외주 문장과 생산능력·설비가 함께 있음(사업부문·자회사마다 다를 수 있음): {no_own[0][:80]} / {own[0][:80]}"
        if no_own:
            return "안 함", "[사업보고서 원재료 및 생산설비] " + no_own[0][:160]
        if own:
            return "직접 제조", "[사업보고서 원재료 및 생산설비] " + own[0][:160]
        if pr.get("machinery_account") == "없음":          # 비상장 감사보고서: 유형자산 주석에 기계장치·생산설비 계정이 없음(2026-11-18)
            return "안 함", "[감사보고서 유형자산 주석] " + str(pr.get("machinery_evidence") or "기계장치 계정 없음")[:160]
        mc, ratio = pr.get("machinery_cost"), pr.get("machinery_cost_to_sales")
        if pr.get("machinery_account") == "있음" and mc is not None:   # 기계장치 취득원가(상각 전)의 매출 대비 — 3% 기준(2026-11-18 결정)
            ev = f"[감사보고서] 기계장치 취득원가 {mc / 1e8:.2f}억 원" + (f", 매출 대비 {ratio * 100:.1f}%" if ratio is not None else "") + f" ({str(pr.get('machinery_cost_evidence') or '')[:80]})"
            if mc == 0:
                return "안 함", ev + " — 기계장치 없음(취득원가 표에 없음·처분)"
            if ratio is not None:
                return ("직접 제조", ev + f" — {MACHINERY_COST_TO_SALES:.0%} 이상") if ratio >= MACHINERY_COST_TO_SALES else ("안 함", ev + f" — {MACHINERY_COST_TO_SALES:.0%} 미만(소형 장비 수준)")
    t = _cand_text(c)
    out_m = _R2_NOT_MFG.search(t)
    rest = _R2_NOT_MFG.sub(" ", t)
    in_m = _R2_MFG.search(rest)
    if out_m and in_m:
        return "불명", _snip(t, out_m) + " / " + _snip(rest, in_m)
    if out_m:
        return "안 함", _snip(t, out_m)
    if in_m:
        return "직접 제조", _snip(rest, in_m)
    pm = _R2_PURPOSE.search(t)
    if pm:
        return "불명", _snip(t, pm)
    return "언급 없음", ""



# R4 '다름'은 후보 원문에 연구개발·브랜드 서술이 있을 때만(근거 인용은 실행마다 달라 원문 전체로 봄)(2026-11-19 결정) — 화장품 후보 95곳 3번 판정에서 R4가 갈린 4곳 중
# 3곳이 '제조ㆍ판매업 영위'만 인용하고 연구소·브랜드 '보유 가능성'으로 다름을 냈음(제조 여부는 R2 몫). 남의 브랜드 상품을 파는 서술은 자체 브랜드가 아님.
_R4_EVID = re.compile(r"브랜드|연구|개발|특허|상표|기술|R&D|라이선스|로열티", re.I)
_R4_OTHERS = re.compile(r"\d+\s*여?\s*개(?:의)?\s*[^.]{0,15}브랜드|브랜드\s*(?:의\s*)?(?:상품|제품)(?:을|를)\s*(?:판매|취급|유통|공급|수입)")


# R2 '다름'도 같은 방식(2026-11-19 결정): 도구가 후보·분석대상 제조 여부를 같다고 정했으면, 모델의 '다름'은 후보 원문에 거래단계·판매채널 서술이 있을 때만.
# 화장품 95곳 3번 판정에서 제조 여부가 같은데 '화장품 제조, 판매'·'판매를 주요 사업'만 인용해 다름을 낸 칸이 실행마다 갈렸음(2곳).
_R2_CHANNEL = re.compile(r"도매|소매|직영|직접\s*판매|직판|온라인|쇼핑몰|자사몰|플랫폼|면세|유통\s*업체|유통\s*채널|대리점|총판|홈쇼핑|드럭\s*스토어|H&B|백화점|할인점|마트|편의점|수출|B2B|B2C|채널|방문\s*판매|다단계|(?:OEM|ODM)|매출처|거래처|리셀러|도·소매|도소매", re.I)


def _cand_evidence(quote, tested, pat, others=None):
    """근거 문장에서 분석대상 입력을 옮긴 조각을 빼고, 후보 쪽 조각에 pat 서술이 있는지 — 반환 (있음 여부, 후보 쪽 조각)."""
    tv = _tested_values(tested)
    cand = [p for p in _parts(quote) if not (_norm(p) and any(_norm(p) in v for v in tv)) and not _from_tested(p, tv)]
    txt = " ".join(cand)
    return bool(pat.search(others.sub(" ", txt) if others else txt)), txt


# 깔때기(2026-11-19 결정): 0층 숫자 거르기 → 1층 기능 대분류 → 2층 세부 유형 → 3층 제품군(R1) → 4층 거래단계(R2) → 5층 그 밖.
# 끊는 선: 1층 다름 제외 / 2층(숫자 차이) 사람 확인 / 품목·거래단계·마케팅·연구개발(R1~R4) 가운데 둘 이상 다름 제외, 하나 사람 확인 / 5층은 제외 사유 아님(보고서에 차이만).
# 판례 정답 세트로 고친 두 곳(2026-11-19): 특수관계 거래 비중(R5)은 의존도만으로 특수관계가 아니어서(2009두24122) 0층 제외가 아니라 사람 확인,
# 마케팅·연구개발만 함께 달라도 제외된 사건(2024두54065)이 있어 '둘 이상 다름'은 3·4층만이 아니라 R1~R4로 센다.
# 2026-12-26 결정으로 바뀜(아래 12/25 단락은 이력): 독립성은 특수관계 수익·비용 합산 ÷ 매출 25%(해외 통례 — 법령 기준 아님)로 보고, 한쪽 50%는 실질 지배 신호로 표시만.
# 2026-12-25 결정: 특수관계 매출·매입 50% 이상은 선별(계산 MCP tp_comparable_screen)에서 기본으로 뺀다 — 50%가 시행령 제2조제2항제3호 다목을 빌린 것이고
# 비교대상에 정해진 기준은 아니라고 적고, 뺀 회사는 사유와 함께 되살릴 수 있게. 이 도구의 권고는 판례 정답 세트(2009두24122: 매입 53% 의존만으로 특수관계 아님 → 적정)대로
# '사람 확인'을 유지하고, 선별에서 기본으로 빠진다는 것과 되살릴 때 확인할 것을 신호에 적는다.
# 같은 날: 1층(제조·유통 가르기)은 매출 구성 자료가 없어도 조용히 건너뛰지 않는다 — 결과 맨 위 '못 한 검사'와 후보별 이유에 '못 함'을 적는다
# (권고는 그대로 — 판례 정답 세트의 후보는 매출 구성 숫자가 없음. 가르지 못한 후보는 선별의 기능 대분류에서 미확인으로 남는다).
REL_REVIVE = ("특수관계 거래 합산(수익+비용) ÷ 매출 25% 이상은 선별(계산 MCP tp_comparable_screen S9c)에서 기본으로 빠짐 — 25%는 해외 통례(인도 판례: 특수관계 거래 필터 문턱 15% 또는 25%(비교대상 수에 따라) — 예로 확인한 사건 U.L. India Pvt. Ltd. v. Dy. CIT, 인도 소득세 항소심판소(ITAT) 방갈로르 지부, 과세연도 2010-11·2011-12, (2022) 96 ITR 191 수록 — 판례 요약으로만 확인하고 결정문 원문은 보지 못함. 수익·비용을 합산해 본다는 점은 사건명을 확인하지 못한 2차 요약에서만 봄)를 따른 것이고 법령 기준이 아님. "
              "OECD 이전가격지침에는 숫자 문턱이 없고 국내 관행은 확인하지 못함. "
              "되살리려면 그 상대방이 사업방침을 실질적으로 결정하는 관계가 아니고 거래 조건이 독립 거래와 같다는 사유를 달아 manual_decisions에 accept")
NO_MAJOR = "1층 기능 대분류(제조·유통)를 못 함 — 매출 구성 자료(mix·goods_merch_ratio)를 넘기지 않음"
_KSIC_MAJOR = ((10, 34, "A"), (45, 47, "B"))


def _code_major(code):
    """등록 업종코드(한국표준산업분류) 앞 두 자리 → A 제조(10~34)·B 유통(45~47), 그 밖은 None."""
    c = re.sub(r"\D", "", str(code or ""))[:2]
    if len(c) < 2:
        return None
    return next((m for lo, hi, m in _KSIC_MAJOR if lo <= int(c) <= hi), None)
MAJOR = {"A": "제조", "B": "유통", "C": "서비스", "D": "무형자산·플랫폼"}
_ROLE_MAJOR = {"판매": "B", "제조": "A", "용역": "C"}
LAYER2 = ("R3", "R5", "R7", "R14")     # 숫자 차이 — 광고·판촉(세부 유형: 전부 유통·제한위험 유통), 특수관계 거래 비중, 규모, 재고
LAYER5 = ("R8", "R12", "R15", "R16", "R17")


def _tested_major(tested):
    f = str(tested.get("function") or "").strip().upper()[:1]
    return f if f in MAJOR else _ROLE_MAJOR.get(tested.get("role"))


def _cand_major(c):
    """후보 기능 대분류 — 반환 (A|B|C|D|혼합|판단불가, 근거). 매출 구성(계산 MCP mix_*, 커버리지 0.8~1.2)이 있으면 그것,
    없으면 재화 원가·재고의 상품 비율(goods_merch_ratio): 0.5 이상 B, 미만 A. 판정은 숫자로만 — 사업 설명 글은 보지 않는다."""
    m = c.get("mix") if isinstance(c.get("mix"), dict) else {}
    cov = _num(m.get("coverage"))
    if m and cov is not None and 0.8 <= cov <= 1.2:
        sh = {"A": _num(m.get("product")) or 0, "B": _num(m.get("merchandise")) or 0, "C": _num(m.get("service")) or 0,
              "D": (_num(m.get("sw_license")) or 0) + (_num(m.get("platform_fee")) or 0)}
        k = max(sh, key=sh.get)
        ev = "[매출 구성] " + ", ".join(f"{MAJOR[x]} {v:.0%}" for x, v in sh.items() if v)
        if sh[k] >= 0.5:
            return k, ev
        if sh["A"] + sh["B"] >= 0.5 and sh["C"] + sh["D"] < 0.5 and _num(c.get("goods_merch_ratio")) is not None:
            pass                                          # 재화 매출이 큰데 제품·상품이 반반 — 원가·재고 비율로 가름
        else:
            return "혼합", ev + " — 어느 하나도 50% 미만"
    g = _num(c.get("goods_merch_ratio"))
    if g is not None:
        return ("B" if g >= 0.5 else "A"), f"[매출원가·재고] 상품 비율 {g:.0%}(상품 ÷ 상품·제품) — 매출 구성을 못 읽어 대신 씀"
    return "판단불가", "매출 구성·매출원가·재고 구성을 모두 못 읽음"


def _cand_subtype(c, major):
    if major != "A":
        return MAJOR.get(major, major)
    cm, ev = _cand_mfg(c)
    return {"직접 제조": "제조 — 직접(공장 있음)", "안 함": "제조 — 위탁 브랜드(공장 없이 외주)"}.get(cm, "제조 — 방식 불명"), ev


def _funnel_pre(tested, c, numeric):
    """0~2층 — 반환 {'층', '결과'(제외|사람 확인|통과), '사유', '대분류', '세부'}. 문장 판정(3층 이후) 전에 숫자로만."""
    tm = _tested_major(tested)
    if "mix" not in c and "goods_merch_ratio" not in c:      # 1층 숫자 자료를 넘기지 않은 호출(사업 설명만) — 1층을 못 함: 조용히 건너뛰지 않고 '못 함'을 남김(2026-12-25)
        d2 = [k for k in LAYER2 if numeric.get(k, {}).get("판정") == "다름"]
        return {"층": 2, "결과": "사람 확인" if d2 else "통과", "사유": ("숫자 차이 — " + "; ".join(f"{SIGNALS[k]['이름']}: {numeric[k]['이유']}" for k in d2)) if d2 else "",
                "대분류": "자료 없음", "대분류 근거": "mix·goods_merch_ratio를 넘기지 않아 1층(기능 대분류)을 하지 못함", "못 함": NO_MAJOR}
    cm, ev = _cand_major(c)
    sub = _cand_subtype(c, cm)
    sub_name, sub_ev = (sub if isinstance(sub, tuple) else (sub, ""))
    info = {"대분류": cm, "대분류 근거": ev, "세부": sub_name, **({"세부 근거": sub_ev} if sub_ev else {})}
    if tm and cm in MAJOR and cm != tm:
        return {"층": 1, "결과": "제외", "사유": f"1층 기능 대분류 다름 — 후보 {sub_name}, 분석대상 {MAJOR[tm]}", **info}
    if cm in ("혼합", "판단불가"):
        return {"층": 1, "결과": "사람 확인", "사유": f"1층 기능 대분류 {cm} — {ev}", **info, **({"못 함": f"1층 기능 대분류(제조·유통)를 못 함 — {ev}"} if cm == "판단불가" else {})}
    d2 = [k for k in LAYER2 if numeric.get(k, {}).get("판정") == "다름"]
    if d2:
        return {"층": 2, "결과": "사람 확인", "사유": "2층 숫자 차이 — " + "; ".join(f"{SIGNALS[k]['이름']}: {numeric[k]['이유']}" for k in d2), **info}
    return {"층": 2, "결과": "통과", "사유": "", **info}

def _missed(tested, candidates, pre, numeric=None):
    """못 한 검사 — 결과 맨 위에 둘 목록. 자료가 없어 못 한 검사를 조용히 건너뛰지 않는다(2026-12-25)."""
    out = []
    n = len(candidates)
    if _tested_major(tested) is None:
        out.append("제조·유통 가르기(1층)를 못 함 — 분석대상 기능이 없음(tested.role 또는 function)")
    und = [c["name"] for c in candidates if pre[c["name"]].get("못 함") and pre[c["name"]]["대분류"] == "판단불가"]
    if und:                                              # 자료는 넘겼는데 가르지 못한 후보 — '자료를 넘기라'는 안내를 붙이지 않음
        out.append(f"제조·유통 가르기(1층)를 못 한 후보 {len(und)}곳(전체 {n}곳) — 넘긴 매출 구성·원가 자료로는 가르지 못함(값이 비었거나 커버리지 밖). 후보별 '깔때기'의 대분류 근거를 보고 "
                   "매출 가운데 제품·상품·용역 비중을 사람이 확인 — 선별(tp_comparable_screen)에서 미확인으로 남음: " + ", ".join(und[:10]) + (" 등" if len(und) > 10 else ""))
    no = [c["name"] for c in candidates if pre[c["name"]].get("못 함") and pre[c["name"]]["대분류"] == "자료 없음"]
    if no:
        out.append(f"제조·유통 가르기(1층)를 못 한 후보 {len(no)}곳(전체 {n}곳) — 매출 구성 자료(mix 또는 goods_merch_ratio)가 없음. 권고가 '포함'이어도 기능 대분류는 확인되지 않은 것 — 선별(tp_comparable_screen)에서 미확인으로 남음. "
                   "계산 MCP kr_comparable_candidates의 후보_프로필(mix_*·goods_merch_ratio)을 후보의 mix·goods_merch_ratio로 넘기세요: " + ", ".join(no[:10]) + (" 등" if len(no) > 10 else ""))
    numeric = numeric or {}
    rel = [c["name"] for c in candidates if "R5" not in numeric.get(c["name"], {})]
    if rel:
        out.append(f"특수관계 거래 비중(0층)을 못 본 후보 {len(rel)}곳(전체 {n}곳) — related_sales·related_purchase·related_amounts가 없어 독립성을 확인하지 못함")
    part = [c["name"] for c in candidates if numeric.get(c["name"], {}).get("R5", {}).get("판정") == "불명"]
    if part:
        out.append(f"특수관계 거래 합산(수익+비용 ÷ 매출)을 다 못 본 후보 {len(part)}곳(전체 {n}곳) — 아는 것만 더하면 기준 미만이지만 빠진 갈래(매입·그 밖의 수익·비용 등)가 있어 독립성을 확인하지 못함. "
                   "후보의 '특수관계 사실 요청'대로 주석 원문의 금액을 넣거나 선별(tp_comparable_screen S9c)에서 미확인으로 남음: " + ", ".join(part[:10]) + (" 등" if len(part) > 10 else ""))
    return out


def _code_check(tested, candidates):
    """등록 업종코드의 대분류(제조·유통)가 분석대상 기능과 다른 후보 — 탐색 업종 코드를 분석대상 기능에 맞추라는 알림. 코드만으로 빼지는 않는다."""
    tm = _tested_major(tested)
    if tm not in ("A", "B"):
        return None
    off = [c["name"] for c in candidates if _code_major(c.get("industry_code")) in ("A", "B") and _code_major(c.get("industry_code")) != tm]
    if not off:
        return None
    return {"다른 업종 후보 수": len(off), "후보": off[:20],
            "안내": f"등록 업종이 {MAJOR['A' if tm == 'B' else 'B']}업인 후보 {len(off)}곳 — 분석대상은 {MAJOR[tm]}. 후보 탐색 업종 코드를 분석대상 기능에 맞추세요"
                  f"({'도매 및 소매업 45~47' if tm == 'B' else '제조업 10~34'}). 등록 코드만으로 빼지는 않고(코드 오등록이 있음) 매출 구성(1층)으로 가름"}


# 모델 추출(신호별 판정 초안·이유·근거 문장)은 한 번 뽑아 저장해 두고 같은 입력에는 다시 쓴다(2026-12-25) — 온도 0이어도 다시 부르면 100곳 중 10곳이 갈렸음.
# 저장하는 것은 모델이 낸 그대로이고, 근거 문장 대조·불명으로 낮추기·원문 낱말 규칙·권고는 저장분에 코드가 매번 다시 적용한다(같음·다름의 마지막 결정은 코드).
FACTS_VERSION = "1"
FACTS_MAX = 20000


def _facts_on():
    return os.environ.get("KOREAN_TAX_MCP_TP_FACTS", "1") != "0"


def _facts_path():
    return _ntis.CACHE / "tp_review_facts.json"


def _facts_load():
    try:
        with open(_facts_path(), encoding="utf-8") as f:
            d = json.load(f)
        return d if isinstance(d, dict) else {}
    except (OSError, ValueError):
        return {}


def _facts_save(d):
    try:
        p = _facts_path()
        p.parent.mkdir(parents=True, exist_ok=True)
        d = {**_facts_load(), **d}                       # 그 사이 다른 실행이 저장한 것도 살림 — 합친 다음에 상한으로 자름
        if len(d) > FACTS_MAX:
            d = dict(list(d.items())[-FACTS_MAX:])
        tmp = p.with_suffix(f".{os.getpid()}.tmp")       # 동시에 도는 다른 실행과 임시 파일이 겹치지 않게
        tmp.write_text(json.dumps(d, ensure_ascii=False), encoding="utf-8")
        os.replace(tmp, p)
    except OSError:
        pass                                             # 저장을 못 해도 판정은 그대로 — 다음에 다시 뽑을 뿐


class _RunNo:
    """판정을 여러 번 받을 때(repeat)의 회차 — 회차마다 저장분을 따로 둠(0회차는 종전 열쇠 그대로).
    호출마다 따로 갖는 값(contextvars)이라 동시에 들어온 다른 호출의 회차와 섞이지 않는다(2026-12-25: 모듈 전역 값이면 다른 스레드가 바꾼 회차를 읽음)."""
    _v = contextvars.ContextVar("tp_review_run", default=0)

    def __getitem__(self, k):
        return self._v.get()

    def __setitem__(self, k, v):
        self._v.set(int(v))


_RUN = _RunNo()


def _fact_key(tested, c, sigs, group):
    import hashlib
    blob = json.dumps([FACTS_VERSION, solar.config()[2], *([f"run{_RUN['n']}"] if _RUN["n"] else []), {k: tested.get(k) for k in ("role", "limited_risk", "products", "channel", "description")},
                       c["name"], str(c.get("description", ""))[:1500], c.get("sales_lines", []), _channel_text(c), sorted(sigs), list(group),
                       _instruction(), _schema()],        # 지시문·판정 형식이 바뀌면 예전 저장분을 쓰지 않음
                      ensure_ascii=False, sort_keys=True, default=str)
    return hashlib.sha256(blob.encode("utf-8")).hexdigest()


def _instruction():
    return ("후보마다 '판정할 신호'만 판정한다. 근거 문장은 입력 원문(후보 description·sales_lines·sales_channel, 분석대상 products·channel·description)에서 "
            "글자 그대로 옮긴다(요약·번역 금지) — 후보 원문은 '근거 문장', 분석대상 원문은 '분석대상 근거'에 나눠 적는다. 원문에 근거가 없으면 판정을 '불명'으로 하고 근거 문장은 비운다. 업종 코드가 같다는 것만으로 '가까움'이라 하지 않는다. "
            "신호마다 '판정 범위'만 본다 — 한 가지 차이를 여러 신호에 겹쳐 '다름'으로 세지 않는다(예: 자체 브랜드는 R4, 제조사인지는 R2이고 R1 품목은 제품군만). "
            "확신이 없으면 '불명' 또는 확신도 '낮음'. 판정 결과를 judgments로 넣어 이 도구를 다시 부르면 근거 대조와 권고가 붙는다. "
            "결과를 사용자에게 보여 줄 때 AI 생성임을 표시하세요.")


def _prompt(tested, cands, targets, group=TEXT_SIGNALS):
    sig_lines = "\n".join(f"- {k} {SIGNALS[k]['이름']}: {SIGNALS[k]['묻는 것']} [판정 범위] {SIGNALS[k].get('판정 범위', '')}" for k in group)
    cand_lines = "\n".join(
        f"[{c['name']}] 판정할 신호: {','.join(targets[c['name']]) or '없음'}\n  description: {str(c.get('description', ''))[:1500]}\n  sales_lines: {c.get('sales_lines', [])}" + (f"\n  sales_channel(사업보고서 판매경로 원문): {_channel_text(c)}" if _channel_text(c) else "")
        for c in cands)
    tested_txt = json.dumps({k: tested.get(k) for k in ("role", "limited_risk", "products", "channel", "description") if tested.get(k) is not None}, ensure_ascii=False)
    return f"""이전가격 비교대상 후보의 기능 유사성을 신호별로 판정한다. {_DATA['종합 법리']}
[신호]
{sig_lines}
[분석대상] {tested_txt[:1500]}
[후보]
{cand_lines}
규칙: {_instruction()}
JSON: {json.dumps(_schema(), ensure_ascii=False)}"""


def _parts(quote):
    """근거 문장을 대조 단위(글 그대로)로 — ' / '로 이은 여러 인용, 줄임표('...')로 건너뛴 인용, '분석대상:'·'후보:' 같은 머리말, 괄호 속 메모('(언급 없음)')는 떼어 냄."""
    out = []
    for part in (x for seg in re.split(r"\s/\s|\||\n|\.{2,}|…", str(quote or "")) for x in re.split(r"(?<=다\.)\s*", seg)):
        part = re.sub(r"^\s*(?:\[[^\]]*\]|분석대상|후보(?:\s*[^:：]{0,20})?)\s*[:：]\s*", "", part.strip())
        if not part or re.fullmatch(r"[(（].*[)）]", part):
            continue
        if _norm(part):
            out.append(part)
    return out


TESTED_TEXT_KEYS = ("products", "channel", "description")
TESTED_FLAG_KEYS = ("role", "limited_risk")   # 문장이 아닌 입력 칸 — 모델이 'limited_risk: true'처럼 칸 이름째 근거로 인용함(2026-11-17 측정: 낮춘 89건 중 24건)
_TESTED_KEY_RE = re.compile(r"(?:분석대상\s*)?\b(?:" + "|".join(TESTED_FLAG_KEYS + TESTED_TEXT_KEYS) + r")\b\s*[:：=]?\s*")


def _tested_values(tested):
    """분석대상 입력 칸의 값(대조용) — 문장 칸과 role·limited_risk."""
    vals = [_norm(tested.get(k)) for k in TESTED_TEXT_KEYS]
    vals += [_norm(str(tested.get(k)).lower()) for k in TESTED_FLAG_KEYS if tested.get(k) is not None]
    return [v for v in vals if v]


def _from_tested(part, tested_vals):
    """근거 조각이 분석대상 입력을 옮긴 것인지 — 칸 이름('limited_risk: true')과 쉼표로 이어 붙인 값들을 나눠, 조각마다 입력 값 안에 있어야 함."""
    if not _TESTED_KEY_RE.search(part):
        return False
    chunks = [_norm(c.lower()) for seg in _TESTED_KEY_RE.split(part) for c in re.split(r"[,;，]", seg)]
    chunks = [c for c in chunks if c and c != "분석대상"]
    return bool(chunks) and all(any(c in v for v in tested_vals) for c in chunks)


def _ordered_cover(piece, src):
    """조각 글자 가운데 원문과 같은 순서로 4자 이상 이어서 겹치는 부분의 비율 — 원문 문장에 주어를 붙이거나 일부를 줄여 옮긴 것은 높고, 낱말만 겹치는 다른 문장은 낮음."""
    from difflib import SequenceMatcher
    if not piece or not src:
        return 0.0
    return sum(b.size for b in SequenceMatcher(None, piece, src, autojunk=False).get_matching_blocks() if b.size >= 4) / len(piece)


def _bigram_cover(piece, srcs):
    """원문에 없는 조각이 원문 말을 줄이거나 이어 쓴 것인지 — 글자 2개 묶음이 원문에 있는 비율."""
    grams = [piece[i:i + 2] for i in range(len(piece) - 1)]
    return sum(any(g in s_ for s_ in srcs) for g in grams) / len(grams) if grams else 0.0


QUOTE_FUZZY_MIN_LEN = 10  # 이보다 짧은 조각은 원문과 글자 그대로 같아야 함(짧으면 우연히 겹침)
QUOTE_COVER_MIN = 0.7     # 분석대상 입력을 줄여 쓴 조각은 글자 2개 묶음 70% 이상이 입력에 있으면 '일부 일치'(사용자가 넣은 글이라 느슨하게). 같은 비율로 질문 글과 겹치면 질문 문장을 근거로 댄 것으로 봄
QUOTE_NEAR_MIN = 0.8      # 원문에 그대로 없는 조각은 글자의 80% 이상이 원문과 같은 순서로 이어 겹쳐야 '일부 일치' — 2026-11-18 화장품 74곳 측정: 주어만 붙인 인용은 0.88 이상, 새로 쓴 문장은 0.68 이하, 다른 회사 문장이 통과한 비율 0.16%(54/33,763)


def _channel_text(c):
    """후보 sales_channel(계산 MCP가 사업보고서 '매출 및 수주상황'에서 뽑은 판매조직·판매경로·판매방법·주요 매출처 원문) — 원문 글로(2026-11-19)."""
    sc = c.get("sales_channel")
    if isinstance(sc, dict):
        sc = sc.get("value", sc)
        if isinstance(sc, dict):
            tp = sc.get("topics") or {}
            parts = [f"[{k}] {str(v)[:600]}" for k, v in tp.items() if str(v).strip()] if isinstance(tp, dict) else []
            sh = sc.get("shares") or []
            if sh:
                parts.append("[판매경로 비중] " + "; ".join(f"{x.get('경로', x.get('name', ''))} {x.get('비중', x.get('share', ''))}" if isinstance(x, dict) else str(x) for x in sh)[:300])
            return " ".join(parts)
    return str(sc or "")[:1500]


def _cand_text(c):
    return f"{c.get('description', '')} {' '.join(map(str, c.get('sales_lines') or []))} {_channel_text(c)}".strip()


def _cand_src(c):
    return _norm(_cand_text(c))


# R1 취급 품목 — 제품군을 원문 낱말로 도구가 먼저 정함(2026-11-18 결정). 6번 판정에서 R1이 갈린 28곳 중 약 25곳은
# 모델이 제조·ODM·자체 브랜드를 품목에 끌어들이거나('다름') '화장품'이라고만 적혀 세부를 몰라 '불명'으로 흔들렸음 — 판정 범위 밖.
# 업종 팩(2026-11-19 결정: 업종별 지식은 깔때기 3·4층에만) — data/tp_packs/*.json. 분석대상 품목·설명에 같은 제품군 낱말이 처음 걸리는 팩을 씀.
# 화장품은 후보 원문 실측으로 손으로 만든 목록, 컴퓨터는 한국표준산업분류 해설서 예시 품목에서 만든 목록(bench_ksic/make_pack.py).
_PACK_ORDER = ("cosmetics", "computer", "pharma")
_PACK_DIR = os.path.join(os.path.dirname(__file__), "data", "tp_packs")


def _words_re(words):
    return "|".join(r"\s*".join(map(re.escape, w.replace(" ", ""))) for w in sorted(set(words), key=lambda w: -len(w.replace(" ", ""))))


def _load_pack(pid):
    with open(os.path.join(_PACK_DIR, f"{pid}.json"), encoding="utf-8") as f:
        p = json.load(f)
    rx = p.get("정규식") or {"같은 제품군": _words_re(x["낱말"] for x in p["같은 제품군"]),
                           "다른 제품군": _words_re(w for w, _code in p["다른 제품군"])}
    return {"id": p["id"], "제품군": p["제품군"], "출처": p["출처"], "업종코드": p["업종코드"],
            "same": re.compile(rx["같은 제품군"]), "other": re.compile(rx["다른 제품군"])}


PACKS = [_load_pack(p) for p in _PACK_ORDER]
_R1_HOLDING = re.compile(r"순수\s*지주\s*회사|지주\s*사업을\s*중점")


def _pack_for(tested):
    tt = f"{tested.get('products', '')} {tested.get('description', '')}"
    return next((p for p in PACKS if p["same"].search(tt)), None)


def _code_rel(code, pack_codes):
    """후보 DART 등록 업종코드와 팩 업종코드의 관계 — 같음(팩 코드이거나 그 아래)·넓음(팩 코드의 상위, 판단 못 함)·다름·None(코드 없음)."""
    c = re.sub(r"\D", "", str(code or ""))
    if not c:
        return None, ""
    if any(c.startswith(p) for p in pack_codes):
        return "같음", c
    if any(p.startswith(c) for p in pack_codes):
        return "넓음", c
    return "다름", c


CODE_CONFLICT = "업종코드 오등록 의심"
R1_NOT_FOUND = "품목 서술(매출 구성 품목 이름·사업 목적 문장)을 찾지 못함"
R1_NO_WORDS = "product_words(같은·다른 제품군 낱말)도 넣지 않음"


def _cand_product(c, tested):
    """후보 제품군을 원문 낱말과 DART 등록 업종코드로 — 반환 (가까움|다름|불명, 근거) 또는 None(모델에 맡김).
    순수 지주회사 → 다름. 같은 제품군 사업부문의 매출 비중 50% 이상 → 가까움.
    원문 낱말: 분석대상 제품군 낱말만 있으면 가까움, 다른 제품군 낱말만 있으면 다름(2026-11-19).
    업종코드 교차 확인(2026-11-19 승미님 결정 — 표현이 회사마다 달라 낱말 목록을 늘리지 않고 숫자 코드를 같이 봄):
      원문과 코드가 같은 쪽 → 그대로, 원문과 코드가 엇갈림 → 불명 + '업종코드 오등록 의심'(사람 확인),
      원문에 어느 제품군 낱말도 없으면 코드가 다름 → 다름, 코드가 같거나 넓으면 모델에 — 코드만으로 '가까움'은 주지 않음
      (고침용 자료에서 코드만으로 가까움 7건 중 2건이 다른 사업 — 한의원 컨설팅, 화장용 브러시. 코드만으로 다름 2건은 맞음).
    제조·ODM·자체 브랜드·수입 여부는 보지 않는다(R2·R4 몫). 다른 제품군이 섞이고 비중을 모르면 None."""
    pk = _pack_for(tested)
    if not pk:
        return None
    grp, pat = pk["제품군"], pk["same"].pattern
    t = _cand_text(c)
    hm = _R1_HOLDING.search(t)
    if hm:
        return "다름", "순수 지주회사 — 직접 파는 물건이 없음: " + _snip(t, hm)
    for m in re.finditer(r"(?:" + pat + r")\s*(?:사업\s*부문|사업부|사업|부문)[^%]{0,80}?(\d{1,3}(?:\.\d+)?)\s*%", t):
        if 50 <= float(m.group(1)) <= 100:
            return "가까움", f"{grp} 사업부문 매출 비중 {m.group(1)}%: " + _snip(t, m)
    gm = pk["same"].search(t)
    om = pk["other"].search(t)
    rel, code = _code_rel(c.get("industry_code"), pk["업종코드"])
    ctag = f"업종코드 {code}" if code else ""
    if gm and not om:
        if rel == "다름":
            return "불명", f"{CODE_CONFLICT} — 원문은 {grp}인데 등록 {ctag}는 {grp} 업종({', '.join(pk['업종코드'])})이 아님: " + _snip(t, gm)
        return "가까움", f"후보 원문의 제품군이 {grp}뿐(다른 제품군 낱말 없음, 업종 팩 {pk['id']}{', ' + ctag + ' ' + rel if rel else ''}): " + _snip(t, gm)
    if om and not gm:
        if rel == "같음":
            return "불명", f"{CODE_CONFLICT} — 등록 {ctag}는 {grp} 업종인데 원문에는 다른 제품군 '{om.group(0)}'만: " + _snip(t, om)
        return "다름", f"후보 원문에 {grp} 낱말이 없고 다른 제품군 '{om.group(0)}'(업종 팩 {pk['id']}{', ' + ctag + ' ' + rel if rel else ''}): " + _snip(t, om)
    if not gm and not om and rel == "다름":
        return "다름", f"원문에 제품군 낱말이 없고 등록 {ctag}가 {grp} 업종({', '.join(pk['업종코드'])})이 아님"
    return None


RISK_WORDS = re.compile(r"재고|반품|가격\s*변동|채권|대손|위험|리스크|보증|위탁|손실|클레임")    # R15 '다름·가까움'은 후보 근거에 이런 위험 서술이 있을 때만(2026-11-18 결정)
SEGMENT_WORDS = re.compile(r"부문|임대업|임대\s*사업|지주|[가-힣]+사업\s*(?:과|및|,|·)\s*[가-힣]+사업")  # R12 — 다른 사업·부문 서술이 보이면 모델 판정을 그대로 둠


def _ask_src():
    """모델에 준 질문 글(신호 이름·묻는 것·판정 범위) — 이것을 근거로 대면 근거가 아님."""
    return _norm(" ".join(f"{v['이름']} {v['묻는 것']} {v.get('판정 범위', '')}" for v in SIGNALS.values()))


def _verify(j, tested, cand_by, targets):
    """모델 판정 검증 — 후보·신호가 요청한 것인지, 근거 문장이 원문에 그대로 있는지. 반환 {후보: {신호: row}}, 무시한 항목 목록"""
    out, dropped = {}, []
    tested_src = _norm(" ".join(str(tested.get(k, "")) for k in TESTED_TEXT_KEYS))
    tested_vals = _tested_values(tested)
    for r in (j or {}).get("판정", []) if isinstance(j, dict) else []:
        if not isinstance(r, dict):
            continue
        name, sig = r.get("후보"), r.get("신호")
        if name not in cand_by or sig not in targets.get(name, ()):
            dropped.append(f"{name}·{sig}: 요청하지 않은 후보·신호")
            continue
        v = model_v = r.get("판정") if r.get("판정") in VERDICTS else "불명"
        conf = r.get("확신도") if r.get("확신도") in CONF else "낮음"
        quote = " / ".join(str(r.get(k) or "").strip() for k in ("근거 문장", "분석대상 근거") if str(r.get(k) or "").strip())
        src = _cand_src(cand_by[name])
        exact = near = 0
        bad = []                                         # 원문에서 온 것이 아닌 조각과 그 까닭
        cand_parts = []                                  # 후보 원문에서 온 조각(R15 위험 서술 검사용)
        for part in _parts(quote):
            p = _norm(part)
            if p in src or p in tested_src or _from_tested(part, tested_vals):
                exact += 1
                if p in src:
                    cand_parts.append(part)
            elif len(p) >= QUOTE_FUZZY_MIN_LEN and (_ordered_cover(p, src) >= QUOTE_NEAR_MIN or _bigram_cover(p, (tested_src,)) >= QUOTE_COVER_MIN):
                near += 1                                # 원문 문장 앞에 '당사는'을 붙이거나 줄여 옮김 — 판정은 그대로, 확신도만 낮춤(2026-11-17 측정: 낮춘 89건 중 58건이 이 경우였음)
                if _ordered_cover(p, src) >= QUOTE_NEAR_MIN:
                    cand_parts.append(part)
            elif any(len(p) >= QUOTE_FUZZY_MIN_LEN and p in _cand_src(o) for n_, o in cand_by.items() if n_ != name):
                bad.append("다른 후보의 문장")
            elif len(p) >= QUOTE_FUZZY_MIN_LEN and _bigram_cover(p, (_ask_src(),)) >= QUOTE_COVER_MIN:
                bad.append("질문 문장을 근거로 댐")
            else:
                bad.append("원문에 없는 말·새로 쓴 문장")
        row_extra = {}
        if bad:
            check = f"원문에 없음({'·'.join(sorted(set(bad)))}) — 판정을 불명으로 낮춤"
            if v != "불명":
                row_extra["AI 원래 판정"] = model_v      # 낮추기 전 판정 — 흔들림 원인을 다시 묻지 않고 가릴 수 있게 남김
            v, conf = "불명", "낮음"
        elif near:
            check = f"일부 일치 — 원문을 고쳐 옮긴 조각 {near}개(주어 붙임·줄임), 확신도 한 단계 낮춤"
            conf = {"높음": "보통", "보통": "낮음"}.get(conf, "낮음")
        elif exact:
            check = "원문 일치"
        elif quote:
            check = "원문에 없음(대조할 문장이 없음) — 판정을 불명으로 낮춤"
            if v != "불명":
                row_extra["AI 원래 판정"] = model_v
            v, conf = "불명", "낮음"
        else:
            check = "근거 문장 없음"
            if v != "불명":
                conf = "낮음"
        if sig == "R15" and v != "불명" and not RISK_WORDS.search(" ".join(cand_parts)):
            row_extra.setdefault("AI 원래 판정", model_v)    # 위험 서술 없이 '제조사라 위험을 질 것'처럼 미룬 판정 — 실행마다 갈렸음(2026-11-18 측정: R15 갈린 후보 17곳 → 1곳)
            check += " · 후보 근거에 위험 서술(재고·반품·가격변동·채권) 없음 — R15는 불명(제조·유통 차이는 R2 몫)"
            v, conf = "불명", "낮음"
        elif sig == "R12" and model_v == "불명" and _cand_text(cand_by[name]).strip() and not SEGMENT_WORDS.search(_cand_text(cand_by[name])):
            row_extra["AI 원래 판정"] = model_v              # 다른 사업 서술이 없으면 한 사업만 하는 회사(판정 범위 규칙) — 모델이 실행마다 가까움·불명을 오갔음(R12 갈린 후보 15곳 → 7곳)
            check += " · 다른 사업·부문 서술 없음 — 한 사업만 하는 회사로 봄(가까움)"
            v, conf = "가까움", "보통"
        out.setdefault(name, {})[sig] = {"판정": v, "이유": str(r.get("이유", ""))[:400], "근거 문장": quote[:400], "원문 확인": check,
                                         "확신도": conf, "판정 주체": "AI(문장)", **row_extra}
    return out, dropped


# ── 사실 규칙(2026-12-25) ─────────────────────────────────────────────────────────────────────────────
# 권고를 정하는 핵심 신호(R1~R4)와 사업부문 혼재(R12)는 모델이 판정하지 않는다. 도구가 후보 원문과 공시 숫자에서 사실을 뽑고(값마다 출처),
# 같음·다름은 아래 규칙이 정한다 — 같은 입력이면 처음 돌릴 때도 결과가 같다. 규칙이 정하지 못하면 '불명'으로 두고 사실과 물을 것을 낸다.
# 그 신호의 판정을 사용자 쪽(사람·사용자 AI)이 judgments로 넣으면 그것을 쓰되 판정 주체를 표시한다 — 규칙이 정한 신호는 규칙이 앞선다.
# 낱말 목록은 법령·지침에 근거가 없는 도구의 목록이므로 걸린 문장을 늘 함께 보여 준다. 신호 자체의 근거(시행규칙 제6조·OECD 지침)는 신호 설명의 '근거 층'.
FACT_SIGNALS = ("R1", "R2", "R3", "R4", "R12")
WORDS_BASIS = "낱말 목록: 근거 못 찾음(법령·지침에 낱말 기준 없음 — 도구가 정한 목록이라 걸린 문장을 함께 보여 줌)"
# 무엇을 보는지는 원문에 있음(2026-12-25 원문 확인) — 낱말 목록만 도구의 것
BASIS_STAGE = "보는 것의 근거: 시행규칙 제6조①6호(도매ㆍ소매 등 거래단계)·제6조①2호(제조 등 핵심 기능)·OECD 지침 1.130(the level of the market, e.g. retail or wholesale)"
BASIS_FUNC = "보는 것의 근거: 시행규칙 제6조①2호(연구ㆍ개발, 마케팅, 광고 등 수행하고 있는 핵심 기능)"
# 거래단계(누구에게 어떻게 파는가)는 도구가 문장을 읽어 정하지 않는다 — 부정·복합어·사들이는 말을 낱말로 가를 수 없다. 관련 문장을 골라 보여 주고 불명으로 둔다(고르는 말은 판정에 쓰지 않음).
_STAGE_KEY = ("다단계", "소매", "2차 도매")          # 이 가운데 하나라도 한쪽에만 있으면 거래단계가 다름(도매끼리는 같음)
_STAGE_CUE = re.compile(r"판매|공급|납품|유통|도매|소매|대리점|고객|소비자|거래처|채널|경로|매출처|직영|가맹|온라인|쇼핑")


_SENT_END = re.compile(r"(?<!\d)\.(?=\s|$)\s*|[。\n]")     # 문장 끝 — 소수점('0.5%')·날짜('2001. 3. 2.')·주소('www.a.kr') 안의 점에서는 자르지 않음


def _related(text, pat, limit=8):
    """pat에 걸리는 문장 — 사람·사용자 AI가 읽을 문장을 고르는 데만 씀. 반환 (문장 목록, 다 보여 주지 못한 문장 수)."""
    hit = [x.strip() for x in _SENT_END.split(str(text or "")) if x.strip() and pat.search(x)]
    return [x[:200] for x in hit[:limit]], max(0, len(hit) - limit)
_NEG = r"(?![^.]{0,15}(?:없|않|아니))"
_R3_OWN = re.compile(r"(?:광고|마케팅|판촉|프로모션|홍보)[^.]{0,30}(?:직접|자체|집행|기획)" + _NEG + r"|(?:직접|자체)[^.]{0,20}(?:광고|마케팅|판촉|프로모션)" + _NEG)
_R3_HQ = re.compile(r"(?:마케팅|광고)[^.]{0,25}본사|본사[^.]{0,15}(?:마케팅|광고)")
_R4_OWN = re.compile(r"(?:기업\s*부설\s*연구소|연구소|연구\s*개발|자체\s*개발|자체\s*브랜드|자사\s*브랜드|특허|R&D)" + _NEG, re.I)
_R4_NONE = re.compile(r"(?:연구\s*개발|브랜드|무형자산)[^.,]{0,10}없")


def _find_word(w, text):
    """띄어쓰기를 무시하고 낱말이 걸린 자리."""
    return re.search(r"\s*".join(map(re.escape, re.sub(r"\s+", "", w))), text)


# R1 일반 규칙(2026-12-25) — 업종 팩이 없는 품목. 분석대상 products에서 제품군 낱말을 뽑아 후보 공시의 품목 서술(매출 구성 품목 이름, 사업 목적 문장)과 대조한다.
# 보는 것의 근거: 시행규칙 제6조①1호가목(재화의 물리적 특성 등), OECD 지침 1.128·1.129(이익 지표 방법은 제품 유사성보다 기능 유사성을 더 봄 — 사안에 따라).
# 낱말을 뽑는 규칙(조사·형식어·넓은 낱말 목록)은 법령·지침에 없는 도구의 목록 — 걸린 낱말과 문장을 늘 함께 보여 주고, 못 가르면 불명으로 둔다.
_P_FAMILY = (("기계", "기기", "장비", "설비", "장치", "기구"), ("소재", "재료", "자재", "원료", "원자재"))   # 넓은 낱말 — 혼자서는 제품군을 가르지 못함. 같은 묶음 안의 다른 낱말은 같은지 다른지 정하지 않음
_P_BROAD = {w for f in _P_FAMILY for w in f}
_P_BROAD_ORDER = sorted(_P_BROAD, key=lambda x: (-len(x), x))
_P_TAIL = ("제품", "부품", "상품", "용품")
_P_STOP = set("해외 본사 국내 수입 수출 수출입 판매 판매업 제조 제조업 생산 유통 도매 소매 도소매 도매업 소매업 공급 무역 중개 사업 영업 관련 각종 기타 단일 품목 완제품 반제품 제품 상품 부품 용품 만든 주요 주된 "
              "전문 당사 회사 주식회사 이하 브랜드 자체 자사 그룹 글로벌 일체 전반 포함 대한 위한 통한 목적 설립 매출 매출액 내수 용역 서비스 수수료 수익 임대 임대료 렌탈 공사 수리 설치 보수 외 것 수 그 이".split())
_P_ACT = re.compile(r"수출입|수입(?!금)|판매(?!처)|제조(?!사|업체|업자|원)|도\W?소매|도매|소매|유통|무역|공급|중개|수리|임대|생산|매입|제작|설계|보수")
_P_PURPOSE = re.compile(r"목적|사업|영위|주업|주요\s*영업|전문|업체|기업입니다")
_P_SUBJ = re.compile(r"(?:[가-힣\)\"”'’]\s?[은는]|설립되어|설립되었으며|설립되었고|설립하여|설립된\s*후|설립한)\s")
_P_JOSA = re.compile(r"(?:으로|의|과|와|을|를|류|등)$")
_P_NONOBJ = re.compile(r"(?:에게|에서|로부터|부터|까지|에)$")          # 파는 상대·장소를 가리키는 말('제조업체에')은 품목이 아님


_P_ACCOUNT = re.compile(r"상품|제품|매출액?|수출액?|내수|기타|용역|서비스|수수료|수익|수입금?|임대료?|렌탈|공사|수리|설치|교정|커미션|중계무역|부산물|영업|및|AS|[^가-힣A-Za-z]", re.I)


def _tail_broad(w):
    """낱말 끝에 이어 붙은 넓은 낱말들 — '기계장치' → {기계, 장치}, '소재하며' → 없음(낱말 가운데·앞에 있는 것은 품목 말이 아닐 수 있음)."""
    got = set()
    while True:
        t = next((x for x in _P_TAIL if w.endswith(x) and len(w) > len(x)), None)     # '기계제품'·'기계부품'의 끝말은 떼고 봄
        if t:
            w = w[:-len(t)]
            continue
        b = next((x for x in _P_BROAD_ORDER if w.endswith(x)), None)                  # 긴 낱말부터, 늘 같은 순서('원자재'를 '자재'보다 먼저)
        if not b:
            return got
        got.add(b)
        w = w[:-len(b)]


def _drop_josa(text):
    """사용자가 쓴 글에서 낱말 끝의 주격·보조사만 뗌 — 받침 뒤의 '이'·'은', 받침 없는 글자 뒤의 '가'·'는'('트레이'·'디스플레이'의 '이'는 떼지 않음)."""
    def f(m):
        prev, j = m.group(1)[-1], m.group(2)
        has = (ord(prev) - 0xAC00) % 28 != 0
        return m.group(1) if has == (j in "이은") else m.group(0)
    return re.sub(r"([가-힣]{2,})([이가은는])(?=\s|$|[,·ㆍ.])", f, str(text or ""))


def _rows(c):
    """매출 구성 줄 — [(품목 이름, 금액 또는 None)]. 이름이 없는 줄은 버리고, 금액은 0보다 큰 유한한 숫자만(참·거짓 값, 숫자가 아닌 값은 금액 없음)."""
    out = []
    for r in c.get("product_rows") or []:
        lab = r.get("label") if isinstance(r, dict) else r
        if not isinstance(lab, str) or not lab.strip():
            continue
        a = r.get("amount") if isinstance(r, dict) else None
        ok = isinstance(a, (int, float)) and not isinstance(a, bool) and a == a and 0 < a < float("inf")
        try:
            out.append((lab.strip(), float(a) if ok else None))
        except OverflowError:
            out.append((lab.strip(), None))
    return out


def _named_label(label):
    """매출 구성 줄 이름이 품목 이름인가 — '상품매출'·'용역매출' 같은 계정 이름뿐이면 품목 서술이 아님."""
    return len(_P_ACCOUNT.sub("", str(label or ""))) >= 2 and bool(_ptokens(label))


def _ptokens(text):
    """품목 서술에서 (용도 낱말들, 제품 낱말) 목록을 뽑음 — '…용'은 바로 뒤 낱말의 용도로 붙임."""
    out, mods = [], []
    text = re.sub(r"(?:주식회사|유한회사|\(주\)|㈜)\s*[가-힣A-Za-z]+|[가-힣A-Za-z]+\s*(?:주식회사|유한회사|\(주\)|㈜)", " ", str(text or ""))   # 회사 이름 속 낱말('가상기계 주식회사')은 품목이 아님
    for tok in re.findall(r"[가-힣A-Za-z]+", text):
        if len(tok) > 2 and _P_NONOBJ.search(tok):
            mods = []
            continue
        while len(tok) > 2:
            m = _P_JOSA.search(tok)
            if not m or len(tok) - len(m.group(0)) < 2:
                break
            tok = tok[:m.start()]
        i = tok.find("용")
        if len(tok) >= 3 and tok.endswith("용"):
            mods.append(tok)
            continue
        if i >= 2 and len(tok) - i - 1 >= 2 and any(b in tok[i + 1:] for b in _P_BROAD):   # '산업용기계장치' → 산업용 + 기계장치
            mods.append(tok[:i + 1])
            tok = tok[i + 1:]
        if len(tok) < 2 or tok in _P_STOP:
            continue
        out.append((tuple(mods), tok))
        mods = []
    return out


# 문장 끝 — '다.'·'。'·줄바꿈과, 뒤에 글자가 바로 붙지 않은 마침표. '수출입.도소매'처럼 낱말 사이에 붙은 점은 문장 끝이 아님(2026-12-26: 후보 한 곳의 품목 문장을 못 찾던 원인)
_P_SENT = re.compile(r"(?<=[다함음임됨])\.|\.(?![가-힣A-Za-z0-9])|[。\n]")


def _cand_product_phrases(c):
    """후보 공시의 품목 서술 — [(출처, 문장 조각)]. 매출 구성 품목 이름과, 사업 목적 문장에서 '…의 판매·제조' 앞부분."""
    out = []
    for lab, _a in _rows(c):
        if _named_label(lab):
            out.append(("매출 구성 품목", lab[:80]))
    sents = _P_SENT.split(str(c.get("description") or ""))
    marked = any(_P_ACT.search(x) and _P_PURPOSE.search(x) for x in sents)      # 사업 목적을 밝힌 문장이 있으면 그 문장만, 없으면(짧은 설명) 사고파는 말이 있는 문장을 봄
    for sent in sents:
        m = _P_ACT.search(sent)
        if not m or (marked and not _P_PURPOSE.search(sent)):
            continue
        clause = sent[:m.start()]
        cut = [x.end() for x in _P_SUBJ.finditer(clause)]
        clause = clause[cut[-1]:] if cut else clause
        if _ptokens(clause):
            out.append(("사업 목적 문장", clause.strip()[-120:]))
    return out


def _r1_general(tested, c, extra=()):
    """일반 품목 규칙 — 반환 (판정, 이유, 근거 문장, 사실, 미결 여부, 확신도) 또는 None(분석대상 products에 제품군 낱말이 없음)."""
    tt = _ptokens(_drop_josa(tested.get("products")))
    spec = [w for _, w in tt if w not in _P_BROAD]
    broad = [(tuple(x[:-1] for x in mods), w) for mods, w in tt if w in _P_BROAD]
    if not spec and not broad:
        return None
    phrases = [("모델이 읽은 품목(인용문 대조 통과)", str(x)[:80]) for x in extra] + _cand_product_phrases(c)
    words = {"분석대상 제품군 낱말": spec + [("·".join(m) + "용 " if m else "") + w for m, w in broad]}
    if not phrases:
        return "불명", f"후보 공시에서 {R1_NOT_FOUND} — 주요 제품·상품을 확인", "", words, True, "낮음"
    hit_spec, hit_use, hit_broad, hit_conf, hit_fam = [], [], [], [], []
    fam_of = lambda x: next((i for i, f in enumerate(_P_FAMILY) if x in f), None)
    t_fams = {fam_of(x) for _, x in broad}
    for src, ph in phrases:
        toks = _ptokens(ph)
        c_fams = {fam_of(b) for _, w in toks for b in _tail_broad(w)}
        for mods, w in toks:
            cm = tuple(x[:-1] for x in mods)
            s_ = next((x for x in spec if x in w), None)
            if s_ and t_fams and c_fams and not t_fams & c_fams:      # '반도체 장비'와 '반도체 소재' — 구체 낱말은 같아도 제품군 낱말의 묶음이 다름
                hit_conf.append((f"{s_}: 후보 품목 서술의 제품군 낱말 묶음이 분석대상과 다름", src, ph)); continue
            if s_:
                hit_spec.append((s_, src, ph)); continue
            b_ = next(((tm, x) for tm, x in broad if x in _tail_broad(w)), None)
            if b_:
                tm, x = b_
                if tm and cm and not set(tm) & set(cm):
                    hit_conf.append((f"{'·'.join(cm)}용 {w} ↔ {'·'.join(tm)}용 {x}", src, ph))
                elif tm and (set(tm) & set(cm) or any(t_ in w for t_ in tm)):
                    hit_use.append((f"{'·'.join(tm)}용 {x}", src, ph))
                else:
                    hit_broad.append((x, src, ph))
                continue
            fam = next((f for f in _P_FAMILY if any(x in f for _, x in broad)), None)
            f_ = next((x for x in (fam or ()) if x in _tail_broad(w)), None)
            if f_:
                hit_fam.append((f"{w}({f_})", src, ph))
    words["후보 품목 서술"] = [f"{src}: {ph}" for src, ph in phrases[:4]]
    q = lambda hits: " / ".join(dict.fromkeys(f"{src} '{ph}'" for _, src, ph in hits))[:300]
    names = lambda hits: sorted({h[0] for h in hits})
    # 매출 구성에 품목 이름이 둘 이상 있고 금액이 있으면, 같은 제품군 낱말이 걸린 품목의 매출 비중을 봄 — 절반 미만이면 가까움을 주지 않음(다른 제품군이 섞인 회사)
    keys = spec + [x for _, x in broad]
    named = [(lab, a) for lab, a in _rows(c) if a is not None and _named_label(lab)]
    other_fam = lambda lab: bool(t_fams) and bool(cf := {fam_of(b) for _, w in _ptokens(lab) for b in _tail_broad(w)}) and not t_fams & cf   # 낱말은 같아도 제품군 낱말 묶음이 다른 줄
    share = None
    if len(named) >= 2:
        tot = sum(a for _, a in named)
        share = sum(a for lab, a in named if not other_fam(lab) and any(k in w for _, w in _ptokens(lab) for k in keys)) / tot
        words["같은 제품군 품목의 매출 비중"] = f"{share:.0%}(품목 이름이 있는 매출 구성 {len(named)}줄 기준)"
    # 다른 제품군 품목의 매출 비중 — 품목 이름이 있고 분석대상 낱말도 같은 묶음 낱말도 없는 줄 ÷ 금액이 있는 매출 구성 줄 전체
    fam_ = {x for f in _P_FAMILY if any(b in f for _, b in broad) for x in f}
    amt = [(lab, a) for lab, a in _rows(c) if a is not None]
    oth = [(lab, a) for lab, a in amt if _named_label(lab) and not any(k in w for _, w in _ptokens(lab) for k in list(keys) + sorted(fam_))]
    other_share = sum(a for _, a in oth) / sum(a for _, a in amt) if amt else None
    other_names = [lab[:30] for lab, _ in sorted(oth, key=lambda x: -x[1])]
    if other_share is not None:
        words["다른 품목의 매출 비중"] = f"{other_share:.0%}(금액이 있는 매출 구성 {len(amt)}줄 기준)"
    in_desc = any(k in re.sub(r"\s+", "", _cand_text(c)) for k in keys)
    if other_share is not None and other_share >= 0.5 and not in_desc and not any(src != "매출 구성 품목" for _, src, _ in hit_spec + hit_use + hit_broad):
        return ("불명", f"매출 구성에 분석대상 제품군 낱말이 없는 품목 {other_names[:4]}이(가) 매출의 {other_share:.0%} — 다른 제품군인지 표현만 다른지 낱말로는 가르지 못함. 주요 취급 품목을 확인",
                " / ".join(f"매출 구성 품목 '{x}'" for x in other_names[:4])[:300], {**words, "일치 수준": "낱말 없는 품목이 매출 절반 이상"}, True, "낮음")
    if (hit_spec or hit_use or hit_broad) and share is not None and share < 0.5 and not any(src != "매출 구성 품목" for _, src, _ in hit_spec + hit_use + hit_broad):
        return ("불명", f"같은 제품군 낱말이 걸린 품목의 매출 비중이 {share:.0%}로 절반 미만 — 다른 제품군이 섞인 회사인지 확인", q(hit_spec + hit_use + hit_broad),
                {**words, "일치 수준": "같은 제품군 비중 절반 미만"}, True, "낮음")
    if hit_spec:
        return "가까움", f"분석대상 제품군 낱말 {names(hit_spec)}이(가) 후보 품목 서술에 있음", q(hit_spec), {**words, "일치 수준": "구체 낱말"}, False, "보통"
    if hit_use:
        return "가까움", f"용도와 제품군이 함께 일치 {names(hit_use)}", q(hit_use), {**words, "일치 수준": "용도·제품군"}, False, "보통"
    if hit_broad:
        return ("가까움", f"넓은 제품군 낱말 {names(hit_broad)}만 일치 — 이익 지표 방법은 제품보다 기능 유사성을 더 보지만(OECD 지침 1.129) 거래순이익률방법도 유사성 확보나 차이 조정이 필요(시행규칙 제6조②4호): "
                "세부 품목 차이가 이익률에 주는 영향을 사람이 확인", q(hit_broad), {**words, "일치 수준": "넓은 제품군"}, False, "낮음")
    if hit_conf:
        return "불명", f"낱말은 같으나 용도 또는 제품군 낱말의 묶음이 다름 {names(hit_conf)} — 같은 제품군으로 볼지 확인", q(hit_conf), {**words, "일치 수준": "용도 다름"}, True, "낮음"
    if hit_fam:
        return "불명", f"분석대상 낱말과 같은 묶음의 다른 낱말 {names(hit_fam)}만 있음 — 표현만 다른지 품목이 다른지 낱말로는 가르지 못함. 주요 취급 품목을 확인", q(hit_fam), {**words, "일치 수준": "같은 묶음의 다른 낱말"}, True, "낮음"
    whole = re.sub(r"\s+", "", _cand_text(c))
    else_ = [k for k in keys if k in whole]                # 품목 서술로 읽은 곳 밖에 낱말이 있으면 서술을 잘못 골랐을 수 있음
    if else_:
        m_ = _find_word(else_[0], _cand_text(c))
        return ("불명", f"제품군 낱말 {else_}이(가) 품목 서술로 읽은 곳에는 없고 다른 문장에 있음 — 주요 취급 품목인지 확인", _snip(_cand_text(c), m_) if m_ else "",
                {**words, "일치 수준": "품목 서술 밖에만 낱말"}, True, "낮음")
    return ("불명", f"후보 품목 서술에 분석대상 제품군 낱말 {words['분석대상 제품군 낱말']}이(가) 없음 — 낱말이 없다는 것만으로 다른 품목이라고 하지 않음(표현이 다를 수 있음). 주요 취급 품목이 같은 제품군인지 확인",
            " / ".join(words["후보 품목 서술"])[:300], {**words, "일치 수준": "낱말 없음"}, True, "낮음")


R1_GENERAL_RULE = ("분석대상 products의 제품군 낱말을 후보 공시의 품목 서술(매출 구성 품목 이름·사업 목적 문장)과 대조 — 구체 낱말이 있으면 가까움, 넓은 낱말(기계·장비 등)만 같으면 가까움(확신도 낮음, 용도가 다르면 불명), "
                   "같은 묶음의 다른 낱말뿐이거나 낱말이 품목 서술 밖에만 있거나 어느 낱말도 없으면 불명(낱말이 없다는 것만으로 다르다고 하지 않음), 매출 구성에 분석대상 낱말이 없는 품목이 매출의 절반 이상이어도 불명(비중을 보여 줌) — 이 규칙은 다름을 내지 않음. 완제품과 부품의 구분은 보지 않음 · 보는 것의 근거: 시행규칙 제6조①1호가목·OECD 지침 1.128·1.129 · 낱말을 뽑는 목록(조사·형식어·넓은 낱말): 근거 못 찾음(도구가 정한 목록)")


# ── 모델이 읽은 사실(2026-12-25) ─────────────────────────────────────────────────────────────────────────
# 문장을 읽어 뜻을 정하는 일(누구에게 파는가, 직접 만드는가, 광고·연구개발을 하는가, 무엇을 파는가)은 모델 몫이다 — 낱말로 부정·복합어·수동 구문을 가르지 않는다.
# 도구는 ① 후보 공시에서 그 항목과 관련된 문장을 찾아 넘기고 ② 모델(사용자 AI)이 돌려준 사실마다 인용문이 원문에 글자 그대로 있는지 대조해 없으면 버리고
# ③ 통과한 사실을 저장해 같은 입력에 다시 쓰고 ④ 사실 → 같음·다름 판정은 지금처럼 규칙이 한다. 받은 회차마다 값이 다르면 '사실 갈림'으로 인용문과 함께 보여 주고 쓰지 않는다.
FACT_ITEMS = {
    "거래단계": {"값": ("도매", "소매", "2차 도매", "다단계"), "여럿": True, "신호": "R2",
             "묻는 것": "후보가 누구에게 어떻게 파는가 — 사업자(대리점·유통업체·제조업체·소매업체)에게 팔면 도매, 다른 도매업체에서 사서 다시 사업자에게 팔면 2차 도매, 소비자에게 직접 팔면 소매, 방문·다단계 판매면 다단계. 여러 가지면 값마다 한 줄. 판매 상대(누구에게 파는지)가 적힌 문장만 — '도소매업'·'도소매' 같은 업종 분류 표현은 사실이 아님",
             "찾는 말": r"판매|공급|납품|유통|도매|소매|대리점|고객|소비자|거래처|채널|경로|매출처|직영|가맹|온라인|쇼핑"},
    "직접 제조": {"값": ("함", "안 함"), "신호": "R2", "묻는 것": "후보가 자기 설비로 직접 만드는가 — 외주·위탁 생산만 하거나 남이 만든 것을 사서 팔면 '안 함'", "찾는 말": r"제조|생산|공장|설비|외주|위탁|OEM|ODM|수입|매입"},
    "광고·마케팅 수행": {"값": ("함", "안 함"), "신호": "R3", "묻는 것": "후보가 광고·마케팅·판촉을 스스로 기획·집행하는가", "찾는 말": r"광고|마케팅|판촉|홍보|프로모션"},
    "연구개발·자체 브랜드": {"값": ("있음", "없음"), "신호": "R4", "묻는 것": "후보가 연구소·자체 개발·특허·자체 브랜드를 갖고 있는가 — 남의 브랜드 상품을 파는 것은 '없음'", "찾는 말": r"연구|개발|특허|브랜드|R&D|기술"},
    "주된 품목": {"값": None, "여럿": True, "모음": True, "신호": "R1", "묻는 것": "후보가 주로 파는(만드는) 품목 — 값은 인용문 안에 글자 그대로 있는 품목 이름(회사 이름·계정 이름 아님). 여러 가지면 값마다 한 줄",
              "찾는 말": r"제품|상품|품목|판매|제조|공급|수입|사업"},
}
FACT_TESTED = "분석대상"
FACT_QUOTE_MIN = 8        # 이보다 짧은 인용문은 어디에나 있을 수 있어 대조가 되지 않음(띄어쓰기·문장부호를 뺀 글자 수)
FACT_KEEP = 5             # 후보마다 남겨 두는 받은 회차 수
FACT_WHO = "모델(인용문 대조 통과)"


def _fact_text(c):
    """사실 인용문을 대조할 후보 원문 — 설명·매출 구성 줄·판매경로 원문·매출 구성 품목 이름."""
    labs = " ".join(lab for lab, _a in _rows(c))
    return f"{_cand_text(c)} {labs}".strip()


def _tested_text(tested):
    return " ".join(str(tested.get(k) or "") for k in TESTED_TEXT_KEYS)


# 업종 분류 표현('도소매업', '도ㆍ소매', '의류도소매업') — 판매 상대를 적은 말('도소매업체에 공급', '온라인몰에서도 소매로')은 아님. 띄어쓰기를 지우지 않은 인용문에서 찾는다.
_TRADE_LABEL = re.compile(r"(?<![가-힣])도\s*[,./]\s*소매(?!\s*(?:업|상|점))|도\s*[ㆍ·・,./]\s*소매\s*업(?!체|자)|도\s*[ㆍ·・]\s*소매(?!\s*(?:업|상|점))|(?<![가-힣])도소매(?!\s*(?:업체|업자|상|점))|(?<=[가-힣])도소매업(?!체|자)")
FACT_TESTED_ITEMS = ("거래단계", "광고·마케팅 수행", "연구개발·자체 브랜드")   # 분석대상 쪽에서 사실로 받는 항목 — 제조 여부·품목은 입력(role·products)으로 정함


def _verify_facts(facts, tested, cand_by):
    """모델이 돌려준 사실 대조 — 인용문이 그 후보 원문에 글자 그대로(띄어쓰기·문장부호 차이만 허용) 있어야 받는다. 반환 ({후보: {항목: [[값, 인용문]]}}, 버린 사실 목록)."""
    ok, dropped = {}, []
    rows = facts.get("사실") if isinstance(facts, dict) else facts
    if not isinstance(rows, list):
        return ok, [{"후보": "", "항목": "", "값": "", "인용문": "", "버린 까닭": "facts 형식이 맞지 않음 — {'사실': [{후보, 항목, 값, 인용문}]}"}]
    for r in rows if isinstance(rows, list) else []:
        if not isinstance(r, dict):
            continue
        name, item = r.get("후보"), r.get("항목")
        if not isinstance(name, str):
            name = str(name)
        val, quote = str(r.get("값") or "").strip(), str(r.get("인용문") or "").strip()

        def drop(why):
            dropped.append({"후보": str(name)[:60], "항목": str(item)[:30], "값": val[:40], "인용문": quote[:160], "버린 까닭": why})

        if isinstance(item, str) and item in (*REL_ITEMS, REL_OTHER):    # 특수관계 금액은 따로 대조(_related_facts)
            continue
        if name != FACT_TESTED and name not in cand_by:
            drop("입력에 없는 후보")
            continue
        spec = FACT_ITEMS.get(item) if isinstance(item, str) else None
        if not spec:
            drop("받지 않는 항목 — " + "·".join(FACT_ITEMS))
            continue
        if item == "거래단계" and (val == "도소매" or (val in ("도매", "소매") and _TRADE_LABEL.search(quote) and val not in _TRADE_LABEL.sub(" ", quote))):
            drop("'도소매'는 업종 분류 표현 — 판매 상대(누구에게 파는지)가 적힌 문장만 거래단계 사실로 받음")
            continue
        if name == FACT_TESTED and item not in FACT_TESTED_ITEMS:
            drop("분석대상의 이 항목은 입력(role·products)으로 정함 — 사실로 받지 않음")
            continue
        if spec["값"] and val not in spec["값"]:
            drop("받지 않는 값 — " + "|".join(spec["값"]))
            continue
        q = _norm(quote)
        if len(q) < FACT_QUOTE_MIN:
            drop(f"인용문이 없거나 너무 짧음(글자 {FACT_QUOTE_MIN}개 미만) — 대조할 수 없음")
            continue
        src = _norm(_tested_text(tested) if name == FACT_TESTED else _fact_text(cand_by[name]))
        if q not in src:
            other = next((n_ for n_, o in cand_by.items() if n_ != name and q in _norm(_fact_text(o))), None)
            drop("인용문이 원문에 글자 그대로 없음" + (f" — 다른 후보({other})의 문장" if other else ""))
            continue
        if not spec["값"] and (len(_norm(val)) < 2 or _norm(val) not in q):
            drop("값(품목 이름)이 인용문 안에 글자 그대로 없음")
            continue
        got = ok.setdefault(name, {}).setdefault(item, [])
        if [val, quote[:300]] not in got:
            got.append([val, quote[:300]])
    return ok, dropped


# 특수관계 매출·매입 금액 — 도구가 주석 표에서 금액을 읽지 못한 후보는 그 주석 원문(related_note)을 사실 요청에 싣고, 모델(사용자 AI)이 금액을 인용문과 함께 넣는다.
# 도구는 인용문이 그 후보의 주석 원문에 글자 그대로 있는지, 금액 숫자가 인용문 안에 있는지, 단위 표기가 원문에 있는지만 대조한다. 금액 × 단위와 합은 코드가 내고,
# 비율(÷ 매출·매출원가)과 기준 판정은 선별(계산 MCP tp_comparable_screen)이 한다. 표를 읽는 낱말·열 규칙은 여기 두지 않는다.
REL_ITEMS = {"특수관계 매출 금액": ("related_party_revenue", "매출"), "특수관계 매입 금액": ("related_party_purchase", "매입")}
REL_UNITS = {"원": 1, "천원": 1_000, "만원": 10_000, "백만원": 1_000_000, "억원": 100_000_000, "십억원": 1_000_000_000}
REL_NOITEM = "항목 없음"
REL_NONE_STATED = "거래 없음 명시"      # 원문이 문장으로 거래가 없다고 적음 — 모델이 인용문과 함께 넣으면 0으로 계산(뜻은 낱말로 판정하지 않고 인용문 대조만)
REL_OTHER = "특수관계 그 밖의 거래"       # 매출·매입 줄이 아닌 손익 거래(외주비·지급수수료·로열티·임차료·이자 등) — 2026-12-26부터 방향(수익·비용·모름)별로 더해 합산에 넣음
REL_DIRS = {"수익": "related_party_other_income", "비용": "related_party_other_expense", "모름": "related_party_other"}   # 방향 → 선별 후보 행의 열
REL_OTHER_COLS = tuple(REL_DIRS.values())
# 손익 거래가 아닌 이름(잔액·자금·자산 거래) — 이름에 손익 표시(이자·수익·비용·이익·손실·수수료·료)가 없으면 받지 않음
_REL_BS = re.compile(r"차입|대여|채권|채무|미수|미지급|선급|선수|보증금|취득|처분|매각|배당금\s*지급|배당|출자|증자|상환|보증|담보|자금|잔액|매도가능|투자")
_REL_PL = re.compile(r"이자|수익|비용|이익|손실|수수료|료|매출|매입|원가|용역|외주|판관비|판매비")
# 잔액 계정 낱말 — 이 낱말을 뺀 나머지에 손익 표시(이자·수익·비용·손실·수수료·손상·환입 등, 매출·매입은 빼고 봄)가 없으면 잔액(매출채권·매입채무·미지급비용·미수수익·선급비용·선수수익·외상매출금·
# 가지급금·예수금·리스부채·계약부채·충당부채·유형자산·건물 등)이라 받지 않음. 나머지에 손익 표시가 있으면(채권이자수익·매출채권처분손실·매출채권손상차손·미수금 연체이자·임차보증금 이자) 손익이라 받음.
# 긴 낱말부터 지워 '미지급비용'이 통째로 빠지게. 다만 미지급·미수·선급·선수가 '금' 없이 이름 어디에든 붙어 있으면(미지급 임차료·임차료(미지급)·미수이자·이자 미수·보험료 선급)
# 그 손익의 잔액이라 받지 않음(미수금 연체이자·선수금이자처럼 '금'이 붙은 것은 위 규칙으로).
_REL_BAL = re.compile(r"미지급비용|미수수익|선급비용|선수수익|미지급금|미수금|선급금|선수금|가지급금|가수금|예수금|선납세금|외상매출금|외상매입금|받을어음|지급어음|대손충당금|"
                      r"정기예금|정기적금|보통예금|예금|적금|예치금|금융상품|지분증권|채무증권|출자금|"
                      r"리스부채|사용권자산|재고자산|유형자산|무형자산|건설중인자산|미청구공사|초과청구공사|충당부채|충당금|부채|자산|"
                      r"토지|건물|기계장치|차량운반구|공기구비품|비품|사채|미지급|미수|선급|선수|채권|채무|잔액|보증금")
_REL_BAL_ANY = re.compile(r"(미지급|미수|선급|선수)(?!금)")
_REL_PL_BAL = re.compile(r"이자|수익|비용|이익|손실|수수료|료|원가|용역|외주|판관비|판매비|손상|환입|차손|차익|대손상각|상각비")
# 매출·매입 거래 — '특수관계 매출·매입 금액'으로 넣어야 함, 그 밖의 거래로 넣으면 두 번 더해짐. 괄호 안 말을 빼고 구분자(- / ~ : · ㆍ , | 및 띄어쓰기)로 나눈 마디 가운데
# 하나라도 매출·매입·판매·구입·구매·제공(+액·등·거래·합계·소계·총계·계)이면 매출·매입으로 봄(상품매출(국내)·매출액 합계·매출 소계·매출[국내]·매출/수출·매출·국내·매출 및 용역·상품 판매·재화의 판매·용역의 제공·원재료 구입).
# 매출원가·매출할인처럼 매출 뒤에 다른 말이 붙은 이름은 받음 — 특수관계 매입과 겹치는지는 근거 인용문으로 사람이 확인.
_REL_SP = re.compile(r".*((매출|매입|판매|구입|구매|제공)(액|등|거래|합계|소계|총계|계)*|(구입|구매)(비|대금|대)|영업수익(액|등|합계|계)*)")   # 영업수익 = 매출(영업외수익은 받음)     # 판매·구입·제공은 마디 끝일 때만(판매수수료·판매장려금은 받음)
_REL_SEP = re.compile(r"[-–—/~:：·ㆍ・‧∙,，|｜\s]+|및|의")


_REL_BAL_TAIL = re.compile(r".*(충당금|잔액|기말|기초)")      # 끝이 충당금·잔액·기말·기초면 잔액(매출채권 손실충당금·이자수익 잔액·수수료 기말잔액) — 대손충당금환입은 끝이 환입이라 받음
_REL_NOTE_MARK = re.compile(r"[①-⑳]|[¹²³⁴⁵⁶⁷⁸⁹⁰]+|\(?\*?\d+\)|\*\d*")     # 각주 표시(매출1)·매입①·매출¹·기타(*1))


def _rel_is_balance(label):
    n = _norm(label)
    if _REL_BAL_ANY.search(n) or _REL_BAL_TAIL.fullmatch(n):
        return True
    return bool(_REL_BAL.search(n)) and not _REL_PL_BAL.search(_REL_BAL.sub("", n))


# 물건값(상품대금·물품대금·원재료 대금·자재대금·제품대금·매출대금·판매대금) — 매입·매출이라 그 밖의 거래로 넣으면 두 번 더해짐. 띄어 써도 이름 전체로 봄
_REL_GOODS_PRICE = re.compile(r".*(상품|물품|원재료|원자재|자재|제품|재료|부품|매입|구입|구매|매출|판매)대금")
# 합계·소계 줄 — 어느 거래인지 몰라 더하지 않음. 이름을 합계 판정용으로 고른 뒤(_rel_total_key) 이름 전체가 합계 꼴일 때만 버림:
# [당기·전기·특수관계자·영업외·기타·수익·비용·거래·손익·전체·총·grand·sub]* + 합계말 + [액·금액·amount·s]?, 합계말끼리 '및'·and로 이어도 합계
# (합계·소계·합계액·당기 합계·전체 합계·합산액·총합·Grand Total·Sub-total·total amount·Totals·'합계:'·'합계 1'·합계 및 소계)
# 합계말 뒤나 앞에 거래 말이 붙으면(합병수수료·총액 기준 수수료·합계 수수료·이자 계) 받음
_REL_TOTAL_HEAD = r"(?:당기|전기|특수관계자|영업외|기타|수익|비용|거래|손익|전체|총|grand|sub)*"
_REL_TOTAL_WORD = r"(?:총합계|합계|소계|총계|계|합|총액|누계|합산|총합|전체|total|sum)(?:액|금액|amount|s)?"
_REL_TOTAL = re.compile(rf"{_REL_TOTAL_HEAD}{_REL_TOTAL_WORD}(?:(?:및|and)?{_REL_TOTAL_HEAD}{_REL_TOTAL_WORD})*")


def _rel_core(label):
    """괄호째 지우고(매출(주1)) 남은 각주 표시(매출1)·매입①·매출¹)를 지운 이름. 괄호만 있는 이름([매출])은 괄호 안 말."""
    raw = str(label or "")
    x = _REL_NOTE_MARK.sub(" ", re.sub(r"[(（\[［{【<〈「『][^)）\]］}】>〉」』]*[)）\]］}】>〉」』]", " ", raw))
    if not _norm(x):
        x = _REL_NOTE_MARK.sub(" ", re.sub(r"[(（\[［{【<〈「『)）\]］}】>〉」』]", " ", raw))
    return x


def _rel_is_sales_purchase(label):
    x = _rel_core(label)
    return bool(_REL_GOODS_PRICE.fullmatch(_norm(x))) or any(_REL_SP.fullmatch(_norm(seg)) for seg in _REL_SEP.split(x) if _norm(seg))


def _rel_total_key(label):
    """합계 판정용 이름: 괄호·각주를 지우고(_rel_core) 소문자로 바꾼 뒤 한글·영문 글자만 남김 — 끝 기호(합계: · 합계 -)·번호(합계 1)·공백·하이픈(Sub-total)이 사라짐."""
    return re.sub(r"[^가-힣a-z]", "", _rel_core(label).lower())


def _rel_is_total(label):
    return bool(_REL_TOTAL.fullmatch(_rel_total_key(label)))


# 합산에 넣었지만 영업 거래 조건과 거리가 있어 사람이 넣을지 정할 것 — 기부금(대가 없는 지출)·이자(자금 거래의 대가)
_REL_CHOICE = re.compile(r"기부|이자")
# 매출(영업수익)인지 그 밖의 수익인지 이름만으로 갈리지 않는 수익 — 회사 매출에 이미 들어 있으면 두 번 더해짐. 그 밖의 수익으로 받되 사람이 볼 선택
_REL_AMBIG = re.compile(r"수출|용역수익|공사수익|서비스수익|임대수익|임대료수익|수수료수익|로열티수익|기술료수익|용역수입|용역료수입|로열티수입|기술료수입|임대료수입|수입수수료|수입임대료|수입로열티|수입용역|수입금액|^수입금?$")
REL_AMBIG_NOTE = ("이름만으로는 회사 매출(영업수익)에 이미 들어 있는지 알 수 없는 수익이라 그 밖의 수익으로 더했음(도구의 선택) — 손익계산서 매출이나 특수관계 매출 금액에 이미 들어 있으면 두 번 더해짐. "
                  "겹친다고 보면 그 사실을 빼고 다시 불러 합산을 다시 냄(뺀 만큼 비중이 내려감)")
REL_CHOICE_NOTE = ("기부금·이자는 손익이라 합산에 넣었음(도구의 선택) — 기부금은 대가 없는 지출, 이자는 자금 거래의 대가라 영업 거래 조건과 거리가 있음. "
                   "빼야 한다고 보면 그 사실을 빼고 다시 불러 합산을 다시 냄(뺀 만큼 비중이 내려감)")
REL_KEY, REL_ASK_KEY = "선별에 넘길 특수관계 값", "특수관계 사실 요청"
# 주석 표에 그 갈래(매출·매입·그 밖의 손익) 줄·칸이 없음('항목 없음') — 0으로 보고 표시(2026-12-26 결정). 특수관계자 거래는 공시 대상이라 표에 없으면 없다고 추론.
REL_ZERO_KEY = "related_zero_basis"
REL_ZERO_NOTE = ("0으로 봄(주석 표에 그 거래 없음 — 기업회계기준서 제1024호 '특수관계자 공시'상 특수관계자 거래는 공시 대상이라 없다고 추론, 사람 확인 가능. "
                 "근거 문단은 원문 미확인)")
# 그 밖의 손익이 '항목 없음'인데 주석에 경과 이자·수익 잔액(미수수익·미수이자·미지급이자·미지급비용)이 금액과 함께 있으면 그 손익이 있다는 뜻 — 0으로 보지 않음
_REL_ACCRUAL = re.compile(r"미수수익|미수이자|미지급이자|미지급비용")
_REL_NUM = re.compile(r"\d[\d,]*(?:\.\d+)?")              # 소수점까지 한 숫자로 — 소수 부분만 따로 맞추지 못하게
_REL_UNIT_WORD = r"(?:[십백천만억조]+(?:\s*원)?|원)"        # 띄어 쓴 '백만 원', '원' 없이 '12억'도 숫자에 붙은 단위
REL_PARTIAL = "일부 버림"


def _rel_unit(u):
    u = re.sub(r"\s", "", u)
    return u if u.endswith("원") else u + "원"
_REL_UNIT_DECL = re.compile(r"단위\s*[:：]?\s*([십백천만억조]*\s*원)")


_NORM_DROP = re.compile(r"[\s\"'“”‘’·.,()\[\]*]")           # _norm이 지우는 글자


def _rel_locate(quote, text):
    """인용문이 주석 원문에 걸리는 첫 자리 — (원문 시작, 끝) 또는 None. 대조는 _norm 뒤 글자로 하되 자리는 원문 글자 위치로 돌려준다(숫자·부호·단위는 원문에서 읽기 위해)."""
    keep = [i for i, ch in enumerate(text) if not _NORM_DROP.match(ch)]
    nq = _norm(quote)
    k = "".join(text[i] for i in keep).find(nq) if nq else -1
    return (keep[k], keep[k + len(nq) - 1] + 1) if k >= 0 else None


def _rel_lines(text, span):
    """그 자리가 걸친 원문 줄 — (줄 시작, 줄 끝, 줄 번호 집합)."""
    ls = text.rfind("\n", 0, span[0]) + 1
    le = text.find("\n", span[1] - 1)
    le = len(text) if le < 0 else le
    first = text.count("\n", 0, ls)
    return ls, le, set(range(first, first + text.count("\n", ls, le) + 1))


def _rel_table_above(text, span, limit=60):
    """인용문이 든 줄 위로 그 표의 머리까지(가장 가까운 '단위' 표기 줄까지, 많아야 60줄) — 칸 제목(외주비·지급수수료 같은 거래 이름)이 제목 줄에만 있는 표에서
    이름을 대조하려고. 표 안의 '[지배회사]' 같은 묶음 줄은 건너뛴다."""
    ls = _rel_lines(text, span)[0]
    lines = text[:ls].split("\n")[:-1] if ls else []
    above = []
    for ln in reversed(lines[-limit:]):
        above.append(ln)
        if "단위" in ln:
            break
    return "\n".join(reversed(above))


_REL_ITEM_NO = re.compile(r"^\s*(?:\(\s*\d{1,2}\s*\)|\d{1,2}\s*[.)](?!\d)|[①-⑳]|[가-하]\s*[.)])\s*")
# 열 이름이 '수익(비용)' 꼴(임대수익(임차)·이자수익(비용)) — 괄호 금액은 괄호 안 말 쪽 방향. 바깥 말과 괄호 안 말이 서로 다른 방향일 때만
_REL_DIR_INC = re.compile(r"수익|이익|수입|임대(?!차)|환입")
_REL_DIR_EXP = re.compile(r"비용|손실|임차|지급|원가")


def _rel_paren_dir(label):
    """이름이 '바깥 말(괄호 안 말)'이고 두 말의 방향이 서로 다르면 괄호 안 말의 방향('수익'|'비용'), 아니면 None."""
    m = re.fullmatch(r"\s*([^()（）]+?)\s*[(（]\s*([^()（）]+?)\s*[)）]\s*", str(label or ""))
    if not m:
        return None
    d = lambda w: "수익" if _REL_DIR_INC.search(w) and not _REL_DIR_EXP.search(w) else "비용" if _REL_DIR_EXP.search(w) and not _REL_DIR_INC.search(w) else None
    out, inn = d(m.group(1)), d(m.group(2))
    return inn if out and inn and out != inn else None


def _rel_paren_col(text, span, label, val):
    """괄호 금액이 정말 그 열 이름의 칸에 있는지 — 위쪽 표 머리 줄에서 열 이름의 칸 번호와, 인용 줄에서 '(금액)' 칸 번호가 같아야 함. 맞으면 '', 아니면 버릴 까닭."""
    ls, le, _ = _rel_lines(text, span)
    cells = lambda ln: [_norm(x) for x in ln.split("|")]
    head = next((ln for ln in reversed(_rel_table_above(text, span).split("\n")) if "|" in ln and _norm(label) in cells(ln)), None)
    digits = re.sub(r"[^\d]", "", val)
    at = [i for i, x in enumerate(text[ls:le].split("|")) if re.fullmatch(r"\s*\(\s*[\d,]+\s*\)\s*", x) and re.sub(r"[^\d]", "", x) == digits]
    if head is None or cells(head).index(_norm(label)) not in at:
        return f"괄호 금액이 표 머리의 '{label[:30]}' 칸에 있는지 확인하지 못함(칸 번호가 다르거나 머리 줄이 없음) — 사람 확인"
    return ""


def _rel_amount(val, unit, text, span, uquote, paren_ok=False):
    """금액 사실 한 줄 대조 — 반환 (금액(원), 버린 까닭). 숫자·부호·단위는 모델이 준 인용문이 아니라 주석 원문의 그 자리에서 읽는다:
    값은 인용문이 걸친 원문 숫자 하나와 통째로 같아야 하고(숫자 중간부터 인용하거나 소수점·괄호를 빼고 인용해도 원문 숫자로 견줌), 괄호·△·−가 붙은 음수와
    여러 단위로 적힌 금액(1억 2,000만원)은 받지 않는다. 원문에서 숫자 바로 뒤에 단위가 붙어 있으면 그 단위만 인정하고, 없으면 단위 인용문의 '단위: ○원' 표기와 통째로 같아야 한다."""
    from decimal import Decimal
    digits = val.replace(",", "").replace(" ", "")
    if not re.fullmatch(r"\d+(?:\.\d+)?", digits):
        return None, f"값은 인용문에 적힌 금액 숫자(쉼표 허용) 또는 '{REL_NOITEM}'·'{REL_NONE_STATED}'"
    ls, le, _ = _rel_lines(text, span)
    hits = [m for m in _REL_NUM.finditer(text, ls, le) if m.start() < span[1] and m.end() > span[0] and m.group(0).replace(",", "") == digits]
    if not hits:
        return None, "금액 숫자가 인용문이 걸친 원문 숫자와 통째로 같지 않음(숫자의 일부만 맞는 것은 받지 않음)"
    paren = paren_ok and all(re.search(r"\(\s*$", text[ls:m.start()]) and re.match(r"\s*\)", text[m.end():le]) for m in hits)   # 괄호로만 감싼 금액 — 열 이름이 정한 반대 방향
    if not paren and any(re.search(r"[(△▲\-−–—]\s*$", text[ls:m.start()]) or re.match(r"\s*\(\s*[\-−–]\s*\)", text[m.end():le]) for m in hits):
        return None, "괄호·△·−로 적힌 음수 금액 — 사람 확인"
    if any(re.search(r"\d\s*[십백천만억조]+\s*$", text[ls:m.start()]) or re.match(r"\s*[십백천만억조]+\s*\d", text[m.end():le]) for m in hits):
        return None, "여러 단위로 나눠 적힌 금액(예: 1억 2,000만원) — 사람 확인"
    if any(re.match(r"\s*[%％]", text[m.end():le]) for m in hits):
        return None, "퍼센트로 적힌 숫자 — 금액이 아님"
    if unit not in REL_UNITS:
        return None, "단위는 " + "|".join(REL_UNITS) + " 가운데 하나"
    d = _REL_UNIT_DECL.search(uquote)
    decl = bool(d and _rel_unit(d.group(1)) == unit and _norm(uquote) in _norm(text))
    for m in hits:
        u = re.match(r"\s*(" + _REL_UNIT_WORD + r")", text[m.end():le])
        if (u and _rel_unit(u.group(1)) != unit) or (not u and not decl):
            return None, ("단위 대조 실패 — 원문에서 숫자 바로 뒤에 단위가 붙어 있으면 그 단위여야 하고, 없으면 단위 인용문이 주석 원문의 '단위: ○원' 표기 그대로이며 "
                          "그 단위가 넣은 단위와 통째로 같아야 함")
    amt = Decimal(digits) * REL_UNITS[unit]
    if amt != amt.to_integral_value():
        return None, "금액 × 단위가 원 단위 정수가 아님"
    return int(amt), ("괄호" if paren else "")


def _rel_note(c):
    n = c.get("related_note")
    if isinstance(n, str):
        n = {"text": n}
    return n if isinstance(n, dict) and str(n.get("text") or "").strip() else None


def _related_facts(facts, cand_by):
    """모델이 읽은 특수관계 금액 대조 — 반환 ({후보: {항목: {'금액': 원|None, '상태': '금액'|'항목 없음', '근거': [...]}}}, 버린 사실 목록). 저장하지 않고 이번에 넣은 것만 쓴다."""
    rows = facts.get("사실") if isinstance(facts, dict) else facts
    got, dropped, partial = {}, [], set()                       # partial: 넣은 사실 가운데 버려진 것이 있는 (후보, 항목) — 남은 줄만 더해 합계처럼 내지 않음
    for r in rows if isinstance(rows, list) else []:
        if not isinstance(r, dict) or r.get("항목") not in (*REL_ITEMS, REL_OTHER):
            continue
        name, item = str(r.get("후보")), r["항목"]
        val, unit = str(r.get("값") or "").strip(), str(r.get("단위") or "").strip().replace(" ", "")
        quote, uquote = str(r.get("인용문") or "").strip(), str(r.get("단위 인용문") or "").strip()

        def drop(why):
            dropped.append({"후보": name[:60], "항목": item, "값": val[:40], "인용문": quote[:160], "버린 까닭": why})
            if not any(w in why for w in ("이미 읽은", "손익 거래가 아니어서", "두 번 더해짐")):     # 잔액·자금 거래, 매출·매입을 잘못 넣은 줄은 애초에 그 밖의 거래가 아님 — 남은 합계는 그대로 씀
                partial.add((name, item))

        note = _rel_note(cand_by[name]) if name in cand_by else None
        if name not in cand_by:
            drop("입력에 없는 후보")
        elif not note:
            drop("이 후보는 특수관계 주석 원문(related_note)을 받지 않음 — 대조할 원문이 없음")
        elif item in REL_ITEMS and isinstance(note.get("need"), list) and note["need"] and REL_ITEMS[item][1] not in note["need"]:
            drop("도구가 이미 읽은 항목 — 모델 값으로 바꾸지 않음")
        elif len(_norm(quote)) < FACT_QUOTE_MIN:
            drop(f"인용문이 없거나 너무 짧음(글자 {FACT_QUOTE_MIN}개 미만) — 대조할 수 없음")
        elif (span := _rel_locate(quote, str(note["text"]))) is None:
            drop("인용문이 그 후보의 특수관계 주석 원문에 글자 그대로 없음")
        elif val in (REL_NOITEM, REL_NONE_STATED):
            text = str(note["text"])
            ls, le, _ = _rel_lines(text, span)
            line = _REL_ITEM_NO.sub("", text[ls:le], count=1)         # 줄 앞 항목 번호('(2)'·'2.'·'②'·'가.')는 금액이 아님
            if val == REL_NOITEM and item in REL_ITEMS and re.search(REL_ITEMS[item][1], text[ls:le]):   # 인용한 표 줄에 그 갈래 칸(매출·매입)이 있으면 '항목 없음'이 아님
                drop(f"'항목 없음'인데 인용한 표 줄에 '{REL_ITEMS[item][1]}' 칸이 있음 — 그 칸의 금액을 넣거나 사람 확인")
                continue
            if val == REL_NONE_STATED and ("|" in line or re.search(r"\d|[십백천만억조]\s*원|[일이삼사오육칠팔구십백천]\s*[억만]", line + _REL_ITEM_NO.sub("", quote, count=1))):   # 인용한 부분이 아니라 그 인용문이 든 원문 줄 전체
                drop("'거래 없음 명시'는 인용문이 든 원문 줄 전체에 숫자(아라비아 숫자, 억·만·천원이나 일억 같은 금액 표기)가 하나도 없을 때만 받음 — 표의 줄이나 숫자가 섞인 줄은 사람 판단")
                continue
            e = {"값": val, "인용문": quote[:300]}
            if e not in got.setdefault(name, {}).setdefault(item, []):
                got[name][item].append(e)
        else:
            text = str(note["text"])
            label = str(r.get("이름") or "").strip()
            pdir = _rel_paren_dir(label) if item == REL_OTHER else None
            amt, why = _rel_amount(val, unit, text, span, uquote, paren_ok=bool(pdir))
            if why == "괄호":
                why = ("" if str(r.get("방향") or "").strip() == pdir else f"열 이름 '{label[:30]}'에서 괄호 금액은 {pdir} 쪽인데 방향이 다름 — 사람 확인")
                why = why or _rel_paren_col(text, span, label, val)
            if why:
                drop(why)
            elif item == REL_OTHER and (len(_norm(label)) < 2 or _norm(label) not in _norm(quote + "\n" + _rel_table_above(text, span))):
                drop("그 밖의 거래는 '이름'(인용문이나 그 표의 위쪽 줄(제목 줄)에 적힌 거래 이름 그대로)이 있어야 함")
            elif item == REL_OTHER and _rel_is_total(label):
                drop("그 밖의 거래 이름이 합계·소계 줄 — 어느 거래인지 몰라 더하지 않음(거래 이름별 줄로 넣음, 사람 확인)")
            elif item == REL_OTHER and _rel_is_balance(label):
                drop("잔액·자금·자산 거래(채권·채무·미수·미지급·선급·선수·보증금 같은 잔액)는 손익 거래가 아니어서 합산에 넣지 않음")
            elif item == REL_OTHER and _rel_is_sales_purchase(label):
                drop("매출·매입은 '특수관계 매출 금액'·'특수관계 매입 금액'으로 넣음 — 그 밖의 거래로 넣으면 두 번 더해짐")
            elif item == REL_OTHER and _REL_BS.search(label) and not _REL_PL.search(_REL_BS.sub("", label)):
                drop("잔액·자금·자산 거래(차입·대여·채권·채무·보증금·자산 취득·처분·배당 지급·출자 등)는 손익 거래가 아니어서 합산에 넣지 않음")
            elif item == REL_OTHER and str(r.get("방향") or "모름").strip() not in REL_DIRS:
                drop("그 밖의 거래의 '방향'은 " + "|".join(REL_DIRS) + " 가운데 하나(원문에 수익인지 비용인지 없으면 '모름')")
            else:
                e = {**({"이름": label[:40], "방향": str(r.get("방향") or "모름").strip()} if item == REL_OTHER else {}), "값": val, "단위": unit, "금액(원)": amt, "인용문": quote[:300], **({"단위 인용문": uquote[:80]} if uquote else {}),
                     "_줄": _rel_lines(text, span)[2]}
                got.setdefault(name, {}).setdefault(item, []).append(e)
    for name, items in got.items():                              # 같은 원문 줄에서 온 금액: 같은 금액이면 한 번만, 금액이 엇갈리면 그 줄에서 온 것을 모두 버림
        for item, lst in items.items():
            amts = [e for e in lst if "_줄" in e]
            same = lambda x, y: x["_줄"] & y["_줄"] and x.get("이름") == y.get("이름")
            bad = [e for e in amts if any(o is not e and same(e, o) and o["금액(원)"] != e["금액(원)"] for o in amts)]
            kept = []
            for e in amts:
                if any(e is x for x in bad):
                    dropped.append({"후보": name[:60], "항목": item, "값": e["값"], "인용문": e["인용문"][:160], "버린 까닭": "같은 원문 줄에서 서로 다른 금액이 같은 항목으로 들어옴 — 어느 쪽도 쓰지 않음(사람 확인)"})
                    partial.add((name, item))
                elif not any(same(e, o) for o in kept):
                    kept.append(e)
            items[item] = [e for e in lst if "_줄" not in e] + [{k: v for k, v in e.items() if k != "_줄"} for e in kept]
    out = {}
    for name, items in got.items():
        for item, lst in items.items():
            if not lst:
                continue
            kinds = {e["값"] if e["값"] in (REL_NOITEM, REL_NONE_STATED) else "금액" for e in lst}
            if len(kinds) > 1:                                # 같은 항목에 금액·'항목 없음'·'거래 없음 명시'가 섞임 — 어느 쪽도 쓰지 않음
                for e in lst:
                    dropped.append({"후보": name[:60], "항목": item, "값": e["값"], "인용문": e["인용문"][:160], "버린 까닭": "같은 항목에 서로 다른 종류의 값(금액·항목 없음·거래 없음 명시)이 함께 들어옴 — 어느 쪽도 쓰지 않음"})
                continue
            kind = kinds.pop()
            if (name, item) in partial:                       # 일부가 버려짐 — 금액도 0도 내지 않고 다시 묻는다
                out.setdefault(name, {})[item] = {"금액": None, "상태": REL_PARTIAL, "근거": lst}
                continue
            amt = (lambda d: sum(e["금액(원)"] for e in lst if e.get("방향", "모름") == d)) if item == REL_OTHER else None
            out.setdefault(name, {})[item] = ({"금액": None, "상태": REL_NOITEM, "근거": lst} if kind == REL_NOITEM else {"금액": 0, "상태": REL_NONE_STATED, "근거": lst} if kind == REL_NONE_STATED
                                              else {"금액": {d: amt(d) for d in REL_DIRS if any(e.get("방향") == d for e in lst)}, "상태": "금액", "근거": lst} if item == REL_OTHER
                                              else {"금액": sum(e["금액(원)"] for e in lst), "상태": "금액", "근거": lst})
    return out, dropped


REL_TOTAL_PARTS = (("특수관계 매출", "매출 쪽"), ("특수관계 매입", "비용 쪽"), ("그 밖의 수익·비용", None))


def _rel_amounts(c):
    """계산 MCP 프로필의 related_amounts(도구가 읽은 매출액·특수관계 매출·매입 금액, 원) — 없으면 {}."""
    a = c.get("related_amounts")
    return {k: v for k, v in a.items() if isinstance(v, (int, float)) and not isinstance(v, bool)} if isinstance(a, dict) else {}


def _rel_total(c, rf):
    """특수관계 수익·비용 합산 ÷ 매출(2026-12-26 결정) — 반환 {합산, 매출 쪽, 비용 쪽, 방향 모름, 빠진 갈래, 금액(원)} 또는 None(아무것도 모름).
    금액은 모델이 읽어 대조를 통과한 값이 앞서고, 없으면 계산 MCP가 읽은 금액(related_amounts). 매출액을 모르면 매출 쪽 비율(related_sales, ÷ 매출)만 아는 것으로 본다
    (매입 비율은 ÷ 매출원가라 매출로 나눈 합산에 더하지 않음). 비중은 선별(S9c)과 같은 정의 — 결과를 미리 보여 줄 뿐 판정은 선별이 함."""
    rf, tool = rf or {}, _rel_amounts(c)
    rev = tool.get("매출액")
    amt, miss = {}, []
    for item, (col, word) in REL_ITEMS.items():
        e = rf.get(item)
        tv = tool.get("특수관계 " + word)
        v = (e["금액"] if e and e["상태"] in ("금액", REL_NONE_STATED) else (0 if not tv else None) if e and e["상태"] == REL_NOITEM
             else (tv if not e or e["상태"] != REL_PARTIAL else None))   # '항목 없음'은 약한 근거 — 도구가 읽은 금액이 있으면 0으로 덮지 않음(충돌, 모름)
        amt[word] = v
        if v is None:
            miss.append("특수관계 " + word)
    o = rf.get(REL_OTHER)
    zero_o = bool(o) and o["상태"] == REL_NOITEM and not _rel_accrual(c)
    other = (o["금액"] if o["상태"] == "금액" else {d: 0 for d in ("수익", "비용")}) if o and (o["상태"] in ("금액", REL_NONE_STATED) or zero_o) else None
    if other is None:
        miss.append("그 밖의 수익·비용")
    if not rev or rev <= 0:                                   # 매출액을 모르면 금액을 비율로 못 바꿈 — 매출 쪽 비율(÷ 매출)만
        rs = _num(c.get("related_sales"))
        if rs is None:
            return None
        return {"합산": rs, "매출 쪽": rs, "비용 쪽": None, "방향 모름": None, "매출액": None,
                "빠진 갈래": ["특수관계 매입", "그 밖의 수익·비용"], "안내": "매출액(related_amounts)을 몰라 매출 쪽 비율만 봄 — 매입 비율은 ÷ 매출원가라 더하지 않음"}
    o_ = other or {}
    # 특수관계 매출(매입)을 모르면 그 밖의 수익(비용)이 0일 때 '매출 쪽 0.0%'처럼 보이지 않게 모름(None)으로 둠 — 0보다 크면 아는 것만 더한 값
    sales = None if amt["매출"] is None and not o_.get("수익") else (amt["매출"] or 0) + (o_.get("수익") or 0)
    cost = None if amt["매입"] is None and not o_.get("비용") else (amt["매입"] or 0) + (o_.get("비용") or 0)
    unk = o_.get("모름")
    known = [x for x in (sales, cost, unk) if x is not None]
    return {"합산": sum(known) / rev if known else None, "매출 쪽": None if sales is None else sales / rev, "비용 쪽": None if cost is None else cost / rev,
            "방향 모름": None if unk is None else unk / rev, "빠진 갈래": miss, "매출액": rev,
            "금액(원)": {"특수관계 매출": amt["매출"], "특수관계 매입": amt["매입"], **({f"그 밖의 {d}": v for d, v in o_.items()} if other is not None else {})}}


def _rel_accrual(c):
    """주석 원문에 금액과 함께 적힌 경과 이자·수익 잔액 줄(미수수익 63,423 같은) — 있으면 그 밖의 손익이 있다는 뜻이라 '항목 없음'을 0으로 보지 않음."""
    note = _rel_note(c) or {}
    return next((ln.strip()[:120] for ln in str(note.get("text") or "").split("\n") if _REL_ACCRUAL.search(ln) and re.search(r"\d[\d,]{2,}", _REL_ACCRUAL.split(ln, 1)[1])), "")


def _related_out(c, rf):
    """후보 한 곳의 '선별에 넘길 특수관계 값' — 대조를 통과한 금액(원)과 원문이 거래 없음을 명시한 0은 선별 후보 행의 그 열에. '항목 없음'(주석 표에 그 갈래가 없음)은
    0으로 보고 related_zero_basis에 까닭을 적음(2026-12-26) — 다만 그 밖의 손익은 주석에 경과 이자·수익 잔액이 있으면 0으로 보지 않고 data_gaps에.
    매출·매입 줄이 아닌 손익 거래(외주비·지급수수료 등)는 방향(수익·비용·모름)별로 더해 related_party_other_income·_expense·related_party_other 열에 — 선별이 합산(S9c)에 넣는다."""
    if not rf:
        return None
    out, gaps, ev, zero = {}, {}, [], {}
    for item, e in rf.items():
        if item == REL_OTHER:
            word = "그 밖의 수익·비용"
            if e["상태"] == REL_PARTIAL:
                gaps["related_party_other"] = f"모델이 읽은 특수관계 {word} 사실 가운데 대조에서 버려진 것이 있어 합계를 내지 않음 — 사람 확인(버린 까닭은 '버린 특수관계 사실')"
                ev.append({"항목": item, "상태": "넣은 사실 일부가 버려짐 — 합계를 내지 않음", "대조를 통과한 것": e["근거"]})
            elif e["상태"] == REL_NOITEM and (acc := _rel_accrual(c)):
                gaps["related_party_other"] = f"모델이 읽음 — 특수관계 주석 표에 {word} {REL_NOITEM}인데 주석에 경과 이자·수익 잔액({acc[:60]})이 있어 그 손익이 있음 — 0으로 보지 않음, 금액은 회사 확인"
                ev.append({"항목": item, "상태": REL_NOITEM + " — 0으로 보지 않음(경과 이자·수익 잔액 있음)", "잔액 줄": acc, "근거": e["근거"]})
            elif e["상태"] == REL_NOITEM:
                out.update({"related_party_other_income": 0, "related_party_other_expense": 0})
                zero["related_party_other"] = REL_ZERO_NOTE
                ev.append({"항목": item, "금액(원)": 0, "상태": REL_ZERO_NOTE, "근거": e["근거"]})
            elif e["상태"] == REL_NONE_STATED:
                out.update({"related_party_other_income": 0, "related_party_other_expense": 0})
                ev.append({"항목": item, "금액(원)": 0, "상태": "원문이 거래 없음을 명시 — 0으로 계산", "근거": e["근거"]})
            else:
                for d, v in e["금액"].items():
                    out[REL_DIRS[d]] = v
                groups = []
                for kind, hit, note in (("기부금·이자", lambda x: _REL_CHOICE.search(x.get("이름") or ""), REL_CHOICE_NOTE),
                                        ("매출과 겹칠 수 있는 수익", lambda x: x.get("방향") in ("수익", "모름") and not _REL_CHOICE.search(x.get("이름") or "")
                                         and _REL_AMBIG.search(_norm(_rel_core(x.get("이름") or ""))), REL_AMBIG_NOTE)):
                    pick = [x for x in e["근거"] if hit(x)]
                    if pick:
                        groups.append({"종류": kind, "거래": [{"이름": x["이름"], "방향": x["방향"], "금액(원)": x["금액(원)"]} for x in pick],
                                       "금액(원)": sum(x["금액(원)"] for x in pick), "안내": note})
                ev.append({"항목": item, "방향별 금액(원)": e["금액"], "근거": e["근거"], **({"사람이 볼 선택": groups} if groups else {})})
            continue
        col, word = REL_ITEMS[item]
        if e["상태"] == REL_PARTIAL:
            gaps[col] = f"모델이 읽은 특수관계 {word} 사실 가운데 대조에서 버려진 것이 있어 합계를 내지 않음 — 사람 확인(버린 까닭은 '버린 특수관계 사실')"
            ev.append({"항목": item, "상태": "넣은 사실 일부가 버려짐 — 합계를 내지 않음", "대조를 통과한 것": e["근거"]})
        elif e["상태"] == REL_NOITEM and (tv := _rel_amounts(c).get("특수관계 " + word)):
            gaps[col] = f"모델은 특수관계 주석 표에 {word} {REL_NOITEM}으로 읽었는데 도구는 {word} {tv:,}원을 읽음 — 어느 쪽도 쓰지 않음, 사람 확인"
            ev.append({"항목": item, "상태": f"{REL_NOITEM} — 도구가 읽은 금액과 엇갈려 0으로 보지 않음", "도구 금액(원)": tv, "근거": e["근거"]})
        elif e["상태"] == REL_NOITEM:
            out[col] = 0
            zero[col] = REL_ZERO_NOTE
            ev.append({"항목": item, "금액(원)": 0, "상태": REL_ZERO_NOTE, "근거": e["근거"]})
        else:
            out[col] = e["금액"]
            ev.append({"항목": item, "금액(원)": e["금액"], **({"상태": "원문이 거래 없음을 명시 — 0으로 계산"} if e["상태"] == REL_NONE_STATED else {}), "근거": e["근거"]})
    t = _rel_total(c, rf)
    view = {}
    if t and t.get("매출액"):
        view = {"특수관계 거래 비중(미리 보기)": {**{k: (None if t[k] is None else round(t[k], 4)) for k in ("매출 쪽", "비용 쪽", "방향 모름", "합산")},
                                         "매출액(원)": t["매출액"], "빠진 갈래": t["빠진 갈래"], "기준": _rel.TOTAL,
                                         "안내": "÷ 매출. 매출 쪽 = 특수관계 매출 + 그 밖의 수익, 비용 쪽 = 특수관계 매입 + 그 밖의 비용(외주비·수수료·로열티 등). 판정은 선별(S9c)이 함 — 빠진 갈래가 있으면 아는 것만 더한 값",
                                         **({"사람이 볼 선택(원)": {g["종류"]: g["금액(원)"] for x in ev for g in x.get("사람이 볼 선택", [])}} if any("사람이 볼 선택" in x for x in ev) else {})}}
    if zero and view:
        view["특수관계 거래 비중(미리 보기)"]["0으로 본 갈래"] = sorted(zero)
    return {**out, **({"data_gaps": gaps} if gaps else {}), **({REL_ZERO_KEY: zero} if zero else {}), **({"근거": ev} if ev else {}), **view,
            "안내": "금액은 모델이 읽은 값 × 단위를 도구가 더한 것(인용문·금액 숫자·단위 표기를 주석 원문과 대조). 선별 후보 행 가운데 그 주석의 사업연도(최근 사업연도) 행의 같은 이름 열에만 넣으면 "
                  "합산 비율(÷ 매출)과 기준 판정은 선별(S9c)이 함. related_zero_basis(0으로 본 갈래와 까닭)도 같은 행에 넣으면 선별 결과에 표시됨. 여러 줄을 넣었으면 합계와 거래 상대별 금액이 겹치지 않았는지 근거의 인용문으로 사람이 확인. "
                  "그 밖의 거래는 방향(수익·비용·모름)별로 더함 — 방향을 모르는 거래는 합산에만 들어감"}


REL_OTHER_WORD = "그 밖의 수익·비용"


def _related_ask(candidates, relf):
    """특수관계 금액을 도구가 못 읽은 후보의 주석 원문 — 아직 사실을 받지 않은 항목만. 그 밖의 수익·비용(외주비·수수료 등)은 도구가 읽지 않으므로 늘 묻는다(2026-12-26)."""
    per = {}
    for c in candidates:
        note = _rel_note(c)
        if not note:
            continue
        need = [w for w in note["need"] if w in ("매출", "매입", REL_OTHER_WORD)] if isinstance(note.get("need"), list) and note["need"] else ["매출", "매입", REL_OTHER_WORD]
        got = relf.get(c["name"]) or {}
        want = [it for it, (_col, w) in REL_ITEMS.items() if w in need and (got.get(it) or {}).get("상태") in (None, REL_PARTIAL)]
        if (got.get(REL_OTHER) or {}).get("상태") in (None, REL_PARTIAL):
            want.append(REL_OTHER)
        if want:
            per[c["name"]] = {"뽑을 항목": want, "주석 원문": str(note["text"]), "잘림": bool(note.get("truncated")),
                              **({"안내": f"원문 전체 {note['chars']}자 가운데 앞부분만 실음 — 잘린 뒤에 표가 있으면 공시 원문에서 확인"} if note.get("truncated") and note.get("chars") else {})}
    if not per:
        return None
    return {"후보별": per,
            "형식": {"사실": [{"후보": "후보 name 그대로", "항목": "|".join((*REL_ITEMS, REL_OTHER)), "값": f"인용문에 적힌 금액 숫자 그대로(쉼표 허용) 또는 '{REL_NOITEM}' 또는 '{REL_NONE_STATED}'", "단위": "|".join(REL_UNITS),
                             "인용문": "그 금액이 적힌 표의 줄(주석 원문에서 글자 그대로)", "단위 인용문": "단위가 적힌 곳(예: '(단위: 천원)') — 금액일 때",
                             "이름": f"'{REL_OTHER}'일 때만 — 인용문에 적힌 거래 이름 그대로(예: 외주비)", "방향": f"'{REL_OTHER}'일 때만 — " + "|".join(REL_DIRS) + "(표의 칸·제목이 수익(받은 것)인지 비용(낸 것)인지 적혀 있지 않으면 '모름')"}]},
            "안내": ("주석 원문의 표는 줄마다 칸을 ' | '로 이은 글. 당기(이번 사업연도)의 특수관계자에 대한 매출 합계·매입 합계를 읽어 facts로 넣어 다시 부른다. 합계 줄이 있으면 그 한 줄만, 없으면 거래 상대별로 한 줄씩 넣으면 도구가 더한다(합계와 낱줄을 함께 넣지 않음). "
                   f"표에 매출(또는 매입) 줄·칸이 아예 없으면 값에 '{REL_NOITEM}'과 그 표의 제목 줄을 인용문으로 넣는다(인용한 줄에 그 칸 이름이 있으면 받지 않음, 도구가 읽은 금액이 있으면 0으로 덮지 않음) — 도구는 0으로 보고 '0으로 봄'(특수관계자 거래는 공시 대상이라 표에 없으면 없다고 추론)으로 표시한다. 원문이 문장으로 특수관계자와의 거래가 없다고 적었으면 값에 '{REL_NONE_STATED}'와 그 문장을 인용문으로 넣는다(그 문장이 적힌 원문 줄 전체에 숫자나 억·만·천원 같은 금액 표기가 하나도 없을 때만 받음 — 줄 앞 항목 번호 '(2)'·'2.'는 괜찮고, 날짜·금액이 섞여 있으면 받지 않고 사람 판단으로 남김) — 도구는 0으로 계산하고 근거에 그 인용문을 남긴다(표에 줄이 없을 뿐인 경우와 구분). "
                   f"매출·매입이 아닌 손익 거래(외주비·지급수수료·판매수수료·로열티·경영지원비·임차료·이자수익·이자비용·기타수익·기타비용 등)는 모두 항목 '{REL_OTHER}'로 이름·금액·방향을 한 줄씩 넣는다 — 도구가 방향(수익·비용·모름)별로 더하고 선별이 매출·매입과 함께 합산(÷ 매출)한다. "
                   f"그런 거래가 표에 하나도 없으면 '{REL_OTHER}'에 값 '{REL_NOITEM}'과 표의 제목 줄을 넣는다(0으로 보고 표시 — 주석에 미수수익·미지급이자 같은 경과 이자·수익 잔액이 있으면 0으로 보지 않음). 열 이름이 '임대수익(임차)'처럼 바깥 말과 괄호 안 말의 방향이 다르면 괄호로 적힌 금액은 괄호 안 말 쪽 방향으로 넣는다. 전기 금액·채권·채무 잔액·자금 대여·차입·자산 취득·처분·배당 지급·출자 같은 잔액·자금·자산 거래는 넣지 않는다(손익 거래가 아님). "
                   "도구는 인용문과 금액 숫자·단위 표기가 주석 원문에 글자 그대로 있는지만 대조하고, 그 줄이 매출·매입·그 밖의 거래가 맞는지와 단위 표기가 그 표의 것인지는 근거의 인용문으로 사람이 확인한다. 추정해서 채우지 않는다")}


def _mf_key(name, text):
    import hashlib
    return "mf:" + hashlib.sha256(json.dumps(["mf", FACTS_VERSION, name, text], ensure_ascii=False).encode("utf-8")).hexdigest()


def _mf_effective(subs):
    """받은 회차들 → {항목: {값: [...], 쌍: [[값, 인용문]]}} 또는 {항목: {갈림: [{값, 인용문}]}}. 한 값만 되는 항목에 값이 둘이거나 회차마다 값이 다르면 갈림(품목 이름은 모음)."""
    out = {}
    for item, spec in FACT_ITEMS.items():
        have = [s_[item] for s_ in subs if isinstance(s_, dict) and s_.get(item)]
        if not have:
            continue
        sets = [sorted({v for v, _ in h}) for h in have]
        pairs = [list(x) for x in dict.fromkeys((v, q) for h in have for v, q in h)]
        if spec.get("모음"):
            out[item] = {"값": sorted({v for v, _ in pairs}), "쌍": pairs}
        elif any(x != sets[0] for x in sets) or (not spec.get("여럿") and len(sets[0]) > 1):
            out[item] = {"갈림": [{"값": v, "인용문": q} for v, q in pairs]}
        else:
            out[item] = {"값": sets[0], "쌍": [list(x) for x in have[-1]]}
    return out


def _model_facts(facts, tested, cand_by):
    """이번에 받은 사실(대조 통과분)을 저장분에 보태고, 후보별로 쓸 사실을 돌려준다 — 반환 ({후보: {항목: …}}, 버린 사실, 저장분만 쓴 후보, 이번에 받은 항목 수)."""
    ok, dropped = _verify_facts(facts, tested, cand_by) if facts is not None else ({}, [])
    store = _facts_load() if _facts_on() else None
    replace = isinstance(facts, dict) and _truthy(facts.get("저장분 바꿈"))
    eff, new, reused = {}, {}, []
    for name in (FACT_TESTED, *cand_by):
        key = _mf_key(name, _tested_text(tested) if name == FACT_TESTED else _fact_text(cand_by[name]))
        subs = [x for x in (store.get(key) or [] if store is not None else []) if isinstance(x, dict)]
        sub = {k: sorted(v) for k, v in ok.get(name, {}).items()}
        if sub and replace:                               # 사람이 인용문을 보고 다시 정한 사실 — 그 후보의 저장분을 이번 것으로 바꿈(갈림을 푸는 길)
            kept = [y for y in ({k: v for k, v in x.items() if k not in sub} for x in subs) if y]     # 이번에 넣은 항목만 바꿈 — 그 후보의 다른 항목 저장분은 그대로
            merged = kept[:-1] + [{**kept[-1], **sub}] if kept else [sub]     # 새 회차를 붙이지 않고 마지막 회차에 합침 — 다른 항목의 오래된 회차를 밀어내지 않음
            if merged != subs:
                subs = merged[-FACT_KEEP:]
                new[key] = subs
        elif sub and sub not in subs:
            subs = (subs + [sub])[-FACT_KEEP:]
            new[key] = subs
        elif subs and not sub:
            reused.append(name)
        if subs:
            eff[name] = _mf_effective(subs)
    if store is not None and new:
        _facts_save(new)
    return eff, dropped, reused, sum(len(v) for v in ok.values())


def _fact_sentences(text, item, limit=8):
    """그 항목과 관련된 문장 덩어리 — 모델에 넘길 것. 찾는 말은 문장을 고르는 데만 쓰고 판정에는 쓰지 않는다. 걸리는 문장이 없으면 앞 문장 몇 개."""
    sents = [x.strip() for x in _SENT_END.split(str(text or "")) if x.strip()]
    pat = re.compile(FACT_ITEMS[item]["찾는 말"], re.I)
    hit = [x for x in sents if pat.search(x)]
    return [x[:300] for x in (hit or sents)[:limit]]


def _fact_parts(c):
    """후보 원문을 설명·매출 구성 줄·판매경로 원문·매출 구성 품목 이름으로 나눠 이은 글(문장을 고를 때 서로 붙지 않게)."""
    return "\n".join([str(c.get("description") or ""), *map(str, c.get("sales_lines") or []), _channel_text(c), *(lab for lab, _a in _rows(c))])


def _fact_request(tested, candidates, fact, mfx):
    """도구가 못 정한 핵심 신호를 풀 사실 요청 — 후보마다 뽑을 항목과 관련 문장. 이미 받은(갈리지 않은) 사실은 다시 묻지 않는다."""
    per, tw = {}, []
    have = lambda who, it: "값" in (mfx.get(who, {}).get(it) or {})
    r1_by_words = bool(_pack_for(tested)) or isinstance(tested.get("product_words"), dict)   # 품목을 업종 팩·product_words 낱말로 정하는 입력이면 품목 이름을 묻지 않음(그 길은 모델 사실을 쓰지 않음)
    for c in candidates:
        rows = fact[c["name"]][0]
        want = []
        for it, spec in FACT_ITEMS.items():
            row = rows.get(spec["신호"]) or {}
            if row.get("판정") != "불명":
                continue
            if it in ("광고·마케팅 수행", "연구개발·자체 브랜드"):                 # 서술이 없는 쪽에 묻는다 — 양쪽 다 없으면 한 번에 둘 다
                side = row.get("사실") or {}
                if side.get("분석대상 쪽 서술") == "없음" and not have(FACT_TESTED, it) and it not in tw:
                    tw.append(it)
                if side.get("후보 쪽 서술") != "없음":
                    continue
            if it == "거래단계" and not have(FACT_TESTED, it) and it not in tw:   # 거래단계는 양쪽에 있어야 비교 — 후보 쪽을 이미 받았어도 분석대상 쪽이 없으면 물음
                tw.append(it)
            if have(c["name"], it) or (it == "주된 품목" and r1_by_words):
                continue
            if it == "직접 제조" and (row.get("사실") or {}).get("후보 제조") in ("직접 제조", "안 함"):   # 낱말 규칙·공시 숫자가 이미 정한 것은 다시 묻지 않음
                continue
            want.append(it)
        if want:
            per[c["name"]] = {it: _fact_sentences(_fact_parts(c), it) for it in want}
    if tw:
        per = {FACT_TESTED: {it: _fact_sentences(_tested_text(tested), it) for it in tw}, **per}
    if not per:
        return None
    return {"항목": {it: {"묻는 것": spec["묻는 것"], "값": "|".join(spec["값"]) if spec["값"] else "인용문 안의 품목 이름"} for it, spec in FACT_ITEMS.items()},
            "후보별 뽑을 항목과 관련 문장": per,
            "형식": {"사실": [{"후보": "후보 name 그대로(분석대상 입력에서 뽑으면 '분석대상')", "항목": "거래단계 등", "값": "항목의 값 가운데 하나", "인용문": "그 후보 원문에서 글자 그대로 옮긴 한 문장(또는 문장의 일부)"}]},
            "안내": ("문장을 읽어 사실만 뽑아 facts로 넣어 이 도구를 다시 부른다 — 같음·다름은 도구 규칙이 정한다. 원문에 적혀 있지 않으면 그 항목은 내지 않는다(추정 금지). "
                   f"인용문은 원문에 글자 그대로 있어야 하고(띄어쓰기·문장부호 차이만 허용, 글자 {FACT_QUOTE_MIN}개 이상) 없으면 도구가 그 사실을 버린다. 받은 사실은 저장해 같은 입력에 다시 쓰고, 받을 때마다 값이 다르면 '사실 갈림'으로 두고 쓰지 않는다. "
                   "관련 문장은 도구가 낱말로 고른 것이라 빠진 문장이 있을 수 있음 — 후보 원문 전체에서 인용해도 됨")}


def _truthy(x):
    return x is True or str(x).strip().lower() in ("true", "1", "yes", "y")


def _src_note(e):
    if not isinstance(e, dict) or not e:
        return "입력값(출처를 넘기지 않음)"
    ev = e.get("evidence") if isinstance(e.get("evidence"), dict) else e
    bits = [f"공시 접수번호 {ev['rcept_no']}"] if ev.get("rcept_no") else []
    bits += [str(ev[k])[:60] for k in ("account", "sentence") if ev.get(k)]
    if e.get("note"):
        bits.append(str(e["note"])[:80])
    return " · ".join(bits) or "입력값(출처를 넘기지 않음)"


def _rule_row(v, why, quote, rule, *, open_=False, facts=None, who="도구(사실 규칙)"):
    return {"판정": v, "이유": why, "근거 문장": quote[:400], "원문 확인": "원문 낱말·공시 숫자로 도구가 판정" if v != "불명" else "도구 규칙으로 정하지 못함",
            "확신도": "보통" if v != "불명" else "낮음", "판정 주체": who, "규칙": rule, **({"사실": facts} if facts else {}), **({"미결": True} if open_ else {})}


def _fact_rules(tested, c, role, numeric, mf=None, tmf=None):
    """핵심 신호와 R12를 사실 규칙으로 — 반환 (신호별 행, 사실 표, 사실 엇갈림). 행의 '미결'은 규칙이 정하지 못했다는 표시(사용자 쪽 판정이 있으면 그것을 씀)."""
    rows, facts, clash = {}, [], []
    sigs = [k for k in FACT_SIGNALS if k in _signals_for(role) and k not in numeric]
    t = _cand_text(c)
    S = c.get("sources") if isinstance(c.get("sources"), dict) else {}
    tt = " ".join(str(tested.get(k) or "") for k in TESTED_TEXT_KEYS)
    limited = _truthy(tested.get("limited_risk"))

    def fact(item, val, src, who):
        facts.append({"항목": item, "값": val, "출처": str(src)[:200], "뽑은 주체": who})

    mf, tmf = mf or {}, tmf or {}
    used = set()                                         # 모델이 읽은 사실을 규칙에 넣은 신호

    def got(src, item):                                  # 모델이 읽은 사실 — (값 목록, 쌍) / 없거나 갈렸으면 (None, [])
        e = src.get(item) or {}
        return (e["값"], e["쌍"]) if "값" in e else (None, [])

    def differ(item, word_val, word_src, model_val, pairs):
        clash.append({"항목": item, "값들": [{"값": word_val, "출처": "도구 낱말 규칙: " + str(word_src)[:140]}, {"값": model_val, "출처": "모델 인용문: " + " / ".join(q for _, q in pairs)[:140]}],
                      "처리": "낱말 규칙과 모델이 읽은 사실이 다름 — 어느 쪽도 쓰지 않고 불명으로 둠. 두 문장을 보고 사람이 확인"})

    def tdiffer(item, word_val, model_val, pairs):       # 분석대상 쪽 — 입력(limited_risk·서술)을 따르고 모델 사실은 쓰지 않되 엇갈림을 알림
        clash.append({"대상": FACT_TESTED, "항목": item, "값들": [{"값": word_val, "출처": "분석대상 입력"}, {"값": model_val, "출처": "모델 인용문: " + " / ".join(q for _, q in pairs)[:140]}],
                      "처리": "분석대상 입력과 모델이 읽은 사실이 다름 — 입력을 따르고 모델 사실은 쓰지 않음. 분석대상 입력을 확인"})

    for who_, src_ in ((c.get("name"), mf), (FACT_TESTED, tmf)):
        for item, e in src_.items():
            if "갈림" in e:
                clash.append({"종류": "사실 갈림", "대상": who_, "항목": item, "값들": [{"값": x["값"], "출처": "모델 인용문: " + x["인용문"][:160]} for x in e["갈림"]],
                              "처리": "모델이 읽은 사실이 받을 때마다 다름 — 이 사실은 쓰지 않음. 인용문을 보고 사람이 확인한 뒤, 맞는 사실만 facts에 넣고 '저장분 바꿈': true를 함께 주면 그 후보의 그 항목 저장분이 그것으로 바뀜(다른 항목은 그대로)"})
            elif src_ is mf:
                for v, q in e["쌍"][:4]:
                    fact(item, v, "인용문: " + q, FACT_WHO)

    if c.get("industry_code"):
        fact("등록 업종코드", str(c["industry_code"]), "기업개황 — 회사가 신고한 값", "공시 값")
    has_mix = "mix" in c or "goods_merch_ratio" in c
    major, mev = _cand_major(c) if has_mix else (None, "")
    if major:
        fact("기능 대분류(매출 구성)", MAJOR.get(major, major), mev + " · " + _src_note(S.get("mix") or S.get("goods_merch_ratio")), "공시 숫자")
    for key, label in (("advert", "광고선전비/매출"), ("rnd", "연구개발비/매출"), ("inv", "재고/매출"), ("related_sales", "특수관계 매출 비중"),
                       ("related_purchase", "특수관계 매입 비중"), ("export", "수출 비중")):
        v = _num(c.get(key))
        if v is not None:
            fact(label, f"{v:.1%}", _src_note(S.get(key)), "공시 숫자" if S.get(key) else "입력값")
    first = re.split(r"(?<=[.。])\s+|\n", str(c.get("description") or "").strip())[0][:200]
    if first:
        fact("사업 설명 첫 문장", first, "후보 description", "원문")

    if "R1" in sigs:
        tool = _cand_product(c, tested)
        pw = tested.get("product_words") if isinstance(tested.get("product_words"), dict) else None
        hm = _R1_HOLDING.search(t)
        if tool:
            rows["R1"] = {"판정": tool[0], "이유": tool[1], "근거 문장": tool[1].split(": ", 1)[-1], "원문 확인": "원문 낱말로 도구가 판정", "확신도": "보통",
                          "판정 주체": "도구(원문 낱말)", "규칙": "업종 팩의 제품군 낱말과 등록 업종코드를 함께 봄 · " + WORDS_BASIS}
        elif hm:
            rows["R1"] = _rule_row("다름", "순수 지주회사 — 직접 파는 물건이 없음: " + _snip(t, hm), _snip(t, hm), "지주회사 서술 · " + WORDS_BASIS)
        elif pw:
            tn = re.sub(r"\s+", "", t)                    # 띄어쓰기 차이('산업용 기계'와 '산업용기계')는 같은 낱말로 봄
            same = [w for w in map(str, pw.get("same") or []) if w.strip() and re.sub(r"\s+", "", w) in tn]
            other = [w for w in map(str, pw.get("other") or []) if w.strip() and re.sub(r"\s+", "", w) in tn]
            rule = "분석대상이 넣은 제품군 낱말(product_words) — 같은 제품군 낱말만 있으면 가까움, 다른 제품군 낱말만 있으면 다름, 섞이거나 없으면 정하지 않음"
            if same and not other:
                rows["R1"] = _rule_row("가까움", f"후보 원문에 같은 제품군 낱말 {same}만 있음", _snip(t, _find_word(same[0], t)), rule)
            elif other and not same:
                rows["R1"] = _rule_row("다름", f"후보 원문에 같은 제품군 낱말이 없고 다른 제품군 낱말 {other}", _snip(t, _find_word(other[0], t)), rule)
            else:
                rows["R1"] = _rule_row("불명", ("같은 제품군 낱말과 다른 제품군 낱말이 함께 있음 — 비중을 확인" if same else "넣은 제품군 낱말이 후보 원문에 없음 — 표현이 다른지 품목이 다른지 확인") + f": {first[:120]}", first, rule, open_=True)
        elif not _pack_for(tested) and _r1_general(tested, c, got(mf, "주된 품목")[0] or ()):
            v_, why_, quote_, f_, open__, conf_ = _r1_general(tested, c, got(mf, "주된 품목")[0] or ())
            rows["R1"] = {**_rule_row(v_, why_, quote_, R1_GENERAL_RULE, open_=open__, facts=f_), "확신도": conf_}
            for ph in f_.get("후보 품목 서술", [])[:3]:
                fact("품목 서술", ph.split(": ", 1)[-1], ph.split(": ", 1)[0], "원문")
        else:
            rows["R1"] = _rule_row("불명", ("업종 팩의 같은 제품군 낱말과 다른 제품군 낱말이 함께 있거나 어느 쪽도 없어 정하지 못함 — 제품군별 매출 비중을 확인. " if _pack_for(tested) else
                                          f"품목이 같은 제품군인지는 낱말 기준이 있어야 도구가 정함 — 이 품목에 맞는 업종 팩이 없고 {R1_NO_WORDS}. ")
                                   + f"후보 품목 문장: {first[:120]}", first, "업종 팩·product_words가 없으면 정하지 않음(업종코드만으로 가까움을 주지 않음)", open_=True)

    if "R2" in sigs:
        cm, ev = _cand_mfg(c)
        tm = {"판매": "안 함", "제조": "직접 제조"}.get(role, "불명")
        mv, mp = got(mf, "직접 제조")
        if mv:
            m_cm = "직접 제조" if mv == ["함"] else "안 함"
            if cm in ("불명", "언급 없음"):                 # 낱말 규칙이 정하지 못한 곳(제조 말이 없거나 사업 목적 문구뿐)만 모델 사실로 채움
                cm, ev = m_cm, FACT_WHO + ": " + mp[0][1]
                used.add("R2")
            elif cm != m_cm:
                differ("직접 제조 여부", cm, ev, m_cm, mp)
                cm = "불명"
        cm_eff = cm
        if cm == "불명" and tm == "안 함" and major == "B":      # 사업 목적 문구는 '제조'인데 매출 구성은 상품(유통) — 숫자를 따르고 엇갈림을 보여 줌
            cm_eff = "안 함"
            clash.append({"항목": "직접 제조 여부", "값들": [{"값": "제조 문구 있음(실제 제조인지 불명)", "출처": ev[:160]}, {"값": "유통(상품 매출이 절반 이상)", "출처": mev[:160]}],
                          "처리": "매출 구성 숫자를 따름 — 사업 목적 문구는 실제 제조 여부를 말해 주지 않음. 생산설비 자료로 확인하면 확정"})
        elif cm == "직접 제조" and tm == "안 함" and major == "B":   # 판정은 그대로 두고(설비·원문 기준) 숫자와 엇갈린다는 것만 보여 줌 — 정비공장·시험설비를 제조로 읽었을 수 있음
            clash.append({"항목": "직접 제조 여부", "값들": [{"값": "직접 제조(원문 낱말 또는 기계장치 금액)", "출처": ev[:160]}, {"값": "유통(상품 매출이 절반 이상)", "출처": mev[:160]}],
                          "처리": "거래단계(R2)는 '다름'으로 두되 엇갈림을 알림 — 그 설비가 제조용인지(정비·시험·물류 설비인지) 사람이 확인"})
        if ev and not ev.startswith(FACT_WHO):
            fact("직접 제조 여부", cm, ev, "원문 낱말·공시 숫자")
        f2 = {"후보 제조": cm_eff, "분석대상 제조": tm}
        rel, rel_more = _related(f"{c.get('description') or ''}\n" + "\n".join(map(str, c.get("sales_lines") or [])) + f"\n{_channel_text(c)}", _STAGE_CUE)   # 설명·매출 구성 줄·판매경로 원문을 따로 자름
        same = "제조 여부는 같음" if tm != "불명" and cm_eff == tm else f"제조 여부 — 후보 {cm_eff}, 분석대상 {tm if tm != '불명' else '비교하지 않음(role 없음)'}"
        cs = {v: FACT_WHO + ": " + q for v, q in got(mf, "거래단계")[1]}     # 거래단계는 모델이 문장을 읽어 낸 사실(인용문 대조 통과분)로만 비교 — 도구는 문장으로 정하지 않음
        ts = {v: FACT_WHO + ": " + q for v, q in got(tmf, "거래단계")[1]}
        rule = ("제조 여부(원문 낱말·생산설비·매출 구성)가 다르면 다름. 제조 여부가 같으면 거래단계(도매·소매 등 판매 상대)를 비교 — 도구는 문장을 읽어 거래단계를 정하지 않고, "
                "모델(사용자 AI)이 후보와 분석대상 입력에서 인용문과 함께 뽑아 facts로 넣은 거래단계가 양쪽에 있을 때만 비교: 소매·다단계·2차 도매 가운데 한쪽에만 있는 것이 있으면 다름, 없으면 가까움. "
                "한쪽이라도 없으면 불명으로 두고 관련 문장을 보여 줌 · " + BASIS_STAGE + " · " + WORDS_BASIS)
        if tm != "불명" and cm_eff in ("직접 제조", "안 함") and cm_eff != tm:
            rows["R2"] = {**_rule_row("다름", f"제조 {cm_eff} vs 분석대상 {tm}", ev, rule, facts=f2), "원문 확인": "원문 낱말로 도구가 판정", "판정 주체": "도구(원문 낱말)"}
        elif cm_eff == "불명":
            rows["R2"] = {**_rule_row("불명", "후보가 실제로 제조하는지 원문으로 알 수 없음(사업 목적 문구만 있거나 외주·자체 생산이 섞여 있음) — 생산설비·판매경로 자료로 2차 확인", ev, rule, facts=f2),
                          "원문 확인": "원문 낱말로 도구가 판정", "판정 주체": "도구(원문 낱말)"}
        elif cs and ts:
            used.add("R2")
            tk, ck = {k for k in ts if k in _STAGE_KEY}, {k for k in cs if k in _STAGE_KEY}
            quote = " / ".join(cs.values())[:300]
            f3 = {**f2, "후보 거래단계": sorted(cs), "분석대상 거래단계": sorted(ts)}
            if tk != ck:
                rows["R2"] = _rule_row("다름", f"거래단계 다름 — 후보 {sorted(cs)}, 분석대상 {sorted(ts)}: 한쪽에만 있는 것 {sorted(tk ^ ck)}", quote, rule, facts=f3)
            else:
                rows["R2"] = _rule_row("가까움", same + f", 거래단계가 같음 — 후보 {sorted(cs)}, 분석대상 {sorted(ts)}", quote, rule, facts=f3)
        else:
            lack = "·".join(x for x, d in (("후보", cs), ("분석대상", ts)) if not d)
            rows["R2"] = _rule_row("불명", same + f" — 거래단계(판매 상대가 사업자인지 소비자인지, 판매 방식)는 도구가 문장으로 정하지 않음. {lack} 쪽 거래단계 사실(facts)이 없음. "
                                   + ("후보 관련 문장: " + " / ".join(rel) + (f" (그 밖에 {rel_more}문장 더 있음 — 후보 원문 전체를 확인)" if rel_more else "") if rel else "후보 원문에 판매 상대·채널 서술이 없음 — 판매경로 자료로 확인"), " / ".join(rel[:2]), rule, open_=True,
                                   facts={**f2, **({"후보 거래단계": sorted(cs)} if cs else {}), **({"분석대상 거래단계": sorted(ts)} if ts else {}), **({"거래단계 관련 문장": rel} if rel else {})})

    if "R3" in sigs:
        cm_ = _R3_OWN.search(t)
        t_own, t_none = _R3_OWN.search(tt), limited or bool(_R3_HQ.search(tt))
        c_own, c_none, c_q, c_clash = bool(cm_), False, _snip(t, cm_) if cm_ else "", False
        av, ap = got(mf, "광고·마케팅 수행")
        if av == ["함"] and not cm_:
            c_own, c_q = True, FACT_WHO + ": " + ap[0][1]
        elif av == ["안 함"] and cm_:
            differ("광고·마케팅 수행", "함", c_q, "안 함", ap)
            c_own, c_clash = False, True
        elif av == ["안 함"]:
            c_none, c_q = True, FACT_WHO + ": " + ap[0][1]
        tv, _tp = got(tmf, "광고·마케팅 수행")
        if tv and not t_own and not t_none:
            t_own, t_none = tv == ["함"], tv == ["안 함"]
        elif tv and (tv == ["함"]) != bool(t_own):
            tdiffer("광고·마케팅 수행", "함" if t_own else "안 함(limited_risk 또는 본사가 정함)", tv[0], _tp)
        rule = "후보 원문에 자체 광고·마케팅 집행 서술이 있고 분석대상은 제한적 역할(limited_risk 또는 본사가 마케팅을 정함)이면 다름, 양쪽 다 자체 집행이면 가까움 · " + BASIS_FUNC + " · " + WORDS_BASIS
        if cm_:
            fact("자체 광고·마케팅 서술", "있음", _snip(t, cm_), "원문 낱말")
        if c_own and t_none and not t_own:
            rows["R3"] = _rule_row("다름", "후보는 광고·마케팅을 직접 집행, 분석대상은 제한적 역할(본사가 정함)", c_q, rule)
        elif c_own and t_own and not t_none:
            rows["R3"] = _rule_row("가까움", "양쪽 모두 광고·마케팅을 직접 집행", c_q, rule)
        elif c_none and t_none and not t_own:
            rows["R3"] = _rule_row("가까움", "양쪽 모두 광고·마케팅을 직접 집행하지 않음", c_q, rule)
        elif c_none and t_own and not t_none:
            rows["R3"] = _rule_row("다름", "분석대상은 광고·마케팅을 직접 집행, 후보는 하지 않음", c_q, rule)
        else:
            rows["R3"] = _rule_row("불명", ("후보 원문 낱말(직접 집행)과 모델이 읽은 사실(안 함)이 엇갈림 — 원문을 확인" if c_clash else "후보 원문에 광고·마케팅을 누가 하는지 서술이 없음" if not (c_own or c_none) else "분석대상 입력에 마케팅을 누가 하는지 서술이 없음" if not (t_own or t_none)
                                           else "분석대상 입력이 엇갈림(제한적 역할 표시와 직접 집행 서술이 함께 있음) — 분석대상 입력을 정리") + " — 광고선전비/매출 숫자를 넣으면 도구가 숫자로 판정", "", rule, open_=True,
                                   facts={"후보 쪽 서술": "있음" if (c_own or c_none) else "없음", "분석대상 쪽 서술": "있음" if (t_own or t_none) else "없음",
                                          **({"후보 엇갈림": True} if c_clash else {}), **({"분석대상 엇갈림": True} if (t_own and t_none) else {})})

    if "R4" in sigs:
        ct = _R4_OTHERS.sub(" ", t)
        cm_ = _R4_OWN.search(ct)
        t_none = limited or bool(_R4_NONE.search(tt))
        t_own = bool(_R4_OWN.search(_R4_NONE.sub(" ", tt)))
        c_own, c_none, c_q, c_clash = bool(cm_), False, _snip(ct, cm_) if cm_ else "", False
        rv, rp = got(mf, "연구개발·자체 브랜드")
        if rv == ["있음"] and not cm_:
            c_own, c_q = True, FACT_WHO + ": " + rp[0][1]
        elif rv == ["없음"] and cm_:
            differ("연구개발·자체 브랜드", "있음", c_q, "없음", rp)
            c_own, c_clash = False, True
        elif rv == ["없음"]:
            c_none, c_q = True, FACT_WHO + ": " + rp[0][1]
        tv, _tp = got(tmf, "연구개발·자체 브랜드")
        if tv and not t_own and not t_none:
            t_own, t_none = tv == ["있음"], tv == ["없음"]
        elif tv and (tv == ["있음"]) != bool(t_own):
            tdiffer("연구개발·자체 브랜드", "있음" if t_own else "없음(limited_risk 또는 '없음' 서술)", tv[0], _tp)
        rule = "후보 원문에 연구소·자체 개발·자체 브랜드·특허 서술이 있고 분석대상은 없으면(limited_risk 또는 '없음' 서술) 다름, 양쪽 다 있으면 가까움. 남의 브랜드 상품을 판다는 서술은 세지 않음 · " + BASIS_FUNC + " · " + WORDS_BASIS
        if cm_:
            fact("연구개발·자체 브랜드 서술", "있음", _snip(ct, cm_), "원문 낱말")
        if c_own and t_none and not t_own:
            rows["R4"] = _rule_row("다름", "후보는 연구개발·자체 브랜드 보유, 분석대상은 없음", c_q, rule)
        elif c_own and t_own and not t_none:
            rows["R4"] = _rule_row("가까움", "양쪽 모두 연구개발·자체 브랜드 서술이 있음", c_q, rule)
        elif c_none and t_none and not t_own:
            rows["R4"] = _rule_row("가까움", "양쪽 모두 연구개발·자체 브랜드가 없음", c_q, rule)
        elif c_none and t_own and not t_none:
            rows["R4"] = _rule_row("다름", "분석대상은 연구개발·자체 브랜드 보유, 후보는 없음", c_q, rule)
        else:
            rows["R4"] = _rule_row("불명", ("후보 원문 낱말(보유)과 모델이 읽은 사실(없음)이 엇갈림 — 원문을 확인" if c_clash else "후보 원문에 연구개발·자체 브랜드 서술이 없음(제조·판매업 영위만으로 추정하지 않음)" if not (c_own or c_none) else "분석대상 입력에 연구개발·브랜드 보유 여부 서술이 없음" if not (t_own or t_none)
                                           else "분석대상 입력이 엇갈림(없음 표시와 보유 서술이 함께 있음) — 분석대상 입력을 정리") + " — 연구개발비/매출 숫자를 넣으면 도구가 숫자로 판정", "", rule, open_=True,
                                   facts={"후보 쪽 서술": "있음" if (c_own or c_none) else "없음", "분석대상 쪽 서술": "있음" if (t_own or t_none) else "없음",
                                          **({"후보 엇갈림": True} if c_clash else {}), **({"분석대상 엇갈림": True} if (t_own and t_none) else {})})

    if "R12" in sigs:
        sm = SEGMENT_WORDS.search(t)
        rule = "후보 원문에 다른 사업·부문 서술이 없으면 한 사업만 하는 회사로 봄(가까움). 있으면 비중을 낱말로 알 수 없어 정하지 않고 부문별 매출 비중을 물음 · " + WORDS_BASIS
        if sm:
            fact("다른 사업·부문 서술", "있음", _snip(t, sm), "원문 낱말")
        if not t.strip():
            rows["R12"] = _rule_row("불명", "후보 원문이 없음", "", rule, open_=True)
        elif sm:
            rows["R12"] = _rule_row("불명", "다른 사업·부문 서술이 있음 — 비중은 원문 낱말로 알 수 없음. 부문별 매출 비중을 확인" + (f" ({mev})" if mev else ""), _snip(t, sm), rule, open_=True)
        else:
            rows["R12"] = _rule_row("가까움", "다른 사업·부문 서술 없음 — 한 사업만 하는 회사로 봄", "", rule)
    for k, r_ in rows.items():
        if k in used or FACT_WHO in str(r_.get("근거 문장", "")) or "모델이 읽은 품목" in str(r_.get("근거 문장", "")):
            r_["판정 주체"] = "도구(사실 규칙) · 사실은 " + FACT_WHO
            r_["원문 확인"] = "모델이 읽은 사실의 인용문을 원문과 대조(글자 그대로 있음)" + (" → 도구 규칙으로 판정" if r_["판정"] != "불명" else " — 규칙으로는 정하지 못함")
    return rows, facts, clash


# 거래단계를 공시로 확인하지 못한 후보(2026-12-26 결정) — 빼지 않고 넣되 회사마다 표시. 후보 쪽 거래단계 사실이 없고(판매 상대가 적힌 공시 문장 없음 또는 모델이 사실로 못 뽑음)
# 제조 여부는 정해졌고 분석대상 거래단계는 있을 때만. '도소매업' 같은 업종 표현을 근거로 받지 않는 것(12/25)은 그대로, 거래단계 '다름'은 지금처럼 막음.
R2_UNCONFIRMED = "거래단계는 공시로 확인하지 못함 — 회사에 확인할 것"
R2_MARK_KEY = "회사에 확인할 것"
R2_MARK_NOTE = ("2026-12-26 결정: 공시로 거래단계를 확인하지 못한 회사는 비교대상에서 빼지 않고 넣되 표시함. 회사 답이 분석대상과 다른 거래단계(소매·2차 도매·다단계 가운데 한쪽에만 있음)이면 "
                "선별(tp_comparable_screen)의 manual_decisions에 {company_id, decision:'reject', reason}로 뺌")


def _r2_unconfirmed(rows):
    r = rows.get("R2") or {}
    f = r.get("사실") or {}
    return (r.get("판정") == "불명" and f.get("후보 제조") not in (None, "불명") and f.get("분석대상 제조") not in (None, "불명")
            and not f.get("후보 거래단계") and bool(f.get("분석대상 거래단계")) and not r.get("거래단계 사실 갈림"))   # 모델 사실이 받을 때마다 갈렸으면 '공시로 못 봄'이 아님 — 그대로 막음


def _recommend(rows, pre=None):
    """깔때기 끊는 선(2026-11-19 승미님 결정, 판례 정답 세트로 보정). pre는 0~2층 결과."""
    pre = pre or {"층": 2, "결과": "통과", "사유": ""}
    r2u = _r2_unconfirmed(rows)
    if pre["결과"] == "제외":
        return "제외 후보", pre["사유"]
    core_diff = [k for k in CORE if rows.get(k, {}).get("판정") == "다름"]
    if len(core_diff) >= 2:
        return "제외 후보", f"핵심 신호 {', '.join(core_diff)}가 함께 다름 — 판례상 품목·거래단계·기능이 함께 다르고 조정이 없으면 비교가능성이 부정됨(대법원 2012두23341, 수원고법 2023누16871)"
    why = [pre["사유"]] if pre["결과"] == "사람 확인" else []
    if core_diff:
        why.append(f"{SIGNALS[core_diff[0]]['이름']}({core_diff[0]})만 다름 — 차이 하나만으로 제외된 사례는 없음, 조정 가능 여부와 이익률 영향을 사람이 확인")
    unk = [k for k in CORE if rows.get(k, {}).get("판정") == "불명" and not (k == "R2" and r2u)]   # 공시로 못 본 거래단계는 막는 불명으로 세지 않음(표시만)
    core_here = [k for k in CORE if k in rows]
    if not why and core_here and len(unk) >= min(3, len(core_here)):
        why.append(f"핵심 신호 {len(core_here)}개 중 불명 {len(unk)}개({', '.join(unk)}) — 자료를 더 확보해 판정")
    elif not why and "R1" in unk and "R2" in unk:            # 품목·거래단계를 둘 다 모르면 포함하지 않음(2026-11-19 측정: 둘 다 불명인 후보가 '포함'으로 나옴)
        why.append("품목(R1)과 거래단계(R2)가 모두 불명 — 자료를 더 확보해 판정")
    elif not why and r2u and "R1" in unk:                     # 거래단계를 공시로 못 봤으면 품목까지 모른 채 포함하지 않음(판정 주체와 무관)
        why.append("품목(R1)이 불명이고 거래단계도 공시로 확인하지 못함 — 후보 품목을 확인해 판정")
    if not why and rows.get("R1", {}).get("판정") == "불명" and str(rows["R1"].get("판정 주체") or "").startswith("도구(사실 규칙)"):   # 품목을 못 정한 채 포함하지 않음(2026-12-25) — 모델이 품목을 판정하지 않으므로 낱말 기준이 없으면 사람이 봄
        why.append("품목(R1)을 도구 규칙으로 정하지 못함 — 후보 품목 문장을 보고 같은 제품군인지 사람이 확인(product_words를 넣으면 도구가 같은 잣대로 판정)")
    if not why and not r2u and rows.get("R2", {}).get("판정") == "불명" and str(rows["R2"].get("판정 주체", "")).startswith("도구"):   # 거래단계도 같음 — 제조 여부·분석대상 쪽을 모르면 포함하지 않음
        why.append("거래단계(R2)를 도구 규칙으로 정하지 못함 — 실제 제조 여부, 판매 상대(사업자·소비자)와 판매 방식을 사람이 확인")
    if not why and CODE_CONFLICT in str(rows.get("R1", {}).get("이유", "")):   # 품목 원문과 업종코드가 엇갈리면 포함하지 않음(2026-11-19)
        why.append("품목(R1) 원문과 DART 등록 업종코드가 엇갈림 — 업종코드 오등록 여부를 사람이 확인")
    d5 = [k for k in LAYER5 if rows.get(k, {}).get("판정") == "다름"]
    tail = (f" · {', '.join(d5)} 차이는 제외 사유가 아님 — 보고서에 차이와 조정 여부를 적음" if d5 else "") + (f" · {R2_UNCONFIRMED}(표시 — 막지 않음)" if r2u else "")
    if why:
        return "사람 확인", " / ".join(why) + tail
    return "포함", "다른 신호가 없음(핵심 신호 불명 2개 이하)" + tail + " — 거래단계·시장·계약 조건은 사람이 최종 확인"


MORE_INFO = {"R1": "취급 품목·제품군", "R2": "판매채널(도매·소매·온라인·면세·수출)과 판매 상대", "R3": "광고·마케팅을 누가 하는지(자체 광고비·브랜드 마케팅)",
             "R4": "연구개발 조직·자체 브랜드 보유"}


def _more_info(rows, pre, rec):
    """불명인 핵심 신호(R1~R4) 가운데 알게 되면 권고가 바뀔 수 있는 것만 — '추가 정보 확인 필요'(2026-11-19 결정: 모든 불명을 찾지 않음).
    그 신호를 가까움·다름으로 바꿔 권고를 다시 내 보고 하나라도 지금 권고와 다르면 넣는다."""
    out = []
    for k in ("R1", "R2", "R3", "R4"):
        if rows.get(k, {}).get("판정") != "불명":
            continue
        alt = {_recommend({**rows, k: {**rows[k], "판정": v}}, pre)[0] for v in ("가까움", "다름")}
        if alt - {rec}:
            out.append({"신호": k, "확인할 것": MORE_INFO[k], "알면 바뀔 수 있는 권고": sorted(alt - {rec})})
    return out


# 선별(계산 MCP tp_comparable_screen)에 넘길 막는 사유 — 사람 확인으로 남은 까닭을 전부, 사유마다 무엇을 받으면 풀리는지와 받은 공시 자료에 서술이 있는지를 적는다.
# 판매 상대 낱말은 '서술이 있는지'를 표시하는 데만 쓰고 판정에는 쓰지 않는다. '도매업·소매업'은 업종 표현이라 세지 않고 '도매업체·소매업자·소매점'은 판매 상대로 센다.
_BUYER_CUE = re.compile(r"도매|소매|대리점|총판|딜러|고객|소비자|거래처|매출처|납품|직영|가맹|채널|경로|업체에|에게")
_TRADE_NAME = re.compile(r"(?:도매|소매|상품\s*중개|무역|중개)(?:\s*(?:및|와|과|[ㆍ·・,./])\s*(?:도매|소매|상품\s*중개|무역|중개))*\s*(?:유통)?\s*업(?![체자])")     # 업종 이름('도매 및 소매업', '도매 및 상품중개업', '도매업')
BLOCK_KEY = "선별에 넘길 막는 사유"
BLOCK_NONE, BLOCK_UNREAD, BLOCK_JUDGE, BLOCK_TESTED = "공개 자료에 없음", "공개 자료에 있으나 불명", "자료는 있음 — 사람 판단 필요", "분석대상 입력에 없음"
BLOCK_NEED = {"R1": ("품목", "제품별 매출 구성(주요 제품·상품 이름과 매출 비중)"), "R2": ("거래단계", "주요 매출처 유형(누구에게 파는지 — 제조업체·대리점·소매업체·소비자)과 판매 방식"),
              "R3": ("광고·마케팅 수행", "광고선전비 금액 또는 광고·마케팅을 누가 기획·집행하는지"), "R4": ("연구개발·자체 브랜드", "연구개발비 금액 또는 연구소·자체 브랜드·특허 보유 여부"),
              "R12": ("다른 사업 비중", "부문별 매출 비중")}


def _blockers(rows, pre, c, tested=None):
    """사람 확인으로 남긴 까닭 전부 — [{사유, 상태, 까닭, 받으면_풀리는_것}]. 불명인 핵심 신호·R12, 하나만 다른 핵심 신호, 앞 층(기능 대분류·공시 숫자)의 사람 확인 사유."""
    out = []

    def add(name, state, why, need):
        out.append({"사유": name, "상태": state, "까닭": str(why)[:300], "받으면_풀리는_것": need})

    psay = str(pre.get("사유") or "") if pre.get("결과") == "사람 확인" else ""
    num2 = psay and pre.get("대분류") not in ("혼합", "판단불가")       # 앞 층 사유가 숫자 차이인 경우
    if psay and pre.get("대분류") == "판단불가":
        add("기능 대분류", f"{BLOCK_NONE}(받은 숫자 자료로 제조·유통을 가르지 못함)", psay, "매출 구성(제품·상품·용역 매출 비중) 또는 매출원가·재고 구성")
    elif psay and pre.get("대분류") == "혼합":
        add("기능 대분류 혼합", BLOCK_JUDGE, psay, "부문·기능별 매출 구분(제조와 유통 가운데 어느 쪽이 주된 기능인지)")
    elif psay:
        add("공시 숫자 차이", BLOCK_JUDGE, psay, "그 차이가 이익률에 주는 영향과 조정할 수 있는지에 대한 판단(영 제14조②·제15조④)")
    empty = not _cand_text(c)
    for k in (*CORE, "R12"):
        r = rows.get(k) or {}
        if k not in BLOCK_NEED or r.get("판정") not in ("불명", "다름"):
            continue
        name, need = BLOCK_NEED[k]
        why = str(r.get("이유", ""))
        f = r.get("사실") or {}
        if r["판정"] == "다름":
            if not (num2 and f"{SIGNALS[k]['이름']}:" in psay):          # 같은 숫자 차이를 앞 층 사유로 이미 적었으면 두 번 적지 않음
                add(name + " 다름", BLOCK_JUDGE, why, "이 차이를 조정할 수 있는지와 이익률에 주는 영향에 대한 판단")
        elif k == "R1":
            if empty or R1_NOT_FOUND in why:
                add(name, f"{BLOCK_NONE}(받은 공시 자료에 품목 서술 0)", why, need)
            elif CODE_CONFLICT in why:
                add(name, f"{BLOCK_JUDGE}(원문 품목과 등록 업종코드가 엇갈림)", why, "등록 업종코드가 실제 주된 사업과 맞는지 확인 — " + need)
            elif R1_NO_WORDS in why:
                add(name, f"{BLOCK_TESTED}(제품군을 가를 낱말 기준이 없음)", why, "분석대상 product_words(같은 제품군 낱말·다른 제품군 낱말) 또는 products에 제품군 이름")
            else:
                add(name, f"{BLOCK_UNREAD}(품목 서술은 있으나 같은 제품군인지 정하지 못함)", why, need)
        elif k == "R2":
            if _r2_unconfirmed(rows):                         # 공시로 못 본 거래단계는 막는 사유가 아님 — '회사에 확인할 것'으로 따로 넘김(2026-12-26)
                continue
            if f.get("후보 제조") == "불명":
                add("제조 여부", f"{BLOCK_NONE}(후보 원문이 없음)" if empty else f"{BLOCK_UNREAD}(사업 목적 문구만 있거나 외주·자체 생산이 섞여 있음)", why, "생산설비·외주 생산 여부(직접 만드는지 사서 파는지)")
                continue
            if not f.get("후보 거래단계"):
                rel = [x for x in f.get("거래단계 관련 문장") or [] if _BUYER_CUE.search(_TRADE_NAME.sub(" ", _TRADE_LABEL.sub(" ", x)))]     # '도소매업·도매업' 같은 업종 표현은 판매 상대 서술이 아님
                add(name, f"{BLOCK_UNREAD}(판매 상대가 나오는 문장 {len(rel)}개 — 읽어서 facts로 넣으면 도구가 비교)" if rel else f"{BLOCK_NONE}(받은 공시 자료에 판매 상대가 적힌 문장 0)", why, need)
            if not f.get("분석대상 거래단계"):
                add("분석대상 거래단계", f"{BLOCK_TESTED}(분석대상 쪽 거래단계 사실이 없음 — 후보 쪽만으로는 비교하지 못함)", why, "분석대상이 누구에게 파는지 적힌 문장을 인용문과 함께 facts로(대상: 분석대상)")
        elif k == "R12":
            add(name, f"{BLOCK_NONE}(후보 원문이 없음)" if empty else f"{BLOCK_UNREAD}(다른 사업·부문 서술은 있으나 비중을 알 수 없음)", why, "사업의 개요 원문 또는 " + need if empty else need)
        elif not f:
            add(name, f"{BLOCK_UNREAD}(도구가 정하지 못함)", why, need)
        else:                                               # 광고·연구개발 — 후보 쪽과 분석대상 쪽을 따로 적음(한쪽만 풀어서는 풀리지 않으므로)
            amt, word = {"R3": ("advert", "광고선전비"), "R4": ("rnd", "연구개발비")}[k]
            ca, ta = c.get(amt) is not None, (tested or {}).get(amt) is not None      # 숫자 판정은 양쪽 금액이 다 있어야 함 — 이미 넣은 쪽 금액을 다시 받으라고 적지 않음
            num = f"분석대상의 {word}/매출" if ca else f"후보의 {word}/매출" if ta else f"양쪽의 {word}/매출"
            if f.get("후보 엇갈림"):
                add(name, f"{BLOCK_JUDGE}(후보 원문 낱말과 모델이 읽은 사실이 엇갈림)", "후보 원문 낱말로는 직접 수행·보유인데 모델이 읽은 사실은 반대라 엇갈림", "후보 원문의 해당 문장을 사람이 확인 — 또는 " + num)
            elif f.get("후보 쪽 서술") == "없음" and ca:
                add(name, f"{BLOCK_UNREAD}(후보 {word} 금액은 있으나 후보 원문에 서술이 없고 분석대상 금액이 없어 숫자로 비교하지 못함)", why, f"분석대상의 {word}/매출 — 또는 후보가 직접 하는지 서술")
            elif f.get("후보 쪽 서술") == "없음":
                add(name, f"{BLOCK_NONE}(받은 공시 자료에 서술·금액 0)", why, num + ("(분석대상 금액은 이미 있음)" if ta else "") + " — 또는 " + need.split(" 또는 ")[-1])
            if f.get("분석대상 엇갈림"):
                add("분석대상 " + name, f"{BLOCK_JUDGE}(분석대상 입력이 엇갈림)", "분석대상 입력에 제한적 역할(또는 없음) 표시와 직접 수행·보유 서술이 함께 있음", "분석대상 입력 정리(제한적 역할 표시와 직접 수행 서술 가운데 맞는 쪽)")
            elif f.get("분석대상 쪽 서술") == "없음" and ta:
                add("분석대상 " + name, f"{BLOCK_TESTED}(분석대상 {word} 금액은 있으나 서술이 없고 후보 금액이 없어 숫자로 비교하지 못함)", "분석대상 입력에 이 기능을 직접 하는지 서술이 없음", f"후보의 {word}/매출 — 또는 분석대상이 이 기능을 직접 하는지(tested 입력의 서술)")
            elif f.get("분석대상 쪽 서술") == "없음":
                add("분석대상 " + name, f"{BLOCK_TESTED}(분석대상 입력에 서술이 없음)", "분석대상 입력에 이 기능을 직접 하는지 서술이 없음", f"분석대상이 이 기능을 직접 하는지(tested 입력의 서술) — 또는 {num}")
    return out


def _r2_marks(rows):
    """공시로 확인하지 못한 거래단계 — 막는 사유가 아니라 표시. 선별 후보 행의 review_marks 칸에 그대로 넣으면 결과와 회사별 확인 질문지에 실림."""
    r = rows.get("R2") or {}
    rel = [x for x in (r.get("사실") or {}).get("거래단계 관련 문장") or [] if _BUYER_CUE.search(_TRADE_NAME.sub(" ", _TRADE_LABEL.sub(" ", x)))]
    state = (f"{BLOCK_UNREAD}(판매 상대가 나오는 문장 {len(rel)}개 — 모델이 거래단계 사실로 뽑지 못함)" if rel else f"{BLOCK_NONE}(받은 공시 자료에 판매 상대가 적힌 문장 0)")
    return [{"사유": "거래단계", "상태": state, "까닭": R2_UNCONFIRMED + " — " + str(r.get("이유", ""))[:200], "받으면_풀리는_것": BLOCK_NEED["R2"][1], "처리": R2_MARK_NOTE}]


def _confidence(rows):
    if not rows:
        return "낮음"
    confs = [r.get("확신도", "높음") for r in rows.values()]
    if "낮음" in confs or sum(r["판정"] == "불명" for r in rows.values()) >= 2:
        return "낮음"
    return "보통" if "보통" in confs else "높음"


def _group_checks(tested, cands, results, decisions):
    out = []
    inc = [r for r in results if r["권고"] == "포함"]
    if len(inc) < 5:
        out.append({"검사": "표본 수", "결과": f"포함 권고 {len(inc)}개 — 표본이 적으면 편차 원인을 분석(조심 2017서2666)"})
    if decisions:
        reasons = {d.get("name"): str(d.get("reason", "")) for d in decisions if isinstance(d, dict)}
        kept = [r["후보"] for r in results if r["후보"] not in reasons]
        for n, why in reasons.items():
            words = [w for w in re.findall(r"[가-힣A-Za-z]{2,}", why) if len(w) >= 2][:6]
            hits = [k for k in kept if any(w in str(next((c.get("description", "") for c in cands if c["name"] == k), "")) for w in words)]
            if hits:
                out.append({"검사": "정성 선정 일관성", "결과": f"'{n}'을 뺀 사유({why[:60]})의 낱말이 남긴 후보 {hits}의 설명에도 있음 — 같은 잣대인지 확인(수원고법 2023누16871)"})
    out.append({"검사": "연도", "결과": "후보는 사업연도별로 판정 — 다른 연도에 선정되지 않았다는 이유로 빼지 않음(조심 2023서9158)"})
    return out


# 계산 MCP kr_comparable_candidates의 후보_프로필을 그대로 받음(2026-12-25) — 사용자 AI가 손으로 옮기다 숫자가 빠지면 그 신호가 모델 판정으로 넘어가 흔들린다.
# 공시 숫자로 판정할 수 있는 신호(1층 매출 구성, 광고·연구개발·재고 비율, 특수관계 거래 비중, 등록 업종코드)는 프로필에서 규칙으로 읽는다.
_PROFILE_RATIOS = (("advert_ratio", "advert"), ("rnd_ratio", "rnd"), ("inv_to_sales", "inv"), ("related_sales_ratio", "related_sales"), ("related_purchase_ratio", "related_purchase"))
_PROFILE_NONE = "불명-없음"       # 계정·행이 원문에 없음을 확인한 상태 — 비율은 0으로 읽음(판관비 내역에 연구개발비·광고선전비 계정 없음 등)


def _pv(p, k):
    x = p.get(k)
    if not isinstance(x, dict):
        return None, None
    return x.get("value"), x.get("status")


def from_profile(p):
    """계산 MCP 후보 프로필 한 건 → 이 도구의 후보 입력. 프로필 꼴이 아니면 그대로 돌려줌."""
    if not isinstance(p, dict) or "company_name" not in p or "name" in p:
        return p
    desc, _ = _pv(p, "business_desc")
    c = {"name": str(p["company_name"]), "description": str(desc or "")[:1500]}
    src = {}                                               # 값마다 출처(공시 접수번호·계정) — 결과의 '사실'에 그대로 적음
    for src_, dst in _PROFILE_RATIOS:
        v, st = _pv(p, src_)
        if v is None and st == _PROFILE_NONE and dst in ("advert", "rnd"):
            v = 0.0
        if isinstance(v, (int, float)) and not isinstance(v, bool):
            c[dst] = v
            src[dst] = {k: p[src_][k] for k in ("evidence", "note") if p[src_].get(k)}
    cov, _ = _pv(p, "mix_coverage")
    mix = {dst: _pv(p, "mix_" + dst)[0] for dst in ("product", "merchandise", "service", "sw_license", "platform_fee")}
    if cov is not None and any(v is not None for v in mix.values()):
        c["mix"] = {**{k: v for k, v in mix.items() if v is not None}, "coverage": cov}
    g, _ = _pv(p, "goods_merch_ratio")
    if g is not None:
        c["goods_merch_ratio"] = g
    elif "mix" not in c:
        c["goods_merch_ratio"] = None                      # 자료를 넘겼지만 못 읽음 — 1층은 '판단불가'(못 한 검사에 적힘)
    for k, dst in (("mix_coverage", "mix"), ("goods_merch_ratio", "goods_merch_ratio")):
        if isinstance(p.get(k), dict) and dst in c and p[k].get("evidence"):
            src[dst] = {"evidence": {x: v for x, v in p[k]["evidence"].items() if x != "rows"}, **({"note": p[k]["note"]} if p[k].get("note") else {})}
    rows_ = ((p.get("mix_coverage") or {}).get("evidence") or {}).get("rows") if isinstance(p.get("mix_coverage"), dict) else None
    if rows_:                                              # 매출 구성 품목 이름 — 품목(R1) 일반 규칙이 봄
        c["product_rows"] = [{"label": r["label"][:80], **({"amount": r["amount"]} if isinstance(r.get("amount"), (int, float)) and not isinstance(r.get("amount"), bool) else {})}
                             for r in rows_ if isinstance(r, dict) and isinstance(r.get("label"), str) and r["label"].strip()][:30]
    if src:
        c["sources"] = src
    if p.get("industry_code"):
        c["industry_code"] = str(p["industry_code"])
    for k in ("sales_channel", "production"):
        v, st = _pv(p, k)
        if v:
            c[k] = v if k == "production" else p[k]
    ra, _ = _pv(p, "related_amounts")
    if isinstance(ra, dict):                                # 계산 MCP가 읽은 매출액·특수관계 매출·매입 금액(원) — 합산(R5) 비중의 분모·금액
        c["related_amounts"] = {k: ra[k] for k in ("매출액", "특수관계 매출", "특수관계 매입") if k in ra}
    rn, _ = _pv(p, "related_note")
    if isinstance(rn, dict) and str(rn.get("text") or "").strip():      # 도구가 특수관계 매출·매입을 못 읽은 후보의 주석 원문
        c["related_note"] = {k: rn[k] for k in ("text", "truncated", "chars", "need") if k in rn}
    return c


REC_SPLIT = "판정 갈림"


def review_repeat(tested, candidates, rules=None, decisions=None, repeat=3):
    """같은 후보를 repeat번 따로 판정해(회차마다 저장) 권고가 '제외 후보'와 그 밖으로 갈리는 후보를 '판정 갈림'으로 따로 둔다 — 자동으로 넣지도 빼지도 않음.
    다수결은 쓰지 않는다. 모델 판정이 필요 없는 후보(숫자·낱말 규칙으로 끝난 후보)는 회차가 달라도 같으므로 갈리지 않는다."""
    runs = []
    repeat = max(1, int(repeat))
    try:
        for i in range(repeat):
            _RUN["n"] = i
            r = review(tested, candidates, None, rules, decisions)
            if "error" in r or r.get("mode") == "host_ai" and "후보별 권고" not in r:
                if i == 0:
                    return r if "error" in r else {**r, "판정 반복": {"횟수": 0, "안내": "repeat는 Solar가 판정할 때만 씀 — 사용자 AI 판정 방식(host_ai)에서는 반복하지 않고 한 번만 판정함"}}
                return {**runs[0], "판정 반복": {"횟수": i, "안내": f"{i + 1}번째 판정을 받지 못함 — {r.get('error', '사용자 AI 판정 방식에서는 반복하지 않음')}"}}
            runs.append(r)
    finally:
        _RUN["n"] = 0
    by = [{x["후보"]: x for x in r["후보별 권고"]} for r in runs]
    bad = [set((r.get("판정 실패 후보") or {}).get("후보", [])) for r in runs]     # 모델 호출이 실패한 회차 — 판정이 흔들린 것이 아니므로 갈림으로 세지 않음
    out = dict(runs[0])
    split, rows, lost = [], [], {}
    for x in runs[0]["후보별 권고"]:
        n = x["후보"]
        ok = [i for i in range(len(runs)) if n not in bad[i]]
        if len(ok) < len(runs):
            lost[n] = [i + 1 for i in range(len(runs)) if i not in ok]
        use = ok or [0]
        recs = [by[i][n]["권고"] for i in use]
        sig = [{s["신호"]: s for s in by[i][n]["신호"]} for i in use]
        diff = [{"신호": k, "이름": SIGNALS[k]["이름"], "판정들": [s.get(k, {}).get("판정") for s in sig],
                 "이유들": [str(s.get(k, {}).get("이유", ""))[:160] for s in sig], "근거 문장들": [str(s.get(k, {}).get("근거 문장", ""))[:160] for s in sig]}
                for k in sorted({k for s in sig for k in s}, key=lambda z: int(z[1:])) if len({s.get(k, {}).get("판정") for s in sig}) > 1]
        outs = [r for r in recs if r == "제외 후보"]
        y = dict(by[use[0]][n])
        y["회차별 권고"] = [by[i][n]["권고"] if i in ok else "판정 실패" for i in range(len(runs))]
        y["선별에 넘길 값"] = "|".join(recs)              # 계산 MCP tp_comparable_screen의 qualitative_review 칸에 그대로
        if outs and len(outs) < len(recs):
            y["권고"] = REC_SPLIT
            y["이유"] = (f"{len(recs)}번 판정 가운데 {len(outs)}번은 제외 후보, {len(recs) - len(outs)}번은 그 밖 — 자동으로 넣지도 빼지도 않음. 갈린 신호: "
                        + (", ".join(f"{d['신호']} {d['이름']}({'/'.join(map(str, d['판정들']))})" for d in diff) or "신호 판정은 같고 근거 대조 결과가 달라짐"))
            y["갈린 신호"] = diff
            y["물을 것"] = [f"{d['신호']} {d['이름']}: {SIGNALS[d['신호']]['묻는 것']} — 회차별 근거 문장을 원문에서 확인" for d in diff] or ["회차별 근거 문장을 원문에서 확인"]
            split.append(n)
        elif len(set(recs)) == 1 and diff:
            y["갈린 신호"] = diff                          # 권고는 같고 모델이 판정한 참고 신호만 회차마다 다름
        elif len(set(recs)) > 1:
            y["권고"] = "사람 확인"                         # 포함과 사람 확인이 섞임 — 빼는 쪽이 없으므로 사람 확인
            y["이유"] = (f"{len(recs)}번 판정 가운데 포함 {recs.count('포함')}번, 사람 확인 {recs.count('사람 확인')}번 — 빼는 쪽은 없어 사람 확인으로 둠. 갈린 신호: "
                        + (", ".join(f"{d['신호']} {d['이름']}({'/'.join(map(str, d['판정들']))})" for d in diff) or "신호 판정은 같고 근거 대조 결과가 달라짐"))
            y["갈린 신호"] = diff
        if n in lost:
            if y["권고"] == "포함":
                y["권고"] = "사람 확인"                     # 받지 못한 회차가 있으면 포함으로 굳히지 않음
                y["선별에 넘길 값"] = "사람 확인"            # 선별에서도 통과로 굳지 않게 같은 값을 넘김
            y["이유"] = (f"{', '.join(map(str, lost[n]))}번째 회차는 모델 판정을 받지 못해 비교에서 뺌("
                        + (f"남은 {len(ok)}회로 판정" if ok else "받은 회차가 없어 문장 신호는 불명") + ") — " + str(y.get("이유", "")))
            y.setdefault("물을 것", []).append("판정을 받지 못한 회차가 있음 — 같은 후보를 다시 판정하거나 사업 설명 원문을 사람이 확인")
        if y["권고"] == "사람 확인":                      # 회차를 합쳐 사람 확인이 된 곳도 막는 사유가 비지 않게
            bl = list(y.get(BLOCK_KEY) or next((by[i][n][BLOCK_KEY] for i in use if by[i][n].get(BLOCK_KEY)), []))
            if len(set(recs)) > 1 or n in lost:
                bl.append({"사유": "회차별 판정이 다르거나 받지 못함", "상태": BLOCK_JUDGE, "까닭": str(y.get("이유", ""))[:300], "받으면_풀리는_것": "같은 후보를 다시 판정하거나 사업 설명 원문을 사람이 확인"})
            y[BLOCK_KEY] = bl
        rows.append(y)
    order = {"제외 후보": 0, REC_SPLIT: 1, "사람 확인": 2, "포함": 3}
    rows.sort(key=lambda r: order[r["권고"]])
    out["후보별 권고"] = rows
    out["집계"] = {k: sum(r["권고"] == k for r in rows) for k in order if k != REC_SPLIT or split}
    out["묶음 검사"] = _group_checks(tested, [from_profile(c) for c in candidates], rows, decisions)   # 회차를 합친 권고로 다시 셈
    out.pop("판정 실패 후보", None)
    if lost:
        out["판정 실패 후보"] = {"후보": list(lost), "회차": lost, "안내": "이 회차들은 모델 호출이 실패해 저장되지 않았고 판정 갈림으로 세지 않음 — 다시 돌리면 그 회차만 새로 판정해 결과가 달라질 수 있음"}
    out["판정 반복"] = {"횟수": len(runs), "판정 갈림 후보": split, "권고가 한 번이라도 달랐던 후보 수": sum(len(set(r["회차별 권고"]) - {"판정 실패"}) > 1 for r in rows),
                     "안내": "권고를 정하는 신호(품목·거래단계·마케팅·연구개발)는 사실 규칙이 정하므로 회차가 달라도 권고는 같음 — 반복은 모델이 판정하는 참고 신호가 갈리는지 볼 때 씀. "
                           "같은 입력을 회차마다 따로 판정해 저장함(다시 돌리면 회차별 저장분을 그대로 씀). 다수결로 정하지 않음 — 제외와 그 밖이 갈린 후보는 '판정 갈림'으로 두고 "
                           "갈린 신호의 근거 문장을 사람이 원문에서 확인. 선별(계산 MCP tp_comparable_screen)에는 후보별 '선별에 넘길 값'을 qualitative_review 칸에 넣으면 판정 갈림 칸으로 따로 나옴"}
    return out


def review(tested, candidates, judgments=None, rules=None, decisions=None, facts=None):
    if isinstance(candidates, list):
        candidates = [from_profile(c) for c in candidates]
    err = _validate(tested, candidates, rules)
    if err:
        return {"error": err}
    R = {**DEFAULT_RULES, **(rules or {})}
    role = tested.get("role")
    idx = _case_index()
    cand_by = {c["name"]: c for c in candidates}
    relf, rel_dropped = _related_facts(facts, cand_by) if facts is not None else ({}, [])     # 특수관계 금액 — 합산(R5)에 쓰려고 숫자 신호보다 먼저
    rtot = {c["name"]: _rel_total(c, relf.get(c["name"])) for c in candidates}
    numeric = {c["name"]: _numeric(tested, c, R, rtot[c["name"]]) for c in candidates}
    pre = {c["name"]: _funnel_pre(tested, c, numeric[c["name"]]) for c in candidates}
    targets = {c["name"]: ([] if pre[c["name"]]["결과"] == "제외" else _model_targets(tested, c, numeric[c["name"]], role)) for c in candidates}   # 0·1층에서 제외되면 문장 판정을 묻지 않음
    base = {"입력": {"역할": role or "판매·제조(지정 안 함)", "후보 수": len(candidates)},
            "신호 설명": {k: {"이름": SIGNALS[k]["이름"], "묻는 것": SIGNALS[k]["묻는 것"], **({"판정 범위": SIGNALS[k]["판정 범위"]} if SIGNALS[k].get("판정 범위") else {}),
                         "근거 층": {**SIGNALS[k].get("근거 층", {}), "판례": SIGNALS[k]["판례"]}} for k in _signals_for(role)},
            "분석요소 대응": _DATA["분석요소 대응"], "근거 확인": _DATA["근거 확인"],
            "기준값": {**{k: {"값": R[k] if R[k] is not None else "없음(입력할 때만)", "성격": _DATA["숫자 기준"][k]["성격"], "뜻": _DATA["숫자 기준"][k]["뜻"]} for k in DEFAULT_RULES},
                     "특수관계 거래 비중": {"합산 기준": {**{k: _rel.DATA["합산 기준"][k] for k in ("값", "성격", "출처", "왜 합산인가")}, "적용값": R.get("related_total_max")},
                                     "의존 신호": {k: _rel.DATA["의존 신호"][k] for k in ("값", "성격", "출처")},
                                     "참고선": {k: _rel.DATA["참고선"][k] for k in ("값", "성격", "출처")}, "안내": _rel.DATA["숫자 기준 없음"]}}}

    mfx, fdropped, freused, fgot = _model_facts(facts, tested, cand_by)   # 모델이 읽은 사실 — 이번에 받은 것(인용문 대조 통과분)과 같은 원문으로 전에 받아 둔 것
    fact = {c["name"]: (_fact_rules(tested, c, role, numeric[c["name"]], mfx.get(c["name"]), mfx.get(FACT_TESTED)) if pre[c["name"]]["결과"] != "제외" else ({}, [], [])) for c in candidates}
    ask = _fact_request(tested, [c for c in candidates if pre[c["name"]]["결과"] != "제외"], fact, mfx)
    rel_ask = _related_ask([c for c in candidates if pre[c["name"]]["결과"] != "제외"], relf)     # 앞 층에서 제외된 후보에는 묻지 않음
    open_ = {n: [k for k, r in f[0].items() if r.get("미결")] for n, f in fact.items()}       # 규칙이 정하지 못한 신호 — 사용자 쪽 판정이 있으면 받음
    allow = {n: targets[n] + open_[n] for n in targets}
    base["판정 방식"] = ("권고를 정하는 신호(품목·거래단계·마케팅·연구개발)와 사업부문 혼재는 도구가 원문 낱말·공시 숫자에서 뽑은 사실에 규칙을 적용해 정함 — 모델은 이 신호를 판정하지 않으므로 같은 입력이면 결과가 같음. "
                      "문장을 읽어야 알 수 있는 사실(거래단계·직접 제조·광고·연구개발 수행·주된 품목)은 모델(사용자 AI)이 인용문과 함께 facts로 넣으면 도구가 인용문을 원문과 대조해 통과한 것만 규칙에 넣음. "
                      "규칙이 정하지 못한 신호는 불명으로 두고 후보별 '사실'과 물을 것을 냄. 모델(또는 사용자 AI)은 권고에 쓰지 않는 참고 신호(수출 비중·위험·계약·전략)만 판정")
    missed = _missed(tested, candidates, pre, numeric)
    code_check = _code_check(tested, candidates)
    base = {"못 한 검사": missed, **({"업종 코드 점검": code_check} if code_check else {}), **base}
    mode = solar.mode()
    if judgments is None and facts is None and mode == "host_ai" and any(allow.values()):
        return {**base, "mode": "host_ai", "단계": "1/2 — 사용자 AI가 사실을 뽑아 facts로, 참고 신호 판정을 judgments로 넣어 다시 부르기",
                **({"사실 요청": ask} if ask else {}), **({REL_ASK_KEY: rel_ask} if rel_ask else {}),
                "판정할 신호": allow, "숫자 판정(도구)": {n: v for n, v in numeric.items() if v},
                "사실 규칙 판정(도구)": {n: {k: {x: r[x] for x in ("판정", "이유", "근거 문장") if r.get(x)} for k, r in f[0].items() if not r.get("미결")} for n, f in fact.items() if f[0]},
                **({"도구가 못 정한 핵심 신호": {"후보별": {n: v for n, v in open_.items() if v},
                                          "안내": "이 신호는 도구 규칙으로 정하지 못함 — 사실(후보 원문, tested.product_words 등)을 더 넣어 다시 부르면 도구가 정하고, 사람·사용자 AI가 확인한 판정을 judgments에 넣으면 그것을 쓰되 판정 주체를 표시함"}}
                   if any(open_.values()) else {}),
                "후보 원문": [{"name": c["name"], "description": str(c.get("description", ""))[:1500], "sales_lines": c.get("sales_lines", []), **({"sales_channel": _channel_text(c)} if _channel_text(c) else {})} for c in candidates],
                "판정 형식": _schema(), "판단 안내": _instruction(),
                "주의": "AI 판정과 도구 권고는 검토 보조 — 사람이 승인·수정"}
    dropped, failed, reused = [], {}, set()
    if judgments is not None:
        judged, dropped = _verify(judgments, tested, cand_by, {n: targets[n] + list(fact[n][0]) for n in targets})   # 규칙이 정한 신호의 판정도 받아 두되 쓰지 않고 'AI 판정'으로만 남김
        who = "사용자 AI"
    elif mode == "host_ai":                               # 사실만 받은 호출 — 참고 신호는 판정 없이 둠
        judged, who = {}, "없음(사실만 받음)"
    elif any(targets.values()):
        judged, failed = {}, {}
        todo = [c for c in candidates if targets[c["name"]]]
        store = _facts_load() if _facts_on() else None
        stored_new = False
        for group in SIGNAL_GROUPS:                       # 신호를 한 번에 다 물으면 판정 범위가 섞임(품목에 브랜드·제조를 겹쳐 셈) — 핵심 신호와 나머지를 따로 물음
            tg = {n: [k for k in v if k in group] for n, v in targets.items()}
            gtodo = []
            for c in (c for c in todo if tg[c["name"]]):  # 같은 입력으로 전에 뽑아 둔 것이 있으면 모델을 다시 부르지 않음
                raw = store.get(_fact_key(tested, c, tg[c["name"]], group)) if store is not None else None
                if raw:
                    j, d = _verify({"판정": raw}, tested, cand_by, tg)
                    for n, rows_ in j.items():
                        judged.setdefault(n, {}).update(rows_)
                    dropped += d
                    reused.add(c["name"])
                else:
                    gtodo.append(c)
            for i in range(0, len(gtodo), SOLAR_CHUNK):   # 후보가 많으면 답이 길어져 JSON이 잘림 — 묶음을 작게 나눠 부르고, 실패한 묶음만 불명
                part = gtodo[i:i + SOLAR_CHUNK]
                for attempt in range(2):                  # Solar가 가끔 깨진 JSON을 냄 — 한 번 다시 부름
                    try:
                        raw = solar.chat_json(_prompt(tested, part, tg, group), max_tokens=SOLAR_MAX_TOKENS)
                        j, d = _verify(raw, tested, cand_by, tg)
                        for n, rows_ in j.items():
                            judged.setdefault(n, {}).update(rows_)
                        dropped += d
                        for c in part:
                            failed.pop((c["name"], group), None)
                            mine = [r for r in (raw.get("판정", []) if isinstance(raw, dict) else []) if isinstance(r, dict) and r.get("후보") == c["name"]]
                            if store is not None and mine:
                                store[_fact_key(tested, c, tg[c["name"]], group)] = mine
                                stored_new = True
                        break
                    except Exception as e:
                        for c in part:
                            failed[(c["name"], group)] = f"{type(e).__name__}: {_mask_oc(str(e))[:120]}"
        if store is not None and stored_new:
            _facts_save(store)
        failed = {n: msg for (n, _g), msg in failed.items()}
        if failed and len(failed) == len(todo):
            return {"error": f"Solar 판정 실패(후보 {len(failed)}개 모두): {next(iter(failed.values()))} — Solar 설정을 빼면 사용자 AI가 판정하는 방식(host_ai)으로 돌아감"}
        who = solar.where()
    else:
        judged, who = {}, "없음(숫자만)"

    results = []
    for c in candidates:
        n = c["name"]
        rows = {**numeric[n], **judged.get(n, {})}
        for k in targets[n]:
            rows.setdefault(k, {"판정": "불명", "이유": f"Solar 판정 실패 — {failed[n]}" if n in failed else "판정이 오지 않음",
                                "근거 문장": "", "원문 확인": "판정 없음", "확신도": "낮음", "판정 주체": "없음"})
        frows, facts_, clash = fact[n]
        for k, cr in frows.items():                      # 사실 규칙이 정한 신호는 규칙이 앞섬 — 못 정한 신호만 사용자 쪽 판정을 받음
            j_ = judged.get(n, {}).get(k)
            if cr.get("미결") and j_ and j_["판정"] != "불명":   # 사용자 쪽 판정이 불명(근거를 못 대 낮춰진 것 포함)이면 규칙의 '못 정함'을 그대로 둠 — 품목을 모른 채 포함으로 가지 않게
                rows[k] = {**j_, **({"사실": cr["사실"]} if "사실" in cr else {}), "도구 규칙": cr["이유"][:200]}
            else:
                keep = {x: j_[x] for x in ("원문 확인", "AI 원래 판정") if cr.get("미결") and j_ and x in j_}   # 낮춰진 사용자 판정의 사유는 남김
                rows[k] = {**{x: v for x, v in cr.items() if x != "미결"}, **keep, **({"AI 판정": j_["판정"]} if j_ else {})}
        r2 = rows.get("R2", {})
        f2 = r2.get("사실") or {}
        if (r2.get("판정") == "다름" and "AI" in str(r2.get("판정 주체", "")) and f2.get("후보 제조") == f2.get("분석대상 제조")
                and f2.get("후보 제조") in ("안 함", "직접 제조") and not _R2_CHANNEL.search(_cand_text(c))):
            rows["R2"] = {**r2, "판정": "불명", "확신도": "낮음", "AI 판정": "다름",
                          "이유": f"제조 여부는 후보·분석대상 모두 '{f2.get('후보 제조')}'(도구 확인)이고 후보 원문에 거래단계·판매채널 서술이 없음 — AI 이유: " + str(r2.get("이유", ""))[:120],
                          "원문 확인": "후보 원문에 거래단계·판매채널 서술 없음 — 불명으로 낮춤"}
        r4 = rows.get("R4", {})
        if "R4" in frows and r4.get("판정") == "다름" and "AI" in str(r4.get("판정 주체", "")):
            if not _R4_EVID.search(_R4_OTHERS.sub(" ", _cand_text(c))):   # 근거 인용은 실행마다 다르게 고름 — 후보 원문 전체로 봄
                rows["R4"] = {**r4, "판정": "불명", "확신도": "낮음", "AI 판정": "다름",
                              "이유": "후보 원문에 연구개발·자체 브랜드 서술이 없음(제조·판매업 영위나 남의 브랜드 상품 판매만으로 추정하지 않음) — AI 이유: " + str(r4.get("이유", ""))[:120],
                              "원문 확인": "후보 원문에 연구개발·브랜드 서술 없음 — 불명으로 낮춤"}
        if "R2" in rows and any(x.get("종류") == "사실 갈림" and x.get("항목") == "거래단계" and x.get("대상") == n for x in clash):
            rows["R2"] = {**rows["R2"], "거래단계 사실 갈림": True}
        rec, why = _recommend(rows, pre[n])
        if pre[n].get("못 함") and rec != "제외 후보":     # 못 한 검사를 통과로 읽지 않게 이유에 남김 — 선별(tp_comparable_screen)의 기능 대분류에서 미확인으로 남음
            why += " · " + pre[n]["못 함"] + "(선별에서 미확인으로 남음)"
        more = _more_info(rows, pre[n], rec)
        sig_rows = []
        for k in sorted(rows, key=lambda x: int(x[1:])):
            r = rows[k]
            sig_rows.append({"신호": k, "이름": SIGNALS[k]["이름"], **r, "조정 가능": SIGNALS[k]["조정 가능"],
                             **({"근거": {**SIGNALS[k].get("근거 층", {}), "판례": _cases_for(k, idx)}, "볼 포인트": SIGNALS[k]["볼 포인트"]} if r["판정"] != "가까움" else {})})
        rel = _rel.assess(_num(c.get("related_sales")), _num(c.get("related_purchase")), c.get("company_size"), R.get("related_review"), rtot[n], R.get("related_total_max"))
        results.append({"후보": n, "권고": rec, "이유": why, "확신도": _confidence(rows), "깔때기": pre[n], "신호": sig_rows,
                        **({"사실": facts_} if facts_ else {}), **({"사실 엇갈림": [x for x in clash if x.get("종류") != "사실 갈림"]} if any(x.get("종류") != "사실 갈림" for x in clash) else {}),
                        **({"사실 갈림": [{k_: v_ for k_, v_ in x.items() if k_ != "종류"} for x in clash if x.get("종류") == "사실 갈림"]} if any(x.get("종류") == "사실 갈림" for x in clash) else {}),
                        "특수관계 거래 비중": rel,
                        **({REL_KEY: _related_out(c, relf.get(n))} if relf.get(n) else {}),
                        **({"추가 정보 확인 필요": more} if more else {}),
                        **({BLOCK_KEY: _blockers(rows, pre[n], c, tested)} if rec == "사람 확인" else {}),
                        **({R2_MARK_KEY: _r2_marks(rows)} if rec != "제외 후보" and _r2_unconfirmed(rows) else {}),
                        "사람이 볼 것": [f"{s['신호']} {s['이름']}: {s['볼 포인트']}" for s in sig_rows if s["판정"] != "가까움"][:5]})
    order = {"제외 후보": 0, "사람 확인": 1, "포함": 2}
    results.sort(key=lambda r: order[r["권고"]])
    out = {**base, "mode": mode if judgments is None else "host_ai", "판정 주체": who,
           "집계": {k: sum(r["권고"] == k for r in results) for k in order},
           "후보별 권고": results, "묶음 검사": _group_checks(tested, candidates, results, decisions),
           "업종 팩": ({"id": pk["id"], "제품군": pk["제품군"], "업종코드": pk["업종코드"], "출처": pk["출처"]} if (pk := _pack_for(tested))
                     else "없음 — 분석대상 품목에 맞는 업종 팩이 없음. tested.product_words(같은·다른 제품군 낱말)를 넣으면 도구가 품목(R1)을 정하고, 없으면 불명(사람 확인)(지금 팩: " + ", ".join(p["제품군"] for p in PACKS) + ")"),
           "승인 안내": "권고·판정마다 근거 문장과 판례가 붙어 있다 — 사람은 승인하거나 판정·권고를 고쳐 사유를 남긴다. 제외로 확정한 후보와 사유는 decisions로 넘기면 남긴 후보와 같은 잣대인지 대조한다.",
           "계산 다음 단계": ("확정한 후보로 계산 MCP tp_comparable_screen → arm_length_range(정상가격 범위). 선별의 후보 행에 권고는 qualitative_review 칸에, "
                         "사람 확인 후보의 '선별에 넘길 막는 사유'는 review_blockers 칸에 그대로 넣으면 선별이 회사마다 막는 사유 전부와 받으면 풀리는 자료를 보여 줌. "
                         "'회사에 확인할 것'(공시로 확인하지 못한 거래단계 — 막지 않고 표시)은 review_marks 칸에 그대로 넣으면 선별 결과와 회사별 확인 질문지에 실림. "
                         "'선별에 넘길 특수관계 값'의 금액은 후보 행의 related_party_revenue·related_party_purchase·related_party_other_income·related_party_other_expense·related_party_other 열에, data_gaps는 data_gaps 칸에 합쳐 넣고 related_zero_basis(0으로 본 갈래)는 같은 이름 칸에 넣음"),
           "주의": "AI 판정과 도구 권고는 검토 보조 — 정상가격이나 비교가능성을 확정하지 않는다. 판례는 tp_cases.json 본문 대조분, 인용 전에 get_tax_ruling으로 본문 확인"}
    if reused:
        out["판정 재사용"] = {"후보 수": len(reused), "안내": "같은 입력(분석대상 글·후보 원문·판정할 신호·모델)으로 전에 뽑아 둔 모델 추출(판정 초안·이유·근거 문장)을 다시 씀 — 다시 돌려도 결과가 같음. "
                                                    "근거 문장 대조·불명으로 낮추기·원문 낱말 규칙·권고는 저장분에 도구가 매번 다시 적용. 새로 뽑으려면 환경변수 KOREAN_TAX_MCP_TP_FACTS=0"}
    if dropped:
        out["무시한 판정"] = dropped[:20]
    if facts is not None or mfx:
        out["모델이 읽은 사실"] = {"이번에 받은 항목 수(대조 통과)": fgot, "버린 사실": fdropped[:30], "버린 수": len(fdropped), "저장분을 쓴 후보": [n_ for n_ in freused if n_ in mfx][:50],
                             "안내": "인용문이 원문에 글자 그대로 있는 사실만 규칙에 넣음(띄어쓰기·문장부호 차이만 허용) — 대조는 인용문이 원문에 있는지만 보며, 그 문장을 맞게 읽었는지는 후보별 '사실'의 인용문으로 사람이 확인. "
                                   "받은 사실은 같은 원문에 다시 씀. 새로 받으려면 환경변수 KOREAN_TAX_MCP_TP_FACTS=0"}
    if ask:
        out["사실 요청"] = ask
    if rel_ask:
        out[REL_ASK_KEY] = rel_ask
    if rel_dropped:
        out.setdefault("모델이 읽은 사실", {})["버린 특수관계 사실"] = rel_dropped[:30]
    if failed:
        out["판정 실패 후보"] = {"후보": list(failed), "안내": "이 후보들은 문장 신호가 불명으로 남음 — 같은 후보만 다시 부르거나 사용자 AI로 판정(judgments)"}
    if judged:
        out["AI 생성 표시"] = (f"이 결과의 문장 판정은 생성형 AI({who})가 작성했습니다. 근거 문장은 원문과 대조했고, 원문에 없으면 불명으로 낮췄습니다."
                            if judgments is None else "문장 판정은 사용자 AI가 작성했습니다. 근거 문장은 원문과 대조했고, 원문에 없으면 불명으로 낮췄습니다. 사용자에게 보여 줄 때 AI 생성임을 표시하세요.")
    return out
