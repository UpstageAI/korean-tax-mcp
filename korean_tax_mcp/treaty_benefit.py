"""조세조약 혜택(제한세율·비과세·면제) 적용 판정 안내 — 조약이 있는지, 받는 자가 그 나라 거주자이고 실질귀속자인지, 절차를 갖췄는지를 차례로 대어 본다.

대조한 조문(법제처 연혁본, 2026-12-25):
  · 법인세법 제98조의6 — 2019.1.1.·2020.1.1.·2022.2.18.·2026.7.1. 시행본, 제98조의4 — 2022.2.18.·2026.7.1. 시행본
  · 법인세법 제93조의2 — 2019.1.1.(삭제 상태)·2020.1.1.·2026.7.1. 시행본, 소득세법 제119조의2 — 2020.1.1.·2026.7.1. 시행본
  · 소득세법 제156조의6 — 2026.7.1. 시행본, 제156조의2 — 2022.7.1.·2026.7.1. 시행본
  · 국제조세조정에 관한 법률 제3조(2021.1.1.·2026.1.2. 시행본)·제2조의2(2020 연말 시행본)
지급일로 나눈 경계(실질귀속자 증명서류 2023.1.1., 원천징수의무자의 세무서 제출 2026.1.1., 경정청구 기산일)는 사용료 원천징수 안내(royalty_withholding)가 부칙으로 대조한 상수를 그대로 쓴다.
이 모듈은 사실 판단을 하지 않는다 — 입력한 사실을 요건에 대어 보고, 모르는 사실은 '확인 필요'로 둔다.
"""
import datetime as _dt

from . import law as _law
from . import royalty_withholding as _rw
from .periods import HOLIDAY_TABLE_NOTE, roll_deadline
from .rows import row as _j

DATE_MIN, DATE_MAX = _dt.date(2016, 1, 1), _dt.date(2026, 12, 31)
RECIPIENTS = ("외국법인", "비거주자")
BENEFITS = ("제한세율", "비과세·면제")
FUND_CASES = ("조약상 납세의무자", "조약상 수익적 소유자", "투자자 입증", "투자자 미입증")
INCOME_KINDS = ("이자", "배당", "사용료", "인적용역", "사업", "유가증권양도", "기타")
CALC_KIND = {"이자": "이자", "배당": "배당", "사용료": "사용료", "인적용역": "인적용역", "기타": "기타"}

FUND_RULE_FROM = _dt.date(2020, 1, 1)        # 법인세법 제93조의2·소득세법 제119조의2: 2020.1.1. 시행본부터(2019.1.1. 시행본은 삭제 상태)
FUND_WORDING_CHECKED = _dt.date(2022, 1, 1)  # 제1호·제2호 문언 개정(법인세법 제18590호 2021.12.21., 소득세법 제18578호 2021.12.8.) — 2022.1.1. 시행, 시행 전 지급분은 종전 규정(두 법 부칙 제13조)
EXEMPT_PARA_FROM = _dt.date(2023, 1, 1)      # 제98조의4·제156조의2 제4항(세무서장의 징수) 신설 2022.12.31. — 경정청구가 제4항 → 제5항
# 비과세·면제 신청 대상에 인적용역소득을 넣은 개정(2026.1.1. 시행)의 경과조치 — 둘 다 '시행 전에 발생한' 인적용역소득은 종전 규정
SERVICE_ADDENDA = {"외국법인": "법률 제20613호 부칙 제1조제1호·제10조", "비거주자": "법률 제20615호 부칙 제1조제3호·제15조"}

VERIFIED = (
    "법인세법 제98조의6 — 2019.1.1.·2020.1.1.·2022.2.18.·2026.7.1. 시행본, 제98조의4 — 2022.2.18.·2026.7.1. 시행본",
    "법인세법 제93조의2 — 2019.1.1.(삭제 상태)·2020.1.1.·2026.7.1. 시행본, 소득세법 제119조의2 — 2020.1.1.·2026.7.1. 시행본",
    "소득세법 제156조의6 — 2026.7.1. 시행본, 제156조의2 — 2022.7.1.·2026.7.1. 시행본",
    "국제조세조정에 관한 법률 제3조 — 2021.1.1.·2026.1.2. 시행본, 제2조의2 — 2020 연말 시행본",
    "인적용역소득의 비과세·면제 신청 대상 편입 — 법인세법 법률 제20613호 부칙 제1조제1호·제10조, 소득세법 법률 제20615호 부칙 제1조제3호·제15조",
)
LIMITS = (
    "사실 판단(거주자인지, 실질귀속자인지, 조약 남용인지)은 하지 않고 입력값을 요건에 대어 봄 — 모르는 사실은 '확인 필요'",
    "조약별 혜택 배제 조항(주요 목적 기준, 혜택 제한 조항 등)과 조문별 요건(지분율·보유기간)은 tax_treaty·treaty_withholding_rates로 따로 확인",
    "국외투자기구 특례의 제1호·제2호 문언은 2022.1.1. 시행 개정으로 바뀌었고 그 전에 지급받은 소득은 종전 규정(법인세법 법률 제18590호·소득세법 법률 제18578호 부칙 제13조) — 2020~2021 지급분은 종전 문언(2020.1.1. 시행본)에 사실을 대어 보도록 확인 필요로 돌려준다. 2020년 신설 때의 적용례는 대조하지 않음. 국외투자기구 신고서 절차는 제한세율 2019.1.1. 시행본, 비과세·면제 2022.2.18. 시행본부터 대조",
    "신청서 제출 기한·서식·보관 의무는 시행령·시행규칙 사항이라 여기서 다루지 않음(사용료·이자는 royalty_withholding_guide·interest_withholding_guide)",
    "비거주자의 제한세율 절차(소득세법 제156조의6)는 2026.7.1. 시행본만 직접 대조 — 항 번호 경계는 법인세법 제98조의6과 같은 날로 봄(사용료 안내의 연도별 대조를 따름)",
    "경정청구 근거 항은 청구하는 때의 현행 조문(제5항)으로 적음 — 지급 당시 번호(제한세율 2025년까지, 비과세·면제 2022년까지 제4항)는 괄호로 덧붙임",
    "경정청구 기간이 지났는지는 지급일에 원천징수했다고 보고 기준일(today, 기본 오늘)과 견줌 — 실제 원천징수일·후발적 사유는 따로 확인",
)
APPLICATION = ("payment_date는 소득을 지급하는 날(원천징수 시점). 신청서 관련 경계(2023.1.1.·2026.1.1.)는 법문상 '신청하는 경우부터'라 지급 전에 신청서를 받는 통상의 경우를 전제로 지급일로 가른다. "
               "인적용역소득의 비과세·면제 신청 대상 편입(2026.1.1.)은 지급일이 2026.1.1. 이후이고 소득도 그 뒤에 발생해야 함(부칙: 시행 전에 발생한 소득은 종전 규정) — 발생일은 accrual_date.")


def _arts(recipient):
    if recipient == "외국법인":
        return {"법": "법인세법", "제한세율": "제98조의6", "면제": "제98조의4", "기구": "제93조의2", "원천": "제98조제1항"}
    return {"법": "소득세법", "제한세율": "제156조의6", "면제": "제156조의2", "기구": "제119조의2", "원천": "제156조제1항"}


def _claim(d, benefit, A):
    """미적용분 경정청구 — (조·항, 기간). 항 번호는 청구하는 때의 현행 조문(제5항)으로 적고 지급 당시 번호를 괄호로 덧붙인다."""
    if benefit == "제한세율":
        old = d < _rw.FILING_DUTY_FROM
        art = A["제한세율"]
    else:
        old = d < EXEMPT_PARA_FROM
        art = A["면제"]
    para = "제5항" + ("(지금 청구하면 현행 제5항 — 지급 당시 시행본에서는 제4항)" if old else "")
    if d >= _rw.CLAIM_11TH_FROM:
        period = "세액이 원천징수된 날이 속하는 달의 다음 달 11일부터 5년 이내"
    else:
        period = "세액이 원천징수된 날이 속하는 달의 말일부터 5년 이내(2018.11. 이전 원천징수분 — 늦어도 2023.11.30.에 끝남)"
    return f"{A['법']} {art}{para}", period


def _parse(s):
    if isinstance(s, _dt.date):
        return s
    try:
        return _dt.date.fromisoformat(str(s))
    except ValueError:
        return None


def _claim_deadline(d):
    """경정청구 기간의 마지막 날 — 지급일 d에 원천징수했다고 보고 센다. 말일이 쉬는 날이면 다음 날(국세기본법 제5조제1항).
    2018.12. 이후 원천징수분(부칙으로 2018.12.분 포함): '다음 달 11일부터 5년 이내' — 11일을 넣어 세므로(그날 0시부터 시작하는 기간) 5년 뒤 같은 달 10일.
    2018.11. 이전 원천징수분: '원천징수된 날이 속하는 달의 말일부터 5년 이내' — 말일 다음 날부터 세어 5년 뒤 그 달 말일."""
    y, m = (d.year + 1, 1) if d.month == 12 else (d.year, d.month + 1)
    if d >= _rw.CLAIM_11TH_FROM:
        last = _dt.date(y + 5, m, 10)
    else:
        last = _dt.date(y + 5, m, 1) - _dt.timedelta(days=1)
    return roll_deadline(last)


def guide(payment_date=None, recipient=None, benefit="제한세율", income_kind=None, treaty_in_force=None, resident_of_treaty_country=None,
          beneficial_owner=None, through_fund=None, fund_case=None, application_received=None, treaty_shopping_suspected=None, treaty_country=None,
          today=None, accrual_date=None):
    if payment_date is None or recipient is None:
        return {"순서": ["1. 조세조약이 있고 그 소득 조문이 혜택(제한세율·비과세·면제)을 주는가 — tax_treaty, treaty_withholding_rates",
                       "2. 받는 자가 상대국 거주자인가 — 거주자증명서",
                       "3. 받는 자가 그 소득의 실질귀속자인가 — 국외투자기구를 거치면 법인세법 제93조의2·소득세법 제119조의2",
                       "4. 조약 혜택을 부당하게 받으려는 우회거래가 아닌가 — 국제조세조정에 관한 법률 제3조, substance_attribution_guide",
                       "5. 절차 — 지급 전에 신청서(와 실질귀속자 증명서류)를 받았는가. 못 받았으면 국내세율로 원천징수하고 5년 안에 경정청구"],
                "적용 기준": APPLICATION, "안내": "payment_date(YYYY-MM-DD)와 recipient(외국법인·비거주자)를 넣으면 요건별 판정을 돌려줍니다.", "한계": LIMITS, "확인 시행본": VERIFIED}
    d = _parse(payment_date)
    if d is None:
        return {"error": "payment_date는 YYYY-MM-DD"}
    if not DATE_MIN <= d <= DATE_MAX:
        return {"error": "payment_date는 2016-01-01~2026-12-31"}
    a = None
    if accrual_date is not None:
        a = _parse(accrual_date)
        if a is None:
            return {"error": "accrual_date는 YYYY-MM-DD"}
    if recipient not in RECIPIENTS:
        return {"error": f"recipient는 {' | '.join(RECIPIENTS)}"}
    if benefit not in BENEFITS:
        return {"error": f"benefit은 {' | '.join(BENEFITS)}"}
    if income_kind is not None and income_kind not in INCOME_KINDS:
        return {"error": f"income_kind는 {' | '.join(INCOME_KINDS)}"}
    if fund_case is not None and fund_case not in FUND_CASES:
        return {"error": f"fund_case는 {' | '.join(FUND_CASES)}"}
    if fund_case is not None and through_fund is False:
        return {"error": "fund_case는 국외투자기구를 통해 지급받는 경우(through_fund=True)에만"}
    if fund_case is not None:
        through_fund = True
    A = _arts(recipient)
    L = A["법"]
    country = treaty_country or "상대국"
    J, check, blocked = [], [], []      # blocked: 혜택을 막는 확정 사유

    # 0. 비과세·면제 신청 절차의 대상 소득인지
    out_of_procedure = None
    if benefit == "비과세·면제" and income_kind is not None:
        if income_kind == "사업":
            out_of_procedure = f"국내원천 사업소득은 {L} {A['면제']}제1항의 비과세·면제 신청 대상에서 제외 — 조약의 사업소득 조항(고정사업장이 없으면 면제)은 이 신청 절차 없이 적용 여부를 판단"
        elif income_kind == "인적용역":
            # 인적용역소득의 편입(2026.1.1.)은 '시행 전에 발생한' 소득에 종전 규정 — 지급일이 아니라 발생일로 가른다
            service_basis = f"{L} {A['면제']}제1항, {SERVICE_ADDENDA[recipient]}"
            old_rule = (f"2026.1.1. 전에 발생한 국내원천 인적용역소득은 종전 규정이라 {L} {A['면제']}제1항의 비과세·면제 신청 대상에서 제외"
                        f"({SERVICE_ADDENDA[recipient]} — 지급일이 아니라 소득이 발생한 때로 가름)")
            if d < _rw.EXEMPT_APP_SERVICE_FROM:
                # 지급(원천징수)하는 때에 개정규정이 아직 시행 전 — 발생일과 관계없이 그때의 시행본(인적용역 제외)
                out_of_procedure = (f"지급일 {d.isoformat()}은 개정규정 시행(2026.1.1.) 전이라 그때 시행본의 {L} {A['면제']}제1항이 국내원천 인적용역소득을 비과세·면제 신청 대상에서 제외"
                                    f" — 2026.1.1. 이후 지급분도 그 전에 발생한 소득이면 종전 규정({SERVICE_ADDENDA[recipient]})")
            elif a is not None:
                if a < _rw.EXEMPT_APP_SERVICE_FROM:
                    out_of_procedure = f"소득 발생일 {a.isoformat()} — " + old_rule
                else:
                    J.append(_j("신청 절차 대상 소득", "충족", f"지급일·소득 발생일 모두 2026.1.1. 이후 — 국내원천 인적용역소득은 비과세·면제 신청 대상", service_basis))
            else:
                J.append(_j("신청 절차 대상 소득", "확인 필요", "2026.1.1. 이후 발생한 국내원천 인적용역소득부터 비과세·면제 신청 대상 — 지급일이 2026년이라도 용역을 2025.12.31. 이전에 제공해 "
                            "그때 발생한 소득이면 종전 규정이라 신청 대상이 아님(조약의 면제는 이 신청 절차 밖에서 판단)", service_basis))
                check.append("인적용역소득이 발생한 날(용역 제공 시기) — 2026.1.1. 이후면 비과세·면제 신청 대상, 2025.12.31. 이전이면 종전 규정(accrual_date)")
        if income_kind != "인적용역" or out_of_procedure:
            J.append(_j("신청 절차 대상 소득", "해당 없음" if out_of_procedure else "충족",
                        out_of_procedure or f"{income_kind}소득은 비과세·면제 신청 대상",
                        f"{L} {A['면제']}제1항" + (f", {SERVICE_ADDENDA[recipient]}" if income_kind == "인적용역" else "")))

    # 1. 조약
    if treaty_in_force is True:
        J.append(_j("조세조약", "충족", f"{country}과(와)의 조세조약이 지급일에 발효 중이고 그 소득 조문이 {benefit}을(를) 준다고 입력", "조세조약(tax_treaty)"))
    elif treaty_in_force is False:
        J.append(_j("조세조약", "미충족", "발효 중인 조세조약이 없거나 그 소득에 혜택을 주는 조문이 없다고 입력", "조세조약(tax_treaty)"))
        blocked.append("적용할 조세조약 혜택이 없음")
    else:
        J.append(_j("조세조약", "확인 필요", "조약 발효 여부와 그 소득 조문의 제한세율·면제 요건", "조세조약(tax_treaty)"))
        check.append(f"{country} 조세조약의 발효일과 해당 소득 조문(tax_treaty, 배당·이자·사용료는 treaty_withholding_rates)")

    # 2. 상대국 거주자
    if resident_of_treaty_country is True:
        J.append(_j("상대국 거주자", "충족", "받는 자가 조약상 상대국 거주자라고 입력(거주자증명서)", "조세조약의 거주자 조항"))
    elif resident_of_treaty_country is False:
        J.append(_j("상대국 거주자", "미충족", "받는 자가 그 조약의 상대국 거주자가 아니라고 입력", "조세조약의 거주자 조항"))
        blocked.append("받는 자가 조약 상대국 거주자가 아님")
    else:
        J.append(_j("상대국 거주자", "확인 필요", "상대국 과세당국이 발급한 거주자증명서로 확인", "조세조약의 거주자 조항"))
        check.append("받는 자의 거주자증명서(상대국 과세당국 발급)")

    # 3. 실질귀속자
    fund_basis = f"{L} {A['기구']}제1항"
    investor = "외국법인" if recipient == "외국법인" else "비거주자"
    fund_owner_conflict = bool(through_fund and beneficial_owner is False and d >= FUND_RULE_FROM and fund_case in ("조약상 납세의무자", "조약상 수익적 소유자") and d >= FUND_WORDING_CHECKED)
    if through_fund and not (d < FUND_RULE_FROM and beneficial_owner is not None):
        if d < FUND_RULE_FROM:
            J.append(_j("실질귀속자", "확인 필요", f"국외투자기구 실질귀속자 특례({L} {A['기구']})는 2020.1.1. 시행 — 이 지급일에는 특례 없이 국세기본법 제14조와 조약 해석으로 판단", "국세기본법 제14조제1항"))
            check.append("국외투자기구와 그 투자자 가운데 누가 소득을 실질적으로 지배·처분하는지")
        elif fund_case is None:
            J.append(_j("실질귀속자", "확인 필요", "국외투자기구를 통해 지급 — 기구가 실질귀속자로 보는 세 경우(조약상 납세의무자, 조약상 수익적 소유자, 투자자 미입증)에 해당하는지에 따라 갈림", fund_basis))
            check.append("국외투자기구가 설립지국에서 조약상 납세의무자인지, 조약이 그 기구를 수익적 소유자로 다루는지, 투자자 명세를 입증할 수 있는지(fund_case)")
        elif fund_case == "투자자 미입증":
            J.append(_j("실질귀속자", "미충족", "국외투자기구가 투자자를 입증하지 못하면 그 기구를 실질귀속자로 보되 조세조약의 비과세·면제·제한세율을 적용하지 않음(입증하지 못한 부분에 한정)", f"{fund_basis}제3호·제2항"))
            blocked.append("국외투자기구가 투자자를 입증하지 못함(입증하지 못한 부분)")
        elif fund_case == "투자자 입증":
            J.append(_j("실질귀속자", "충족", f"기구가 실질귀속자로 보는 경우가 아니고 투자자를 입증 — 기구를 통해 지급받는 {investor}(투자자)가 실질귀속자. 조약·거주자 요건은 투자자별로 봄", f"{fund_basis} 본문"))
            check.append("투자자별 거주지국과 그 나라 조약의 혜택 요건 — 국외투자기구 신고서의 투자자 명세")
        else:
            ho = "제1호" if fund_case == "조약상 납세의무자" else "제2호"
            if d < FUND_WORDING_CHECKED:
                why = ("2020.1.1. 시행본 문언은 '거주지국에서 납세의무를 부담하고 조세를 부당하게 감소시킬 목적으로 설립한 것이 아닐 것'" if ho == "제1호"
                       else "2020.1.1. 시행본 문언은 '조세조약에서 실질귀속자로 인정되는 것으로 규정된 경우'")
                J.append(_j("실질귀속자", "확인 필요", f"{why} — 2022.1.1. 전 지급분은 종전 문언을 적용(법인세법 법률 제18590호·소득세법 법률 제18578호 부칙 제13조)하므로 그 문언에 사실을 대어 다시 확인", f"{fund_basis}{ho}"))
                check.append(f"{L} {A['기구']}의 지급일 시행본(law_article as_of={d:%Y%m%d})")
            else:
                why = ("기구가 조약에 따라 설립지국에서 납세의무를 부담하고 조약의 비과세·면제·제한세율 요건을 갖췄다고 입력 — 기구가 실질귀속자" if ho == "제1호"
                       else "조약이 그 기구를 수익적 소유자로 취급하고 조약의 혜택 요건을 갖췄다고 입력 — 기구가 실질귀속자")
                if ho == "제1호":
                    why += ". 다만 법인 아닌 단체(소득세법 제2조제3항의 법인으로 보는 단체 제외)인 국외투자기구는 제2호·제3호에 해당하는 경우로 한정되어 제1호로는 실질귀속자가 될 수 없음 — 기구가 법인(또는 법인으로 보는 단체)임을 전제"
                    check.append("국외투자기구가 법인 아닌 단체인지 — 그러면 제1호(조약상 납세의무자)로는 실질귀속자가 되지 못하고 제2호·제3호에 해당하는 경우로 한정(" + fund_basis + " 단서 괄호)")
                if fund_owner_conflict:      # 기구가 실질귀속자라는 입력과 '받는 자가 실질귀속자가 아니다'라는 입력이 서로 어긋난다
                    J.append(_j("실질귀속자", "확인 필요", f"국외투자기구가 {ho}로 실질귀속자가 된다고 입력했는데(fund_case) 받는 자가 실질귀속자가 아니라고도 입력(beneficial_owner=False) — "
                                "기구가 조약 혜택을 받을 목적의 도관이면 그 기구를 실질귀속자로 보지 않으므로 어느 쪽이 맞는지 확인", f"{fund_basis}{ho}, 국제조세조정에 관한 법률 제3조"))
                    check.append("국외투자기구가 조약의 혜택 요건을 실제로 갖췄는지, 받은 소득을 그대로 넘기는 도관인지(fund_case와 beneficial_owner 입력이 어긋남)")
                else:
                    J.append(_j("실질귀속자", "충족", why, f"{fund_basis}{ho}"))
    elif beneficial_owner is True:
        J.append(_j("실질귀속자", "충족", "받는 자가 그 소득과 관련한 위험을 부담하고 처분할 권리를 가진 실질귀속자라고 입력", (f"{L} {A['기구']}제1항 괄호(실질귀속자의 뜻)" if d >= FUND_RULE_FROM else f"{L} {A['제한세율' if benefit == '제한세율' else '면제']}제1항") + ", 국세기본법 제14조제1항"))
    elif beneficial_owner is False:
        J.append(_j("실질귀속자", "미충족", "받는 자가 명의·형식상 수취인일 뿐 실질귀속자가 아니라고 입력 — 조약은 실질귀속자의 거주지국 기준으로 다시 봄",
                    ("국제조세조정에 관한 법률 제2조의2제1항" if d.year <= 2020 else "국제조세조정에 관한 법률 제3조제1항") + ", 국세기본법 제14조제1항"))
        blocked.append("받는 자가 실질귀속자가 아님(실질귀속자의 거주지국 조약으로 다시 판정)")
    else:
        J.append(_j("실질귀속자", "확인 필요", "받는 자가 소득을 실질적으로 지배·처분하는지, 받은 소득을 다른 자에게 넘길 의무가 있는지", "국세기본법 제14조제1항"))
        check.append("받는 자의 실체(직원·시설·의사결정)와 받은 소득의 흐름 — 다른 자에게 그대로 넘기는지" + ("" if through_fund is False else ", 국외투자기구를 거치는지(through_fund)"))

    # 4. 조약 남용
    intl = "국제조세조정에 관한 법률 제2조의2" if d.year <= 2020 else "국제조세조정에 관한 법률 제3조"
    if treaty_shopping_suspected is True:
        J.append(_j("조약 남용(우회거래)", "확인 필요", "제3자를 통하거나 둘 이상의 거래를 거쳐 조약 혜택을 받는 구조라고 입력 — 부당한 혜택 목적이면 직접 거래로 보아 조약을 다시 적용", f"{intl}제3항" + ("·제4항" if d.year >= 2020 else "")))
        check.append("우회거래 추정 여부 — substance_attribution_guide(scenario='우회거래' 또는 '도관회사')"
                     + ("" if d.year < 2021 else ": 우회거래로 조세부담이 직접 거래 때의 50% 이하로 줄면 조세 회피 목적으로 추정하고, 정당한 사업 목적은 납세의무자가 입증. "
                        "거래금액 10억원 이하이면서 조세부담 감소액 1억원 이하이면 추정에서 제외(국제조세조정에 관한 법률 제3조제4항, 시행령 제3조)"))
    elif treaty_shopping_suspected is False:
        J.append(_j("조약 남용(우회거래)", "해당 없음", "중간 단계를 둔 구조가 아니라고 입력", f"{intl}제3항"))
    else:
        check.append("받는 자와 최종 수익자 사이에 중간 법인·거래 단계가 있는지(treaty_shopping_suspected)")

    # 5. 절차
    proc_art = A["제한세율"] if benefit == "제한세율" else A["면제"]
    docs = "신청서와 실질귀속자임을 증명하는 서류" if d >= _rw.PROOF_DOC_FROM else "신청서"
    claim_basis, claim_period = _claim(d, benefit, A)
    today = _parse(today or _law.today_date())        # 기한은 한국 날짜 기준(비어 있으면 오늘)
    if today is None or isinstance(today, _dt.datetime):
        return {"error": "today는 YYYY-MM-DD"}
    claim_last, _skipped, claim_outside = _claim_deadline(d)
    expired = today > claim_last
    if expired:
        claim_period += f" — 지급일에 원천징수했다면 {claim_last.isoformat()}에 끝나 기준일({today.isoformat()}) 현재 지남" + ("(국세기본법 제45조의2제2항의 후발적 사유가 생기면 그 사유를 안 날부터 3개월 이내에는 청구 가능 — 같은 항 단서, 2020.1.1. 이후 지급분부터)" if d >= _rw.CLAIM_LATE_CAUSE_FROM
                               else "(후발적 사유에 따른 3개월 청구는 2020.1.1. 이후 지급분부터라 이 지급분에는 없음)")
        if claim_outside:
            claim_period += " " + HOLIDAY_TABLE_NOTE
    full_block = any("입증하지 못한 부분" not in b for b in blocked)
    if out_of_procedure:
        pass
    elif application_received is True:
        J.append(_j("신청 절차", "충족", f"지급 전에 {docs}를 받았다고 입력" + (" — 소득지급자는 받은 신청서를 납세지 관할 세무서장에게 제출" if benefit == "비과세·면제" else ""), f"{L} {proc_art}제1항"))
    elif application_received is False:
        J.append(_j("신청 절차", "미충족", f"지급 전에 {docs}를 받지 못함 — {benefit}을(를) 적용하지 않고 국내세율로 원천징수"
                    + ("" if full_block else f". 경정청구 기간: {claim_period}"), f"{L} {proc_art}제3항" + ("" if full_block else f", {claim_basis}")))
    else:
        J.append(_j("신청 절차", "확인 필요", f"지급 전에 {docs}를 받아야 {benefit} 적용 — 못 받거나 서류로 실질귀속자를 파악할 수 없으면 국내세율로 원천징수", f"{L} {proc_art}제1항·제3항"))
        check.append(f"{'제한세율 적용신청서' if benefit == '제한세율' else '비과세·면제신청서'}" + ("와 실질귀속자 증명서류" if d >= _rw.PROOF_DOC_FROM else "") + "를 지급 전에 받았는지(application_received)")

    pending = any(x["판정"] == "확인 필요" for x in J)
    domestic = f"{L} {A['원천']} 각 호의 국내세율로 원천징수"
    if full_block:
        check = []      # 혜택 전체를 막는 사유가 정해지면 남은 질문은 결론을 바꾸지 못한다(투자자 미입증은 그 부분만 막으므로 남김)
    if blocked and not full_block:
        concl = (f"투자자를 입증하지 못한 부분은 조약 혜택 적용 안 됨(입력 사실 기준) — 그 부분은 {domestic}. "
                 "입증한 투자자 부분이 있으면 그 부분은 투자자별로 조약·거주자·신청 요건을 따로 판정(fund_case='투자자 입증')")
    elif blocked:
        concl = f"조약 혜택 적용 안 됨(입력 사실 기준) — {'; '.join(blocked)}. {domestic}"
    elif out_of_procedure:
        concl = f"{benefit} 신청 절차의 대상 소득이 아님 — {out_of_procedure}"
    elif application_received is False:
        concl = (f"지급 때는 {benefit} 적용 안 됨 — 신청서 미수령으로 {domestic}. " + ("실체 요건에 확인할 것이 남아 있고, 갖추면 " if pending or treaty_shopping_suspected is None else "실체 요건은 입력 사실 기준 충족이라 ")
                 + ("경정청구 대상이나 기간 확인 — " if expired else "경정청구 가능 — ") + claim_period)
    elif pending or treaty_shopping_suspected is None:
        concl = "확인 필요 — 아래 확인 필요 사항을 채우면 다시 판정"
    else:
        concl = f"{benefit} 적용 가능(입력 사실 기준)" + (" — 조약·거주자 요건은 투자자별로 확인" if fund_case == "투자자 입증" else "")

    duties = []
    if out_of_procedure:
        duties.append(f"{L} {proc_art}의 비과세·면제 신청 절차(신청서 제출, 세무서장의 징수, 경정청구) 대상이 아님")
    elif benefit == "제한세율":
        if d >= _rw.FILING_DUTY_FROM:
            duties.append(f"원천징수의무자는 받은 신청서 등을 지급일이 속하는 연도의 다음 연도 2월 말일(원천징수의무자가 휴업·폐업한 경우에는 휴업일·폐업일이 속하는 달의 다음다음 달 말일)까지 납세지 관할 세무서장에게 제출({L} {proc_art}제4항, 2026.1.1. 이후 신청분부터)")
        else:
            duties.append("원천징수의무자가 신청서를 세무서에 내는 의무는 2026.1.1. 이후 신청분부터 — 이 지급일에는 보관")
    else:
        duties.append(f"소득지급자는 받은 신청서를 납세지 관할 세무서장에게 제출({L} {proc_art}제1항) — 기한은 시행령으로 확인")
        if d >= EXEMPT_PARA_FROM:
            duties.append(f"세무서장이 요건 미충족·사실과 다르다고 보면 소득지급자에게서 세액을 징수({L} {proc_art}제4항)")
    fund_unchecked = d < (_dt.date(2019, 1, 1) if benefit == "제한세율" else _dt.date(2022, 2, 18))
    if through_fund and not out_of_procedure:
        fund_is_owner = fund_case in ("조약상 납세의무자", "조약상 수익적 소유자") and d >= FUND_RULE_FROM
        duties.append((f"국외투자기구가 실질귀속자가 되는 경우에는 기구가 실질귀속자로서 신청서를 제출({L} {proc_art}제1항)" if fund_is_owner
                       else f"국외투자기구를 통해 지급되면 기구가 실질귀속자(투자자)의 신청서를 모아 그 명세가 든 국외투자기구 신고서와 함께 제출({L} {proc_art}제2항)")
                      + ("; 조약상 납세의무자로 실질귀속자가 되는 경우에는 투자자의 국가별 현황이 든 국외투자기구 신고서를 함께 제출(제1항 후단)" if fund_case == "조약상 납세의무자" and recipient == "외국법인" and d >= FUND_RULE_FROM else "")
                      + (f" — 이 지급일의 시행본은 대조하지 않음(law_article as_of={d:%Y%m%d}로 확인)" if fund_unchecked else ""))
    if not out_of_procedure and not full_block:
        duties.append(f"미적용분 경정청구: {claim_period}({claim_basis})"
                      + (" — 적용받은 제한세율에 오류가 있는 경우에도 같은 경정청구(2020.1.1. 시행본부터 있는 문언)" if benefit == "제한세율" and d >= _dt.date(2020, 1, 1) else ""))

    calc = []
    if income_kind in CALC_KIND and not out_of_procedure:
        applies = not blocked and application_received is not False
        calc.append({"도구": "계산 MCP nonresident_withholding",
                     "용도": ("제한세율과 국내세율 중 낮은 쪽으로 원천징수세액" if applies and benefit == "제한세율" else "비과세·면제가 적용되지 않을 때의 원천징수세액" if applies else "조약 혜택 없이 국내세율로 원천징수세액")
                             + (" — 투자자를 입증하지 못한 부분만. 입증한 부분은 투자자별로 따로 계산" if blocked and not full_block else "")
                             + (" — 혜택 적용이 정해지면" if applies and (pending or treaty_shopping_suspected is None) else ""),
                     "인자": {"income_kind": CALC_KIND[income_kind], "recipient_type": "법인" if recipient == "외국법인" else "개인", "year": d.year},
                     "채울 인자": ["amount", "residence_country"] + (["treaty_rate"] if applies and benefit == "제한세율" else [])})
    nxt = [f"tax_treaty(country='{country}')로 해당 소득 조문과 혜택 배제 조항 확인"]
    if income_kind in ("이자", "배당", "사용료"):
        nxt.append(f"treaty_withholding_rates(country='{country}', income='{income_kind}')로 제한세율과 지분 요건")
    if income_kind == "사용료":
        nxt.append("royalty_withholding_guide로 사용료 구분·서식·기한")
    if income_kind == "이자":
        nxt.append("interest_withholding_guide로 이자 원천징수 절차")
    if treaty_shopping_suspected or beneficial_owner is False:
        nxt.append("substance_attribution_guide로 실질 귀속자와 우회거래 추정 판정")
    return {"기준일": d.isoformat(), "적용 기준": APPLICATION, "수취인": recipient, "혜택": benefit, "결론": concl, "판정": J, "확인 필요": check,
            "절차": duties, "계산 다음 단계": calc, "다음 단계": nxt, "한계": LIMITS, "확인 시행본": VERIFIED}
