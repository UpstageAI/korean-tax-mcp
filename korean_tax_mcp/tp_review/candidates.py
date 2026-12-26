"""후보 프로필, 공시 본문과 기능 분류."""

import re

from .signals import SIGNALS, _norm, _num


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


RISK_WORDS = re.compile(r"재고|반품|가격\s*변동|채권|대손|위험|리스크|보증|위탁|손실|클레임")    # R15 '다름·가까움'은 후보 근거에 이런 위험 서술이 있을 때만(2026-11-18 결정)
SEGMENT_WORDS = re.compile(r"부문|임대업|임대\s*사업|지주|[가-힣]+사업\s*(?:과|및|,|·)\s*[가-힣]+사업")  # R12 — 다른 사업·부문 서술이 보이면 모델 판정을 그대로 둠


_SENT_END = re.compile(r"(?<!\d)\.(?=\s|$)\s*|[。\n]")     # 문장 끝 — 소수점('0.5%')·날짜('2001. 3. 2.')·주소('www.a.kr') 안의 점에서는 자르지 않음


def _related(text, pat, limit=8):
    """pat에 걸리는 문장 — 사람·사용자 AI가 읽을 문장을 고르는 데만 씀. 반환 (문장 목록, 다 보여 주지 못한 문장 수)."""
    hit = [x.strip() for x in _SENT_END.split(str(text or "")) if x.strip() and pat.search(x)]
    return [x[:200] for x in hit[:limit]], max(0, len(hit) - limit)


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
