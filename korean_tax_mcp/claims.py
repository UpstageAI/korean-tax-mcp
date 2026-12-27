"""주장 대조(verify_statement) — 진술과 조문 원문을 글자 수준에서 대조.

순수 함수, 네트워크·LLM 없음. 돌려주는 조문 문구는 전부 시행본 원문의 부분 문자열(지어내지 않음).
Claude 작성 2026-10-13 (Solar 초안을 구조 단순화해 재작성: 주제 가중 선택, 신호별 위치, 부모 단위 승격).

흐름: 진술 문장 분리 → 조의 각 단위(조·항·호·목)에 문맥원문(호·목이면 머리글+호) → idf 가중 3-gram 겹침으로
문장마다 근거 단위 선택(진술 주제부 2배 가중) → 숫자·양태·반대말·시점 신호 → 단서 → 판정.
"""
from __future__ import annotations

import math
import re

from .errors import input_error
from . import reading

Unit = tuple[str, str, str, str]          # (조, 항, 호, 원문) — law._full_units 형식

# ── 문장·n-gram ────────────────────────────────────────────────────────────────
_SENT_SPLIT = re.compile(r"(?<=다\.)\s+|(?<=다\.)(?=[^\s])")
_STRIP = re.compile(r"[\s,.;:!?\"'()\[\]{}<>\-_~@#$%^&*+=|\\/·ㆍ「」『』]")
_TOPIC = re.compile(r"^(.{4,}?)(?:은|는)\s")


def _sentences(text: str) -> list[str]:
    parts = [p.strip() for p in _SENT_SPLIT.split(re.sub(r"<[^>]*>", "", text)) if p and p.strip()]
    return parts or [text.strip()]


def _grams(text: str, n: int = 3) -> list[str]:
    s = _STRIP.sub("", text)
    return [s[i:i + n] for i in range(len(s) - n + 1)]


def _context(units: list[Unit], i: int) -> str:
    """호·목 단위의 문맥원문 = 그 항(항이 없으면 조) 머리글 + ' ' + 호 원문. 항·조 머리글은 자신."""
    jo, hang, ho, text = units[i]
    if not ho:
        return text
    head = _parent(units, i)
    return f"{units[head][3]} {text}" if head is not None and head != i else text


def _parent(units: list[Unit], i: int) -> int | None:
    """호·목 단위의 머리글 단위(같은 조·항의 호 없는 단위; 항이 없으면 조 머리글)."""
    jo, hang, ho, _ = units[i]
    if not ho:
        return None
    for j, (j_jo, j_hang, j_ho, _) in enumerate(units):
        if j_jo == jo and j_hang == hang and not j_ho:
            return j
    return None


def _location(u: Unit) -> str:
    jo, hang, ho, _ = u
    if ho.endswith("(괄호)"):
        return _paren_location(u)
    parts = [jo] + ([hang] if hang else []) + ([ho.rstrip(".") + "호"] if ho else [])
    return " ".join(parts)


def _paren_location(u: Unit) -> str:
    """괄호 단서 가상 단위의 위치: '제52조 ① 괄호 단서' / '제52조 괄호 단서'."""
    jo, hang, ho, _ = u
    base = jo + (" " + hang if hang else "")
    ho_num = ho[:-len("(괄호)")].rstrip(".")
    if ho_num:
        base += " " + ho_num + "호"
    return base + " 괄호 단서"


# ── 괄호 단서 단위 확장 ────────────────────────────────────────────────────────
_PROVISO_KW = re.compile(r"제외|포함|한정|해당하는 경우|경우만|경우는|경우에는|초과하지|차감한 금액|또는")
_DEF_PAREN_RE = re.compile(r"이하\s+.*?(?:이|라)\s*한다$|이하\s*같다$|\s*말한다$")


def _paren_provisos(text: str):
    """조건을 담은 괄호 구절의 위치와 내용을 반환한다."""
    for match in re.finditer(r"\(", text):
        pair = reading._find_parenthesized(text, match.start())
        if pair is None:
            continue
        start, end = pair
        content = text[start + 1:end - 1]
        if _PROVISO_KW.search(content):
            yield start, end, content


def expand_paren_units(units: list[Unit]) -> list[Unit]:
    """괄호 안 조건을 원문의 부분 문자열로 대조할 수 있게 한다."""
    out = []
    for unit in units:
        out.append(unit)
        jo, hang, ho, text = unit
        for _, _, content in _paren_provisos(text):
            if not _DEF_PAREN_RE.search(content):
                out.append((jo, hang, f"{ho}(괄호)", content))
    return out


# ── 숫자 ───────────────────────────────────────────────────────────────────────
_WON = {"천만원": 10_000_000, "백만원": 1_000_000, "만원": 10_000, "억원": 100_000_000, "원": 1}
_QUAL = r"(?:\s*(?:이상|이하|이내|미만|초과))?"
_NUM_RE = re.compile(r"(\d[\d,]*(?:\.\d+)?)\s*(개월|회|년|월|일|배|퍼센트|%)" + _QUAL)
_WON_RE = re.compile(r"(\d[\d,]*)\s*(천만원|백만원|만원|억원|원)" + _QUAL)
_FRAC_RE = re.compile(r"(100|1만|1천|10)분의\s*(\d+)")


def _numbers(text: str) -> list[tuple[float, str, str, str]]:
    """(정규화 값, 단위, 원문 문구, 표기형). 금액은 원으로, 100분의 N·N퍼센트·1만분의 N은 %로.
    표기형(frac/pct/won/…)이 같은 것끼리 먼저 짝지어 '100분의 20'을 '0.3퍼센트'와 비교하는 일을 막는다. 소수점 지원 (Claude 2026-10-15)."""
    out = []
    for m in _NUM_RE.finditer(text):
        unit = "%" if m.group(2) in ("퍼센트", "%") else m.group(2)
        out.append((float(m.group(1).replace(",", "")), unit, m.group(0).strip(), "pct" if unit == "%" else unit))
    for m in _WON_RE.finditer(text):
        out.append((float(m.group(1).replace(",", "")) * _WON[m.group(2)], "원", m.group(0).strip(), "won"))
    for m in _FRAC_RE.finditer(text):
        base = {"100": 100.0, "1만": 10000.0, "1천": 1000.0, "10": 10.0}[m.group(1)]
        out.append((float(m.group(2)) * 100.0 / base, "%", m.group(0), "frac"))
    return out


# ── 양태 ───────────────────────────────────────────────────────────────────────
_MODALITY = [  # (분류, 문장 끝 패턴) — 앞에서부터 먼저 맞는 것
    ("부정", re.compile(r"(하지\s*못한다|할\s*수\s*없다|아니\s*된다|하지\s*아니한다|되지\s*아니한다|지\s*아니한다|지\s*않는다|않는다|제외한다|없다)\s*$")),
    ("재량", re.compile(r"(할\s*수\s*있다|수\s*있다)\s*$")),
    ("의무", re.compile(r"(하여야\s*한다|해야\s*한다|여야\s*한다|하여야\s*하며)\s*$")),
]
_AUX_TAIL = re.compile(r"(지\s*(?:못한다|아니한다|않는다)|할\s*수\s*(?:있다|없다)|수\s*(?:있다|없다)|아니\s*된다|(?:하여야|해야|여야)\s*한다|한다|된다|이다|다)\s*$")


def _modality(sentence: str) -> tuple[str, str]:
    """(분류, 술어 문구). 문장 끝 기준."""
    s = re.sub(r"[\s.]+$", "", sentence)
    s = re.sub(r"<[^>]*>$", "", s).rstrip(" .")
    for label, pat in _MODALITY:
        m = pat.search(s)
        if m:
            start = max(0, m.start() - 6)
            return label, s[start:].strip()
    tail = s.split()[-1] if s.split() else s
    return "서술", tail


def _stem(sentence: str) -> str:
    """술어 어간: 보조 용언·어미를 떼고 남은 마지막 어절의 앞부분."""
    s = re.sub(r"[\s.]+$", "", sentence)
    s = _AUX_TAIL.sub("", s).rstrip()
    last = s.split()[-1] if s.split() else s
    return last


def _drop_n(stem: str) -> str:
    """어간 끝 글자의 ㄴ받침 제거(본→보, 한→하, 된→되) — '본다'와 '보지 않는다'를 같은 어간으로."""
    if not stem:
        return stem
    code = ord(stem[-1]) - 0xAC00
    if 0 <= code < 11172 and code % 28 == 4:
        return stem[:-1] + chr(0xAC00 + code - 4)
    return stem


def _same_stem(a: str, b: str) -> bool:
    sa, sb = _drop_n(_stem(a)), _drop_n(_stem(b))
    if not sa or not sb:
        return False
    if len(sa) == 1 or len(sb) == 1:
        return sa == sb
    return sa[:2] == sb[:2] or sa.startswith(sb) or sb.startswith(sa)


# ── 반대말·시점 ────────────────────────────────────────────────────────────────
_ANTONYMS = [("증액", "감액"), ("합산", "구분"), ("이상", "초과"), ("이하", "미만"), ("포함", "제외"), ("가산", "차감"),
             ("직접", "간접"), ("거주자", "비거주자"), ("내국법인", "외국법인"), ("과세", "비과세"), ("익금", "손금"),
             ("상속", "증여"), ("유보", "사외유출"), ("본다", "보지 아니한다"),
             ("준용한다", "준용하지 아니한다"), ("간주한다", "간주하지 아니한다")]
_TIME_RE = re.compile(r"((?:[가-힣]+\s)?[가-힣]*(?:하는|되는|끝나는|개시되는|취득하는|작성한|확정되는|성립하는|지급하는|발생한))\s*때")


def _has(text: str, word: str, other: str) -> bool:
    """word가 text에 있는지 — other(긴 쪽)에 포함된 형태는 제외 (비거주자 안의 거주자)."""
    if other.endswith(word) and len(other) > len(word):
        return word in text.replace(other, "")
    return word in text


def _best_sentence(stmt: str, context: str) -> str:
    cs = _sentences(context)
    sg = set(_grams(stmt))
    return max(cs, key=lambda c: len(sg & set(_grams(c))) / max(len(sg), 1))


_CLAUSE_SPLIT = re.compile(r"(?<=하되),\s*|(?<=되),\s*|(?<=며),\s*|(?<=고),\s*")


def _best_clause(stmt: str, sentence: str) -> str:
    """문장이 '…하되, …' '…하며, …'처럼 절 둘 이상이면 진술 3-gram과 가장 겹치는 절. 절이 하나면 문장 그대로.
    괄호 단서 '(A는 제외하되, B는 포함한다)'를 통째로 보면 A·B 반대말이 둘 다 들어 있어 신호가 사라지는 문제 (Claude 2026-11-10)."""
    parts = [c.strip() for c in _CLAUSE_SPLIT.split(sentence) if c and c.strip()]
    if len(parts) < 2:
        return sentence
    sg = set(_grams(stmt))
    return max(parts, key=lambda c: len(sg & set(_grams(c))) / max(len(sg), 1))


def _lead(text: str, phrase: str, width: int = 14) -> set[str]:
    """phrase 바로 앞 문구의 두 글자 묶음(숫자 대조 상대 고르기용)."""
    i = text.find(phrase)
    if i < 0:
        return set()
    t = re.sub(r"\d", "", _STRIP.sub("", text[max(0, i - width):i]))
    return {t[j:j + 2] for j in range(len(t) - 1)}


_CLAUSE_POLARITY = re.compile(
    r"(제공받|초과하|미달하|포함하|해당하)(지\s*(?:아니하는|않는)|는)\s+([가-힣]+)"
)


def _signals(stmt: str, context: str) -> list[dict]:
    out: list[dict] = []
    # 숫자: 문맥원문 전체
    law_nums = _numbers(context)
    for val, unit, phrase, fmt in _numbers(stmt):
        same = [n for n in law_nums if n[1] == unit and n[3] == fmt] or [n for n in law_nums if n[1] == unit]   # 같은 표기형 우선
        if same and not any(abs(n[0] - val) < 1e-9 for n in same):
            # 조문에 같은 단위 숫자가 여럿이면, 앞 문구(예: '한도액의')가 진술과 가장 닮은 숫자를 대조 상대로 (Claude 2026-10-28)
            sp_ = _lead(stmt, phrase)
            pick = max(same, key=lambda n: len(sp_ & _lead(context, n[2])))
            out.append({"종류": "숫자", "진술": phrase, "조문": pick[2]})
    # 양태: 가장 겹치는 조문 문장과 비교, 같은 어간일 때만
    cs = _best_clause(stmt, _best_sentence(stmt, context))   # '…제외하되, …포함한다'처럼 절이 둘이면 진술과 닮은 절만 (Claude 2026-11-10)
    sm, sp = _modality(stmt)
    lm, lp = _modality(cs)
    connective = re.search(r"(하되|되|며|고)\s*$", cs.rstrip(" ."))    # '…제외하되,' 같은 이음절은 양태가 정해지지 않음
    if sm != lm and _same_stem(stmt, cs) and not connective:
        out.append({"종류": "양태", "진술": sp, "조문": lp})
    for left in _CLAUSE_POLARITY.finditer(stmt):
        for right in _CLAUSE_POLARITY.finditer(cs):
            if left.group(1, 3) == right.group(1, 3) and (left[2] == "는") != (right[2] == "는"):
                out.append({"종류": "조건부정", "진술": left[0], "조문": right[0]})
    enum = re.search(r"해당(하는|하지\s*(?:아니하는|않는))\s*(?:자|경우)(?=\s|$|[.)])", cs)
    if enum and re.search(r"해당(?:한다|하지\s*(?:아니한다|않는다))\s*\.?$", stmt):
        if (sm == "부정") != (enum[1] != "하는"):
            out.append({"종류": "양태", "진술": sp, "조문": enum[0]})
    # 반대말: 진술에 A, 조문 문장에 B (양방향)
    for a, b in _ANTONYMS:
        for x, y in ((a, b), (b, a)):
            if _has(stmt, x, y) and not _has(stmt, y, x) and _has(cs, y, x) and not _has(cs, x, y):
                out.append({"종류": "반대말", "진술": x, "조문": y})
                break
    # 시점: 때-구절
    st = [m.group(0) for m in _TIME_RE.finditer(stmt)]
    lt = [m.group(0) for m in _TIME_RE.finditer(context)]
    if st and lt and not any(_STRIP.sub("", s) in {_STRIP.sub("", l) for l in lt} for s in st):
        out.append({"종류": "시점", "진술": st[0], "조문": lt[0]})
    return out


_PAREN_QUALIFIER = re.compile(r"제외|포함|한정|초과하지|차감한 금액|또는")


def _provisos(ref: str, statement: str) -> list[str]:
    warnings = []
    normalized = _STRIP.sub("", statement)
    for sentence in _sentences(ref):
        if (not any(k in statement for k in ("다만", "제외", "그러하지"))
                and any(k in sentence for k in ("다만", "제외한다", "그러하지 아니하다"))):
            warnings.append(sentence)
        if (reading.APPLICATION.search(sentence) or reading.DEEMING.search(sentence)):
            if _STRIP.sub("", sentence) not in normalized:
                warnings.append(sentence)
    for start, end, content in _paren_provisos(ref):
        if _PAREN_QUALIFIER.search(content) and _STRIP.sub("", content) not in normalized:
            warnings.append(ref[start:end])
    return list(dict.fromkeys(warnings))


# ── 공개 API ───────────────────────────────────────────────────────────────────
_PARTICLE = re.compile(r"(으로|에서|에게|까지|부터|이나|이든|은|는|이|가|을|를|의|에|도|만|와|과|로)$")


def _content_tokens(text: str) -> set[str]:
    """진술의 한글 내용어(조사 제거, 2자 이상). 주제 공유 판단용."""
    out = set()
    for tok in re.findall(r"[가-힣]{2,}", text):
        tok = _PARTICLE.sub("", tok)
        if len(tok) >= 2:
            out.add(tok)
    return out


def _shares_rare_topic(statement: str, unit_text: str, all_texts: list[str]) -> bool:
    """진술과 단위 원문이 '드문' 내용어(전체 단위의 40% 이하에만 나오는 말)를 하나 이상 공유하는지.
    예: '경조금'은 공유하면 같은 얘기, '기업업무추진비'처럼 어디에나 있는 말은 근거가 못 됨 (Claude 2026-10-15)."""
    n = max(1, len(all_texts))
    for tok in _content_tokens(statement):
        if tok in unit_text:
            df = sum(1 for t in all_texts if tok in t)
            if df / n <= 0.4:
                return True
    return False


# ── 구절 차이 ────────────────────────────────────────────────────────────────
# 숫자·양태·반대말·시점 신호만으로는 낱말이 바뀌거나(확정일 ↔ 압류등기일) 두 구절 자리가 뒤바뀐 진술
# (환입된 날 ↔ 처음 공급한 날)을 못 잡아 '차이 없음'이 나가던 문제 — 진술과 원문 문장을 어절 단위로 맞대어
# 서로 다른 구절을 원문 그대로 보여 준다 (Claude 2026-10-15)
_TOK = re.compile(r"[^\s,.;:·ㆍ「」『』｢｣\[\]]+")
_BOILER = re.compile(r"^(?:다만|이 경우|이경우|불구하고|다음 각 호|다음 각 목|이하|해당|각 호 외의 부분|같은|그|이)$")
_PAREN = re.compile(r"\([^)]*\)")
_ENDING = re.compile(r"(한다|하다|된다|이다|한|된|하는|되는|하여|되어|하고|되고|할|될|함|됨|하며|이며)$")
_REF_ONLY = re.compile(r"^(?:제\d+조(?:의\d+)?|제\d+항|제\d+호|[가-하]목|및|또는|같은|이|그|법|영|각|호|목)+$")


def _norm_tok(t: str) -> str:
    t = re.sub(r"^[①-⑳]+", "", t)
    t = _PAREN.sub("", t)
    t = re.sub(r"[()\[\]\"'“”‘’]", "", t)
    t = re.sub(r"(에는|에서는|으로는|로는|에게는|에도|에만|이라|라는|이란|란)$", "", t) if len(t) > 3 else t
    t = _PARTICLE.sub("", t) if len(t) > 2 else t
    return t


def _toks(text: str) -> list[tuple[str, int, int]]:
    """(정규화 어절, 시작, 끝) — 시작·끝은 원문 위치라 원문 부분 문자열을 그대로 꺼낼 수 있음.
    괄호 안(정의·인용 조문)의 어절과 '다만'·'불구하고' 같은 연결어는 대조에서 뺌."""
    depth, inside = 0, [False] * (len(text) + 1)
    for i, ch in enumerate(text):
        if ch == "(": depth += 1
        inside[i] = depth > 0
        if ch == ")" and depth: depth -= 1
    out = []
    for m in _TOK.finditer(text):
        if inside[m.start()] and inside[max(m.end() - 1, m.start())]:
            continue
        raw = "".join(ch for k, ch in enumerate(m.group(0), m.start()) if not inside[k] and ch not in "()")
        n = _norm_tok(raw)
        if _BOILER.match(n) or n in ("불구하고", "다만"):
            continue
        if n and not re.fullmatch(r"\d+\.?|[가-하]\.|[①-⑳]", n):
            out.append((n, m.start(), m.end()))
    return out


def _trivial(a: list[str], b: list[str]) -> bool:
    """어미·조사만 다른 차이, 조문 번호 표기만 다른 차이는 무시."""
    sa = "".join(_ENDING.sub("", x) for x in a)
    sb = "".join(_ENDING.sub("", x) for x in b)
    if sa == sb or not sa or not sb or sa in sb or sb in sa:      # 띄어쓰기·'그' 따위만 다른 차이(그기간은 ↔ 기간은)
        return True
    if b and re.match(r"제\d+(?:조|항|호)", b[0]) and len(b) <= 5:
        # 원문 '제1항에 따른 신청을 할' ↔ 진술이 그 신청 내용을 풀어 씀 — 지시어 뒤 낱말이 진술에 다 있으면 같은 말
        rest = [_ENDING.sub("", x) for x in b[1:] if x not in ("따른", "따라", "규정", "규정에")]
        rest = [x for x in rest if x]
        ka2 = [_ENDING.sub("", x) for x in a]
        if rest and all(any(k in y or y in k for y in ka2 if y) for k in rest):
            return True
    tiny = {"날", "경우", "때", "것", "가", "자", "등", "말", "말한"}
    if set(a) <= tiny or set(b) <= tiny:                          # 한쪽이 '날'·'경우' 한 낱말뿐이면 정렬 잔여물
        return True
    if _REF_ONLY.match("".join(b)) or _REF_ONLY.match("".join(a)):
        return True
    ka = {_ENDING.sub("", x) for x in a} - {""}; kb = {_ENDING.sub("", x) for x in b} - {""}
    if ka <= kb or kb <= ka:                  # 한쪽이 낱말을 더 붙였을 뿐(수정세금계산서를 발급 ↔ 발급)
        return True
    if all(re.fullmatch(r"(?:제\d+(?:조|항|호)(?:의\d+)?)+(?:에도|에|의|에서|에따른|따른|따라)?", x) or x in ("따른", "따라", "규정", "규정에") for x in b):
        return True
    generic = {"법령", "법", "관계법령", "관련법령", "규정", "같은법", "이법", "세법"}
    ref_like = lambda xs: any(re.search(r"제\d+조", x) or x.endswith("법」") or x.endswith("법") for x in xs)
    if (ka <= generic and ref_like(b)) or (kb <= generic and ref_like(a)):   # 법령 ↔ 국세징수법 제13조
        return True
    return False


def _phrase_diffs(stmt: str, ref_sentence: str, limit: int = 4) -> list[dict]:
    import difflib
    stmt = re.sub(r"(?<=[가-힣])\s*\n\s*(?=[가-힣])", "", stmt)     # 줄바꿈으로 끊긴 낱말('대하\n여') 잇기
    st, rt = _toks(stmt), _toks(ref_sentence)
    if not st or not rt:
        return []
    sm = difflib.SequenceMatcher(a=[t[0] for t in st], b=[t[0] for t in rt], autojunk=False)
    if sm.ratio() < 0.3:                      # 서로 다른 얘기면 구절 대조가 의미 없음
        return []
    out = []
    for op, i1, i2, j1, j2 in sm.get_opcodes():
        if op != "replace" or (i2 - i1) > 8 or (j2 - j1) > 10:
            continue
        a = [t[0] for t in st[i1:i2]]; b = [t[0] for t in rt[j1:j2]]
        if _trivial(a, b):
            continue
        out.append({"종류": "구절", "진술": stmt[st[i1][1]:st[i2 - 1][2]],
                    "조문": ref_sentence[rt[j1][1]:rt[j2 - 1][2]]})
        if len(out) >= limit:
            break
    return out


def _next_step_keyword(statement: str) -> str:
    """진술의 내용어 어절 중 길이 2 이상·숫자 아님·_REF_ONLY 아님 → 중복 없이 최대 4개 공백 결합."""
    toks = _toks(statement)
    kw: list[str] = []
    seen: set[str] = set()
    for n, _s, _e in toks:
        if len(n) < 2 or n.isdigit() or _REF_ONLY.match(n):
            continue
        if n not in seen:
            seen.add(n)
            kw.append(n)
        if len(kw) >= 4:
            break
    return " ".join(kw)


_NEXT_STEP_GUIDE = (
    "준 조문에 없는 내용일 수 있음 — find_article(keyword, law_name 생략 → 주요 세법 전부)로 "
    "다른 법령(특례·감면은 조세특례제한법, 절차·기한은 국세기본법, 위임은 시행령)의 조문을 찾은 뒤 "
    "law_article로 원문 확인"
)


def compare(statement: str, units: list[Unit]) -> dict:
    """진술과 한 조의 단위 목록을 대조.

    반환 {"판정", "근거": {"위치", "원문"}, "대조": [{"종류", "진술", "조문", "위치"}], "단서": [...], "겹침"}
    - 근거 원문·대조의 조문 문구·단서는 모두 시행본 원문의 부분 문자열
    - 판정: 신호 있으면 '모순', 없고 겹침 ≥ 0.5 '차이 없음', 아니면 '판단 필요'
    - 괄호 안 제외·포함·한정 단서를 가상 단위로 확장 후 대조(expand_paren_units).
    - 판정 '판단 필요'면 '다음 단계' 안내 추가.
    """
    if not units:
        return input_error("조문 단위가 없음")
    units_orig = list(units)
    units = expand_paren_units(units_orig)          # 먼저 확장 → virt_map은 결과로 재구성
    sents = _sentences(statement)
    contexts = [_context(units, i) for i in range(len(units))]
    ctx_grams = [set(_grams(c)) for c in contexts]
    n = len(units)

    # ── 원본 단위 기준 IDF (expand_paren_units 이후 n 증가로 IDF가 바뀌는 것을 방지) ──
    n_orig = len(units_orig)
    contexts_orig = [_context(units_orig, i) for i in range(n_orig)]
    ctx_grams_orig = [set(_grams(c)) for c in contexts_orig]
    df_orig: dict[str, int] = {}
    for gs in ctx_grams_orig:
        for g in gs:
            df_orig[g] = df_orig.get(g, 0) + 1

    def idf(g: str) -> float:
        return math.log(n_orig / df_orig[g]) + 1.0 if g in df_orig else math.log(n_orig) + 2.0

    def overlap(sent: str, i: int) -> float:
        match = _TOPIC.match(sent)
        topic = match.group(1) if match else ""
        topic_g = set(_grams(topic))
        gs = _grams(sent)
        w = {g: (2.0 if g in topic_g else 1.0) for g in set(gs)}           # 주제부(…은/는) 2배 — 같은 '때' 구절보다 누구 얘기인지가 먼저
        num = sum(w[g] * idf(g) for g in w if g in ctx_grams[i])
        den = sum(w[g] * idf(g) for g in w) or 1.0
        return num / den

    # ── 앵커: 희귀 기준은 원본 단위 df2·n_orig, bi·overlap은 각 단위 자신의 확장 컨텍스트 기준 ──
    def _bi(text: str) -> set[str]:
        t = re.sub(r"\d", "", _STRIP.sub("", text))
        return {t[j:j + 2] for j in range(len(t) - 1)}
    ctx_bi_orig = [_bi(c) for c in contexts_orig]       # 희귀 판단용 df2 원천(확장 가상 단위 영향 없음)
    df2_orig: dict[str, int] = {}
    for gs in ctx_bi_orig:
        for g in gs:
            df2_orig[g] = df2_orig.get(g, 0) + 1
    ctx_bi = [_bi(c) for c in contexts]                 # anchor에서 bi 참조용

    def anchor(sent: str, i: int) -> float:
        sb = _bi(sent)
        rare = {g for g in sb if g in df2_orig and df2_orig[g] <= max(1, n_orig // 4)}
        bi = ctx_bi[i]
        bonus = sum(math.log(n_orig / df2_orig[g]) + 1.0 for g in rare if g in bi) / (sum(math.log(n_orig / df2_orig[g]) + 1.0 for g in rare) or 1.0)
        ov = overlap(sent, i)
        return ov + 0.6 * bonus

    def own_overlap(sent: str, i: int) -> float:
        """단위 자기 원문(문맥 머리글 제외)이 진술 3-gram을 얼마나 덮는지 — 같은 항의 호·괄호 단서 사이 구분용."""
        og = set(_grams(units[i][3]))
        gs = set(_grams(sent))
        return sum(1 for g in gs if g in og) / (len(og) or 1)          # 정밀도: 짧고 꼭 맞는 단위(괄호 단서·호)가 긴 머리글을 이긴다

    def stem_bonus(sent: str, i: int) -> float:
        """진술의 서술어 어간(예: '제외'·'포함')이 단위 원문에 있으면 가점 — 괄호 단서처럼 짧은 단위가
        긴 머리글과 같은 문맥을 공유할 때 서술어가 든 쪽을 고른다(Claude 2026-11-10)."""
        st = _drop_n(_stem(sent))
        return 0.3 if len(st) >= 2 and st in units[i][3] else 0.0

    def rank(sent: str, i: int) -> tuple[bool, float, float]:
        own = own_overlap(sent, i)
        exact = _statement_key(sent) in {_statement_key(part) for part in _sentences(units[i][3])}
        return exact, anchor(sent, i) + stem_bonus(sent, i) + 0.35 * own, own

    best = [max(range(n), key=lambda i: rank(s, i)) for s in sents]
    signals: list[dict] = []
    for s, bi in zip(sents, best):
        for sig in _signals(s, contexts[bi]):
            loc_i = bi if sig["조문"] in units[bi][3] else _parent(units, bi)   # 문구가 머리글에만 있으면 부모 단위
            if loc_i is None or sig["조문"] not in units[loc_i][3]:
                continue
            sig["위치"] = _location(units[loc_i])
            signals.append(sig)

    ref_i = best[0]
    first_locs = [s["위치"] for s in signals]
    if first_locs and _location(units[ref_i]) not in first_locs:
        p = _parent(units, ref_i)
        if p is not None and _location(units[p]) in first_locs:
            ref_i = p
    ref = units[ref_i]
    all_grams = set().union(*ctx_grams)                                   # 겹침 = 이 조 전체가 진술을 얼마나 덮는지(idf 가중)
    sg = set(_grams(sents[0]))
    overlap_val = round(sum(idf(g) for g in sg if g in all_grams) / (sum(idf(g) for g in sg) or 1.0), 3)
    diffs: list[dict] = []
    if not signals:
        for s_, bi in zip(sents, best):
            cs = _best_sentence(s_, contexts[bi])
            for d in _phrase_diffs(s_, cs):
                loc_i = bi if d["조문"] in units[bi][3] else _parent(units, bi)
                if loc_i is None or d["조문"] not in units[loc_i][3]:
                    continue
                d["위치"] = _location(units[loc_i])
                diffs.append(d)
    stem_hit = stem_bonus(sents[0], ref_i) > 0
    unrelated = signals and overlap_val < 0.30 and not _shares_rare_topic(statement, ref[3], [u[3] for u in units])
    if unrelated:
        verdict = "판단 필요"
    elif signals:
        verdict = "모순"
    elif overlap_val >= 0.5 or (stem_hit and overlap_val >= 0.4):
        verdict = "구절 다름" if diffs else "차이 없음"
    else:
        verdict = "판단 필요"
    provisos = list(dict.fromkeys(
        warning
        for i in dict.fromkeys(best)
        for warning in _provisos(contexts[i], statement)
    ))
    out = {"판정": verdict, "근거": {"위치": _location(ref), "원문": ref[3]}, "대조": signals + diffs,
           "단서": provisos, "겹침": overlap_val}
    if verdict == "차이 없음" and provisos:
        out["안내"] = "글자 대조에서 모순은 찾지 못했지만 빠진 조건이 있을 수 있습니다. 단서의 원문을 함께 확인하세요."
    if verdict == "구절 다름":
        out["안내"] = "숫자·양태 신호는 없지만 진술과 원문 구절이 다름 — '대조'의 진술·조문 구절을 비교해 같은 뜻인지 판단"
    if verdict == "판단 필요":
        if unrelated:
            out["사유"] = "겹침 낮음 — 다른 조문일 수 있음"
            out["대조"] = []
        out["안내"] = "이 조에서 진술과 겹치는 단위가 적음 — find_article·search로 다른 조문 확인"
        out["다음 단계"] = {"도구": "find_article", "keyword": _next_step_keyword(statement), "안내": _NEXT_STEP_GUIDE}
    return out


def _statement_key(text: str) -> str:
    text = re.sub(r"\s+", " ", text.strip()).rstrip(".")
    text = re.sub(r"해당하는 자$", "해당한다", text)
    return re.sub(r"해당하지 (?:아니하는|않는) 자$", "해당하지 않는다", text)


def _option_check(statement: str, candidates: list[tuple[str, list[Unit]]]) -> dict:
    """문장 하나에서 진술 전체의 일치 또는 한 구절의 명시적 모순을 확인한다."""
    target = _statement_key(statement)
    grams = set(_grams(statement))
    confirmed: dict[str, dict[str, str]] = {}
    best_overlap, best_quote = 0.0, None
    for article, units in candidates:
        for i, unit in enumerate(units):
            context = _context(units, i)
            for sentence in _SENT_SPLIT.split(unit[3]):
                sentence = sentence.strip()
                source = _statement_key(sentence)
                quote = {"조": article, "위치": _location(unit), "원문": sentence}
                exact = target == source and bool(grams)
                if exact and not _provisos(context, statement):
                    confirmed.setdefault("맞음", quote)
                    continue
                overlap = len(grams.intersection(_grams(sentence))) / max(len(grams), 1)
                if overlap > best_overlap:
                    best_overlap, best_quote = overlap, quote
                if exact or overlap < 0.5 or _provisos(context, statement):
                    continue
                for signal in _signals(statement, sentence):
                    fragment = signal["진술"]
                    if (fragment and fragment in statement
                            and any(_statement_key(statement[:match.start()] + signal["조문"] + statement[match.end():]) == source
                                    for match in re.finditer(re.escape(fragment), statement))):
                        confirmed.setdefault("틀림", quote)
                        break
    if len(confirmed) == 1:
        verdict, quote = next(iter(confirmed.items()))
        return {"판정": verdict, "근거 문장": quote}
    if confirmed:
        return {"판정": "판단 불가", "근거 문장": None, "상반 근거": confirmed,
                "사유": "서로 다른 원문이 상반된 판정을 뒷받침함"}
    if best_overlap >= 0.5:
        return {"판정": "판단 불가", "근거 문장": best_quote,
                "사유": "관련 문장은 있으나 진술 전체의 일치 또는 모순을 확인할 수 없음"}
    return {"판정": "판단 불가", "근거 문장": None, "사유": "대조할 원문 문장을 찾지 못함"}


def _check_answer(results: list[dict], selected_answer: str, answer_target: str) -> dict:
    expected = {"correct": "맞음", "incorrect": "틀림"}[answer_target]
    opposite = {"correct": "틀림", "incorrect": "맞음"}[answer_target]
    by_id = {item["id"]: item["원문 판정"]["판정"] for item in results}
    selected = selected_answer
    if selected not in by_id and len(selected) == 1 and selected in "12345":
        selected = "①②③④⑤"[int(selected) - 1]
    matches = [label for label, verdict in by_id.items() if verdict == expected]
    verdict = by_id.get(selected)
    if verdict == opposite or (verdict is not None and any(label != selected for label in matches)):
        status = "불일치"
    elif verdict == expected and all(label == selected or value == opposite for label, value in by_id.items()):
        status = "일치"
    else:
        status = "판단 불가"
    return {"선택 답": selected, "요구 판정": expected, "상태": status, "해당 보기": matches}


def judge(statements: list[dict], article_units: dict[str, list[Unit]],
          selected_answer: str = "", answer_target: str = "correct", check_options: bool = False) -> dict:
    """보기(진술) 여러 개를 조문 1~3개의 단위 목록과 한 번에 대조.

    statements: [{"id": "①", "text": "..."}]  — id는 ①~⑤·ㄱ~ㄹ·1~5 등 그대로
    article_units: {"법령 조": [(조, 항, 호, 원문)...]} — 조마다 law._full_units 형식 단위 목록

    반환 {"보기별": [{id, 조, 판정, 근거:{위치,원문}, 대조, 단서, 겹침, 사유?}],
           "요약": {"모순":[], "차이 없음":[], "판단 필요":[]},
           "주의": "..."}
    """
    if not statements:
        return input_error("보기가 비어 있음")

    jo_candidates: list[tuple[str, list[Unit]]] = []
    for jo_key, units in article_units.items():
        if units:
            jo_candidates.append((jo_key, units))
    check_options = check_options or bool(selected_answer)
    if not jo_candidates:
        if not check_options:
            return input_error("조 단위가 비어 있음")
        empty_results = [{"id": stmt["id"], "원문 판정": _option_check(stmt["text"], [])} for stmt in statements]
        out = input_error("조 단위가 비어 있음", 보기별=empty_results)
        if selected_answer:
            out["최종 답 검증"] = _check_answer(empty_results, selected_answer, answer_target)
        return out

    results: list[dict] = []
    for stmt in statements:
        best_jo = jo_candidates[0][0]
        best_overlap = -1.0
        best_result: dict = {}
        best_has_signals = False
        for jo_key, units in jo_candidates:
            r = compare(stmt["text"], units)
            ov = r.get("겹침", 0.0)
            has_sig = bool(r.get("대조"))
            if ov > best_overlap or (ov == best_overlap and has_sig and not best_has_signals):
                best_overlap = ov
                best_jo = jo_key
                best_result = r
                best_has_signals = has_sig

        res: dict = {"id": stmt["id"], "조": best_jo,
                     "판정": best_result["판정"],
                     "근거": best_result["근거"],
                     "대조": best_result.get("대조", []),
                     "단서": best_result.get("단서", []),
                     "겹침": best_overlap}
        if best_result["판정"] == "차이 없음" and best_result.get("안내"):
            res["안내"] = best_result["안내"]
        if best_result["판정"] == "판단 필요":
            res["다음 단계"] = {"도구": "find_article",
                                "keyword": _next_step_keyword(stmt["text"]),
                                "안내": _NEXT_STEP_GUIDE}
        units_here = dict(jo_candidates)[best_jo]
        all_texts = [u[3] for u in units_here]
        if best_result.get("사유"):
            res["사유"] = best_result["사유"]
        elif best_result["판정"] == "판단 필요":
            # 신호 없음 + 진술의 숫자를 전부 담은 단위가 이 조에 있고 그 단위와 드문 내용어를 공유 → 차이 없음, 근거를 그 단위로 (숫자 일치는 강한 증거)
            phrases = [n[2] for n in _numbers(stmt["text"])]
            if phrases:
                for u in units_here:
                    if all(ph in u[3] for ph in phrases) and _shares_rare_topic(stmt["text"], u[3], all_texts):
                        res["판정"] = "차이 없음"
                        res["사유"] = "진술의 숫자가 근거 원문과 일치"
                        res["근거"] = {"위치": _location(u), "원문": u[3]}
                        break
        if check_options:
            res["원문 판정"] = _option_check(stmt["text"], jo_candidates)
        results.append(res)

    summary: dict[str, list[str]] = {"모순": [], "구절 다름": [], "차이 없음": [], "판단 필요": []}
    other_law: list[str] = []
    for res in results:
        summary[res["판정"]].append(res["id"])
        if res["판정"] == "판단 필요":
            other_law.append(res["id"])
    summary["다른 조문 확인"] = other_law
    out = {"보기별": results, "요약": summary,
            "주의": "글자 대조 결과 — 법적 판단은 원문으로 확인. '판단 필요'는 준 조문과 겹침이 낮은 보기(다른 조문일 수 있음)"}
    if selected_answer:
        out["최종 답 검증"] = _check_answer(results, selected_answer, answer_target)
    return out
