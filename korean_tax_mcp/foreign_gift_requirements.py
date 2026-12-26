"""국외 증여 증여세 과세특례 요건 판정 — 국제조세조정에 관한 법률 제35조(2020년까지 구 제21조).

대조한 조문(법제처 연혁본, 2026-12-26):
- 제35조 — 2021.1.1. 시행본(법률 제17651호 전부개정), 2022.6.1.·2023.6.1.(조회 기준일)에 시행 중이던 본, 2026.12.24.·2027.1.1. 저장본: 제1항~제3항 문언이 모두 같음.
  제6항(준용 조문)만 <개정 2023.12.31>로 '제53조부터 제58조까지' → '제53조, 제54조부터 제58조까지'(혼인·출산공제 제53조의2 준용 안 함 — 세액 계산 쪽 일).
- 구 제21조 — 2020.1.1. 시행본: 요건이 같은 문언(제1항 본문·단서, 제5항 비영리법인). 제1항 마지막 개정 표시 2016.12.20.
- 법률 제19191호(2022.12.31.) 부칙: 제35조 적용례 없음(조회 결과 확인).
- 상속세 및 증여세법 제2조제8호·제9호, 제4조의2제1항(2026.12.24. 저장본) — 수증자 기준 과세 범위(거주자 수증자 전부, 비거주자 수증자 국내 재산).
요건은 증여일로 가른다. 세액은 계산 MCP foreign_gift_tax(2023~2027 증여분), 비거주자 수증자의 국내 재산은 nonresident_inheritance_gift.
"""
from datetime import date

from .rows import row as _j

LAW = "국제조세조정에 관한 법률"
GIFT = "상속세 및 증여세법"
NEW_ARTICLE = date(2021, 1, 1)     # 법률 제17651호 전부개정 — 구 제21조가 제35조로
VERIFIED_FROM = date(2020, 1, 1)   # 구 제21조 2020.1.1. 시행본부터 원문 대조
ASSUMED_FROM = date(2017, 1, 1)    # 구 제21조 제1항 마지막 개정 표시(2016.12.20.) — 2017~2019 증여분은 같은 문언으로 봄(추정)
CALC_FROM = date(2023, 1, 1)       # 계산 MCP foreign_gift_tax가 계산하는 증여일
LAST = date(2027, 12, 31)          # 대조한 시행본(2027.1.1.)의 끝
RELATIONS = ("배우자", "직계존속", "직계비속", "기타친족", "기타")   # 계산 MCP foreign_gift_tax·nonresident_inheritance_gift의 relation 값 그대로

ADDENDA = [
    {"부칙": "법률 제17651호(2020.12.22.) 국제조세조정에 관한 법률 전부개정", "기준": "2021.1.1. 이후", "내용": "구 제21조가 제35조로 — 요건 문언은 같음(제1항 용어 정의 신설, 비영리법인 포함은 구 제21조제5항에서 옮김)"},
    {"부칙": "2023.12.31. 개정 — 제35조제6항(개정 표시 <개정 2023.12.31>)", "기준": "그 개정의 시행일(부칙은 이 도구가 대조하지 않음 — 요건과 무관)",
     "내용": "준용 조문에서 상증법 제53조의2(혼인·출산 증여재산공제) 제외 — 요건은 그대로, 세액은 계산 MCP foreign_gift_tax"},
]
VERIFIED = [
    f"{LAW} 제35조 — 2021.1.1. 시행본, 2022.6.1.·2023.6.1.(조회 기준일)에 시행 중이던 본(조회), 2026.12.24.·2027.1.1. 시행본(저장본) — 제1항~제3항 같은 문언",
    f"구 {LAW} 제21조 — 2020.1.1. 시행본(조회)",
    "법률 제19191호(2022.12.31.) 부칙 — 제35조 적용례 없음",
    f"{GIFT} 제2조제1호·제8호·제9호, 제4조의2제1항·제6항 — 2026.12.24. 시행본(저장본)",
]
LIMITS = [
    "증여자·수증자가 거주자인지(상증법 제2조제8호: 국내에 주소를 두거나 183일 이상 거소를 둔 사람, 판정은 그 시행령)는 넣은 값을 쓴다 — residency_check는 소득세법 기준이라 참고만",
    "특수관계인(국세기본법 제2조제20호) 여부와 외국 증여세 부과 여부는 넣은 값을 쓴다",
    "재산이 국외에 있는지(재산 소재지)는 넣은 값을 쓴다 — 예금·주식 등은 상증법 제5조 소재지 규정으로 확인",
    "2017.1.1.~2019.12.31. 증여분은 구 제21조 2020.1.1. 시행본 문언으로 본다(제1항 마지막 개정 표시 2016.12.20. — 그 사이 시행본은 대조하지 않음, 추정). 2017.1.1. 전 증여분은 판정하지 않는다",
    "세액·외국납부세액공제·신고기한은 계산하지 않는다 — 계산 MCP foreign_gift_tax(2023.1.1.~2027.12.31. 증여분)",
]


def _d(s, name):
    try:
        return date.fromisoformat(str(s)[:10])
    except (TypeError, ValueError):
        raise ValueError(f"{name}는 YYYY-MM-DD")


def _art(d):
    return f"{LAW} 제35조" if d >= NEW_ARTICLE else f"구 {LAW} 제21조"


def _para(d, new, old):
    return f"{_art(d)}{new if d >= NEW_ARTICLE else old}"


def guide(gift_date=None, donor_resident=None, recipient_resident=None, property_abroad=None, effective_on_death=None,
          related_party=None, foreign_gift_tax_imposed=None, relation=None, recipient_minor=None, generation_skip=None,
          gift_value=None, foreign_tax_paid=None, foreign_tax_base=None):
    if gift_date is None:
        return {"요건": [f"{LAW} 제35조제2항: 거주자가 비거주자에게 국외에 있는 재산을 증여(사인증여 제외)하면 증여자가 증여세 납부",
                       "제35조제3항(면제): 수증자가 증여자의 특수관계인(국세기본법 제2조제20호)이 아니고, 그 재산에 외국 법령으로 증여세(같은 성질의 조세 포함, 세액 면제 포함)가 부과되면 면제",
                       "제35조제1항: 거주자·비거주자는 상증법 제2조제8호, 국내에 본점·주된 사무소가 있는 비영리법인은 거주자·없는 비영리법인은 비거주자"],
                "다른 경로": {"수증자가 거주자": f"{GIFT} 제4조의2제1항제1호 — 수증자가 모든 증여재산에 증여세(계산 MCP gift_tax)",
                          "수증자가 비거주자·국내 재산": f"{GIFT} 제4조의2제1항제2호 — 수증자가 국내 재산에 증여세(계산 MCP nonresident_inheritance_gift kind='증여')"},
                "부칙별 적용 시점": ADDENDA, "안내": "gift_date와 donor_resident·recipient_resident·property_abroad를 넣으면 요건별 판정과 계산 MCP 인자를 돌려줍니다.",
                "다음 단계": ["증여일과 증여자·수증자 거주 여부, 재산 소재지를 넣어 다시 부름"], "한계": LIMITS, "확인 시행본": VERIFIED}
    try:
        d = _d(gift_date, "gift_date")
        if d > LAST:
            raise ValueError("gift_date는 2027-12-31까지 — 2027.1.1. 시행본까지만 대조")
        if relation is not None and relation not in RELATIONS:
            raise ValueError(f"relation은 {'|'.join(RELATIONS)}")
        for k, v in (("gift_value", gift_value), ("foreign_tax_paid", foreign_tax_paid), ("foreign_tax_base", foreign_tax_base)):
            if v is not None and int(v) < 0:
                raise ValueError(f"{k}는 0 이상(원)")
    except ValueError as e:
        return {"error": "입력 확인 필요", "문제": [str(e)]}
    if d < ASSUMED_FROM:
        return {"error": "입력 확인 필요", "문제": [f"gift_date {d} — 2017.1.1. 전 증여분은 구 {LAW} 제21조 그 시행본을 대조하지 않아 판정하지 않음 "
                                               f"(law_article(law_name='{LAW}', article='제21조', as_of='{d:%Y%m%d}'))"]}

    J, check = [], []
    if d < VERIFIED_FROM:
        check.append(f"{d.year}년 증여분 — 구 제21조 2020.1.1. 시행본 문언으로 봄(제1항 마지막 개정 표시 2016.12.20., 그 사이 시행본 미대조 — 추정)")
    J.append(_j("적용 조문", "해당", f"증여일 {d} — " + ("제35조(2021.1.1. 전부개정 이후)" if d >= NEW_ARTICLE else "구 제21조(2020.12.31.까지)"),
                _art(d)))

    def yn(v, yes, no, item, basis, ask):
        if v is None:
            J.append(_j(item, "확인 필요", ask, basis))
            check.append(ask)
            return None
        J.append(_j(item, "충족" if v else "미충족", yes if v else no, basis))
        return bool(v)

    req_basis = _para(d, "제2항", "제1항 본문")
    r1 = yn(donor_resident, "증여자가 거주자(넣은 값)", "증여자가 비거주자(넣은 값)", "증여자가 거주자",
            f"{req_basis}, {_para(d, '제1항제1호', '제5항')}, {GIFT} 제2조제8호",
            "증여자가 증여일 현재 거주자인지(donor_resident) — 국내 주소 또는 183일 이상 거소, 국내에 본점·주된 사무소가 있는 비영리법인 포함")
    r2 = yn(None if recipient_resident is None else not recipient_resident, "수증자가 비거주자(넣은 값)", "수증자가 거주자(넣은 값)", "수증자가 비거주자",
            f"{req_basis}, {_para(d, '제1항제2호', '제5항')}, {GIFT} 제2조제8호",
            "수증자가 증여일 현재 비거주자인지(recipient_resident) — 국내에 본점·주된 사무소가 없는 비영리법인 포함")
    r3 = yn(property_abroad, "증여재산이 국외에 있음(넣은 값)", "증여재산이 국내에 있음(넣은 값)", "국외에 있는 재산", req_basis,
            "증여재산이 국외에 있는지(property_abroad) — 소재지는 상증법 제5조로 확인")
    r4 = yn(None if effective_on_death is None else not effective_on_death, "증여자의 사망으로 효력이 생기는 증여(사인증여)가 아님(넣은 값)",
            "사인증여 — 이 특례에서 제외(상속세로 확인)", "사인증여 아님", req_basis, "증여자의 사망으로 효력이 생기는 증여(사인증여)인지(effective_on_death)")

    route = None
    if r4 is False:   # 사인증여는 상속(상증법 제2조제1호나목) — 어느 증여세 경로보다 먼저
        route = (f"사인증여 — 이 특례에서 제외되고, {GIFT} 제2조제1호나목에 따라 상속에 포함되므로 상속세로 확인", None)
    elif r2 is False:
        route = (f"수증자가 거주자 — {GIFT} 제4조의2제1항제1호로 수증자가 모든 증여재산(국외 재산 포함)에 증여세", "계산 MCP gift_tax")
    elif r2 and r3 is False:
        route = (f"수증자가 비거주자·국내 재산 — {GIFT} 제4조의2제1항제2호로 수증자가 국내 재산에 증여세(증여자 연대납세의무는 같은 조 제6항으로 확인)",
                 "계산 MCP nonresident_inheritance_gift")
    elif r1 is False:
        route = ("증여자가 비거주자 — 이 특례 대상 아님(수증자도 비거주자이고 재산이 국외면 국내 증여세 과세 근거를 이 도구는 찾지 않음)", None)
    if route and route[1]:
        check.append(f"{GIFT} 제4조의2는 2026.12.24. 시행본 문언으로 안내함(제1항 개정 표시 2016.12.20.·2018.12.31.) — 증여일 시행본은 "
                     f"law_article(law_name='{GIFT}', article='제4조의2', as_of='{d:%Y%m%d}')로 확인")
        if r4 is None:
            check.append(f"사인증여(증여자의 사망으로 효력이 생기는 증여)면 증여세가 아니라 상속세 — {GIFT} 제2조제1호나목")

    # 면제(제35조제3항, 구 제21조제1항 단서) — 납부의무가 있을 때만
    exempt = None
    ex_basis = _para(d, "제3항", "제1항 단서")
    if not route:
        a = yn(None if related_party is None else not related_party, "수증자가 증여자의 특수관계인이 아님(넣은 값)", "수증자가 증여자의 특수관계인(넣은 값)",
               "면제 ① 특수관계인 아님", f"{ex_basis}{'제1호' if d >= NEW_ARTICLE else ''}, 국세기본법 제2조제20호",
               "수증자가 증여자의 특수관계인(국세기본법 제2조제20호)인지(related_party) — 아니면 면제 요건 ①")
        b = yn(foreign_gift_tax_imposed, "그 재산에 외국 법령으로 증여세(같은 성질의 조세 포함, 세액 면제 포함)가 부과됨(넣은 값)",
               "외국 증여세가 부과되지 않음(넣은 값)", "면제 ② 외국 증여세 부과", f"{ex_basis}{'제2호' if d >= NEW_ARTICLE else ''}",
               "그 재산에 외국 법령으로 증여세(실질적으로 같은 성질의 조세 포함, 세액을 면제받은 경우 포함)가 부과되는지(foreign_gift_tax_imposed)")
        exempt = (a and b) if (a is not None and b is not None) else (False if (a is False or b is False) else None)

    vals = [r1, r2, r3, r4]
    if route:
        concl = "이 특례 대상 아님 — " + route[0]
    elif None in vals:
        concl = "확인 필요 — 아래 사항을 채우면 다시 판정"
    elif exempt is True:
        concl = f"납세의무 면제({ex_basis}) — 특수관계인이 아니고 외국 증여세가 부과됨"
    elif exempt is False:
        concl = f"증여자에게 증여세 납부의무 있음({req_basis}) — 면제 요건 미충족, " + ("계산 MCP foreign_gift_tax로 세액" if d >= CALC_FROM else "세액은 그해 시행본으로 따로(계산 MCP는 2023년 증여분부터)")
    else:
        concl = f"증여자에게 증여세 납부의무 있음({req_basis}) — 면제({ex_basis}) 여부 확인 필요"

    nxt = None
    if route and route[1] == "계산 MCP nonresident_inheritance_gift":
        args = {"kind": "증여", "event_date": d.isoformat()} | ({"relation": relation} if relation else {}) | \
               ({"recipient_minor": bool(recipient_minor)} if recipient_minor is not None else {}) | \
               ({"generation_skip": bool(generation_skip)} if generation_skip is not None else {}) | ({"value": int(gift_value)} if gift_value is not None else {})
        nxt = {"도구": route[1], "인자": args, "채울 인자": [] if gift_value is not None else ["value(국내에 있는 증여재산가액, 원)"]}
    elif route and route[1] == "계산 MCP gift_tax":
        nxt = {"도구": route[1], "안내": "거주자 수증자의 증여세 — 인자는 계산 MCP gift_tax 설명으로"}
    elif not route and None not in vals and exempt is not True:
        if d < CALC_FROM:
            check.append(f"계산 MCP foreign_gift_tax는 2023.1.1. 이후 증여분만 계산 — {d.year}년 증여분 세액은 그해 시행본(⑥ 준용 조문)으로 따로 확인")
        else:
            args = {"gift_date": d.isoformat()}
            if exempt is not None:
                args["exempt"] = bool(exempt)
            for k, v in (("relation", relation), ("recipient_minor", recipient_minor), ("generation_skip", generation_skip)):
                if v is not None:
                    args[k] = v if k == "relation" else bool(v)
            for k, v in (("gift_value", gift_value), ("foreign_tax_paid", foreign_tax_paid), ("foreign_tax_base", foreign_tax_base)):
                if v is not None:
                    args[k] = int(v)
            fill = [k for k in ("gift_value",) if k not in args]
            if foreign_gift_tax_imposed and "foreign_tax_paid" not in args:
                fill += ["foreign_tax_paid(외국에 실제 낸 증여세, 원화·가산세 제외)", "foreign_tax_base(외국 법령에 따른 과세표준, 원화)"]
            if foreign_tax_paid and not foreign_tax_base:
                fill.append("foreign_tax_base(foreign_tax_paid를 넣으면 필수 — 공제한도 계산)")
            nxt = {"도구": "계산 MCP foreign_gift_tax", "인자": args, "채울 인자": fill,
                   "기본값으로 계산되는 칸": [x for x, k in (("relation='기타'", "relation"), ("exempt=false", "exempt"),
                                                    ("recipient_minor=false", "recipient_minor"), ("generation_skip=false", "generation_skip")) if k not in args]}
            if exempt is None:
                check.append("면제 요건을 정하지 않으면 계산 MCP foreign_gift_tax는 exempt=false(면제 아님)로 계산함")

    out = {"증여일": d.isoformat(), "적용 기준": "증여일로 시행본을 고른다", "결론": concl, "판정": J, "확인 필요": check}
    if nxt:
        out["계산 다음 단계"] = nxt
    out |= {"다음 단계": [f"원문: law_article(law_name='{LAW}', article='{'제35조' if d >= NEW_ARTICLE else '제21조'}', as_of='{d:%Y%m%d}')",
                       f"과세 범위: law_article(law_name='{GIFT}', article='제4조의2', as_of='{d:%Y%m%d}')",
                       "특수관계인: law_article(law_name='국세기본법', article='제2조', as_of=증여일) 제20호",
                       "세액: 계산 MCP foreign_gift_tax(국외 증여) · nonresident_inheritance_gift(비거주자 수증자 국내 재산) · gift_tax(거주자 수증자)"],
            "부칙별 적용 시점": ADDENDA, "한계": LIMITS, "확인 시행본": VERIFIED}
    return out
