"""신호별 판정에서 후보별 권고와 추가 확인 사항 도출."""

import re

from .candidates import LAYER5, _cand_text
from .facts import _TRADE_LABEL
from .products import CODE_CONFLICT, R1_NOT_FOUND, R1_NO_WORDS
from .signals import CORE, SIGNALS


# 거래단계를 공시로 확인하지 못한 후보(2026-12-26 결정) — 빼지 않고 넣되 회사마다 표시. 후보 쪽 거래단계 사실이 없고(판매 상대가 적힌 공시 문장 없음 또는 모델이 사실로 못 뽑음)
# 제조 여부는 정해졌고 분석대상 거래단계는 있을 때만. '도소매업' 같은 업종 표현을 근거로 받지 않는 것(12/25)은 그대로, 거래단계 '다름'은 지금처럼 막음.
R2_UNCONFIRMED = "거래단계는 공시로 확인하지 못함 — 회사에 확인할 것"
R2_MARK_KEY = "회사에 확인할 것"
R2_MARK_NOTE = ("2026-12-26 결정: 공시로 거래단계를 확인하지 못한 회사는 비교대상에서 빼지 않고 넣되 표시함. 회사 답이 분석대상과 다른 거래단계(소매·2차 도매·다단계 가운데 한쪽에만 있음)이면 "
                "선별(tp_comparable_screen)의 manual_decisions에 {company_id, decision:'reject', reason}로 뺌")


def _r2_unconfirmed(rows):
    r = rows.get("R2") or {}
    f = r.get("사실") or {}
    return (r.get("판정") == "불명" and f.get("후보 제조") not in (None, "불명") and f.get("분석대상 제조") not in (None, "불명")
            and not f.get("후보 거래단계") and bool(f.get("분석대상 거래단계")) and not r.get("거래단계 사실 갈림"))   # 모델 사실이 받을 때마다 갈렸으면 '공시로 못 봄'이 아님 — 그대로 막음


def _recommend(rows, pre=None):
    """깔때기 끊는 선(2026-11-19 승미님 결정, 판례 정답 세트로 보정). pre는 0~2층 결과."""
    pre = pre or {"층": 2, "결과": "통과", "사유": ""}
    r2u = _r2_unconfirmed(rows)
    if pre["결과"] == "제외":
        return "제외 후보", pre["사유"]
    core_diff = [k for k in CORE if rows.get(k, {}).get("판정") == "다름"]
    if len(core_diff) >= 2:
        return "제외 후보", f"핵심 신호 {', '.join(core_diff)}가 함께 다름 — 판례상 품목·거래단계·기능이 함께 다르고 조정이 없으면 비교가능성이 부정됨(대법원 2012두23341, 수원고법 2023누16871)"
    why = [pre["사유"]] if pre["결과"] == "사람 확인" else []
    if core_diff:
        why.append(f"{SIGNALS[core_diff[0]]['이름']}({core_diff[0]})만 다름 — 차이 하나만으로 제외된 사례는 없음, 조정 가능 여부와 이익률 영향을 사람이 확인")
    unk = [k for k in CORE if rows.get(k, {}).get("판정") == "불명" and not (k == "R2" and r2u)]   # 공시로 못 본 거래단계는 막는 불명으로 세지 않음(표시만)
    core_here = [k for k in CORE if k in rows]
    if not why and core_here and len(unk) >= min(3, len(core_here)):
        why.append(f"핵심 신호 {len(core_here)}개 중 불명 {len(unk)}개({', '.join(unk)}) — 자료를 더 확보해 판정")
    elif not why and "R1" in unk and "R2" in unk:            # 품목·거래단계를 둘 다 모르면 포함하지 않음(2026-11-19 측정: 둘 다 불명인 후보가 '포함'으로 나옴)
        why.append("품목(R1)과 거래단계(R2)가 모두 불명 — 자료를 더 확보해 판정")
    elif not why and r2u and "R1" in unk:                     # 거래단계를 공시로 못 봤으면 품목까지 모른 채 포함하지 않음(판정 주체와 무관)
        why.append("품목(R1)이 불명이고 거래단계도 공시로 확인하지 못함 — 후보 품목을 확인해 판정")
    if not why and rows.get("R1", {}).get("판정") == "불명" and str(rows["R1"].get("판정 주체") or "").startswith("도구(사실 규칙)"):   # 품목을 못 정한 채 포함하지 않음(2026-12-25) — 모델이 품목을 판정하지 않으므로 낱말 기준이 없으면 사람이 봄
        why.append("품목(R1)을 도구 규칙으로 정하지 못함 — 후보 품목 문장을 보고 같은 제품군인지 사람이 확인(product_words를 넣으면 도구가 같은 잣대로 판정)")
    if not why and not r2u and rows.get("R2", {}).get("판정") == "불명" and str(rows["R2"].get("판정 주체", "")).startswith("도구"):   # 거래단계도 같음 — 제조 여부·분석대상 쪽을 모르면 포함하지 않음
        why.append("거래단계(R2)를 도구 규칙으로 정하지 못함 — 실제 제조 여부, 판매 상대(사업자·소비자)와 판매 방식을 사람이 확인")
    if not why and CODE_CONFLICT in str(rows.get("R1", {}).get("이유", "")):   # 품목 원문과 업종코드가 엇갈리면 포함하지 않음(2026-11-19)
        why.append("품목(R1) 원문과 DART 등록 업종코드가 엇갈림 — 업종코드 오등록 여부를 사람이 확인")
    d5 = [k for k in LAYER5 if rows.get(k, {}).get("판정") == "다름"]
    tail = (f" · {', '.join(d5)} 차이는 제외 사유가 아님 — 보고서에 차이와 조정 여부를 적음" if d5 else "") + (f" · {R2_UNCONFIRMED}(표시 — 막지 않음)" if r2u else "")
    if why:
        return "사람 확인", " / ".join(why) + tail
    return "포함", "다른 신호가 없음(핵심 신호 불명 2개 이하)" + tail + " — 거래단계·시장·계약 조건은 사람이 최종 확인"


MORE_INFO = {"R1": "취급 품목·제품군", "R2": "판매채널(도매·소매·온라인·면세·수출)과 판매 상대", "R3": "광고·마케팅을 누가 하는지(자체 광고비·브랜드 마케팅)",
             "R4": "연구개발 조직·자체 브랜드 보유"}


def _more_info(rows, pre, rec):
    """불명인 핵심 신호(R1~R4) 가운데 알게 되면 권고가 바뀔 수 있는 것만 — '추가 정보 확인 필요'(2026-11-19 결정: 모든 불명을 찾지 않음).
    그 신호를 가까움·다름으로 바꿔 권고를 다시 내 보고 하나라도 지금 권고와 다르면 넣는다."""
    out = []
    for k in ("R1", "R2", "R3", "R4"):
        if rows.get(k, {}).get("판정") != "불명":
            continue
        alt = {_recommend({**rows, k: {**rows[k], "판정": v}}, pre)[0] for v in ("가까움", "다름")}
        if alt - {rec}:
            out.append({"신호": k, "확인할 것": MORE_INFO[k], "알면 바뀔 수 있는 권고": sorted(alt - {rec})})
    return out


# 선별(계산 MCP tp_comparable_screen)에 넘길 막는 사유 — 사람 확인으로 남은 까닭을 전부, 사유마다 무엇을 받으면 풀리는지와 받은 공시 자료에 서술이 있는지를 적는다.
# 판매 상대 낱말은 '서술이 있는지'를 표시하는 데만 쓰고 판정에는 쓰지 않는다. '도매업·소매업'은 업종 표현이라 세지 않고 '도매업체·소매업자·소매점'은 판매 상대로 센다.
_BUYER_CUE = re.compile(r"도매|소매|대리점|총판|딜러|고객|소비자|거래처|매출처|납품|직영|가맹|채널|경로|업체에|에게")
_TRADE_NAME = re.compile(r"(?:도매|소매|상품\s*중개|무역|중개)(?:\s*(?:및|와|과|[ㆍ·・,./])\s*(?:도매|소매|상품\s*중개|무역|중개))*\s*(?:유통)?\s*업(?![체자])")     # 업종 이름('도매 및 소매업', '도매 및 상품중개업', '도매업')
BLOCK_KEY = "선별에 넘길 막는 사유"
BLOCK_NONE, BLOCK_UNREAD, BLOCK_JUDGE, BLOCK_TESTED = "공개 자료에 없음", "공개 자료에 있으나 불명", "자료는 있음 — 사람 판단 필요", "분석대상 입력에 없음"
BLOCK_NEED = {"R1": ("품목", "제품별 매출 구성(주요 제품·상품 이름과 매출 비중)"), "R2": ("거래단계", "주요 매출처 유형(누구에게 파는지 — 제조업체·대리점·소매업체·소비자)과 판매 방식"),
              "R3": ("광고·마케팅 수행", "광고선전비 금액 또는 광고·마케팅을 누가 기획·집행하는지"), "R4": ("연구개발·자체 브랜드", "연구개발비 금액 또는 연구소·자체 브랜드·특허 보유 여부"),
              "R12": ("다른 사업 비중", "부문별 매출 비중")}


def _blockers(rows, pre, c, tested=None):
    """사람 확인으로 남긴 까닭 전부 — [{사유, 상태, 까닭, 받으면_풀리는_것}]. 불명인 핵심 신호·R12, 하나만 다른 핵심 신호, 앞 층(기능 대분류·공시 숫자)의 사람 확인 사유."""
    out = []

    def add(name, state, why, need):
        out.append({"사유": name, "상태": state, "까닭": str(why)[:300], "받으면_풀리는_것": need})

    psay = str(pre.get("사유") or "") if pre.get("결과") == "사람 확인" else ""
    num2 = psay and pre.get("대분류") not in ("혼합", "판단불가")       # 앞 층 사유가 숫자 차이인 경우
    if psay and pre.get("대분류") == "판단불가":
        add("기능 대분류", f"{BLOCK_NONE}(받은 숫자 자료로 제조·유통을 가르지 못함)", psay, "매출 구성(제품·상품·용역 매출 비중) 또는 매출원가·재고 구성")
    elif psay and pre.get("대분류") == "혼합":
        add("기능 대분류 혼합", BLOCK_JUDGE, psay, "부문·기능별 매출 구분(제조와 유통 가운데 어느 쪽이 주된 기능인지)")
    elif psay:
        add("공시 숫자 차이", BLOCK_JUDGE, psay, "그 차이가 이익률에 주는 영향과 조정할 수 있는지에 대한 판단(영 제14조②·제15조④)")
    empty = not _cand_text(c)
    for k in (*CORE, "R12"):
        r = rows.get(k) or {}
        if k not in BLOCK_NEED or r.get("판정") not in ("불명", "다름"):
            continue
        name, need = BLOCK_NEED[k]
        why = str(r.get("이유", ""))
        f = r.get("사실") or {}
        if r["판정"] == "다름":
            if not (num2 and f"{SIGNALS[k]['이름']}:" in psay):          # 같은 숫자 차이를 앞 층 사유로 이미 적었으면 두 번 적지 않음
                add(name + " 다름", BLOCK_JUDGE, why, "이 차이를 조정할 수 있는지와 이익률에 주는 영향에 대한 판단")
        elif k == "R1":
            if empty or R1_NOT_FOUND in why:
                add(name, f"{BLOCK_NONE}(받은 공시 자료에 품목 서술 0)", why, need)
            elif CODE_CONFLICT in why:
                add(name, f"{BLOCK_JUDGE}(원문 품목과 등록 업종코드가 엇갈림)", why, "등록 업종코드가 실제 주된 사업과 맞는지 확인 — " + need)
            elif R1_NO_WORDS in why:
                add(name, f"{BLOCK_TESTED}(제품군을 가를 낱말 기준이 없음)", why, "분석대상 product_words(같은 제품군 낱말·다른 제품군 낱말) 또는 products에 제품군 이름")
            else:
                add(name, f"{BLOCK_UNREAD}(품목 서술은 있으나 같은 제품군인지 정하지 못함)", why, need)
        elif k == "R2":
            if _r2_unconfirmed(rows):                         # 공시로 못 본 거래단계는 막는 사유가 아님 — '회사에 확인할 것'으로 따로 넘김(2026-12-26)
                continue
            if f.get("후보 제조") == "불명":
                add("제조 여부", f"{BLOCK_NONE}(후보 원문이 없음)" if empty else f"{BLOCK_UNREAD}(사업 목적 문구만 있거나 외주·자체 생산이 섞여 있음)", why, "생산설비·외주 생산 여부(직접 만드는지 사서 파는지)")
                continue
            if not f.get("후보 거래단계"):
                rel = [x for x in f.get("거래단계 관련 문장") or [] if _BUYER_CUE.search(_TRADE_NAME.sub(" ", _TRADE_LABEL.sub(" ", x)))]     # '도소매업·도매업' 같은 업종 표현은 판매 상대 서술이 아님
                add(name, f"{BLOCK_UNREAD}(판매 상대가 나오는 문장 {len(rel)}개 — 읽어서 facts로 넣으면 도구가 비교)" if rel else f"{BLOCK_NONE}(받은 공시 자료에 판매 상대가 적힌 문장 0)", why, need)
            if not f.get("분석대상 거래단계"):
                add("분석대상 거래단계", f"{BLOCK_TESTED}(분석대상 쪽 거래단계 사실이 없음 — 후보 쪽만으로는 비교하지 못함)", why, "분석대상이 누구에게 파는지 적힌 문장을 인용문과 함께 facts로(대상: 분석대상)")
        elif k == "R12":
            add(name, f"{BLOCK_NONE}(후보 원문이 없음)" if empty else f"{BLOCK_UNREAD}(다른 사업·부문 서술은 있으나 비중을 알 수 없음)", why, "사업의 개요 원문 또는 " + need if empty else need)
        elif not f:
            add(name, f"{BLOCK_UNREAD}(도구가 정하지 못함)", why, need)
        else:                                               # 광고·연구개발 — 후보 쪽과 분석대상 쪽을 따로 적음(한쪽만 풀어서는 풀리지 않으므로)
            amt, word = {"R3": ("advert", "광고선전비"), "R4": ("rnd", "연구개발비")}[k]
            ca, ta = c.get(amt) is not None, (tested or {}).get(amt) is not None      # 숫자 판정은 양쪽 금액이 다 있어야 함 — 이미 넣은 쪽 금액을 다시 받으라고 적지 않음
            num = f"분석대상의 {word}/매출" if ca else f"후보의 {word}/매출" if ta else f"양쪽의 {word}/매출"
            if f.get("후보 엇갈림"):
                add(name, f"{BLOCK_JUDGE}(후보 원문 낱말과 모델이 읽은 사실이 엇갈림)", "후보 원문 낱말로는 직접 수행·보유인데 모델이 읽은 사실은 반대라 엇갈림", "후보 원문의 해당 문장을 사람이 확인 — 또는 " + num)
            elif f.get("후보 쪽 서술") == "없음" and ca:
                add(name, f"{BLOCK_UNREAD}(후보 {word} 금액은 있으나 후보 원문에 서술이 없고 분석대상 금액이 없어 숫자로 비교하지 못함)", why, f"분석대상의 {word}/매출 — 또는 후보가 직접 하는지 서술")
            elif f.get("후보 쪽 서술") == "없음":
                add(name, f"{BLOCK_NONE}(받은 공시 자료에 서술·금액 0)", why, num + ("(분석대상 금액은 이미 있음)" if ta else "") + " — 또는 " + need.split(" 또는 ")[-1])
            if f.get("분석대상 엇갈림"):
                add("분석대상 " + name, f"{BLOCK_JUDGE}(분석대상 입력이 엇갈림)", "분석대상 입력에 제한적 역할(또는 없음) 표시와 직접 수행·보유 서술이 함께 있음", "분석대상 입력 정리(제한적 역할 표시와 직접 수행 서술 가운데 맞는 쪽)")
            elif f.get("분석대상 쪽 서술") == "없음" and ta:
                add("분석대상 " + name, f"{BLOCK_TESTED}(분석대상 {word} 금액은 있으나 서술이 없고 후보 금액이 없어 숫자로 비교하지 못함)", "분석대상 입력에 이 기능을 직접 하는지 서술이 없음", f"후보의 {word}/매출 — 또는 분석대상이 이 기능을 직접 하는지(tested 입력의 서술)")
            elif f.get("분석대상 쪽 서술") == "없음":
                add("분석대상 " + name, f"{BLOCK_TESTED}(분석대상 입력에 서술이 없음)", "분석대상 입력에 이 기능을 직접 하는지 서술이 없음", f"분석대상이 이 기능을 직접 하는지(tested 입력의 서술) — 또는 {num}")
    return out


def _r2_marks(rows):
    """공시로 확인하지 못한 거래단계 — 막는 사유가 아니라 표시. 선별 후보 행의 review_marks 칸에 그대로 넣으면 결과와 회사별 확인 질문지에 실림."""
    r = rows.get("R2") or {}
    rel = [x for x in (r.get("사실") or {}).get("거래단계 관련 문장") or [] if _BUYER_CUE.search(_TRADE_NAME.sub(" ", _TRADE_LABEL.sub(" ", x)))]
    state = (f"{BLOCK_UNREAD}(판매 상대가 나오는 문장 {len(rel)}개 — 모델이 거래단계 사실로 뽑지 못함)" if rel else f"{BLOCK_NONE}(받은 공시 자료에 판매 상대가 적힌 문장 0)")
    return [{"사유": "거래단계", "상태": state, "까닭": R2_UNCONFIRMED + " — " + str(r.get("이유", ""))[:200], "받으면_풀리는_것": BLOCK_NEED["R2"][1], "처리": R2_MARK_NOTE}]


def _confidence(rows):
    if not rows:
        return "낮음"
    confs = [r.get("확신도", "높음") for r in rows.values()]
    if "낮음" in confs or sum(r["판정"] == "불명" for r in rows.values()) >= 2:
        return "낮음"
    return "보통" if "보통" in confs else "높음"


def _group_checks(tested, cands, results, decisions):
    out = []
    inc = [r for r in results if r["권고"] == "포함"]
    if len(inc) < 5:
        out.append({"검사": "표본 수", "결과": f"포함 권고 {len(inc)}개 — 표본이 적으면 편차 원인을 분석(조심 2017서2666)"})
    if decisions:
        reasons = {d.get("name"): str(d.get("reason", "")) for d in decisions if isinstance(d, dict)}
        kept = [r["후보"] for r in results if r["후보"] not in reasons]
        for n, why in reasons.items():
            words = [w for w in re.findall(r"[가-힣A-Za-z]{2,}", why) if len(w) >= 2][:6]
            hits = [k for k in kept if any(w in str(next((c.get("description", "") for c in cands if c["name"] == k), "")) for w in words)]
            if hits:
                out.append({"검사": "정성 선정 일관성", "결과": f"'{n}'을 뺀 사유({why[:60]})의 낱말이 남긴 후보 {hits}의 설명에도 있음 — 같은 잣대인지 확인(수원고법 2023누16871)"})
    out.append({"검사": "연도", "결과": "후보는 사업연도별로 판정 — 다른 연도에 선정되지 않았다는 이유로 빼지 않음(조심 2023서9158)"})
    return out
