"""이전가격 비교대상 후보 기능 유사성 검토 — AI가 신호별 판정·이유·근거 문장을 채우고, 도구가 근거를 대조해 권고를 낸다. 사람은 승인·수정만.

Claude 작성(2026-11-17). 판정 신호와 판례는 data/tp_review_signals.json(판례 본문 판단 부분과 대조).
- 숫자 신호(광고·연구개발·특수관계·규모·수출·재고)는 숫자가 양쪽에 있으면 도구가 기준값으로 판정한다(관행 기본값, rules로 바꿈).
- 문장 신호(품목·거래단계·사업부문, 숫자가 없을 때의 광고·연구개발)는 모델이 판정한다 — Solar 설정이 있으면 Solar, 없으면 사용자 AI(host_ai).
- 모델이 낸 근거 문장은 입력 원문(후보 설명·매출 구성, 분석대상 입력 칸)과 대조한다. 원문 문장에 주어를 붙이거나 줄여 옮긴 것은 판정을 두고 확신도만 낮추고, 새로 쓴 문장·질문 문장·다른 후보 문장이면 판정을 '불명'으로 낮추며 모델의 원래 판정을 'AI 원래 판정'에 남긴다(지어낸 근거 차단).
- 권고(포함·사람 확인·제외 후보)는 신호 판정에서 규칙으로 정한다 — 핵심 신호(품목·거래단계·마케팅·연구개발) 둘 이상이 다르면 제외 후보, 하나라도 다르면 사람 확인.
"""

import contextvars
import json
import os

from ..errors import exception_kind, failure, input_error
from .. import _mask_oc, ntis as _ntis, related_share as _rel, solar
from ..settings import get_setting
from .candidates import (
    LAYER2 as LAYER2,
    LAYER5 as LAYER5,
    MACHINERY_COST_TO_SALES as MACHINERY_COST_TO_SALES,
    MAJOR as MAJOR,
    NO_MAJOR as NO_MAJOR,
    RISK_WORDS as RISK_WORDS,
    SEGMENT_WORDS as SEGMENT_WORDS,
    _R2_CHANNEL,
    _R4_EVID,
    _R4_OTHERS,
    _cand_mfg as _cand_mfg,
    _cand_text,
    _channel_text,
    _code_check,
    _funnel_pre,
    _missed,
    from_profile,
)
from .facts import (
    FACT_ITEMS as FACT_ITEMS,
    FACT_KEEP,
    FACT_TESTED,
    FACT_TESTED_ITEMS as FACT_TESTED_ITEMS,
    FACT_WHO as FACT_WHO,
    _fact_request,
    _fact_text,
    _mf_effective,
    _tested_text,
    _truthy,
    _verify_facts,
)
from .judgments import (
    QUOTE_COVER_MIN as QUOTE_COVER_MIN,
    QUOTE_FUZZY_MIN_LEN as QUOTE_FUZZY_MIN_LEN,
    QUOTE_NEAR_MIN as QUOTE_NEAR_MIN,
    TESTED_FLAG_KEYS as TESTED_FLAG_KEYS,
    TESTED_TEXT_KEYS as TESTED_TEXT_KEYS,
    _instruction,
    _prompt,
    _schema,
    _verify,
)
from .products import (
    CODE_CONFLICT as CODE_CONFLICT,
    PACKS,
    R1_GENERAL_RULE as R1_GENERAL_RULE,
    R1_NOT_FOUND as R1_NOT_FOUND,
    R1_NO_WORDS as R1_NO_WORDS,
    _P_SENT as _P_SENT,
    _cand_product as _cand_product,
    _cand_product_phrases as _cand_product_phrases,
    _code_rel as _code_rel,
    _drop_josa as _drop_josa,
    _pack_for,
)
from .recommendations import (
    BLOCK_JUDGE,
    BLOCK_KEY,
    BLOCK_NEED as BLOCK_NEED,
    BLOCK_NONE as BLOCK_NONE,
    BLOCK_TESTED as BLOCK_TESTED,
    BLOCK_UNREAD as BLOCK_UNREAD,
    MORE_INFO as MORE_INFO,
    R2_MARK_KEY,
    R2_MARK_NOTE as R2_MARK_NOTE,
    R2_UNCONFIRMED as R2_UNCONFIRMED,
    _blockers,
    _confidence,
    _group_checks,
    _more_info,
    _r2_marks,
    _r2_unconfirmed,
    _recommend,
)
from .related import (
    REL_AMBIG_NOTE as REL_AMBIG_NOTE,
    REL_ASK_KEY,
    REL_CHOICE_NOTE as REL_CHOICE_NOTE,
    REL_DIRS as REL_DIRS,
    REL_ITEMS as REL_ITEMS,
    REL_KEY,
    REL_NOITEM as REL_NOITEM,
    REL_NONE_STATED as REL_NONE_STATED,
    REL_OTHER as REL_OTHER,
    REL_OTHER_WORD as REL_OTHER_WORD,
    REL_PARTIAL as REL_PARTIAL,
    REL_UNITS as REL_UNITS,
    REL_ZERO_KEY as REL_ZERO_KEY,
    REL_ZERO_NOTE as REL_ZERO_NOTE,
    _REL_AMBIG as _REL_AMBIG,
    _rel_core as _rel_core,
    _rel_is_balance as _rel_is_balance,
    _rel_is_sales_purchase as _rel_is_sales_purchase,
    _rel_is_total as _rel_is_total,
    _rel_paren_dir as _rel_paren_dir,
    _rel_total,
    _related_ask,
    _related_facts,
    _related_out,
)
from .rules import (
    BASIS_FUNC as BASIS_FUNC,
    BASIS_STAGE as BASIS_STAGE,
    WORDS_BASIS as WORDS_BASIS,
    _fact_rules,
)
from .signals import (
    CONF as CONF,
    CORE as CORE,
    DEFAULT_RULES,
    FACT_QUOTE_MIN as FACT_QUOTE_MIN,
    FACT_SIGNALS as FACT_SIGNALS,
    MAX_CANDIDATES as MAX_CANDIDATES,
    REL_REVIVE as REL_REVIVE,
    SIGNALS,
    TEXT_SIGNALS as TEXT_SIGNALS,
    VERDICTS as VERDICTS,
    _DATA,
    _case_index,
    _cases_for,
    _model_targets,
    _norm as _norm,
    _num,
    _numeric,
    _r5 as _r5,
    _signals_for,
    _validate,
)


SOLAR_CHUNK = 3            # Solar 한 번에 판정할 후보 수 — 10개(문장 신호 60개)면 답이 1만 자를 넘어 JSON이 잘렸음(2026-11-17 실제 공시 46개)
SOLAR_MAX_TOKENS = 6000
SIGNAL_GROUPS = (("R1", "R2", "R3", "R4"), ("R8", "R12", "R15", "R16", "R17"))   # Solar에 따로 물을 신호 묶음(핵심 / 나머지)


# 모델 추출(신호별 판정 초안·이유·근거 문장)은 한 번 뽑아 저장해 두고 같은 입력에는 다시 쓴다(2026-12-25) — 온도 0이어도 다시 부르면 100곳 중 10곳이 갈렸음.
# 저장하는 것은 모델이 낸 그대로이고, 근거 문장 대조·불명으로 낮추기·원문 낱말 규칙·권고는 저장분에 코드가 매번 다시 적용한다(같음·다름의 마지막 결정은 코드).
FACTS_VERSION = "1"
FACTS_MAX = 20000


def _facts_on():
    return get_setting("KOREAN_TAX_MCP_TP_FACTS") != "0"


def _facts_path():
    return _ntis.CACHE / "tp_review_facts.json"


def _facts_load():
    try:
        with open(_facts_path(), encoding="utf-8") as f:
            d = json.load(f)
        return d if isinstance(d, dict) else {}
    except (OSError, ValueError):
        return {}


def _facts_save(d):
    try:
        p = _facts_path()
        p.parent.mkdir(parents=True, exist_ok=True)
        d = {**_facts_load(), **d}                       # 그 사이 다른 실행이 저장한 것도 살림 — 합친 다음에 상한으로 자름
        if len(d) > FACTS_MAX:
            d = dict(list(d.items())[-FACTS_MAX:])
        tmp = p.with_suffix(f".{os.getpid()}.tmp")       # 동시에 도는 다른 실행과 임시 파일이 겹치지 않게
        tmp.write_text(json.dumps(d, ensure_ascii=False), encoding="utf-8")
        os.replace(tmp, p)
    except OSError:
        pass                                             # 저장을 못 해도 판정은 그대로 — 다음에 다시 뽑을 뿐


class _RunNo:
    """판정을 여러 번 받을 때(repeat)의 회차 — 회차마다 저장분을 따로 둠(0회차는 종전 열쇠 그대로).
    호출마다 따로 갖는 값(contextvars)이라 동시에 들어온 다른 호출의 회차와 섞이지 않는다(2026-12-25: 모듈 전역 값이면 다른 스레드가 바꾼 회차를 읽음)."""
    _v = contextvars.ContextVar("tp_review_run", default=0)

    def __getitem__(self, k):
        return self._v.get()

    def __setitem__(self, k, v):
        self._v.set(int(v))


_RUN = _RunNo()


def _fact_key(tested, c, sigs, group):
    import hashlib
    blob = json.dumps([FACTS_VERSION, solar.config()[2], *([f"run{_RUN['n']}"] if _RUN["n"] else []), {k: tested.get(k) for k in ("role", "limited_risk", "products", "channel", "description")},
                       c["name"], str(c.get("description", ""))[:1500], c.get("sales_lines", []), _channel_text(c), sorted(sigs), list(group),
                       _instruction(), _schema()],        # 지시문·판정 형식이 바뀌면 예전 저장분을 쓰지 않음
                      ensure_ascii=False, sort_keys=True, default=str)
    return hashlib.sha256(blob.encode("utf-8")).hexdigest()


def _mf_key(name, text):
    import hashlib
    return "mf:" + hashlib.sha256(json.dumps(["mf", FACTS_VERSION, name, text], ensure_ascii=False).encode("utf-8")).hexdigest()


def _model_facts(facts, tested, cand_by):
    """이번에 받은 사실(대조 통과분)을 저장분에 보태고, 후보별로 쓸 사실을 돌려준다 — 반환 ({후보: {항목: …}}, 버린 사실, 저장분만 쓴 후보, 이번에 받은 항목 수)."""
    ok, dropped = _verify_facts(facts, tested, cand_by) if facts is not None else ({}, [])
    store = _facts_load() if _facts_on() else None
    replace = isinstance(facts, dict) and _truthy(facts.get("저장분 바꿈"))
    eff, new, reused = {}, {}, []
    for name in (FACT_TESTED, *cand_by):
        key = _mf_key(name, _tested_text(tested) if name == FACT_TESTED else _fact_text(cand_by[name]))
        subs = [x for x in (store.get(key) or [] if store is not None else []) if isinstance(x, dict)]
        sub = {k: sorted(v) for k, v in ok.get(name, {}).items()}
        if sub and replace:                               # 사람이 인용문을 보고 다시 정한 사실 — 그 후보의 저장분을 이번 것으로 바꿈(갈림을 푸는 길)
            kept = [y for y in ({k: v for k, v in x.items() if k not in sub} for x in subs) if y]     # 이번에 넣은 항목만 바꿈 — 그 후보의 다른 항목 저장분은 그대로
            merged = kept[:-1] + [{**kept[-1], **sub}] if kept else [sub]     # 새 회차를 붙이지 않고 마지막 회차에 합침 — 다른 항목의 오래된 회차를 밀어내지 않음
            if merged != subs:
                subs = merged[-FACT_KEEP:]
                new[key] = subs
        elif sub and sub not in subs:
            subs = (subs + [sub])[-FACT_KEEP:]
            new[key] = subs
        elif subs and not sub:
            reused.append(name)
        if subs:
            eff[name] = _mf_effective(subs)
    if store is not None and new:
        _facts_save(new)
    return eff, dropped, reused, sum(len(v) for v in ok.values())


REC_SPLIT = "판정 갈림"


def review_repeat(tested, candidates, rules=None, decisions=None, repeat=3):
    """같은 후보를 repeat번 따로 판정해(회차마다 저장) 권고가 '제외 후보'와 그 밖으로 갈리는 후보를 '판정 갈림'으로 따로 둔다 — 자동으로 넣지도 빼지도 않음.
    다수결은 쓰지 않는다. 모델 판정이 필요 없는 후보(숫자·낱말 규칙으로 끝난 후보)는 회차가 달라도 같으므로 갈리지 않는다."""
    runs = []
    repeat = max(1, int(repeat))
    try:
        for i in range(repeat):
            _RUN["n"] = i
            r = review(tested, candidates, None, rules, decisions)
            if "error" in r or r.get("mode") == "host_ai" and "후보별 권고" not in r:
                if i == 0:
                    return r if "error" in r else {**r, "판정 반복": {"횟수": 0, "안내": "repeat는 Solar가 판정할 때만 씀 — 사용자 AI 판정 방식(host_ai)에서는 반복하지 않고 한 번만 판정함"}}
                return {**runs[0], "판정 반복": {"횟수": i, "안내": f"{i + 1}번째 판정을 받지 못함 — {r.get('error', '사용자 AI 판정 방식에서는 반복하지 않음')}"}}
            runs.append(r)
    finally:
        _RUN["n"] = 0
    by = [{x["후보"]: x for x in r["후보별 권고"]} for r in runs]
    bad = [set((r.get("판정 실패 후보") or {}).get("후보", [])) for r in runs]     # 모델 호출이 실패한 회차 — 판정이 흔들린 것이 아니므로 갈림으로 세지 않음
    out = dict(runs[0])
    split, rows, lost = [], [], {}
    for x in runs[0]["후보별 권고"]:
        n = x["후보"]
        ok = [i for i in range(len(runs)) if n not in bad[i]]
        if len(ok) < len(runs):
            lost[n] = [i + 1 for i in range(len(runs)) if i not in ok]
        use = ok or [0]
        recs = [by[i][n]["권고"] for i in use]
        sig = [{s["신호"]: s for s in by[i][n]["신호"]} for i in use]
        diff = [{"신호": k, "이름": SIGNALS[k]["이름"], "판정들": [s.get(k, {}).get("판정") for s in sig],
                 "이유들": [str(s.get(k, {}).get("이유", ""))[:160] for s in sig], "근거 문장들": [str(s.get(k, {}).get("근거 문장", ""))[:160] for s in sig]}
                for k in sorted({k for s in sig for k in s}, key=lambda z: int(z[1:])) if len({s.get(k, {}).get("판정") for s in sig}) > 1]
        outs = [r for r in recs if r == "제외 후보"]
        y = dict(by[use[0]][n])
        y["회차별 권고"] = [by[i][n]["권고"] if i in ok else "판정 실패" for i in range(len(runs))]
        y["선별에 넘길 값"] = "|".join(recs)              # 계산 MCP tp_comparable_screen의 qualitative_review 칸에 그대로
        if outs and len(outs) < len(recs):
            y["권고"] = REC_SPLIT
            y["이유"] = (f"{len(recs)}번 판정 가운데 {len(outs)}번은 제외 후보, {len(recs) - len(outs)}번은 그 밖 — 자동으로 넣지도 빼지도 않음. 갈린 신호: "
                        + (", ".join(f"{d['신호']} {d['이름']}({'/'.join(map(str, d['판정들']))})" for d in diff) or "신호 판정은 같고 근거 대조 결과가 달라짐"))
            y["갈린 신호"] = diff
            y["물을 것"] = [f"{d['신호']} {d['이름']}: {SIGNALS[d['신호']]['묻는 것']} — 회차별 근거 문장을 원문에서 확인" for d in diff] or ["회차별 근거 문장을 원문에서 확인"]
            split.append(n)
        elif len(set(recs)) == 1 and diff:
            y["갈린 신호"] = diff                          # 권고는 같고 모델이 판정한 참고 신호만 회차마다 다름
        elif len(set(recs)) > 1:
            y["권고"] = "사람 확인"                         # 포함과 사람 확인이 섞임 — 빼는 쪽이 없으므로 사람 확인
            y["이유"] = (f"{len(recs)}번 판정 가운데 포함 {recs.count('포함')}번, 사람 확인 {recs.count('사람 확인')}번 — 빼는 쪽은 없어 사람 확인으로 둠. 갈린 신호: "
                        + (", ".join(f"{d['신호']} {d['이름']}({'/'.join(map(str, d['판정들']))})" for d in diff) or "신호 판정은 같고 근거 대조 결과가 달라짐"))
            y["갈린 신호"] = diff
        if n in lost:
            if y["권고"] == "포함":
                y["권고"] = "사람 확인"                     # 받지 못한 회차가 있으면 포함으로 굳히지 않음
                y["선별에 넘길 값"] = "사람 확인"            # 선별에서도 통과로 굳지 않게 같은 값을 넘김
            y["이유"] = (f"{', '.join(map(str, lost[n]))}번째 회차는 모델 판정을 받지 못해 비교에서 뺌("
                        + (f"남은 {len(ok)}회로 판정" if ok else "받은 회차가 없어 문장 신호는 불명") + ") — " + str(y.get("이유", "")))
            y.setdefault("물을 것", []).append("판정을 받지 못한 회차가 있음 — 같은 후보를 다시 판정하거나 사업 설명 원문을 사람이 확인")
        if y["권고"] == "사람 확인":                      # 회차를 합쳐 사람 확인이 된 곳도 막는 사유가 비지 않게
            bl = list(y.get(BLOCK_KEY) or next((by[i][n][BLOCK_KEY] for i in use if by[i][n].get(BLOCK_KEY)), []))
            if len(set(recs)) > 1 or n in lost:
                bl.append({"사유": "회차별 판정이 다르거나 받지 못함", "상태": BLOCK_JUDGE, "까닭": str(y.get("이유", ""))[:300], "받으면_풀리는_것": "같은 후보를 다시 판정하거나 사업 설명 원문을 사람이 확인"})
            y[BLOCK_KEY] = bl
        rows.append(y)
    order = {"제외 후보": 0, REC_SPLIT: 1, "사람 확인": 2, "포함": 3}
    rows.sort(key=lambda r: order[r["권고"]])
    out["후보별 권고"] = rows
    out["집계"] = {k: sum(r["권고"] == k for r in rows) for k in order if k != REC_SPLIT or split}
    out["묶음 검사"] = _group_checks(tested, [from_profile(c) for c in candidates], rows, decisions)   # 회차를 합친 권고로 다시 셈
    out.pop("판정 실패 후보", None)
    if lost:
        out["판정 실패 후보"] = {"후보": list(lost), "회차": lost, "안내": "이 회차들은 모델 호출이 실패해 저장되지 않았고 판정 갈림으로 세지 않음 — 다시 돌리면 그 회차만 새로 판정해 결과가 달라질 수 있음"}
    out["판정 반복"] = {"횟수": len(runs), "판정 갈림 후보": split, "권고가 한 번이라도 달랐던 후보 수": sum(len(set(r["회차별 권고"]) - {"판정 실패"}) > 1 for r in rows),
                     "안내": "권고를 정하는 신호(품목·거래단계·마케팅·연구개발)는 사실 규칙이 정하므로 회차가 달라도 권고는 같음 — 반복은 모델이 판정하는 참고 신호가 갈리는지 볼 때 씀. "
                           "같은 입력을 회차마다 따로 판정해 저장함(다시 돌리면 회차별 저장분을 그대로 씀). 다수결로 정하지 않음 — 제외와 그 밖이 갈린 후보는 '판정 갈림'으로 두고 "
                           "갈린 신호의 근거 문장을 사람이 원문에서 확인. 선별(계산 MCP tp_comparable_screen)에는 후보별 '선별에 넘길 값'을 qualitative_review 칸에 넣으면 판정 갈림 칸으로 따로 나옴"}
    return out


def review(tested, candidates, judgments=None, rules=None, decisions=None, facts=None):
    if isinstance(candidates, list):
        candidates = [from_profile(c) for c in candidates]
    err = _validate(tested, candidates, rules)
    if err:
        return input_error(err)
    R = {**DEFAULT_RULES, **(rules or {})}
    role = tested.get("role")
    idx = _case_index()
    cand_by = {c["name"]: c for c in candidates}
    relf, rel_dropped = _related_facts(facts, cand_by) if facts is not None else ({}, [])     # 특수관계 금액 — 합산(R5)에 쓰려고 숫자 신호보다 먼저
    rtot = {c["name"]: _rel_total(c, relf.get(c["name"])) for c in candidates}
    numeric = {c["name"]: _numeric(tested, c, R, rtot[c["name"]]) for c in candidates}
    pre = {c["name"]: _funnel_pre(tested, c, numeric[c["name"]]) for c in candidates}
    targets = {c["name"]: ([] if pre[c["name"]]["결과"] == "제외" else _model_targets(tested, c, numeric[c["name"]], role)) for c in candidates}   # 0·1층에서 제외되면 문장 판정을 묻지 않음
    base = {"입력": {"역할": role or "판매·제조(지정 안 함)", "후보 수": len(candidates)},
            "신호 설명": {k: {"이름": SIGNALS[k]["이름"], "묻는 것": SIGNALS[k]["묻는 것"], **({"판정 범위": SIGNALS[k]["판정 범위"]} if SIGNALS[k].get("판정 범위") else {}),
                         "근거 층": {**SIGNALS[k].get("근거 층", {}), "판례": SIGNALS[k]["판례"]}} for k in _signals_for(role)},
            "분석요소 대응": _DATA["분석요소 대응"], "근거 확인": _DATA["근거 확인"],
            "기준값": {**{k: {"값": R[k] if R[k] is not None else "없음(입력할 때만)", "성격": _DATA["숫자 기준"][k]["성격"], "뜻": _DATA["숫자 기준"][k]["뜻"]} for k in DEFAULT_RULES},
                     "특수관계 거래 비중": {"합산 기준": {**{k: _rel.DATA["합산 기준"][k] for k in ("값", "성격", "출처", "왜 합산인가")}, "적용값": R.get("related_total_max")},
                                     "의존 신호": {k: _rel.DATA["의존 신호"][k] for k in ("값", "성격", "출처")},
                                     "참고선": {k: _rel.DATA["참고선"][k] for k in ("값", "성격", "출처")}, "안내": _rel.DATA["숫자 기준 없음"]}}}

    mfx, fdropped, freused, fgot = _model_facts(facts, tested, cand_by)   # 모델이 읽은 사실 — 이번에 받은 것(인용문 대조 통과분)과 같은 원문으로 전에 받아 둔 것
    fact = {c["name"]: (_fact_rules(tested, c, role, numeric[c["name"]], mfx.get(c["name"]), mfx.get(FACT_TESTED)) if pre[c["name"]]["결과"] != "제외" else ({}, [], [])) for c in candidates}
    ask = _fact_request(tested, [c for c in candidates if pre[c["name"]]["결과"] != "제외"], fact, mfx)
    rel_ask = _related_ask([c for c in candidates if pre[c["name"]]["결과"] != "제외"], relf)     # 앞 층에서 제외된 후보에는 묻지 않음
    open_ = {n: [k for k, r in f[0].items() if r.get("미결")] for n, f in fact.items()}       # 규칙이 정하지 못한 신호 — 사용자 쪽 판정이 있으면 받음
    allow = {n: targets[n] + open_[n] for n in targets}
    base["판정 방식"] = ("권고를 정하는 신호(품목·거래단계·마케팅·연구개발)와 사업부문 혼재는 도구가 원문 낱말·공시 숫자에서 뽑은 사실에 규칙을 적용해 정함 — 모델은 이 신호를 판정하지 않으므로 같은 입력이면 결과가 같음. "
                      "문장을 읽어야 알 수 있는 사실(거래단계·직접 제조·광고·연구개발 수행·주된 품목)은 모델(사용자 AI)이 인용문과 함께 facts로 넣으면 도구가 인용문을 원문과 대조해 통과한 것만 규칙에 넣음. "
                      "규칙이 정하지 못한 신호는 불명으로 두고 후보별 '사실'과 물을 것을 냄. 모델(또는 사용자 AI)은 권고에 쓰지 않는 참고 신호(수출 비중·위험·계약·전략)만 판정")
    missed = _missed(tested, candidates, pre, numeric)
    code_check = _code_check(tested, candidates)
    base = {"못 한 검사": missed, **({"업종 코드 점검": code_check} if code_check else {}), **base}
    mode = solar.mode()
    if judgments is None and facts is None and mode == "host_ai" and any(allow.values()):
        return {**base, "mode": "host_ai", "단계": "1/2 — 사용자 AI가 사실을 뽑아 facts로, 참고 신호 판정을 judgments로 넣어 다시 부르기",
                **({"사실 요청": ask} if ask else {}), **({REL_ASK_KEY: rel_ask} if rel_ask else {}),
                "판정할 신호": allow, "숫자 판정(도구)": {n: v for n, v in numeric.items() if v},
                "사실 규칙 판정(도구)": {n: {k: {x: r[x] for x in ("판정", "이유", "근거 문장") if r.get(x)} for k, r in f[0].items() if not r.get("미결")} for n, f in fact.items() if f[0]},
                **({"도구가 못 정한 핵심 신호": {"후보별": {n: v for n, v in open_.items() if v},
                                          "안내": "이 신호는 도구 규칙으로 정하지 못함 — 사실(후보 원문, tested.product_words 등)을 더 넣어 다시 부르면 도구가 정하고, 사람·사용자 AI가 확인한 판정을 judgments에 넣으면 그것을 쓰되 판정 주체를 표시함"}}
                   if any(open_.values()) else {}),
                "후보 원문": [{"name": c["name"], "description": str(c.get("description", ""))[:1500], "sales_lines": c.get("sales_lines", []), **({"sales_channel": _channel_text(c)} if _channel_text(c) else {})} for c in candidates],
                "판정 형식": _schema(), "판단 안내": _instruction(),
                "주의": "AI 판정과 도구 권고는 검토 보조 — 사람이 승인·수정"}
    dropped, failed, reused = [], {}, set()
    if judgments is not None:
        judged, dropped = _verify(judgments, tested, cand_by, {n: targets[n] + list(fact[n][0]) for n in targets})   # 규칙이 정한 신호의 판정도 받아 두되 쓰지 않고 'AI 판정'으로만 남김
        who = "사용자 AI"
    elif mode == "host_ai":                               # 사실만 받은 호출 — 참고 신호는 판정 없이 둠
        judged, who = {}, "없음(사실만 받음)"
    elif any(targets.values()):
        judged, failed = {}, {}
        todo = [c for c in candidates if targets[c["name"]]]
        store = _facts_load() if _facts_on() else None
        stored_new = False
        for group in SIGNAL_GROUPS:                       # 신호를 한 번에 다 물으면 판정 범위가 섞임(품목에 브랜드·제조를 겹쳐 셈) — 핵심 신호와 나머지를 따로 물음
            tg = {n: [k for k in v if k in group] for n, v in targets.items()}
            gtodo = []
            for c in (c for c in todo if tg[c["name"]]):  # 같은 입력으로 전에 뽑아 둔 것이 있으면 모델을 다시 부르지 않음
                raw = store.get(_fact_key(tested, c, tg[c["name"]], group)) if store is not None else None
                if raw:
                    j, d = _verify({"판정": raw}, tested, cand_by, tg)
                    for n, rows_ in j.items():
                        judged.setdefault(n, {}).update(rows_)
                    dropped += d
                    reused.add(c["name"])
                else:
                    gtodo.append(c)
            for i in range(0, len(gtodo), SOLAR_CHUNK):   # 후보가 많으면 답이 길어져 JSON이 잘림 — 묶음을 작게 나눠 부르고, 실패한 묶음만 불명
                part = gtodo[i:i + SOLAR_CHUNK]
                for _ in range(2):                  # Solar가 가끔 깨진 JSON을 냄 — 한 번 다시 부름
                    try:
                        raw = solar.chat_json(_prompt(tested, part, tg, group), max_tokens=SOLAR_MAX_TOKENS)
                        j, d = _verify(raw, tested, cand_by, tg)
                        for n, rows_ in j.items():
                            judged.setdefault(n, {}).update(rows_)
                        dropped += d
                        for c in part:
                            failed.pop((c["name"], group), None)
                            mine = [r for r in (raw.get("판정", []) if isinstance(raw, dict) else []) if isinstance(r, dict) and r.get("후보") == c["name"]]
                            if store is not None and mine:
                                store[_fact_key(tested, c, tg[c["name"]], group)] = mine
                                stored_new = True
                        break
                    except Exception as e:
                        for c in part:
                            failed[(c["name"], group)] = (f"{type(e).__name__}: {_mask_oc(str(e))[:120]}", exception_kind(e))
        if store is not None and stored_new:
            _facts_save(store)
        failures_by_name = {n: info for (n, _g), info in failed.items()}
        failed = {name: message for name, (message, _) in failures_by_name.items()}
        if failed and len(failed) == len(todo):
            message, kind = next(iter(failures_by_name.values()))
            return failure(f"Solar 판정 실패(후보 {len(failed)}개 모두): {message} — Solar 설정을 빼면 사용자 AI가 판정하는 방식(host_ai)으로 돌아감", kind)
        who = solar.where()
    else:
        judged, who = {}, "없음(숫자만)"

    results = []
    for c in candidates:
        n = c["name"]
        rows = {**numeric[n], **judged.get(n, {})}
        for k in targets[n]:
            rows.setdefault(k, {"판정": "불명", "이유": f"Solar 판정 실패 — {failed[n]}" if n in failed else "판정이 오지 않음",
                                "근거 문장": "", "원문 확인": "판정 없음", "확신도": "낮음", "판정 주체": "없음"})
        frows, facts_, clash = fact[n]
        for k, cr in frows.items():                      # 사실 규칙이 정한 신호는 규칙이 앞섬 — 못 정한 신호만 사용자 쪽 판정을 받음
            j_ = judged.get(n, {}).get(k)
            if cr.get("미결") and j_ and j_["판정"] != "불명":   # 사용자 쪽 판정이 불명(근거를 못 대 낮춰진 것 포함)이면 규칙의 '못 정함'을 그대로 둠 — 품목을 모른 채 포함으로 가지 않게
                rows[k] = {**j_, **({"사실": cr["사실"]} if "사실" in cr else {}), "도구 규칙": cr["이유"][:200]}
            else:
                keep = {x: j_[x] for x in ("원문 확인", "AI 원래 판정") if cr.get("미결") and j_ and x in j_}   # 낮춰진 사용자 판정의 사유는 남김
                rows[k] = {**{x: v for x, v in cr.items() if x != "미결"}, **keep, **({"AI 판정": j_["판정"]} if j_ else {})}
        r2 = rows.get("R2", {})
        f2 = r2.get("사실") or {}
        if (r2.get("판정") == "다름" and "AI" in str(r2.get("판정 주체", "")) and f2.get("후보 제조") == f2.get("분석대상 제조")
                and f2.get("후보 제조") in ("안 함", "직접 제조") and not _R2_CHANNEL.search(_cand_text(c))):
            rows["R2"] = {**r2, "판정": "불명", "확신도": "낮음", "AI 판정": "다름",
                          "이유": f"제조 여부는 후보·분석대상 모두 '{f2.get('후보 제조')}'(도구 확인)이고 후보 원문에 거래단계·판매채널 서술이 없음 — AI 이유: " + str(r2.get("이유", ""))[:120],
                          "원문 확인": "후보 원문에 거래단계·판매채널 서술 없음 — 불명으로 낮춤"}
        r4 = rows.get("R4", {})
        if "R4" in frows and r4.get("판정") == "다름" and "AI" in str(r4.get("판정 주체", "")):
            if not _R4_EVID.search(_R4_OTHERS.sub(" ", _cand_text(c))):   # 근거 인용은 실행마다 다르게 고름 — 후보 원문 전체로 봄
                rows["R4"] = {**r4, "판정": "불명", "확신도": "낮음", "AI 판정": "다름",
                              "이유": "후보 원문에 연구개발·자체 브랜드 서술이 없음(제조·판매업 영위나 남의 브랜드 상품 판매만으로 추정하지 않음) — AI 이유: " + str(r4.get("이유", ""))[:120],
                              "원문 확인": "후보 원문에 연구개발·브랜드 서술 없음 — 불명으로 낮춤"}
        if "R2" in rows and any(x.get("종류") == "사실 갈림" and x.get("항목") == "거래단계" and x.get("대상") == n for x in clash):
            rows["R2"] = {**rows["R2"], "거래단계 사실 갈림": True}
        rec, why = _recommend(rows, pre[n])
        if pre[n].get("못 함") and rec != "제외 후보":     # 못 한 검사를 통과로 읽지 않게 이유에 남김 — 선별(tp_comparable_screen)의 기능 대분류에서 미확인으로 남음
            why += " · " + pre[n]["못 함"] + "(선별에서 미확인으로 남음)"
        more = _more_info(rows, pre[n], rec)
        sig_rows = []
        for k in sorted(rows, key=lambda x: int(x[1:])):
            r = rows[k]
            sig_rows.append({"신호": k, "이름": SIGNALS[k]["이름"], **r, "조정 가능": SIGNALS[k]["조정 가능"],
                             **({"근거": {**SIGNALS[k].get("근거 층", {}), "판례": _cases_for(k, idx)}, "볼 포인트": SIGNALS[k]["볼 포인트"]} if r["판정"] != "가까움" else {})})
        rel = _rel.assess(_num(c.get("related_sales")), _num(c.get("related_purchase")), c.get("company_size"), R.get("related_review"), rtot[n], R.get("related_total_max"))
        results.append({"후보": n, "권고": rec, "이유": why, "확신도": _confidence(rows), "깔때기": pre[n], "신호": sig_rows,
                        **({"사실": facts_} if facts_ else {}), **({"사실 엇갈림": [x for x in clash if x.get("종류") != "사실 갈림"]} if any(x.get("종류") != "사실 갈림" for x in clash) else {}),
                        **({"사실 갈림": [{k_: v_ for k_, v_ in x.items() if k_ != "종류"} for x in clash if x.get("종류") == "사실 갈림"]} if any(x.get("종류") == "사실 갈림" for x in clash) else {}),
                        "특수관계 거래 비중": rel,
                        **({REL_KEY: _related_out(c, relf.get(n))} if relf.get(n) else {}),
                        **({"추가 정보 확인 필요": more} if more else {}),
                        **({BLOCK_KEY: _blockers(rows, pre[n], c, tested)} if rec == "사람 확인" else {}),
                        **({R2_MARK_KEY: _r2_marks(rows)} if rec != "제외 후보" and _r2_unconfirmed(rows) else {}),
                        "사람이 볼 것": [f"{s['신호']} {s['이름']}: {s['볼 포인트']}" for s in sig_rows if s["판정"] != "가까움"][:5]})
    order = {"제외 후보": 0, "사람 확인": 1, "포함": 2}
    results.sort(key=lambda r: order[r["권고"]])
    out = {**base, "mode": mode if judgments is None else "host_ai", "판정 주체": who,
           "집계": {k: sum(r["권고"] == k for r in results) for k in order},
           "후보별 권고": results, "묶음 검사": _group_checks(tested, candidates, results, decisions),
           "업종 팩": ({"id": pk["id"], "제품군": pk["제품군"], "업종코드": pk["업종코드"], "출처": pk["출처"]} if (pk := _pack_for(tested))
                     else "없음 — 분석대상 품목에 맞는 업종 팩이 없음. tested.product_words(같은·다른 제품군 낱말)를 넣으면 도구가 품목(R1)을 정하고, 없으면 불명(사람 확인)(지금 팩: " + ", ".join(p["제품군"] for p in PACKS) + ")"),
           "승인 안내": "권고·판정마다 근거 문장과 판례가 붙어 있다 — 사람은 승인하거나 판정·권고를 고쳐 사유를 남긴다. 제외로 확정한 후보와 사유는 decisions로 넘기면 남긴 후보와 같은 잣대인지 대조한다.",
           "계산 다음 단계": ("확정한 후보로 계산 MCP tp_comparable_screen → arm_length_range(정상가격 범위). 선별의 후보 행에 권고는 qualitative_review 칸에, "
                         "사람 확인 후보의 '선별에 넘길 막는 사유'는 review_blockers 칸에 그대로 넣으면 선별이 회사마다 막는 사유 전부와 받으면 풀리는 자료를 보여 줌. "
                         "'회사에 확인할 것'(공시로 확인하지 못한 거래단계 — 막지 않고 표시)은 review_marks 칸에 그대로 넣으면 선별 결과와 회사별 확인 질문지에 실림. "
                         "'선별에 넘길 특수관계 값'의 금액은 후보 행의 related_party_revenue·related_party_purchase·related_party_other_income·related_party_other_expense·related_party_other 열에, data_gaps는 data_gaps 칸에 합쳐 넣고 related_zero_basis(0으로 본 갈래)는 같은 이름 칸에 넣음"),
           "주의": "AI 판정과 도구 권고는 검토 보조 — 정상가격이나 비교가능성을 확정하지 않는다. 판례는 tp_cases.json 본문 대조분, 인용 전에 get_tax_ruling으로 본문 확인"}
    if reused:
        out["판정 재사용"] = {"후보 수": len(reused), "안내": "같은 입력(분석대상 글·후보 원문·판정할 신호·모델)으로 전에 뽑아 둔 모델 추출(판정 초안·이유·근거 문장)을 다시 씀 — 다시 돌려도 결과가 같음. "
                                                    "근거 문장 대조·불명으로 낮추기·원문 낱말 규칙·권고는 저장분에 도구가 매번 다시 적용. 새로 뽑으려면 환경변수 KOREAN_TAX_MCP_TP_FACTS=0"}
    if dropped:
        out["무시한 판정"] = dropped[:20]
    if facts is not None or mfx:
        out["모델이 읽은 사실"] = {"이번에 받은 항목 수(대조 통과)": fgot, "버린 사실": fdropped[:30], "버린 수": len(fdropped), "저장분을 쓴 후보": [n_ for n_ in freused if n_ in mfx][:50],
                             "안내": "인용문이 원문에 글자 그대로 있는 사실만 규칙에 넣음(띄어쓰기·문장부호 차이만 허용) — 대조는 인용문이 원문에 있는지만 보며, 그 문장을 맞게 읽었는지는 후보별 '사실'의 인용문으로 사람이 확인. "
                                   "받은 사실은 같은 원문에 다시 씀. 새로 받으려면 환경변수 KOREAN_TAX_MCP_TP_FACTS=0"}
    if ask:
        out["사실 요청"] = ask
    if rel_ask:
        out[REL_ASK_KEY] = rel_ask
    if rel_dropped:
        out.setdefault("모델이 읽은 사실", {})["버린 특수관계 사실"] = rel_dropped[:30]
    if failed:
        out["판정 실패 후보"] = {"후보": list(failed), "안내": "이 후보들은 문장 신호가 불명으로 남음 — 같은 후보만 다시 부르거나 사용자 AI로 판정(judgments)"}
    if judged:
        out["AI 생성 표시"] = (f"이 결과의 문장 판정은 생성형 AI({who})가 작성했습니다. 근거 문장은 원문과 대조했고, 원문에 없으면 불명으로 낮췄습니다."
                            if judgments is None else "문장 판정은 사용자 AI가 작성했습니다. 근거 문장은 원문과 대조했고, 원문에 없으면 불명으로 낮췄습니다. 사용자에게 보여 줄 때 AI 생성임을 표시하세요.")
    return out
