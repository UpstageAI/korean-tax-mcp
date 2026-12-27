"""일반 세무 메모의 대표용 한 장 — build_tax_memo(audience=...)에 payment_review 없이 부를 때. Claude 작성(2026-12-25).

세무사용은 지금의 메모 그대로다(근거·적용·각주). 대표용은 같은 구조(structure)의 같은 항목에서 뽑는다 — 결론, 핵심, 지금까지의 처리(검토 결과가 있을 때), 금액(결론 아래 숫자 표, 없으면 합계 행), 할 일, 확인할 것, 확인하지 못한 것.
조문·각주·근거 문단은 싣지 않는다. 서버는 글을 새로 쓰지 않는다: 쉬운 말이 필요하면 호출자가 항목마다 `plain`을 주고, 서버는
plain의 금액·비율이 그 항목의 원문에 있는 값인지 대조한다(없으면 파일을 만들지 않는다).
"""
import re

from .errors import input_error
from . import memo_docx
from . import payment_memo as P
from . import tax_memo as M

TITLE = "메모 — 대표용(한 장)"
_NUM = re.compile(r"\d+(?:,\d{3})*(?:\.\d+)?")
_SMALL = {"천": 1000, "백": 100, "십": 10}
_BIG = {"조": 10**12, "억": 10**8, "만": 10**4}
_WON = r"원|\s원(?!금|천|가|칙|본|래|자|장|고)"          # '1억 원'은 단위, '1억 원금'은 아니다
_UNIT = re.compile(rf"({_WON}|\s?(?:%p|%|퍼센트|개월)|(?:일|년|월|명|건|회|배|세|주)|\s(?:일|년|월|명|건|회|배|세|주)(?![가-힣]))")          # '1억 세금'의 '세'는 단위가 아니다
_ARTICLE = re.compile(r"(?:(?<![가-힣])|(?<=[법령칙조항호목]))제\s*\d+\s*(?:조|항|호|장|절|관)(?:의\s*\d+)?")          # '세액공제 1조원'의 '제 1조'는 조문이 아니다
MOVES = ("", "확인하지 못한 것의 내용(세무사용 '한계와 미확인 사항')", "우선순위가 '보통'인 확인 사항(세무사용 '위험과 확인할 점')")
PLAIN_HELP = "그 항목에 plain(쉬운 말 한 문장)을 넣으면 대표용에만 그 문장을 씁니다"


def _raw(structure, key):
    """normalize가 남긴 항목과 같은 순서의 원래 항목 — 빈 문자열 항목은 normalize처럼 뺀다."""
    items = structure.get(key)
    return [it for it in (items if isinstance(items, list) else []) if isinstance(it, dict) or M._s(it)]


def _plain(raw):
    return M._s(raw.get("plain")) if isinstance(raw, dict) else ""


def _scale(text, i, table):
    """i에 있는 자릿수 글자(천·백·십 또는 조·억·만) → (배수, 끝). 한 칸 띄었으면 뒤에 다른 낱말이 이어지지 않을 때만('10 만료'의 '만'은 아니다)."""
    k = i + (text[i:i + 1] == " ")
    if text[k:k + 1] not in table or not text[k:k + 1] or (k > i and re.match(r"[가-힣]", text[k + 1:k + 2]) and text[k + 1] not in "원조억만"):
        return None
    return table[text[k]], k + 1


def _small(text, i):
    """i에서 시작하는 만 미만의 수('2천5백', '3천500', '330,000') → (값, 끝) 또는 None."""
    total, last, end = 0.0, None, i
    while True:
        j = end + (last is not None and text[end:end + 1] == " ")
        m = _NUM.match(text, j)
        if not m:
            break
        value, scale = float(m.group().replace(",", "")), _scale(text, m.end(), _SMALL)
        if scale and (last is None or scale[0] < last):
            total, last, end = total + value * scale[0], scale[0], scale[1]
            continue
        if last is None:
            return value, m.end()
        if not scale and value < last and (j == end or re.match(_WON, text[m.end():]) or _scale(text, m.end(), _BIG)):          # '3천500'·'3천 500원'·'3천 500만'은 한 수, '3천 10%'는 두 수
            total, end = total + value, m.end()
        break
    return (total, end) if last is not None else None


def _amount(text, i):
    """i에서 시작하는 수('1억 2천5백만', '1조 2,000억') → (값, 끝)."""
    total, last, end = 0.0, None, i
    while True:
        j = end + (last is not None and text[end:end + 1] == " ")
        got = _small(text, j)
        if not got:
            break
        value, stop = got
        scale = _scale(text, stop, _BIG)
        if scale and (last is None or scale[0] < last):
            total, last, end = total + value * scale[0], scale[0], scale[1]
            continue
        if last is None:
            return value, stop
        if not scale and value < last and (j == end or re.match(_WON, text[stop:])):          # '1억 500원'은 한 수, '1억 10%'·'1억 2억'은 두 수
            total, end = total + value, stop
        break
    return total, end


def _numbers(text):
    """글에 나온 수 → {(값, 단위)}. '3천만원'·'30,000,000원'은 같은 값, '1억 2천5백만원'은 한 수로 읽는다. 단위가 다르면(3%·3원·3일) 다른 수다.
    조·항·호 번호는 금액이나 수량이 아니므로 뺀다."""
    text, out, i = re.sub(r"\s", " ", _ARTICLE.sub(" | ", text)), set(), 0
    while m := _NUM.search(text, i):
        value, i = _amount(text, m.start())
        unit = _UNIT.match(text, i)
        i = unit.end() if unit else i
        minus = re.search(r"(?:[△▲] ?|(?<![\w)])[-−])$", text[:m.start()])
        name = unit.group().strip() if unit else ""
        out.add((round(-value if minus else value, 6), "%" if name == "퍼센트" else name))
    return out


def _missing(plain, *sources):
    """plain에만 있는 수 — 단위 없이 적은 원문 숫자(계산 표의 금액 등)는 금액으로 볼 수 있다. 원문 칸은 이어 붙이지 않고 따로 읽는다."""
    have = set().union(*(_numbers(x) for x in sources))
    return sorted(f"{v:,.10g}{u}" for v, u in _numbers(plain) if (v, u) not in have and not (u in ("원", "") and ((v, "") in have or (v, "원") in have)))


def owner(s, structure):
    """정리한 구조 → (대표용 자료, 오류, 경고)."""
    errors, warnings = [], []

    def say(where, raw, *source):
        """대표용에 실을 한 문장 — plain이 있으면 숫자를 원문과 대조해 쓰고, 없으면 원문(각주 표시를 뺌)."""
        original, mine = M.plain(source[0]), M.plain(_plain(raw))
        extra = _missing(mine, *(M.plain(x) for x in source))
        if extra:
            errors.append(f"{where}.plain의 숫자 {extra}가 같은 항목의 원문에 없음 — 두 벌의 숫자가 어긋납니다")
        text = mine or original
        if P._CITE.search(text):
            warnings.append(f"대표용 {where}에 조문·규정 이름이 있음: '{text[:30]}…' — {PLAIN_HELP}")
        hit = [w for w in P.JARGON if w in text]
        if hit:
            warnings.append(f"대표용 {where}에 세무 용어 {hit}: '{text[:30]}…' — {PLAIN_HELP}")
        return text

    sa, raw_sa = s["short_answer"], structure.get("short_answer")
    raw_cond = {"plain": raw_sa.get("conditions_plain")} if isinstance(raw_sa, dict) else None
    o = {"결론": say("short_answer", raw_sa, sa["answer"], sa["conditions"]),
         "조건": say("short_answer.conditions", raw_cond, sa["conditions"], sa["answer"]) if sa["conditions"] else ""}          # 결론의 조건은 plain을 줘도 빼지 않는다
    o["핵심"] = [say(f"summary[{n}]", raw, it["conclusion"], it["basis"]) for n, (it, raw) in enumerate(zip(s["summary"], _raw(structure, "summary")), 1)]
    calc = s["calculation"] or {"rows": [], "scenarios": [], "currency": ""}
    unit = calc["currency"] if calc["currency"] in ("원", "") else f" {calc['currency']}"
    money = lambda x: x + (unit or "원") if re.fullmatch(r"[-−△]?\s?\d[\d,]*(?:\.\d+)?", x or "") else x          # 숫자만 있을 때만 단위를 붙인다(₩·$·— 는 그대로)
    o["금액"] = [{"항목": M.plain(r["item"]), "금액": money(M.plain(r["amount"]))} for r in calc["rows"] if r["role"] == "total"]
    for sc in calc["scenarios"]:
        o["금액"] += [{"항목": f"{M.plain(sc['title'])} — {M.plain(r['item'])}", "금액": money(M.plain(r["amount"]))} for r in sc["rows"] if r["role"] == "total"]
    kf = s["key_figures"]
    o["금액 표"] = {"열": [M.plain(c) + (" (권고)" if kf["recommended"] and c == kf["recommended"] else "") for c in kf["columns"]],
                "행": [[M.plain(c) for c in r["cells"]] for r in kf["rows"]], "주의": M.plain(kf["note"])} if kf else None
    rv, raw_rv = s["review"], structure.get("review")
    o["지금까지의 처리"] = None
    if rv:
        raws = [it for it in (raw_rv.get("findings") or []) if isinstance(it, dict)]
        o["지금까지의 처리"] = {"판단": say("review", raw_rv, rv["verdict"]),
                          "발견": [{"내용": say(f"review.findings[{n}]", raw, it["finding"], it["detail"], it["amount"], it["action"]), "금액": M.plain(it["amount"]), "고칠 일": say(f"review.findings[{n}].action", {"plain": raw.get("action_plain")}, it["action"], it["amount"], it["detail"]) if it["action"] else ""}
                                 for n, (it, raw) in enumerate(zip(rv["findings"], raws), 1)]}
    key = "action_list" if s["action_list"] else "next_steps"
    o["지금 할 일"] = [{"할 일": say(f"{key}[{n}]", raw, it["action"], it["deadline"]), "담당": M.plain(it["owner"]), "기한": M.plain(it["deadline"])}
                   for n, (it, raw) in enumerate(zip(s[key], _raw(structure, key)), 1)]
    order = M.PRIORITIES["ko"]
    o["확인할 것"] = [{"확인": say(f"risks[{n}]", raw, it["check"] or it["point"], it["point"], it["why"]), "사항": say(f"risks[{n}].point", None, it["point"]) if not _plain(raw) and it["check"] else "", "우선순위": it["priority"]}
                  for n, (it, raw) in enumerate(zip(s["risks"], _raw(structure, "risks")), 1)]
    o["확인할 것"].sort(key=lambda x: order.index(x["우선순위"]) if x["우선순위"] in order else len(order))
    lim = s["limitations"] or {"text": "", "items": []}
    o["확인하지 못한 것"] = [M.plain(x) for x in ([lim["text"]] if lim["text"] else []) + lim["items"]]
    return o, errors, warnings


def moved(o, level):
    """level에서 실제로 세무사용에만 남긴 것."""
    return [m for n, m in enumerate(MOVES[:level + 1]) if (n == 1 and o["확인하지 못한 것"]) or (n == 2 and any(x["우선순위"] == M.PRIORITIES["ko"][2] for x in o["확인할 것"]))]


def sections(o, level=0):
    def table(columns, rows, weights):
        return {"title": "", "note": "", "recommended": "", "columns": columns, "rows": rows, "weights": weights}
    out = [{"h": "결론", "paras": ["**" + o["결론"] + "**" + (" " + o["조건"] if o["조건"] else "")]}]
    if o["핵심"]:
        out.append({"h": "핵심", "bullets": o["핵심"]})
    rv = o["지금까지의 처리"]
    if rv:
        out.append({"h": "지금까지의 처리", "paras": ["**" + rv["판단"] + "**"] if rv["판단"] else [],
                    **({"table": table(["발견한 것", "금액", "고칠 일"], [P._cells(f["내용"], f["금액"] or "—", f["고칠 일"] or "—") for f in rv["발견"]], [42, 20, 38])} if rv["발견"] else {})})
    if o["금액 표"]:
        n = len(o["금액 표"]["열"])
        t = table(o["금액 표"]["열"], [P._cells(*r) for r in o["금액 표"]["행"]], [40] + [60 // max(n - 1, 1)] * (n - 1))
        t["note"] = o["금액 표"]["주의"]
        out.append({"h": "금액", "table": t})
    elif o["금액"]:
        out.append({"h": "금액", "table": table(["항목", "금액"], [P._cells(m["항목"], m["금액"]) for m in o["금액"]], [66, 34])})
    if o["지금 할 일"]:
        out.append({"h": "지금 할 일", "table": table(["할 일", "담당", "기한"], [P._cells(t["할 일"], t["담당"], t["기한"]) for t in o["지금 할 일"]], [64, 18, 18])})
    low = M.PRIORITIES["ko"][2]
    checks = [x for x in o["확인할 것"] if level < 2 or x["우선순위"] != low]
    if checks:
        out.append({"h": "확인해 주실 것", "table": table(["확인할 것", "우선순위"], [P._cells((x["사항"] + ": " if x["사항"] and x["사항"] != x["확인"] else "") + x["확인"], x["우선순위"]) for x in checks], [84, 16])})
    if o["확인하지 못한 것"]:
        n = len(o["확인하지 못한 것"])
        out.append({"h": f"확인하지 못한 것({n}건)", "bullets": o["확인하지 못한 것"]} if level < 1 else
                   {"h": f"확인하지 못한 것({n}건)", "paras": ["내용은 세무사용 메모의 '한계와 미확인 사항'에 있습니다."]})
    if moved(o, level):
        out.append({"h": "세무사용 메모에만 있는 것", "paras": ["한 장에 맞추려고 뺐습니다: " + ", ".join(moved(o, level)) + "."]})
    out.append({"h": "근거", "paras": ["근거 조문·해석과 계산 과정은 세무사용 메모에 있습니다."]})
    return out


def build(structure, output_dir=".", filename=None, lang="", check_only=False, target_pages=0, audience="both"):
    if audience not in P.AUDIENCES:
        return input_error(f"audience는 {' | '.join(P.AUDIENCES)}")
    structure = M._as_structure(structure)
    lang, s, errors, warnings = M.check(structure, lang, target_pages)
    if lang != "ko":
        return input_error("대표용(audience)은 국문 메모만 만듭니다 — audience 없이 부르면 영문 메모를 지금처럼 만듭니다 / owner version is Korean only; call without audience for an English memo")
    out = {"path": "", "ok": False, "lang": lang, "errors": list(errors), "warnings": list(warnings)}
    if s.get("length"): out["length"] = s["length"]
    if not errors and audience != "adviser":
        o, bad, notes = owner(s, structure)
        out["errors"] += bad
        out["warnings"] += notes
    if out["errors"]:
        out["next"] = "오류를 고쳐 다시 호출 — 파일을 만들지 않았음"
        return out
    owner_doc = None
    if audience != "adviser":
        for level in range(len(MOVES)):
            owner_doc = {"lang": "ko", "head": s["head"], "footnotes": [], "notice": s["notice"] or P.NOTICE, "english": None, "title": TITLE, "sections": sections(o, level)}
            pages = P.page_estimate(owner_doc)
            if pages <= P.OWNER_PAGES: break
        out["대표용"] = o
        out["대표용 글"] = P.as_text(TITLE, owner_doc["sections"])
        out["대표용 분량"] = {"어림 쪽수": pages, "세무사용으로 넘긴 것": moved(o, level)}
        if pages > P.OWNER_PAGES:
            out["warnings"].append(f"대표용이 한 장을 넘을 수 있습니다(어림 {pages}쪽) — plain으로 문장을 줄입니다")
    out["ok"] = not out["warnings"]
    if check_only:
        out["next"] = "경고를 고친 뒤 check_only 없이 호출" if out["warnings"] else "check_only 없이 호출해 파일 생성"
        return out
    base = M._target(s, output_dir, filename)
    out["paths"] = {}
    if audience != "owner":
        out["paths"]["세무사용"] = str(P._write(s, base.with_stem(f"{base.stem}_세무사용"), memo_docx.Doc))
    if audience != "adviser":
        out["paths"]["대표용"] = str(P._write(owner_doc, base.with_stem(f"{base.stem}_대표용"), memo_docx.OnePage))
    out["path"] = next(iter(out["paths"].values()))
    out["next"] = ("경고를 고쳐 다시 만든 뒤 전달" if out["warnings"] else
                   "paths의 .docx를 그대로 전달(직접 다시 만들지 않음) — 두 벌은 같은 구조에서 나왔고 대표용의 숫자는 원문과 대조했습니다. 각주의 문서번호·조문은 verify_citations로 확인")
    return out
