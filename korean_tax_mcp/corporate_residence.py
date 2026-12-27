"""내국법인·외국법인 판정 안내 — 법인세법의 정의(본점·주사무소·사업의 실질적 관리장소)에 사실을 대어 본다.

대조한 조문(법제처 연혁본, 2026-12-25): 법인세법 제1조제1호·제3호(2018.11.1. 시행본), 제2조제1호·제3호(2019.1.1.·2026.7.1. 시행본),
법인세법 시행령 제1조제2항(2018 연말 시행본)·제2조제2항(2026.12.3. 시행본), 법인세법 제3조제1항·제4조제1항·제4항(2026.7.1. 시행본),
법인세법 제2조제1항·제3조제1항·제4항(2018.11.1. 시행본 — 납세의무·과세소득의 범위).
2019.1.1. 시행 전부개정으로 정의 조문이 제1조에서 제2조로 옮겨졌고, 시행령의 외국법인 기준 제3호는 2019.2.12. 개정으로 삭제됐고 그 삭제는 2020.1.1. 시행(대통령령 제29529호 부칙 제1조 단서).
실질적 관리장소의 뜻과 고려 사정은 판결 이유에서 읽은 범위만 옮긴다(RULINGS).
"""
from .errors import input_error, out_of_scope
from .rows import row as _j

YEAR_MIN, YEAR_MAX = 2016, 2026
PLACES = ("국내", "국외", "혼재")
FACTORS = (
    ("board_meeting_place", "이사회 등 의사결정기관 회의", "이사회 또는 그에 상당하는 의사결정기관의 회의가 통상 개최되는 장소"),
    ("executive_work_place", "최고경영자·중요 임원 업무", "최고경영자 및 다른 중요 임원들이 통상 업무를 수행하는 장소"),
    ("senior_management_place", "고위 관리자의 일상 관리", "고위 관리자의 일상적 관리가 수행되는 장소"),
    ("accounting_records_place", "회계서류 기록·보관", "회계서류가 일상적으로 기록·보관되는 장소"),
)
ENTITY_CRITERIA = ("설립지 법상 법인격", "유한책임사원만으로 구성", "독립한 권리·의무 주체", "국내 동종 단체가 법인")

VERIFIED = [
    "법인세법 제1조제1호·제3호 — 2016.1.25.·2017.1.1.·2018.11.1. 시행본(세 시행본의 조 전체가 같음)",
    "법인세법 제2조제1호·제3호 — 2019.1.1. 시행본, 2026.7.1. 시행본",
    "법인세법 시행령 제1조제2항 — 2016.11.29.·2017.7.26.·2018.11.1. 시행본(제2항 제1호~제4호가 같음)",
    "법인세법 시행령 제2조제2항 — 2019.2.12. 시행본(제3호 있음)·2026.12.3. 시행본(제3호 삭제), 대통령령 제29529호(2019.2.12.) 부칙 제1조·제2조·제14조",
    "법인세법 제3조제1항, 제4조제1항·제4항 — 2026.7.1. 시행본",
    "법인세법 제2조제1항, 제3조제1항·제3항·제4항 — 2016.1.25.·2017.1.1.·2018.11.1. 시행본(납세의무·과세소득의 범위 — 제3조제1항제4호 미환류소득과 제3항제5호 고정자산 처분 수입의 문언이 2018 시행본에서 달라짐)",
    "법인세법 제4조제1항·제3항·제4항·제5항 — 2026.7.1. 시행본",
]
LIMITS = [
    "실질적 관리장소가 어디인지는 제반 사정을 종합해 사안별로 판단한다 — 이 도구는 넣은 사정이 국내·국외 어느 쪽인지 줄 세울 뿐 종합 판단을 대신하지 않는다",
    "2020~2025 시행본의 정의·과세 범위 조문은 대조하지 않았다(2019.1.1. 시행본과 2026.7.1. 시행본의 정의 문언으로 판정)",
    "영리·비영리는 판정하지 않는다 — 비영리법인이면 과세 범위가 수익사업 소득으로 좁아진다는 것만 효과에 적는다. 2018년까지의 미환류소득(제3조제1항제4호)은 과세 범위 요약에서 다루지 않는다",
    "시행령 제3호(독립한 권리·의무 주체) 삭제는 2020.1.1. 시행(대통령령 제29529호 부칙 제1조 단서) — 2019년까지는 제3호를 기준으로 쓰고, 사업연도가 2020년에 걸치면 확인 필요로 안내한다",
    "조세조약의 거주자 조항(이중거주 법인의 판정 기준)은 판정하지 않는다 — tax_treaty로 확인",
    "실질적 관리장소가 국내여도 그 단체가 법인인지는 입력(foreign_entity_criteria)으로만 보고 따로 판정하지 않는다. 외국단체가 법인이 아닌 경우의 과세(구성원 과세 등)는 다루지 않는다",
]
APPLICATION = ("year는 판정하려는 사업연도 — 2018년까지는 법인세법 제1조, 2019년부터는 제2조(2019.1.1. 시행 전부개정으로 조 번호 이동). "
               "지난 사업연도는 그 사업연도에 시행 중이던 조문으로 본다")
RULINGS = [
    {"문서번호": "서울고등법원-2014-누-3381", "구분": "판례", "일자": "2017.02.07.", "id": "000000000000284056",
     "쟁점": "외국에 설립된 법인의 실질적 관리장소가 국내에 있어 내국법인인지",
     "요지": "실질적 관리장소란 법인의 사업 수행에 필요한 중요한 관리 및 상업적 결정이 실제로 이루어지는 장소이고, 그 결정이란 장기적인 경영전략, 기본 정책, 기업재무와 투자, "
           "주요 재산의 관리·처분, 핵심적인 소득창출 활동 등을 결정하고 관리하는 것. 이사회 등 회의가 통상 열리는 장소, 최고경영자·중요 임원의 통상 업무 장소, "
           "고위 관리자의 일상적 관리 장소, 회계서류의 기록·보관 장소 등 제반 사정을 종합해 사안별로 판단(대법원 2016. 1. 14. 선고 2014두8896 판결을 인용). "
           "실질적 관리장소와 외국법인의 국내사업장은 취지와 판단 기준이 달라, 내국법인으로 인정되면 국내사업장 규정은 적용될 여지가 없다고 봄",
     "읽은 범위": "판결 이유 중 법리 부분(대법원 2014두8896 인용 부분 포함) — 대법원 판결문 자체는 읽지 않음"},
    {"문서번호": "서울고등법원-2021-누-14", "구분": "판례", "일자": "2022.06.21.", "id": "000000000000635142",
     "쟁점": "같은 법인의 환송 후 판결 — 국내에 실질적 관리장소를 두었는지",
     "요지": "사업 수행상의 중요한 관리와 상업적 결정의 내용, 이를 수행하는 실질적인 주체 및 그 주체의 수행 장소에 비추어 국내에 실질적 관리장소를 두었다고 봄",
     "읽은 범위": "요지"},
    {"문서번호": "기획재정부 국제조세제도과-402", "구분": "질의회신", "일자": "2016.10.28.", "id": "010000000000205516",
     "쟁점": "내국법인이 해외에 세운 특수목적법인이 실질적 관리장소 기준으로 내국법인이 되는지",
     "요지": "내국법인이 해외 특수목적법인을 통해 해외 합작법인의 주주 권리를 행사하고 배당금을 그 특수목적법인을 통해 받는 경우, 그 특수목적법인은 실질적 관리장소에 따른 내국법인으로 볼 수 없음",
     "읽은 범위": "요지(본문 없음)"},
]
RULINGS_NOTE = "문서번호·요지는 국세법령정보시스템에서 읽은 범위만 옮겼다. 원문은 get_tax_ruling(id)."


def _basis(year):
    if year <= 2018:
        return "법인세법 제1조제1호", "법인세법 제1조제3호", "법인세법 시행령 제1조제2항"
    return "법인세법 제2조제1호", "법인세법 제2조제3호", "법인세법 시행령 제2조제2항"


def _scope(year):
    """납세의무·과세소득의 범위 조문 — 2018년까지 제2조·제3조, 2019년부터 제3조·제4조."""
    if year <= 2018:
        return "법인세법 제2조제1항제1호, 제3조제1항·제3항", "법인세법 제2조제1항제2호, 제3조제1항·제4항"
    return "법인세법 제3조제1항제1호, 제4조제1항·제3항", "법인세법 제3조제1항제2호, 제4조제4항·제5항"


def _exempt(year):
    """국가·지방자치단체 — 2018년까지 제2조제3항(법인세를 부과하지 아니한다), 2019년부터 제3조제2항(납부할 의무가 없다)."""
    return "법인세법 제2조제3항" if year <= 2018 else "법인세법 제3조제2항"


def _withholder(year):
    """원천징수하는 자의 납부의무 — 2018년까지 제2조제5항, 2019년부터 제3조제4항."""
    return "법인세법 제2조제5항" if year <= 2018 else "법인세법 제3조제4항"


DEL = "2019.2.12. 개정으로 삭제, 2020.1.1. 시행(대통령령 제29529호 부칙 제1조 단서)"


def _elements(year):
    dom, frn, dec = _basis(year)
    s_dom, s_frn = _scope(year)
    third = ("제3호 구성원과 독립하여 자산을 소유하거나 소송의 당사자가 되는 등 직접 권리·의무의 주체가 되는 단체, " if year <= 2019
             else f"(제3호 '독립한 권리·의무 주체'는 {DEL}) ")
    return {
        "내국법인": f"본점, 주사무소 또는 사업의 실질적 관리장소가 국내에 있는 법인({dom})",
        "외국법인": f"본점 또는 주사무소가 외국에 있는 단체(사업의 실질적 관리장소가 국내에 있지 아니하는 경우만 해당)로서 대통령령으로 정하는 기준에 해당하는 법인({frn})",
        "외국법인 기준": f"제1호 설립된 국가의 법에 따라 법인격이 부여된 단체, 제2호 구성원이 유한책임사원으로만 구성된 단체, {third}"
                    f"제4호 동종 또는 유사한 국내의 단체가 상법 등 국내 법률에 따른 법인인 외국단체({dec}) — 이 기준은 조세조약 적용대상 판정에 영향을 미치지 않음(같은 조 제4항)",
        "실질적 관리장소": "법에 정의 없음 — 판결은 '사업 수행에 필요한 중요한 관리 및 상업적 결정이 실제로 이루어지는 장소'로 보고 "
                     + ", ".join(f[2] for f in FACTORS) + " 등을 종합해 판단(해석·판례 참조)",
        "과세 범위": f"내국법인은 각 사업연도의 소득·청산소득·토지등 양도소득 — 비영리내국법인은 수익사업에서 생기는 소득과 토지등 양도소득만({s_dom}), "
                  f"외국법인은 각 사업연도의 국내원천소득과 토지등 양도소득 — 비영리외국법인은 국내원천소득을 수익사업에서 생기는 소득으로 한정하고 토지등 양도소득은 그대로 과세({s_frn}). "
                  f"내국법인 중 국가·지방자치단체(지방자치단체조합 포함)는 법인세 납부의무 없음({_exempt(year)})",
    }


def guide(year=None, head_office_in_korea=None, main_office_in_korea=None, board_meeting_place=None, executive_work_place=None,
          senior_management_place=None, accounting_records_place=None, foreign_entity_criteria=None, treaty_country=None):
    if year is None:
        return {"요소": _elements(YEAR_MAX),
                "연도별로 달라지는 것": [
                    "2018년까지: 정의는 법인세법 제1조, 외국법인 기준은 시행령 제1조제2항 제1호~제4호",
                    "2019년부터: 정의는 법인세법 제2조(2019.1.1. 시행 전부개정 — 내국법인·외국법인의 뜻은 같고 조 번호만 이동), 외국법인 기준은 시행령 제2조제2항(제3호는 2019.2.12. 개정으로 삭제, 2020.1.1. 시행 — 2019년까지는 제3호 있음)"],
                "적용 기준": APPLICATION, "해석·판례": RULINGS, "해석·판례 안내": RULINGS_NOTE,
                "안내": "year(2016~2026)와 사실을 넣으면 요건별 판정을 돌려줍니다.", "한계": LIMITS, "확인 시행본": VERIFIED}
    try:
        year = int(year)
    except (TypeError, ValueError):
        return input_error("year는 2016~2026 정수")
    if not YEAR_MIN <= year <= YEAR_MAX:
        return out_of_scope("year는 2016~2026")
    facts = {"board_meeting_place": board_meeting_place, "executive_work_place": executive_work_place,
             "senior_management_place": senior_management_place, "accounting_records_place": accounting_records_place}
    for k, v in facts.items():
        if v is not None and v not in PLACES:
            return input_error(f"{k}는 {' | '.join(PLACES)}")
    criteria = None if foreign_entity_criteria is None else list(dict.fromkeys(foreign_entity_criteria))
    for v in criteria or []:
        if v not in ENTITY_CRITERIA:
            return input_error(f"foreign_entity_criteria 값은 {' | '.join(ENTITY_CRITERIA)}")
    dom, frn, dec = _basis(year)
    J, check = [], []

    # 1. 본점·주사무소
    if head_office_in_korea or main_office_in_korea:
        what = "본점" if head_office_in_korea else "주사무소"
        J.append(_j("본점·주사무소", "내국법인", f"{what}이(가) 국내에 있다고 입력 — 실질적 관리장소를 따질 필요 없이 내국법인", dom))
        formal = True
    elif head_office_in_korea is False and main_office_in_korea is False:
        J.append(_j("본점·주사무소", "해당 없음", "본점과 주사무소가 모두 국외에 있다고 입력 — 실질적 관리장소가 국내인지로 넘어감", dom))
        formal = False
    else:
        J.append(_j("본점·주사무소", "확인 필요", "본점(영리법인)·주사무소(비영리법인 등) 소재지를 모두 넣어야 판정", dom))
        check.append("등기·정관상 본점 또는 주사무소가 국내에 있는지(head_office_in_korea·main_office_in_korea)")
        formal = None

    # 2. 실질적 관리장소 — 사정별 줄
    poem = None
    if not formal:
        given = {k: v for k, v in facts.items() if v is not None}
        for key, name, text in FACTORS:
            v = facts[key]
            if v is None:
                check.append(f"{text}({key})")
            else:
                J.append(_j(name, {"국내": "국내 쪽 사정", "국외": "국외 쪽 사정", "혼재": "혼재"}[v], f"{text}: {v}", f"{dom}(실질적 관리장소) — 판례의 고려 사정"))
        n_in = sum(v == "국내" for v in given.values())
        n_out = sum(v == "국외" for v in given.values())
        tally = f"국내 {n_in}·국외 {n_out}·혼재 {len(given) - n_in - n_out}·미입력 {len(FACTORS) - len(given)}"
        if len(given) == len(FACTORS) and n_in == len(FACTORS):
            poem = True
            J.append(_j("실질적 관리장소", "국내(입력 사실 기준)", f"넣은 네 사정이 모두 국내({tally}) — 중요한 관리·상업적 결정이 실제로 국내에서 이루어지는지는 결정의 내용·주체까지 봐야 함", dom))
        elif len(given) == len(FACTORS) and n_out == len(FACTORS):
            poem = False
            J.append(_j("실질적 관리장소", "해당 없음", f"넣은 네 사정이 모두 국외({tally})", dom))
        else:
            J.append(_j("실질적 관리장소", "확인 필요", f"{tally} — 사정이 갈리거나 빠져 있음. 판례는 제반 사정을 종합해 사안별로 판단", dom))
        check += ["장기 경영전략·기본 정책·기업재무와 투자·주요 재산의 관리·처분·핵심 소득창출 활동을 실제로 누가 어디서 결정하는지(이사회가 형식적으로만 열리는지)",
                  "외국에 인적·물적 시설이 있는지와 그 시설이 위 결정을 실제로 하는지",
                  "외국에 설립한 경위와 목적"]

    # 3. 외국법인 기준(시행령)
    foreign_ok = None
    if formal is False and poem is not True:
        if criteria is None:
            check.append(f"외국단체가 {dec} 각 호의 어느 하나에 해당하는지(foreign_entity_criteria)")
        elif not criteria:
            foreign_ok = False
            J.append(_j("외국법인 기준", "해당 없음", "시행령 각 호의 어느 것에도 해당하지 않는다고 입력 — 법인세법상 외국법인이 아닌 외국단체", f"{frn}, {dec}"))
        elif use := [c for c in criteria if year <= 2019 or c != "독립한 권리·의무 주체"]:
            foreign_ok = True
            J.append(_j("외국법인 기준", "충족", f"{', '.join(use)} — 각 호의 어느 하나에 해당", f"{frn}, {dec}"))
            if year == 2019 and set(use) == {"독립한 권리·의무 주체"}:
                check.append(f"제3호만으로 충족 — 제3호는 {DEL}이라 사업연도가 2020년에 걸치면(역년과 다른 사업연도) 그 사업연도에 제3호를 쓸 수 있는지 확인")
        else:
            foreign_ok = False
            J.append(_j("외국법인 기준", "해당 없음", f"'독립한 권리·의무 주체'(구 제3호)만으로는 삭제({DEL}) 뒤 기준에 해당하지 않음 — 제1호·제2호·제4호 해당 여부 확인", f"{frn}, {dec}"))
            if year == 2020:
                check.append("사업연도가 2019년에 시작해 2020년에 걸치면(역년과 다른 사업연도) 그 사업연도에 삭제 전 제3호를 쓸 수 있는지 확인 — 삭제는 2020.1.1. 시행(대통령령 제29529호 부칙 제1조 단서)")
            check.append("2020.1.1. 전에 국내사업장 설치신고·사업자등록을 한 외국단체가 제3호 삭제로 외국법인이 아니게 되면 소득세법 제168조에 따른 사업자등록을 다시 해야 함(대통령령 제29529호 부칙 제14조)")
            check.append("설립지 법상 법인격이 있는지, 구성원이 유한책임사원만인지, 동종 국내 단체가 법인인지")

    if formal is not True and poem is True:
        # 내국법인은 '…실질적 관리장소가 국내에 있는 법인' — 본점·주사무소가 국외인 단체는 법인인지부터 봐야 한다
        usable = [c for c in criteria or [] if year <= 2019 or c != "독립한 권리·의무 주체"]
        if criteria is not None and not usable:
            entity = False
            only3 = bool(criteria)          # 남은 것이 없는데 입력은 있었다 = 삭제(2020.1.1. 시행)된 제3호만 입력
            J.append(_j("법인 여부", "확인 필요", "실질적 관리장소는 국내이나, "
                        + (f"입력한 '독립한 권리·의무 주체'(구 제3호)는 {DEL}된 기준 — 삭제 뒤에는 그것만으로 외국법인 기준에 해당하지 않음, "
                           if only3 else "외국법인 기준(설립지 법상 법인격 등)의 어느 것에도 해당하지 않는다고 입력 — ")
                        + "내국법인은 '법인'이어야 하므로 그 단체가 법인인지(법인으로 보는 단체인지 포함)를 먼저 확인", f"{dom}, {dec}"))
            check.append("그 단체가 법인인지 — 설립지 법상 법인격, 구성원의 책임 범위, 같은 종류의 국내 단체가 법인인지, 국세기본법상 법인으로 보는 단체인지")
        else:
            entity = True
            J.append(_j("법인 여부", "전제", "내국법인은 '법인'이어야 함 — 그 단체가 법인임을 전제로 판정"
                        + (f"({', '.join(usable)}라고 입력)" if usable else "(foreign_entity_criteria로 법인격 등을 넣으면 함께 봄)"), dom))
    else:
        entity = True
    if (formal or poem is True) and not entity:
        concl = "확인 필요 — 실질적 관리장소는 국내(입력 사실 기준)이나 그 단체가 법인인지 확인해야 내국법인으로 판정"
    elif formal or poem is True:
        concl = "내국법인(입력 사실 기준)"
    elif formal is False and poem is False and foreign_ok is True:
        concl = "외국법인(입력 사실 기준)"
    elif formal is False and poem is False and foreign_ok is False:
        concl = "법인세법상 외국법인 기준 미충족 — 내국법인도 외국법인도 아닌 외국단체(입력 사실 기준)"
    else:
        concl = "확인 필요 — 아래 확인 필요 사항을 채우면 다시 판정"

    if formal is None and concl.startswith("내국법인"):
        # 본점·주사무소가 어디든 실질적 관리장소가 국내면 내국법인 — 그 확인은 결론을 바꾸지 못한다
        check = [c for c in check if not c.startswith("등기·정관상 본점")]
        J[0] = _j("본점·주사무소", "미입력", "넣지 않았으나 실질적 관리장소가 국내라 결론에 영향 없음(본점·주사무소가 국내여도 내국법인)", dom)
    country = treaty_country or "상대국"
    s_dom, s_frn = _scope(year)
    if concl.startswith("내국법인"):
        effect = (f"영리법인이면 각 사업연도의 소득 전부(국내·국외 구분 없이)와 청산소득·토지등 양도소득에 법인세, "
                  f"비영리법인이면 수익사업에서 생기는 소득과 토지등 양도소득에만 법인세(청산소득은 과세하지 않음) — {s_dom}. "
                  f"국가·지방자치단체(지방자치단체조합 포함)는 내국법인이어도 법인세 납부의무 없음({_exempt(year)})")
        steps = [f"law_article(law_name='법인세법', article='{dom.split()[1][:3]}', as_of='{year}1231')로 원문 확인",
                 f"설립지국도 거주자로 보면 이중거주 — tax_treaty(country='{country}', keyword='거주자')로 조약의 판정 기준 확인"]
        calc = [{"도구": "계산 MCP corporate_tax", "용도": "내국법인으로서 각 사업연도 소득의 법인세"},
                {"도구": "계산 MCP foreign_tax_credit", "용도": "외국에서 낸 법인세의 외국납부세액공제"}]
    elif concl.startswith("외국법인"):
        effect = f"국내원천소득과 토지등 양도소득에만 법인세 — 비영리외국법인은 국내원천소득을 수익사업에서 생기는 소득으로 한정하고 토지등 양도소득은 그대로 과세({s_frn})"
        steps = ["domestic_source_income_guide(recipient='외국법인')로 소득이 국내원천소득인지 구분",
                 "permanent_establishment_guide(taxpayer='외국법인')로 국내사업장이 있는지 판정",
                 f"tax_treaty(country='{country}')로 조약의 과세권 배분 확인"]
        calc = [{"도구": "계산 MCP nonresident_withholding", "용도": "국내사업장이 없으면 국내원천소득 지급 때 원천징수"},
                {"도구": "계산 MCP cfc_deemed_dividend", "용도": "내국인이 출자한 저세율국 법인이면 특정외국법인 유보소득 배당간주"}]
    elif concl.startswith("법인세법상 외국법인 기준 미충족"):
        effect = (f"법인세법의 내국법인·외국법인 어느 쪽도 아님 — 그 단체에 각 사업연도 소득의 법인세 납세의무({s_frn.split(',')[0]})는 없음. "
                  f"다만 법인세를 원천징수하는 자의 납부의무({_withholder(year)})는 이와 별개이고, 그 단체의 소득을 구성원에게 과세하는지는 따로 확인")
        steps = [f"law_article(law_name='법인세법 시행령', article='{dec.split()[-1][:3]}', as_of='{year}1231')로 외국법인 기준 원문 확인",
                 "설립지 법상 법인격, 구성원의 책임 범위, 같은 종류의 국내 단체가 법인인지를 다시 확인",
                 "search_tax_rulings(query='외국단체 외국법인 해당 여부 구성원 과세')로 단체 분류 해석례 확인"]
        calc = []
    else:
        effect = "판정이 정해지면 과세 범위가 갈림 — 내국법인이면 전 소득, 외국법인이면 국내원천소득"
        steps = ["확인 필요 사항을 채워 다시 호출", "substance_attribution_guide(scenario='기지회사')로 법인 형식만 이용한 것인지 함께 확인"]
        calc = [{"도구": "계산 MCP corporate_tax", "용도": "내국법인으로 정해지면 — 각 사업연도 소득의 법인세"},
                {"도구": "계산 MCP nonresident_withholding", "용도": "외국법인으로 정해지면 — 국내원천소득 원천징수"}]
    return {"기준 연도": year, "적용 기준": APPLICATION, "결론": concl, "판정": J, "효과": effect, "확인 필요": check,
            "요소": _elements(year), "다음 단계": steps, "계산 다음 단계": calc,
            "해석·판례": RULINGS, "해석·판례 안내": RULINGS_NOTE, "한계": LIMITS, "확인 시행본": VERIFIED}
