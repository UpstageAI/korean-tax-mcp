"""글로벌최저한세 적용 대상 판정 안내 — 그룹과 기업이 국제조세조정에 관한 법률 제5장의 적용 대상인지만 본다(추가세액 계산은 하지 않음).

대조한 조문(법제처 연혁본, 2026-12-25): 국제조세조정에 관한 법률 제60조·제61조·제63조·제64조·제72조·제73조·제73조의7·제83조(2026.1.2. 시행본),
제62조(2024.1.1.·2025.1.1.·2026.1.2. 시행본), 부칙 제19191호(2022.12.31.) 제1조제1호·제6조, 제19928호(2023.12.31.) 제4조제1항·제3항,
제20612호(2024.12.31.) 제1조·제6조, 제21215호(2025.12.23.) 제1조·제3조.
사업연도는 최종모기업이 연결재무제표를 작성하는 회계기간(제62조제1항)이고, 규칙별 시행 경계는 '개시하는 사업연도분부터'라 사업연도 개시일로 가른다.
연결매출액 조정사항(제62조제1항, 2025.1.1. 시행)만은 '신고하는 경우부터'(부칙 제20612호 제6조제1호)라 2024년 개시분에도 붙인다.
"""
import datetime as _dt

from .periods import HOLIDAY_TABLE_NOTE, roll_deadline
from .rows import row as _j

THRESHOLD_EUR = 750_000_000                 # 제62조제1항: 직전 4개 사업연도 중 2개 이상이 각각 7억5천만유로 이상
MIN_RATE = "15%"                            # 제61조제1항제17호
IIR_FROM = _dt.date(2024, 1, 1)             # 소득산입규칙: 부칙 제19191호 제1조제1호·제6조 — 2024.1.1. 이후 개시 사업연도분
UTPR_FROM = _dt.date(2025, 1, 1)            # 소득산입보완규칙(제73조): 부칙 제19191호 제1조제2호·제6조, 제19928호 제4조제3항 — 2025.1.1. 이후 개시 사업연도분
DMTT_FROM = _dt.date(2026, 1, 1)            # 내국추가세액(제73조의2~제73조의7): 부칙 제21215호 제1조·제3조 — 2026.1.1. 이후 개시 사업연도분
# 연결매출액에 '대통령령으로 정하는 조정사항' 반영: 제62조제1항 2024.12.31. 개정, 2025.1.1. 시행. 적용례는 개시 사업연도가 아니라
# '이 법 시행 이후 글로벌최저한세정보신고서를 제출하거나 추가세액배분액을 신고하는 경우부터'(부칙 제20612호 제6조제1호) — 2024년 개시분도 신고는 2025.1.1. 이후라 포함
RETURN_FLOOR = _dt.date(2026, 6, 30)        # 제83조제1항: 15개월(최초적용연도 18개월)이 되는 날과 2026.6.30. 중 늦은 날
DATE_MAX = _dt.date(2026, 12, 31)
EXCLUDED = ("정부기업", "국제기구", "비영리기구", "연금펀드", "최종모기업인 투자펀드", "최종모기업인 부동산투자기구", "제외기업이 소유한 기업", "해당 없음")
ROLES = ("최종모기업", "중간모기업", "부분소유모기업", "그 밖의 구성기업")

VERIFIED = (
    "국제조세조정에 관한 법률 제60조·제61조·제63조·제64조·제72조·제73조·제73조의7·제83조 — 2026.1.2. 시행본",
    "국제조세조정에 관한 법률 제62조 — 2024.1.1.·2025.1.1.·2026.1.2. 시행본",
    "부칙 제19191호 제1조제1호·제6조, 제19928호 제4조제1항·제3항, 제20612호 제1조·제6조, 제21215호 제1조·제3조",
)
LIMITS = (
    "적용 대상인지만 판정 — 실효세율·추가세액·배분액 계산과 전환기 적용면제(제80조), 최소적용제외(제79조)는 다루지 않음",
    "연결매출액의 조정사항, 합병·분할 때의 계산, 유로 환산 환율, 제외기업의 구체적 범위, 그룹·지배지분의 뜻은 시행령 사항이라 대조하지 않음 — 입력값을 그대로 씀",
    "기업의 소재지(제64조)는 입력값을 그대로 씀 — 투과기업·고정사업장·이중 소재는 원문으로 확인",
    "제63조·제72조·제73조·제83조는 2026.1.2. 시행본만 대조 — 2024·2025 사업연도분의 항 번호와 문언은 law_article(as_of)로 확인",
    "신고기한은 민법의 기간 계산(초일 불산입, 월 단위 역산)으로 이 도구가 계산한 날 — 그날이 토·일요일, 공휴일, 노동절이면 그 다음 날(국세기본법 제5조제1항)",
)
APPLICATION = "fiscal_year_start는 최종모기업이 연결재무제표를 작성하는 회계기간(사업연도)의 개시일. 규칙별 시행 경계는 그 개시일로 가른다. 연결매출액 조정사항은 2025.1.1. 이후 신고분부터(부칙 제20612호 제6조제1호)라 2024년 개시 사업연도분에도 적용."


def _parse(s):
    if isinstance(s, _dt.date):
        return s
    try:
        return _dt.date.fromisoformat(str(s))
    except ValueError:
        return None


def _due(end, months):
    """(휴일을 넘긴 신고기한, 계산 설명, 공휴일표 밖 연도 목록)."""
    raw = _add_months(end, months)
    base = max(raw, RETURN_FLOOR)
    due, skipped, outside = roll_deadline(base)
    how = f"종료일 {end.isoformat()}부터 {months}개월이 되는 날 {raw.isoformat()}" + (
        " — 2026.6.30.보다 빨라 2026.6.30." if raw < RETURN_FLOOR else " — 2026.6.30.과 같은 날" if raw == RETURN_FLOOR else " — 2026.6.30.보다 늦어 이 날")
    if skipped:
        days = "" if len(skipped) == 1 else f"부터 {len(skipped)}일이 쉬는 날"
        how += f" — {base.isoformat()}이 {skipped[0][1]}{days}이라 {due.isoformat()}로 넘김(국세기본법 제5조제1항)"
    return due, how, outside


def _add_months(d, n):
    """d의 다음 날부터 n개월이 되는 날(민법 제157조·제160조: 초일 불산입, 기산일에 해당한 날의 전날)."""
    start = d + _dt.timedelta(days=1)
    y, m = divmod(start.year * 12 + start.month - 1 + n, 12)
    m += 1
    last = (_dt.date(y + (m == 12), m % 12 + 1, 1) - _dt.timedelta(days=1)).day
    if start.day > last:                      # 그 달에 해당일이 없으면 그 달 말일에 끝남(민법 제160조제3항)
        return _dt.date(y, m, last)
    return _dt.date(y, m, start.day) - _dt.timedelta(days=1)


def _rules(start):
    out = [{"규칙": "소득산입규칙", "적용": start >= IIR_FROM, "내용": "저율과세구성기업의 추가세액을 모기업에 배분해 과세", "근거": "국제조세조정에 관한 법률 제72조, 부칙 제19191호 제1조제1호·제6조",
            "적용 시기": "2024.1.1. 이후 개시하는 사업연도분부터"},
           {"규칙": "소득산입보완규칙", "적용": start >= UTPR_FROM, "내용": "적격소득산입규칙이 적용되지 않는 추가세액을 구성기업들에 배분해 과세", "근거": "국제조세조정에 관한 법률 제73조, 부칙 제19928호 제4조제3항",
            "적용 시기": "2025.1.1. 이후 개시하는 사업연도분부터"},
           {"규칙": "내국추가세액", "적용": start >= DMTT_FROM, "내용": "국내 저율과세구성기업의 추가세액을 국내구성기업에 배분해 과세", "근거": "국제조세조정에 관한 법률 제73조의7, 부칙 제21215호 제1조·제3조",
            "적용 시기": "2026.1.1. 이후 개시하는 사업연도분부터"}]
    return out


def guide(fiscal_year_start=None, prior_revenues_eur=None, multinational=None, located_in_korea=None, excluded_entity=None, role=None,
          holds_low_taxed_entity=None, fiscal_year_end=None, first_year=None):
    if fiscal_year_start is None:
        return {"요건": ["1. 다국적기업그룹 — 최종모기업 소재지국 밖에 기업 또는 고정사업장이 있는 그룹(제61조제1항제4호)",
                       "2. 연결매출액 — 직전 4개 사업연도 중 2개 이상에서 최종모기업 연결재무제표상 매출액이 각각 7억5천만유로 이상(제62조제1항)",
                       "3. 제외기업이 아닐 것 — 정부기업·국제기구·비영리기구·연금펀드·최종모기업인 투자펀드와 부동산투자기구 등(제62조제3항)",
                       "4. 국내구성기업 — 국내에 소재하는 구성기업이 추가세액배분액 등을 법인세로 납부(제63조)"],
                "적용 규칙": _rules(DATE_MAX), "최저한세율": MIN_RATE, "적용 기준": APPLICATION,
                "안내": "fiscal_year_start(YYYY-MM-DD)와 prior_revenues_eur(직전 4개 사업연도 연결매출액, 유로)를 넣으면 요건별 판정을 돌려줍니다.", "한계": LIMITS, "확인 시행본": VERIFIED}
    start = _parse(fiscal_year_start)
    if start is None:
        return {"error": "fiscal_year_start는 YYYY-MM-DD"}
    if start > DATE_MAX:
        return {"error": "fiscal_year_start는 2026-12-31까지(대조한 시행본 범위)"}
    end = None
    if fiscal_year_end is not None:
        end = _parse(fiscal_year_end)
        if end is None or end < start:
            return {"error": "fiscal_year_end는 YYYY-MM-DD이고 개시일 이후"}
    revs = list(prior_revenues_eur) if prior_revenues_eur is not None else None
    if revs is not None and (len(revs) > 4 or any(v is None or v < 0 for v in revs)):
        return {"error": "prior_revenues_eur는 직전 4개 사업연도의 연결매출액(유로, 0 이상) — 최대 4개"}
    if excluded_entity is not None and excluded_entity not in EXCLUDED:
        return {"error": f"excluded_entity는 {' | '.join(EXCLUDED)}"}
    if role is not None and role not in ROLES:
        return {"error": f"role은 {' | '.join(ROLES)}"}

    rules = _rules(start)
    if start < IIR_FROM:
        return {"기준일": start.isoformat(), "적용 기준": APPLICATION, "결론": "적용 대상 아님 — 글로벌최저한세는 2024.1.1. 이후 개시하는 사업연도분부터",
                "판정": [_j("시행", "해당 없음", f"사업연도 개시일 {start:%Y.%m.%d.} — 2024.1.1. 전에 개시", "국제조세조정에 관한 법률 부칙 제19191호 제1조제1호·제6조")],
                "확인 필요": [], "적용 규칙": rules, "최저한세율": MIN_RATE, "다음 단계": [], "한계": LIMITS, "확인 시행본": VERIFIED}

    J, check = [], []
    J.append(_j("시행", "충족", f"사업연도 개시일 {start:%Y.%m.%d.} — 2024.1.1. 이후 개시", "국제조세조정에 관한 법률 부칙 제19191호 제1조제1호·제6조"))

    # 1. 다국적기업그룹
    if multinational is True:
        J.append(_j("다국적기업그룹", "충족", "최종모기업 소재지국 밖에 기업 또는 고정사업장이 있다고 입력", "국제조세조정에 관한 법률 제61조제1항제4호"))
    elif multinational is False:
        J.append(_j("다국적기업그룹", "미충족", "최종모기업 소재지국 밖에 기업·고정사업장이 없다고 입력", "국제조세조정에 관한 법률 제61조제1항제4호"))
    else:
        J.append(_j("다국적기업그룹", "확인 필요", "최종모기업이 소재하는 국가 밖에 기업 또는 고정사업장이 있는지", "국제조세조정에 관한 법률 제61조제1항제2호·제4호"))
        check.append("최종모기업과 그 소재지국, 다른 나라에 있는 자회사·고정사업장 목록(multinational)")

    # 2. 연결매출액
    adj = (" — 매출액은 연결재무제표상 매출액에 대통령령으로 정하는 조정사항(별도로 표시되는 통상적인 사업활동 수익의 가산 등)을 반영한 금액(2025.1.1. 시행 개정규정 — "
           "2025.1.1. 이후 신고서를 제출하거나 추가세액배분액을 신고하는 경우부터 적용이라 2024년 개시 사업연도분도 포함, 부칙 제20612호 제6조제1호)")
    basis2 = "국제조세조정에 관한 법률 제62조제1항, 부칙 제20612호 제6조제1호"
    if revs is None:
        revenue = None
        J.append(_j("연결매출액", "확인 필요", f"직전 4개 사업연도 중 2개 이상에서 각각 7억5천만유로 이상인지{adj}", basis2))
        check.append("직전 4개 사업연도의 최종모기업 연결재무제표상 매출액(유로 환산, 12개월이 아닌 사업연도는 12개월로 환산)")
    else:
        over = sum(1 for v in revs if v >= THRESHOLD_EUR)
        missing = 4 - len(revs)
        adj += " — 12개월이 아닌 사업연도의 매출액은 12개월로 환산한 금액으로 비교(제62조제1항 후단)"
        if over >= 2:
            revenue = True
            J.append(_j("연결매출액", "충족", f"입력한 {len(revs)}개 사업연도 중 {over}개가 7억5천만유로 이상{adj}", basis2))
        elif over + missing < 2:
            revenue = False
            J.append(_j("연결매출액", "미충족", f"직전 4개 사업연도 중 7억5천만유로 이상이 {over}개 — 2개에 못 미침{adj}", basis2))
        else:
            revenue = None
            J.append(_j("연결매출액", "확인 필요", f"입력한 {len(revs)}개 중 {over}개가 7억5천만유로 이상 — 나머지 {missing}개 사업연도에 따라 갈림{adj}", basis2))
            check.append(f"입력하지 않은 직전 사업연도 {missing}개의 연결매출액(그룹이 생긴 지 4년이 안 됐으면 합병·분할 등의 계산 방법은 시행령)")

    # 3. 제외기업
    if excluded_entity is None:
        excluded = None
        J.append(_j("제외기업", "확인 필요", "정부기업·국제기구·비영리기구·연금펀드·최종모기업인 투자펀드·최종모기업인 부동산투자기구 등에 해당하는지", "국제조세조정에 관한 법률 제62조제3항"))
        check.append("이 기업이 제62조제3항의 제외기업인지(excluded_entity)")
    elif excluded_entity == "해당 없음":
        excluded = False
        J.append(_j("제외기업", "해당 없음", "제외기업이 아니라고 입력", "국제조세조정에 관한 법률 제62조제3항"))
    elif excluded_entity == "제외기업이 소유한 기업":
        excluded = None
        J.append(_j("제외기업", "확인 필요", "제외기업이 소유지분가치를 소유하는 기업 — 대통령령이 정하는 범위에 드는지 확인하고, 들더라도 신고구성기업이 선택하면 구성기업으로 봄", "국제조세조정에 관한 법률 제62조제3항제7호·제4항"))
        check.append("제외기업의 소유 비율과 사업 내용이 시행령의 범위에 드는지, 신고구성기업이 구성기업으로 보는 선택을 했는지")
    else:
        excluded = True
        J.append(_j("제외기업", "해당", f"{excluded_entity} — 구성기업이 아닌 것으로 보아 제5장을 적용하지 않음", "국제조세조정에 관한 법률 제62조제3항"))

    # 4. 국내구성기업
    if located_in_korea is True:
        J.append(_j("국내구성기업", "충족", "이 기업이 국내에 소재한다고 입력 — 그 사업연도에 시행 중인 규칙(아래 '적용 규칙')에 따라 추가세액배분액 등을 법인세로 납부", "국제조세조정에 관한 법률 제63조, 제64조"))
    elif located_in_korea is False:
        J.append(_j("국내구성기업", "미충족", "이 기업이 국내에 소재하지 않는다고 입력 — 한국의 납세의무자가 아님(같은 그룹의 국내구성기업은 따로 판정)", "국제조세조정에 관한 법률 제63조, 제64조"))
    else:
        J.append(_j("국내구성기업", "확인 필요", "실질적 관리장소·설립 장소 등으로 납세의무가 있는 나라가 한국인지", "국제조세조정에 관한 법률 제64조제1항"))
        check.append("이 기업의 소재지국(located_in_korea) — 투과기업·고정사업장이면 제64조 원문으로")

    in_scope_group = multinational is True and revenue is True
    if multinational is False or revenue is False:
        concl = "적용 대상 아님(입력 사실 기준) — " + ("다국적기업그룹이 아님" if multinational is False else "연결매출액 기준 미충족")
        state = False
    elif excluded is True:
        concl = f"적용 대상 아님(입력 사실 기준) — {excluded_entity}는 제외기업"
        state = False
    elif located_in_korea is False:
        concl = ("그룹은 적용 대상이나 " if in_scope_group else "") + "이 기업은 한국의 납세의무자가 아님(입력 사실 기준) — 국내에 소재하는 구성기업만 납부 의무"
        state = False
    elif in_scope_group and excluded is False and located_in_korea is True:
        on = [r["규칙"] for r in rules if r["적용"]]
        concl = (f"적용 대상(입력 사실 기준) — 이 사업연도에 시행 중인 규칙은 {'·'.join(on)}. 추가세액배분액을 내는지는 아래 '역할별 과세'(모기업 역할별 규칙과 국내구성기업 공통 규칙)로 갈리고, "
                 "글로벌최저한세정보신고서 제출 의무(제83조)가 있음")
        state = True
    else:
        concl = "확인 필요 — 아래 확인 필요 사항을 채우면 다시 판정"
        state = None

    if state is False:
        check = []      # 결론이 '대상 아님'으로 정해지면 남은 질문은 결론을 바꾸지 못한다
    # 역할별 과세 규칙
    role_note = []
    if state is not False:
        if role in ("최종모기업", "중간모기업", "부분소유모기업"):
            para = {"최종모기업": "제3항", "중간모기업": "제4항", "부분소유모기업": "제5항"}[role]
            if holds_low_taxed_entity is False:
                role_note.append(f"{role} — 저율과세구성기업의 소유지분을 보유하지 않는다고 입력해 소득산입규칙으로 배분받을 추가세액이 없음(국제조세조정에 관한 법률 제72조{para})")
            else:
                extra = {"중간모기업": " 다만 최종모기업이 적격소득산입규칙을 적용받거나, 이 중간모기업의 지배지분을 직접 또는 간접으로 보유하는 다른 중간모기업이 적격소득산입규칙을 적용받으면 제외(제4항 단서 각 호)",
                         "부분소유모기업": " 다만 적격소득산입규칙을 적용해야 하는 다른 부분소유모기업이 이 기업의 소유지분을 직접 또는 간접으로 모두 보유하면 이 기업에는 제5항을 적용하지 않음(제6항)"}.get(role, "")
                role_note.append(f"{role} — 사업연도 중 국외 저율과세구성기업(실효세율이 {MIN_RATE}보다 낮은 국가의 구성기업 — 국내 저율과세구성기업은 제7항으로 제외)의 소유지분을 보유하면 소득산입규칙으로 추가세액배분액 납부(국제조세조정에 관한 법률 제72조{para}).{extra}"
                                 + (" 저율과세구성기업 보유 여부는 확인 필요" if holds_low_taxed_entity is None else ""))
                if holds_low_taxed_entity is None:
                    check.append("소유지분을 보유한 국외 구성기업 가운데 국가별 실효세율이 15%에 못 미치는 곳이 있는지(holds_low_taxed_entity — 국내 저율과세구성기업만 보유하면 False)")
                if role == "부분소유모기업":
                    check.append("이 기업의 소유지분을 직접 또는 간접으로 모두 보유한 다른 부분소유모기업이 적격소득산입규칙을 적용해야 하는지 — 그러면 이 기업에는 제72조제5항을 적용하지 않음(제6항)")
            role_note.append("국내 저율과세구성기업에는 소득산입규칙(제72조제3항~제6항)을 적용하지 않음(제72조제7항)")
        elif role == "그 밖의 구성기업":
            role_note.append("모기업이 아닌 국내구성기업 — 소득산입규칙의 납부 주체는 아님")
        else:
            check.append("이 기업이 그룹 안에서 최종모기업·중간모기업·부분소유모기업 가운데 무엇인지(role)")
        if role != "최종모기업":
            role_note.append("투자구성기업(투자펀드·부동산투자기구 등 — 범위는 시행령)이면 중간모기업·부분소유모기업의 정의에서 빠지고(제61조제1항제7호·제8호), "
                             "소득산입보완규칙 추가세액 국내 배분액을 배분받는 국내구성기업에서도 제외(제73조제5항 괄호)")
            check.append("이 기업이 투자구성기업인지 — 그러면 중간모기업·부분소유모기업이 아니고 소득산입보완규칙 배분에서도 제외")

    if state is not False:
        # 소득산입보완규칙·내국추가세액의 배분은 역할과 관계없이 국내구성기업 공통(제63조제2호·제3호)
        later = [x for x, on in (("소득산입보완규칙(제73조, 2025.1.1. 이후 개시분부터)", start >= UTPR_FROM), ("내국추가세액(제73조의7, 2026.1.1. 이후 개시분부터)", start >= DMTT_FROM)) if on]
        role_note.append("국내구성기업 공통(역할과 관계없음, 국제조세조정에 관한 법률 제63조) — "
                         + (f"이 사업연도에는 {'·'.join(later)}의 배분 대상이 될 수 있음(소득산입보완규칙 배분은 투자구성기업 제외 — 제73조제5항)" if later
                            else "이 사업연도에는 소득산입보완규칙(2025.1.1. 이후 개시분부터)·내국추가세액(2026.1.1. 이후 개시분부터)이 아직 적용되지 않아 이 두 규칙으로 배분받을 추가세액이 없고, 글로벌최저한세정보신고서 제출 의무(제83조)가 남음")
                         + (" — 내국추가세액은 2026.1.1. 이후 개시분부터라 아직 적용되지 않음" if later and start < DMTT_FROM else ""))
    filing = None
    if state is not False:
        if end is None:
            filing = {"기한": "사업연도 종료일부터 15개월(최초적용연도는 18개월)이 되는 날과 2026.6.30. 중 늦은 날", "근거": "국제조세조정에 관한 법률 제83조제1항",
                      "안내": "fiscal_year_end와 first_year를 넣으면 날짜를 계산"}
        elif first_year is None:
            (d15, _h15, o15), (d18, _h18, o18) = _due(end, 15), _due(end, 18)
            filing = {"기한": f"최초적용연도면 {d18.isoformat()}, 아니면 {d15.isoformat()}", "근거": "국제조세조정에 관한 법률 제83조제1항",
                      "안내": "그룹이 글로벌최저한세를 처음 적용받는 사업연도인지(first_year)에 따라 갈림 — 15개월·18개월이 되는 날과 2026.6.30. 중 늦은 날(쉬는 날이면 그 다음 날)"
                            + (" — " + HOLIDAY_TABLE_NOTE if o15 or o18 else "")}
            check.append("이 사업연도가 최초적용연도인지(first_year)")
        else:
            months = 18 if first_year else 15
            due, how, outside = _due(end, months)
            filing = {"기한": due.isoformat(), "근거": "국제조세조정에 관한 법률 제83조제1항",
                      "계산": how,
                      "안내": "글로벌최저한세정보신고서 — 지정국내기업이 대신 내거나(제2항), 국외 구성기업이 소재지국에 내는 경우로서 대통령령으로 정하는 경우에는 제출하지 않을 수 있음(제3항). "
                            "제출하지 않는 경우에도 그 신고서를 내는 국외 소재 구성기업에 관한 사항은 같은 기한까지 납세지 관할 세무서장에게 신고해야 함(제4항)"
                            + (" — " + HOLIDAY_TABLE_NOTE if outside else "")}

    nxt = ["law_article(law_name='국제조세조정에 관한 법률', article='제62조', as_of=사업연도 개시일)로 그 사업연도의 적용대상 문언 확인"]
    if state is not False:
        nxt.append("실효세율·추가세액은 국가별로 계산(제66조~제71조) — 이 도구와 계산 MCP는 추가세액을 계산하지 않음")
    return {"기준일": start.isoformat(), "적용 기준": APPLICATION, "결론": concl, "판정": J, "확인 필요": check,
            "적용 규칙": rules, "역할별 과세": role_note, "신고": filing, "최저한세율": MIN_RATE, "다음 단계": nxt, "한계": LIMITS, "확인 시행본": VERIFIED}
