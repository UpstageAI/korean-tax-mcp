"""지급 검토 메모 두 벌 — 세무사용(근거 상세)이 원본, 대표용(한 장)은 그 요약. Claude 작성(2026-12-24).

build_tax_memo(payment_review=...)가 부른다. 판정은 새로 하지 않는다 — sponsorship.guide를 서버가 직접 다시 돌려 그 결과만 두 틀에 담는다
(호출자가 옮겨 적은 판정을 받지 않으므로 두 벌이 도구 결과와 어긋날 수 없다).

'드러날 가능성' 등급은 세액 크기가 아니라 "과세관청에 제출되는 자료끼리 맞춰 보면 어긋남이 보이는가"로 나눈다. 금액은 등급과 따로 적는다.
- 높음: 제출되는 자료끼리 맞춰 보면 보임
- 중간: 한 건으로는 안 보이고 제출 자료가 쌓여 횟수·추세로 보임
- 낮음: 제출되는 자료가 아니라 계약서·게시물 등 질문·조사로 확인하는 사실
등급마다 맞춰 보는 자료와 그 자료가 제출·확인되는 근거 조문을 붙인다. 근거를 대지 못하면 등급을 붙이지 않는다(통보 기준 금액을 넘는지 모르는 해외 지급).
추징·처벌 여부는 말하지 않는다 — 등급은 드러날 가능성일 뿐이다.

등급 근거 조문(법제처 2026.12.24. 시행본 대조, 2026-12-24): 소득세법 제70조제1항, 제164조제1항제3호·제6호, 제164조의2제1항, 제170조제1항,
소득세법 시행령 제185조제1항, 법인세법 제120조의2제1항, 제122조, 부가가치세법 제32조제3항, 제54조제1항, 외국환거래법 제21조제1항, 외국환거래법 시행령 제36조제2항.
외국환거래규정(고시) 제4-8조제1항은 2026.1.1.과 2026.12.24. 기준 시행본이 같다(2026-12-25 대조).
지급일 시행본과 견주지 않았으므로 결과에 대조일을 붙인다.
"""
import re

from . import seeding, sponsorship

GRADES = ("높음", "중간", "낮음")
GRADE_DEF = {
    "높음": "과세관청에 제출되는 자료끼리 맞춰 보면 어긋남이 보임",
    "중간": "한 건으로는 보이지 않고, 제출된 자료가 쌓이면 횟수·추세로 보임",
    "낮음": "제출되는 자료가 아니라 계약서·게시물 등 질문·조사로 확인하는 사실",
}
GRADE_NOTE = ("등급은 세액 크기가 아니라 드러날 가능성입니다(금액은 따로 적음). 과세관청이 실제로 어떤 대조를 하는지, 추징·제재가 있을지는 이 도구가 말하지 않습니다. "
              "근거 조문은 법제처 2026.12.24. 시행본으로 대조했고 지급일 시행본과는 견주지 않았습니다.")
AUDIENCES = ("adviser", "owner", "both")

USD_REPORTED = 10_000          # 외국환거래규정 제4-8조제1항제4호 — 한 건에 미화 1만불을 '초과'하는 금액
_ASK = "소득세법 제170조제1항, 법인세법 제122조(질문·조사 — 제출 자료가 아님)"
# 어긋날 수 있는 경우 → 등급·맞춰 보는 자료·근거 조문
EXPOSURE = {
    "사업소득 신고": {
        "등급": "높음", "어긋나는 경우": "세금을 떼지 않았거나 지급 내역 신고를 빠뜨린 경우, 받는 사람의 신고와 소득 종류·금액이 다른 경우",
        "맞춰 보는 자료": "지급자의 지급명세서·원천징수이행상황신고서 ↔ 받는 사람의 종합소득세 신고",
        "근거": "소득세법 제164조제1항제3호(지급명세서 제출), 소득세법 시행령 제185조제1항(원천징수이행상황신고서 제출), 소득세법 제70조제1항(받는 사람의 종합소득 과세표준 확정신고)"},
    "기타소득 신고": {
        "등급": "높음", "어긋나는 경우": "세금을 떼지 않았거나 지급 내역 신고를 빠뜨린 경우",
        "맞춰 보는 자료": "지급자의 지급명세서 ↔ 지급자의 원천징수이행상황신고서(받는 사람이 종합소득세를 신고하면 그 신고와도)",
        "근거": "소득세법 제164조제1항제6호(지급명세서 제출), 소득세법 시행령 제185조제1항(원천징수이행상황신고서 제출), 소득세법 제70조제1항"},
    "반복 지급": {
        "등급": "중간", "어긋나는 경우": "한 번뿐인 일로 처리했는데 같은 사람에게 여러 번 지급한 경우(계속·반복이면 소득 종류가 달라짐)",
        "맞춰 보는 자료": "같은 받는 사람 앞으로 제출된 지급명세서의 횟수·기간(한 건으로는 보이지 않음)",
        "근거": "소득세법 제164조제1항제6호(지급명세서 제출 — 기재 사항은 시행령·서식이며 대조하지 않음)"},
    "세금계산서": {
        "등급": "높음", "어긋나는 경우": "세금계산서를 받지 않았거나 상대방이 신고한 내용과 다른 경우",
        "맞춰 보는 자료": "공급자의 매출처별 세금계산서합계표·전자세금계산서 발급명세 ↔ 지급자의 매입처별 세금계산서합계표",
        "근거": "부가가치세법 제54조제1항(매출·매입처별 세금계산서합계표 제출), 제32조제3항(전자세금계산서 발급명세 전송)",
        "주의": "양쪽 모두 세금계산서 없이 처리한 거래는 이 대조로 보이지 않습니다."},
    "제품 세금계산서": {
        "등급": "높음", "어긋나는 경우": "제품을 준 쪽과 광고를 해 준 쪽 가운데 한쪽만 세금계산서를 발급·신고한 경우",
        "맞춰 보는 자료": "두 사업자가 제출하는 매출처별 ↔ 매입처별 세금계산서합계표·전자세금계산서 발급명세",
        "근거": "부가가치세법 제54조제1항(매출·매입처별 세금계산서합계표 제출), 제32조제3항(전자세금계산서 발급명세 전송)",
        "주의": "양쪽 모두 세금계산서 없이 처리한 거래는 이 대조로 보이지 않습니다."},
    "제품 사실": {
        "등급": "낮음", "어긋나는 경우": "제품을 무상으로 준 사실을 신고에 넣지 않았거나, 게시 약정·견본품인지·받는 사람이 실제와 다른 경우",
        "맞춰 보는 자료": "제품 출고 기록·계약서·게시물(제출되는 자료가 아님)", "근거": _ASK},
    "국내 사실": {
        "등급": "낮음", "어긋나는 경우": "계속·반복 여부, 사업장·직원을 갖추었는지가 실제와 다른 경우",
        "맞춰 보는 자료": "계약서·게시물·사업장 현황(제출되는 자료가 아님)", "근거": _ASK},
    "해외 사실": {
        "등급": "낮음", "어긋나는 경우": "일을 한 곳(국내·국외), 결과물 이용허락 대가가 섞였는지가 실제와 다른 경우",
        "맞춰 보는 자료": "계약서·촬영 기록·게시물(제출되는 자료가 아님)", "근거": _ASK},
    "해외 지급": {          # 미화 1만불을 넘는지 모르거나 넘지 않는 행 — 넘으면 아래 '해외 지급(1만불 초과)'
        "등급": None, "어긋나는 경우": "해외로 보낸 대가에서 세금을 떼지 않았거나 지급 내역 신고를 빠뜨린 경우",
        "맞춰 보는 자료": "해외 지급 자료 ↔ 지급자의 지급명세서·원천징수 신고",
        "근거": "소득세법 제164조의2제1항, 법인세법 제120조의2제1항(비거주자·외국법인 국내원천소득 지급명세서 제출)",
        "등급을 붙이지 않은 까닭": ("외국환은행이 지급 내용을 국세청장에게 통보하는 것은 한 건에 미화 1만불을 넘는 지급 등으로 정해져 있습니다(외국환거래규정 제4-8조제1항제4호). "
                           "이 행은 한 건의 미화 금액을 모르거나 1만불 이하라 붙이지 않았습니다. 1만불 이하라도 증빙서류를 내지 않고 보낸 지급은 같은 받는 사람에게 연간 1만불을 넘으면 통보 대상입니다(같은 항 제1호).")},
    "해외 지급(1만불 초과)": {
        "등급": "높음", "어긋나는 경우": "해외로 보낸 대가에서 세금을 떼야 하는데 떼지 않았거나 지급 내역 신고를 빠뜨린 경우",
        "맞춰 보는 자료": "외국환은행이 국세청장에게 통보하는 지급 내용 ↔ 지급자의 지급명세서·원천징수 신고",
        "근거": ("외국환거래규정 제4-8조제1항제4호(한 건에 미화 1만불을 넘는 금액을 외국환은행을 통해 지급하는 경우 매월 통보), 외국환거래법 제21조제1항, 외국환거래법 시행령 제36조제2항, "
               "소득세법 제164조의2제1항, 법인세법 제120조의2제1항(비거주자·외국법인 국내원천소득 지급명세서 제출)"),
        "주의": "외국환은행을 통하지 않은 지급은 이 조항에 없습니다. 통보된다는 사실이 세금을 떼야 한다는 뜻은 아닙니다 — 떼는지는 행의 판정을 봅니다."},
}

# 대표용 — 질문의 '답에 따라 달라지는 것'을 쉬운 말로. 세율·숫자는 원문(sponsorship의 문구)과 같아야 한다(시험이 숫자를 대조).
PLAIN_CHANGES = {
    sponsorship.Q_RECURRING[0]: {
        "% 원천징수": "계속하는 일이면 줄 때마다 지급액의 {rate}%를 세금으로 떼고, 한 번뿐이면 경비를 뺀 금액의 20%를 뗍니다. 떼는 세금과 신고 서류가 달라집니다.",
        "원천징수 대상이 아니고": "계속하는 일이면 세금을 떼지 않고 세금계산서를 받습니다. 한 번뿐이면 경비를 뺀 금액의 20%를 세금으로 뗍니다."},
    sponsorship.Q_FACILITY[0]: {
        "면세사업자 등록": "갖추었으면 세금을 떼지 않지만, 상대방의 사업자등록 종류가 맞는지부터 확인해야 합니다. 아니면 지급액의 {rate}%를 세금으로 뗍니다.",
        "세금계산서를 받아야": "갖추었으면 세금을 떼지 않고 세금계산서를 받아야 합니다. 아니면 지급액의 {rate}%를 세금으로 뗍니다."},
    sponsorship.Q_EXEMPT_REGISTRATION[0]: "광고 일이 부가가치세가 붙는 일이면 세금계산서를 받아야 합니다. 다른 증빙을 받았다면 다시 받아야 합니다.",
    sponsorship.Q_PLACE[0]: "한국에서 했으면 지급액의 20%를 세금으로 떼는 대상이고(그 나라와 맺은 조약에 따라 달라짐), 외국에서 했으면 한국 세법으로는 떼는 대상이 아닙니다.",
    sponsorship.Q_LICENSE[0]: "들어 있으면 그 부분은 따로 따져야 해서, 대가를 일한 몫과 이용허락 몫으로 나눠야 합니다.",
    seeding.Q_AGREED[0]: "약속했으면 광고 일의 대가라 세금계산서를 발행하고, 약속이 없으면 세금계산서는 발행하지 않아도 됩니다. 어느 쪽이든 견본품이 아니면 제품 값만큼 부가가치세를 신고합니다.",
    seeding.Q_SAMPLE[0]: "사업자에게 대가 없이 준 견본품이면 부가가치세를 내지 않습니다. 정품과 같은 물건이면 제품 값만큼 부가가치세를 신고합니다.",
    seeding.Q_RECIPIENT[0]: "사업자이고 준 것이 견본품이면 부가가치세를 내지 않습니다. 사업자가 아니면 제품 값만큼 부가가치세를 신고합니다.",
    seeding.Q_PRICE[0]: "부가가치세를 계산하는 금액이 됩니다. 원가가 아니라 파는 가격으로 봅니다.",
    sponsorship.Q_OBLIGATION[0]: "약속했으면 일의 대가로 보고 처리합니다. 약속이 없었으면 이번 검토에서는 판단하지 않습니다.",
}
# 대표용에 쓰지 않는 말 — 조문 번호와 세무 용어
JARGON = ("원천징수", "지급명세서", "과세최저한", "필요경비", "손금", "국내원천", "인적용역", "분리과세", "과세표준", "면세", "영세율", "대리납부", "귀속")
_CITE = re.compile(r"제\s*\d+\s*조|시행령|시행규칙|법률 제|부칙|\[\^")
_AMOUNT = re.compile(r"\d{1,3}(?:,\d{3})+원|\d+원")
_PCT = re.compile(r"(\d+(?:\.\d+)?)\s*%")


def _exposure_keys(row, entry):
    """행 → 어긋날 수 있는 경우의 목록. 판정하지 않은 행은 등급이 없다."""
    if entry["상태"] == "판정하지 않음":
        return []
    who = entry["받는 사람"]
    if entry["형태"] == "제품":
        return (["제품 세금계산서"] if who == "국내과세사업자" and row.get("게시_의무") is not False else []) + ["제품 사실"]          # 약정을 모르면 두 결과에 걸리는 것을 모두
    if who == "국내과세사업자":
        return ["세금계산서"]
    if who in ("해외개인", "해외법인"):
        return ["해외 지급(1만불 초과)" if (row.get("미화_금액") or 0) > USD_REPORTED else "해외 지급", "해외 사실"]
    recurring, facility = True if who == "국내면세사업자" else row.get("계속_반복"), row.get("물적시설_고용")
    if recurring is False:
        # 과세최저한으로 뗄 세액이 없는 행 — 지급명세서 제출 예외를 대조하지 않았으므로 신고 누락 쪽 등급은 붙이지 않는다
        return ["반복 지급"] if "원천징수할 세액 없음" in entry.get("결론", "") else ["기타소득 신고", "반복 지급"]
    if recurring and facility:
        return ["세금계산서", "국내 사실"]
    if recurring:
        return ["사업소득 신고", "국내 사실"]
    # 계속·반복을 모르는 행 — 두 결과 어느 쪽이든 걸리는 것만(시설·고용이 있으면 한쪽 결과는 세금계산서)
    return (["세금계산서"] if facility else ["사업소득 신고"]) + ["기타소득 신고", "반복 지급", "국내 사실"]


def exposure(row, entry):
    """{등급(가장 높은 것 또는 None), 항목: [...]} — 금액은 넣지 않는다."""
    items = [{"구분": k, **{f: v for f, v in EXPOSURE[k].items() if v is not None}} for k in _exposure_keys(row, entry)]
    graded = [i["등급"] for i in items if i.get("등급")]
    top = min(graded, key=GRADES.index) if graded else None
    return {"등급": top, "등급 없는 항목": [i["구분"] for i in items if not i.get("등급")], "항목": items}


def grade_label(x):
    """대표용에 적는 등급 — 등급을 붙이지 못한 항목이 있으면 숨기지 않고 함께 적는다."""
    if not x or not x.get("항목"):
        return "등급 없음"
    if not x.get("등급"):
        return "등급 없음"
    return x["등급"] + (" · 일부는 등급 없음" if x.get("등급 없는 항목") else "")


def _amounts(entry):
    """행의 금액 — 지급액, 판정 확인용 세액, 받지 않았을 때 가산세. 도구가 낸 값만 옮긴다."""
    out = []
    if entry.get("금액"):
        out.append({"항목": "제품 시가" if entry.get("형태") == "제품" else "지급액", "금액": entry["금액"]})

    def tax(e, label):
        t = e.get("원천징수세액(소득세)")
        if isinstance(t, dict) and t.get("금액"):
            out.append({"항목": label, "금액": t["금액"], "산식": t.get("산식", "")})
        for p in e.get("판정") or []:
            v = p.get("부가가치세(판정 확인용)")
            if v and e is entry:
                out.append({"항목": "낼 부가가치세(판정 확인용)", "금액": v["금액"], "산식": v.get("산식", "")})
            g = p.get("가산세(받지 않았을 때)")
            if g:
                out.append({"항목": "세금계산서를 받지 않았을 때 가산세", "금액": g["금액"], "산식": g.get("산식", "")})
    tax(entry, "떼어 둘 소득세(판정 확인용)")
    for alt in entry.get("가능한 결과") or []:
        if isinstance(alt, dict):
            tax(alt, f"떼어 둘 소득세 — {alt.get('전제', '')}일 때(판정 확인용)")
    vats = [(alt.get("전제", ""), next((p["부가가치세(판정 확인용)"] for p in alt.get("판정") or [] if p.get("부가가치세(판정 확인용)")), None))
            for alt in entry.get("가능한 결과") or [] if isinstance(alt, dict)]
    given = [(when, v) for when, v in vats if v]
    if given and len(given) == len(vats) and len({v["금액"] for _, v in given}) == 1:          # 어느 결과든 같은 금액이면 한 번만
        out.append({"항목": "낼 부가가치세(판정 확인용)", "금액": given[0][1]["금액"], "산식": given[0][1].get("산식", "")})
    else:          # 결과에 따라 다르면(견본품이면 없음) 어느 경우의 금액인지 적는다
        out += [{"항목": f"낼 부가가치세 — {when}일 때(판정 확인용)", "금액": v["금액"], "산식": v.get("산식", "")} for when, v in given]
    return out


def _plain_action(row, entry, rate):
    """대표용 할 일 한 줄 — 행의 판정 종류로 고른 정해진 문장. 조문·세무 용어 없이."""
    who, state, conclusion = entry["받는 사람"], entry["상태"], entry.get("결론", "")
    if entry["형태"] == "제품":
        rest = " 받는 사람에게서 세금을 떼는지는 이번에 판단하지 않았습니다." if "판정하지 않은 부분" in entry else ""
        if "재화의 공급이 아님" in conclusion:
            return "사업자에게 대가 없이 준 견본품이라 부가가치세를 내지 않습니다. 견본품으로 보냈다는 기록을 남깁니다." + rest
        if "가능한 결과" in entry and any("재화의 공급이 아님" in x["결론"] for x in entry["가능한 결과"]):
            return "게시를 약속했으면 제품 값만큼 세금계산서를 발행하고 부가가치세를 신고합니다. 약속 없이 준 견본품이면 부가가치세를 내지 않습니다." + rest
        if "가능한 결과" in entry:
            return "제품 값만큼 부가가치세를 신고하는 것이 기본이고, 세금계산서를 발행하는지는 아래 질문의 답에 따라 정해집니다." + rest
        if row.get("게시_의무"):
            both = " 상대방에게서도 광고 일에 대한 세금계산서를 받습니다." if who == "국내과세사업자" else ""
            return "광고 일의 대가로 준 제품이라, 제품 값만큼 세금계산서를 발행하고 부가가치세를 신고합니다." + both + rest
        return "무상으로 준 제품도 제품 값만큼 부가가치세를 신고합니다. 세금계산서는 발행하지 않아도 됩니다." + rest
    if who == "국내과세사업자":
        return "세금은 떼지 않습니다. 상대방에게서 세금계산서를 받아 보관합니다."
    if who in ("해외개인", "해외법인"):
        return "해외로 보내는 대가입니다. 세금을 떼는지와 얼마를 떼는지는 일한 곳과 그 나라와 맺은 조약에 따라 달라지므로, 세무사용 메모의 이 행 결론대로 처리합니다."
    if who == "국내면세사업자" and row.get("물적시설_고용"):
        return "세금은 떼지 않습니다. 상대방의 사업자등록 종류와 받은 증빙이 맞는지 확인합니다."
    if "확인 필요" in conclusion:
        return "아래 질문에 답을 주시면 처리 방법이 정해집니다."
    if row.get("계속_반복") is False:
        if "원천징수할 세액 없음" in conclusion:
            return "한 번뿐인 일의 대가이고 금액이 작아 뗄 세금이 없습니다. 지급 내역을 신고해야 하는지는 세무사가 확인합니다."
        return "한 번뿐인 일의 대가로 보아, 줄 때 세금을 떼고 지급 내역을 세무서에 신고합니다."
    if row.get("물적시설_고용"):
        return "세금은 떼지 않습니다. 상대방에게서 세금계산서를 받아 보관합니다."
    tail = " 사업장·직원이 없다는 전제입니다." if state == "확인 필요" and row.get("물적시설_고용") is None else ""
    return f"줄 때 지급액의 {rate}%를 세금으로 떼고, 지급 내역을 세무서에 신고합니다. 지방소득세는 따로입니다.{tail}"


def _plain_change(question, original, rate):
    p = PLAIN_CHANGES.get(question)
    if isinstance(p, dict):
        p = p[next(k for k in p if k in original)]
    return p.format(rate=rate) if p else original


def _undecided_reason(entry):
    u = entry.get("해석 미확보") or entry.get("판정하지 않는 사유")
    if entry.get("오류"):
        return "입력이 모자라 판단하지 못했습니다(세무사용 메모에 무엇이 빠졌는지 적음)."
    kind = (u or {}).get("구분", "")
    return {
        "제품": "외국에 있는 사람에게 광고 일의 대가로 보낸 제품은 직접 답한 공식 해석을 찾지 못했습니다.",
        "판매연동수수료": "판매 실적에 따라 주는 수수료는 어떤 소득인지 직접 답한 공식 해석을 찾지 못했습니다.",
        "해외 무상 발송": "해외로 무상으로 보낸 제품은 사실관계에 따라 처리가 갈리고, 같은 경우를 직접 다룬 공식 해석을 찾지 못했습니다.",
        "약정 없이 준 현금": "게시 약속 없이 준 현금은 이번 검토 범위 밖입니다.",
    }.get(kind, "이번 검토에서는 판단하지 않았습니다.")


def two_versions(payment_date, rows, payer_vat_exempt_business=None, head=None):
    """sponsorship.guide를 돌려 세무사용·대표용 두 벌과 대조 결과를 만든다. {error} 또는 {세무사용, 대표용, 대조}."""
    r = sponsorship.guide(payment_date, rows, payer_vat_exempt_business)
    if "error" in r:
        return r
    if "행" not in r:
        return {"error": "payment_review에는 payment_date와 rows가 필요함", "rows 키": sponsorship.ROW_KEYS}
    import datetime
    rate = sponsorship.business_rate(datetime.date.fromisoformat(r["지급일"]))
    head = dict(head or {})
    facts, decisions, money, exposures, undecided = [], [], [], [], []
    todo, not_judged, asked = [], [], {}
    for n, (row, e) in enumerate(zip(rows, r["행"]), 1):
        label = e["행"]
        given = {k: row[k] for k in sponsorship.ROW_KEYS if k in row and k not in ("이름", "금액")}
        facts.append({"번호": n, "행": label, "입력한 사실": given, "전제": list(e.get("전제") or [])})
        d = {"번호": n, "행": label, "상태": e["상태"], "결론": e.get("결론", "")}
        for k in ("판정", "가능한 결과", "구성요소", "쓴 도구", "관련 해석", "해석 주의", "판정하지 않은 부분", "오류", "연혁 재확인", "기존 도구의 연혁 재확인"):
            if e.get(k):
                d[k] = e[k]
        decisions.append(d)
        amounts = _amounts(e)
        money.append({"번호": n, "행": label, "금액": amounts, "넘길 값": e.get("넘길 값")})
        x = exposure(row, e)
        if x["항목"]:
            exposures.append({"번호": n, "행": label, **x})
        u = e.get("해석 미확보") or e.get("판정하지 않는 사유")
        if e["상태"] == "판정하지 않음":
            undecided.append({"번호": n, "행": label, **({"내용": u} if u else {}), **({"오류": e["오류"]} if e.get("오류") else {}),
                              "확인할 사실": e.get("확인할 사실") or []})
            not_judged.append({"세무사용 행": n, "대상": label, "까닭": _undecided_reason(e)})
        else:
            if e.get("판정하지 않은 부분"):
                undecided.append({"번호": n, "행": label, "내용": e["판정하지 않은 부분"], "확인할 사실": []})
            todo.append({"세무사용 행": n, "대상": label, "할 일": _plain_action(row, e, rate),
                         "금액": [{"항목": a["항목"], "금액": a["금액"]} for a in amounts],
                         "드러날 가능성": grade_label(x)})
            for q in e.get("확인할 사실") or []:          # 판단한 행의 질문만(행 번호로) — 판단하지 않은 행의 질문은 세무사용에만 둔다
                key = (q["질문"], _plain_change(q["질문"], q["답에 따라 바뀌는 것"], rate))
                asked.setdefault(key, []).append((n, label))
    ask = [{"질문": q, "답에 따라 달라지는 것": plain, "대상": [label for _, label in on], "세무사용 행": [n for n, _ in on]}
           for (q, plain), on in asked.items()]
    c = r["요약"]
    total = sum(c.values())
    line = (f"협찬 지급·제공 {total}건 가운데 처리 방법이 정해진 것은 {c['판정함']}건, 답을 주셔야 정해지거나 일부만 판단한 것은 {c['확인 필요']}건, "
            f"이번에 판단하지 않은 것은 {c['판정하지 않음']}건입니다.")
    adviser = {
        "틀": "세무사용(근거 상세)", "머리": head, "지급일": r["지급일"], "요약": c,
        "1. 사실관계와 전제": facts,
        "2. 행별 판정과 근거": decisions,
        "3. 금액": {"행": money, "주의": "세액은 판정 확인용입니다 — 신고·납부할 세액과 가산세는 '넘길 값'의 계산 MCP 도구로 계산합니다."},
        "4. 드러날 가능성": {"기준": GRADE_DEF, "행": exposures, "주의": GRADE_NOTE},
        "5. 판정하지 않은 것": undecided,
        "6. 질문 목록": r["질문 목록"],
        "7. 시행본·한계": {"확인 시행본": r["확인 시행본"], **({"연혁 재확인": r["연혁 재확인"]} if r.get("연혁 재확인") else {}), "한계": r["한계"],
                       "인용 확인": "조문·해석 번호는 verify_citations로 확인"},
    }
    owner = {
        "틀": "대표용(한 장)", "머리": head, "지급일": r["지급일"],
        "한 줄 결론": line,
        "지금 할 일": todo,
        "답해 주실 질문": ask,
        "판단하지 않은 것": not_judged,
        "안내": ("'드러날 가능성'은 세금 크기가 아니라, 세무서에 내는 자료끼리 맞춰 보면 어긋남이 보이는지를 뜻합니다(높음·중간·낮음). "
               "'일부는 등급 없음'은 근거를 확인하지 못해 등급을 매기지 않은 부분이 있다는 뜻입니다. 뗄 소득세와 낼 부가가치세는 판정 확인용 금액이고, 근거 조문과 계산은 세무사용 메모의 같은 번호 행에 있습니다."),
    }
    return {"세무사용": adviser, "대표용": owner, "대조": cross_check(adviser, owner)}


def _walk(v):
    if isinstance(v, str):
        yield v
    elif isinstance(v, dict):
        for x in v.values():
            yield from _walk(x)
    elif isinstance(v, (list, tuple)):
        for x in v:
            yield from _walk(x)


def cross_check(adviser, owner):
    """두 벌이 어긋나지 않는지 기계로 본다 — 행 수·상태, 금액, 등급, 세율, 대표용의 조문·용어. {일치: bool, 어긋남: [...]}."""
    bad = []
    rows = {d["번호"]: d for d in adviser["2. 행별 판정과 근거"]}
    money = {m["번호"]: m for m in adviser["3. 금액"]["행"]}
    grade = {x["번호"]: x for x in adviser["4. 드러날 가능성"]["행"]}
    todo = {t["세무사용 행"]: t for t in owner["지금 할 일"]}
    skipped = {t["세무사용 행"] for t in owner["판단하지 않은 것"]}
    if set(todo) & skipped or set(todo) | skipped != set(rows):
        bad.append("대표용의 행 번호가 세무사용의 행과 1:1로 맞지 않음")
    for n, d in rows.items():
        if (d["상태"] == "판정하지 않음") != (n in skipped):
            bad.append(f"{n}행: 판정하지 않은 행인지가 두 벌에서 다름")
    c = adviser["요약"]
    want = (sum(c.values()), c["판정함"], c["확인 필요"], c["판정하지 않음"])
    got = tuple(int(x) for x in re.findall(r"(\d+)건", owner["한 줄 결론"]))
    if got != want:
        bad.append(f"한 줄 결론의 건수 {got}가 요약 {want}와 다름")
    for n, t in todo.items():
        have = {(a["항목"], a["금액"]) for a in money.get(n, {}).get("금액", [])}
        for a in t["금액"]:
            if (a["항목"], a["금액"]) not in have:
                bad.append(f"{n}행: 대표용 금액 {a['항목']} {a['금액']}이 세무사용에 없음")
        if grade_label(grade.get(n)) != t["드러날 가능성"]:
            bad.append(f"{n}행: 등급이 두 벌에서 다름")
        source = " ".join(_walk(rows.get(n, {})))
        for pct in _PCT.findall(t["할 일"]):
            if not re.search(rf"(?<![\d.]){re.escape(pct)}\s*%|100분의 {re.escape(pct)}(?!\d)", source):
                bad.append(f"{n}행: 대표용의 {pct}%가 세무사용 판정에 없음")
        for amt in _AMOUNT.findall(t["할 일"]):
            bad.append(f"{n}행: 대표용 할 일 문장에 금액 {amt} — 금액은 금액 칸에만 둠")
    for x in adviser["4. 드러날 가능성"]["행"]:
        for i in x["항목"]:
            if i.get("등급") and not (re.search(r"제\d+조", i.get("근거") or "") and i.get("맞춰 보는 자료")):
                bad.append(f"{x['번호']}행: 근거 조문이나 맞춰 보는 자료 없이 등급이 붙음")
    originals = {q["질문"]: q["답에 따라 바뀌는 것"] for q in adviser["6. 질문 목록"]}
    for q in owner["답해 주실 질문"]:
        src = " ".join(v for k, v in ((x["질문"], x["답에 따라 바뀌는 것"]) for x in adviser["6. 질문 목록"]) if k == q["질문"])
        if q["질문"] not in originals:
            bad.append(f"대표용 질문이 세무사용 질문 목록에 없음: {q['질문'][:20]}")
        if not set(q.get("세무사용 행") or [0]) <= set(todo):
            bad.append(f"질문 '{q['질문'][:20]}…': 판단하지 않은 행의 질문이 대표용에 있음")
        for pct in _PCT.findall(q["답에 따라 달라지는 것"]):
            if not re.search(rf"(?<![\d.]){re.escape(pct)}\s*%", src):
                bad.append(f"질문 '{q['질문'][:20]}…': 대표용의 {pct}%가 세무사용 문구에 없음")
    shown = [owner["한 줄 결론"]] + [t["할 일"] for t in owner["지금 할 일"]] + [q["답에 따라 달라지는 것"] for q in owner["답해 주실 질문"]] \
        + [t["까닭"] for t in owner["판단하지 않은 것"]] + [q["질문"] for q in owner["답해 주실 질문"]] \
        + [a["항목"] for t in owner["지금 할 일"] for a in t["금액"]] + [owner.get("안내", "")]
    for text in shown:
        if _CITE.search(text):
            bad.append(f"대표용에 조문 번호: {text[:30]}")
        hit = [w for w in JARGON if w in text]
        if hit:
            bad.append(f"대표용에 세무 용어 {hit}: {text[:30]}")
    return {"일치": not bad, "어긋남": bad}


# ── 글로 풀기(문서용 구획) ──
WEIGHTS = {          # 세무사용 표의 열 너비 비율
    ("행", "입력한 사실", "전제"): [14, 40, 46],
    ("행", "상태", "결론", "쓴 도구"): [14, 12, 44, 30],
    ("행", "금액", "계산에 넘길 값"): [14, 56, 30],
    ("행", "등급", "어긋나는 경우", "맞춰 보는 자료", "근거"): [11, 9, 25, 25, 30],
    ("질문", "답에 따라 바뀌는 것", "행"): [38, 48, 14],
}
def _cells(*xs):
    return {"cells": [str(x) for x in xs], "role": ""}


def _money_text(items):
    return " / ".join(f"{a['항목']} {a['금액']}" for a in items) or "—"


def _won_int(text):
    return int(re.sub(r"[^0-9]", "", text) or 0)


OWNER_MONEY = {"떼어 둘 소득세": "뗄 소득세", "세금계산서를 받지 않았을 때 가산세": "세금계산서를 안 받으면 가산세"}   # 대표용 표에서만 줄여 적는 말


def _owner_money(items):
    """대표용 금액 칸 — '(판정 확인용)'은 표 아래 안내에 한 번만 적고 칸마다 되풀이하지 않는다. 금액은 그대로."""
    out = []
    for a in items:
        name = a["항목"].replace("(판정 확인용)", "")
        for k, v in OWNER_MONEY.items(): name = name.replace(k, v)
        out.append(f"{name} {a['금액']}")
    return " / ".join(out) or "—"


def _row_names(ts, short):
    """대상 칸 — '1. 가, 3. 다'. short면 번호만('1·3행')."""
    nums = [t["세무사용 행"] for t in ts]
    return "·".join(map(str, nums)) + "행" if short else ", ".join(f"{t['세무사용 행']}. {t['대상']}" for t in ts)


# 한 장을 넘으면 차례로 줄이는 것 — 지우지 않고 세무사용의 어느 절에 있는지 적는다
MOVES = ("", "대상 이름과 행별 금액(번호와 합계만 남김 — 세무사용 1절·3절)", "질문마다 답에 따라 달라지는 것(세무사용 6절)")


def moved(o, level):
    """level에서 실제로 세무사용에 넘긴 것 — 질문이 없으면 질문 쪽은 넘긴 것이 아니다."""
    return [m for n, m in enumerate(MOVES[:level + 1]) if n == 1 or (n == 2 and o["답해 주실 질문"])]


def owner_sections(o, level=0):
    """대표용 구획. level은 세무사용으로 넘긴 정도(MOVES의 앞에서부터 level개) — 0이면 넘긴 것이 없다."""
    short, no_change = level >= 1, level >= 2
    out = [{"h": "한 줄 결론", "paras": ["**" + o["한 줄 결론"] + "**"]}]
    if o["지금 할 일"]:
        groups = {}          # 할 일과 등급이 같은 행은 한 줄로 묶는다(한 장에 들어가게) — 자료(o)는 행별 그대로
        for t in o["지금 할 일"]:
            groups.setdefault((t["할 일"], t["드러날 가능성"]), []).append(t)
        rows = []
        for (action, grade), ts in groups.items():
            paid, goods = ([_won_int(a["금액"]) for t in ts for a in t["금액"] if a["항목"] == k] for k in ("지급액", "제품 시가"))
            if len(ts) == 1 and not short:
                money = _owner_money(ts[0]["금액"])
            elif paid or goods:
                money = " / ".join(f"{k} 합계 {sum(x):,}원({len(x)}건)" for k, x in (("지급액", paid), ("제품 시가", goods)) if x) + ("" if short else " — 행별 금액은 세무사용 3절")
            else:
                money = "—"
            rows.append(_cells(_row_names(ts, short), action, money, grade))
        out.append({"h": "지금 할 일", "table": {"title": "", "note": o["안내"], "recommended": "",
                    "columns": ["대상(세무사용 행)", "할 일", "금액", "드러날 가능성"], "rows": rows, "weights": [16, 42, 28, 14]}})
    if o["답해 주실 질문"]:
        def who(q):
            return "·".join(map(str, q["세무사용 행"])) + "행" if short else ", ".join(q["대상"])
        if no_change:
            out.append({"h": "답해 주실 질문", "bullets": [f"{q['질문']} ({who(q)})" for q in o["답해 주실 질문"]]})
        else:
            out.append({"h": "답해 주실 질문", "table": {"title": "", "note": "", "recommended": "", "columns": ["질문", "답에 따라 달라지는 것", "대상"], "weights": [41, 47, 12],
                        "rows": [_cells(q["질문"], q["답에 따라 달라지는 것"], who(q)) for q in o["답해 주실 질문"]]}})
    if o["판단하지 않은 것"]:
        why = {}
        for t in o["판단하지 않은 것"]: why.setdefault(t["까닭"], []).append(t)
        out.append({"h": f"판단하지 않은 것({len(o['판단하지 않은 것'])}건)", "bullets": [f"{_row_names(ts, short)}: {text}" for text, ts in why.items()]})
    if level:
        out.append({"h": "세무사용 메모로 넘긴 것", "paras": ["한 장에 맞추려고 뺐습니다: " + ", ".join(moved(o, level)) + "."]})
    return out


def _fact_text(v):
    return ", ".join(f"{k}={'예' if x is True else '아니오' if x is False else x}" for k, x in v.items()) or "—"


def adviser_sections(a):
    def table(columns, rows, note=""):
        return {"title": "", "note": note, "recommended": "", "columns": columns, "rows": rows, "weights": WEIGHTS[tuple(columns)]}
    c = a["요약"]
    out = [{"h": "요약", "paras": [f"지급일 {a['지급일']} · 판정함 {c['판정함']}건, 확인 필요 {c['확인 필요']}건, 판정하지 않음 {c['판정하지 않음']}건"]},
           {"h": "1. 사실관계와 전제", "table": table(["행", "입력한 사실", "전제"],
            [_cells(f"{f['번호']}. {f['행']}", _fact_text(f["입력한 사실"]), " ".join(f["전제"]) or "—") for f in a["1. 사실관계와 전제"]])}]
    rows = []
    for d in a["2. 행별 판정과 근거"]:
        rows.append(_cells(f"{d['번호']}. {d['행']}", d["상태"], d["결론"] or d.get("오류", ""), ", ".join(d.get("쓴 도구") or []) or "—"))
    sec = {"h": "2. 행별 판정과 근거", "table": table(["행", "상태", "결론", "쓴 도구"], rows), "bullets": []}
    for d in a["2. 행별 판정과 근거"]:
        for p in d.get("판정") or []:
            if isinstance(p, dict) and p.get("항목"):
                sec["bullets"].append(f"{d['번호']}행 {p['항목']}: {p.get('판정', '')} — {p.get('근거', '')}")
        for alt in d.get("가능한 결과") or []:
            if isinstance(alt, dict) and alt.get("전제"):
                sec["bullets"].append(f"{d['번호']}행 {alt['전제']}일 때: {alt.get('결론', '')}")
                for p in alt.get("판정") or []:
                    if isinstance(p, dict) and p.get("항목"):
                        sec["bullets"].append(f"{d['번호']}행 {alt['전제']} · {p['항목']}: {p.get('판정', '')} — {p.get('근거', '')}")
    out.append(sec)
    out.append({"h": "3. 금액", "table": table(["행", "금액", "계산에 넘길 값"],
                [_cells(f"{m['번호']}. {m['행']}", _money_text(m["금액"]), (m["넘길 값"] or {}).get("도구", "—") if isinstance(m["넘길 값"], dict) else "—")
                 for m in a["3. 금액"]["행"]], a["3. 금액"]["주의"])})
    rows = []
    for x in a["4. 드러날 가능성"]["행"]:
        for i in x["항목"]:
            rows.append(_cells(f"{x['번호']}. {x['행']}", i.get("등급") or "등급 없음", i["어긋나는 경우"], i["맞춰 보는 자료"],
                               i["근거"] + (" — " + i["등급을 붙이지 않은 까닭"] if i.get("등급을 붙이지 않은 까닭") else "") + (" — " + i["주의"] if i.get("주의") else "")))
    if rows:
        out.append({"h": "4. 드러날 가능성(금액과 따로)", "paras": [" · ".join(f"{k}: {v}" for k, v in GRADE_DEF.items())],
                    "table": table(["행", "등급", "어긋나는 경우", "맞춰 보는 자료", "근거"], rows, a["4. 드러날 가능성"]["주의"])})
    if a["5. 판정하지 않은 것"]:
        bullets = []
        for u in a["5. 판정하지 않은 것"]:
            body = u.get("내용") or {}
            bullets.append(f"{u['번호']}행 {u['행']}: " + (body.get("사유") or u.get("오류") or "") + (f" (검색: {body['검색']})" if body.get("검색") else ""))
            bullets += [f"{u['번호']}행 확인할 사실 — {q['질문']} → {q['답에 따라 바뀌는 것']}" for q in u["확인할 사실"]]
        out.append({"h": "5. 판정하지 않은 것", "bullets": bullets})
    if a["6. 질문 목록"]:
        out.append({"h": "6. 질문 목록", "table": table(["질문", "답에 따라 바뀌는 것", "행"],
                    [_cells(q["질문"], q["답에 따라 바뀌는 것"], ", ".join(q["행"])) for q in a["6. 질문 목록"]])})
    last = a["7. 시행본·한계"]
    out.append({"h": "7. 시행본·한계", "paras": ["확인 시행본: " + last["확인 시행본"]] + (["연혁 재확인: " + str(last["연혁 재확인"])] if last.get("연혁 재확인") else []),
                "bullets": list(last["한계"]) + [last["인용 확인"]]})
    return out


def as_text(title, sections):
    """구획을 글로(마크다운) — 화면에 바로 보일 때."""
    lines = [f"# {title}"]
    for s in sections:
        lines += ["", f"## {s['h']}"]
        lines += list(s.get("paras") or [])
        tb = s.get("table")
        if tb:
            lines += ["", "| " + " | ".join(tb["columns"]) + " |", "|" + "---|" * len(tb["columns"])]
            lines += ["| " + " | ".join(c.replace("|", "/").replace("\n", " ") for c in r["cells"]) + " |" for r in tb["rows"]]
            if tb.get("note"):
                lines += ["", tb["note"]]
        lines += [f"- {b}" for b in s.get("bullets") or []]
    return "\n".join(lines)


# ── 만들기(build_tax_memo가 부른다) ──
TITLES = {"adviser": ("세무사용", "지급 검토 메모 — 세무사용(근거 상세)"), "owner": ("대표용", "지급 검토 메모 — 대표용(한 장)")}
NOTICE = "AI 도구(Korean Tax MCP)로 작성했습니다. 세무 자문이 아니며, 법령 원문과 전문가 확인이 필요합니다."
OWNER_PAGES = 1.07          # 어림 높이의 문턱 — 실제 높이는 어림의 0.83~0.93배(LibreOffice, 행 종류를 고루 섞은 40개 문서, 2026-12-25)라 이 아래면 한 장
REVIEW_KEYS = ("payment_date", "rows", "payer_vat_exempt_business")


def _write(doc, dst, kind):
    from . import memo_docx
    for n in range(1, 1001):
        candidate = dst if n == 1 else dst.with_stem(f"{dst.stem} ({n})")
        try:
            stream = candidate.open("xb")
        except FileExistsError:
            continue
        try:
            with stream:
                memo_docx.build(doc, stream, kind)
        except BaseException:
            candidate.unlink()
            raise
        return candidate
    raise ValueError("사용할 수 있는 출력 파일명이 없습니다")


def build(structure, payment_review, audience="", output_dir=".", filename=None, check_only=False, lang=""):
    """지급 검토 메모 두 벌을 만든다. {ok, errors, warnings, 대조, 세무사용, 대표용, 대표용 글, paths, path, next}.
    structure에서는 머리(head)만 쓴다 — 판정·금액·등급·질문은 모두 서버가 sponsorship.guide를 돌려 채운다."""
    import json
    from . import tax_memo as M
    structure = M._as_structure(structure)          # 객체가 아니면 ValueError — 서버가 오류 응답으로 바꾼다
    if payment_review is None:
        return {"error": "audience는 payment_review와 함께 씁니다 — payment_review={payment_date, rows, payer_vat_exempt_business?}(sponsorship_payment_guide와 같은 입력). "
                         "일반 세무 메모는 audience 없이 지금처럼 만듭니다."}
    if isinstance(payment_review, str):
        try: payment_review = json.loads(payment_review)
        except json.JSONDecodeError as e: return {"error": f"payment_review는 JSON 객체(또는 그 문자열)여야 함: {e}"}
    if not isinstance(payment_review, dict):
        return {"error": "payment_review는 객체여야 함 — {payment_date, rows, payer_vat_exempt_business?}"}
    unknown = [k for k in payment_review if k not in REVIEW_KEYS]
    if unknown:
        return {"error": f"payment_review 알 수 없는 키: {unknown} — {list(REVIEW_KEYS)}"}
    audience = audience or "both"
    if audience not in AUDIENCES:
        return {"error": f"audience는 {' | '.join(AUDIENCES)}"}
    s, _ = M.normalize(structure, "ko")
    errors = [f"head.{k}가 필요함" for k in ("prepared_by", "date", "re", "scope") if not s["head"][k]]
    warnings = []
    extra = sorted(k for k in structure if k not in ("head", "lang", "title", "notice") and structure[k])
    if extra:
        warnings.append(f"payment_review를 주면 structure는 head만 씁니다 — {extra}는 쓰지 않았습니다(판정·금액·등급은 서버가 도구 결과로 채움)")
    if "en" in (_s_lang(structure), str(lang or "").strip().lower()):
        warnings.append("이 틀은 국문으로만 만듭니다")
    out = {"path": "", "ok": False, "lang": "ko", "errors": errors, "warnings": warnings}
    if errors:
        out["next"] = "오류를 고쳐 다시 호출 — 파일을 만들지 않았음"
        return out
    head = {k: v for k, v in s["head"].items() if v}
    r = two_versions(payment_review.get("payment_date"), payment_review.get("rows"), payment_review.get("payer_vat_exempt_business"), head)
    if "error" in r:
        return r
    out.update(r)
    if not r["대조"]["일치"]:
        out["errors"] = ["두 벌이 어긋남: " + x for x in r["대조"]["어긋남"]]
        out["next"] = "두 벌이 어긋나 파일을 만들지 않았음 — 서버 쪽 문제이니 입력과 함께 알림"
        return out
    from . import memo_docx
    def doc(key, sections):
        return {"lang": "ko", "head": s["head"], "footnotes": [], "notice": M._s(structure.get("notice")) or NOTICE, "english": None,
                "title": TITLES[key][1], "sections": sections}
    for level in range(len(MOVES) if r["대표용"]["답해 주실 질문"] else 2):          # 한 장에 들어갈 때까지 덜 중요한 것부터 세무사용으로 넘긴다
        owner = doc("owner", owner_sections(r["대표용"], level))
        drawn = memo_docx.OnePage(owner).build()
        pages = round(sum(drawn.height.values()) / (memo_docx.PAGE_H - 2 * memo_docx.MARGIN_TB), 2)
        if pages <= OWNER_PAGES: break
    docs = {"adviser": doc("adviser", adviser_sections(r["세무사용"])), "owner": owner}
    out["대표용 글"] = as_text(TITLES["owner"][1], owner["sections"])
    out["대표용 분량"] = {"어림 쪽수": pages, "세무사용으로 넘긴 것": moved(r["대표용"], level)}
    if pages > OWNER_PAGES:
        out["warnings"].append(f"대표용이 한 장을 넘을 수 있습니다(어림 {pages}쪽) — 행을 나눠 따로 만듭니다")
    out["ok"] = not out["warnings"]
    if check_only:
        out["next"] = "check_only 없이 호출해 파일 생성"
        return out
    base = M._target(s, output_dir, filename)
    out["paths"] = {}
    for key in (("adviser", "owner") if audience == "both" else (audience,)):
        out["paths"][TITLES[key][0]] = str(_write(docs[key], base.with_stem(f"{base.stem}_{TITLES[key][0]}"),
                                                memo_docx.OnePage if key == "owner" else memo_docx.Sheet))
    out["path"] = next(iter(out["paths"].values()))
    out["next"] = ("paths의 .docx를 그대로 전달(직접 다시 만들지 않음). 두 벌은 같은 판정에서 나왔고 대표용의 번호는 세무사용 행 번호입니다. "
                   "신고·납부할 세액은 세무사용 3절 '넘길 값'의 계산 MCP 도구로 계산, 조문·해석 번호는 verify_citations로 확인")
    return out


def _s_lang(structure):
    return str(structure.get("lang") or "").strip().lower()
