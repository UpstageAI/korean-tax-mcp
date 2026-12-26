"""특수관계 거래 주석에서 금액·방향·단위를 확인하는 규칙."""

import re

from .. import related_share as _rel
from .signals import FACT_QUOTE_MIN, _norm, _num


# 특수관계 매출·매입 금액 — 도구가 주석 표에서 금액을 읽지 못한 후보는 그 주석 원문(related_note)을 사실 요청에 싣고, 모델(사용자 AI)이 금액을 인용문과 함께 넣는다.
# 도구는 인용문이 그 후보의 주석 원문에 글자 그대로 있는지, 금액 숫자가 인용문 안에 있는지, 단위 표기가 원문에 있는지만 대조한다. 금액 × 단위와 합은 코드가 내고,
# 비율(÷ 매출·매출원가)과 기준 판정은 선별(계산 MCP tp_comparable_screen)이 한다. 표를 읽는 낱말·열 규칙은 여기 두지 않는다.
REL_ITEMS = {"특수관계 매출 금액": ("related_party_revenue", "매출"), "특수관계 매입 금액": ("related_party_purchase", "매입")}
REL_UNITS = {"원": 1, "천원": 1_000, "만원": 10_000, "백만원": 1_000_000, "억원": 100_000_000, "십억원": 1_000_000_000}
REL_NOITEM = "항목 없음"
REL_NONE_STATED = "거래 없음 명시"      # 원문이 문장으로 거래가 없다고 적음 — 모델이 인용문과 함께 넣으면 0으로 계산(뜻은 낱말로 판정하지 않고 인용문 대조만)
REL_OTHER = "특수관계 그 밖의 거래"       # 매출·매입 줄이 아닌 손익 거래(외주비·지급수수료·로열티·임차료·이자 등) — 2026-12-26부터 방향(수익·비용·모름)별로 더해 합산에 넣음
REL_DIRS = {"수익": "related_party_other_income", "비용": "related_party_other_expense", "모름": "related_party_other"}   # 방향 → 선별 후보 행의 열
# 손익 거래가 아닌 이름(잔액·자금·자산 거래) — 이름에 손익 표시(이자·수익·비용·이익·손실·수수료·료)가 없으면 받지 않음
_REL_BS = re.compile(r"차입|대여|채권|채무|미수|미지급|선급|선수|보증금|취득|처분|매각|배당금\s*지급|배당|출자|증자|상환|보증|담보|자금|잔액|매도가능|투자")
_REL_PL = re.compile(r"이자|수익|비용|이익|손실|수수료|료|매출|매입|원가|용역|외주|판관비|판매비")
# 잔액 계정 낱말 — 이 낱말을 뺀 나머지에 손익 표시(이자·수익·비용·손실·수수료·손상·환입 등, 매출·매입은 빼고 봄)가 없으면 잔액(매출채권·매입채무·미지급비용·미수수익·선급비용·선수수익·외상매출금·
# 가지급금·예수금·리스부채·계약부채·충당부채·유형자산·건물 등)이라 받지 않음. 나머지에 손익 표시가 있으면(채권이자수익·매출채권처분손실·매출채권손상차손·미수금 연체이자·임차보증금 이자) 손익이라 받음.
# 긴 낱말부터 지워 '미지급비용'이 통째로 빠지게. 다만 미지급·미수·선급·선수가 '금' 없이 이름 어디에든 붙어 있으면(미지급 임차료·임차료(미지급)·미수이자·이자 미수·보험료 선급)
# 그 손익의 잔액이라 받지 않음(미수금 연체이자·선수금이자처럼 '금'이 붙은 것은 위 규칙으로).
_REL_BAL = re.compile(r"미지급비용|미수수익|선급비용|선수수익|미지급금|미수금|선급금|선수금|가지급금|가수금|예수금|선납세금|외상매출금|외상매입금|받을어음|지급어음|대손충당금|"
                      r"정기예금|정기적금|보통예금|예금|적금|예치금|금융상품|지분증권|채무증권|출자금|"
                      r"리스부채|사용권자산|재고자산|유형자산|무형자산|건설중인자산|미청구공사|초과청구공사|충당부채|충당금|부채|자산|"
                      r"토지|건물|기계장치|차량운반구|공기구비품|비품|사채|미지급|미수|선급|선수|채권|채무|잔액|보증금")
_REL_BAL_ANY = re.compile(r"(미지급|미수|선급|선수)(?!금)")
_REL_PL_BAL = re.compile(r"이자|수익|비용|이익|손실|수수료|료|원가|용역|외주|판관비|판매비|손상|환입|차손|차익|대손상각|상각비")
# 매출·매입 거래 — '특수관계 매출·매입 금액'으로 넣어야 함, 그 밖의 거래로 넣으면 두 번 더해짐. 괄호 안 말을 빼고 구분자(- / ~ : · ㆍ , | 및 띄어쓰기)로 나눈 마디 가운데
# 하나라도 매출·매입·판매·구입·구매·제공(+액·등·거래·합계·소계·총계·계)이면 매출·매입으로 봄(상품매출(국내)·매출액 합계·매출 소계·매출[국내]·매출/수출·매출·국내·매출 및 용역·상품 판매·재화의 판매·용역의 제공·원재료 구입).
# 매출원가·매출할인처럼 매출 뒤에 다른 말이 붙은 이름은 받음 — 특수관계 매입과 겹치는지는 근거 인용문으로 사람이 확인.
_REL_SP = re.compile(r".*((매출|매입|판매|구입|구매|제공)(액|등|거래|합계|소계|총계|계)*|(구입|구매)(비|대금|대)|영업수익(액|등|합계|계)*)")   # 영업수익 = 매출(영업외수익은 받음)     # 판매·구입·제공은 마디 끝일 때만(판매수수료·판매장려금은 받음)
_REL_SEP = re.compile(r"[-–—/~:：·ㆍ・‧∙,，|｜\s]+|및|의")


_REL_BAL_TAIL = re.compile(r".*(충당금|잔액|기말|기초)")      # 끝이 충당금·잔액·기말·기초면 잔액(매출채권 손실충당금·이자수익 잔액·수수료 기말잔액) — 대손충당금환입은 끝이 환입이라 받음
_REL_NOTE_MARK = re.compile(r"[①-⑳]|[¹²³⁴⁵⁶⁷⁸⁹⁰]+|\(?\*?\d+\)|\*\d*")     # 각주 표시(매출1)·매입①·매출¹·기타(*1))


def _rel_is_balance(label):
    n = _norm(label)
    if _REL_BAL_ANY.search(n) or _REL_BAL_TAIL.fullmatch(n):
        return True
    return bool(_REL_BAL.search(n)) and not _REL_PL_BAL.search(_REL_BAL.sub("", n))


# 물건값(상품대금·물품대금·원재료 대금·자재대금·제품대금·매출대금·판매대금) — 매입·매출이라 그 밖의 거래로 넣으면 두 번 더해짐. 띄어 써도 이름 전체로 봄
_REL_GOODS_PRICE = re.compile(r".*(상품|물품|원재료|원자재|자재|제품|재료|부품|매입|구입|구매|매출|판매)대금")
# 합계·소계 줄 — 어느 거래인지 몰라 더하지 않음. 이름을 합계 판정용으로 고른 뒤(_rel_total_key) 이름 전체가 합계 꼴일 때만 버림:
# [당기·전기·특수관계자·영업외·기타·수익·비용·거래·손익·전체·총·grand·sub]* + 합계말 + [액·금액·amount·s]?, 합계말끼리 '및'·and로 이어도 합계
# (합계·소계·합계액·당기 합계·전체 합계·합산액·총합·Grand Total·Sub-total·total amount·Totals·'합계:'·'합계 1'·합계 및 소계)
# 합계말 뒤나 앞에 거래 말이 붙으면(합병수수료·총액 기준 수수료·합계 수수료·이자 계) 받음
_REL_TOTAL_HEAD = r"(?:당기|전기|특수관계자|영업외|기타|수익|비용|거래|손익|전체|총|grand|sub)*"
_REL_TOTAL_WORD = r"(?:총합계|합계|소계|총계|계|합|총액|누계|합산|총합|전체|total|sum)(?:액|금액|amount|s)?"
_REL_TOTAL = re.compile(rf"{_REL_TOTAL_HEAD}{_REL_TOTAL_WORD}(?:(?:및|and)?{_REL_TOTAL_HEAD}{_REL_TOTAL_WORD})*")


def _rel_core(label):
    """괄호째 지우고(매출(주1)) 남은 각주 표시(매출1)·매입①·매출¹)를 지운 이름. 괄호만 있는 이름([매출])은 괄호 안 말."""
    raw = str(label or "")
    x = _REL_NOTE_MARK.sub(" ", re.sub(r"[(（\[［{【<〈「『][^)）\]］}】>〉」』]*[)）\]］}】>〉」』]", " ", raw))
    if not _norm(x):
        x = _REL_NOTE_MARK.sub(" ", re.sub(r"[(（\[［{【<〈「『)）\]］}】>〉」』]", " ", raw))
    return x


def _rel_is_sales_purchase(label):
    x = _rel_core(label)
    return bool(_REL_GOODS_PRICE.fullmatch(_norm(x))) or any(_REL_SP.fullmatch(_norm(seg)) for seg in _REL_SEP.split(x) if _norm(seg))


def _rel_total_key(label):
    """합계 판정용 이름: 괄호·각주를 지우고(_rel_core) 소문자로 바꾼 뒤 한글·영문 글자만 남김 — 끝 기호(합계: · 합계 -)·번호(합계 1)·공백·하이픈(Sub-total)이 사라짐."""
    return re.sub(r"[^가-힣a-z]", "", _rel_core(label).lower())


def _rel_is_total(label):
    return bool(_REL_TOTAL.fullmatch(_rel_total_key(label)))


# 합산에 넣었지만 영업 거래 조건과 거리가 있어 사람이 넣을지 정할 것 — 기부금(대가 없는 지출)·이자(자금 거래의 대가)
_REL_CHOICE = re.compile(r"기부|이자")
# 매출(영업수익)인지 그 밖의 수익인지 이름만으로 갈리지 않는 수익 — 회사 매출에 이미 들어 있으면 두 번 더해짐. 그 밖의 수익으로 받되 사람이 볼 선택
_REL_AMBIG = re.compile(r"수출|용역수익|공사수익|서비스수익|임대수익|임대료수익|수수료수익|로열티수익|기술료수익|용역수입|용역료수입|로열티수입|기술료수입|임대료수입|수입수수료|수입임대료|수입로열티|수입용역|수입금액|^수입금?$")
REL_AMBIG_NOTE = ("이름만으로는 회사 매출(영업수익)에 이미 들어 있는지 알 수 없는 수익이라 그 밖의 수익으로 더했음(도구의 선택) — 손익계산서 매출이나 특수관계 매출 금액에 이미 들어 있으면 두 번 더해짐. "
                  "겹친다고 보면 그 사실을 빼고 다시 불러 합산을 다시 냄(뺀 만큼 비중이 내려감)")
REL_CHOICE_NOTE = ("기부금·이자는 손익이라 합산에 넣었음(도구의 선택) — 기부금은 대가 없는 지출, 이자는 자금 거래의 대가라 영업 거래 조건과 거리가 있음. "
                   "빼야 한다고 보면 그 사실을 빼고 다시 불러 합산을 다시 냄(뺀 만큼 비중이 내려감)")
REL_KEY, REL_ASK_KEY = "선별에 넘길 특수관계 값", "특수관계 사실 요청"
# 주석 표에 그 갈래(매출·매입·그 밖의 손익) 줄·칸이 없음('항목 없음') — 0으로 보고 표시(2026-12-26 결정). 특수관계자 거래는 공시 대상이라 표에 없으면 없다고 추론.
REL_ZERO_KEY = "related_zero_basis"
REL_ZERO_NOTE = ("0으로 봄(주석 표에 그 거래 없음 — 기업회계기준서 제1024호 '특수관계자 공시'상 특수관계자 거래는 공시 대상이라 없다고 추론, 사람 확인 가능. "
                 "근거 문단은 원문 미확인)")
# 그 밖의 손익이 '항목 없음'인데 주석에 경과 이자·수익 잔액(미수수익·미수이자·미지급이자·미지급비용)이 금액과 함께 있으면 그 손익이 있다는 뜻 — 0으로 보지 않음
_REL_ACCRUAL = re.compile(r"미수수익|미수이자|미지급이자|미지급비용")
_REL_NUM = re.compile(r"\d[\d,]*(?:\.\d+)?")              # 소수점까지 한 숫자로 — 소수 부분만 따로 맞추지 못하게
_REL_UNIT_WORD = r"(?:[십백천만억조]+(?:\s*원)?|원)"        # 띄어 쓴 '백만 원', '원' 없이 '12억'도 숫자에 붙은 단위
REL_PARTIAL = "일부 버림"


def _rel_unit(u):
    u = re.sub(r"\s", "", u)
    return u if u.endswith("원") else u + "원"
_REL_UNIT_DECL = re.compile(r"단위\s*[:：]?\s*([십백천만억조]*\s*원)")


_NORM_DROP = re.compile(r"[\s\"'“”‘’·.,()\[\]*]")           # _norm이 지우는 글자


def _rel_locate(quote, text):
    """인용문이 주석 원문에 걸리는 첫 자리 — (원문 시작, 끝) 또는 None. 대조는 _norm 뒤 글자로 하되 자리는 원문 글자 위치로 돌려준다(숫자·부호·단위는 원문에서 읽기 위해)."""
    keep = [i for i, ch in enumerate(text) if not _NORM_DROP.match(ch)]
    nq = _norm(quote)
    k = "".join(text[i] for i in keep).find(nq) if nq else -1
    return (keep[k], keep[k + len(nq) - 1] + 1) if k >= 0 else None


def _rel_lines(text, span):
    """그 자리가 걸친 원문 줄 — (줄 시작, 줄 끝, 줄 번호 집합)."""
    ls = text.rfind("\n", 0, span[0]) + 1
    le = text.find("\n", span[1] - 1)
    le = len(text) if le < 0 else le
    first = text.count("\n", 0, ls)
    return ls, le, set(range(first, first + text.count("\n", ls, le) + 1))


def _rel_table_above(text, span, limit=60):
    """인용문이 든 줄 위로 그 표의 머리까지(가장 가까운 '단위' 표기 줄까지, 많아야 60줄) — 칸 제목(외주비·지급수수료 같은 거래 이름)이 제목 줄에만 있는 표에서
    이름을 대조하려고. 표 안의 '[지배회사]' 같은 묶음 줄은 건너뛴다."""
    ls = _rel_lines(text, span)[0]
    lines = text[:ls].split("\n")[:-1] if ls else []
    above = []
    for ln in reversed(lines[-limit:]):
        above.append(ln)
        if "단위" in ln:
            break
    return "\n".join(reversed(above))


_REL_ITEM_NO = re.compile(r"^\s*(?:\(\s*\d{1,2}\s*\)|\d{1,2}\s*[.)](?!\d)|[①-⑳]|[가-하]\s*[.)])\s*")
# 열 이름이 '수익(비용)' 꼴(임대수익(임차)·이자수익(비용)) — 괄호 금액은 괄호 안 말 쪽 방향. 바깥 말과 괄호 안 말이 서로 다른 방향일 때만
_REL_DIR_INC = re.compile(r"수익|이익|수입|임대(?!차)|환입")
_REL_DIR_EXP = re.compile(r"비용|손실|임차|지급|원가")


def _rel_paren_dir(label):
    """이름이 '바깥 말(괄호 안 말)'이고 두 말의 방향이 서로 다르면 괄호 안 말의 방향('수익'|'비용'), 아니면 None."""
    m = re.fullmatch(r"\s*([^()（）]+?)\s*[(（]\s*([^()（）]+?)\s*[)）]\s*", str(label or ""))
    if not m:
        return None
    d = lambda w: "수익" if _REL_DIR_INC.search(w) and not _REL_DIR_EXP.search(w) else "비용" if _REL_DIR_EXP.search(w) and not _REL_DIR_INC.search(w) else None
    out, inn = d(m.group(1)), d(m.group(2))
    return inn if out and inn and out != inn else None


def _rel_paren_col(text, span, label, val):
    """괄호 금액이 정말 그 열 이름의 칸에 있는지 — 위쪽 표 머리 줄에서 열 이름의 칸 번호와, 인용 줄에서 '(금액)' 칸 번호가 같아야 함. 맞으면 '', 아니면 버릴 까닭."""
    ls, le, _ = _rel_lines(text, span)
    cells = lambda ln: [_norm(x) for x in ln.split("|")]
    head = next((ln for ln in reversed(_rel_table_above(text, span).split("\n")) if "|" in ln and _norm(label) in cells(ln)), None)
    digits = re.sub(r"[^\d]", "", val)
    at = [i for i, x in enumerate(text[ls:le].split("|")) if re.fullmatch(r"\s*\(\s*[\d,]+\s*\)\s*", x) and re.sub(r"[^\d]", "", x) == digits]
    if head is None or cells(head).index(_norm(label)) not in at:
        return f"괄호 금액이 표 머리의 '{label[:30]}' 칸에 있는지 확인하지 못함(칸 번호가 다르거나 머리 줄이 없음) — 사람 확인"
    return ""


def _rel_amount(val, unit, text, span, uquote, paren_ok=False):
    """금액 사실 한 줄 대조 — 반환 (금액(원), 버린 까닭). 숫자·부호·단위는 모델이 준 인용문이 아니라 주석 원문의 그 자리에서 읽는다:
    값은 인용문이 걸친 원문 숫자 하나와 통째로 같아야 하고(숫자 중간부터 인용하거나 소수점·괄호를 빼고 인용해도 원문 숫자로 견줌), 괄호·△·−가 붙은 음수와
    여러 단위로 적힌 금액(1억 2,000만원)은 받지 않는다. 원문에서 숫자 바로 뒤에 단위가 붙어 있으면 그 단위만 인정하고, 없으면 단위 인용문의 '단위: ○원' 표기와 통째로 같아야 한다."""
    from decimal import Decimal
    digits = val.replace(",", "").replace(" ", "")
    if not re.fullmatch(r"\d+(?:\.\d+)?", digits):
        return None, f"값은 인용문에 적힌 금액 숫자(쉼표 허용) 또는 '{REL_NOITEM}'·'{REL_NONE_STATED}'"
    ls, le, _ = _rel_lines(text, span)
    hits = [m for m in _REL_NUM.finditer(text, ls, le) if m.start() < span[1] and m.end() > span[0] and m.group(0).replace(",", "") == digits]
    if not hits:
        return None, "금액 숫자가 인용문이 걸친 원문 숫자와 통째로 같지 않음(숫자의 일부만 맞는 것은 받지 않음)"
    paren = paren_ok and all(re.search(r"\(\s*$", text[ls:m.start()]) and re.match(r"\s*\)", text[m.end():le]) for m in hits)   # 괄호로만 감싼 금액 — 열 이름이 정한 반대 방향
    if not paren and any(re.search(r"[(△▲\-−–—]\s*$", text[ls:m.start()]) or re.match(r"\s*\(\s*[\-−–]\s*\)", text[m.end():le]) for m in hits):
        return None, "괄호·△·−로 적힌 음수 금액 — 사람 확인"
    if any(re.search(r"\d\s*[십백천만억조]+\s*$", text[ls:m.start()]) or re.match(r"\s*[십백천만억조]+\s*\d", text[m.end():le]) for m in hits):
        return None, "여러 단위로 나눠 적힌 금액(예: 1억 2,000만원) — 사람 확인"
    if any(re.match(r"\s*[%％]", text[m.end():le]) for m in hits):
        return None, "퍼센트로 적힌 숫자 — 금액이 아님"
    if unit not in REL_UNITS:
        return None, "단위는 " + "|".join(REL_UNITS) + " 가운데 하나"
    d = _REL_UNIT_DECL.search(uquote)
    decl = bool(d and _rel_unit(d.group(1)) == unit and _norm(uquote) in _norm(text))
    for m in hits:
        u = re.match(r"\s*(" + _REL_UNIT_WORD + r")", text[m.end():le])
        if (u and _rel_unit(u.group(1)) != unit) or (not u and not decl):
            return None, ("단위 대조 실패 — 원문에서 숫자 바로 뒤에 단위가 붙어 있으면 그 단위여야 하고, 없으면 단위 인용문이 주석 원문의 '단위: ○원' 표기 그대로이며 "
                          "그 단위가 넣은 단위와 통째로 같아야 함")
    amt = Decimal(digits) * REL_UNITS[unit]
    if amt != amt.to_integral_value():
        return None, "금액 × 단위가 원 단위 정수가 아님"
    return int(amt), ("괄호" if paren else "")


def _rel_note(c):
    n = c.get("related_note")
    if isinstance(n, str):
        n = {"text": n}
    return n if isinstance(n, dict) and str(n.get("text") or "").strip() else None


def _related_facts(facts, cand_by):
    """모델이 읽은 특수관계 금액 대조 — 반환 ({후보: {항목: {'금액': 원|None, '상태': '금액'|'항목 없음', '근거': [...]}}}, 버린 사실 목록). 저장하지 않고 이번에 넣은 것만 쓴다."""
    rows = facts.get("사실") if isinstance(facts, dict) else facts
    got, dropped, partial = {}, [], set()                       # partial: 넣은 사실 가운데 버려진 것이 있는 (후보, 항목) — 남은 줄만 더해 합계처럼 내지 않음
    for r in rows if isinstance(rows, list) else []:
        if not isinstance(r, dict) or r.get("항목") not in (*REL_ITEMS, REL_OTHER):
            continue
        name, item = str(r.get("후보")), r["항목"]
        val, unit = str(r.get("값") or "").strip(), str(r.get("단위") or "").strip().replace(" ", "")
        quote, uquote = str(r.get("인용문") or "").strip(), str(r.get("단위 인용문") or "").strip()

        def drop(why):
            dropped.append({"후보": name[:60], "항목": item, "값": val[:40], "인용문": quote[:160], "버린 까닭": why})
            if not any(w in why for w in ("이미 읽은", "손익 거래가 아니어서", "두 번 더해짐")):     # 잔액·자금 거래, 매출·매입을 잘못 넣은 줄은 애초에 그 밖의 거래가 아님 — 남은 합계는 그대로 씀
                partial.add((name, item))

        note = _rel_note(cand_by[name]) if name in cand_by else None
        if name not in cand_by:
            drop("입력에 없는 후보")
        elif not note:
            drop("이 후보는 특수관계 주석 원문(related_note)을 받지 않음 — 대조할 원문이 없음")
        elif item in REL_ITEMS and isinstance(note.get("need"), list) and note["need"] and REL_ITEMS[item][1] not in note["need"]:
            drop("도구가 이미 읽은 항목 — 모델 값으로 바꾸지 않음")
        elif len(_norm(quote)) < FACT_QUOTE_MIN:
            drop(f"인용문이 없거나 너무 짧음(글자 {FACT_QUOTE_MIN}개 미만) — 대조할 수 없음")
        elif (span := _rel_locate(quote, str(note["text"]))) is None:
            drop("인용문이 그 후보의 특수관계 주석 원문에 글자 그대로 없음")
        elif val in (REL_NOITEM, REL_NONE_STATED):
            text = str(note["text"])
            ls, le, _ = _rel_lines(text, span)
            line = _REL_ITEM_NO.sub("", text[ls:le], count=1)         # 줄 앞 항목 번호('(2)'·'2.'·'②'·'가.')는 금액이 아님
            if val == REL_NOITEM and item in REL_ITEMS and re.search(REL_ITEMS[item][1], text[ls:le]):   # 인용한 표 줄에 그 갈래 칸(매출·매입)이 있으면 '항목 없음'이 아님
                drop(f"'항목 없음'인데 인용한 표 줄에 '{REL_ITEMS[item][1]}' 칸이 있음 — 그 칸의 금액을 넣거나 사람 확인")
                continue
            if val == REL_NONE_STATED and ("|" in line or re.search(r"\d|[십백천만억조]\s*원|[일이삼사오육칠팔구십백천]\s*[억만]", line + _REL_ITEM_NO.sub("", quote, count=1))):   # 인용한 부분이 아니라 그 인용문이 든 원문 줄 전체
                drop("'거래 없음 명시'는 인용문이 든 원문 줄 전체에 숫자(아라비아 숫자, 억·만·천원이나 일억 같은 금액 표기)가 하나도 없을 때만 받음 — 표의 줄이나 숫자가 섞인 줄은 사람 판단")
                continue
            e = {"값": val, "인용문": quote[:300]}
            if e not in got.setdefault(name, {}).setdefault(item, []):
                got[name][item].append(e)
        else:
            text = str(note["text"])
            label = str(r.get("이름") or "").strip()
            pdir = _rel_paren_dir(label) if item == REL_OTHER else None
            amt, why = _rel_amount(val, unit, text, span, uquote, paren_ok=bool(pdir))
            if why == "괄호":
                why = ("" if str(r.get("방향") or "").strip() == pdir else f"열 이름 '{label[:30]}'에서 괄호 금액은 {pdir} 쪽인데 방향이 다름 — 사람 확인")
                why = why or _rel_paren_col(text, span, label, val)
            if why:
                drop(why)
            elif item == REL_OTHER and (len(_norm(label)) < 2 or _norm(label) not in _norm(quote + "\n" + _rel_table_above(text, span))):
                drop("그 밖의 거래는 '이름'(인용문이나 그 표의 위쪽 줄(제목 줄)에 적힌 거래 이름 그대로)이 있어야 함")
            elif item == REL_OTHER and _rel_is_total(label):
                drop("그 밖의 거래 이름이 합계·소계 줄 — 어느 거래인지 몰라 더하지 않음(거래 이름별 줄로 넣음, 사람 확인)")
            elif item == REL_OTHER and _rel_is_balance(label):
                drop("잔액·자금·자산 거래(채권·채무·미수·미지급·선급·선수·보증금 같은 잔액)는 손익 거래가 아니어서 합산에 넣지 않음")
            elif item == REL_OTHER and _rel_is_sales_purchase(label):
                drop("매출·매입은 '특수관계 매출 금액'·'특수관계 매입 금액'으로 넣음 — 그 밖의 거래로 넣으면 두 번 더해짐")
            elif item == REL_OTHER and _REL_BS.search(label) and not _REL_PL.search(_REL_BS.sub("", label)):
                drop("잔액·자금·자산 거래(차입·대여·채권·채무·보증금·자산 취득·처분·배당 지급·출자 등)는 손익 거래가 아니어서 합산에 넣지 않음")
            elif item == REL_OTHER and str(r.get("방향") or "모름").strip() not in REL_DIRS:
                drop("그 밖의 거래의 '방향'은 " + "|".join(REL_DIRS) + " 가운데 하나(원문에 수익인지 비용인지 없으면 '모름')")
            else:
                e = {**({"이름": label[:40], "방향": str(r.get("방향") or "모름").strip()} if item == REL_OTHER else {}), "값": val, "단위": unit, "금액(원)": amt, "인용문": quote[:300], **({"단위 인용문": uquote[:80]} if uquote else {}),
                     "_줄": _rel_lines(text, span)[2]}
                got.setdefault(name, {}).setdefault(item, []).append(e)
    for name, items in got.items():                              # 같은 원문 줄에서 온 금액: 같은 금액이면 한 번만, 금액이 엇갈리면 그 줄에서 온 것을 모두 버림
        for item, lst in items.items():
            amts = [e for e in lst if "_줄" in e]
            same = lambda x, y: x["_줄"] & y["_줄"] and x.get("이름") == y.get("이름")
            bad = [e for e in amts if any(o is not e and same(e, o) and o["금액(원)"] != e["금액(원)"] for o in amts)]
            kept = []
            for e in amts:
                if any(e is x for x in bad):
                    dropped.append({"후보": name[:60], "항목": item, "값": e["값"], "인용문": e["인용문"][:160], "버린 까닭": "같은 원문 줄에서 서로 다른 금액이 같은 항목으로 들어옴 — 어느 쪽도 쓰지 않음(사람 확인)"})
                    partial.add((name, item))
                elif not any(same(e, o) for o in kept):
                    kept.append(e)
            items[item] = [e for e in lst if "_줄" not in e] + [{k: v for k, v in e.items() if k != "_줄"} for e in kept]
    out = {}
    for name, items in got.items():
        for item, lst in items.items():
            if not lst:
                continue
            kinds = {e["값"] if e["값"] in (REL_NOITEM, REL_NONE_STATED) else "금액" for e in lst}
            if len(kinds) > 1:                                # 같은 항목에 금액·'항목 없음'·'거래 없음 명시'가 섞임 — 어느 쪽도 쓰지 않음
                for e in lst:
                    dropped.append({"후보": name[:60], "항목": item, "값": e["값"], "인용문": e["인용문"][:160], "버린 까닭": "같은 항목에 서로 다른 종류의 값(금액·항목 없음·거래 없음 명시)이 함께 들어옴 — 어느 쪽도 쓰지 않음"})
                continue
            kind = kinds.pop()
            if (name, item) in partial:                       # 일부가 버려짐 — 금액도 0도 내지 않고 다시 묻는다
                out.setdefault(name, {})[item] = {"금액": None, "상태": REL_PARTIAL, "근거": lst}
                continue
            amt = (lambda d: sum(e["금액(원)"] for e in lst if e.get("방향", "모름") == d)) if item == REL_OTHER else None
            out.setdefault(name, {})[item] = ({"금액": None, "상태": REL_NOITEM, "근거": lst} if kind == REL_NOITEM else {"금액": 0, "상태": REL_NONE_STATED, "근거": lst} if kind == REL_NONE_STATED
                                              else {"금액": {d: amt(d) for d in REL_DIRS if any(e.get("방향") == d for e in lst)}, "상태": "금액", "근거": lst} if item == REL_OTHER
                                              else {"금액": sum(e["금액(원)"] for e in lst), "상태": "금액", "근거": lst})
    return out, dropped


def _rel_amounts(c):
    """계산 MCP 프로필의 related_amounts(도구가 읽은 매출액·특수관계 매출·매입 금액, 원) — 없으면 {}."""
    a = c.get("related_amounts")
    return {k: v for k, v in a.items() if isinstance(v, (int, float)) and not isinstance(v, bool)} if isinstance(a, dict) else {}


def _rel_total(c, rf):
    """특수관계 수익·비용 합산 ÷ 매출(2026-12-26 결정) — 반환 {합산, 매출 쪽, 비용 쪽, 방향 모름, 빠진 갈래, 금액(원)} 또는 None(아무것도 모름).
    금액은 모델이 읽어 대조를 통과한 값이 앞서고, 없으면 계산 MCP가 읽은 금액(related_amounts). 매출액을 모르면 매출 쪽 비율(related_sales, ÷ 매출)만 아는 것으로 본다
    (매입 비율은 ÷ 매출원가라 매출로 나눈 합산에 더하지 않음). 비중은 선별(S9c)과 같은 정의 — 결과를 미리 보여 줄 뿐 판정은 선별이 함."""
    rf, tool = rf or {}, _rel_amounts(c)
    rev = tool.get("매출액")
    amt, miss = {}, []
    for item, (col, word) in REL_ITEMS.items():
        e = rf.get(item)
        tv = tool.get("특수관계 " + word)
        v = (e["금액"] if e and e["상태"] in ("금액", REL_NONE_STATED) else (0 if not tv else None) if e and e["상태"] == REL_NOITEM
             else (tv if not e or e["상태"] != REL_PARTIAL else None))   # '항목 없음'은 약한 근거 — 도구가 읽은 금액이 있으면 0으로 덮지 않음(충돌, 모름)
        amt[word] = v
        if v is None:
            miss.append("특수관계 " + word)
    o = rf.get(REL_OTHER)
    zero_o = bool(o) and o["상태"] == REL_NOITEM and not _rel_accrual(c)
    other = (o["금액"] if o["상태"] == "금액" else {d: 0 for d in ("수익", "비용")}) if o and (o["상태"] in ("금액", REL_NONE_STATED) or zero_o) else None
    if other is None:
        miss.append("그 밖의 수익·비용")
    if not rev or rev <= 0:                                   # 매출액을 모르면 금액을 비율로 못 바꿈 — 매출 쪽 비율(÷ 매출)만
        rs = _num(c.get("related_sales"))
        if rs is None:
            return None
        return {"합산": rs, "매출 쪽": rs, "비용 쪽": None, "방향 모름": None, "매출액": None,
                "빠진 갈래": ["특수관계 매입", "그 밖의 수익·비용"], "안내": "매출액(related_amounts)을 몰라 매출 쪽 비율만 봄 — 매입 비율은 ÷ 매출원가라 더하지 않음"}
    o_ = other or {}
    # 특수관계 매출(매입)을 모르면 그 밖의 수익(비용)이 0일 때 '매출 쪽 0.0%'처럼 보이지 않게 모름(None)으로 둠 — 0보다 크면 아는 것만 더한 값
    sales = None if amt["매출"] is None and not o_.get("수익") else (amt["매출"] or 0) + (o_.get("수익") or 0)
    cost = None if amt["매입"] is None and not o_.get("비용") else (amt["매입"] or 0) + (o_.get("비용") or 0)
    unk = o_.get("모름")
    known = [x for x in (sales, cost, unk) if x is not None]
    return {"합산": sum(known) / rev if known else None, "매출 쪽": None if sales is None else sales / rev, "비용 쪽": None if cost is None else cost / rev,
            "방향 모름": None if unk is None else unk / rev, "빠진 갈래": miss, "매출액": rev,
            "금액(원)": {"특수관계 매출": amt["매출"], "특수관계 매입": amt["매입"], **({f"그 밖의 {d}": v for d, v in o_.items()} if other is not None else {})}}


def _rel_accrual(c):
    """주석 원문에 금액과 함께 적힌 경과 이자·수익 잔액 줄(미수수익 63,423 같은) — 있으면 그 밖의 손익이 있다는 뜻이라 '항목 없음'을 0으로 보지 않음."""
    note = _rel_note(c) or {}
    return next((ln.strip()[:120] for ln in str(note.get("text") or "").split("\n") if _REL_ACCRUAL.search(ln) and re.search(r"\d[\d,]{2,}", _REL_ACCRUAL.split(ln, 1)[1])), "")


def _related_out(c, rf):
    """후보 한 곳의 '선별에 넘길 특수관계 값' — 대조를 통과한 금액(원)과 원문이 거래 없음을 명시한 0은 선별 후보 행의 그 열에. '항목 없음'(주석 표에 그 갈래가 없음)은
    0으로 보고 related_zero_basis에 까닭을 적음(2026-12-26) — 다만 그 밖의 손익은 주석에 경과 이자·수익 잔액이 있으면 0으로 보지 않고 data_gaps에.
    매출·매입 줄이 아닌 손익 거래(외주비·지급수수료 등)는 방향(수익·비용·모름)별로 더해 related_party_other_income·_expense·related_party_other 열에 — 선별이 합산(S9c)에 넣는다."""
    if not rf:
        return None
    out, gaps, ev, zero = {}, {}, [], {}
    for item, e in rf.items():
        if item == REL_OTHER:
            word = "그 밖의 수익·비용"
            if e["상태"] == REL_PARTIAL:
                gaps["related_party_other"] = f"모델이 읽은 특수관계 {word} 사실 가운데 대조에서 버려진 것이 있어 합계를 내지 않음 — 사람 확인(버린 까닭은 '버린 특수관계 사실')"
                ev.append({"항목": item, "상태": "넣은 사실 일부가 버려짐 — 합계를 내지 않음", "대조를 통과한 것": e["근거"]})
            elif e["상태"] == REL_NOITEM and (acc := _rel_accrual(c)):
                gaps["related_party_other"] = f"모델이 읽음 — 특수관계 주석 표에 {word} {REL_NOITEM}인데 주석에 경과 이자·수익 잔액({acc[:60]})이 있어 그 손익이 있음 — 0으로 보지 않음, 금액은 회사 확인"
                ev.append({"항목": item, "상태": REL_NOITEM + " — 0으로 보지 않음(경과 이자·수익 잔액 있음)", "잔액 줄": acc, "근거": e["근거"]})
            elif e["상태"] == REL_NOITEM:
                out.update({"related_party_other_income": 0, "related_party_other_expense": 0})
                zero["related_party_other"] = REL_ZERO_NOTE
                ev.append({"항목": item, "금액(원)": 0, "상태": REL_ZERO_NOTE, "근거": e["근거"]})
            elif e["상태"] == REL_NONE_STATED:
                out.update({"related_party_other_income": 0, "related_party_other_expense": 0})
                ev.append({"항목": item, "금액(원)": 0, "상태": "원문이 거래 없음을 명시 — 0으로 계산", "근거": e["근거"]})
            else:
                for d, v in e["금액"].items():
                    out[REL_DIRS[d]] = v
                groups = []
                for kind, hit, note in (("기부금·이자", lambda x: _REL_CHOICE.search(x.get("이름") or ""), REL_CHOICE_NOTE),
                                        ("매출과 겹칠 수 있는 수익", lambda x: x.get("방향") in ("수익", "모름") and not _REL_CHOICE.search(x.get("이름") or "")
                                         and _REL_AMBIG.search(_norm(_rel_core(x.get("이름") or ""))), REL_AMBIG_NOTE)):
                    pick = [x for x in e["근거"] if hit(x)]
                    if pick:
                        groups.append({"종류": kind, "거래": [{"이름": x["이름"], "방향": x["방향"], "금액(원)": x["금액(원)"]} for x in pick],
                                       "금액(원)": sum(x["금액(원)"] for x in pick), "안내": note})
                ev.append({"항목": item, "방향별 금액(원)": e["금액"], "근거": e["근거"], **({"사람이 볼 선택": groups} if groups else {})})
            continue
        col, word = REL_ITEMS[item]
        if e["상태"] == REL_PARTIAL:
            gaps[col] = f"모델이 읽은 특수관계 {word} 사실 가운데 대조에서 버려진 것이 있어 합계를 내지 않음 — 사람 확인(버린 까닭은 '버린 특수관계 사실')"
            ev.append({"항목": item, "상태": "넣은 사실 일부가 버려짐 — 합계를 내지 않음", "대조를 통과한 것": e["근거"]})
        elif e["상태"] == REL_NOITEM and (tv := _rel_amounts(c).get("특수관계 " + word)):
            gaps[col] = f"모델은 특수관계 주석 표에 {word} {REL_NOITEM}으로 읽었는데 도구는 {word} {tv:,}원을 읽음 — 어느 쪽도 쓰지 않음, 사람 확인"
            ev.append({"항목": item, "상태": f"{REL_NOITEM} — 도구가 읽은 금액과 엇갈려 0으로 보지 않음", "도구 금액(원)": tv, "근거": e["근거"]})
        elif e["상태"] == REL_NOITEM:
            out[col] = 0
            zero[col] = REL_ZERO_NOTE
            ev.append({"항목": item, "금액(원)": 0, "상태": REL_ZERO_NOTE, "근거": e["근거"]})
        else:
            out[col] = e["금액"]
            ev.append({"항목": item, "금액(원)": e["금액"], **({"상태": "원문이 거래 없음을 명시 — 0으로 계산"} if e["상태"] == REL_NONE_STATED else {}), "근거": e["근거"]})
    t = _rel_total(c, rf)
    view = {}
    if t and t.get("매출액"):
        view = {"특수관계 거래 비중(미리 보기)": {**{k: (None if t[k] is None else round(t[k], 4)) for k in ("매출 쪽", "비용 쪽", "방향 모름", "합산")},
                                         "매출액(원)": t["매출액"], "빠진 갈래": t["빠진 갈래"], "기준": _rel.TOTAL,
                                         "안내": "÷ 매출. 매출 쪽 = 특수관계 매출 + 그 밖의 수익, 비용 쪽 = 특수관계 매입 + 그 밖의 비용(외주비·수수료·로열티 등). 판정은 선별(S9c)이 함 — 빠진 갈래가 있으면 아는 것만 더한 값",
                                         **({"사람이 볼 선택(원)": {g["종류"]: g["금액(원)"] for x in ev for g in x.get("사람이 볼 선택", [])}} if any("사람이 볼 선택" in x for x in ev) else {})}}
    if zero and view:
        view["특수관계 거래 비중(미리 보기)"]["0으로 본 갈래"] = sorted(zero)
    return {**out, **({"data_gaps": gaps} if gaps else {}), **({REL_ZERO_KEY: zero} if zero else {}), **({"근거": ev} if ev else {}), **view,
            "안내": "금액은 모델이 읽은 값 × 단위를 도구가 더한 것(인용문·금액 숫자·단위 표기를 주석 원문과 대조). 선별 후보 행 가운데 그 주석의 사업연도(최근 사업연도) 행의 같은 이름 열에만 넣으면 "
                  "합산 비율(÷ 매출)과 기준 판정은 선별(S9c)이 함. related_zero_basis(0으로 본 갈래와 까닭)도 같은 행에 넣으면 선별 결과에 표시됨. 여러 줄을 넣었으면 합계와 거래 상대별 금액이 겹치지 않았는지 근거의 인용문으로 사람이 확인. "
                  "그 밖의 거래는 방향(수익·비용·모름)별로 더함 — 방향을 모르는 거래는 합산에만 들어감"}


REL_OTHER_WORD = "그 밖의 수익·비용"


def _related_ask(candidates, relf):
    """특수관계 금액을 도구가 못 읽은 후보의 주석 원문 — 아직 사실을 받지 않은 항목만. 그 밖의 수익·비용(외주비·수수료 등)은 도구가 읽지 않으므로 늘 묻는다(2026-12-26)."""
    per = {}
    for c in candidates:
        note = _rel_note(c)
        if not note:
            continue
        need = [w for w in note["need"] if w in ("매출", "매입", REL_OTHER_WORD)] if isinstance(note.get("need"), list) and note["need"] else ["매출", "매입", REL_OTHER_WORD]
        got = relf.get(c["name"]) or {}
        want = [it for it, (_col, w) in REL_ITEMS.items() if w in need and (got.get(it) or {}).get("상태") in (None, REL_PARTIAL)]
        if (got.get(REL_OTHER) or {}).get("상태") in (None, REL_PARTIAL):
            want.append(REL_OTHER)
        if want:
            per[c["name"]] = {"뽑을 항목": want, "주석 원문": str(note["text"]), "잘림": bool(note.get("truncated")),
                              **({"안내": f"원문 전체 {note['chars']}자 가운데 앞부분만 실음 — 잘린 뒤에 표가 있으면 공시 원문에서 확인"} if note.get("truncated") and note.get("chars") else {})}
    if not per:
        return None
    return {"후보별": per,
            "형식": {"사실": [{"후보": "후보 name 그대로", "항목": "|".join((*REL_ITEMS, REL_OTHER)), "값": f"인용문에 적힌 금액 숫자 그대로(쉼표 허용) 또는 '{REL_NOITEM}' 또는 '{REL_NONE_STATED}'", "단위": "|".join(REL_UNITS),
                             "인용문": "그 금액이 적힌 표의 줄(주석 원문에서 글자 그대로)", "단위 인용문": "단위가 적힌 곳(예: '(단위: 천원)') — 금액일 때",
                             "이름": f"'{REL_OTHER}'일 때만 — 인용문에 적힌 거래 이름 그대로(예: 외주비)", "방향": f"'{REL_OTHER}'일 때만 — " + "|".join(REL_DIRS) + "(표의 칸·제목이 수익(받은 것)인지 비용(낸 것)인지 적혀 있지 않으면 '모름')"}]},
            "안내": ("주석 원문의 표는 줄마다 칸을 ' | '로 이은 글. 당기(이번 사업연도)의 특수관계자에 대한 매출 합계·매입 합계를 읽어 facts로 넣어 다시 부른다. 합계 줄이 있으면 그 한 줄만, 없으면 거래 상대별로 한 줄씩 넣으면 도구가 더한다(합계와 낱줄을 함께 넣지 않음). "
                   f"표에 매출(또는 매입) 줄·칸이 아예 없으면 값에 '{REL_NOITEM}'과 그 표의 제목 줄을 인용문으로 넣는다(인용한 줄에 그 칸 이름이 있으면 받지 않음, 도구가 읽은 금액이 있으면 0으로 덮지 않음) — 도구는 0으로 보고 '0으로 봄'(특수관계자 거래는 공시 대상이라 표에 없으면 없다고 추론)으로 표시한다. 원문이 문장으로 특수관계자와의 거래가 없다고 적었으면 값에 '{REL_NONE_STATED}'와 그 문장을 인용문으로 넣는다(그 문장이 적힌 원문 줄 전체에 숫자나 억·만·천원 같은 금액 표기가 하나도 없을 때만 받음 — 줄 앞 항목 번호 '(2)'·'2.'는 괜찮고, 날짜·금액이 섞여 있으면 받지 않고 사람 판단으로 남김) — 도구는 0으로 계산하고 근거에 그 인용문을 남긴다(표에 줄이 없을 뿐인 경우와 구분). "
                   f"매출·매입이 아닌 손익 거래(외주비·지급수수료·판매수수료·로열티·경영지원비·임차료·이자수익·이자비용·기타수익·기타비용 등)는 모두 항목 '{REL_OTHER}'로 이름·금액·방향을 한 줄씩 넣는다 — 도구가 방향(수익·비용·모름)별로 더하고 선별이 매출·매입과 함께 합산(÷ 매출)한다. "
                   f"그런 거래가 표에 하나도 없으면 '{REL_OTHER}'에 값 '{REL_NOITEM}'과 표의 제목 줄을 넣는다(0으로 보고 표시 — 주석에 미수수익·미지급이자 같은 경과 이자·수익 잔액이 있으면 0으로 보지 않음). 열 이름이 '임대수익(임차)'처럼 바깥 말과 괄호 안 말의 방향이 다르면 괄호로 적힌 금액은 괄호 안 말 쪽 방향으로 넣는다. 전기 금액·채권·채무 잔액·자금 대여·차입·자산 취득·처분·배당 지급·출자 같은 잔액·자금·자산 거래는 넣지 않는다(손익 거래가 아님). "
                   "도구는 인용문과 금액 숫자·단위 표기가 주석 원문에 글자 그대로 있는지만 대조하고, 그 줄이 매출·매입·그 밖의 거래가 맞는지와 단위 표기가 그 표의 것인지는 근거의 인용문으로 사람이 확인한다. 추정해서 채우지 않는다")}
