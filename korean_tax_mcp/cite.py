"""인용 검증 — 초안의 해석·판례 문서번호와 조문 인용이 실제로 있는지 확인한다.

- 문서번호: 국세법령정보시스템에서 같은 번호를 찾는다(형식 차이 무시). 형사판결 등 국세청 DB에 없는 것은 '국세청 DB 미확인'으로 구분
  판결문 표준 인용('대법원 2002. 9. 24. 선고 2001두489 판결', 두 자리 연도 '88누3123')과 조심·국심 번호도 읽는다.
- 조문: 법제처 API로 기준일(없으면 오늘) 시행본에 그 조가 있는지, 항·호를 인용했으면 그 항·호까지 있는지(LAW_OC 있을 때)
- 읽지 못한 인용(번호 없는 판결 언급, '같은 법 제5조'처럼 법령명이 없는 조문)은 버리지 않고 '형식 미인식'으로 센다.
"""
import re
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime

from . import _mask_oc, casebook, law, net, ntis, tribunal

MAX = 30   # 종류별 조회 상한 — 넘으면 '생략'으로 알림

# 판결: 법원 [선고일] [선고] 사건번호 [판결]. 연도는 네 자리 또는 두 자리(1990년대 이전 '88누3123')
COURT = re.compile(r"(?<![가-힣])((?:대법원|[가-힣]{1,10}법원|[가-힣]{1,6}(?:고법|지법|행법))(?:\s*\([가-힣]+\))?)\s*"
                   r"(?:(?:19|20)\d{2}\s*[.-]\s*\d{1,2}\s*[.-]\s*\d{1,2}\s*\.?\s*)?(?:선고\s*)?"
                   r"((?:19|20)?\d{2})\s*-?\s*([가-힣]{1,3})\s*-?\s*(\d{1,6})(?!\d)")
# 조세심판·옛 국세심판·감사원 심사: '조심 2015전1925', '조심2015-서-1234', '국심 98서164'
TRIB = re.compile(r"(?<![가-힣])(조심|국심|감심)\s*-?\s*((?:19|20)?\d{2})\s*-?\s*([가-힣]{1,2})\s*-?\s*(\d{1,6})(?!\d)")
# 부서명 뒤 일련번호, 옛 부서코드, 연도와 업무명이 들어간 국세청 해석 번호.
_DEPARTMENT = r"[가-힣][가-힣0-9]*(?:과|팀|담당관실|담당관)"
_OLD_DEPARTMENT = r"[가-힣]+\d{5}"
RULING = re.compile(r"(?<![가-힣A-Za-z0-9-])(?:(?:(?:기획재정부|재정경제부|국세청) +)?"
                    rf"{_DEPARTMENT}-\d+|{_OLD_DEPARTMENT}-\d+"
                    r"|(?:서면|사전|기준|질의|법규|법령해석)-\d{4}-(?:[가-힣\d]+-)*\d+)(?![\dA-Za-z-])")
DOC = re.compile(r"(?<![가-힣A-Za-z0-9-])(?:(?:서면|사전|기준|질의|법규|법령해석|이의|심사|심판|조심|국심|감심)[-\s]?(?:[가-힣]+[-\s]?)?\d{4}[-\s]?[가-힣]*[-\s]?\d{2,5}"
                 r"|[가-힣]{1,10}법원(?:\([가-힣]+\))?[-\s]?\d{4}[-\s]?[가-힣]{1,3}[-\s]?\d{2,6}"
                 r"|법규[가-힣]{1,4}\d{4}-\d{1,5})(?![\dA-Za-z-])")
DOC_FRAGMENT = re.compile(r"(?<![\w-])(?!제\d+(?:조|기))"
                          rf"(?:(?:{_DEPARTMENT}|기준)-(?=\d|XX)|(?:{_OLD_DEPARTMENT}|서면|사전|질의|법규|법령해석)-)[\w-]*")
# 국세청 조세법령 목록 및 지방세 관계 법률. 법령명 안의 띄어쓰기·가운뎃점 차이를 허용한다.
_TAX_ACTS = (
    "국세기본법", "국세징수법", "조세특례제한법", "소득세법", "법인세법", "국제조세조정에 관한 법률",
    "상속세 및 증여세법", "종합부동산세법", "부가가치세법", "개별소비세법", "주세법", "주류 면허 등에 관한 법률",
    "교통ㆍ에너지ㆍ환경세법", "인지세법", "증권거래세법", "과세자료의 제출 및 관리에 관한 법률", "관세법",
    "교육세법", "농어촌특별세법", "자산재평가법", "조세범 처벌법", "조세범 처벌절차법", "지방세법",
    "지방세기본법", "지방세징수법", "지방세특례제한법", "지방행정제재ㆍ부과금의 징수 등에 관한 법률",
    "국세와 지방세의 조정 등에 관한 법률", "세무사법", "관세사법", "수출용 원재료에 대한 관세 등 환급에 관한 특례법",
    "자유무역협정의 이행을 위한 관세법의 특례에 관한 법률", "국세청과 그 소속기관 직제",
)
_TAX_TITLE = "|".join(re.escape(name).replace(r"\ ", r"\s*").replace("ㆍ", "[·ㆍ]")
                      for name in sorted(_TAX_ACTS, key=len, reverse=True))
_TAX_LAW = re.compile(rf"(?:{_TAX_TITLE})(?:\s*시행(?:령|규칙))?")
LAWREF = re.compile(rf"(「[^「」\n]+」(?:\s*시행(?:령|규칙))?|{_TAX_LAW.pattern}|"
                    r"(?:[가-힣]+에\s?관한\s?법률|(?:[가-힣]+\s및\s)?[가-힣]*?[가-힣]법)(?:\s?시행령|\s?시행규칙)?)"
                    r"\s*(제\d+조(?:의\d+)?)"
                    r"(?:\s*(제\d+항|[①-⑳]))?(?:\s*(제\d+호(?:의\d+)?))?")
JO = re.compile(r"(제\d+조(?:의\d+)?)(?:\s*(제\d+항|[①-⑳]))?(?:\s*(제\d+호(?:의\d+)?))?")
# 법령명 뒤에 '및'·'·'·'부터' 등으로 이어진 조문은 앞 법령명을 이어받는다('소득세법 제45조 및 제46조')
CHAIN = re.compile(r"^(?:\s*(?:제\d+항|[①-⑳]|제\d+호(?:의\d+)?|[가-힣]목))*\s*(?:및|또는|와|과|,|·|ㆍ|~|-|부터|내지)\s*$")
# 판결·결정을 가리키는데 번호를 못 읽은 곳: 법원·심판 이름 뒤 40자 안에 숫자가 있으면 인용으로 본다
CUE = re.compile(r"(?<![가-힣])(?:대법원|[가-힣]{2,10}법원|[가-힣]{1,6}(?:고법|지법|행법)|조세심판원(?!장)|조심|국심|감심)")


_ABBR = (("고법", "고등법원"), ("지법", "지방법원"), ("행법", "행정법원"))


def _court_full(c):
    """'수원고법'→'수원고등법원' — 국세청 DB 문서번호는 정식 법원명이라 줄임말로는 같은 번호를 못 찾는다."""
    for a, b in _ABBR:
        if c.endswith(a): return c[: -len(a)] + b
    return c


def _year4(y):
    return y if len(y) == 4 else ("19" + y if int(y) >= 50 else "20" + y)


_DATE = re.compile(r"(\d{4})\s*[.-]\s*(\d{1,2})\s*[.-]\s*(\d{1,2})(?!\d)\.?")
_KOREAN_DATE = re.compile(r"(\d{4})년\s*(\d{1,2})월\s*(\d{1,2})일")
_CITED_DATE = rf"(?:{_DATE.pattern}|{_KOREAN_DATE.pattern})"
_AFTER_NUMBER = re.compile(r"[ \t]*[,（(][ \t]*(" + _CITED_DATE + ")")
_BEFORE_RULING = re.compile(r"(?<!\d)(" + _CITED_DATE + r")\s*회신한[ \t]*$")


def _date_key(value):
    text = (value or "").strip()
    match = _DATE.fullmatch(text) or _KOREAN_DATE.fullmatch(text)
    if match:
        year, month, day = map(int, match.groups())
        return f"{year:04d}.{month:02d}.{day:02d}."
    return ""


def _key(t):
    """문서번호 비교 열쇠 — 구분자·연도 자릿수('88'↔'1988')·일련번호 앞 0('0164'↔'164') 차이를 무시."""
    number, _ = ntis.number_date(t)
    department = re.fullmatch(rf"({_DEPARTMENT}|{_OLD_DEPARTMENT})[\W_]*(\d+)", re.sub(r"\s+", "", number))
    if department:
        return department[1] + (department[2].lstrip("0") or "0")
    s = re.sub(r"[^0-9A-Za-z가-힣]", "", number)
    m = re.fullmatch(r"([가-힣]+?)((?:19|20)?\d{2})([가-힣]{1,3})(\d+)", s)
    return f"{m.group(1)}{_year4(m.group(2))}{m.group(3)}{int(m.group(4))}" if m else s


_COMMON = set(ntis.STOP) | set(
    "전원합의체 근거 예규 질의회신 판례 인용 검토 문서 번호 사건 사건번호 조문 판결 결정 선고 따르면 계산 계산시 계산방법 요건 "
    "청구 주장 처분 당부 세금 관련하여 대하여 관하여 통하여 따라 같다 해당한다 있다 없다 "
    "관한 것은 것이 이를 이와 또는 같은 하는 되는 대한 다툰다 참고 사례 다음 확인 참조".split()
)
_CASE_TERMS = re.compile(r"(?:처분|취소|부과|청구|사건|판결|결정|세법|관한)+")
_TOPIC_ARTICLE = re.compile(r"제\d+조(?:의\d+)?")
_TAX_BASE_NAMES = {"증여재산": "증여세", "상속재산": "상속세", "법인소득": "법인세"}


def _topic_words(text):
    words = set(_TOPIC_ARTICLE.findall(text))
    for phrase in re.split(r"[^가-힣 \t]+", _TOPIC_ARTICLE.sub("|", text)):
        previous = ""
        for token in phrase.split():
            stems = casebook._words(token)
            word = stems[0] if stems else ""
            if (not word or word in _COMMON or _CASE_TERMS.fullmatch(word)
                    or word.endswith(("한다", "하다", "하였다", "된다", "하는", "되는"))):
                previous = ""
                continue
            words.add(word)
            if previous:
                words.add(f"{previous} {word}")
            previous = word if word == token else ""

    for term in tuple(words):
        compact = term.replace(" ", "")
        if compact in _TAX_BASE_NAMES:
            words.add(_TAX_BASE_NAMES[compact])
        if len(compact) >= 5 and compact.endswith("업소득"):
            words.add(compact.removesuffix("업소득") + "소득")
    if "인정이자" in words:
        words.add("이자")
    return words


def _doc_contexts(text, spans):
    # 다른 인용의 번호·부서명과 선고일은 쟁점을 나타내지 않는다.
    masked = list(text)
    for start, end in spans:
        masked[start:end] = "\ufffc" * (end - start)
    # 날짜·소수점은 한 문장 안에 두고, 마침표 뒤의 줄바꿈은 같은 경계로 센다.
    masked = re.sub(r"(?<=\d)\.(?=\s*\d)", " ", "".join(masked))
    ends = [m.end() for m in re.finditer(r"[.!?。\n]+(?:[ \t\r]*[.!?。\n]+)*", masked)]
    starts = [0, *ends]
    ends.append(len(text))
    words = [_topic_words(masked[a:b]) for a, b in zip(starts, ends)]
    contexts = {}
    i = 0
    for (start, _), raw in sorted(spans.items()):
        while ends[i] <= start:
            i += 1
        contexts.setdefault(raw, []).append(set().union(*words[max(0, i - 1):i + 2]))
    return contexts


def _contains_topic_word(words, candidates):
    # 인접한 두 낱말은 통째로 원래 낱말에 들어가야 한다('법인 세무'와 '법인세' 구별).
    parts = [w.replace(" ", "") for w in candidates if len(w) >= 3 and w != "부동산"]
    return any(part in word for word in words if word.isalpha() for part in parts)


def _topic_mismatch(hit, contexts):
    topic = _topic_words(hit.get("제목") or "") | _topic_words(hit.get("요지") or "")
    return bool(topic) and any(
        words and words.isdisjoint(topic)
        and not _contains_topic_word(topic, words) and not _contains_topic_word(words, topic)
        for words in contexts
    )


def _confirmed(raw, hit, contexts):
    mismatch = _topic_mismatch(hit, contexts)
    return {"인용": raw, "결과": "주제 다름 의심 — 본문 대조 필요" if mismatch else "확인",
            "문서번호": hit["문서번호"], "제목": hit.get("제목", ""), "일자": hit.get("일자", ""), "링크": hit.get("링크", "")}


def _detail_date(detail, court):
    number, signed = ntis.number_date(detail["문서번호"])
    if signed:
        return signed, "문서번호 표기일"
    if not court:
        day = ntis._header_number_date(number, detail.get("본문", ""))
        return (day, "문서번호 표기일") if day else ("", "")
    # 표제부의 이 사건 '판결 선고'만 읽는다. 제1심 선고일과 본문 속 인용은 제외한다.
    body = detail.get("본문", "")
    header = re.split(r"(?:^|\n)\s*주\s*문\s*(?:\n|$)", body, maxsplit=1)[0]
    case = re.search(r"(?:^|\n)\s*사\s*건\s+(\d{2,4}[가-힣]+\d+)", header)
    if case and _key(number).endswith(case[1]):
        match = re.search(r"(?:^|\n)\s*판\s*결\s*선\s*고\s+(" + _DATE.pattern + r")(?=\s|$)", header)
        if match:
            return _date_key(match[1]), "선고일"
    return "", ""


def _check_doc(raw, contexts=(), cited_date=""):
    result = {"인용": raw}
    if cited_date:
        result["인용 날짜"] = cited_date
    ruling = not (COURT.fullmatch(raw) or TRIB.fullmatch(raw) or re.match(r"(?:이의|심사|심판)[- ]", raw))
    key = _key(raw)
    try:
        hits = ntis.citation_candidates(raw)
        matches = [row for row in hits if _key(row["문서번호"]) == key]
        tribunal_source = False
        if not matches and re.match(r"(조심|국심)", raw):
            response = tribunal.search(raw, 30, sort="정확도", check_complete=True)
            if response.get("부분 결과") or not response.get("목록 완전"):
                raise ValueError("법제처 재결례 검색 목록의 완전성을 확인할 수 없음")
            matches = [row for row in response["결과"] if _key(row["문서번호"]) == key]
            tribunal_source = bool(matches)
        if not matches:
            reason = ("형사·민사 판결 등은 국세청 DB에 없을 수 있음" if re.search(r"\d{2}[도노고]\d", raw)
                      else "번호 오기 또는 존재하지 않는 문서 가능성")
            return {**result, "결과": "국세청 DB 미확인", "이유": reason, "비슷한 번호": [h["문서번호"] for h in hits[:3]]}

        details = {}
        if tribunal_source:
            matches = [dict(row, **{"일자 기준": "의결일자"}) for row in matches]
        if cited_date:
            enriched = []
            for row in matches:
                # 등록일만 받은 경우, 같은 문서의 상세에 명시된 날짜가 있는지 본다.
                needs_detail = (row.get("일자 기준") == "등록일"
                                or (len(matches) == 1 and row.get("일자 기준") == "문서번호 색인일"))
                if needs_detail and row.get("id") and (ruling or COURT.fullmatch(raw)):
                    detail = ntis.document(row["id"])
                    if _key(detail.get("문서번호")) != key:
                        raise ValueError("상세 문서의 번호를 검색 결과와 대조할 수 없음")
                    details[row["id"]] = detail
                    day, basis = _detail_date(detail, COURT.fullmatch(raw))
                    if day:
                        row = {**row, "일자": day, "일자 기준": basis}
                enriched.append(row)
            matches = enriched
        candidates = [{k: row.get(k, "") for k in ("문서번호", "일자", "일자 기준", "제목", "요지")} for row in matches]
        if len(matches) > 1 or cited_date:
            result["후보"] = candidates
        if cited_date and any(row.get("일자 기준") in (None, "", "등록일") and _date_key(row.get("일자")) for row in matches):
            if len(matches) > 1:
                raise ValueError("인용 날짜를 대조할 수 없는 후보가 있어 문서를 고를 수 없음")
            if not matches[0].get("일자 기준"):
                result["날짜 대조"] = "날짜 대조 안 함(일자 기준 미상)"
        elif cited_date:
            if any(not row.get("일자 기준") or not _date_key(row.get("일자")) for row in matches):
                raise ValueError("같은 번호 후보에 날짜가 없는 문서가 있음")
            matches = [row for row in matches if _date_key(row["일자"]) == cited_date]
            if not matches:
                if len(candidates) == 1:
                    result.update({k: candidates[0][k] for k in ("일자", "일자 기준")})
                return {**result, "결과": "날짜 불일치"}
        if len(matches) > 1:
            if cited_date:
                raise ValueError("번호와 날짜가 같은 후보가 여러 건임")
            return {**result, "결과": "여러 건, 날짜 필요"}
        hit, = matches
        if ruling:
            if not hit.get("id"):
                raise ValueError("검색 결과에 상세 문서 ID가 없음")
            detail = details.get(hit["id"]) or ntis.document(hit["id"])
            if _key(detail.get("문서번호")) != key:
                return {**result, "결과": "국세청 DB 미확인", "이유": "상세 문서의 번호를 검색 결과와 대조할 수 없음"}
            day, _ = _detail_date(detail, False)
            if not day and hit.get("일자 기준") == "등록일":
                day = _date_key(detail.get("등록일"))
            if day and _date_key(hit.get("일자")) and day != _date_key(hit["일자"]):
                raise ValueError("검색 결과와 상세 문서의 날짜가 다름")
            hit = {**hit, "제목": detail.get("제목") or hit.get("제목", ""), "요지": detail.get("요지") or hit.get("요지", "")}
        if tribunal_source:
            result["출처"] = "법제처 재결례(국세청 DB 미수록)"
            if hit.get("id") and not hit.get("요지") and _topic_mismatch(hit, contexts):
                detail = tribunal.detail(hit["id"])
                if detail.get("id") == hit["id"]:
                    hit = {**hit, "요지": detail.get("요지", "")}
        if hit.get("일자 기준"):
            result["일자 기준"] = hit["일자 기준"]
        if cited_date and hit.get("일자 기준") == "등록일":
            result["일자"] = hit["일자"]
            try:
                cited = datetime.strptime(cited_date, "%Y.%m.%d.").date()
                registered = datetime.strptime(_date_key(hit["일자"]), "%Y.%m.%d.").date()
            except ValueError:
                return {**result, "결과": "후보 확인 불가", "이유": "인용 날짜 또는 등록일이 유효하지 않음"}
            if cited > registered:
                return {**result, "결과": "날짜 불일치", "이유": "인용 날짜가 등록일보다 뒤임"}
            result["날짜 대조"] = "날짜 대조 안 함(등록일만 있음)"
            if cited.year != registered.year:
                return {**result, "결과": "후보 확인 불가", "이유": "등록일만으로 다른 해에 인용된 문서를 특정할 수 없음"}
        return {**result, **_confirmed(raw, hit, contexts)}
    except net.Unreachable as e:
        return {**result, "결과": "후보 확인 불가", "이유": e.short, "_net": str(e)}
    except Exception as e:
        return {**result, "결과": "후보 확인 불가", "이유": _mask_oc(str(e))[:120]}


def _docs(text):
    """조회할 번호와 각 출현 위치. 번호별 조회는 한 번, 문맥은 위치마다 대조한다."""
    spans = {}
    for m in COURT.finditer(text):
        court = _court_full(re.sub(r"\s+", "", m.group(1)))
        spans[m.span()] = f"{court} {m.group(2)}{m.group(3)}{m.group(4)}"
    for m in TRIB.finditer(text):
        if any(a < m.end() and m.start() < b for a, b in spans): continue
        spans[m.span()] = f"{m.group(1)} {m.group(2)}{m.group(3)}{m.group(4)}"
    for pattern in (RULING, DOC):
        for m in pattern.finditer(text):
            if any(a < m.end() and m.start() < b for a, b in spans): continue
            spans[m.span()] = m.group(0).strip()
    return list(dict.fromkeys(spans[pos] for pos in sorted(spans))), spans


def _laws(text):
    """→ ([(법령명, 조, 항, 호)], 읽은 구간, [법령명 없는 조문 인용])."""
    refs, spans = [], []
    for m in LAWREF.finditer(text):
        refs.append((m.start(), (m.group(1).replace("「", "").replace("」", "").strip(), m.group(2), m.group(3) or "", m.group(4) or ""))); spans.append(m.span())
    unknown = []
    for m in JO.finditer(text):
        if any(a <= m.start() < b for a, b in spans): continue
        prev = max((s for s in spans if s[1] <= m.start()), key=lambda s: s[1], default=None)
        owner = next((r for st, r in refs if prev and st == prev[0]), None)
        if prev and owner and CHAIN.match(text[prev[1]:m.start()]):
            refs.append((m.start(), (owner[0], m.group(1), m.group(2) or "", m.group(3) or ""))); spans.append((prev[0], m.end()))
            refs.sort(key=lambda x: x[0])
            continue
        words = text[max(0, m.start() - 20):m.start()].split()[-2:]
        while words and re.search(r"\d조", words[0]): words = words[1:]   # 앞 인용('제5조와')은 빼고 바로 앞 말만
        unknown.append(" ".join(words + [m.group(0)]))
    refs.sort(key=lambda x: x[0])
    return list(dict.fromkeys(r for _, r in refs)), spans, unknown


def _hang_no(h):
    if not h: return None
    if law.hang_num(h): return f"제{law.hang_num(h)}항"
    return h


def _locate(body, art, hang, ho, *, article_level_item):
    """조 본문에서 실제로 찾은 조·항·호 위치와 찾지 못한 단위의 라벨을 돌려준다."""
    hang = _hang_no(hang)
    location = art
    scope = body
    if hang:
        scope = law._pick_paragraph(body, hang)
        if not scope: return location, "항 없음"
        location = f"{art} {hang}"
    if ho:
        want = law._ho_tuple(ho)
        for ln in scope.split("\n"):
            if article_level_item and law._PARA_START.match(ln):
                break  # 항을 지정하지 않은 호 인용은 조 바로 아래의 호까지만 확인한다.
            m = law._HO_LINE.match(ln.lstrip())
            if m and (int(m.group(1)), int(m.group(2) or 0)) == want:
                return f"{location} {ho}", ""
        return location, "호 없음"
    return location, ""


def _fetch(name, art, as_of):
    try: return law.article(name.strip(), art, as_of)
    except Exception as e: return {"_exc": e}


def _check_law(ref, got):
    name, art, hang, ho = ref
    label = " ".join(x for x in (name, art, hang, ho) if x)
    e = got.get("_exc")
    if isinstance(e, law.NoKey): return {"인용": label, "결과": "미검증", "이유": "LAW_OC 없음"}
    if isinstance(e, net.Unreachable): return {"인용": label, "결과": "조회 실패", "이유": e.short, "_net": str(e)}
    if e is not None: return {"인용": label, "결과": "조회 실패", "이유": _mask_oc(str(e))[:80]}
    scope = got.get("확인 범위")
    has_source = "확인 범위" in got or "원문 위치" in got
    out = {"인용": label}
    if scope: out["반환 범위"] = scope
    if got.get("원문 위치"): out["링크"] = got["원문 위치"]
    if got.get("error"):
        if has_source and got.get("적용 시행일"):
            out["적용 시행일"] = got["적용 시행일"]
        return {**out, "결과": "법령명 미확인", "이유": _mask_oc(got["error"])}
    out["적용 시행일"] = got.get("적용 시행일")
    for k in ("법령명 안내", "법령명 경고"):
        if got.get(k): out[k] = got[k]
    norm, _ = law.normalize_article(art)
    if has_source and scope != f"{norm} 본문":
        return {**out, "결과": "확인 불가", "이유": f"{scope or '확인 범위 미제공'} — 기준일 조문 본문 미확인"}
    body = got.get("본문")
    if not body or body.startswith("조문 없음"):
        return {**out, "결과": "조문 없음"}
    location, why = _locate(body, norm, hang, ho, article_level_item=has_source and not hang)
    if has_source: out["위치"] = location
    out["결과"] = why or "확인"
    if why and has_source:
        missing = ho if why == "호 없음" else _hang_no(hang)
        out["이유"] = f"기준일 원문의 {location} 바로 아래에서 {missing} 확인 불가"
    elif why:
        out["이유"] = f"{art}는 있으나 {why.split()[0]}({' '.join(x for x in (hang, ho) if x)})이 기준일 시행본에 없음"
    return out


# 국가법령정보센터 2026.10.2. 시행본 조 제목. 가지조문은 별개의 조문이다.
_PROCEDURE_ARTICLES = {
    "국세기본법": {
        "제4조": "기간의 계산",
        "제5조": "기한의 특례",
        "제5조의2": "우편신고 및 전자신고",
        "제6조": "천재 등으로 인한 기한의 연장",
        # 삭제 전 시행본의 절차도 구분한다. 법률 제7008호·제8139호 부칙 제2조.
        "제6조의2": "납부기한 연장의 취소",
        "제7조": "송달지연으로 인한 납부기한의 연장",
        "제8조": "서류의 송달",
        "제9조": "송달받을 장소의 신고",
        "제10조": "서류 송달의 방법",
        "제11조": "공시송달",
        "제12조": "송달의 효력 발생",
        "제45조의2": "경정 등의 청구",
        "제55조": "불복",
        "제55조의2": "국제거래가격에 대한 과세의 조정절차 등 진행 시 기간 계산의 특례",
        "제56조": "다른 법률과의 관계",
        "제57조": "심사청구 등이 집행에 미치는 효력",
        "제58조": "관계 서류의 열람 및 의견진술권",
        "제59조": "대리인",
        "제59조의2": "국선대리인",
        "제60조": "불복 방법의 통지",
        "제60조의2": "정보통신망을 이용한 불복청구",
        "제61조": "청구기간",
        "제62조": "청구 절차",
        "제63조": "청구서의 보정",
        "제63조의2": "증거서류 또는 증거물",
        "제64조": "결정 절차",
        "제65조": "결정",
        "제65조의2": "결정의 경정",
        "제65조의3": "불고불리ㆍ불이익변경 금지",
        "제66조": "이의신청",
        "제66조의2": "국세심사위원회",
        "제67조": "조세심판원",
        "제68조": "청구기간",
        "제69조": "청구 절차",
        "제70조": "종전 불복 절차(법률 제5579호 부칙 제5조의 적용례)",
        "제71조": "증거서류 또는 증거물",
        "제72조": "조세심판관회의",
        "제73조": "조세심판관의 제척과 회피",
        "제74조": "담당 조세심판관의 기피",
        "제74조의2": "심판조사관의 제척ㆍ회피 및 기피",
        "제75조": "사건의 병합과 분리",
        "제76조": "질문검사권",
        "제77조": "사실 판단",
        "제78조": "결정 절차",
        "제79조": "불고불리, 불이익변경금지",
        "제80조": "결정의 효력",
        "제80조의2": "심사청구에 관한 규정의 준용",
        "제81조": "항고소송 제기사건의 통지",
        "제81조의15": "과세전적부심사",
    },
    "지방세기본법": {
        "제23조": "기간의 계산",
        "제24조": "기한의 특례",
        "제25조": "우편신고 및 전자신고",
        "제26조": "천재지변 등으로 인한 기한의 연장",
        "제27조": "납부기한 연장의 취소",
        "제28조": "서류의 송달",
        "제29조": "송달받을 장소의 신고",
        "제30조": "서류송달의 방법",
        "제31조": "송달지연으로 인한 납부기한의 연장",
        "제32조": "송달의 효력 발생",
        "제33조": "공시송달",
        "제50조": "경정 등의 청구",
        "제88조": "과세전적부심사",
        "제89조": "청구대상",
        "제90조": "이의신청",
        "제91조": "심판청구",
        "제92조": "관계 서류의 열람 및 의견진술권",
        "제93조": "이의신청의 대리인",
        "제93조의2": "지방자치단체 선정 대리인",
        "제94조": "청구기한의 연장 등",
        "제95조": "보정요구",
        "제96조": "결정 등",
        "제97조": "결정의 경정",
        "제98조": "다른 법률과의 관계",
        "제99조": "청구의 효력 등",
        "제100조": "이의신청 및 심판청구에 관한 「국세기본법」의 준용",
    },
}


def _procedural(ref):
    name, article = ref[:2]
    return article in _PROCEDURE_ARTICLES.get(name, {})


def verify(text, as_of="", procedure_as_of=""):
    text = text or ""
    _, numbers = _docs(text)
    doc_spans = {}
    for (start, end), raw in numbers.items():
        date = _AFTER_NUMBER.match(text, end)
        signed = _DATE.search(text, start, end) if COURT.fullmatch(raw) else None
        prefix = _BEFORE_RULING.search(text, max(0, start - 40), start) if RULING.fullmatch(raw) else None
        if signed:
            day = _date_key(signed[0])
        elif date:
            day = _date_key(date[1])
        else:
            day = _date_key(prefix[1]) if prefix else ""
        doc_spans[prefix.start() if prefix else start, date.end() if date else end] = (raw, day)
    docs = list(dict.fromkeys(doc_spans[pos] for pos in sorted(doc_spans)))
    laws, law_spans, unknown_jo = _laws(text)
    contexts = _doc_contexts(text, doc_spans)

    # 번호를 못 읽은 판결·결정 언급(법원·심판 이름 뒤 40자 안에 숫자, 읽은 구간 밖)
    unparsed = []
    taken = [*doc_spans, *law_spans]
    for m in DOC_FRAGMENT.finditer(text):
        if any(a < m.end() and m.start() < b for a, b in taken): continue
        taken.append(m.span())
        unparsed.append({"인용": m[0], "결과": "형식 미인식", "이유": "문서번호를 못 읽음 — 원문의 부서명과 번호를 확인하세요"})
    for m in CUE.finditer(text):
        if any(a <= m.start() < b for a, b in taken): continue
        nxt = min([a for a, _ in [*doc_spans, *law_spans] if a >= m.end()] + [m.end() + 40])
        tail = re.split(r"[\n。;]|(?<=[가-힣])\.(?:\s|$)", text[m.end():nxt])[0]
        if not re.search(r"\d", tail): continue
        seg = (m.group(0) + tail).strip()
        cut = re.search(r"(판결|결정)", seg)
        seg = seg[:cut.end()] if cut else seg
        unparsed.append({"인용": seg, "결과": "형식 미인식", "이유": "문서번호(사건번호)를 읽지 못함 — 번호를 '대법원 2016두59188'·'조심 2015전1925'처럼 적어 다시 검증"})
        taken.append((m.start(), m.end() + len(tail)))
    for s in dict.fromkeys(unknown_jo):
        unparsed.append({"인용": s, "결과": "형식 미인식", "이유": "법령명이 없거나 줄임말('같은 법'·'영' 등)이라 조문을 특정하지 못함 — 정식 법령명을 붙여 다시 검증"})

    in_scope = [r for r in laws[:MAX] if _TAX_LAW.fullmatch(r[0])]
    days = {r: (procedure_as_of if procedure_as_of and _procedural(r) else as_of) for r in in_scope}
    mixed = len({_procedural(r) for r in laws if _TAX_LAW.fullmatch(r[0])}) > 1

    with ThreadPoolExecutor(4) as ex:   # net.submit: 작업 스레드에도 시간 예산을 넘김
        d = [f.result() for f in [net.submit(ex, _check_doc, x[0], contexts[x], x[1]) for x in docs[:MAX]]]
        # 같은 법령·같은 조는 한 번만 받는다 — 연혁 목록(법령마다 여러 쪽)을 인용마다 동시에 다시 받던 문제
        names = list(dict.fromkeys(r[0].strip() for r in in_scope))
        try: [f.result() for f in [net.submit(ex, law._versions, x) for x in names]]
        except Exception: pass   # 오류는 아래 조문 조회에서 인용별로 보고
        uniq = list(dict.fromkeys((r[0], r[1], days[r]) for r in in_scope))
        got = dict(zip(uniq, [f.result() for f in [net.submit(ex, _fetch, *key) for key in uniq]]))
    l = []
    for r in laws[:MAX]:
        if r not in days:
            l.append({"인용": " ".join(filter(None, r)), "결과": "검증 범위 밖 법령", "이유": "세법 조문 검증 범위에 포함되지 않는 법령"})
            continue
        row = _check_law(r, got[(r[0], r[1], days[r])])
        if mixed or procedure_as_of:
            row.update({"기준일": days[r], "기준일 구분": "절차" if _procedural(r) else "기본"})
        l.append(row)

    items = d + l + unparsed
    # 사이트 연결 실패는 인용마다 짧게, 무엇을 할지는 한 번만
    net_msgs = list(dict.fromkeys(x.pop("_net") for x in d + l if "_net" in x))
    ok = sum(1 for x in items if x["결과"] == "확인")
    nv = sum(1 for x in items if x["결과"] == "미검증")
    out = {"문서번호": d, "조문": l}
    if unparsed: out["형식 미인식"] = unparsed
    s = f"문서 {len(d)}건·조문 {len(l)}건·형식 미인식 {len(unparsed)}건 중 확인 안 된 것 {len(items) - ok}건"
    if nv: s += f"(미검증 {nv}건 — LAW_OC 없음)"
    if not items and text.strip(): s = "인용(문서번호·조문)을 하나도 찾지 못함 — 확인된 것 없음"
    out["요약"] = s
    skipped = max(0, len(docs) - MAX) + max(0, len(laws) - MAX)
    if skipped: out["생략"] = f"상한({MAX}건/종류) 초과로 {skipped}건 확인 안 함 — 나눠서 다시 검증"
    if net_msgs: out["연결 안내"] = " / ".join(net_msgs)
    out["주의"] = "확인은 '존재'만 뜻함 — 인용한 내용이 그 문서·조문의 내용과 맞는지는 본문으로 확인"
    if mixed and not procedure_as_of:
        out["주의"] += ". 실체·절차 조문이 섞여 같은 기준일로 대조했습니다. 청구일이 다르면 procedure_as_of에 입력하세요."
    return out
