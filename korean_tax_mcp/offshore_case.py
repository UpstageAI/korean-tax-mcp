"""역외 사안 네 고리 안내 — 한 사실관계를 '사람·법인이 국내법에 닿는가 → 소득이 닿는가 → 귀속 바로잡기 → 드러내기' 순서로 대어 보고,
고리마다 부를 도구와 확인할 사실, 신고·자료 제출 의무와 미이행 제재, 과세당국이 자료를 받는 경로를 돌려준다.

대조한 조문(법제처, 2026-12-25): 국제조세조정에 관한 법률 제36조·제53조·제58조·제59조·제90조·제91조(2026.1.2. 시행본), 제34조(2016.1.1.·2020.6.9. 시행본),
소득세법 제165조의2(2020.8.28. 시행본), 법인세법 제121조의2(2020.1.1. 시행본),
같은 법 부칙 제18588호(2021.12.21.) 제5조·제6조, 제19928호(2023.12.31.) 제1조·제3조, 조세범 처벌법 제16조(2021.1.1. 시행본),
국세기본법 제26조의2제1항·제2항·제4항·제5항, 제47조의2제1항, 제47조의3제1항(2026.10.2. 시행본).
판정은 하지 않는다 — 고리별 판정은 각 도구가 맡고, 이 도구는 순서와 넘길 값을 잡는다.
"""
from datetime import date

from .rows import row as _j, won as _won

YEAR_MIN, YEAR_MAX = 2016, 2026
ACTORS = ("개인", "법인")
STATUSES = ("거주자·내국법인", "비거주자·외국법인")
STRUCTURES = ("차명재산", "명의위장 사업자", "기지회사", "도관회사", "우회거래", "특수관계 거래")
HOLDINGS = ("해외금융계좌", "해외현지법인", "해외부동산", "해외신탁")
CRIMINAL_MIN = 5_000_000_000    # 조세범 처벌법 제16조제1항 — 신고의무 위반금액 50억원 초과

VERIFIED = [
    "국제조세조정에 관한 법률 제36조, 제53조, 제58조, 제59조, 제90조, 제91조 — 2026.1.2. 시행본",
    "국제조세조정에 관한 법률 부칙 제17651호(2020.12.22.) 제17조, 제18588호(2021.12.21.) 제5조·제6조, 제19928호(2023.12.31.) 제1조·제3조·제3조의2",
    "국제조세조정에 관한 법률 제58조 — 2021.1.1. 시행본, 2022.1.1. 시행본",
    "조세범 처벌법 제16조 — 2021.1.1. 시행본",
    "국세기본법 제26조의2제1항·제2항·제4항·제5항, 제47조의2제1항, 제47조의3제1항 — 2026.10.2. 시행본",
    "국제조세조정에 관한 법률 제34조(전부개정 전 해외금융계좌 신고) — 2016.1.1. 시행본, 2020.6.9. 시행본",
    "소득세법 제165조의2 — 2020.8.28. 시행본, 법인세법 제121조의2 — 2020.1.1. 시행본(전부개정 전 해외현지법인·해외부동산 자료 제출)",
]
LIMITS = [
    "부과제척기간·가산세율은 2026.10.2. 시행본 기준이고, 역외거래 기간이 2019.1.1. 이후 성립분부터라는 것은 계산 MCP assessment_limitation의 기준을 따랐다(부칙은 이 도구가 대조하지 않음)",
    "2020년분까지(2021.1.1. 전부개정 전)는 해외금융계좌 신고 조문(제34조)과 2020년 시행본의 소득세법 제165조의2·법인세법 제121조의2만 대조했다 — 그때의 과태료·소명·처벌 조문과 2016~2019년분 해외현지법인·해외부동산 제출 조문은 대조하지 않아 '확인 필요'로 돌려준다",
    "부과제척기간 안내는 소득세·법인세 등 일반 세목 기준이다 — 상속세·증여세(명의신탁 증여의제 포함)는 국세기본법 제26조의2제4항·제5항이 따로 정하고, 이 도구는 세목을 입력받지 않아 그 기간을 안내 문구로만 붙인다",
    "신고·자료 제출 의무와 과태료는 2026.1.2. 시행본 기준 — 지난 연도의 기준금액·과태료율은 계산 MCP overseas_account_reporting·overseas_subsidiary_statement가 연도별로 계산한다",
    "'드러날 가능성'은 법정 기준이 아니라 이 도구의 분류다 — 과세당국이 그 자료를 받는 법정 경로(정기 교환, 제출 의무, 외국환 신고)가 있는지로만 나눴고, 실제 조사 선정 기준은 알 수 없다",
    "상대국과 정보교환이 실제로 이루어지는지(조약·협정 체결과 발효)는 확인하지 않는다 — tax_treaty로 조약을 본다",
    "외국환거래법의 신고 의무와 제재는 계산 MCP foreign_exchange_reporting이 맡는다",
    "고리별 판정(거주자, 내국법인, 국내원천소득, 실질 귀속)은 각 도구를 불러야 나온다",
]
APPLICATION = ("year는 소득·보유가 속하는 과세기간(사업연도)의 연도. 2020년분까지는 전부개정 전 조문(해외금융계좌 국제조세조정에 관한 법률 제34조, 해외현지법인·해외부동산 소득세법 제165조의2·법인세법 제121조의2), "
               "2021년분부터 국제조세조정에 관한 법률 제53조·제58조. 해외부동산은 2021.1.1. 시행본이 취득·처분 명세(물건별 2억원 이상), 2022.1.1. 시행 개정으로 보유현황이 더해짐"
               "(시행 전 2억원 이상으로 취득해 시행 당시 보유 중이면 제출기한이 시행 뒤에 오는 2021년분부터 보유현황 제출, 보유현황 과태료는 2023.1.1. 이후 위반부터), "
               "해외신탁명세는 2025.1.1. 이후 개시하는 과세기간부터")


def _old_duties(actor):
    """2020년분까지(2021.1.1. 전부개정 전)의 신고·자료 제출 의무 — 제재 조문은 대조하지 않았다."""
    person, law, due = (("거주자(소득세법 제3조제1항 단서의 외국인 거주자는 제외한다)", "소득세법 제165조의2", "종합소득 과세표준 확정신고기한") if actor == "개인"
                        else ("내국법인", "법인세법 제121조의2", "법인세 과세표준 신고기한"))
    unchecked = "과태료·취득자금 출처 소명 조문은 전부개정 전 시행본을 이 도구가 대조하지 않음 — 그해 시행본으로 확인"
    stmt = (f"해외직접투자를 하거나 해외부동산등을 취득·처분(물건별 취득가액 또는 처분가액 2억원 이상)한 {person}은 {due}까지 해외현지법인 명세서등"
            "(해외직접투자 명세, 투자받은 외국법인의 재무상황, 손실거래, 해외 영업소 설치현황, 해외부동산등의 투자 명세)을 제출(2020년 시행본). "
            "다만 2021.1.1. 전에 개시한 과세기간·사업연도분으로 그 기한이 2021.1.1.에 아직 지나지 않은 것(2020년분 등)은 과세기간·사업연도 종료일이 속하는 달의 말일부터 6개월 이내"
            "(국제조세조정에 관한 법률 부칙 제17651호 제17조) — 역년이면 2021.6.30.")
    follow = f"제출·보완 요구(기한 다음 날부터 2년 이내)를 받으면 60일 이내 제출({law}제2항·제3항). {unchecked}"
    return {
        "해외금융계좌": {
            "의무": "해당 연도 매월 말일 중 어느 하루의 해외금융계좌 잔액 합계가 대통령령으로 정하는 금액을 넘는 거주자·내국법인은 다음 연도 6월 1일~30일에 신고. 명의자와 실질적 소유자가 다르면 둘 다, 공동명의면 각자 보유한 것으로 봄",
            "근거": "국제조세조정에 관한 법률 제34조제1항·제4항(2021.1.1. 전부개정 전)",
            "미이행": "과태료·출처 소명·처벌 조문은 전부개정 전 시행본을 이 도구가 대조하지 않음 — 금액은 계산 MCP overseas_account_reporting, 처벌은 tax_crime_guide로 그해 기준 확인",
            "도구": "계산 MCP overseas_account_reporting",
            "자료 경로": "조세조약에 따른 정기 금융정보 교환 — 그해 시행본의 조문은 대조하지 않음(현행 제36조제6항)"},
        "해외현지법인": {"의무": stmt, "근거": f"{law}제1항(2021.1.1. 전부개정 전), 국제조세조정에 관한 법률 부칙 제17651호 제17조", "미이행": follow, "도구": "계산 MCP overseas_subsidiary_statement",
                    "자료 경로": "외국환거래법에 따른 해외직접투자 신고 자료가 따로 있음(조문이 외국환거래법 제3조제1항제18호의 해외직접투자를 전제)"},
        "해외부동산": {"의무": stmt, "근거": f"{law}제1항(2021.1.1. 전부개정 전), 국제조세조정에 관한 법률 부칙 제17651호 제17조", "미이행": follow,
                   "도구": f"law_article(law_name='{law.split(' ')[0]}', article='{law.split(' ')[1]}', as_of='20201231')",
                   "자료 경로": "외국환거래법에 따른 자본거래(해외부동산 취득) 신고 자료가 따로 있음(조문이 외국환거래법 제3조제1항제19호의 자본거래를 전제)"},
    }


def _duties(year, actor="개인"):
    """보유 유형별 신고·자료 제출 의무 — 2021년분부터 2026.1.2. 시행본, 2020년분까지는 전부개정 전 조문."""
    if year <= 2020:
        new = _duties(2021)
        return {**_old_duties(actor), "해외신탁": new["해외신탁"]}
    req = ("2021.1.1. 시행본 제58조제2항·제3항(2022.1.1. 시행본은 제3항·제4항) — 기한 다음 날부터 2년이 지나면 요구할 수 없음" if year == 2021
           else "제58조제5항·제6항 — 2025.1.1. 당시 기한 다음 날부터 2년이 지나지 않았으면 2년 제한이 없는 현행 규정을 적용(부칙 제19928호 제3조의2)" if year <= 2024
           else "제58조제5항·제6항")
    trust_from = "2025.1.1. 이후 개시하는 과세기간·사업연도부터(위탁자가 실질적으로 통제하는 신탁은 그 전에 설정했어도 개시일 현재 유지 중이면 대상, 그 밖의 신탁은 2025.1.1. 이후 개시 과세기간에 설정한 것부터)"
    return {
        "해외금융계좌": {
            "의무": "해당 연도 매월 말일 중 어느 하루의 해외금융계좌 잔액 합계가 대통령령으로 정하는 금액을 넘는 거주자·내국법인은 다음 연도 6월 1일~30일에 신고. 명의자와 실질적 소유자가 다르면 둘 다, 공동명의면 각자 보유한 것으로 봄",
            "근거": "국제조세조정에 관한 법률 제53조제1항·제2항",
            "미이행": "미신고·과소신고 금액의 20% 이하 과태료(제90조제1항), 출처를 소명하지 않거나 거짓 소명하면 그 금액의 20% 과태료(제90조제2항). "
                    "신고의무 위반금액이 50억원을 넘으면 2년 이하 징역 또는 위반금액의 13%~20% 벌금, 정당한 사유가 있으면 처벌하지 않음(조세범 처벌법 제16조제1항) — 처벌되거나 통고처분을 이행하면 제90조제1항 과태료는 부과하지 않음(제90조제4항)",
            "도구": "계산 MCP overseas_account_reporting",
            "자료 경로": "조세조약에 따른 상호주의 정기 금융정보 교환 대상(제36조제6항) — 체약상대국 금융회사의 계좌 정보가 정기 교환으로 들어올 수 있음"},
        "해외현지법인": {
            "의무": "해외직접투자를 한 거주자(소득세법 제3조제1항 단서의 외국인 거주자는 제외)·내국법인은 과세기간·사업연도 종료일이 속하는 달의 말일부터 6개월 이내에 해외직접투자 명세, 투자받은 외국법인의 재무 상황, 손실거래, 해외 영업소 설치 현황 등을 제출"
                  + (". 주식을 양도하거나 청산한 경우도 같음(2022.12.31. 개정으로 더해짐)" if year >= 2023 else ""),
            "근거": "국제조세조정에 관한 법률 제58조제1항",
            "미이행": "5천만원 이하 과태료(제1호~제4호 자료는 지분 10% 이상 직접·간접 소유한 경우만, 제91조제1항). 제출·보완 요구를 받으면 60일 이내 제출(" + req + "). "
                    "지분 10% 이상인데 명세를 내지 않았으면 소명 요구일 전 10년 이내 취득분의 취득자금 출처 소명 요구 — 90일 이내, 80% 이상 소명하면 전액 소명으로 봄(제59조), 미소명 금액의 20% 과태료(제91조제3항)",
            "도구": "계산 MCP overseas_subsidiary_statement",
            "자료 경로": "외국환거래법에 따른 해외직접투자 신고 자료가 따로 있음(제59조제1항은 외국환거래법 제18조에 따라 신고한 금액을 소명 대상에서 뺌)"},
        "해외부동산": {
            "의무": "외국에 있는 부동산·권리를 취득해 보유하거나 처분한 거주자(외국인 거주자 제외)·내국법인은 과세기간·사업연도 종료일이 속하는 달의 말일부터 6개월 이내에 제출 — 취득가액 2억원 이상이면 취득·투자운용(임대 포함)·처분 명세와 종료일 현재 보유현황, "
                  "취득가액 2억원 미만이고 처분가액 2억원 이상이면 처분 명세",
            "근거": "국제조세조정에 관한 법률 제58조제2항",
            "미이행": "취득가액·처분가액·투자운용 소득의 10% 이하 과태료(1억원 한도, 제91조제2항). 명세를 내지 않았으면 취득자금 출처 소명 요구(제59조), 미소명 금액의 20% 과태료(제91조제3항)",
            "도구": "law_article(law_name='국제조세조정에 관한 법률', article='제58조')",
            "자료 경로": "외국환거래법에 따른 자본거래(해외부동산 취득) 신고 자료가 따로 있음(제58조제2항은 외국환거래법 제3조제1항제19호의 자본거래를 전제)"
},
        "해외신탁": {
            "의무": "외국 법령에 따른 신탁을 설정하거나 재산을 이전한 거주자(외국인 거주자 제외)·내국법인(위탁자)은 과세기간·사업연도 종료일이 속하는 달의 말일부터 6개월 이내에 해외신탁명세 제출 — "
                  "위탁자가 신탁재산을 실질적으로 통제하는 등 요건을 갖춘 신탁은 설정일부터 종료일까지 매 과세기간, 그 밖의 신탁은 설정일이 속하는 과세기간",
            "근거": "국제조세조정에 관한 법률 제58조제3항",
            "미이행": "해외신탁재산 가액의 10% 이하 과태료(1억원 한도, 제91조제4항). 명세를 내지 않았으면 취득자금 출처 소명 요구(제59조)",
            "도구": "law_article(law_name='국제조세조정에 관한 법률', article='제58조')",
            "자료 경로": "정기 교환이나 외국환 신고처럼 자료가 따로 들어오는 법정 경로를 이 도구가 확인하지 못함 — 요청에 따른 조세정보 교환(제36조제1항, 실제소유자 정보 포함)에 달림",
            "적용 시기": trust_from},
    }


def _exposure(holding, structures, outside=False):
    """과세당국이 자료를 받는 법정 경로가 있는지로 나눈 등급."""
    if outside:
        return {"대상": holding, "등급": "해당 없음", "이유": "비거주자·외국법인은 신고·자료 제출 의무자가 아니어서 신고 자료와 대조하는 이 분류의 대상이 아님 — 실질 귀속자가 거주자·내국법인으로 바뀌면 다시 봄"}
    hidden = [s for s in structures if s in ("차명재산", "명의위장 사업자", "기지회사")]
    if holding == "해외금융계좌":
        grade, why = "높음", "정기 금융정보 교환 대상(제36조제6항)이고 계좌 신고와 대조됨"
    elif holding in ("해외현지법인", "해외부동산"):
        grade, why = "높음", "외국환거래법 신고 자료가 따로 있고 명세 제출 의무와 대조됨"
    else:
        grade, why = "중간", "자료가 따로 들어오는 법정 경로가 확인되지 않음 — 요청에 따른 조세정보 교환과 자금 출처 소명 요구에 달림"
    if hidden and holding == "해외금융계좌":
        why += f". {', '.join(hidden)} 구조여도 명의자와 실질적 소유자 모두 신고의무자(제53조제2항제1호)이고 교환 대상 정보에 실제소유자 정보가 포함됨(제36조제1항)"
    elif hidden and grade == "높음":
        grade, why = "중간", why + f". 다만 {', '.join(hidden)} 구조로 본인 명의 신고 자료가 없으면 요청에 따른 조세정보 교환(제36조제1항, 실제소유자 정보)에 달림"
    return {"대상": holding, "등급": grade, "이유": why}


def guide(year=None, actor=None, status=None, structures=None, holdings=None, unreported=None, unreported_account_amount=None,
          no_return=None, fraud=None, treaty_country=None, today=None):
    if year is None or actor is None:
        return {"고리": ["1. 사람·법인이 국내법에 닿는가 — 거주자·내국법인이면 국내외 모든 소득, 비거주자·외국법인이면 국내원천소득만",
                       "2. 소득이 닿는가 — 국내원천소득 구분, 국내사업장, 조세조약의 과세권 배분",
                       "3. 귀속 바로잡기 — 명의·구조가 실질과 다르면 실질 귀속자 기준, 특수관계 거래는 정상가격, 저세율국 유보소득은 배당간주",
                       "4. 드러내기 — 해외금융계좌·해외현지법인·해외부동산·해외신탁의 신고·자료 제출, 미이행 제재, 제척기간·가산세"],
                "신고·자료 제출": _duties(YEAR_MAX), "적용 기준": APPLICATION,
                "안내": "year(2016~2026)와 actor(개인·법인), 구조(structures)·보유(holdings)를 넣으면 고리별로 부를 도구와 확인할 사실을 돌려줍니다.", "한계": LIMITS, "확인 시행본": VERIFIED}
    try:
        year = int(year)
    except (TypeError, ValueError):
        return {"error": "year는 2016~2026 정수"}
    if not YEAR_MIN <= year <= YEAR_MAX:
        return {"error": "year는 2016~2026"}
    if actor not in ACTORS:
        return {"error": "actor는 개인 | 법인"}
    if status is not None and status not in STATUSES:
        return {"error": f"status는 {' | '.join(STATUSES)}"}
    structures, holdings = list(structures or []), list(holdings or [])
    unreported = list(unreported or [])
    for name, vals, ok in (("structures", structures, STRUCTURES), ("holdings", holdings, HOLDINGS), ("unreported", unreported, HOLDINGS)):
        for v in vals:
            if v not in ok:
                return {"error": f"{name} 값은 {' | '.join(ok)}"}
    if unreported_account_amount is not None and unreported_account_amount < 0:
        return {"error": "unreported_account_amount는 0 이상(원)"}
    if unreported_account_amount and "해외금융계좌" not in unreported:
        unreported.append("해외금융계좌")          # 미신고 금액을 넣었으면 계좌 미신고로 본다
    holdings = list(dict.fromkeys(holdings + unreported))
    unreported = list(dict.fromkeys(unreported))
    country = treaty_country
    cargs = {"country": country} if country else {}
    cmore = {} if country else {"추가로 넣을 인자": ["country — 상대국(한글)"]}
    inside = status == "거주자·내국법인"
    who = "거주자" if actor == "개인" else "내국법인"

    # 고리 1
    tool1 = ({"도구": "residency_check", "인자": {"judgment_year": year}, "용도": "주소·거소 183일·생활관계로 거주자인지, 조약상 이중거주면 어느 나라 거주자인지"} if actor == "개인"
             else {"도구": "corporate_residence_guide", "인자": {"year": year}, "용도": "본점·주사무소·실질적 관리장소로 내국법인인지"})
    link1 = {"고리": "1. 국내법에 닿는가", "상태": status or "확인 필요",
             "효과": (f"{who} — 국내외 모든 소득이 과세 대상" if inside else "국내원천소득만 과세 대상" if status else f"{who}인지에 따라 과세 범위가 갈림"),
             "부를 도구": [tool1], "확인할 사실": ([] if status else (
                 ["국내 주소·가족·자산·직업, 국내 체류일수, 상대국에서의 거주자 지위"] if actor == "개인"
                 else ["등기상 본점, 이사회 개최지, 최고경영자·고위 관리자의 업무 장소, 회계서류 보관 장소"]))}

    # 고리 2
    if inside:
        tools2 = [{"도구": "계산 MCP foreign_tax_credit" if actor == "법인" else "계산 MCP individual_foreign_tax_credit", "용도": "국외원천소득에 외국에서 낸 세액의 공제"},
                  {"도구": "tax_treaty", "인자": cargs, **cmore, "용도": "원천지국 과세권과 제한세율"}]
        effect2 = "국외에서 생긴 소득도 신고 대상 — 원천지국에서 낸 세금은 외국납부세액공제"
    elif status:
        tools2 = [{"도구": "domestic_source_income_guide", "인자": {"year": year, "recipient": "비거주자" if actor == "개인" else "외국법인"}, "용도": "소득이 어느 호의 국내원천소득인지와 과세방식"},
                  {"도구": "permanent_establishment_guide", "인자": {"year": year, "taxpayer": "비거주자" if actor == "개인" else "외국법인"}, "용도": "국내사업장이 있어 신고납부 대상인지"},
                  {"도구": "treaty_withholding_rates", "인자": cargs, **cmore, "용도": "조약 제한세율"}]
        effect2 = "국내원천소득에 해당하는 것만 과세 — 국내사업장 귀속이면 신고납부, 아니면 지급자가 원천징수"
    else:
        tools2 = [{"도구": "domestic_source_income_guide", "인자": {"year": year, "recipient": "비거주자" if actor == "개인" else "외국법인"}, "용도": "고리 1이 비거주자·외국법인으로 정해지면 — 국내원천소득 구분"},
                  {"도구": "계산 MCP foreign_tax_credit" if actor == "법인" else "계산 MCP individual_foreign_tax_credit", "용도": f"고리 1이 {who}로 정해지면 — 국외원천소득의 외국납부세액공제"}]
        effect2 = "고리 1의 답에 따라 갈림"
    link2 = {"고리": "2. 소득이 닿는가", "상태": "고리 1에 따라 정해짐" if status else "확인 필요", "효과": effect2, "부를 도구": tools2,
             "확인할 사실": ["소득의 종류와 지급자·지급지·용역 제공지·자산 소재지", "상대국에서 이미 과세됐는지와 납부 증빙"]}

    # 고리 3
    tools3, facts3 = [], []
    for s in structures:
        if s == "특수관계 거래":
            tools3.append({"도구": "transfer_pricing_guide", "추가로 넣을 인자": ["transaction — 거래 유형(재화·용역·금전대차·지급보증·무형자산)"], "용도": "국외특수관계인과의 거래가 정상가격인지"})
            facts3.append("국외특수관계인과의 거래 유형·금액과 비교 가능한 제3자 거래")
        else:
            tools3.append({"도구": "substance_attribution_guide", "인자": {"year": year, "scenario": s}, "용도": f"{s} — 명의자가 아닌 실질 귀속자에게 과세되는지"})
    if "차명재산" in structures:
        tools3.append({"도구": "nominee_trust_guide", "용도": "주식 등 명의신탁이면 증여의제 요건"})
        facts3.append("명의자와 실제 자금 출처, 명의를 빌린 이유")
    if ("기지회사" in structures or "해외현지법인" in holdings) and not (status and not inside):     # 배당간주는 내국인이 출자한 경우만(제27조제1항)
        tools3.append({"도구": "계산 MCP cfc_deemed_dividend", "용도": "저세율국 법인에 유보한 소득의 배당간주(지분 10% 이상)"})
        facts3.append("외국법인 소재지의 실제 부담세액, 지분율, 현지의 인적·물적 시설과 사업 내용")
    if "기지회사" in structures and actor == "개인":
        tools3.append({"도구": "corporate_residence_guide", "인자": {"year": year}, "용도": "그 외국법인의 실질적 관리장소가 국내인지"})
    if any(s in structures for s in ("도관회사", "우회거래")):
        facts3.append("중간 법인의 실체(직원·시설·위험 부담)와 그 단계를 둔 사업상 이유, 직접 거래했을 때의 세 부담")
    link3 = {"고리": "3. 귀속 바로잡기", "상태": "확인 필요" if tools3 else "해당 구조 입력 없음",
             "효과": "명의·형식이 실질과 다르면 실질 귀속자 기준으로 고리 1·2를 다시 돌림" if tools3 else "명의·구조에 특이점이 없으면 고리 1·2의 결과대로",
             "부를 도구": tools3, "확인할 사실": facts3}

    # 고리 4
    duties = _duties(year, actor)
    old = year <= 2020
    today = today or date.today()
    not_due = today <= date(year + 1, 6, 30)        # 해외금융계좌 신고기한·역년 기준 자료 제출기한(다음 연도 6.30.)이 아직 지나지 않음
    J, tools4 = [], []
    if not inside and status:
        note4 = "비거주자·외국법인은 해외금융계좌 신고·해외현지법인 등 자료 제출 의무자가 아님(의무자는 거주자·내국법인)"
    else:
        note4 = None
    for h in holdings:
        d = duties[h]
        if h == "해외신탁" and year < 2025:
            J.append(_j(h, "해당 없음", f"해외신탁명세 제출은 2025.1.1. 이후 개시하는 과세기간부터 — {year}년분은 의무 없음", "국제조세조정에 관한 법률 부칙 제19928호 제1조·제3조"))
            continue
        if not inside and status:
            J.append(_j(h, "해당 없음", note4, d["근거"]))
            continue
        if h in ("해외현지법인", "해외부동산") and year <= 2019:
            law, art = d["근거"].split("제1항")[0].split(" ")
            J.append(_j(h, "확인 필요", f"{year}년분의 자료 제출 조문은 이 도구가 대조하지 않음(2020년 시행본의 {law} {art}만 대조) — 그해 시행본으로 의무 범위와 기준금액 확인"
                        + (". 제출하지 않았다고 입력" if h in unreported else ""), f"{law} {art}(2020년 시행본으로만 대조)"))
            tools4.append({"도구": f"law_article(law_name='{law}', article='{art}', as_of='{year}1231')", "용도": f"{h} — {year}년 시행본의 제출 의무"})
            continue
        if h == "해외부동산" and year == 2021:
            late = ("2021년분은 2021.1.1. 시행본 제58조제1항에 따라 물건별 취득가액·처분가액 2억원 이상인 해외부동산등의 취득·처분 명세 제출. "
                    "보유현황은 2022.1.1. 전에 2억원 이상으로 취득해 2022.1.1. 당시 보유 중이면 2021년분(기한이 2022.1.1. 이후)부터 제출, 보유현황 미제출 과태료는 2023.1.1. 이후 위반부터")
            if status is None:
                J.append(_j(h, "확인 필요" if h in unreported else "의무 확인", ("제출하지 않았다고 입력 — 거주자·내국법인으로 정해지면 미이행. " if h in unreported else "") + late,
                            "국제조세조정에 관한 법률 제58조제1항(2021.1.1. 시행본), 부칙 제18588호 제5조·제6조"))
            else:
                J.append(_j(h, "미이행" if h in unreported else "의무 확인", ("제출하지 않았다고 입력 — " if h in unreported else "") + late + (". 과태료 금액은 2021년 시행본의 과태료 조문으로 확인" if h in unreported else ""),
                            "국제조세조정에 관한 법률 제58조제1항(2021.1.1. 시행본), 부칙 제18588호 제5조·제6조"))
            tools4.append({"도구": "law_article(law_name='국제조세조정에 관한 법률', article='제58조', as_of='20211231')", "용도": f"{h} — 2021년 시행본의 제출 의무"})
            continue
        if h in unreported and not_due:
            J.append(_j(h, "확인 필요", f"신고·제출하지 않았다고 입력했으나 {year}년분의 기한(역년 기준 {year + 1}.6.30.)이 아직 지나지 않음 — 기한까지 신고·제출하면 미이행이 아님"
                        + ("" if h == "해외금융계좌" else "(사업연도가 역년과 다르면 종료일이 속하는 달의 말일부터 6개월)") + ". " + d["의무"], d["근거"]))
        elif h in unreported and status is None:
            # 1. 거주자·내국법인인지 정해지지 않았으면 미이행·처벌을 단정하지 않는다
            reason = "신고·제출하지 않았다고 입력 — 의무자는 거주자·내국법인이라 고리 1이 정해져야 미이행으로 확정. 거주자·내국법인이면: " + d["미이행"]
            if h == "해외금융계좌" and unreported_account_amount is not None and old:
                reason += f". 위반금액 {_won(unreported_account_amount)} — 처벌 대상인지는 그해 시행본으로 확인(tax_crime_guide)"
            elif h == "해외금융계좌" and unreported_account_amount is not None:
                reason += (f". 위반금액 {_won(unreported_account_amount)} — 50억원 초과라 거주자·내국법인이면 형사처벌 대상(정당한 사유가 있으면 제외)"
                           if unreported_account_amount > CRIMINAL_MIN else f". 위반금액 {_won(unreported_account_amount)} — 50억원 이하라 형사처벌 대상 아님(과태료)")
            J.append(_j(h, "확인 필요", reason, d["근거"] + ("" if old else ", 제90조, 조세범 처벌법 제16조" if h == "해외금융계좌" else ", 제59조, 제91조")))
        elif h in unreported:
            reason = "신고·제출하지 않았다고 입력 — " + d["미이행"]
            if h == "해외금융계좌" and unreported_account_amount is not None and old:
                reason += f". 위반금액 {_won(unreported_account_amount)} — 처벌 대상인지는 그해 시행본으로 확인(tax_crime_guide)"
            elif h == "해외금융계좌" and unreported_account_amount is not None:
                reason += (f". 위반금액 {_won(unreported_account_amount)} — 50억원 초과라 형사처벌 대상(정당한 사유가 있으면 제외)"
                           if unreported_account_amount > CRIMINAL_MIN else f". 위반금액 {_won(unreported_account_amount)} — 50억원 이하라 형사처벌 대상 아님(과태료)")
            J.append(_j(h, "미이행", reason, d["근거"] + ("" if old else ", 제90조, 조세범 처벌법 제16조" if h == "해외금융계좌" else ", 제59조, 제91조")))
        else:
            J.append(_j(h, "의무 확인", d["의무"], d["근거"]))
        tools4.append({"도구": d["도구"], "용도": f"{h} 신고·제출 의무와 기한" + ("·과태료" if h in ("해외금융계좌", "해외현지법인") else "")})
    if "해외금융계좌" in unreported and not not_due and not (status and not inside) and (old or unreported_account_amount is None or unreported_account_amount > CRIMINAL_MIN):
        args = {"act_date": f"{year + 1}-07-01", "offense": "해외금융계좌 신고의무 불이행"}      # 신고기한(다음 연도 6.30.)이 지난 날
        if unreported_account_amount is not None:
            args["unreported_amount"] = unreported_account_amount
        tools4.append({"도구": "tax_crime_guide", "인자": args, "용도": "해외금융계좌 신고의무 불이행의 처벌(50억원 초과)·정당한 사유·공소시효 — act_date는 신고기한(다음 연도 6월 30일)이 지난 날"})
    offshore = bool(holdings or any(s in structures for s in ("기지회사", "도관회사", "우회거래", "특수관계 거래")))
    longer = offshore and year >= 2019      # 역외거래 7년·10년은 2019.1.1. 이후 납세의무 성립분부터(계산 MCP assessment_limitation 기준)
    if fraud:
        period, pen = ("15년" if offshore else "10년"), ("60%" if offshore else "40%")
        limit = f"부정행위로 포탈 — 부과제척기간 {period}(국세기본법 제26조의2제2항제2호), 부정 무신고·과소신고 가산세 {pen}(제47조의2제1항제1호·제47조의3제1항제1호)"
    elif no_return:
        limit = f"무신고 — 부과제척기간 {'10년' if longer else '7년'}(국세기본법 제26조의2제2항제1호), 무신고가산세 20%(제47조의2제1항제2호)"
    else:
        limit = f"신고는 했고 부정행위가 아니면 — 부과제척기간 {'7년' if longer else '5년'}(국세기본법 제26조의2제1항), 과소신고가산세 10%(제47조의3제1항제2호)"
    if offshore:
        limit += ". 역외거래 기준(국제거래와, 거주자 사이라도 국외 자산의 매매·임대차·국외 제공 용역 관련 거래)"
        if not longer:
            limit += " — 역외거래의 7년·10년은 2019.1.1. 이후 납세의무 성립분부터라 이 연도는 5년·7년(부정행위 15년은 그대로), 정확한 만료일은 계산 MCP assessment_limitation"
    limit += (". 상속세·증여세(명의신탁 증여의제 포함)는 따로 — 원칙 10년, 부정행위·무신고·거짓신고·누락신고는 15년(국세기본법 제26조의2제4항), "
              "부정행위로 포탈하고 국외 재산·제3자 명의 재산·명의신탁 증여의제 등에 해당하며 재산가액 합계가 50억원을 넘으면 안 날부터 1년(제5항)")
    tools4.append({"도구": "계산 MCP assessment_limitation", "인자": {"offshore": offshore, "case": "부정행위" if fraud else "무신고" if no_return else "일반"},
                   "추가로 넣을 인자": ["due_date — 그 세목의 법정신고기한"], "용도": "부과제척기간 만료일(소득세·법인세 등 — 상속세·증여세는 위 기간)"})
    if fraud:
        tools4.append({"도구": "tax_crime_guide", "인자": {"offense": "조세포탈"}, "추가로 넣을 인자": ["act_date — 기수 시기(신고·납부기한이 지난 날)"], "용도": "조세포탈 처벌과 가중 기준"})
    link4 = {"고리": "4. 드러내기", "상태": ("미이행 있음" if any(x["판정"] == "미이행" for x in J) else "확인 필요" if any(x["판정"] == "확인 필요" for x in J)
                                        else "의무 확인" if any(x["판정"] == "의무 확인" for x in J) else "해당 없음" if J else "보유 입력 없음"),
             "효과": limit, "부를 도구": tools4,
             "확인할 사실": ["해외 자산별 취득일·취득가액·자금 출처와 외국환 신고 여부"] + (["해외신탁의 설정일과 위탁자가 신탁재산을 실질적으로 통제하는지"] if "해외신탁" in holdings else [])
                    + (["외국인 거주자(소득세법 제3조제1항 단서)에 해당하는지 — 해당하면 해외현지법인·해외부동산·해외신탁 자료 제출 의무자가 아님"] if actor == "개인" and any(h != "해외금융계좌" for h in holdings) else []) + [ "과세기간별 신고 여부(무신고·과소신고)와 부정행위에 해당할 사정(차명, 이중장부, 거짓 증빙 등)"]}
    exposure = [_exposure(h, structures, outside=bool(status and not inside)) for h in holdings]
    return {"기준 연도": year, "적용 기준": APPLICATION, "대상": actor, "고리": [link1, link2, link3, link4],
            "신고·자료 제출 판정": J, "신고·자료 제출": {h: duties[h] for h in holdings},
            "드러날 가능성": exposure, "드러날 가능성 안내": "법정 기준이 아니라 과세당국이 자료를 받는 법정 경로가 있는지로 나눈 이 도구의 분류 — 높음: 정기 교환·별도 신고 자료가 있음, 중간: 요청·소명 요구에 달림",
            "다음 단계": ["고리 1부터 차례로 — 앞 고리의 답이 바뀌면 뒤 고리를 다시 돌림",
                       ("law_article(law_name='국제조세조정에 관한 법률', article='제34조', as_of=...)와 소득세법 제165조의2·법인세법 제121조의2로 그해 의무 확인(전부개정 전)" if old
                        else "law_article(law_name='국제조세조정에 관한 법률', article='제53조' 또는 '제58조', as_of=...)로 그해 의무 확인")],
            "한계": LIMITS, "확인 시행본": VERIFIED}
