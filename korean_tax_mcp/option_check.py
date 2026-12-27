"""보기·진술을 조문 원문과 대조하는 도구(verify_statement, judge_options)의 몸통.

도구 이름·인자 설명·안내문은 server.py에 있고, 여기에는 계산만 있다.
"""
from .errors import err as _err, input_error, lookup_error
from ._law_host import law_value_error
import re

from pydantic import BaseModel, ConfigDict, Field

from . import _mask_oc, claims, law, net


def verify_statement(statement, law_name, article, as_of='', paragraph=''):
    try: ef = law.as_of_or_today(as_of)
    except ValueError as e: return input_error(_mask_oc(str(e)))
    try:
        norm, hang = law.normalize_article(article)
        units = law._full_units(law_name, ef)
        filtered = [u for u in units if u[0] == norm]
        if not paragraph and hang:
            paragraph = law.article_scope(article) or hang
        if paragraph:
            scope = law._호_목록_파싱(paragraph)
            if scope:
                scope_hang, items = scope
                circled = law.hang_circled(int(re.search(r"\d+", scope_hang)[0])) if scope_hang else None

                def selected(unit):
                    number = law._ho_tuple(unit[2])
                    return (circled in (None, unit[1]) and number is not None
                            and any(item[1] <= number <= item[-1] for item in items))

                filtered = [u for u in filtered if selected(u)]
            pn = law._normalize_paragraph_spec(paragraph)
            if not scope and pn:
                def _circled(항):
                    """'제2항' → '②'. 해석 불가면 None."""
                    if not 항: return None
                    m = re.match(r"제(\d+)항", 항)
                    return law.hang_circled(int(m.group(1))) if m else None

                def _ho_num(호):
                    """'제2호' → '2'. 없으면 None."""
                    if not 호: return None
                    m = re.match(r"제(\d+)호", 호)
                    return m.group(1) if m else None

                def _match(u, 항_c, 호_n):
                    """u[1](항 circled/'')이 항_c와 맞고, u[2](호 '2.'/'')가 호_n과 맞으면 True."""
                    if 항_c is not None and (not u[1] or u[1] != 항_c):
                        return False
                    if 호_n is not None and (not u[2] or u[2].rstrip(".") != 호_n):
                        return False
                    return True

                if pn[2]:  # 여러 항 (None, None, ["제2항", "제3항"])
                    circled_list = [_circled(h) for h in pn[2]]
                    filtered = [u for u in filtered if any(_match(u, c, _ho_num(pn[1])) for c in circled_list)]
                else:
                    항_c = _circled(pn[0])
                    호_n = _ho_num(pn[1])
                    filtered = [u for u in filtered if _match(u, 항_c, 호_n)]
        if not filtered:
            return input_error(f"{norm} 조문 단위를 {ef} 시행본에서 찾지 못함")
        r = claims.compare(statement, filtered)
        r["법령"] = law_name
        r["조"] = norm
        r["시행본"] = ef
        r["주의"] = "글자 대조 결과 — 법적 판단은 원문으로 확인"
        return r
    except ValueError as e:
        return law_value_error(e)
    except law.NoKey as e:
        return lookup_error(_mask_oc(str(e)))
    except Exception as e: return _err(e)


def _split_options(text):
    """보기 번호(①~⑤, ㄱ.~ㅁ., 1.~5.)가 든 문장 하나를 [{"id","text"}]로 분리. 번호가 없으면 문장 하나로."""
    parts = re.split(r"(?=[①②③④⑤])|(?=(?:^|\s)[ㄱㄴㄷㄹㅁ]\.\s)|(?=(?:^|\s)[1-5]\.\s)", text.strip())
    out = []
    for p in parts:
        p = p.strip()
        if not p: continue
        m = re.match(r"^([①②③④⑤]|[ㄱㄴㄷㄹㅁ]\.|[1-5]\.)\s*(.*)$", p, re.S)
        if m: out.append({"id": m.group(1).rstrip("."), "text": m.group(2).strip()})
        else: out.append({"id": law.hang_circled(len(out) + 1) if len(out) < 5 else str(len(out) + 1), "text": p})
    return out


class OptionReference(BaseModel):
    model_config = ConfigDict(extra="forbid", str_strip_whitespace=True)

    law_name: str = Field(min_length=1)
    article: str = Field(pattern=r"^제[0-9]+조(?:의[0-9]+)?(?:\s*제[0-9]+항)?(?:\s*제[0-9]+호(?:의[0-9]+)?)?$")


def _option_evidence(stmts, references, as_of):
    versions = {}
    excerpts = {}
    rows = []
    for stmt in stmts:
        evidence = []
        missing = []
        remaining = 12000
        refs = references.get(stmt["id"], [])
        for ref in refs:
            name, article = ref.law_name, ref.article
            key = law._name_key(name)
            if key not in versions:
                try:
                    versions[key] = law.evidence_version(name, as_of)
                except (OSError, RuntimeError, ValueError, TypeError, KeyError, AttributeError):
                    versions[key] = None
            version = versions[key]
            if version:
                source, units = version
                if (key, article) not in excerpts:
                    excerpts[key, article] = law.evidence_excerpt(units, article)
                excerpt = excerpts[key, article]
                if excerpt:
                    excerpt_length = len(excerpt)
                    if excerpt_length <= remaining:
                        evidence.append({**source, "위치": article, "원문": excerpt})
                        remaining -= excerpt_length
                    else:
                        missing.append({**ref.model_dump(), "사유": "잘림"})
                    continue
            missing.append(ref.model_dump())
        rows.append({
            **stmt, "판정": None,
            "상태": "원문 미확인" if missing or not refs else "원문 확인",
            "근거": evidence, "미확인 참조": missing,
        })
    return {
        "mode": "evidence",
        "기준일": as_of,
        "보기별": rows,
        "final_checklist": [
            "각 진술을 원문 문장과 대조해 맞음·다름·판단 불가로 구분한다.",
            "인용할 조문이 기준일에 적용되는 시행본인지 확인한다.",
            "단서와 예외가 해당 진술에도 적용되는지 확인한다.",
            "근거 문장과 조·항·호를 함께 인용한다. 원문 미확인 진술은 근거를 다시 찾고 판단을 보류한다.",
        ],
    }


def judge_options(statements, law_name='', articles=None, as_of='', also_decree=None, check_options=None, selected_answer=None, answer_target=None, *, mode='auto', references=None):
    if not statements: return input_error("statements 필요")
    if isinstance(statements, str):                       # ①②③④⑤ / ㄱ.ㄴ.ㄷ.ㄹ. / 1. 2. 로 이어 붙인 문장 하나 → 분리 (보기를 통째로 넘긴 경우)
        statements = _split_options(statements)
    if mode == "evidence":
        if as_of is None or not str(as_of).strip():
            return input_error("원문 모드에는 as_of(기준일)가 필요합니다")
        if law_name or any(arg is not None for arg in (articles, also_decree, check_options, selected_answer, answer_target)):
            return input_error("원문 모드에는 references를 사용하고 자동 대조 인자는 생략하세요")
    else:
        if not law_name or not articles or len(articles) > 5:
            return input_error("자동 대조에는 law_name과 articles 1~5개가 필요합니다")
        if references is not None:
            return input_error("references는 원문 모드에서 사용하세요")
    try: ef = law.as_of_or_today(as_of)
    except ValueError as e: return input_error(_mask_oc(str(e)))

    # 보기를 {'id','text'} 형태로 정리 — 문자열 또는 {'text', 'id'?} dict만 허용, 그 외는 계산하지 않고 안내 (CodeSolar PR #11)
    bad = [i for i, s in enumerate(statements)
           if not (isinstance(s, str) and s.strip()) and not (isinstance(s, dict) and isinstance(s.get("text"), str) and s["text"].strip())]
    if bad: return input_error(f"statements 항목 {bad}: 문자열 또는 {{'id': 보기번호, 'text': 문장}} 형식이어야 함")
    ids = [law.hang_circled(i) if i <= 5 else str(i) for i in range(1, len(statements) + 1)]
    stmts = []
    for i, item in enumerate(statements):
        text = (item["text"] if isinstance(item, dict) else item).strip()
        label = item.get("id") if isinstance(item, dict) else None
        if mode == "evidence" and label is not None and (
            not isinstance(label, str) or not label or label.strip() != label
        ):
            return input_error(f"statements 항목 {i}: 공백으로 시작하거나 끝나지 않는 보기 id를 입력하세요")
        match = re.match(r"^([①-⑤]|[ㄱㄴㄷㄹㅁ]\.|[1-5]\.)\s*(.*)$", text, re.S)
        if match:
            label = label or match[1].rstrip(".")
            text = match[2].strip()
        if not text or re.fullmatch(r"[ㄱㄴㄷㄹㅁ]", text):
            return input_error(f"statements 항목 {i}: 보기 기호 뒤에 진술을 입력하세요")
        if mode == "evidence" and (
            not re.search(r"[^\W\d_]", text) or re.fullmatch(r"[ㄱ-ㅎ\W\d_]+", text)
        ):
            return input_error(f"statements 항목 {i}: 보기 기호 뒤에 진술을 입력하세요")
        stmts.append({"id": str(label or ids[i]), "text": text})

    if mode == "evidence":
        option_ids = {stmt["id"] for stmt in stmts}
        if not stmts or len(option_ids) != len(stmts):
            return input_error("원문 모드에는 서로 다른 보기 id가 필요합니다")
        if references is None or references.keys() - option_ids:
            return input_error("references에 등록된 보기 id만 사용하세요")
        try:
            refs = {key: [OptionReference.model_validate(ref) for ref in values]
                    for key, values in references.items()}
        except ValueError:
            return input_error("references의 각 참조에 law_name과 조·항·호 형식의 article을 입력하세요")
        return _option_evidence(stmts, refs, ef)

    selected_answer = (selected_answer or "").strip()
    answer_target = answer_target or "correct"
    if selected_answer and len({stmt["id"] for stmt in stmts}) != len(stmts):
        return input_error("최종 답 검증에는 서로 다른 보기 id가 필요합니다")

    norm_articles = []
    for a in articles:
        n, _ = law.normalize_article(a)
        if not n: return input_error(f"'{a}'는 조문 형식을 인식하지 못함")
        norm_articles.append(n)

    try:
        units_map: dict[str, list[claims.Unit]] = {}
        missing: list[str] = []
        partial = {}
        matched = []
        all_units = law._full_units(law_name, ef)
        for n in norm_articles:
            filtered = [u for u in all_units if u[0] == n]
            if not filtered:
                missing.append(n)
                continue
            units_map[f"{law_name} {n}"] = filtered
            matched.append(n)

        if also_decree:
            unique_articles = list(dict.fromkeys(matched))
            extras = []
            with net.budget(45):
                links = net.batch(lambda n: law.links(law_name, n, ef), unique_articles)
                for n, (linked, error) in zip(unique_articles, links):
                    if error is not None:
                        partial[f"{n} 위임 연결"] = _mask_oc(str(error))
                    else:
                        extras.extend([x for x in linked.get("하위", []) if x.get("확인") == "원문인용"][:3])
                names = list(dict.fromkeys(x["법령"] for x in extras))
                fetched = dict(zip(names, net.batch(lambda name: law._full_units(name, ef), names)))
            for x in extras:
                loi, jo = x["법령"], x["조"]
                ext_units, error = fetched[loi]
                if error is not None:
                    partial[loi] = _mask_oc(str(error))
                else:
                    filtered = [u for u in ext_units if u[0] == jo]
                    if filtered:
                        units_map.setdefault(f"{loi} {jo}", filtered)

        r = claims.judge(stmts, units_map, selected_answer, answer_target, bool(check_options))
        if not units_map:
            r["error"] = f"대조할 조 단위가 없음 — {ef} 시행본에서 찾지 못한 조: {missing}"
            if not (check_options or selected_answer):
                return r
        r["법령"] = law_name
        r["시행본"] = ef
        r["후보조"] = list(units_map.keys())
        if missing: r["없는조"] = missing
        if partial: r["부분 결과"] = partial
        return r
    except ValueError as e:
        return law_value_error(e)
    except law.NoKey as e:
        return lookup_error(_mask_oc(str(e)))
    except Exception as e:
        return _err(e)
