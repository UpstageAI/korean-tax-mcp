"""공시 숫자와 확인된 사실로 핵심 신호를 판정하는 규칙."""

import re

from .candidates import (
    MAJOR,
    SEGMENT_WORDS,
    _R4_OTHERS,
    _cand_major,
    _cand_mfg,
    _cand_text,
    _channel_text,
    _related,
    _snip,
)
from .facts import FACT_TESTED, FACT_WHO, _truthy
from .judgments import TESTED_TEXT_KEYS
from .products import (
    R1_GENERAL_RULE,
    R1_NO_WORDS,
    _R1_HOLDING,
    _cand_product,
    _find_word,
    _pack_for,
    _r1_general,
)
from .signals import FACT_SIGNALS, _num, _signals_for


# ── 사실 규칙(2026-12-25) ─────────────────────────────────────────────────────────────────────────────
# 권고를 정하는 핵심 신호(R1~R4)와 사업부문 혼재(R12)는 모델이 판정하지 않는다. 도구가 후보 원문과 공시 숫자에서 사실을 뽑고(값마다 출처),
# 같음·다름은 아래 규칙이 정한다 — 같은 입력이면 처음 돌릴 때도 결과가 같다. 규칙이 정하지 못하면 '불명'으로 두고 사실과 물을 것을 낸다.
# 그 신호의 판정을 사용자 쪽(사람·사용자 AI)이 judgments로 넣으면 그것을 쓰되 판정 주체를 표시한다 — 규칙이 정한 신호는 규칙이 앞선다.
# 낱말 목록은 법령·지침에 근거가 없는 도구의 목록이므로 걸린 문장을 늘 함께 보여 준다. 신호 자체의 근거(시행규칙 제6조·OECD 지침)는 신호 설명의 '근거 층'.


WORDS_BASIS = "낱말 목록: 근거 못 찾음(법령·지침에 낱말 기준 없음 — 도구가 정한 목록이라 걸린 문장을 함께 보여 줌)"
# 무엇을 보는지는 원문에 있음(2026-12-25 원문 확인) — 낱말 목록만 도구의 것
BASIS_STAGE = "보는 것의 근거: 시행규칙 제6조①6호(도매ㆍ소매 등 거래단계)·제6조①2호(제조 등 핵심 기능)·OECD 지침 1.130(the level of the market, e.g. retail or wholesale)"
BASIS_FUNC = "보는 것의 근거: 시행규칙 제6조①2호(연구ㆍ개발, 마케팅, 광고 등 수행하고 있는 핵심 기능)"
# 거래단계(누구에게 어떻게 파는가)는 도구가 문장을 읽어 정하지 않는다 — 부정·복합어·사들이는 말을 낱말로 가를 수 없다. 관련 문장을 골라 보여 주고 불명으로 둔다(고르는 말은 판정에 쓰지 않음).
_STAGE_KEY = ("다단계", "소매", "2차 도매")          # 이 가운데 하나라도 한쪽에만 있으면 거래단계가 다름(도매끼리는 같음)
_STAGE_CUE = re.compile(r"판매|공급|납품|유통|도매|소매|대리점|고객|소비자|거래처|채널|경로|매출처|직영|가맹|온라인|쇼핑")


_NEG = r"(?![^.]{0,15}(?:없|않|아니))"
_R3_OWN = re.compile(r"(?:광고|마케팅|판촉|프로모션|홍보)[^.]{0,30}(?:직접|자체|집행|기획)" + _NEG + r"|(?:직접|자체)[^.]{0,20}(?:광고|마케팅|판촉|프로모션)" + _NEG)
_R3_HQ = re.compile(r"(?:마케팅|광고)[^.]{0,25}본사|본사[^.]{0,15}(?:마케팅|광고)")
_R4_OWN = re.compile(r"(?:기업\s*부설\s*연구소|연구소|연구\s*개발|자체\s*개발|자체\s*브랜드|자사\s*브랜드|특허|R&D)" + _NEG, re.I)
_R4_NONE = re.compile(r"(?:연구\s*개발|브랜드|무형자산)[^.,]{0,10}없")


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
