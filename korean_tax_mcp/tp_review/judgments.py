"""모델 질문 작성과 신호별 판정 근거 대조."""

import json
import re

from .candidates import RISK_WORDS, SEGMENT_WORDS, _cand_src, _cand_text, _channel_text
from .signals import CONF, SIGNALS, TEXT_SIGNALS, VERDICTS, _DATA, _norm


def _schema():
    return {"판정": [{"후보": "후보 name 그대로", "신호": "R1 등", "판정": "가까움|다름|불명", "이유": "1~2문장",
                    "근거 문장": "후보 description·sales_lines·sales_channel에서 글자 그대로 옮긴 한 문장 — 없으면 빈 값",
                    "분석대상 근거": "분석대상 products·channel·description에서 글자 그대로 옮긴 말(선택)", "확신도": "높음|보통|낮음"}]}


def _instruction():
    return ("후보마다 '판정할 신호'만 판정한다. 근거 문장은 입력 원문(후보 description·sales_lines·sales_channel, 분석대상 products·channel·description)에서 "
            "글자 그대로 옮긴다(요약·번역 금지) — 후보 원문은 '근거 문장', 분석대상 원문은 '분석대상 근거'에 나눠 적는다. 원문에 근거가 없으면 판정을 '불명'으로 하고 근거 문장은 비운다. 업종 코드가 같다는 것만으로 '가까움'이라 하지 않는다. "
            "신호마다 '판정 범위'만 본다 — 한 가지 차이를 여러 신호에 겹쳐 '다름'으로 세지 않는다(예: 자체 브랜드는 R4, 제조사인지는 R2이고 R1 품목은 제품군만). "
            "확신이 없으면 '불명' 또는 확신도 '낮음'. 판정 결과를 judgments로 넣어 이 도구를 다시 부르면 근거 대조와 권고가 붙는다. "
            "결과를 사용자에게 보여 줄 때 AI 생성임을 표시하세요.")


def _prompt(tested, cands, targets, group=TEXT_SIGNALS):
    sig_lines = "\n".join(f"- {k} {SIGNALS[k]['이름']}: {SIGNALS[k]['묻는 것']} [판정 범위] {SIGNALS[k].get('판정 범위', '')}" for k in group)
    cand_lines = "\n".join(
        f"[{c['name']}] 판정할 신호: {','.join(targets[c['name']]) or '없음'}\n  description: {str(c.get('description', ''))[:1500]}\n  sales_lines: {c.get('sales_lines', [])}" + (f"\n  sales_channel(사업보고서 판매경로 원문): {_channel_text(c)}" if _channel_text(c) else "")
        for c in cands)
    tested_txt = json.dumps({k: tested.get(k) for k in ("role", "limited_risk", "products", "channel", "description") if tested.get(k) is not None}, ensure_ascii=False)
    return f"""이전가격 비교대상 후보의 기능 유사성을 신호별로 판정한다. {_DATA['종합 법리']}
[신호]
{sig_lines}
[분석대상] {tested_txt[:1500]}
[후보]
{cand_lines}
규칙: {_instruction()}
JSON: {json.dumps(_schema(), ensure_ascii=False)}"""


def _parts(quote):
    """근거 문장을 대조 단위(글 그대로)로 — ' / '로 이은 여러 인용, 줄임표('...')로 건너뛴 인용, '분석대상:'·'후보:' 같은 머리말, 괄호 속 메모('(언급 없음)')는 떼어 냄."""
    out = []
    for part in (x for seg in re.split(r"\s/\s|\||\n|\.{2,}|…", str(quote or "")) for x in re.split(r"(?<=다\.)\s*", seg)):
        part = re.sub(r"^\s*(?:\[[^\]]*\]|분석대상|후보(?:\s*[^:：]{0,20})?)\s*[:：]\s*", "", part.strip())
        if not part or re.fullmatch(r"[(（].*[)）]", part):
            continue
        if _norm(part):
            out.append(part)
    return out


TESTED_TEXT_KEYS = ("products", "channel", "description")
TESTED_FLAG_KEYS = ("role", "limited_risk")   # 문장이 아닌 입력 칸 — 모델이 'limited_risk: true'처럼 칸 이름째 근거로 인용함(2026-11-17 측정: 낮춘 89건 중 24건)
_TESTED_KEY_RE = re.compile(r"(?:분석대상\s*)?\b(?:" + "|".join(TESTED_FLAG_KEYS + TESTED_TEXT_KEYS) + r")\b\s*[:：=]?\s*")


def _tested_values(tested):
    """분석대상 입력 칸의 값(대조용) — 문장 칸과 role·limited_risk."""
    vals = [_norm(tested.get(k)) for k in TESTED_TEXT_KEYS]
    vals += [_norm(str(tested.get(k)).lower()) for k in TESTED_FLAG_KEYS if tested.get(k) is not None]
    return [v for v in vals if v]


def _from_tested(part, tested_vals):
    """근거 조각이 분석대상 입력을 옮긴 것인지 — 칸 이름('limited_risk: true')과 쉼표로 이어 붙인 값들을 나눠, 조각마다 입력 값 안에 있어야 함."""
    if not _TESTED_KEY_RE.search(part):
        return False
    chunks = [_norm(c.lower()) for seg in _TESTED_KEY_RE.split(part) for c in re.split(r"[,;，]", seg)]
    chunks = [c for c in chunks if c and c != "분석대상"]
    return bool(chunks) and all(any(c in v for v in tested_vals) for c in chunks)


def _ordered_cover(piece, src):
    """조각 글자 가운데 원문과 같은 순서로 4자 이상 이어서 겹치는 부분의 비율 — 원문 문장에 주어를 붙이거나 일부를 줄여 옮긴 것은 높고, 낱말만 겹치는 다른 문장은 낮음."""
    from difflib import SequenceMatcher
    if not piece or not src:
        return 0.0
    return sum(b.size for b in SequenceMatcher(None, piece, src, autojunk=False).get_matching_blocks() if b.size >= 4) / len(piece)


def _bigram_cover(piece, srcs):
    """원문에 없는 조각이 원문 말을 줄이거나 이어 쓴 것인지 — 글자 2개 묶음이 원문에 있는 비율."""
    grams = [piece[i:i + 2] for i in range(len(piece) - 1)]
    return sum(any(g in s_ for s_ in srcs) for g in grams) / len(grams) if grams else 0.0


QUOTE_FUZZY_MIN_LEN = 10  # 이보다 짧은 조각은 원문과 글자 그대로 같아야 함(짧으면 우연히 겹침)
QUOTE_COVER_MIN = 0.7     # 분석대상 입력을 줄여 쓴 조각은 글자 2개 묶음 70% 이상이 입력에 있으면 '일부 일치'(사용자가 넣은 글이라 느슨하게). 같은 비율로 질문 글과 겹치면 질문 문장을 근거로 댄 것으로 봄
QUOTE_NEAR_MIN = 0.8      # 원문에 그대로 없는 조각은 글자의 80% 이상이 원문과 같은 순서로 이어 겹쳐야 '일부 일치' — 2026-11-18 화장품 74곳 측정: 주어만 붙인 인용은 0.88 이상, 새로 쓴 문장은 0.68 이하, 다른 회사 문장이 통과한 비율 0.16%(54/33,763)


def _ask_src():
    """모델에 준 질문 글(신호 이름·묻는 것·판정 범위) — 이것을 근거로 대면 근거가 아님."""
    return _norm(" ".join(f"{v['이름']} {v['묻는 것']} {v.get('판정 범위', '')}" for v in SIGNALS.values()))


def _verify(j, tested, cand_by, targets):
    """모델 판정 검증 — 후보·신호가 요청한 것인지, 근거 문장이 원문에 그대로 있는지. 반환 {후보: {신호: row}}, 무시한 항목 목록"""
    out, dropped = {}, []
    tested_src = _norm(" ".join(str(tested.get(k, "")) for k in TESTED_TEXT_KEYS))
    tested_vals = _tested_values(tested)
    for r in (j or {}).get("판정", []) if isinstance(j, dict) else []:
        if not isinstance(r, dict):
            continue
        name, sig = r.get("후보"), r.get("신호")
        if name not in cand_by or sig not in targets.get(name, ()):
            dropped.append(f"{name}·{sig}: 요청하지 않은 후보·신호")
            continue
        v = model_v = r.get("판정") if r.get("판정") in VERDICTS else "불명"
        conf = r.get("확신도") if r.get("확신도") in CONF else "낮음"
        quote = " / ".join(str(r.get(k) or "").strip() for k in ("근거 문장", "분석대상 근거") if str(r.get(k) or "").strip())
        src = _cand_src(cand_by[name])
        exact = near = 0
        bad = []                                         # 원문에서 온 것이 아닌 조각과 그 까닭
        cand_parts = []                                  # 후보 원문에서 온 조각(R15 위험 서술 검사용)
        for part in _parts(quote):
            p = _norm(part)
            if p in src or p in tested_src or _from_tested(part, tested_vals):
                exact += 1
                if p in src:
                    cand_parts.append(part)
            elif len(p) >= QUOTE_FUZZY_MIN_LEN and (_ordered_cover(p, src) >= QUOTE_NEAR_MIN or _bigram_cover(p, (tested_src,)) >= QUOTE_COVER_MIN):
                near += 1                                # 원문 문장 앞에 '당사는'을 붙이거나 줄여 옮김 — 판정은 그대로, 확신도만 낮춤(2026-11-17 측정: 낮춘 89건 중 58건이 이 경우였음)
                if _ordered_cover(p, src) >= QUOTE_NEAR_MIN:
                    cand_parts.append(part)
            elif any(len(p) >= QUOTE_FUZZY_MIN_LEN and p in _cand_src(o) for n_, o in cand_by.items() if n_ != name):
                bad.append("다른 후보의 문장")
            elif len(p) >= QUOTE_FUZZY_MIN_LEN and _bigram_cover(p, (_ask_src(),)) >= QUOTE_COVER_MIN:
                bad.append("질문 문장을 근거로 댐")
            else:
                bad.append("원문에 없는 말·새로 쓴 문장")
        row_extra = {}
        if bad:
            check = f"원문에 없음({'·'.join(sorted(set(bad)))}) — 판정을 불명으로 낮춤"
            if v != "불명":
                row_extra["AI 원래 판정"] = model_v      # 낮추기 전 판정 — 흔들림 원인을 다시 묻지 않고 가릴 수 있게 남김
            v, conf = "불명", "낮음"
        elif near:
            check = f"일부 일치 — 원문을 고쳐 옮긴 조각 {near}개(주어 붙임·줄임), 확신도 한 단계 낮춤"
            conf = {"높음": "보통", "보통": "낮음"}.get(conf, "낮음")
        elif exact:
            check = "원문 일치"
        elif quote:
            check = "원문에 없음(대조할 문장이 없음) — 판정을 불명으로 낮춤"
            if v != "불명":
                row_extra["AI 원래 판정"] = model_v
            v, conf = "불명", "낮음"
        else:
            check = "근거 문장 없음"
            if v != "불명":
                conf = "낮음"
        if sig == "R15" and v != "불명" and not RISK_WORDS.search(" ".join(cand_parts)):
            row_extra.setdefault("AI 원래 판정", model_v)    # 위험 서술 없이 '제조사라 위험을 질 것'처럼 미룬 판정 — 실행마다 갈렸음(2026-11-18 측정: R15 갈린 후보 17곳 → 1곳)
            check += " · 후보 근거에 위험 서술(재고·반품·가격변동·채권) 없음 — R15는 불명(제조·유통 차이는 R2 몫)"
            v, conf = "불명", "낮음"
        elif sig == "R12" and model_v == "불명" and _cand_text(cand_by[name]).strip() and not SEGMENT_WORDS.search(_cand_text(cand_by[name])):
            row_extra["AI 원래 판정"] = model_v              # 다른 사업 서술이 없으면 한 사업만 하는 회사(판정 범위 규칙) — 모델이 실행마다 가까움·불명을 오갔음(R12 갈린 후보 15곳 → 7곳)
            check += " · 다른 사업·부문 서술 없음 — 한 사업만 하는 회사로 봄(가까움)"
            v, conf = "가까움", "보통"
        out.setdefault(name, {})[sig] = {"판정": v, "이유": str(r.get("이유", ""))[:400], "근거 문장": quote[:400], "원문 확인": check,
                                         "확신도": conf, "판정 주체": "AI(문장)", **row_extra}
    return out, dropped
