"""역외 사안 네 고리 안내 — 한 사실관계를 '사람·법인이 국내법에 닿는가 → 소득이 닿는가 → 귀속 바로잡기 → 드러내기' 순서로 대어 보고,
고리마다 부를 도구와 확인할 사실, 신고·자료 제출 의무와 미이행 제재, 과세당국이 자료를 받는 경로를 돌려준다.

대조한 조문(법제처, 2026-12-25): 국제조세조정에 관한 법률 제36조·제53조·제54조·제56조·제58조·제59조·제90조·제91조(2026.1.2. 시행본, 제36조 밖은 2027.1.1. 시행본도),
같은 법 시행령 제92조(2026.2.27. 시행본), 제34조(2016.1.1.·2020.6.9. 시행본),
소득세법 제165조의2(2020.8.28. 시행본), 법인세법 제121조의2(2020.1.1. 시행본),
같은 법 부칙 제18588호(2021.12.21.) 제5조·제6조, 제19928호(2023.12.31.) 제1조·제3조, 조세범 처벌법 제16조(2021.1.1. 시행본),
국세기본법 제26조의2제1항·제2항·제4항·제5항, 제47조의2제1항, 제47조의3제1항(2026.10.2. 시행본).
판정은 하지 않는다 — 고리별 판정은 각 도구가 맡고, 이 도구는 순서와 넘길 값을 잡는다.
"""
from datetime import date, timedelta

from .errors import input_error, out_of_scope
from . import law as _law, offshore_basis, offshore_rules as rules
from .effective_dates import row_on

from .periods import roll_deadline
from .rows import row as _j, won as _won

YEAR_MIN, YEAR_MAX = rules.FIRST_YEAR.year, 2027
LINK_YEAR_MAX = 2026            # 고리 1~3의 판정 도구(내국법인·국내원천소득·국내사업장·실질 귀속)가 받는 마지막 연도
REPORTING_HANDOFF_FIRST_YEAR = 2022  # overseas_reporting_obligations 연결 시작 연도. 계산 입력 계약에는 하한 근거가 없다.
ACTORS = ("개인", "법인")
STATUSES = ("거주자·내국법인", "비거주자·외국법인")
STRUCTURES = ("차명재산", "명의위장 사업자", "기지회사", "도관회사", "우회거래", "특수관계 거래")
HOLDINGS = ("해외금융계좌", "해외현지법인", "해외부동산", "해외신탁")
FILING = {"해외금융계좌": "해외금융계좌 신고", "해외현지법인": "해외직접투자명세등", "해외부동산": "해외부동산등명세", "해외신탁": "해외신탁명세"}      # 계산 MCP overseas_reporting_obligations의 filings 값
# 개정 전후를 함께 설명하는 문구는 각 시행일의 행을 이름으로 참조한다.
_PERIOD_FROM = rules.dotted(rules.PERIOD_CHANGE)
_PERIOD_THROUGH = rules.dotted(rules.PERIOD_CHANGE - timedelta(days=1))
_PENALTY_FROM = rules.dotted(rules.PENALTY_CHANGE)
_PENALTY_THROUGH = rules.dotted(rules.PENALTY_CHANGE - timedelta(days=1))
_TRUST_FROM = rules.dotted(rules.TRUST_START)
_PROPERTY_EDITION = rules.dotted(rules.TRANSITIONAL_PROPERTY.start)
_PROPERTY_HOLDING_FROM = rules.dotted(rules.PROPERTY_HOLDING_FROM)
_CAP_FROM = rules.dotted(rules.TRUST_CAP_CHANGE)
_OLD_CAP = rules.PRIOR_TRUST_CAP.value
_NEW_CAP = rules.NEW_TRUST_CAP.value
_PRIOR_YEARS = rules.PRIOR_LIMITATION.value.periods
_NEW_YEARS = rules.OFFSHORE_LIMITATION.value.periods
_PRIOR_RATES = rules.PRIOR_PENALTY.value
_NEW_RATES = rules.OFFSHORE_PENALTY.value

VERIFIED = [
    "국제조세조정에 관한 법률 제36조, 제53조, 제54조, 제56조, 제58조, 제59조, 제90조, 제91조 — 2026.1.2. 시행본",
    f"국제조세조정에 관한 법률 제53조, 제54조, 제56조, 제58조, 제59조, 제90조 — 2027.1.1. 시행본(2026.1.2. 시행본과 같은 문언), 제91조 — 2027.1.1. 시행본(제4항 해외신탁 과태료 한도 {_NEW_CAP}억원, 2026.12.22. 개정)",
    f"국제조세조정에 관한 법률 시행령 제92조(계좌 기준금액 {rules.CURRENT_REPORTING.value.balance_limit}, 거주자·내국법인 판정 기준일) — 2026.2.27. 시행본",
    "국제조세조정에 관한 법률 부칙 제17651호(2020.12.22.) 제17조, 제18588호(2021.12.21.) 제5조·제6조, 제19928호(2023.12.31.) 제1조·제3조·제3조의2",
    "국제조세조정에 관한 법률 제58조 — 2021.1.1. 시행본, 2022.1.1. 시행본",
    "조세범 처벌법 제16조 — 2021.1.1. 시행본",
    "국세기본법 제26조의2제1항·제2항·제4항·제5항, 제47조의2제1항, 제47조의3제1항 — 2026.10.2. 시행본",
    "국세기본법 제26조의2 — 2016.7.1.·2018.1.1.·2019.1.1.·2020.1.1. 시행본, 제47조의2 — 2016.7.1.·2019.1.1. 시행본, 제47조의3 — 2016.7.1.·2019.1.1.·2020.1.1. 시행본, 부칙 제16097호(2018.12.31.) 제10조, 제16841호(2019.12.31.) 제7조",
    "국제조세조정에 관한 법률 제2조제1항제1호(국제거래의 뜻) — 2019.1.1. 시행본",
    "국제조세조정에 관한 법률 제34조(전부개정 전 해외금융계좌 신고) — 2016.1.1. 시행본, 2020.6.9. 시행본",
    "국제조세조정에 관한 법률 제35조(전부개정 전 해외금융계좌 과태료) — 2019.1.1.·2020.6.9. 시행본, 제34조의3(출처 소명) — 2020.6.9. 시행본, 부칙 제17651호 제2조·제20조·제29조",
    "소득세법 제165조의2 — 2020.8.28. 시행본, 법인세법 제121조의2 — 2020.1.1. 시행본(전부개정 전 해외현지법인·해외부동산 자료 제출)",
]
LIMITS = [
    f"부과제척기간·가산세율은 2026.10.2. 시행본 기준(조문 번호도 현행) — 역외거래 {_NEW_YEARS.regular}년·{_NEW_YEARS.unfiled}년·{_NEW_YEARS.fraud}년은 {_PERIOD_FROM} 이후 성립분부터(법률 제16097호 부칙 제10조), 부정행위 가산세 {_NEW_RATES.offshore_fraud}%의 '역외거래' 기준은 {_PENALTY_FROM} 이후 거래분부터(법률 제16841호 부칙 제7조)이고 그 전에는 '국제거래'에서 발생한 부정행위만 {_PRIOR_YEARS.fraud}년·{_PRIOR_RATES.offshore_fraud}% — 입력으로는 국제거래인지 가를 수 없어 두 경우를 함께 적는다",
    "2020년분까지(2021.1.1. 전부개정 전)는 해외금융계좌 신고 조문(제34조)과 2020년 시행본의 소득세법 제165조의2·법인세법 제121조의2만 대조했다 — 해외금융계좌의 과태료·소명은 구 제35조(2019.1.1.·2020.6.9. 시행본)·구 제34조의3(2020.6.9. 시행본)과 법률 제17651호 부칙 제2조·제20조·제29조로 대조했다. 해외현지법인·해외부동산의 그때 과태료·소명 조문과 2016~2019년분 제출 조문은 대조하지 않아 '확인 필요'로 돌려준다",
    "부과제척기간 안내는 소득세·법인세 등 일반 세목 기준이다 — 상속세·증여세(명의신탁 증여의제 포함)는 국세기본법 제26조의2제4항·제5항이 따로 정하고, 이 도구는 세목을 입력받지 않아 그 기간을 안내 문구로만 붙인다",
    "신고·자료 제출 의무와 과태료는 2026.1.2. 시행본 기준 — 지난 연도의 기준금액·과태료율은 계산 MCP overseas_account_reporting·overseas_subsidiary_statement가 연도별로 계산한다",
    f"2027년분은 법률 2027.1.1. 시행본까지 대조했다 — 시행령(계좌 기준금액 등)은 2026.2.27. 시행본 기준이라 2027년 개정 여부는 확인 필요. 제91조제4항(해외신탁 과태료 한도 {_OLD_CAP}억원 → {_NEW_CAP}억원)은 {_CAP_FROM} 전의 위반행위에 종전 규정(부칙 제22146호 제4조)",
    "시행령 제92조는 2026.2.27. 시행본만 대조했다 — 지난 연도의 계좌 기준금액은 계산 MCP overseas_account_reporting이 연도별로 본다",
    "고리 1~3의 판정 도구 가운데 2026년까지만 받는 것은 2027년분에 2026년 기준으로 안내한다",
    "신고 대상 금액·지분율·취득가액은 입력받지 않는다 — 요건 문언과 확인할 사실로 돌려준다",
    "'드러날 가능성'은 법정 기준이 아니라 이 도구의 분류다 — 과세당국이 그 자료를 받는 법정 경로(정기 교환, 제출 의무, 외국환 신고)가 있는지로만 나눴고, 실제 조사 선정 기준은 알 수 없다",
    "상대국과 정보교환이 실제로 이루어지는지(조약·협정 체결과 발효)는 확인하지 않는다 — tax_treaty로 조약을 본다",
    "외국환거래법의 신고 의무와 제재는 계산 MCP foreign_exchange_reporting이 맡는다",
    "고리별 판정(거주자, 내국법인, 국내원천소득, 실질 귀속)은 각 도구를 불러야 나온다",
]
APPLICATION = (f"year는 소득·보유가 속하는 과세기간(사업연도)의 연도. {rules.REFORM.year - 1}년분까지는 전부개정 전 조문(해외금융계좌 국제조세조정에 관한 법률 제34조, 해외현지법인·해외부동산 소득세법 제165조의2·법인세법 제121조의2), "
               f"{rules.REFORM.year}년분부터 국제조세조정에 관한 법률 제53조·제58조. 해외부동산은 {_PROPERTY_EDITION} 시행본이 취득·처분 명세(물건별 {rules.TRANSITIONAL_PROPERTY.value.limit_eok}억원 이상), {_PROPERTY_HOLDING_FROM} 시행 개정으로 보유현황이 더해짐"
               f"(시행 전 {rules.TRANSITIONAL_PROPERTY.value.limit_eok}억원 이상으로 취득해 시행 당시 보유 중이면 제출기한이 시행 뒤에 오는 {rules.TRANSITIONAL_PROPERTY.start.year}년분부터 보유현황 제출, 보유현황 과태료는 2023.1.1. 이후 위반부터), "
               f"해외신탁명세는 {_TRUST_FROM} 이후 개시하는 과세기간부터. 2027년분은 법률 2027.1.1. 시행본 기준(시행령은 2026.2.27. 시행본)")


def _old_duties(actor, year=2020):
    """2020년분까지(2021.1.1. 전부개정 전)의 신고·자료 제출 의무. 해외금융계좌 과태료·소명은 구 제34조의3·제35조(2019.1.1.·2020.6.9. 시행본)로 대조, 해외현지법인·해외부동산 제재는 대조하지 않았다."""
    person, law, due = (("거주자(소득세법 제3조제1항 단서의 외국인 거주자는 제외한다)", "소득세법 제165조의2", "종합소득 과세표준 확정신고기한") if actor == "개인"
                        else ("내국법인", "법인세법 제121조의2", "법인세 과세표준 신고기한"))
    unchecked = "과태료·취득자금 출처 소명 조문은 전부개정 전 시행본을 이 도구가 대조하지 않음 — 그해 시행본으로 확인"
    day = date(year, 1, 1)
    account = row_on(day, rules.ACCOUNT_REPORTING)
    property_limit = row_on(day, rules.PROPERTY_STATEMENT).value.limit_eok
    crime = row_on(day, rules.OLD_ACCOUNT_CRIME).value
    account_miss = ("신고기한까지 신고하지 않거나 과소 신고하면 미신고 금액(과소 신고는 신고하여야 할 금액과의 차액)의 100분의 20 이하 과태료(구 제35조제1항 — 구체적 비율은 시행령, 금액은 계산 MCP overseas_account_reporting). "
                    "과세당국이 신고의무 위반금액의 출처 소명을 요구하면(2021.1.1. 이후 하는 소명 요구는 제56조의 '과세당국' 부분 적용 — 법률 제17651호 부칙 제16조, 구 문언은 '납세지 관할 세무서장') 통지받은 날부터 90일 이내(부득이한 사유면 한 차례 60일까지 연장) 소명하고, 소명하지 않거나 거짓 소명한 금액의 100분의 20 과태료(천재지변 등 정당한 사유면 부과하지 않음, 구 제34조의3제2항·제35조제2항). "
                    "과세당국의 과태료 부과를 미리 알기 전에 수정신고·기한 후 신고를 하면 소명 요구 규정을 적용하지 않음(구 제34조의3제3항)"
                    + row_on(day, rules.OLD_ACCOUNT_SOURCE).value
                    + ". 2021.1.1. 이후 소명을 요구하더라도 부칙 제16조에 따라 새 조문(제56조)이 적용되는 것은 요구 주체(과세당국) 부분뿐임"
                    + crime.fine_note
                    + crime.article_note + " — 처벌 대상인지는 tax_crime_guide. 2020년분까지는 전부개정 전 조문으로 안내(법률 제17651호 부칙 제2조: 2021.1.1. 이후 개시 과세연도분부터 새 조문)"
                    + row_on(day, rules.OLD_ACCOUNT_DEADLINE).value
                    + "문언 대조: 구 제35조 2019.1.1.·2020.6.9. 시행본(제1항~제3항은 2014.12.23. 개정 뒤 자구만 바뀜), 구 제34조의3 2020.6.9. 시행본")
    stmt = (f"해외직접투자를 하거나 해외부동산등을 취득·처분(물건별 취득가액 또는 처분가액 {property_limit}억원 이상)한 {person}은 {due}까지 해외현지법인 명세서등"
            "(해외직접투자 명세, 투자받은 외국법인의 재무상황, 손실거래, 해외 영업소 설치현황, 해외부동산등의 투자 명세)을 제출(2020년 시행본). "
            "다만 2021.1.1. 전에 개시한 과세기간·사업연도분으로 그 기한이 2021.1.1.에 아직 지나지 않은 것(2020년분 등)은 과세기간·사업연도 종료일이 속하는 달의 말일부터 6개월 이내"
            "(국제조세조정에 관한 법률 부칙 제17651호 제17조) — 역년이면 2021.6.30.")
    follow = f"제출·보완 요구(기한 다음 날부터 2년 이내)를 받으면 60일 이내 제출({law}제2항·제3항). {unchecked}"
    return {
        "해외금융계좌": {
            "의무": f"해당 연도 매월 말일 중 어느 하루의 해외금융계좌 잔액 합계가 {account.value.balance_limit}을 넘는 거주자·내국법인은 다음 연도 6월 1일~30일에 신고. 명의자와 실질적 소유자가 다르면 둘 다, 공동명의면 각자 보유한 것으로 봄",
            "근거": account.article,
            "면제": "외국인 거주자(소득세법 제3조제1항 단서)와 신고대상 연도 종료일 1년 전부터(2016.1.1. 시행본은 2년 전부터 — 바뀐 해는 그해 조문으로 확인) 국내 거소 기간 합계가 183일 이하인 재외국민, "
                  "국가·지방자치단체·공공기관, 금융회사등, 다른 공동명의자 등의 신고로 본인 계좌정보를 확인할 수 있는 관련자, 다른 법령에 따라 국가의 관리·감독이 가능한 기관(제34조제5항, 2016.1.1.·2020.6.9. 시행본)",
            "미이행": account_miss,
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
    day = date(year, 1, 1)
    reporting = row_on(day, rules.ACCOUNT_REPORTING)
    account = reporting.value
    if account.pre_reform:
        new = _duties(rules.REFORM.year)
        return {**_old_duties(actor, year), "해외신탁": new["해외신탁"]}
    crime_limit = row_on(day, rules.ACCOUNT_CRIME_LIMIT).value
    property_limit = row_on(day, rules.PROPERTY_STATEMENT).value.limit_eok
    exemption = row_on(day, rules.ACCOUNT_EXEMPTION).value
    req = row_on(day, rules.SUBMISSION_REQUEST).value
    explain = ("소명 요구를 받으면 통지받은 날부터 90일 이내(부득이한 사유면 60일 범위에서 한 차례 연장) 소명, 요구받은 금액의 80% 이상을 소명하면 전액 소명으로 봄(제59조제2항·제3항), "
               "소명하지 않거나 거짓 소명한 금액의 20% 과태료(천재지변 등 부득이한 사유가 있으면 부과하지 않음, 제91조제3항). 외국환거래법 제18조에 따라 신고한 금액은 소명 대상에서 빠짐")
    waiver = "기한까지 제출이 불가능한 부득이한 사유가 있으면 과태료를 부과하지 않음"
    cap = row_on(day, rules.TRUST_CAP)
    trust_cap = (f"2026.1.2. 시행본까지 {_OLD_CAP}억원, {_CAP_FROM} 시행본은 {_NEW_CAP}억원(제90조 계좌 과태료 부과대상 금액에 포함된 해외신탁재산은 제외) — "
                 f"{_CAP_FROM} 전의 위반행위(기한까지 미제출·거짓 제출, 자료 요구 불이행)에는 종전 규정(한도 {_OLD_CAP}억원, 부칙 제22146호 제4조), {_NEW_CAP}억원 한도와 괄호의 제외 문구는 {_CAP_FROM} 이후의 위반행위부터"
                 + (f" — 역년 과세기간이면 이 연도분의 제출기한(다음 해 6.30.)이 {_CAP_FROM} 이후라 기한 경과 위반에는 {cap.value}억원 한도" if cap is not rules.PRIOR_TRUST_CAP else ""))
    trust_from = f"{_TRUST_FROM} 이후 개시하는 과세기간·사업연도부터(위탁자가 실질적으로 통제하는 신탁은 그 전에 설정했어도 개시일 현재 유지 중이면 대상, 그 밖의 신탁은 {_TRUST_FROM} 이후 개시 과세기간에 설정한 것부터)"
    return {
        "해외금융계좌": {
            "의무": f"해당 연도 매월 말일 중 어느 하루의 해외금융계좌 잔액 합계가 {account.balance_limit}을 넘는(초과) 거주자·내국법인은 다음 연도 6월 1일~30일에 신고. 거주자·내국법인인지는 신고대상 연도 종료일 기준. "
                  "명의자와 실질적 소유자가 다르면 둘 다, 공동명의면 각자 잔액 전부를 보유한 것으로 봄"
                  + row_on(day, rules.VIRTUAL_ACCOUNT).value,
            "근거": reporting.article + row_on(day, rules.ACCOUNT_DECREE_NOTE).value,
            "면제": f"외국인 거주자(소득세법 제3조제1항 단서), 신고대상 연도 종료일 1년 전부터 국내 거소 기간 합계가 {exemption.days}일 이하인 재외국민"
                  + row_on(day, rules.INTERNATIONAL_STAFF).value
                  + ", 국가·지방자치단체·공공기관, 국제적 합의로 설립된 기관(제2호나목"
                  + row_on(day, rules.INTERNATIONAL_ORG_NOTE).value
                  + "), 금융회사등, 다른 법령에 따라 국가의 관리·감독이 가능한 기관(제5호), 다른 공동명의자 등의 신고로 본인 계좌정보를 확인할 수 있는 관련자"
                  + exemption.note.format(days=exemption.days)
                  + "(제54조)",
            "미이행": "미신고·과소신고 금액의 20% 이하 과태료(제90조제1항). 과세당국이 위반금액의 출처 소명을 요구하면 요구받은 날부터 90일 이내(부득이한 사유면 60일 범위에서 한 차례 연장) 소명 — "
                    "수정신고·기한 후 신고를 했으면 소명 요구 대상이 아님(과태료 부과를 미리 알고 한 신고는 제외, 제56조). 소명하지 않거나 거짓 소명하면 그 금액의 20% 과태료(제90조제2항 — 천재지변 등 부득이한 사유가 있으면 부과하지 않음, 80% 소명 간주 규정은 없음). "
                    f"신고의무 위반금액이 {crime_limit}억원을 넘으면 2년 이하 징역 또는 위반금액의 13%~20% 벌금, 정당한 사유가 있으면 처벌하지 않음(조세범 처벌법 제16조제1항), 징역형과 벌금형을 병과할 수 있음(제2항) — 처벌되거나 통고처분을 이행하면 제90조제1항 과태료는 부과하지 않음(제90조제4항)",
            "도구": "계산 MCP overseas_account_reporting",
            "자료 경로": "조세조약에 따른 상호주의 정기 금융정보 교환 대상(제36조제6항) — 체약상대국 금융회사의 계좌 정보가 정기 교환으로 들어올 수 있음"},
        "해외현지법인": {
            "의무": "해외직접투자를 한 거주자(소득세법 제3조제1항 단서의 외국인 거주자는 제외)·내국법인은 과세기간·사업연도 종료일이 속하는 달의 말일부터 6개월 이내에 해외직접투자 명세, 투자받은 외국법인의 재무 상황, 손실거래, 해외 영업소 설치 현황 등을 제출"
                  + row_on(day, rules.SUBSIDIARY_DISPOSAL).value,
            "근거": "국제조세조정에 관한 법률 제58조제1항",
            "미이행": "5천만원 이하 과태료 — 제58조제1항제1호~제4호 자료(해외직접투자 명세, 외국법인 재무 상황, 손실거래)는 지분 10% 이상을 직접·간접 소유한 경우만, 제5호·제6호 자료(해외 영업소 설치 현황 등)는 지분 조건 없음(제91조제1항). "
                    + waiver + ". 제출·보완 요구를 받으면 60일 이내 제출(" + req + "). "
                    "취득자금 출처 소명은 외국환거래법 제3조제1항제18호가목의 해외직접투자를 한 자가 지분 10% 이상을 직접·간접 소유하고 제1호 자료(해외직접투자의 명세)를 기한까지 내지 않거나 거짓으로 낸 경우만 — 소명 요구일 전 10년 이내에 취득한 주식·출자지분의 취득에 든 금액(제59조제1항제1호). " + explain,
            "도구": "계산 MCP overseas_subsidiary_statement",
            "자료 경로": "외국환거래법에 따른 해외직접투자 신고 자료가 따로 있음(제59조제1항은 외국환거래법 제18조에 따라 신고한 금액을 소명 대상에서 뺌)"},
        "해외부동산": {
            "의무": f"외국에 있는 부동산·권리를 취득해 보유하거나 처분한 거주자(소득세법 제3조제1항 단서의 외국인 거주자는 제외)·내국법인은 과세기간·사업연도 종료일이 속하는 달의 말일부터 6개월 이내에 제출 — 취득가액 {property_limit}억원 이상이면 취득·투자운용(임대 포함)·처분 명세와 종료일 현재 보유현황, "
                  f"취득가액 {property_limit}억원 미만이고 처분가액 {property_limit}억원 이상이면 처분 명세",
            "근거": "국제조세조정에 관한 법률 제58조제2항",
            "미이행": "취득가액·처분가액·투자운용 소득의 10% 이하 과태료(1억원 한도, 제91조제2항). " + waiver + ". 제출·보완 요구를 받으면 60일 이내 제출(" + req + "). "
                    "취득자금 출처 소명은 제58조제2항제1호 또는 제2호의 자료(처분 명세만 내는 경우 포함)를 기한까지 내지 않거나 거짓으로 낸 경우 — 소명 요구일 전 10년 이내에 취득한 해외부동산등의 취득에 든 금액(제59조제1항제2호). " + explain,
            "도구": "law_article(law_name='국제조세조정에 관한 법률', article='제58조')",
            "자료 경로": "외국환거래법에 따른 자본거래(해외부동산 취득) 신고 자료가 따로 있음(제58조제2항은 외국환거래법 제3조제1항제19호의 자본거래를 전제)"
},
        "해외신탁": {
            "의무": "외국 법령에 따른 신탁(신탁법에 따른 신탁과 유사한 것)을 설정하거나 재산을 이전한 거주자(소득세법 제3조제1항 단서의 외국인 거주자는 제외)·내국법인(위탁자)은 과세기간·사업연도 종료일이 속하는 달의 말일부터 6개월 이내에 해외신탁명세 제출 — "
                  "위탁자가 신탁재산을 실질적으로 통제하는 등 요건을 갖춘 신탁은 설정일부터 종료일까지 매 과세기간, 그 밖의 신탁은 설정일이 속하는 과세기간. "
                  "위탁자가 여럿이면 각자 제출하되 일부가 낸 것을 세무서장이 확인하면 나머지는 면제(제58조제4항). 명세를 낼 때 해외금융계좌정보를 함께 내면 계좌 신고는 면제(제54조제6호)",
            "근거": "국제조세조정에 관한 법률 제58조제3항·제4항, 부칙 제19928호 제3조",
            "미이행": "해외신탁재산 가액의 10% 이하 과태료(제91조제4항, 한도 " + trust_cap + "). " + waiver + "(불필요하다고 인정되는 경우 포함). 제출·보완 요구를 받으면 60일 이내 제출(제58조제5항·제6항). "
                    "취득자금 출처 소명은 해외신탁명세를 기한까지 내지 않거나 거짓으로 낸 경우 — 소명 요구일 전 10년 이내에 설정한 해외신탁의 신탁재산 취득에 든 금액(제59조제1항제3호). " + explain,
            "도구": "law_article(law_name='국제조세조정에 관한 법률', article='제58조')",
            "자료 경로": "정기 교환이나 외국환 신고처럼 자료가 따로 들어오는 법정 경로를 이 도구가 확인하지 못함 — 요청에 따른 조세정보 교환(제36조제1항, 실제소유자 정보 포함)에 달림",
            "적용 시기": trust_from},
    }


def _exposure(holding, structures, outside=False, year=YEAR_MAX):
    """과세당국이 자료를 받는 법정 경로가 있는지로 나눈 등급."""
    if outside:
        return {"대상": holding, "등급": "해당 없음", "이유": "비거주자·외국법인은 신고·자료 제출 의무자가 아니어서 신고 자료와 대조하는 이 분류의 대상이 아님 — 실질 귀속자가 거주자·내국법인으로 바뀌면 다시 봄"}
    day = date(year, 1, 1)
    if holding == "해외신탁" and not row_on(day, rules.TRUST_FILING).value:
        return {"대상": holding, "등급": "해당 없음", "이유": f"해외신탁명세 제출은 {_TRUST_FROM} 이후 개시하는 과세기간부터라 {year}년분에는 제출 의무도, 대조할 제출 자료도 없음 — 이 분류(제출 자료와 대조)의 대상이 아니라는 뜻이고 드러나지 않는다는 뜻은 아님. 요청에 따른 조세정보 교환과 자금 출처 확인에 달림"}
    hidden = [s for s in structures if s in ("차명재산", "명의위장 사업자", "기지회사")]
    old = row_on(day, rules.ACCOUNT_REPORTING).value.pre_reform
    a_exch, a_req, a_both = (("현행 제36조제6항, 그해 시행본 조문은 대조하지 않음", "현행 제36조제1항, 그해 시행본 조문은 대조하지 않음", "2021.1.1. 전부개정 전 제34조제4항") if old
                             else ("제36조제6항", "제36조제1항", "제53조제2항제1호"))
    if holding == "해외금융계좌":
        grade, why = "높음", f"정기 금융정보 교환 대상({a_exch})이고 계좌 신고와 대조됨"
    elif holding in ("해외현지법인", "해외부동산"):
        grade, why = "높음", "외국환거래법 신고 자료가 따로 있고 명세 제출 의무와 대조됨"
    else:
        grade, why = "중간", "자료가 따로 들어오는 법정 경로가 확인되지 않음 — 요청에 따른 조세정보 교환과 자금 출처 소명 요구에 달림"
    if hidden and holding == "해외금융계좌":
        why += (f". {', '.join(hidden)} 구조여도 명의자와 실질적 소유자가 각각 그 계좌를 보유한 것으로 보아({a_both}) 거주자·내국법인이고 잔액 기준을 넘으면 각자 신고 대상이고, "
                f"체약상대국과 교환하는 조세정보에는 실제소유자 정보가 포함됨({a_req})")
    elif hidden and grade == "높음":
        grade, why = "중간", why + f". 다만 {', '.join(hidden)} 구조로 본인 명의 신고 자료가 없으면 요청에 따른 조세정보 교환({a_req}, 실제소유자 정보)에 달림"
    return {"대상": holding, "등급": grade, "이유": why}


def _basis_date(value, name):
    if value is None:
        return None
    try:
        day = date.fromisoformat(value)
    except (TypeError, ValueError):
        day = None
    if day is None or day.isoformat() != value:
        raise ValueError(f"{name}는 실제 날짜를 YYYY-MM-DD 형식으로 입력")
    return day


def guide(year=None, actor=None, status=None, structures=None, holdings=None, unreported=None, unreported_account_amount=None,
          no_return=None, fraud=None, treaty_country=None, today=None, *, accrued_on=None, traded_on=None):
    try:
        accrued = _basis_date(accrued_on, "accrued_on")
        traded = _basis_date(traded_on, "traded_on")
    except ValueError as error:
        return input_error(str(error))
    if year is None or actor is None:
        return {"고리": ["1. 사람·법인이 국내법에 닿는가 — 거주자·내국법인이면 국내외 모든 소득, 비거주자·외국법인이면 국내원천소득만",
                       "2. 소득이 닿는가 — 국내원천소득 구분, 국내사업장, 조세조약의 과세권 배분",
                       "3. 귀속 바로잡기 — 명의·구조가 실질과 다르면 실질 귀속자 기준, 특수관계 거래는 정상가격, 저세율국 유보소득은 배당간주",
                       "4. 드러내기 — 해외금융계좌·해외현지법인·해외부동산·해외신탁의 신고·자료 제출, 미이행 제재, 제척기간·가산세"],
                "신고·자료 제출": _duties(YEAR_MAX), "적용 기준": APPLICATION,
                "안내": "year(2016~2027)와 actor(개인·법인), 구조(structures)·보유(holdings)를 넣으면 고리별로 부를 도구와 확인할 사실을 돌려줍니다.", "한계": LIMITS, "확인 시행본": VERIFIED, offshore_basis.FIELD: []}
    try:
        year = int(year)
    except (TypeError, ValueError):
        return input_error("year는 2016~2027 정수")
    if not YEAR_MIN <= year <= YEAR_MAX:
        return out_of_scope("year는 2016~2027")
    if actor not in ACTORS:
        return input_error("actor는 개인 | 법인")
    if status is not None and status not in STATUSES:
        return input_error(f"status는 {' | '.join(STATUSES)}")
    structures, holdings = list(structures or []), list(holdings or [])
    unreported = list(unreported or [])
    for name, vals, ok in (("structures", structures, STRUCTURES), ("holdings", holdings, HOLDINGS), ("unreported", unreported, HOLDINGS)):
        for v in vals:
            if v not in ok:
                return input_error(f"{name} 값은 {' | '.join(ok)}")
    if unreported_account_amount is not None and unreported_account_amount < 0:
        return input_error("unreported_account_amount는 0 이상(원)")
    if unreported_account_amount and "해외금융계좌" not in unreported:
        unreported.append("해외금융계좌")          # 미신고 금액을 넣었으면 계좌 미신고로 본다
    holdings = list(dict.fromkeys(holdings + unreported))
    unreported = list(dict.fromkeys(unreported))
    country = treaty_country
    cargs = {"country": country} if country else {}
    cmore = {} if country else {"추가로 넣을 인자": ["country — 상대국(한글)"]}
    inside = status == "거주자·내국법인"
    day = date(year, 1, 1)
    ly = min(year, LINK_YEAR_MAX)
    lnote = {} if year <= LINK_YEAR_MAX else {"안내": f"이 도구는 {LINK_YEAR_MAX}년까지 받음 — {LINK_YEAR_MAX}년 기준으로 안내, {year}년 개정 여부 확인 필요"}
    who = "거주자" if actor == "개인" else "내국법인"

    # 고리 1
    tool1 = ({"도구": "residency_check", "인자": {"judgment_year": year}, "용도": "주소·거소 183일·생활관계로 거주자인지, 조약상 이중거주면 어느 나라 거주자인지"} if actor == "개인"
             else {"도구": "corporate_residence_guide", "인자": {"year": ly}, **lnote, "용도": "본점·주사무소·실질적 관리장소로 내국법인인지"})
    link1 = {"고리": "1. 국내법에 닿는가", "상태": status or "확인 필요",
             "효과": (f"{who} — 국내외 모든 소득이 과세 대상" + ("(비영리내국법인은 수익사업 소득과 토지등 양도소득, 국가·지방자치단체는 납세의무 없음 — 법인세법 제3조제2항·제4조)" if actor == "법인" else "") if inside else "국내원천소득만 과세 대상" if status else f"{who}인지에 따라 과세 범위가 갈림"),
             "부를 도구": [tool1], "확인할 사실": ([] if status else (
                 ["국내 주소·가족·자산·직업, 국내 체류일수, 상대국에서의 거주자 지위"] if actor == "개인"
                 else ["등기상 본점, 이사회 개최지, 최고경영자·고위 관리자의 업무 장소, 회계서류 보관 장소"]))}

    # 고리 2
    if inside:
        tools2 = [{"도구": "계산 MCP foreign_tax_credit" if actor == "법인" else "계산 MCP individual_foreign_tax_credit", "용도": "국외원천소득에 외국에서 낸 세액의 공제"},
                  {"도구": "tax_treaty", "인자": cargs, **cmore, "용도": "원천지국 과세권과 제한세율"}]
        effect2 = "국외에서 생긴 소득도 신고 대상 — 원천지국에서 낸 세금은 외국납부세액공제"
    elif status:
        tools2 = [{"도구": "domestic_source_income_guide", "인자": {"year": ly, "recipient": "비거주자" if actor == "개인" else "외국법인"}, **lnote, "용도": "소득이 어느 호의 국내원천소득인지와 과세방식"},
                  {"도구": "permanent_establishment_guide", "인자": {"year": ly, "taxpayer": "비거주자" if actor == "개인" else "외국법인"}, **lnote, "용도": "국내사업장이 있어 신고납부 대상인지"},
                  {"도구": "treaty_withholding_rates", "인자": cargs, **cmore, "용도": "조약 제한세율"}]
        effect2 = ("국내원천소득에 해당하는 것만 과세 — 국내사업장이 있거나 국내원천 부동산소득이 있으면 신고납부(그때도 원천징수되는 소득은 따로 과세), 그 밖에는 지급자가 원천징수. "
                   + ("퇴직소득·부동산등양도소득은 거주자와 같은 방법으로 분류과세(소득세법 제121조제2항~제4항)" if actor == "개인"
                      else "다만 부동산등양도소득을 개인(거주자·비거주자)이 지급하면 지급자의 원천징수 대상이 아님(법인세법 제98조제1항 괄호). 근거: 법인세법 제91조제1항~제3항, 제98조제1항"))
    else:
        tools2 = [{"도구": "domestic_source_income_guide", "인자": {"year": ly, "recipient": "비거주자" if actor == "개인" else "외국법인"}, **lnote, "용도": "고리 1이 비거주자·외국법인으로 정해지면 — 국내원천소득 구분"},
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
            tools3.append({"도구": "substance_attribution_guide", "인자": {"year": ly, "scenario": s}, **lnote, "용도": f"{s} — 명의자가 아닌 실질 귀속자에게 과세되는지"})
    if "차명재산" in structures:
        tools3.append({"도구": "nominee_trust_guide", "용도": "주식 등 명의신탁이면 증여의제 요건"})
        facts3.append("명의자와 실제 자금 출처, 명의를 빌린 이유")
    if ("기지회사" in structures or "해외현지법인" in holdings) and not (status and not inside):     # 배당간주는 내국인이 출자한 경우만(제27조제1항)
        tools3.append({"도구": "cfc_requirements_guide", "인자": {"year": ly}, "용도": "특정외국법인 요건·적용 배제·예외적 적용 판정 — 결과 인자를 계산 MCP에 그대로 넘김"})
        tools3.append({"도구": "계산 MCP cfc_deemed_dividend", "용도": "저세율국 법인에 유보한 소득의 배당간주(지분 10% 이상)"})
        facts3.append("외국법인 소재지의 실제 부담세액, 지분율(10%는 내국인의 특수관계인이 직접 보유한 지분을 합쳐 판단), 그 외국법인이 내국인과 특수관계인지, 현지의 인적·물적 시설과 사업 내용")
    if "해외신탁" in holdings and row_on(date(ly, 1, 1), rules.TRUST_CFC).value and not (status and not inside):
        # 제27조제3항(2021.12.21. 개정) — 외국신탁의 수익권을 보유하면 신탁재산별로 하나의 외국법인으로 보아 배당간주 규정 적용
        tools3.append({"도구": "law_article", "인자": {"law_name": "국제조세조정에 관한 법률", "article": "제27조", "as_of": f"{ly}1231"},
                       "용도": "외국신탁(법인세법 제5조제2항 각 호의 신탁과 유사한 것)의 수익권을 직접·간접 보유하면 신탁재산별로 각각 하나의 외국법인으로 보아 특정외국법인 배당간주를 적용(제3항) — 2021.12.21. 개정의 적용 시작 사업연도는 부칙으로 확인"})
        facts3.append("해외신탁의 수익권을 누가 보유하는지와 신탁 소재지의 실제 부담세액")
    if "기지회사" in structures and actor == "개인":
        tools3.append({"도구": "corporate_residence_guide", "인자": {"year": ly}, **lnote, "용도": "그 외국법인의 실질적 관리장소가 국내인지"})
    if any(s in structures for s in ("도관회사", "우회거래")):
        facts3.append("중간 법인의 실체(직원·시설·위험 부담)와 그 단계를 둔 사업상 이유, 직접 거래했을 때의 세 부담")
    link3 = {"고리": "3. 귀속 바로잡기", "상태": "확인 필요" if tools3 else "해당 구조 입력 없음",
             "효과": "명의·형식이 실질과 다르면 실질 귀속자 기준으로 고리 1·2를 다시 돌림" if tools3 else "명의·구조에 특이점이 없으면 고리 1·2의 결과대로",
             "부를 도구": tools3, "확인할 사실": facts3}

    # 고리 4
    duties = _duties(year, actor)
    account = row_on(day, rules.ACCOUNT_REPORTING).value
    old = account.pre_reform
    crime_limit = rules.CRIME_ARTICLE_16.value if old else row_on(day, rules.ACCOUNT_CRIME_LIMIT).value
    over_limit = not old and unreported_account_amount is not None and unreported_account_amount > crime_limit * 100_000_000
    trust_filing = row_on(day, rules.TRUST_FILING)
    property_rule = row_on(day, rules.PROPERTY_STATEMENT)
    today = today or _law.today_date()        # 기한은 한국 날짜 기준
    # 해외금융계좌 신고기한·역년 기준 자료 제출기한(다음 연도 6.30.) — 그날이 토·일요일·공휴일이면 다음 날(국세기본법 제5조제1항)
    due = roll_deadline(date(year + 1, 6, 30))[0]
    due_text = f"{year + 1}.6.30." + ("" if due.day == 30 else f" — 휴일이라 {due.year}.{due.month}.{due.day}.까지")
    not_due = today <= due
    J, tools4 = [], []
    if not inside and status:
        note4 = "비거주자·외국법인은 해외금융계좌 신고·해외현지법인 등 자료 제출 의무자가 아님(의무자는 거주자·내국법인)"
    else:
        note4 = None
    for h in holdings:
        d = duties[h]
        if h == "해외신탁" and not trust_filing.value:
            J.append(_j(h, "해당 없음", f"해외신탁명세 제출은 {_TRUST_FROM} 이후 개시하는 과세기간부터 — {year}년분은 의무 없음", trust_filing.addendum))
            continue
        if not inside and status:
            J.append(_j(h, "해당 없음", note4, d["근거"]))
            continue
        if h in ("해외현지법인", "해외부동산") and not row_on(day, rules.STATEMENT_CHECKED).value:
            law, art = d["근거"].split("제1항")[0].split(" ")
            J.append(_j(h, "확인 필요", f"{year}년분의 자료 제출 조문은 이 도구가 대조하지 않음(2020년 시행본의 {law} {art}만 대조) — 그해 시행본으로 의무 범위와 기준금액 확인"
                        + (". 제출하지 않았다고 입력" if h in unreported else ""), f"{law} {art}(2020년 시행본으로만 대조)"))
            tools4.append({"도구": f"law_article(law_name='{law}', article='{art}', as_of='{year}1231')", "용도": f"{h} — {year}년 시행본의 제출 의무"})
            continue
        if h == "해외부동산" and property_rule.value.transitional:
            late = (f"{property_rule.start.year}년분은 {_PROPERTY_EDITION} 시행본 제58조제1항에 따라 물건별 취득가액·처분가액 {property_rule.value.limit_eok}억원 이상인 해외부동산등의 취득·처분 명세 제출. "
                    f"보유현황은 {_PROPERTY_HOLDING_FROM} 전에 {property_rule.value.limit_eok}억원 이상으로 취득해 {_PROPERTY_HOLDING_FROM} 당시 보유 중이면 {property_rule.start.year}년분(기한이 {_PROPERTY_HOLDING_FROM} 이후)부터 제출, 보유현황 미제출 과태료는 2023.1.1. 이후 위반부터")
            if status is None:
                J.append(_j(h, "확인 필요" if h in unreported else "의무 확인", ("제출하지 않았다고 입력 — 거주자·내국법인으로 정해지면 미이행. " if h in unreported else "") + late,
                            f"{property_rule.article}, {property_rule.addendum}"))
            else:
                J.append(_j(h, ("확인 필요" if not_due else "미이행") if h in unreported else "의무 확인",
                            ((f"제출하지 않았다고 입력했으나 기한(역년 기준 {due_text})이 아직 지나지 않음 — " if not_due else "제출하지 않았다고 입력 — ") if h in unreported else "") + late
                            + (". 과태료 금액은 2021년 시행본의 과태료 조문으로 확인" if h in unreported and not not_due else ""),
                            f"{property_rule.article}, {property_rule.addendum}"))
            tools4.append({"도구": "law_article(law_name='국제조세조정에 관한 법률', article='제58조', as_of='20211231')", "용도": f"{h} — 2021년 시행본의 제출 의무"})
            continue
        if h in unreported and not_due:
            J.append(_j(h, "확인 필요", f"신고·제출하지 않았다고 입력했으나 {year}년분의 기한(역년 기준 {due_text})이 아직 지나지 않음 — 기한까지 신고·제출하면 미이행이 아님"
                        + ("" if h == "해외금융계좌" else "(사업연도가 역년과 다르면 종료일이 속하는 달의 말일부터 6개월)") + ". " + d["의무"], d["근거"]))
        elif h in unreported and status is None:
            # 1. 거주자·내국법인인지 정해지지 않았으면 미이행·처벌을 단정하지 않는다
            reason = "신고·제출하지 않았다고 입력 — 의무자는 거주자·내국법인이라 고리 1이 정해져야 미이행으로 확정. 거주자·내국법인이면: " + d["미이행"]
            if h == "해외금융계좌" and unreported_account_amount is not None and old:
                reason += f". 위반금액 {_won(unreported_account_amount)} — 처벌 대상인지는 그해 시행본으로 확인(tax_crime_guide)"
            elif h == "해외금융계좌" and unreported_account_amount is not None:
                reason += (f". 위반금액 {_won(unreported_account_amount)} — {crime_limit}억원 초과라 거주자·내국법인이면 형사처벌 대상(정당한 사유가 있으면 제외)"
                           if over_limit else f". 위반금액 {_won(unreported_account_amount)} — {crime_limit}억원 이하라 형사처벌 대상 아님(과태료)")
            J.append(_j(h, "확인 필요", reason, d["근거"] + ("" if old else ", 제90조, 조세범 처벌법 제16조" if h == "해외금융계좌" else ", 제59조, 제91조")))
        elif h in unreported:
            reason = "신고·제출하지 않았다고 입력 — " + d["미이행"]
            if h == "해외금융계좌" and unreported_account_amount is not None and old:
                reason += f". 위반금액 {_won(unreported_account_amount)} — 처벌 대상인지는 그해 시행본으로 확인(tax_crime_guide)"
            elif h == "해외금융계좌" and unreported_account_amount is not None:
                reason += (f". 위반금액 {_won(unreported_account_amount)} — {crime_limit}억원 초과라 형사처벌 대상(정당한 사유가 있으면 제외)"
                           if over_limit else f". 위반금액 {_won(unreported_account_amount)} — {crime_limit}억원 이하라 형사처벌 대상 아님(과태료)")
            J.append(_j(h, "미이행", reason, d["근거"] + ("" if old else ", 제90조, 조세범 처벌법 제16조" if h == "해외금융계좌" else ", 제59조, 제91조")))
        else:
            J.append(_j(h, "의무 확인", d["의무"], d["근거"]))
        tools4.append({"도구": d["도구"], "용도": f"{h} 신고·제출 의무와 기한" + ("·과태료" if h in ("해외금융계좌", "해외현지법인") else "")})
    if "해외금융계좌" in unreported and not not_due and not (status and not inside) and (old or unreported_account_amount is None or over_limit):
        args = {"act_date": (due + timedelta(days=1)).isoformat(), "offense": "해외금융계좌 신고의무 불이행"}      # 신고기한(다음 연도 6.30., 휴일이면 다음 날)이 지난 날
        if unreported_account_amount is not None:
            args["unreported_amount"] = unreported_account_amount
        tools4.append({"도구": "tax_crime_guide", "인자": args, "용도": f"해외금융계좌 신고의무 불이행의 처벌({crime_limit}억원 초과)·정당한 사유·공소시효 — act_date는 신고기한(다음 연도 6월 30일, 휴일이면 그 다음 날)이 지난 날"})
    offshore = bool(holdings or any(s in structures for s in ("기지회사", "도관회사", "우회거래", "특수관계 거래")))
    limitation = row_on(day, rules.LIMITATION).value
    rates = row_on(day, rules.PENALTY).value
    years = limitation.periods if offshore else limitation.domestic
    intl_period = offshore and fraud and limitation.international_only
    intl_pen = offshore and fraud and rates.international_only
    if fraud:
        period = f"{years.fraud}년"
        pen = f"{rates.offshore_fraud if offshore else rates.fraud}%"
        if intl_period:
            period = (f"국제거래에서 발생한 부정행위면 {years.fraud}년, 국제거래가 아니면(거주자 사이의 국외 자산 매매·임대차, 국외 제공 용역 관련 거래 등) {limitation.domestic.fraud}년 — {_PERIOD_THROUGH}까지 납세의무가 성립한 분은 "
                      "'역외거래'가 아니라 '국제거래' 기준(제26조의2제1항제1호 2016.7.1.·2018.1.1. 시행본, 법률 제16097호 부칙 제10조)")
        if intl_pen:
            pen = (f"국제거래에서 발생한 부정행위면 {rates.offshore_fraud}%, 국제거래가 아니면 {rates.fraud}% — {_PENALTY_THROUGH}까지 거래분은 '역외거래'가 아니라 '국제거래' 기준"
                   f"(제47조의2제1항제1호·제47조의3제1항제1호가목 2019.1.1. 시행본 — 2016.7.1. 시행본도 같은 기준, '역외거래'로 넓힌 개정규정은 {_PENALTY_FROM} 이후 거래분부터, 법률 제16841호 부칙 제7조)")
        pen_rate = f"그 비율({rates.offshore_fraud}% 또는 {rates.fraud}%)" if intl_pen else pen
        limit = (f"부정행위로 포탈 — 부과제척기간 {period}(국세기본법 제26조의2제2항제2호 — 포탈한 국세가 법인세이면 법인세법 제67조에 따라 처분된 금액의 소득세·법인세도 같은 기간), "
                 f"부정 무신고·과소신고 가산세 {pen}(제47조의2제1항제1호·제47조의3제1항제1호 — 부정 과소신고는 부정행위분 {pen_rate}에 나머지 과소신고분 {rates.underreported}%를 더함)")
    elif no_return:
        limit = f"무신고 — 부과제척기간 {years.unfiled}년(국세기본법 제26조의2제2항제1호), 무신고가산세 {rates.unfiled}%(제47조의2제1항제2호)"
    else:
        limit = f"신고는 했고 부정행위가 아니면 — 부과제척기간 {years.regular}년(국세기본법 제26조의2제1항), 과소신고가산세 {rates.underreported}%(제47조의3제1항제2호)"
    if actor == "법인" and (fraud or no_return):
        limit += (f". 법인세 신고분은 수입금액 기준과 견줌 — 무신고는 위 비율 금액과 수입금액의 1만분의 {rates.revenue_fraud}(부정행위)·1만분의 {rates.revenue_unfiled}(그 밖) 중 큰 금액(제47조의2제2항제1호)"
                  + (f", 부정 과소신고는 부정행위분 금액과 부정 과소신고 수입금액의 1만분의 {rates.revenue_fraud} 중 큰 금액에 나머지 과소신고분 {rates.underreported}%를 더함(제47조의3제2항제1호)" if fraud else ""))
    if offshore:
        limit += ". 역외거래 기준(국제거래와, 거주자 사이라도 국외 자산의 매매·임대차·국외 제공 용역 관련 거래)"
        if limitation.international_only:
            limit += f" — 역외거래의 {_NEW_YEARS.regular}년·{_NEW_YEARS.unfiled}년은 {_PERIOD_FROM} 이후 납세의무 성립분부터(국세기본법 부칙 제16097호 제10조)라 이 연도는 {years.regular}년·{years.unfiled}년(부정행위 {years.fraud}년도 그때는 '국제거래에서 발생한 부정행위'만 — 국제거래가 아닌 거주자 사이의 국외 자산·용역 거래는 {limitation.domestic.fraud}년, 국세기본법 제26조의2제1항제1호 2018.1.1. 시행본), 정확한 만료일은 계산 MCP assessment_limitation"
    if offshore and actor == "법인" and row_on(day, rules.FISCAL_YEAR_NOTICE).value:
        # 사업연도가 역년과 다르면 연도 하나로 가를 수 없음 — 제척기간은 종료일(납세의무 성립), 가산세는 거래일로 가른다(연도 라벨을 가정하지 않음)
        limit += (f". 사업연도가 역년과 다르면 연도가 아니라 날짜로 가름 — 부과제척기간은 사업연도 종료일(법인세 납세의무 성립)이 {_PERIOD_FROM} 이후면 역외거래 기준(일반 {_NEW_YEARS.regular}년·무신고 {_NEW_YEARS.unfiled}년·부정행위 {_NEW_YEARS.fraud}년), "
                  f"{_PERIOD_THROUGH} 이전이면 일반 {_PRIOR_YEARS.regular}년·무신고 {_PRIOR_YEARS.unfiled}년이고 부정행위 {_PRIOR_YEARS.fraud}년은 국제거래에서 발생한 것만(법률 제16097호 부칙 제10조)"
                  + (f"; 부정행위 가산세는 거래일이 {_PENALTY_FROM} 이후인 거래분이면 역외거래 기준 {_NEW_RATES.offshore_fraud}%, {_PENALTY_THROUGH} 이전 거래분이면 국제거래에서 발생한 것만 {_PRIOR_RATES.offshore_fraud}%이고 그 밖은 {_PRIOR_RATES.fraud}%(법률 제16841호 부칙 제7조)" if fraud else ""))
    if offshore:
        limit += (". 위 기간이 끝이 아님 — 역외거래와 관련해 기간이 지나기 전에 외국 권한 있는 당국에 조세정보를 요청해 요청한 날부터 2년이 지나기 전까지 받으면 받은 날부터 1년(국세기본법 제26조의2제6항제6호 — 2019.1.1. 이후 요청분부터 도입(부칙 제16097호 제4조제1항 — 당시 제2항제6호), "
                  "'기간'이 무신고·부정행위 기간(제2항)까지 포함하는 것은 2025.1.1. 이후 발생한 역외거래의 요청분부터이고 그 전 거래는 제1항의 기간이 지나기 전 요청만(부칙 제20611호 제4조)), "
                  "조세조약에 부합하지 않는 과세의 원인이 되는 조치가 있음을 안 날부터 3년 이내(조세조약에서 따로 정하면 그에 따름)에 신청된 상호합의가 이루어지면 상호합의 절차 종료일부터 1년(같은 항 제2호) 동안 경정 등 처분 가능")
    limit += (". 상속세·증여세(명의신탁 증여의제 포함)는 따로 — 원칙 10년, 부정행위·무신고는 15년, 거짓신고·누락신고는 그 부분만 15년(국세기본법 제26조의2제4항), "
              "부정행위로 포탈하고 국외 재산·제3자 명의 재산·명의신탁 증여의제 등에 해당하며 재산가액 합계가 50억원을 넘으면 안 날부터 1년(제5항 — 상속인이나 증여자 및 수증자가 사망한 경우는 제외)")
    tools4.append({"도구": "계산 MCP assessment_limitation", "인자": {"offshore": offshore, "case": "부정행위" if fraud else "무신고" if no_return else "일반"},
                   "추가로 넣을 인자": ["due_date — 그 세목의 법정신고기한"], "용도": "부과제척기간 만료일(소득세·법인세 등 — 상속세·증여세는 위 기간)"
                   + (f" — {_PERIOD_THROUGH}까지 성립분의 부정행위는 국제거래에서 발생한 것일 때만 offshore=true({years.fraud}년), 국제거래가 아니면 offshore=false({limitation.domestic.fraud}년)로 넣음" if intl_period else "")})
    if fraud:
        tools4.append({"도구": "tax_crime_guide", "인자": {"offense": "조세포탈"}, "추가로 넣을 인자": ["act_date — 기수 시기(신고·납부기한이 지난 날)"], "용도": "조세포탈 처벌과 가중 기준"})
    link4 = {"고리": "4. 드러내기", "상태": ("미이행 있음" if any(x["판정"] == "미이행" for x in J) else "확인 필요" if any(x["판정"] == "확인 필요" for x in J)
                                        else "의무 확인" if any(x["판정"] == "의무 확인" for x in J) else "해당 없음" if J else "보유 입력 없음"),
             "효과": limit, "부를 도구": tools4,
             "확인할 사실": ["해외 자산별 취득일·취득가액·자금 출처와 외국환 신고 여부"] + (["해외신탁의 설정일과 위탁자가 신탁재산을 실질적으로 통제하는지"] if "해외신탁" in holdings else [])
                    + (["외국인 거주자(소득세법 제3조제1항 단서)에 해당하는지 — " + ("해당하면 해외현지법인·해외부동산·해외신탁 자료 제출 의무자가 아니고(제58조제1항)" if not old else "해당하면 해외현지법인·해외부동산 자료 제출 의무자에서 빠지는지는 그 해 시행본으로 확인하고") + (" 해외금융계좌 신고도 면제(제54조제1호가목)" if not old else " 해외금융계좌 신고 면제 요건(2021.1.1. 전부개정 전 제34조제5항제1호 — 국내 거소 기간 조건 포함)도 그 해 시행본으로 확인")] if actor == "개인" and holdings else [])
                    + ([f"해외금융계좌: 매월 말일 잔액 합계의 최고액이 {account.balance_limit}을 넘는지, 신고 면제 사유(제54조)에 해당하는지"] if "해외금융계좌" in holdings and not old else [])
                    + (["해외현지법인: 지분율(직접·간접 10% 이상인지)과 내지 않은 자료가 제58조제1항 몇 호의 자료인지"] if "해외현지법인" in holdings and not old else [])
                    + ([f"해외부동산: 물건별 취득가액·처분가액이 {property_rule.value.limit_eok}억원 이상인지"] if "해외부동산" in holdings and not old else []) + [ "과세기간별 신고 여부(무신고·과소신고)와 부정행위에 해당할 사정(차명, 이중장부, 거짓 증빙 등)"]
                    + (["부정행위가 국제거래에서 발생했는지 — 국제거래는 거래 당사자의 어느 한쪽이나 양쪽이 비거주자·외국법인(그 국내사업장은 제외)인 거래로서 유형·무형자산의 매매·임대차, 용역 제공, 금전 대출·차용, "
                         "그 밖에 거래자의 손익·자산과 관련된 모든 거래(국제조세조정에 관한 법률 제2조제1항제1호 2019.1.1. 시행본). 국제거래면 "
                         + (f"부과제척기간 {years.fraud}년·" if intl_period else "") + f"가산세 {rates.offshore_fraud}%, 거주자끼리 한 국외 자산·용역 거래 등 국제거래가 아니면 " + (f"{limitation.domestic.fraud}년·" if intl_period else "") + f"{rates.fraud}%"] if intl_pen else [])}
    exposure = [_exposure(h, structures, outside=bool(status and not inside), year=year) for h in holdings]
    # 계산 MCP로 넘길 값 — 대상 목록(filings)은 확정값으로 넣지 않고, 금액·면제·적용 시기를 확인한 뒤 채우게 한다
    calc = []
    live = [x["항목"] for x in J if x["판정"] in ("의무 확인", "미이행", "확인 필요")]
    if live and year >= REPORTING_HANDOFF_FIRST_YEAR:
        missed = [x["항목"] for x in J if x["판정"] == "미이행"]
        args = {"fiscal_end": f"{year}-12-31"} if actor == "개인" else {}
        fill = ([] if actor == "개인" else ["fiscal_end — 사업연도 종료일(해외금융계좌는 그 날이 속하는 연도 보유분, 그 도구는 2027-12-31까지 받음)"])
        fill.append("filings — 금액·지분 기준, 면제 사유, 적용 시기, 거주자·내국법인 여부를 확인해 대상으로 정해진 것만: "
                    + ", ".join(FILING[h] + ("(내지 않았다고 입력)" if h in missed else "") for h in live))
        calc.append({"도구": "계산 MCP overseas_reporting_obligations", "용도": "대상으로 확인된 신고·제출의 기한(휴일이면 다음 날)과 과태료 금액, 소명·자료 요구를 받았을 때의 기한",
                     "인자": args, "채울 인자": fill,
                     "안내": "소명 요구를 받았으면 explanation_notice·explanation_for, 자료 제출·보완 요구를 받았으면 request_date를 더함. 그 도구는 대상 여부를 판정하지 않음"
                           + (f". 해외신탁명세 과태료 한도는 그 도구가 {_OLD_CAP}억원으로 계산 — {_CAP_FROM} 시행본({_NEW_CAP}억원)이 적용되는지는 위 '미이행' 칸대로 확인" if "해외신탁" in live else "")})
    return {"기준 연도": year, "적용 기준": APPLICATION, "대상": actor, "고리": [link1, link2, link3, link4],
            "신고·자료 제출 판정": J, "신고·자료 제출": {h: duties[h] for h in holdings},
            "계산 다음 단계": calc, "드러날 가능성": exposure, "드러날 가능성 안내": "법정 기준이 아니라 과세당국이 자료를 받는 법정 경로가 있는지로 나눈 이 도구의 분류 — 높음: 정기 교환·별도 신고 자료가 있음, 중간: 요청·소명 요구에 달림",
            "다음 단계": ["고리 1부터 차례로 — 앞 고리의 답이 바뀌면 뒤 고리를 다시 돌림",
                       ("law_article(law_name='국제조세조정에 관한 법률', article='제34조', as_of=...)와 소득세법 제165조의2·법인세법 제121조의2로 그해 의무 확인(전부개정 전)" if old
                        else "law_article(law_name='국제조세조정에 관한 법률', article='제53조' 또는 '제58조', as_of=...)로 그해 의무 확인")],
            "한계": LIMITS, "확인 시행본": VERIFIED,
            offshore_basis.FIELD: offshore_basis.evidence(year, accrued, traded, has_account="해외금융계좌" in holdings)}
