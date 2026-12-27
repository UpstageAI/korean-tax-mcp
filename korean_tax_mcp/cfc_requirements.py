"""특정외국법인(CFC) 유보소득 배당간주 요건 판정 — 국제조세조정에 관한 법률 제27조(요건)·제28조(적용 배제)·제29조(예외적 적용).

대조한 조문(법제처 연혁본, 2026-12-26): 법 제27조~제31조(2026.12.24.·2027.1.1. 시행본), 제28조(2021.1.1.·2022.1.1. 시행본), 제29조(2022.1.1. 시행본),
시행령 제61조(2021.2.17.·2022.2.15.·2026.2.27. 시행본), 제63조·제64조·제65조(2026.2.27. 시행본), 제64조제1항(2021.2.17. 시행본).
적용 시점은 부칙으로 가른다 — 법률 제17651호 부칙 제25조, 제18588호 부칙 제4조, 제19191호 부칙 제3조·제4조, 제22146호 부칙 제2조,
대통령령 제32423호 부칙 제2조, 제34264호 부칙 제2조. 2020년까지 개시한 사업연도는 구 제17조~제18조의2라 조 번호만 안내한다.
판정 결과는 계산 MCP cfc_deemed_dividend의 같은 이름 인자로 넘긴다.
"""
from datetime import date

from .errors import input_error, out_of_scope
from .rows import percent as _pct, row as _j

YEAR_MIN, YEAR_MAX = 2016, 2027
INDUSTRIES = ("도매업", "금융 및 보험업", "부동산업", "전문·과학·기술 서비스업", "사업시설관리·사업지원·임대서비스업")   # 계산 MCP engine이 받는 글자 그대로(가운뎃점)
SMALL = 200_000_000                   # 시행령 제64조제1항 — 2억원(1년 미만 사업연도는 개월 수 비례)
NEW_TEST = date(2027, 1, 1)           # 법률 제22146호 부칙 제2조 — 제27조제1항제1호(15% 미만)는 2027.1.1. 이후 신고분부터
HOLD_NEW = date(2023, 1, 1)           # 법률 제19191호 부칙 제3조·제4조 — 제28조제3호·제29조제2항제2호는 2023.1.1. 이후 신고분부터
RATIO_90 = date(2024, 2, 29)          # 시행령 제64조제4항(90%) 개정·제5항 신설(대통령령 제34264호, 2024.2.29. 시행)

# 계산 MCP cfc_deemed_dividend의 요건 칸 기본값 — 넘기지 않으면 이 값으로 계산된다
CALC_DEFAULTS = {"related_party": True, "fixed_facility_active_business": False, "holding_company_exemption": False, "passive_main_business": False}
L = "국제조세조정에 관한 법률"
VERIFIED = [
    f"{L} 제27조~제29조·제31조 — 2026.12.24. 시행본, 2027.1.1. 시행본(제27조제1항제1호 15% 미만)",
    f"{L} 제28조 — 2021.1.1.·2022.1.1. 시행본(해외지주회사 요건 전체를 '각 사업연도 말 현재'로), 제29조 — 2022.1.1. 시행본(제2항제2호 개정 전)",
    f"{L} 시행령 제61조 — 2021.2.17. 시행본(해당 사업연도), 2022.2.15.·2026.2.27. 시행본(최근 3개 사업연도 연평균)",
    f"{L} 시행령 제63조·제64조·제65조 — 2026.2.27. 시행본, 제64조제1항 — 2021.2.17. 시행본(2억원, 같은 문언)",
    "법률 제17651호(2020.12.22.) 부칙 제25조, 제18588호(2021.12.21.) 부칙 제4조, 제19191호(2022.12.31.) 부칙 제3조·제4조, 제22146호(2026.12.22.) 부칙 제2조",
    "대통령령 제32423호(2022.2.15.) 부칙 제2조, 제34264호(2024.2.29.) 부칙 제2조, 제31448호(2021.2.17.) 부칙 제28조",
]
LIMITS = [
    "실제부담세액·실제발생소득·유보소득 금액은 계산하지 않는다 — 계산 MCP cfc_deemed_dividend",
    "2022~2026 개시 사업연도의 '법인세 최고세율의 70% 이하'는 그해 법인세법 제55조 최고세율이 필요해 숫자로 판정하지 않고 계산 MCP에 넘긴다(어느 시점의 최고세율인지 정한 조문·해석이 없다는 것도 계산 MCP가 적음)",
    "2020년까지 개시한 사업연도는 구 제17조~제18조의2의 문언을 대조하지 않았다 — 저세율 문구(15% 이하)만 적고 나머지는 '확인 필요'로 돌려준다",
    "업종(한국표준산업분류)·고정시설·자체 관리·주된 사업 여부는 넣은 사실을 그대로 쓴다. 해외지주회사의 소득금액비율과 수동소득 비율은 넣은 숫자로만 비교한다",
    "부칙의 '과세연도'를 특정외국법인 사업연도로 읽었다 — 사업연도가 역년과 다르면 부칙 경계에서 확인",
    "2023.1.1. 전 신고분의 해외지주회사 소득금액비율(시행령 제64조제4항)과 2024.2.29. 전 신고분의 비율은 그때 시행령 문언을 대조하지 않았다",
]
APPLICATION = ("year는 특정외국법인 사업연도 개시일이 속하는 연도(계산 MCP와 같음). filing_date는 그 배당간주금액을 익금(소득)에 넣는 내국인의 과세표준·세액 신고일 — "
               "저세율 15% 미만(2027.1.1. 이후 신고분), 해외지주회사·수동소득 매각손익(2023.1.1. 이후 신고분)은 사업연도가 아니라 신고일로 가른다")
ADDENDA = [
    {"부칙": "법률 제17651호 부칙 제25조", "기준": "2021.1.1. 전에 개시한 사업연도분", "내용": "수동소득 제29조제2항제2호 대신 종전 제17조의3제2항"},
    {"부칙": "법률 제18588호 부칙 제4조", "기준": "2022.1.1. 이후 개시하는 과세연도분", "내용": "제27조제1항(최고세율 70% 이하, 실질적 관리장소 포함)·제3항(외국신탁)"},
    {"부칙": "대통령령 제32423호 부칙 제2조", "기준": "2022.1.1. 이후 개시하는 과세연도", "내용": "시행령 제61조 실제발생소득을 최근 3개 사업연도 연평균으로(소액 배제 2억원 판정에도 씀)"},
    {"부칙": "법률 제19191호 부칙 제3조·제4조", "기준": "2023.1.1. 이후 과세표준·세액 신고분", "내용": "제28조제3호(해외지주회사 — 소득금액비율을 각 사업연도 말 현재로), 제29조제2항제2호(금융·보험업 자산 제외)"},
    {"부칙": "대통령령 제34264호 부칙 제2조", "기준": "2024.2.29.이 속하는 과세연도부터", "내용": "시행령 제64조제5항(소득금액비율 A에 넣는 예금 이자)"},
    {"부칙": "법률 제22146호 부칙 제2조", "기준": "2027.1.1. 이후 과세표준·세액 신고분", "내용": "제27조제1항제1호 저세율 '실제발생소득의 15% 미만'"},
]


def _d(s):
    return None if s in (None, "") else date.fromisoformat(str(s)[:10])


def _filing(year, filed):
    """신고일 — 넣지 않았으면 둘 다 역년으로 보고 (year+1) 과세연도분의 신고 시기로 본다(제31조: 사업연도 종료일 다음 날부터 60일이 되는 날이 속하는 과세연도)."""
    if filed is not None:
        return filed, ""
    return date(year + 2, 3, 31), (f"신고일(filing_date)을 넣지 않아 특정외국법인 사업연도와 내국인 과세연도가 모두 역년이라고 보고 {year + 1} 과세연도분, "
                                   f"신고 {year + 2}년으로 봄(제31조 — 사업연도 종료일 다음 날부터 60일이 되는 날이 속하는 과세연도)")


def _low_tax(year, when, burden_ratio):
    """제27조제1항제1호 저세율 — (판정, 사유, 근거)."""
    b = f"{L} 제27조제1항제1호"
    if when >= NEW_TEST:
        why = "2027.1.1. 이후 신고분 — 실제부담세액이 실제발생소득의 15% 미만(법률 제22146호 부칙 제2조)"
        if burden_ratio is None:
            return "확인 필요", why + ". 실제부담세액 ÷ 실제발생소득(burden_ratio)을 넣어야 판정", b
        return ("해당" if burden_ratio < 0.15 else "해당 없음"), f"부담률 {_pct(burden_ratio)} — {why}", b
    if year <= 2021:
        b = b if year == 2021 else f"{L} 제17조(2020년까지)"
        why = ("본점·주사무소를 둔 국가·지역의 실제부담세액이 실제발생소득의 15% 이하(2021.1.1. 시행본)" if year == 2021
               else "본점·주사무소를 둔 국가·지역의 실제부담세액이 실제발생소득의 15% 이하(구 제17조, 2016.1.1.·2020.6.9. 시행본 문구)")
        if burden_ratio is None:
            return "확인 필요", why + ". burden_ratio를 넣어야 판정", b
        return ("해당" if burden_ratio <= 0.15 else "해당 없음"), f"부담률 {_pct(burden_ratio)} — {why}", b
    why = ("본점·주사무소·실질적 관리장소를 둔 국가·지역의 실제부담세액이 실제발생소득 × 법인세 최고세율 × 70% 이하(2022.1.1. 이후 개시 과세연도분 — 법률 제18588호 부칙 제4조, "
           "2026.12.31.까지 신고분). 최고세율 연도표 비교는 계산 MCP cfc_deemed_dividend")
    return "확인 필요", why + (f" — 입력 부담률 {_pct(burden_ratio)}" if burden_ratio is not None else ""), b


def guide(year=None, filing_date=None, burden_ratio=None, related_party=None, ownership_with_related_ratio=None,
          actual_income=None, months=12, has_fixed_facility=None, self_managed=None, mainly_local_business=None,
          holding_main_business=None, subsidiaries_held_6_months=None, subsidiary_requirements_met=None, holding_income_ratio=None,
          listed_industry=None, listed_industry_share=None, listed_industry_related_share=None, same_country_unrelated_sales_share=None,
          passive_main_business=None, passive_income=None, total_revenue=None, passive_excluded_dividends=None):
    if year is None:
        return {"요건": ["저세율(제27조제1항제1호)", "내국인과 특수관계(제27조제1항제2호)", "내국인이 10% 이상 직접·간접 보유(제27조제2항, 친족 등 포함)"],
                "적용 배제": ["제28조제1호 소액(실제발생소득 2억원 이하, 시행령 제64조제1항)", "제28조제2호 고정시설·자체 관리·현지 사업", "제28조제3호 해외지주회사"],
                "예외적 적용": ["제29조제1항 — 제28조제2호로 빠져도 업종(도매·금융보험·부동산·전문과학기술(건축 기술·엔지니어링 등 제외)·사업지원임대)이나 주된 사업(주식·채권 보유, 지식재산 제공, 선박·항공기·장비 임대, 투자신탁·기금 투자)이면 적용",
                             "제29조제2항 — 수동소득이 총수입금액의 5% 초과면 그 소득에 적용(시행령 제65조제4항)"],
                "부칙별 적용 시점": ADDENDA, "적용 기준": APPLICATION,
                "안내": "year(2016~2027)와 사실을 넣으면 요건별 판정과 계산 MCP 인자를 돌려줍니다.", "다음 단계": ["사업연도(year)와 사실을 넣어 다시 부름"], "한계": LIMITS, "확인 시행본": VERIFIED}
    try:
        year = int(year)
        filed = _d(filing_date)
    except (TypeError, ValueError):
        return input_error("year는 2016~2027 정수, filing_date는 YYYY-MM-DD")
    if not YEAR_MIN <= year <= YEAR_MAX:
        return out_of_scope("year는 2016~2027")
    if listed_industry is not None and listed_industry not in INDUSTRIES + ("해당 없음",):
        return input_error(f"listed_industry는 {' | '.join(INDUSTRIES)} | 해당 없음")
    for k, v in (("burden_ratio", burden_ratio), ("ownership_with_related_ratio", ownership_with_related_ratio), ("holding_income_ratio", holding_income_ratio),
                 ("listed_industry_share", listed_industry_share), ("listed_industry_related_share", listed_industry_related_share),
                 ("same_country_unrelated_sales_share", same_country_unrelated_sales_share)):
        if v is not None and not 0 <= v <= 1:
            return input_error(f"{k}는 0~1 비율")
    if not 1 <= int(months) <= 12:
        return input_error("months는 1~12")
    old = year <= 2020
    J, check, args = [], [], {"year": year}
    if filing_date:
        args["filing_date"] = filed.isoformat()

    # 1. 요건(제27조)
    when, assumed = _filing(year, filed)
    v, why, b = _low_tax(year, when, burden_ratio)
    J.append(_j("저세율", v, why, b))
    if assumed:
        check.append(assumed + " — 사업연도가 역년과 다르거나 기한후·수정신고면 실제 신고일을 넣어 다시 판정")
    if v == "확인 필요" and burden_ratio is None:
        check.append("실제부담세액(시행령 제62조)과 실제발생소득(제61조) — 계산 MCP에 pretax_incomes·taxes_paid로 넣음")
    b2 = f"{L} 제27조제1항제2호, 시행령 제63조제1항" if not old else f"{L} 제17조(2020년까지)"
    if related_party is None:
        J.append(_j("특수관계", "확인 필요", "출자한 내국인과 특수관계(법 제2조제1항제3호 — 지분 판단에 친족 등 국세기본법 제2조제20호가목·나목 관계자 보유분 포함)인지", b2))
    elif old:
        J.append(_j("특수관계", "확인 필요", f"입력: {'특수관계 있음' if related_party else '특수관계 없음'} — 구 제17조의 특수관계 범위는 대조하지 않음", b2))
        args["related_party"] = bool(related_party)
    else:
        J.append(_j("특수관계", "해당" if related_party else "해당 없음", "입력" + ("" if related_party else " — 특수관계가 없으면 특정외국법인이 아님"), b2))
        args["related_party"] = bool(related_party)
    b3 = f"{L} 제27조제2항" if not old else f"{L} 제17조(2020년까지)"
    if ownership_with_related_ratio is None:
        J.append(_j("10% 보유", "확인 필요", "각 사업연도 말 현재 발행주식 총수·출자총액의 10% 이상을 직접·간접 보유했는지 — 국세기본법 제2조제20호가목·나목 특수관계인이 직접 보유한 것을 더함", b3))
    elif old:
        J.append(_j("10% 보유", "확인 필요", f"입력 비율 {_pct(ownership_with_related_ratio)} — 구 제17조의 보유 기준·더하는 범위는 대조하지 않음", b3))
        args["ownership_with_related_ratio"] = ownership_with_related_ratio
    else:
        J.append(_j("10% 보유", "해당" if ownership_with_related_ratio >= 0.10 else "해당 없음", f"특수관계인 직접 보유분을 더한 비율 {_pct(ownership_with_related_ratio)}", b3))
        args["ownership_with_related_ratio"] = ownership_with_related_ratio
    if year == 2021:
        check.append("2021 개시 사업연도는 2021.12.21. 개정 전 제27조제1항·제3항(법률 제18588호 부칙 제4조 — 개정규정은 2022.1.1. 이후 개시 과세연도분부터)으로 봄. 개정 전 제1항제2호·제3항 문언은 대조하지 않았으니 law_article(as_of=사업연도 말)로 확인")
    if old:
        check.append("2020년까지 개시한 사업연도 — 구 제17조~제18조의2(law_article as_of=사업연도 말)로 요건·적용 배제를 확인. 수동소득 매각손익은 종전 제17조의3제2항(법률 제17651호 부칙 제25조)")

    # 2. 적용 배제(제28조)
    small = SMALL * int(months) // 12
    if actual_income is not None:
        how = "최근 3개 사업연도 연평균(시행령 제61조 — 제29조제1항 각 호의 업종·주된 사업을 한 사업연도만 넣고, 3개에 못 미치면 그 사업연도만으로. 2022.1.1. 이후 개시 과세연도 — 대통령령 제32423호 부칙 제2조)" if year >= 2022 else "해당 사업연도의 조정 세전이익(시행령 제61조 2021.2.17. 시행본)"
        if old:
            J.append(_j("소액 배제", "확인 필요", "2020년까지 개시한 사업연도는 구 시행령 문언을 대조하지 않음", f"{L} 제18조(2020년까지)"))
        else:
            J.append(_j("소액 배제", "해당" if actual_income <= small else "해당 없음",
                        f"실제발생소득 {actual_income:,}원(사업연도 말 기준환율·재정환율 환산) — {how}, 기준 {small:,}원 이하" + ("(1년 미만 사업연도는 2억원 × 개월 수 ÷ 12)" if months < 12 else ""),
                        f"{L} 제28조제1호, 시행령 제64조제1항"))
        if year <= 2021:
            args["current_year_income"] = actual_income
    elif not old:
        check.append(f"실제발생소득이 {small:,}원 이하인지(actual_income) — " + ("2022 개시부터 최근 3개 사업연도 연평균" if year >= 2022 else "2021 개시는 해당 사업연도"))
    if months != 12:
        args["months"] = int(months)

    facts = (has_fixed_facility, self_managed, mainly_local_business)
    b5 = f"{L} 제28조제2호"
    if old:
        fixed = None
    elif all(f is True for f in facts):
        fixed = True
        J.append(_j("고정시설·실제 사업", "해당", "고정된 시설(사무소·점포·공장 등)이 있고, 스스로 관리·지배·운영하며, " + ("그 특정국가등" if year == 2021 else "그 국가·지역") + "에서 주로 사업 — 적용 배제(제29조 예외를 이어서 봄)", b5))
    elif any(f is False for f in facts):
        fixed = False
        miss = [n for n, f in zip(("고정시설", "자체 관리·운영", "현지에서 주로 사업"), facts) if f is False]
        J.append(_j("고정시설·실제 사업", "해당 없음", f"{'·'.join(miss)} 요건이 없다고 입력 — 세 요건을 모두 갖춰야 배제", b5))
    else:
        fixed = None
        J.append(_j("고정시설·실제 사업", "확인 필요", "고정시설(has_fixed_facility)·자체 관리(self_managed)·현지에서 주로 사업(mainly_local_business)을 모두 넣어야 판정", b5))
    if fixed is not None:
        args["fixed_facility_active_business"] = fixed

    hold = None
    b6 = f"{L} 제28조제3호, 시행령 제64조제2항~제5항"
    hfacts = (holding_main_business, subsidiaries_held_6_months, subsidiary_requirements_met)
    if not old and any(h is not None for h in hfacts + (holding_income_ratio,)):
        new_rule = when >= HOLD_NEW
        if any(h is False for h in hfacts):
            hold = False
            J.append(_j("해외지주회사", "해당 없음", "주식 보유가 주된 사업(총수입금액 50% 초과)·모든 자회사 주식 배당기준일 현재 6개월 이상 보유·자회사 요건(40% 이상 보유, 제27조 미적용) 중 없는 것이 있다고 입력", b6))
        elif all(h is True for h in hfacts) and holding_income_ratio is not None:
            ok90 = when >= RATIO_90
            if holding_income_ratio < 0.9 and ok90:
                hold = False
                J.append(_j("해외지주회사", "해당 없음", f"소득금액비율 {_pct(holding_income_ratio)} — 90% 미만(시행령 제64조제4항)", b6))
            elif ok90:
                hold = True
                J.append(_j("해외지주회사", "해당", f"소득금액비율 {_pct(holding_income_ratio)} — 90% 이상(시행령 제64조제4항), 각 사업연도 말 현재(2023.1.1. 이후 신고분 — 법률 제19191호 부칙 제3조)", b6))
            else:
                J.append(_j("해외지주회사", "확인 필요", f"소득금액비율 {_pct(holding_income_ratio)} — 90%는 2024.2.29. 시행 시행령 기준. " +
                            "그 전 신고분의 비율은 그때 시행령으로 확인(law_article as_of=신고일)", b6))
        else:
            J.append(_j("해외지주회사", "확인 필요", "주된 사업(holding_main_business)·6개월 보유(subsidiaries_held_6_months)·자회사 요건(subsidiary_requirements_met)·소득금액비율(holding_income_ratio)을 모두 넣어야 판정", b6))
        if not new_rule and hold is not False:
            check.append("2023.1.1. 전 신고분은 개정 전 제28조제3호(자회사 주식 보유 요건 전체를 '각 사업연도 말 현재'로 봄 — 2021.1.1.·2022.1.1. 시행본)를 적용(법률 제19191호 부칙 제3조)")
        if year >= 2023:
            check.append("소득금액비율의 A(같은 국가등 자회사에서 받은 이자·배당 등)에 그 이자·배당을 예금·적금에 넣어 생긴 이자를 더함(시행령 제64조제5항) — 2024.2.29.이 속하는 과세연도부터(대통령령 제34264호 부칙 제2조, 누구의 과세연도인지는 문언상 갈리지 않음)")
        if hold is not None:
            args["holding_company_exemption"] = hold

    # 3. 예외적 적용(제29조) — 제28조제2호로 빠진 경우만
    reapply = passive = None
    if fixed:
        b7 = f"{L} 제29조제1항, 시행령 제65조제1항~제3항"
        # 제1항제2호 주된 사업
        if passive_main_business is not None:
            J.append(_j("예외적 적용(주된 사업)", "해당" if passive_main_business else "해당 없음",
                        "주식·채권 보유, 지식재산권 제공, 선박·항공기·장비 임대, 투자신탁·기금 투자가 총수입금액의 50% 초과" + ("" if passive_main_business else "가 아니라고 입력"),
                        f"{L} 제29조제1항제2호, 시행령 제65조제3항"))
            args["passive_main_business"] = bool(passive_main_business)
        else:
            check.append("주식·채권 보유, 지식재산 제공, 선박·항공기·장비 임대, 투자신탁·기금 투자가 주된 사업(총수입금액 50% 초과)인지(passive_main_business)")
        # 제1항제1호 업종과 단서
        ind = None
        if listed_industry == "해당 없음":
            ind = False
            J.append(_j("예외적 적용(업종)", "해당 없음", "제29조제1항제1호 각 목의 업종이 아니라고 입력", b7))
        elif listed_industry:
            name = listed_industry + ("(건축 기술, 엔지니어링 및 관련 기술 서비스업은 제외)" if listed_industry == INDUSTRIES[3] else "")
            if listed_industry == "도매업" and same_country_unrelated_sales_share is not None and same_country_unrelated_sales_share > 0.5:
                ind = False
                J.append(_j("예외적 적용(업종)", "해당 없음", f"도매업으로 같은 국가등의 특수관계 없는 자에게 판매한 금액이 총수입금액의 {_pct(same_country_unrelated_sales_share)} — 50% 초과라 제1항 단서로 제27조 적용 안 함", b7))
            elif listed_industry_share is not None and listed_industry_related_share is not None:
                ind = listed_industry_share > 0.5 and listed_industry_related_share > 0.5
                J.append(_j("예외적 적용(업종)", "해당" if ind else "해당 없음",
                            f"{name} 수입금액(또는 매입원가) 비중 {_pct(listed_industry_share)}" + ("(도매업은 최근 3개 사업연도 평균)" if listed_industry == "도매업" else "")
                            + f", 그중 특수관계자 거래 {_pct(listed_industry_related_share)} — 둘 다 50% 초과여야 제27조 적용", b7))
                if ind and listed_industry == "도매업" and same_country_unrelated_sales_share is None:
                    ind = None
                    J[-1]["판정"] = "확인 필요"
            else:
                J.append(_j("예외적 적용(업종)", "확인 필요", f"{name} — 업종 비중(listed_industry_share)과 그중 특수관계자 거래 비중(listed_industry_related_share)을 넣어야 판정", b7))
            if listed_industry == "도매업" and same_country_unrelated_sales_share is None:
                check.append("도매업이면 같은 국가등의 특수관계 없는 자에게 판매한 금액이 총수입금액의 50%를 넘는지(same_country_unrelated_sales_share) — 넘으면 제27조 적용 안 함(제29조제1항 단서)")
            if listed_industry != "해당 없음":
                args["listed_industry"] = listed_industry
        else:
            check.append("업종(listed_industry)이 도매업·금융 및 보험업·부동산업·전문·과학·기술 서비스업(건축 기술·엔지니어링 등 제외)·사업시설관리·사업지원·임대서비스업인지 — 아니면 '해당 없음'")
        for k, v in (("listed_industry_share", listed_industry_share), ("listed_industry_related_share", listed_industry_related_share),
                     ("same_country_unrelated_sales_share", same_country_unrelated_sales_share)):
            if v is not None and listed_industry and listed_industry != "해당 없음":
                args[k] = v
        reapply = True if (passive_main_business is True or ind is True) else False if (passive_main_business is False and ind is False) else None
        # 제29조제2항 — 제28조제2호 또는 제1항 단서로 빠진 경우 수동소득
        if reapply is not True:
            b8 = f"{L} 제29조제2항, 시행령 제65조제4항"
            if passive_income is not None and total_revenue:
                base = passive_income - (passive_excluded_dividends or 0)
                share = base / total_revenue
                passive = share > 0.05
                J.append(_j("수동소득", "해당" if passive else "해당 없음", f"수동소득 {base:,}원 ÷ 총수입금액 {total_revenue:,}원 = {_pct(share)} — 5% 초과면 그 소득에만 제27조 적용", b8))
                args.update({"passive_income": passive_income, "total_revenue": total_revenue})
                if passive_excluded_dividends:
                    args["passive_excluded_dividends"] = passive_excluded_dividends
            else:
                check.append("수동소득(주식·채권 보유 등에서 생긴 소득과 관련 자산 매각손익)이 총수입금액의 5%를 넘는지(passive_income·total_revenue) — 10% 이상 보유한 실제 사업 법인 등의 배당은 뺌(시행령 제65조제4항 단서)")
            check.append("수동소득의 관련 자산 매각손익 — " + ("2023.1.1. 이후 신고분은 금융·보험업 법인이 그 업으로 보유한 주식·채권 자산과 사업에 직접 쓰는 임대 자산을 뺌(법률 제19191호 부칙 제4조)"
                                                  if when >= HOLD_NEW else "2023.1.1. 전 신고분은 사업에 직접 쓰는 임대 자산만 뺌(개정 전 제29조제2항제2호, 2022.1.1. 시행본). 신고일이 2023.1.1. 이후면 금융·보험업 자산도 뺌(법률 제19191호 부칙 제4조)"))

    # 결론 — 제28조제1호·제3호 배제는 제29조로 되살아나지 않는다
    verdicts = {x["항목"]: x["판정"] for x in J}
    req = [verdicts.get(k) for k in ("저세율", "특수관계", "10% 보유")]
    small_ok = old or verdicts.get("소액 배제") == "해당 없음"
    hold_ok = verdicts.get("해외지주회사") in (None, "해당 없음")
    ready = req == ["해당"] * 3 and small_ok and hold_ok and not old
    if "해당 없음" in req:
        concl = "배당간주 대상 아님(입력 사실 기준) — 특정외국법인 요건 중 없는 것이 있음"
    elif verdicts.get("소액 배제") == "해당" or verdicts.get("해외지주회사") == "해당":
        concl = "배당간주 적용 배제(입력 사실 기준) — " + ("소액(제28조제1호)" if verdicts.get("소액 배제") == "해당" else "해외지주회사(제28조제3호)")
    elif fixed and reapply is False and passive is False:
        concl = "배당간주 적용 배제(입력 사실 기준) — 고정시설·실제 사업(제28조제2호), 제29조 예외에도 해당하지 않음"
    elif old:
        concl = "확인 필요 — 2020년까지 개시한 사업연도는 구 제17조~제18조의2로 요건·적용 배제를 확인"
    elif not ready:
        concl = "확인 필요 — 아래 사항을 채우면 다시 판정"
    elif fixed is False:
        concl = "배당간주 대상(입력 사실 기준) — 계산 MCP cfc_deemed_dividend로 배당간주금액"
    elif fixed and reapply is True:
        concl = "배당간주 대상(입력 사실 기준) — 고정시설·실제 사업이 있어도 제29조제1항으로 다시 적용"
    elif fixed and reapply is False and passive is True:
        concl = "수동소득에만 배당간주(입력 사실 기준, 제29조제2항)"
    else:
        concl = "확인 필요 — 아래 사항을 채우면 다시 판정"
    if verdicts.get("해외지주회사") is None and not old and "해당 없음" not in req and verdicts.get("소액 배제") != "해당":
        check.append("주식 보유가 주된 사업이면 해외지주회사 적용 배제(제28조제3호) 요건 — holding_main_business 등을 넣지 않으면 해당하지 않는 것으로 봄")

    nxt = {"도구": "계산 MCP cfc_deemed_dividend", "인자": args,
           "채울 인자": ["pretax_incomes", "taxes_paid", "ownership_chains"] + [k for k in ("filing_date",) if k not in args and 2022 <= year <= 2026]}
    dflt = [f"{k}={v}" for k, v in CALC_DEFAULTS.items() if k not in args]
    if dflt:   # 계산 MCP는 넘기지 않은 요건 칸을 오류 없이 기본값으로 계산한다
        nxt["기본값으로 계산되는 칸"] = dflt
    return {"기준 연도": year, "적용 기준": APPLICATION, "결론": concl, "판정": J, "확인 필요": check,
            "계산 다음 단계": nxt, "다음 단계": ["원문: law_article(law_name='국제조세조정에 관한 법률', article='제27조', as_of=사업연도 말)", "실질 귀속·기지회사: substance_attribution_guide", "실제 배당·양도: 계산 MCP cfc_actual_dividend·cfc_share_disposal"],
            "부칙별 적용 시점": ADDENDA, "한계": LIMITS, "확인 시행본": VERIFIED}
