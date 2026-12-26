"""판정 신호, 입력 검사와 숫자 기준."""

import json
import os
import re

from .. import related_share as _rel, tp_report as _tp


_DATA_PATH = os.path.join(os.path.dirname(os.path.dirname(__file__)), "data", "tp_review_signals.json")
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


_TESTED_KEYS = ("role", "function", "limited_risk", "products", "channel", "description", "product_words", "advert", "rnd", "related", "sales", "export", "inv")
_CAND_KEYS = ("name", "sources", "related_note", "related_amounts", "product_rows", "description", "sales_lines", "advert", "rnd", "related_sales", "related_purchase", "sales", "export", "inv", "calc", "production", "mix", "goods_merch_ratio", "industry_code", "sales_channel",
              "company_size")
_RATIO_KEYS = ("advert", "rnd", "related", "related_sales", "related_purchase", "sales", "export", "inv")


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


FACT_SIGNALS = ("R1", "R2", "R3", "R4", "R12")


FACT_QUOTE_MIN = 8        # 이보다 짧은 인용문은 어디에나 있을 수 있어 대조가 되지 않음(띄어쓰기·문장부호를 뺀 글자 수)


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
