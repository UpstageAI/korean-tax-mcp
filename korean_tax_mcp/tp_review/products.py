"""업종별 품목 사전과 공시 품목 대조."""

import json
import os
import re

from .candidates import _cand_text, _snip


# R1 취급 품목 — 제품군을 원문 낱말로 도구가 먼저 정함(2026-11-18 결정). 6번 판정에서 R1이 갈린 28곳 중 약 25곳은
# 모델이 제조·ODM·자체 브랜드를 품목에 끌어들이거나('다름') '화장품'이라고만 적혀 세부를 몰라 '불명'으로 흔들렸음 — 판정 범위 밖.
# 업종 팩(2026-11-19 결정: 업종별 지식은 깔때기 3·4층에만) — data/tp_packs/*.json. 분석대상 품목·설명에 같은 제품군 낱말이 처음 걸리는 팩을 씀.
# 화장품은 후보 원문 실측으로 손으로 만든 목록, 컴퓨터는 한국표준산업분류 해설서 예시 품목에서 만든 목록(bench_ksic/make_pack.py).
_PACK_ORDER = ("cosmetics", "computer", "pharma")
_PACK_DIR = os.path.join(os.path.dirname(os.path.dirname(__file__)), "data", "tp_packs")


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
