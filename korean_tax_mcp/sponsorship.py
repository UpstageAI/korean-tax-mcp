"""협찬비(현금)·제품 제공 행 판정 — 인플루언서 등에게 준 광고·게시 대가를 받는 쪽별로 한 번에 본다. Claude 작성(2026-12-24).

새 판정 규칙을 만들지 않는다. 받는 쪽에 따라 기존 도구의 결과를 조립한다.
- 국내 개인, 일시적: other_income.guide(일시적인적용역) — 소득 구분·필요경비·과세최저한·분리과세·원천징수세율
- 국내 개인, 계속·반복: other_income.guide(recurring)의 '사업소득 검토'와 해석 + 아래 원문 대조 조문(원천징수대상 사업소득)
- 해외 법인·해외 개인: royalty_withholding.guide(licensed=['용역']) — 국내원천·세율·절차·부가가치세 대리납부
- 국내 과세사업자: 아래 원문 대조 조문(원천징수 대상 아님, 세금계산서)
- 국내 면세사업자(면세 인적용역으로 사업자등록한 개인): 계속·반복 국내 개인과 같은 원천징수 + 계산서·지출증명서류 조문

이 모듈이 직접 쓰는 조문(법제처 시행본 대조, 2026-12-24 — 2026.1.1.·2026.12.24.·2027.1.1. 시행본의 해당 조·항·호):
- 소득세법 제127조제1항제3호, 제129조제1항제3호, 제164조제1항제3호·제6호 / 소득세법 시행령 제184조제1항·제3항
- 부가가치세법 제26조제1항제15호, 제52조제1항 / 부가가치세법 시행령 제42조제1호
- 법인세법 제116조제2항, 제75조의5제1항
- (2026-12-25 추가) 소득세법 제144조제1항, 제163조제1항 / 소득세법 시행령 제211조제5항 / 법인세법 시행령 제158조제2항제3호 — 세 시행본에서 부처 이름 말고 같음
2026.1.1.과 2026.12.24. 시행본은 부처 이름(기획재정부령 → 재정경제부령)만 다르다. 2027.1.1. 시행본에서 바뀐 것은 소득세법 제129조제1항제3호뿐이다 —
원천징수대상 사업소득 100분의 3 → 100분의 2(의료보건 용역, 보험모집·방문판매·음료 계약배달 판매 용역은 100분의 3, 외국인 직업운동가 100분의 20).
법률 제22151호 부칙 제16조: 이 법 시행(2027.1.1.) 이후 원천징수의무자가 소득을 지급하는 경우부터 적용.
2025.12.31. 이전 지급분은 이 조문들을 대조하지 않아 답하지 않는다.

국내에서 준 제품(시딩)의 부가가치세는 seeding.py가 본다(2026-12-25). 받는 사람의 소득·현물 원천징수는 판정하지 않는다.
판정하지 않는 것(해석을 찾지 못함 — 사유와 확인할 질문만 돌려준다): 판매 연동 수수료, 해외로 보낸 제품.
게시 약정 없이 준 현금은 대조하지 않아 판정하지 않는다.
판정하지 않는 사유에 적은 문언(부가가치세법 제21조제2항제1호)은
2026.12.24. 시행본만 확인했고 판정에 쓰지 않는다 — 다른 시행본과 견주지 않았고 연혁 재확인 대상(LAWS)에도 넣지 않았으므로 결과에 그 날짜를 붙인다.
"""
import datetime

from .errors import failure, input_error, out_of_scope
from . import other_income, royalty_withholding, seeding, verified_window
from .rows import row as _j, won as _won

LAWS = ("소득세법", "소득세법 시행령", "부가가치세법", "부가가치세법 시행령", "법인세법", "법인세법 시행령")
CHECKED, SCOPE = datetime.date(2026, 12, 24), "협찬"
DATE_MIN = datetime.date(2026, 1, 1)
DATE_MAX = datetime.date(2026, 12, 31)   # 내장 규칙을 그대로 답하는 끝 — 그 뒤는 연혁 재확인이 될 때만(늘리지 않는다)
D2027 = datetime.date(2027, 1, 1)        # 소득세법 제129조제1항제3호 100분의 2 — 2027.1.1. 이후 지급분(법률 제22151호 부칙 제16조)
MAX_ROWS = 50
VERIFIED = ("소득세법 제127조제1항·제129조제1항·제164조제1항, 소득세법 시행령 제184조, 부가가치세법 제26조제1항제15호·제52조, 부가가치세법 시행령 제42조, "
            "법인세법 제116조·제75조의5 — 법제처 2026.1.1.·2026.12.24.·2027.1.1. 시행본 대조(2026-12-24), 법률 제22151호 부칙 제16조. "
            "소득세법 제144조·제163조, 소득세법 시행령 제211조, 법인세법 시행령 제158조 — 같은 세 시행본 대조(2026-12-25). 제품 행: " + seeding.VERIFIED + ". "
            "기타소득·국외 지급 부분은 other_income_guide·royalty_withholding_guide의 확인 시행본")

RECIPIENTS = ("국내개인", "국내과세사업자", "국내면세사업자", "해외개인", "해외법인")
FORMS = ("현금", "제품", "판매연동수수료")
PLACES = ("국내", "국외")
ROW_KEYS = {
    "이름": "행을 구분할 이름(선택)",
    "받는_사람": " | ".join(RECIPIENTS),
    "형태": " | ".join(FORMS) + " (기본 현금)",
    "금액": "지급액(원, 선택). 형태가 제품이면 제품의 시가(부가가치세 제외 — 원가가 아님)",
    "게시_의무": "게시·촬영 등 용역 제공을 약정했는지 true | false (모르면 생략)",
    "견본품": "제품 — 비매품 표시 등 따로 거래될 수 없는 견본품인지 true | false(정품이면 false, 모르면 생략)",
    "계속_반복": "국내개인 — 같은 종류의 활동을 계속·반복하는지 true | false (모르면 생략)",
    "물적시설_고용": "국내개인·국내면세사업자 — 사업장 등 물적 시설을 갖추거나 근로자를 고용해 활동하는지 true | false (모르면 생략)",
    "국가": "해외 — 받는 쪽의 거주지국",
    "용역_제공_장소": "해외 — 촬영·게시 등 용역을 수행한 곳 " + " | ".join(PLACES) + " (모르면 생략)",
    "미화_금액": "해외 — 외국환은행을 통해 보낸(보낼) 한 건의 금액(미국 달러, 선택). 판정에는 쓰지 않고 메모의 '드러날 가능성'에만 씀",
    "콘텐츠_이용허락": "해외 — 결과물(영상·사진·초상)을 광고 소재로 다시 쓰는 이용허락 대가가 함께 들어 있는지 true | false (모르면 생략)",
}
_BOOL_KEYS = ("게시_의무", "견본품", "계속_반복", "물적시설_고용", "콘텐츠_이용허락")

# 판정하지 않는 형태 — 설계 때 해석 공백으로 적어 둔 네 가지. 국세법령정보시스템 검색(2026-12-24, 검색어당 한 번, 요지만 확인).
WORDING = "사유에 적은 조문 문언은 2026.12.24. 시행본 — 판정에 쓰지 않았고 다른 시행본과 견주지 않았습니다. 지급일 시행본은 law_article(as_of=지급일)로 확인"
UNRESOLVED = {
    "제품": {          # 해외에 보낸 제품 가운데 게시를 약정한 것 — 국내 행은 seeding.py가 부가가치세를 판정한다
        "사유": ("해외의 받는 사람에게 광고 용역의 대가로 보낸 제품이 영세율이 적용되는 수출인지(부가가치세법 제21조제2항제1호), 받는 사람의 소득을 어떤 금액으로 원천징수하는지를 "
               "직접 답한 해석은 찾지 못했습니다."),
        "검색": "국세법령정보시스템 '현물 광고 대가 제품 제공 원천징수 인플루언서' — 직접 답한 해석 없음",
        "질문": [("발송할 때 수출신고를 했나요(간이수출·목록통관 포함)?", "영세율로 신고할 근거 서류가 달라집니다."),
               ("제품 시가(판매가)와 원가는 각각 얼마인가요?", "대가로 본다면 공급가액과 받는 쪽 소득금액의 기준이 됩니다.")],
    },
    "판매연동수수료": {
        "사유": "판매 실적에 연동한 수수료의 소득 구분과 귀속 시기를 직접 답한 해석은 찾지 못했습니다. 찾은 회신은 '사실관계를 종합하여 판단'이라는 일반 기준뿐입니다.",
        "검색": "국세법령정보시스템 '제휴마케팅 수수료 소득구분 사업소득 기타소득' — 직접 답한 해석 없음(서면-2026-소득-0703 등은 사실판단 사항이라는 일반 기준)",
        "질문": [("수수료가 확정되는 때는 언제인가요(판매 시, 반품 기간 종료 시, 정산 시)?", "지급일과 귀속 시기가 달라지면 원천징수·지급명세서의 기준일이 바뀝니다."),
               ("받는 사람이 같은 활동을 계속·반복하나요, 사업자등록이 있나요?", "사업소득인지 기타소득인지, 세금계산서를 받을지가 갈립니다.")],
    },
    "해외 무상 발송": {
        "사유": ("해외로 무상 발송한 제품이 영세율이 적용되는 수출인지, 공급이 아닌 견본품인지는 사실에 따라 갈립니다. 찾은 해석은 요지만 확인했고 "
               "인플루언서에게 보낸 경우를 직접 다루지 않습니다."),
        "검색": ("국세법령정보시스템 '해외 무상 반출 견본품 영세율 수출' — 서면-2015-법령해석부가-1700(2016.2.3., 무상으로 해외 비거주자에게 공급하면 영세율, "
               "견본품이면 재화의 공급이 아님), 서면인터넷방문상담3팀-500(2005.4.14., 내국물품의 국외 무상반출은 수출하는 재화) — 요지만 확인, 인용 전 get_tax_ruling으로 본문 확인"),
        "질문": [("발송할 때 수출신고를 했나요(간이수출·목록통관 포함)?", "영세율로 신고할 근거 서류가 달라집니다."),
               ("받는 사람이 게시를 약정했나요?", "약정했으면 용역 대가로 준 제품, 아니면 무상 제공으로 봅니다.")],
    },
}

Q_RECURRING = ("이 사람이 같은 종류의 활동(협찬 게시 등)을 다른 곳을 포함해 계속·반복해서 하나요?",
               "계속·반복이면 사업소득(지급액의 {rate}% 원천징수), 일시적이면 기타소득(필요경비를 뺀 금액의 20%) — 원천징수 세액과 지급명세서 종류가 달라집니다.")
# 물적 시설·고용이 있다고 이미 답한 행 — 계속·반복이면 원천징수 대상이 아니다(위 문구의 '{rate}% 원천징수'와 어긋나지 않게 따로 둔다)
Q_RECURRING_FACILITY = (Q_RECURRING[0],
                        "계속·반복이면 물적 시설·고용을 갖춘 사업자의 용역이라 원천징수 대상이 아니고 세금계산서를 받습니다. 일시적이면 기타소득(필요경비를 뺀 금액의 20%)입니다.")
# 게시 약정 없이 준 현금 — 해석 공백 네 가지에 없던 경우. 대조하지 않았다.
CASH_NO_OBLIGATION = {
    "사유": ("이 도구는 게시·촬영 등 용역 제공을 약정하고 준 현금만 판정합니다. 약정 없이 준 현금이 받는 쪽에서 어떤 소득인지, 주는 쪽에서 어떤 비용인지는 "
           "조문·해석을 대조하지 않았습니다."),
    "질문": [("무엇의 대가로, 또는 어떤 사유로 준 현금인가요?", "게시·촬영 등 용역의 대가라면 게시_의무를 true로 넣어 다시 판정합니다. 대가가 아니면 이 도구의 판정 범위 밖입니다.")],
}
Q_FACILITY = ("이 사람이 사업장 등 물적 시설을 갖추거나 근로자를 고용해(편집자 등 고용 외 형태로 주된 업무를 맡기는 경우 포함) 활동하나요?",
              "갖추었으면 면세 인적용역이 아니어서 원천징수 대상이 아니고 세금계산서를 받아야 합니다. 아니면 지급액의 {rate}%를 원천징수합니다.")
Q_PLACE = ("촬영·게시 등 용역을 어디에서 수행했나요(국내 체류 중인지, 국외인지)?",
           "국내에서 수행했으면 국내원천 인적용역소득으로 20% 원천징수 대상(조약 확인), 국외면 국내법상 국내원천이 아닙니다.")
Q_LICENSE = ("대가에 결과물(영상·사진·초상)을 광고 소재로 다시 쓰는 이용허락 대가가 들어 있나요?",
             "들어 있으면 그 부분은 사용료로 따로 판정해야 합니다(국내 사용 여부·조약 제한세율) — royalty_withholding_guide(licensed=['용역','저작권']).")
Q_OBLIGATION = ("현금을 주면서 게시·촬영 등 용역 제공을 약정했나요?",
                "약정했으면 용역 대가로 이 행을 판정합니다. 약정이 없으면 용역 대가라는 전제가 서지 않아 판정하지 않습니다.")


def _q(pair, **fmt):
    return {"질문": pair[0], "답에 따라 바뀌는 것": pair[1].format(**fmt) if fmt else pair[1]}


def business_rate(d):
    """원천징수대상 사업소득 세율(%) — 소득세법 제129조제1항제3호 본문. 지급일 기준(법률 제22151호 부칙 제16조)."""
    return 2 if d >= D2027 else 3


def _rate_basis(d):
    if d >= D2027:
        return "소득세법 제129조제1항제3호(2027.1.1. 시행본 — 100분의 2), 법률 제22151호 부칙 제16조(2027.1.1. 이후 지급분부터)"
    return "소득세법 제129조제1항제3호(100분의 3 — 2026.12.31.까지 지급분)"


def _unresolved(kind):
    u = UNRESOLVED[kind]
    asks = u["질문"]
    return {"결론": "판정하지 않음 — 해석 미확보", "해석 미확보": {"구분": kind, "사유": u["사유"], "검색": u["검색"], "문언 확인": WORDING},
            "확인할 사실": [{"질문": a, "답에 따라 바뀌는 것": b} for a, b in asks], "넘길 값": None}


def _cash_without_obligation():
    u = CASH_NO_OBLIGATION
    return {"결론": "판정하지 않음 — 대조하지 않음", "판정하지 않는 사유": {"구분": "약정 없이 준 현금", "사유": u["사유"]},
            "확인할 사실": [{"질문": a, "답에 따라 바뀌는 것": b} for a, b in u["질문"]], "넘길 값": None}


def _one_off_conclusion(one_off):
    """일시적(기타소득) 행의 결론 한 줄 — 기존 도구의 과세최저한·원천징수세율 판정을 그대로 옮긴다."""
    verdict = {p["항목"]: p["판정"] for p in one_off["판정"]}
    floor = verdict.get("과세최저한", "")
    if "과세 안 함" in floor:
        return f"기타소득(일시적 인적용역) — {floor}, 원천징수할 세액 없음"
    return "기타소득(일시적 인적용역) — " + verdict.get("원천징수세율", "원천징수세율 확인") + ", 필요경비를 뺀 금액에 적용"


def _merge_rulings(*lists):
    seen, out = set(), []
    for items in lists:
        for item in items or []:
            key = item.get("문서번호") if isinstance(item, dict) else str(item)
            if key not in seen:
                seen.add(key)
                out.append(item)
    return out


def _one_off_basis(one_off):
    """일시적(기타소득) — 기존 도구의 판정 줄에 지급명세서 줄만 더한다."""
    return list(one_off["판정"]) + [
        _j("증빙", "지급명세서 제출", "기타소득을 국내에서 지급하는 자는 지급명세서를 제출합니다. 제출기한과 제출 예외(과세최저한 해당분 등)는 이 도구가 대조하지 않았습니다 — law_article로 확인.",
           "소득세법 제164조제1항제6호")]


def _domestic_business(d, amount, facility, recurring_item):
    """국내 개인, 계속·반복 — 원천징수대상 사업소득."""
    rate = business_rate(d)
    out = {"쓴 도구": ["other_income_guide(facts.recurring)"], "판정": [], "확인할 사실": []}
    if recurring_item:
        out["판정"].append(recurring_item)
    if facility:
        out["결론"] = "원천징수 대상 아님 — 물적 시설·고용을 갖춘 사업자의 용역(세금계산서 수취)"
        out["판정"] += [
            _j("원천징수", "대상 아님",
               "원천징수대상 사업소득은 부가가치세가 면제되는 인적용역(부가가치세법 제26조제1항제15호)의 공급에서 생긴 소득입니다. 면세 인적용역은 개인이 물적 시설 없이 "
               "근로자를 고용하지 않고 독립된 자격으로 공급하는 용역이라, 시설·고용을 갖추었으면 해당하지 않습니다.",
               "소득세법 제127조제1항제3호, 소득세법 시행령 제184조제1항, 부가가치세법 시행령 제42조제1호"),
            _j("증빙·부가가치세", "세금계산서 수취",
               "과세되는 용역을 공급받은 것이므로 세금계산서 등 증명서류를 받아 보관합니다(지급자가 법인일 때). 받지 않으면 손금으로 인정되는 금액의 100분의 2가 가산세입니다. 증명서류를 받지 않아도 되는 예외(제116조제2항 단서)는 시행령으로 확인합니다.",
               "법인세법 제116조제2항제3호, 제75조의5제1항")]
        out["넘길 값"] = None
        return out
    out["결론"] = f"사업소득 — 지급액의 {rate}% 원천징수" + ("(물적 시설·고용이 없다는 전제)" if facility is None else "")
    out["판정"] += [
        _j("원천징수", f"지급액의 {rate}%",
           "부가가치세가 면제되는 인적용역(개인이 물적 시설 없이 근로자를 고용하지 않고 독립된 자격으로 공급하는 용역)의 공급에서 생긴 소득은 원천징수대상 사업소득입니다. "
           "지급자가 사업자·법인이면 지급할 때 원천징수합니다. 의료보건 용역, 보험모집·방문판매·음료 계약배달 판매 용역은 2027.1.1. 이후에도 100분의 3이나 이 행과 무관합니다. "
           "지방소득세는 따로입니다(이 도구는 대조하지 않음).",
           f"소득세법 제127조제1항제3호, 소득세법 시행령 제184조제1항·제3항, 부가가치세법 제26조제1항제15호, 부가가치세법 시행령 제42조제1호, {_rate_basis(d)}"),
        _j("증빙", "지급명세서 제출", "원천징수대상 사업소득을 국내에서 지급하는 자는 지급명세서를 제출합니다. 제출기한과 간이지급명세서는 이 도구가 대조하지 않았습니다 — law_article로 확인.",
           "소득세법 제164조제1항제3호"),
        _j("부가가치세", "면세(세금계산서 없음)", "면세 인적용역이면 부가가치세가 면제됩니다. 어느 목의 용역인지는 계약 내용으로 확인합니다.",
           "부가가치세법 제26조제1항제15호, 부가가치세법 시행령 제42조제1호")]
    if facility is None:
        out["확인할 사실"].append(_q(Q_FACILITY, rate=rate))
    args = {"kind": "사업", "year": d.year, "paid_date": d.isoformat(), "continuous_personal_service": True}
    if amount is not None:
        args["amount"] = int(amount)
        out["원천징수세액(소득세)"] = {"금액": _won(int(amount * rate / 100)), "산식": f"지급액 {_won(amount)} × {rate}% — 단수 처리·소액부징수 미반영, 지방소득세 별도"}
    out["넘길 값"] = {"도구": "계산 MCP withholding_tax", "인자": args, "주의": "계산 MCP 인자 이름·허용값은 그 도구 설명으로 확인"}
    return out


Q_EXEMPT_FACILITY = (Q_FACILITY[0],
                     "갖추었으면 면세 인적용역이 아니어서 원천징수 대상이 아니고, 면세사업자 등록이 맞는지부터 확인해야 합니다. 아니면 지급액의 {rate}%를 원천징수합니다.")
Q_EXEMPT_REGISTRATION = ("이 사업자가 과세사업도 함께 등록했나요(겸영), 이 거래에 발급한 증빙이 세금계산서인가요 계산서인가요?",
                         "광고 용역이 과세되는 용역이면 세금계산서를 받아야 하고, 계산서를 받았다면 증빙이 맞지 않습니다.")


def _domestic_exempt_business(d, amount, facility):
    """국내 면세사업자 — 면세 인적용역(부가가치세법 시행령 제42조제1호)으로 사업자등록한 개인. 사업자이므로 계속·반복은 묻지 않는다."""
    rate = business_rate(d)
    out = _domestic_business(d, amount, facility, None)
    out["쓴 도구"] = []
    out["전제"] = ["면세 인적용역으로 사업자등록한 개인이 자기 이름으로 공급한 용역이라는 전제입니다. 광고 용역이 면세 인적용역(부가가치세법 시행령 제42조제1호 각 목)에 드는지는 계약 내용으로 확인합니다 — "
                 "이 도구는 어느 목인지 판정하지 않습니다."]
    if facility:
        out["결론"] = "원천징수 대상 아님 — 물적 시설·고용을 갖춘 사업자는 면세 인적용역 요건에 맞지 않음(면세사업자 등록과 증빙 확인)"
        out["확인할 사실"] = [_q(Q_EXEMPT_REGISTRATION)]
        return out
    if facility is None:
        out["확인할 사실"] = [_q(Q_EXEMPT_FACILITY, rate=rate)]
    out["판정"].append(
        _j("계산서", "원천징수영수증 발급으로 갈음" + ("(물적 시설·고용이 없어 원천징수한 경우)" if facility is None else ""),
           "사업자등록을 한 사업자는 용역을 공급할 때 계산서를 발급합니다. 다만 용역을 공급받는 자(지급자)로부터 사업소득 원천징수영수증을 발급받으면 계산서를 발급한 것으로 봅니다. "
           "지급자가 법인이면 원천징수대상 사업소득자로부터 공급받은 용역은 원천징수한 것에 한정해 세금계산서·계산서 등 지출증명서류를 받지 않아도 됩니다 — 원천징수를 하지 않았으면 이 예외가 적용되지 않습니다.",
           "소득세법 제163조제1항, 제144조제1항, 소득세법 시행령 제211조제5항, 법인세법 시행령 제158조제2항제3호"))
    return out


def _domestic_individual(d, row, amount):
    recurring, facility = row.get("계속_반복"), row.get("물적시설_고용")
    rate = business_rate(d)
    one_off = other_income.guide(d.isoformat(), "일시적인적용역", amount, {})
    if "error" in one_off:
        return {"결론": "판정하지 않음", "오류": one_off["error"], "넘길 값": None}, None
    rechecked = one_off.get("연혁 재확인")
    if recurring is False:
        out = {"결론": _one_off_conclusion(one_off),
               "쓴 도구": ["other_income_guide(income_item='일시적인적용역')"], "판정": _one_off_basis(one_off), "확인할 사실": []}
        if "원천징수세액(소득세)" in one_off:
            out["원천징수세액(소득세)"] = one_off["원천징수세액(소득세)"]
        out["넘길 값"] = one_off.get("계산 다음 단계")
    else:
        looked = other_income.guide(d.isoformat(), "일시적인적용역", amount, {"recurring": True})
        item = next((p for p in looked.get("판정", []) if p["판정"] == "사업소득 검토"), None)
        if recurring:
            out = _domestic_business(d, amount, facility, item)
        else:
            biz = _domestic_business(d, amount, facility, item)
            out = {"결론": "확인 필요 — 계속·반복이면 사업소득, 일시적이면 기타소득",
                   "쓴 도구": ["other_income_guide(income_item='일시적인적용역')", "other_income_guide(facts.recurring)"],
                   "가능한 결과": [{"전제": "계속·반복", "결론": biz["결론"], "판정": biz["판정"], "넘길 값": biz["넘길 값"],
                                 **({"원천징수세액(소득세)": biz["원천징수세액(소득세)"]} if "원천징수세액(소득세)" in biz else {})},
                                {"전제": "일시적", "결론": _one_off_conclusion(one_off), "판정": _one_off_basis(one_off), "넘길 값": one_off.get("계산 다음 단계"),
                                 **({"원천징수세액(소득세)": one_off["원천징수세액(소득세)"]} if "원천징수세액(소득세)" in one_off else {})}],
                   "확인할 사실": [_q(Q_RECURRING_FACILITY) if facility else _q(Q_RECURRING, rate=rate)] + biz["확인할 사실"], "넘길 값": None}
    # 계속·반복 쪽을 본 행은 그 호출(facts.recurring)이 돌려준 해석도 함께 싣는다
    rulings = _merge_rulings(one_off.get("관련 해석"), None if recurring is False else looked.get("관련 해석"))
    if rulings:
        out["관련 해석"] = rulings
    return out, rechecked


def _domestic_vat_business(d, amount):
    out = {"결론": "원천징수 없음 — 세금계산서 수취", "쓴 도구": [], "확인할 사실": [],
           "판정": [
               _j("원천징수", "대상 아님",
                  "원천징수대상 사업소득은 부가가치세가 면제되는 용역(부가가치세법 제26조제1항제5호·제15호)의 공급에서 생긴 소득입니다. 과세사업자가 공급한 과세 용역의 대가는 대상이 아닙니다.",
                  "소득세법 제127조제1항제3호, 소득세법 시행령 제184조제1항"),
               _j("증빙·부가가치세", "세금계산서 수취",
                  "법인이 사업자로부터 용역을 공급받고 대가를 지급하면 세금계산서 등 증명서류를 받아 보관합니다. 받지 않으면 손금으로 인정되는 금액의 100분의 2가 가산세입니다. 증명서류를 받지 않아도 되는 예외(제116조제2항 단서)는 시행령으로 확인합니다"
                  "(지급자가 법인일 때 — 개인사업자인 지급자의 규정은 이 도구가 대조하지 않음). 과세사업자인지는 사업자등록 상태 조회로 확인합니다 — 간이과세자·면세사업자면 받을 증빙이 달라집니다.",
                  "법인세법 제116조제2항제3호, 제75조의5제1항")],
           "넘길 값": None}
    if amount is not None:
        out["판정"][1]["가산세(받지 않았을 때)"] = {"금액": _won(int(amount * 0.02)), "산식": f"{_won(amount)} × 2% — 입력한 금액이 손금으로 인정되는 금액이라는 전제"}
    return out


def _overseas(d, row, amount, corp, payer_vat_exempt_business):
    country, place, lic = row.get("국가"), row.get("용역_제공_장소"), row.get("콘텐츠_이용허락")
    if not country:
        return {"결론": "판정하지 않음", "오류": "해외 행은 국가(거주지국)가 필요합니다", "넘길 값": None}, None
    kinds = ["용역"] + (["저작권"] if lic else [])
    r = royalty_withholding.guide(payment_date=d.isoformat(), recipient_country=country, recipient_type="법인" if corp else "개인", licensed=kinds,
                                  services_performed_in_korea=None if place is None else place == "국내", amount_krw=amount,
                                  payer_vat_exempt_business=payer_vat_exempt_business)
    if "error" in r:
        return {"결론": "판정하지 않음", "오류": r["error"], "넘길 값": None}, None
    wanted = ("국내원천(용역)", "국내 세율", "절차 — 원천징수·납부", "절차 — 지급명세서", "부가가치세 대리납부", "소득 구분(저작권)", "소득 구분(혼합계약)", "국내원천")
    decision = r["결정"]
    out = {"결론": ("용역과 콘텐츠 이용허락이 섞인 대가: " if lic else "용역 대가로 볼 때: ") + decision["결론"], "쓴 도구": [f"royalty_withholding_guide(licensed={kinds})"],
           "판정": [p for p in r["판정"] if p["항목"] in wanted], "확인할 사실": []}
    for key in ("가능한 결과", "전제", "구성요소"):
        if decision.get(key):
            out[key] = decision[key]
    out.setdefault("전제", [])
    out["전제"] = list(out["전제"]) + [
        ("용역 부분은 인적용역 대가로, 이용허락 부분은 사용료로 본 결과입니다 — 금액을 두 부분으로 나누는 기준은 계약 내용으로 정합니다. " if lic
         else "광고·게시 대가를 인적용역 대가로 본 결과입니다. ") + ("외국법인이 받는 대가가 인적용역소득(법인세법 제93조제6호)인지 사업소득(제5호)인지는 계약 내용과 시행령으로 확인해야 합니다."
                                              if corp else "개인의 인적용역은 조세조약의 독립적 인적용역·예능인 조항에 따라 달라집니다 — tax_treaty로 확인.")]
    if place is None:
        out["확인할 사실"].append(_q(Q_PLACE))
    if lic is None:
        out["확인할 사실"].append(_q(Q_LICENSE))
    args = {"income_kind": "인적용역", "recipient_type": "법인" if corp else "개인", "residence_country": country, "year": d.year}
    if amount is not None and not lic:
        args["amount"] = int(amount)
    if place:
        args["service_location"] = place
    out["넘길 값"] = {"도구": "계산 MCP nonresident_withholding", "인자": args,
                   "주의": ("이용허락 대가가 섞여 있어 금액을 넣지 않았습니다 — 용역분과 이용허락분으로 나눈 뒤 용역분은 이 인자에 amount를 더해, 이용허락분은 income_kind='사용료'로 따로 계산. "
                          if lic else "용역 수행 장소와 조약 조항을 확인한 뒤 계산. 이용허락 대가가 섞였으면 그 부분은 income_kind='사용료'로 따로. ")
                         + "인자 이름·허용값은 그 도구 설명으로 확인"}
    if d.year > 2026:
        out["넘길 값"]["주의"] += f". 계산 도구의 year 범위가 {d.year}년을 받지 않으면 그 도구 설명을 확인"
    return out, r.get("연혁 재확인")


def overview():
    return {"도구": "sponsorship_payment_guide",
            "설명": "협찬비(현금) 지급 행과 국내에서 준 제품 행을 받는 쪽별로 판정 — 원천징수 여부·세율의 근거 조문, 증빙, 부가가치세 처리, 계산 MCP에 넘길 값, 확인할 질문 목록",
            "입력": {"payment_date": "지급일 YYYY-MM-DD(2026-01-01~2026-12-31, 그 뒤는 연혁 재확인이 될 때)", "rows": ROW_KEYS,
                   "payer_vat_exempt_business": "지급자가 면세사업을 하는지(해외 행의 부가가치세 대리납부 판정) true | false"},
            "받는 쪽별로 쓰는 도구": {
                "국내개인": "일시적이면 other_income_guide(일시적인적용역), 계속·반복이면 원천징수대상 사업소득 조문(소득세법 제127조·제129조, 시행령 제184조)",
                "국내과세사업자": "원천징수 대상 아님(시행령 제184조제1항) + 세금계산서(법인세법 제116조제2항·제75조의5)",
                "국내면세사업자": "면세 인적용역으로 등록한 개인 — 원천징수대상 사업소득 조문 + 계산서·지출증명서류(소득세법 시행령 제211조제5항, 법인세법 시행령 제158조제2항제3호)",
                "해외개인·해외법인": "royalty_withholding_guide(licensed=['용역']) — 국내원천·세율·절차·대리납부"},
            "지급일에 따라 달라지는 것": [{"항목": "원천징수대상 사업소득 세율", "변화": "2026.12.31.까지 지급분 100분의 3 → 2027.1.1. 이후 지급분 100분의 2",
                                   "근거": "소득세법 제129조제1항제3호, 법률 제22151호 부칙 제16조"}],
            "제품 행(국내)": {"게시 약정 있음": "재화의 공급 — 시가로 과세, 세금계산서 발급(부가46015-2085(1997.09.09.))", "게시 약정 없음": "사업상 증여 — 시가로 과세, 세금계산서 발급의무 없음(부가46015-2902(1997.12.26.))",
                          "사업자에게 준 견본품": "재화의 공급 아님(부가가치세법 시행령 제20조제1호)", "판정하지 않는 부분": seeding.UNDECIDED_INCOME["사유"]},
            "판정하지 않는 것": {**{k: v["사유"] for k, v in UNRESOLVED.items()}, "약정 없이 준 현금": CASH_NO_OBLIGATION["사유"]},
            "판정하지 않는 사유의 문언": WORDING,
            "한계": LIMITS, "확인 시행본": VERIFIED}


LIMITS = [
    "기존 판정 도구의 결과를 조립합니다 — 계속·반복 여부, 물적 시설·고용, 용역 수행 장소 같은 사실 판단은 입력값으로만 씁니다. 모르는 값은 '확인할 사실'의 질문으로 돌려줍니다.",
    "제품 행은 국내에서 준 제품의 부가가치세까지만 판정합니다 — 받는 사람의 소득과 현물에서 세금을 떼는 방법, 해외로 보낸 제품, 판매 연동 수수료는 판정하지 않습니다(해석 미확보). 게시 약정 없이 준 현금도 판정하지 않습니다(대조하지 않음).",
    "'국내면세사업자'는 면세 인적용역으로 사업자등록한 개인입니다(면세 법인은 다루지 않음). 국내·해외 에이전시 경유 지급은 이 도구의 받는 쪽 구분에 없습니다 — 에이전시가 과세사업자면 '국내과세사업자' 행으로 봅니다.",
    "세액은 계산하지 않습니다. 금액을 주면 보여 주는 원천징수세액은 판정 확인용이고, 신고·납부할 세액과 가산세는 계산 MCP 결과를 씁니다.",
    "지방소득세, 지급명세서·간이지급명세서 제출기한, 매입세액 공제 요건, 손금 성격(광고선전비·기업업무추진비)은 대조하지 않았습니다.",
    "2025.12.31. 이전 지급분은 이 도구가 직접 쓰는 조문을 대조하지 않아 답하지 않습니다.",
]


def guide(payment_date=None, rows=None, payer_vat_exempt_business=None):
    if not payment_date and not rows:
        return overview()
    if not payment_date:
        return input_error("payment_date(지급일 YYYY-MM-DD)가 필요함")
    try:
        d = datetime.date.fromisoformat(str(payment_date))
    except ValueError:
        return input_error(f"payment_date는 YYYY-MM-DD 형식이어야 함: {payment_date}")
    if d < DATE_MIN:
        return out_of_scope(f"payment_date {d} — 2025.12.31. 이전 지급분은 원문을 대조하지 않아 답하지 않습니다(지원 범위는 {DATE_MIN.isoformat()}부터). law_article(as_of=지급일)로 확인")
    if not isinstance(rows, list) or not rows:
        return {**input_error("rows(지급 행 목록)가 필요함"), "rows 키": ROW_KEYS}
    if len(rows) > MAX_ROWS:
        return input_error(f"rows는 한 번에 {MAX_ROWS}행까지")
    rechecked, blocked = verified_window.beyond(LAWS, CHECKED, DATE_MAX, d, SCOPE)
    if blocked:
        return failure(f"payment_date {d} — {blocked.message}", blocked.kind)

    out_rows, questions, counts = [], {}, {"판정함": 0, "확인 필요": 0, "판정하지 않음": 0}
    for n, row in enumerate(rows, 1):
        if not isinstance(row, dict):
            return {**input_error(f"rows[{n}]는 객체여야 함"), "rows 키": ROW_KEYS}
        unknown = [k for k in row if k not in ROW_KEYS]
        if unknown:
            return {**input_error(f"rows[{n}] 알 수 없는 키: {unknown}"), "rows 키": ROW_KEYS}
        who, form = row.get("받는_사람"), row.get("형태") or "현금"
        if who not in RECIPIENTS:
            return input_error(f"rows[{n}] 받는_사람은 {' | '.join(RECIPIENTS)}")
        if form not in FORMS:
            return input_error(f"rows[{n}] 형태는 {' | '.join(FORMS)}")
        for k in _BOOL_KEYS:
            if row.get(k) is not None and not isinstance(row[k], bool):
                return input_error(f"rows[{n}] {k}는 true | false(모르면 생략)")
        if row.get("용역_제공_장소") not in (None,) + PLACES:
            return input_error(f"rows[{n}] 용역_제공_장소는 {' | '.join(PLACES)}")
        amount = row.get("금액")
        if amount is not None and (isinstance(amount, bool) or not isinstance(amount, (int, float)) or amount < 0):
            return input_error(f"rows[{n}] 금액은 0 이상의 수(원)")
        usd = row.get("미화_금액")
        if row.get("견본품") is not None and form != "제품":
            return input_error(f"rows[{n}] 견본품은 형태가 제품인 행에만 넣습니다")
        if usd is not None and (isinstance(usd, bool) or not isinstance(usd, (int, float)) or usd < 0 or who not in ("해외개인", "해외법인")):
            return input_error(f"rows[{n}] 미화_금액은 해외 행의 0 이상의 수(미국 달러)")
        if who == "국내면세사업자" and row.get("계속_반복") is not None:
            return input_error(f"rows[{n}] 국내면세사업자는 사업자라 계속_반복을 받지 않습니다 — 사업자등록이 없으면 '국내개인'으로 넣으세요")
        label = str(row.get("이름") or f"{n}행")
        sub = None
        overseas = who in ("해외개인", "해외법인")
        if form == "제품":
            res = _unresolved("해외 무상 발송" if row.get("게시_의무") is not True else "제품") if overseas else seeding.guide(d, row, amount, label)
        elif form == "판매연동수수료":
            res = _unresolved("판매연동수수료")
        elif row.get("게시_의무") is False:
            res = _cash_without_obligation()
        elif who == "국내개인":
            res, sub = _domestic_individual(d, row, amount)
        elif who == "국내과세사업자":
            res = _domestic_vat_business(d, amount)
        elif who == "국내면세사업자":
            res = _domestic_exempt_business(d, amount, row.get("물적시설_고용"))
        else:
            res, sub = _overseas(d, row, amount, who == "해외법인", payer_vat_exempt_business)
        undecided = "해석 미확보" in res or "판정하지 않는 사유" in res or "오류" in res
        if form == "현금" and row.get("게시_의무") is None and not undecided:
            res.setdefault("전제", [])
            res["전제"] = list(res["전제"]) + ["게시·촬영 등 용역 제공을 약정하고 준 현금이라는 전제입니다."]
            res["확인할 사실"] = [_q(Q_OBLIGATION)] + list(res.get("확인할 사실") or [])
        if undecided:
            state = "판정하지 않음"
        elif res.get("확인할 사실") or "확인 필요" in res["결론"] or "판정하지 않은 부분" in res:          # 일부라도 판정하지 않았으면 '판정함'으로 세지 않는다
            state = "확인 필요"
        else:
            state = "판정함"
        counts[state] += 1
        for q in res.get("확인할 사실") or []:
            # 같은 질문이라도 답에 따라 바뀌는 것이 다르면 따로 싣는다(행마다 이미 준 사실이 다를 수 있다)
            questions.setdefault((q["질문"], q["답에 따라 바뀌는 것"]),
                                 {"질문": q["질문"], "답에 따라 바뀌는 것": q["답에 따라 바뀌는 것"], "행": []})["행"].append(label)
        entry = {"행": label, "받는 사람": who, "형태": form, **({"금액": _won(amount)} if amount is not None else {}), "상태": state, **res}
        if sub and "연혁 재확인" not in entry:
            entry["기존 도구의 연혁 재확인"] = sub
        out_rows.append(entry)

    out = {"지급일": d.isoformat(), "요약": counts, "행": out_rows, "질문 목록": list(questions.values()),
           "질문 안내": "도구는 되묻지 않습니다 — 질문마다 답에 따라 바뀌는 것을 붙였습니다. 답을 받으면 해당 키를 채워 다시 부르세요.",
           "한계": LIMITS,
           "다음 단계": ("금액은 행마다 '넘길 값'의 계산 MCP 도구로 계산. 원문은 law_article(law_name='소득세법', article='제129조', as_of=지급일), "
                      "서면 메모는 tax_memo_guide → build_tax_memo — 이 판정을 세무사용·대표용 두 벌로 내려면 build_tax_memo(structure={head}, payment_review={같은 입력}). 인용은 verify_citations"),
           "확인 시행본": VERIFIED}
    return verified_window.attach_recheck(out, rechecked)
