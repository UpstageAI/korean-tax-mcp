"""모델에 요청할 사실, 인용문 확인과 회차별 대조."""

import re

from .candidates import _SENT_END, _cand_text, _channel_text
from .judgments import TESTED_TEXT_KEYS
from .products import _pack_for, _rows
from .related import REL_ITEMS, REL_OTHER
from .signals import FACT_QUOTE_MIN, _norm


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
