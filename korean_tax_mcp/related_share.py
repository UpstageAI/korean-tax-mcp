"""비교대상 후보의 특수관계 거래 비중 신호 — 숫자는 data/related_share.json 한 곳. Claude 작성(2026-11-23, 2026-12-26 고침).

transfer_pricing_guide(계산 MCP로 넘길 related_total_max·control_dependence)와 tp_comparability_review(R5)가 같은 값을 읽는다.
비중은 늘 숫자로 보여 준다. 2026-12-26 결정: 독립성 판정은 특수관계 수익·비용 합산 ÷ 매출 25%(해외 통례 — 법령 기준 아님) — 검토 도구는 사람 확인,
선별(계산 MCP S9c)은 기본 제외(사유와 함께 되살릴 수 있게). 한쪽 50%(시행령 제2조②3호 다목)는 실질 지배 신호로 표시만,
참고선(상증법 정상거래비율 — 목적이 다른 증여의제 규정)도 표시만.
"""
import json
import os

_PATH = os.path.join(os.path.dirname(__file__), "data", "related_share.json")
with open(_PATH, encoding="utf-8") as _f:
    DATA = json.load(_f)

DEPENDENCE = DATA["의존 신호"]["값"]
TOTAL = DATA["합산 기준"]["값"]
REFERENCE = DATA["참고선"]["값"]
SIZES = tuple(DATA["규모"])


def _pct(x):
    return f"{x:.1%}"


def reference_line(size=None):
    """규모 → (선, 규모 설명). 모르면 일반 30%."""
    key = DATA["규모"].get(size) if size else None
    if key is None:
        return REFERENCE["일반"], f"규모 모름 — 일반 {REFERENCE['일반']:.0%}로 표시(중견 {REFERENCE['중견']:.0%}, 중소 {REFERENCE['중소']:.0%})"
    note = f"{size} — {REFERENCE[key]:.0%}"
    if size == "대":
        note += " · " + DATA["참고선"]["대기업 보조선"]
    return REFERENCE[key], note


def assess(sales=None, purchase=None, size=None, review=None, total=None, total_max=TOTAL):
    """특수관계 매출·매입 비중(0~1, 없으면 None) → 숫자·합산 기준·실질 지배 신호·참고선. review는 사용자 검토선(선택, 기본값 없음).
    total은 합산(tp_review._rel_total) — {합산, 매출 쪽, 비용 쪽, 방향 모름, 빠진 갈래}, 없으면 매출 쪽 비율만 아는 것으로 본다."""
    shares = {"특수관계 매출 비중": sales, "특수관계 매입 비중": purchase}
    have = [x for x in (sales, purchase) if x is not None]
    hi = max(have) if have else None
    t = total or {"합산": sales, "매출 쪽": sales, "비용 쪽": None, "방향 모름": None,
                  "빠진 갈래": (["특수관계 매출"] if sales is None else []) + ["특수관계 매입(÷ 매출)", "그 밖의 수익·비용"]}
    lb = t.get("합산")
    over = None if total_max is None or lb is None else lb >= total_max
    comb = {"기준": total_max if total_max is not None else "꺼짐", "합산": None if lb is None else round(lb, 4),
            **{k: (None if t.get(k) is None else round(t[k], 4)) for k in ("매출 쪽", "비용 쪽", "방향 모름")},
            "빠진 갈래": t.get("빠진 갈래") or [],
            "해당": True if over else (False if over is False and not t.get("빠진 갈래") else None),
            "성격": DATA["합산 기준"]["성격"] if total_max == TOTAL else "사용자 입력", "출처": DATA["합산 기준"]["출처"], "예로 확인한 사건": DATA["합산 기준"]["예로 확인한 사건"]}
    if over:
        comb["처리"] = "검토 도구는 사람 확인 · 선별(계산 MCP tp_comparable_screen S9c)은 기본 제외 — 해외 통례를 따른 선(법령 기준 아님), 사유와 함께 되살릴 수 있음"
    elif comb["빠진 갈래"] and lb is not None and total_max is not None:
        comb["처리"] = f"아는 것만 더하면 {lb:.1%}(기준 {total_max:.0%} 미만) — 빠진 갈래({', '.join(comb['빠진 갈래'])})를 알기 전에는 독립성 확인 못 함"
    line = review if review is not None else DEPENDENCE
    dep = {"기준": line, "해당": None if hi is None else hi >= line}
    if review is None:
        dep.update({"성격": DATA["의존 신호"]["성격"], "출처": DATA["의존 신호"]["출처"]})
        if dep["해당"]:
            dep["처리"] = "실질 지배 신호 — 표시만(검토 도구는 사람 확인). 선별의 기본 판정은 합산 기준"
    else:
        dep.update({"성격": "사용자 입력", "출처": f"사용자 검토선 {review:g} — {DATA['숫자 기준 없음']}", "법정 준용 기준(참고)": DEPENDENCE})
    ref, size_note = reference_line(size)
    out = {**{k: (round(v, 4) if v is not None else "자료 없음") for k, v in shares.items()},
           "합산 기준": comb,
           "의존 신호": dep,
           "참고선": {"선": ref, "규모": size_note, "초과": None if sales is None else sales > ref,
                    "성격": DATA["참고선"]["성격"], "출처": DATA["참고선"]["출처"]},
           "안내": DATA["숫자 기준 없음"]}
    return out


def summary(sales=None, purchase=None):
    """사람이 읽을 한 줄 — 비중 숫자."""
    parts = [f"{n} {_pct(v)}" for n, v in (("특수관계 매출", sales), ("특수관계 매입", purchase)) if v is not None]
    return ", ".join(parts) if parts else "특수관계 매출·매입 비중 자료 없음"
