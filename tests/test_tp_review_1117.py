"""tp_comparability_review — 비교가능성 AI 권고(2026-11-17).

정답 세트는 tests/fixtures/tp_review_gold.json(판례가 비교대상 적정성을 판단한 후보 12개). 여기서는 모델 없이
'정답 신호대로 판정했을 때 규칙 권고가 판례 결론과 맞는지'와 근거 대조·입력 검사를 본다. Solar 정확도는 eval/tp_review_eval.py.
"""
import json
import os

import pytest

from korean_tax_mcp import solar
from korean_tax_mcp import tp_review as T

GOLD = json.load(open(os.path.join(os.path.dirname(__file__), "fixtures", "tp_review_gold.json"), encoding="utf-8"))["문항"]


@pytest.fixture(autouse=True)
def _host_ai(monkeypatch):
    monkeypatch.setattr(solar, "mode", lambda: "host_ai")


def _ideal(item):
    """정답 신호 중 모델 몫(문장 신호)을 원문 첫 문장 인용으로 채운 판정."""
    c = item["candidate"]
    quote = c["description"].split(".")[0]
    rows = [{"후보": c["name"], "신호": k, "판정": v, "이유": "정답 세트", "근거 문장": quote, "확신도": "높음"}
            for k, v in item["정답 신호"].items() if k in T.TEXT_SIGNALS]
    return {"판정": rows}


@pytest.mark.parametrize("item", GOLD, ids=[g["id"] for g in GOLD])
def test_rule_recommendation_matches_case_law(item):
    r = T.review(item["tested"], [item["candidate"]], judgments=_ideal(item))
    assert "error" not in r, r
    rec = r["후보별 권고"][0]
    assert rec["권고"] in item["허용 권고"], (item["id"], rec["권고"], rec["이유"])
    assert rec["권고"] == item["정답 권고"], (item["id"], rec["권고"], rec["이유"])
    got = {s["신호"]: s["판정"] for s in rec["신호"]}
    for k, v in item["정답 신호"].items():
        assert got.get(k) == v, (item["id"], k, got)


def test_numeric_signals_judged_by_tool_without_model():
    g = next(x for x in GOLD if x["id"] == "G01")
    r = T.review(g["tested"], [g["candidate"]], judgments={"판정": []})
    s = {x["신호"]: x for x in r["후보별 권고"][0]["신호"]}
    assert s["R3"]["판정"] == "다름" and s["R3"]["판정 주체"] == "도구(숫자)" and "관행 기본값" in s["R3"]["기준"]
    assert any(c["문서번호"] == "대법원-2024-두-54065" and c.get("링크") for c in s["R3"]["근거"]["판례"])
    assert any("시행규칙 제6조제1항제2호" in x for x in s["R3"]["근거"]["법령"]) and s["R3"]["근거"]["OECD"] and s["R3"]["근거"]["국세청 실무"]


def test_fabricated_quote_downgraded_to_unknown():
    g = next(x for x in GOLD if x["id"] == "G02")
    j = {"판정": [{"후보": g["candidate"]["name"], "신호": "R16", "판정": "다름", "이유": "x",
                 "근거 문장": "건강보조식품만 취급하는 회사이다", "확신도": "높음"}]}
    r = T.review(g["tested"], [g["candidate"]], judgments=j)
    s = {x["신호"]: x for x in r["후보별 권고"][0]["신호"]}
    assert s["R16"]["판정"] == "불명" and s["R16"]["원문 확인"].startswith("원문에 없음") and s["R16"]["확신도"] == "낮음"   # 모델이 판정하는 참고 신호로 봄 — 품목은 규칙이 정함


def test_quote_from_tested_text_accepted_and_whitespace_ignored():
    g = next(x for x in GOLD if x["id"] == "G02")
    j = {"판정": [{"후보": g["candidate"]["name"], "신호": "R16", "판정": "다름", "이유": "x", "근거 문장": "다단계판매원에게  판매하는", "확신도": "보통"}]}
    s = {x["신호"]: x for x in T.review(g["tested"], [g["candidate"]], judgments=j)["후보별 권고"][0]["신호"]}
    assert s["R16"]["판정"] == "다름" and s["R16"]["원문 확인"] == "원문 일치"      # 인용 대조는 모델이 판정하는 참고 신호로 봄 — 핵심 신호는 사실 규칙이 정함(2026-12-25)


def test_unrequested_signal_or_candidate_ignored():
    g = next(x for x in GOLD if x["id"] == "G01")
    j = {"판정": [{"후보": "없는 회사", "신호": "R1", "판정": "다름"}, {"후보": g["candidate"]["name"], "신호": "R3", "판정": "가까움"}]}
    r = T.review(g["tested"], [g["candidate"]], judgments=j)
    assert len(r["무시한 판정"]) == 2      # R3는 숫자로 도구가 판정했으므로 모델 판정을 받지 않음
    s = {x["신호"]: x for x in r["후보별 권고"][0]["신호"]}
    assert s["R3"]["판정"] == "다름"


def test_host_ai_step1_returns_package():
    g = next(x for x in GOLD if x["id"] == "G05")
    r = T.review(g["tested"], [g["candidate"]])
    assert r["mode"] == "host_ai" and r["단계"].startswith("1/2")
    n_ = g["candidate"]["name"]
    assert "R2" in r["판정할 신호"][n_] and not {"R1", "R3", "R4"} & set(r["판정할 신호"][n_])        # 사실 규칙이 정한 신호는 묻지 않음, 못 정한 거래단계는 물음(2026-12-25)
    assert {k: v["판정"] for k, v in r["사실 규칙 판정(도구)"][n_].items()} == {"R1": "가까움", "R3": "다름", "R4": "다름", "R12": "가까움"}
    assert r["도구가 못 정한 핵심 신호"]["후보별"][n_] == ["R2"] and "모델은 이 신호를 판정하지 않으므로" in r["판정 방식"]
    r0 = T.review(g["tested"], [{"name": "빈말", "description": "당사는 2001년에 설립되었다."}])     # 품목 서술이 없으면 도구가 못 정함 — 그 신호만 물음
    assert "R1" in r0["판정할 신호"]["빈말"] and "R1" in r0["도구가 못 정한 핵심 신호"]["후보별"]["빈말"]
    assert "글자 그대로" in r["판단 안내"] and "AI 생성" in r["판단 안내"]
    assert r["후보 원문"][0]["description"] == g["candidate"]["description"]


def test_missing_judgment_becomes_unknown_and_needs_review():
    g = next(x for x in GOLD if x["id"] == "G12")
    r = T.review(g["tested"], [{"name": "빈말", "description": "당사는 2001년에 설립되었다."}], judgments={"판정": []})   # 원문에 품목·거래 서술이 없어 규칙도 못 정함
    rec = r["후보별 권고"][0]
    assert rec["권고"] == "사람 확인" and rec["확신도"] == "낮음"


def test_rules_override_and_validation():
    g = next(x for x in GOLD if x["id"] == "G10")
    j = _ideal(g)
    r = T.review(g["tested"], [g["candidate"]], judgments=j, rules={"ratio_high": 10})
    assert r["후보별 권고"][0]["권고"] == "포함" and r["기준값"]["ratio_high"]["값"] == 10
    assert "error" in T.review(g["tested"], [g["candidate"]], rules={"mix_max_diff": 0.1})
    assert "error" in T.review({"role": "유통"}, [g["candidate"]])
    assert "error" in T.review(g["tested"], [])
    assert "error" in T.review(g["tested"], [{"name": "a"}, {"name": "a"}])
    assert "error" in T.review(g["tested"], [{"name": "a", "advert": "많음"}])
    assert "error" in T.review(g["tested"], [{"name": f"c{i}"} for i in range(21)])


def test_group_checks_consistency_and_sample():
    t = {"role": "판매", "products": "화학 기초제품", "channel": "1차 도매"}
    cands = [{"name": "갑", "description": "직영 소매 매장을 운영하는 화학제품 판매업체"}, {"name": "을", "description": "화학 기초제품 1차 도매"}]
    j = {"판정": [{"후보": n, "신호": k, "판정": "가까움", "근거 문장": "화학", "확신도": "높음"} for n in ("갑", "을") for k in ("R1", "R2", "R3", "R4", "R12")]}
    r = T.review(t, cands, judgments=j, decisions=[{"name": "병", "reason": "직영 소매 매장 운영"}])
    checks = {c["검사"]: c["결과"] for c in r["묶음 검사"]}
    assert "갑" in checks["정성 선정 일관성"] and "표본" in checks["표본 수"] and "2023서9158" in checks["연도"]


def test_server_tool_registered():
    from korean_tax_mcp import server as S
    tools = {t.name for t in S.mcp._tool_manager.list_tools()} if hasattr(S.mcp, "_tool_manager") else None
    r = S.tp_comparability_review(GOLD[5]["tested"], [GOLD[5]["candidate"]], judgments=_ideal(GOLD[5]))
    assert r["후보별 권고"][0]["권고"] == "포함"
    if tools is not None:
        assert "tp_comparability_review" in tools


def test_labeled_multi_quote_checked_piece_by_piece():
    g = next(x for x in GOLD if x["id"] == "G05")
    n = g["candidate"]["name"]
    ok = {"후보": n, "신호": "R16", "판정": "다름", "근거 문장": "후보: TV 광고 등 마케팅을 직접 기획·집행한다.", "분석대상 근거": "마케팅 전략은 본사가 정함", "확신도": "높음"}
    note = {"후보": n, "신호": "R17", "판정": "다름", "근거 문장": "분석대상: (자체 브랜드 언급 없음) / 후보: 자체 브랜드를 보유하고", "확신도": "보통"}
    bad = {"후보": n, "신호": "R15", "판정": "다름", "근거 문장": "후보: 소형가전을 수입해 / 분석대상: 대형가전", "확신도": "높음"}
    s = {x["신호"]: x for x in T.review(g["tested"], [g["candidate"]], judgments={"판정": [ok, note, bad]})["후보별 권고"][0]["신호"]}
    assert s["R16"]["원문 확인"] == "원문 일치" and s["R17"]["원문 확인"] == "원문 일치"
    assert s["R15"]["판정"] == "불명"
    assert s["R3"]["판정 주체"] == s["R4"]["판정 주체"] == "도구(사실 규칙)" and s["R3"]["판정"] == s["R4"]["판정"] == "다름"   # 핵심 신호는 사실 규칙이 정함


def test_solar_called_in_small_chunks_and_failed_chunk_isolated(monkeypatch):
    """실제 공시 후보 10개를 한 번에 보내면 Solar 답이 잘려 전체가 실패했음(2026-11-17) — 묶음으로 나누고 실패한 묶음만 불명."""
    monkeypatch.setattr(solar, "mode", lambda: "solar_cloud")
    monkeypatch.setattr(solar, "where", lambda *a: "Solar(테스트)")
    t = {"role": "판매", "products": "화장품", "channel": "도매"}
    cands = [{"name": f"c{i}", "description": f"화장품 도매 {i}"} for i in range(7)]
    calls, prompts = [], []

    def fake(prompt, max_tokens=0, timeout=0):
        names = [c["name"] for c in cands if f"[{c['name']}]" in prompt]
        calls.append(names)
        prompts.append(prompt)
        if "c3" in names:
            raise ValueError("Expecting ',' delimiter")
        return {"판정": [{"후보": n, "신호": "R16", "판정": "가까움", "근거 문장": "화장품 도매", "확신도": "높음"} for n in names]}

    monkeypatch.setattr(solar, "chat_json", fake)
    r = T.review(t, cands)
    assert [len(c) for c in calls] == [T.SOLAR_CHUNK] * 3 + [1] and "error" not in r   # 모델에는 참고 신호 묶음만 물음(핵심 신호는 사실 규칙) — 실패한 후보 묶음은 한 번 다시
    assert all("R1 취급 품목" not in p_ for p_ in prompts)
    assert sorted(k for g in T.SIGNAL_GROUPS for k in g) == sorted(T.TEXT_SIGNALS)
    assert set(r["판정 실패 후보"]["후보"]) == {"c3", "c4", "c5"}
    by = {x["후보"]: {s["신호"]: s for s in x["신호"]} for x in r["후보별 권고"]}
    # 실패 묶음 격리는 모델만 판정하는 R16으로 본다 — 핵심 신호는 사실 규칙이 정하므로 실패 묶음이어도 도구 판정
    assert by["c0"]["R16"]["판정"] == "가까움" and by["c3"]["R16"]["판정"] == "불명" and "Solar 판정 실패" in by["c3"]["R16"]["이유"]
    assert by["c3"]["R2"]["판정"] == "불명" and by["c3"]["R2"]["판정 주체"] == "도구(사실 규칙)"      # 거래단계는 도구가 문장으로 정하지 않음
    assert by["c3"]["R1"]["판정"] == "가까움" and by["c3"]["R1"]["판정 주체"] == "도구(원문 낱말)"


def test_solar_all_chunks_failed_returns_error(monkeypatch):
    monkeypatch.setattr(solar, "mode", lambda: "solar_cloud")
    monkeypatch.setattr(solar, "chat_json", lambda *a, **k: (_ for _ in ()).throw(ValueError("bad json")))
    r = T.review({"role": "판매"}, [{"name": "a", "description": "x"}])
    assert "error" in r and "모두" in r["error"]


def test_stitched_quote_partial_match_keeps_verdict_but_fabrication_still_unknown():
    g = next(x for x in GOLD if x["id"] == "G01")
    n = g["candidate"]["name"]
    stitched = {"후보": n, "신호": "R17", "판정": "다름", "확신도": "높음",
                "근거 문장": "생활용품·가전 등 약 50만 개 품목을 취급하는 종합 도매업체이다. 직영점을 운영하며 소매 판매도 한다.",
                "분석대상 근거": "침구청소기 단일 품목만 판매"}
    fake = {"후보": n, "신호": "R16", "판정": "다름", "확신도": "높음", "근거 문장": "백화점 명품관에서 고가 의류를 판다"}
    s = {x["신호"]: x for x in T.review(g["tested"], [g["candidate"]], judgments={"판정": [stitched, fake]})["후보별 권고"][0]["신호"]}
    assert s["R17"]["판정"] == "다름" and s["R17"]["원문 확인"].startswith("일부 일치") and s["R17"]["확신도"] == "보통"
    assert s["R16"]["판정"] == "불명"


def test_source_layers_cover_all_statutory_factors_and_resolve():
    """신호 근거 층(2026-11-17): 시행규칙 제6조① 분석요소 7개가 모두 신호로 덮이고, OECD 문단·판례 번호는 실제로 조회된다."""
    import re
    from korean_tax_mcp import oecd_tpg
    from korean_tax_mcp import tp_report
    m = T._DATA["분석요소 대응"]
    assert [k for k in m if k[0].isdigit()] == [f"{i}호" + k.split("호", 1)[1] for i, k in zip(range(1, 8), [k for k in m if k[0].isdigit()])]
    assert all(all(x in T.SIGNALS for x in v) for k, v in m.items() if k != "설명")
    cases = set(T._case_index())
    for sid, sig in T.SIGNALS.items():
        layers = sig.get("근거 층", {})
        assert layers.get("법령") or layers.get("OECD"), sid
        assert set(sig["판례"]) <= cases, (sid, set(sig["판례"]) - cases)
        for ref in layers.get("OECD", []):
            para = re.match(r"(\d+\.\d+)", ref).group(1)
            assert oecd_tpg.lookup(para).get("결과"), (sid, para)
        for ref in layers.get("법령", []):
            assert re.search(r"시행(령|규칙) 제\d+조", ref), (sid, ref)


def test_new_signals_requested_from_model_and_noncore():
    g = next(x for x in GOLD if x["id"] == "G06")
    r = T.review(g["tested"], [g["candidate"]])
    assert {"R15", "R16", "R17"} <= set(r["판정할 신호"][g["candidate"]["name"]])
    assert not any(T.SIGNALS[k]["핵심"] for k in ("R15", "R16", "R17"))
    assert "분석요소 대응" in r and "근거 층" in r["신호 설명"]["R16"]


def test_r12_scope_is_within_candidate_and_sent_to_model():
    """R12는 후보 자기 안의 부문 혼재만 — 업종 차이(R1)·제조/유통(R2)을 겹쳐 세지 않게 판정 범위로 알림."""
    scope = T.SIGNALS["R12"]["판정 범위"]
    assert "R1" in scope and "R2" in scope and "10%" in scope and "한 사업만" in scope
    g = next(x for x in GOLD if x["id"] == "G06")
    assert "한 사업만" in T._prompt(g["tested"], [g["candidate"]], {g["candidate"]["name"]: ["R12"]}, group=("R12",))


def test_quote_with_added_subject_keeps_verdict_but_rewritten_sentence_unknown():
    """근거 대조(2026-11-18): 원문 문장 앞에 '당사는'을 붙여 옮긴 인용은 판정을 지키고 확신도만 낮춘다. 새로 쓴 문장은 불명, 모델의 원래 판정을 남긴다.
    화장품 74곳 3번 측정에서 '원문에 없음'으로 낮춘 89건 중 44건이 앞의 경우, 12건이 뒤의 경우였다."""
    cand = {"name": "가", "description": "화장품 제조 및 도소매업을 주요 사업으로 영위하고 있습니다. 주식회사 가(이하 당사)는 2011년 설립되어 화장품 제조 및 판매를 주된 사업으로 영위하고 있는 중소기업으로서"}
    tested = {"role": "판매", "products": "해외 브랜드 화장품 완제품", "channel": "수입해 국내 도매"}
    added = {"후보": "가", "신호": "R16", "판정": "다름", "확신도": "높음", "근거 문장": "당사는 화장품 제조 및 도소매업을 주요 사업으로 영위하고 있습니다."}   # R4·R2는 원문 서술 규칙(2026-11-19)이 따로 있어 대조만 보는 신호로
    rewritten = {"후보": "가", "신호": "R3", "판정": "가까움", "확신도": "높음", "근거 문장": "당사의 주된 사업은 화장품 제조 및 판매입니다."}   # R1은 원문 낱말 규칙이 먼저 정하므로 모델 판정 신호 R3로 대조
    s = {x["신호"]: x for x in T.review(tested, [cand], judgments={"판정": [added, rewritten]})["후보별 권고"][0]["신호"]}
    assert s["R16"]["판정"] == "다름" and s["R16"]["원문 확인"].startswith("일부 일치") and s["R16"]["확신도"] == "보통" and "AI 원래 판정" not in s["R16"]
    assert s["R3"]["판정"] == "불명" and "새로 쓴 문장" in s["R3"]["원문 확인"] and s["R3"]["AI 원래 판정"] == "가까움"


def test_quote_of_tested_input_fields_accepted():
    """모델이 분석대상 입력 칸을 이름째 근거로 인용('limited_risk: true')해도 입력에 있는 값이면 원문 일치 — 없는 값이면 불명."""
    cand = {"name": "가", "description": "주요사업 내용 : 화장품 판매"}
    tested = {"role": "판매", "limited_risk": True, "products": "해외 브랜드 화장품 완제품", "channel": "수입해 국내 도매", "description": "제조·연구개발 없음, 자체 브랜드 없음"}
    def run(q):
        j = {"판정": [{"후보": "가", "신호": "R2", "판정": "다름", "확신도": "높음", "근거 문장": q}]}
        return next(x for x in T.review(tested, [cand], judgments=j)["후보별 권고"][0]["신호"] if x["신호"] == "R2")
    for q in ("limited_risk: true", "주요사업 내용 : 화장품 판매 / role: 판매, limited_risk: true, 제조·연구개발 없음, 자체 브랜드 없음", "분석대상 description: 제조·연구개발 없음, 자체 브랜드 없음"):
        r = run(q)
        assert r["판정"] == "다름" and r["원문 확인"] == "원문 일치", (q, r)
    r = run("limited_risk: false")
    assert r["판정"] == "불명" and r["AI 원래 판정"] == "다름"


def test_quote_of_question_or_other_candidate_is_unknown_with_reason():
    a = {"name": "가", "description": "주요사업 내용 : 화장품 판매"}
    b = {"name": "나", "description": "당사는 제조, 브랜드, 유통이라는 Total-Value Chain을 보유하고 있습니다."}
    tested = {"role": "판매", "limited_risk": True, "products": "해외 브랜드 화장품 완제품"}
    j = {"판정": [{"후보": "가", "신호": "R15", "판정": "다름", "확신도": "높음", "근거 문장": T.SIGNALS["R15"]["묻는 것"]},
                 {"후보": "가", "신호": "R2", "판정": "다름", "확신도": "높음", "근거 문장": "당사는 제조, 브랜드, 유통이라는 Total-Value Chain을 보유하고 있습니다."}]}
    s = {x["신호"]: x for x in T.review(tested, [a, b], judgments=j)["후보별 권고"][0]["신호"]}
    assert s["R15"]["판정"] == "불명" and "질문 문장" in s["R15"]["원문 확인"]
    assert s["R2"]["판정"] == "불명" and "다른 후보의 문장" in s["R2"]["원문 확인"]


def test_quote_with_ellipsis_checked_piece_by_piece():
    cand = {"name": "가", "description": "가는 화장품 판매사업을 전개하고 있는 화장품 전문기업으로서 1993년 설립되었으며 색조 브랜드 중심으로 다양한 브랜드를 전개하고 있습니다."}
    j = {"판정": [{"후보": "가", "신호": "R3", "판정": "가까움", "확신도": "높음", "근거 문장": "가는 화장품 판매사업을 전개하고 있는 화장품 전문기업으로서... 색조 브랜드 중심으로 다양한 브랜드를 전개하고 있습니다."}]}
    s = {x["신호"]: x for x in T.review({"role": "판매", "products": "화장품"}, [cand], judgments=j)["후보별 권고"][0]["신호"]}
    assert s["R3"]["판정"] == "가까움" and s["R3"]["원문 확인"] == "원문 일치"   # R1은 원문 낱말 규칙이 먼저 정하므로 인용 대조는 R3로


def test_r15_without_risk_statement_is_unknown():
    """R15 위험: 후보 근거에 위험 서술(재고·반품·가격변동·채권)이 없으면 '제조사라 위험을 질 것'처럼 미룬 판정은 불명(2026-11-18 결정) — 위험 서술이 있으면 그대로."""
    a = {"name": "가", "description": "당사는 색조화장품 OEM/ODM 제조 및 판매를 주요 사업으로 영위하고 있습니다."}
    b = {"name": "나", "description": "당사는 완제품 재고를 자기 책임으로 보유하며 반품 위험을 부담합니다."}
    tested = {"role": "판매", "limited_risk": True, "products": "해외 브랜드 화장품 완제품"}
    j = {"판정": [{"후보": "가", "신호": "R15", "판정": "다름", "확신도": "높음", "근거 문장": "당사는 색조화장품 OEM/ODM 제조 및 판매를 주요 사업으로 영위하고 있습니다. / limited_risk: true"},
                 {"후보": "나", "신호": "R15", "판정": "다름", "확신도": "높음", "근거 문장": "당사는 완제품 재고를 자기 책임으로 보유하며 반품 위험을 부담합니다."}]}
    rec = {x["후보"]: {s["신호"]: s for s in x["신호"]} for x in T.review(tested, [a, b], judgments=j)["후보별 권고"]}
    ra, rb = rec["가"]["R15"], rec["나"]["R15"]
    assert ra["판정"] == "불명" and ra["AI 원래 판정"] == "다름" and "위험 서술" in ra["원문 확인"]
    assert rb["판정"] == "다름" and "AI 원래 판정" not in rb


def test_r12_single_business_unknown_becomes_close():
    """R12 사업부문: 원문에 다른 사업·부문 서술이 없으면 한 사업만 하는 회사로 보고 가까움(2026-11-18 결정) — 부문 서술이 있거나 원문이 비면 모델 판정 그대로."""
    one = {"name": "가", "description": "당사는 화장품 제조 및 판매를 주된 사업으로 영위하고 있습니다."}
    seg = {"name": "나", "description": "당사의 사업부문은 화장품 부문과 부동산 임대 부문으로 구성됩니다."}
    empty = {"name": "다", "description": ""}
    j = {"판정": [{"후보": n, "신호": "R12", "판정": "불명", "확신도": "낮음", "근거 문장": ""} for n in ("가", "나", "다")]}
    rec = {x["후보"]: {s["신호"]: s for s in x["신호"]} for x in T.review({"role": "판매", "products": "화장품"}, [one, seg, empty], judgments=j)["후보별 권고"]}
    assert rec["가"]["R12"]["판정"] == "가까움" and "한 사업" in rec["가"]["R12"]["이유"] and rec["가"]["R12"]["판정 주체"] == "도구(사실 규칙)"
    assert rec["나"]["R12"]["판정"] == "불명"
    assert rec["다"]["R12"]["판정"] == "불명"


def test_r2_manufacturing_decided_by_source_words():
    """R2(2026-11-18 결정): 제조 여부만 원문 낱말로 도구가 정함 — 공장·CGMP 서술이면 다름, '제조 및 판매업 영위' 같은 사업 목적 문구만 있으면 불명(2차 자료로 확인).
    외주생산 브랜드사·제조 말이 없는 유통사는 판매 상대 비교라 모델 판정을 그대로 씀."""
    tested = {"role": "판매", "limited_risk": True, "products": "해외 브랜드 화장품 완제품", "channel": "해외 본사 완제품을 수입해 국내 유통업체·면세점에 도매", "description": "제조·연구개발 없음, 자체 브랜드 없음"}
    cands = [{"name": n, "description": d} for n, d in (
        ("공장", "당사는 CGMP 인증 공장에서 화장품을 생산하여 고객사에 공급합니다."),
        ("목적", "당사는 화장품 제조 및 판매업을 영위하고 있습니다."),
        ("외주", "당사는 별도의 공장시설을 보유하고 있지 아니한 무공장 제조업체로서 외주생산한 제품을 국내 유통업체에 공급합니다."),
        ("유통", "해외 브랜드 화장품을 수입해 국내 유통업체에 판매합니다."))]
    model = {"공장": "가까움", "목적": "다름", "외주": "가까움", "유통": "가까움"}
    j = {"판정": [{"후보": c["name"], "신호": "R2", "판정": model[c["name"]], "확신도": "높음", "근거 문장": c["description"]} for c in cands]}
    rec = {x["후보"]: {s["신호"]: s for s in x["신호"]} for x in T.review(tested, cands, judgments=j)["후보별 권고"]}
    assert rec["공장"]["R2"]["판정"] == "다름" and rec["공장"]["R2"]["판정 주체"] == "도구(원문 낱말)" and rec["공장"]["R2"]["AI 판정"] == "가까움"
    assert rec["목적"]["R2"]["판정"] == "불명" and rec["목적"]["R2"]["사실"]["후보 제조"] == "불명" and "2차" in rec["목적"]["R2"]["이유"]
    assert rec["외주"]["R2"]["판정"] == "가까움" and rec["외주"]["R2"]["사실"]["후보 제조"] == "안 함" and rec["외주"]["R2"]["판정 주체"] == "AI(문장)"   # 부정이 섞인 문장의 거래단계 낱말은 읽지 않음 — 원문으로 확인되는 판정을 받음
    assert rec["유통"]["R2"]["판정"] == "가까움" and rec["유통"]["R2"]["사실"]["후보 제조"] == "언급 없음"


def test_r2_range_text_says_outsourced_brand_is_not_manufacturer():
    assert "무공장 브랜드사" in T.SIGNALS["R2"]["판정 범위"]


def test_r2_manufacturing_uses_production_clue_first():
    """2차 자료(2026-11-18): 사업보고서 '원재료 및 생산설비'의 단서가 있으면 사업 목적 문구보다 먼저 — 외주 문장만 안 함, 생산능력만 직접 제조, 둘 다면 불명."""
    tested = {"role": "판매", "products": "해외 브랜드 화장품 완제품", "channel": "수입해 국내 유통업체에 도매"}
    base = "당사는 화장품 제조 및 판매업을 영위하고 있습니다."
    cands = [{"name": "외주", "description": base, "production": {"no_own_facility": ["자체 생산설비 없이 OEM방식으로 제품을 생산하고 있습니다"], "own_production": []}},
             {"name": "생산", "description": base, "production": {"no_own_facility": [], "own_production": ["생산능력 (단위 : 천개) 시트마스크 44,120"]}},
             {"name": "혼재", "description": base, "production": {"no_own_facility": ["화장품은 외주 생산을 하고 있어"], "own_production": ["생산능력 (단위 : 백만원) 판넬 67,816"]}},
             {"name": "없음", "description": base}]
    j = {"판정": [{"후보": c["name"], "신호": "R2", "판정": "가까움", "확신도": "높음", "근거 문장": base} for c in cands]}
    rec = {x["후보"]: {s["신호"]: s for s in x["신호"]} for x in T.review(tested, cands, judgments=j)["후보별 권고"]}
    assert rec["외주"]["R2"]["판정"] == "가까움" and rec["외주"]["R2"]["사실"]["후보 제조"] == "안 함"
    assert rec["생산"]["R2"]["판정"] == "다름" and "원재료 및 생산설비" in rec["생산"]["R2"]["근거 문장"]
    assert rec["혼재"]["R2"]["판정"] == "불명"
    assert rec["없음"]["R2"]["판정"] == "불명" and "2차" in rec["없음"]["R2"]["이유"]


def test_r2_unlisted_machinery_account_absent_means_no_manufacturing():
    """비상장(2026-11-18): 감사보고서 유형자산 주석에 기계장치 계정이 없으면 직접 제조 안 함 — 있으면 금액을 아직 안 읽어 사업 목적 문구 규칙(불명)으로."""
    tested = {"role": "판매", "products": "해외 브랜드 화장품 완제품", "channel": "수입해 국내 유통업체에 도매"}
    base = "회사는 화장품 제조 및 판매업을 영위하고 있습니다."
    cands = [{"name": "없음", "description": base, "production": {"machinery_account": "없음", "machinery_evidence": "유형자산 주석에 기계장치·기계설비·생산설비 계정 없음"}},
             {"name": "있음", "description": base, "production": {"machinery_account": "있음", "machinery_evidence": "기계장치 6년"}}]
    j = {"판정": [{"후보": c["name"], "신호": "R2", "판정": "가까움", "확신도": "높음", "근거 문장": base} for c in cands]}
    rec = {x["후보"]: {s["신호"]: s for s in x["신호"]} for x in T.review(tested, cands, judgments=j)["후보별 권고"]}
    assert rec["없음"]["R2"]["사실"]["후보 제조"] == "안 함" and rec["없음"]["R2"]["판정"] == "가까움"
    assert rec["있음"]["R2"]["판정"] == "불명"


def test_keyword_scope_paren_subitem_is_not_ho():
    """목 아래 세목 '7)'을 호 '제7호'로 읽지 않는다 — 국가계약법 시행령 제26조 디지털서비스는 제1항 제5호 아목."""
    from korean_tax_mcp import law
    body = ("제26조(수의계약에 의할 수 있는 경우)\n① 다음 각 호와 같다.\n"
            "1. 첫째 경우\n가. 첫 목\n"
            "5. 비효율적인 경우로서 다음 각 목의 경우\n가. 다음의 어느 하나에 해당하는 계약\n"
            "1) 추정가격 2천만원 이하\n7) 청년창업기업과 체결하는 계약\n"
            "나. 재외공관 물품\n아. 디지털서비스에 관한 계약을 하는 경우\n"
            "② 둘째 항")
    hit = law._keyword_scope(body, "디지털서비스", "제26조")
    assert hit and hit[1] == ["제1항 제5호 아목"]


def test_cite_court_abbreviation_is_read_and_expanded():
    """'수원고법 2023누16871'을 인용으로 읽고 국세청 DB 문서번호 형식(정식 법원명)으로 바꾼다."""
    from korean_tax_mcp import cite
    docs, _ = cite._docs("근거(수원고법 2023누16871, 서울지법 2001구123, 대법원 2012두23341)")
    assert docs == ["수원고등법원 2023누16871", "서울지방법원 2001구123", "대법원 2012두23341"]


def test_cite_tribunal_falls_back_to_moleg(monkeypatch):
    """조심 번호가 국세청 DB에 없으면 법제처 재결례로 한 번 더 찾는다."""
    from korean_tax_mcp import cite
    monkeypatch.setattr(cite.ntis, "_search", lambda *a, **k: [])
    monkeypatch.setattr(cite.tribunal, "search", lambda q, n=5, sort="": {"결과": [{"문서번호": "조심 2023서9158", "제목": "t", "일자": "2025.04.09.", "링크": "u"}]})
    r = cite._check_doc("조심 2023서9158")
    assert r["결과"] == "확인" and "법제처" in r["출처"]
    monkeypatch.setattr(cite.tribunal, "search", lambda q, n=5, sort="": {"결과": []})
    assert cite._check_doc("조심 2030서1234")["결과"] == "국세청 DB 미확인"


def test_addenda_for_event_splits_by_promulgation(monkeypatch):
    """사건 일자 전·후 공포 부칙으로 나누고, 시행 예정 부칙까지 보려고 가장 늦은 시행본으로 부칙을 받는다."""
    from korean_tax_mcp import law
    rows = [{"시행일": "20210101", "공포일": "20200818", "이 조 변경": "바뀜"},
            {"시행일": "20270909", "공포일": "20260908", "이 조 변경": "바뀜"}]
    monkeypatch.setattr(law, "history", lambda *a, **k: {"연혁": rows})
    seen = {}
    def fake_addenda(name, art, prom, since, n, as_of=None):
        seen["as_of"] = as_of
        return {"부칙": [{"공포일": "20260908", "부칙": "C"}, {"공포일": "20211208", "부칙": "B"}, {"공포일": "20200818", "부칙": "A"}]}
    monkeypatch.setattr(law, "addenda", fake_addenda)
    monkeypatch.setattr(law, "version", lambda name, ef: ("mst", "20200818"))
    r = law.addenda_for_event("소득세법", "제89조", "20201215")
    assert seen["as_of"] == "20270909"
    assert [u["부칙"] for u in r["사건 전 공포 부칙(이 조 언급)"]] == ["A"]
    assert [u["부칙"] for u in r["사건 뒤 공포 부칙(이 조 언급)"]] == ["B", "C"]
    assert r["사건 일자 시행본"] == "20200818"
    assert r["이 조 본문이 바뀐 시행일(최근 시행본 비교)"] == {"사건 전": [], "사건 뒤": ["20210101", "20270909"]}


def test_mok_suffix_only_when_keyword_in_mok_lines():
    from korean_tax_mcp import law
    kw = law._kw_norm("청년")
    assert law._mok_suffix("5. 경우\n가. 계약\n7) 청년 기업\n아. 디지털", kw) == " 가목"
    assert law._mok_suffix("5. 청년 경우\n가. 청년 계약", kw) == ""          # 호 머리 줄에도 있으면 호까지만
    assert law._mok_suffix("5. 경우\n가. 청년\n나. 청년", kw) == " 가목·나목"


def test_r2_unlisted_machinery_cost_ratio_three_percent():
    """비상장: 기계장치 취득원가가 매출의 3% 이상이면 직접 제조, 미만·0원이면 안 함, 못 읽었으면 글 규칙(사업 목적 문구 → 불명)."""
    from korean_tax_mcp import tp_review as T
    base = {"name": "X", "description": "화장품 제조 및 판매업을 영위"}
    pr = lambda **k: {**base, "production": {"machinery_account": "있음", "machinery_evidence": "기계장치", **k}}
    assert T._cand_mfg(pr(machinery_cost=4_964_000_000, machinery_cost_to_sales=0.357))[0] == "직접 제조"
    assert T._cand_mfg(pr(machinery_cost=1_736_000_000, machinery_cost_to_sales=0.016))[0] == "안 함"   # 금액은 커도 매출 대비 작음
    assert T._cand_mfg(pr(machinery_cost=0, machinery_cost_to_sales=0.0))[0] == "안 함"
    assert T._cand_mfg(pr(machinery_cost=None, machinery_cost_to_sales=None))[0] == "불명"
    assert T._cand_mfg(pr(machinery_cost=300_000_000, machinery_cost_to_sales=0.03))[0] == "직접 제조"


def test_r1_product_group_by_source_words():
    """R1 제품군은 원문 낱말로 — 제조·ODM·브랜드는 보지 않음, 다른 제품군이 섞이면 모델에 맡김, 지주회사는 다름, 사업부문 비중 50% 이상은 가까움."""
    from korean_tax_mcp import tp_review as T
    t = {"products": "해외 브랜드 기초·색조 화장품 완제품"}
    c = lambda d: {"name": "X", "description": d}
    assert T._cand_product(c("화장품 ODM 전문기업으로 자체 브랜드도 보유"), t)[0] == "가까움"
    assert T._cand_product(c("화장품 제조 및 판매를 주영업목적으로 함"), t)[0] == "가까움"
    assert T._cand_product(c("당사는 순수지주회사로서 자회사의 지분 소유"), t)[0] == "다름"
    assert T._cand_product(c("화장품사업부문의 당기 매출비율은 79.80%입니다. 엔터테인먼트 사업도 영위"), t)[0] == "가까움"
    assert T._cand_product(c("화장품 및 건강기능식품 판매"), t) is None
    assert T._cand_product(c("합성수지 첨가제 제조"), t)[0] == "다름"               # 화장품 낱말 없이 다른 제품군만(2026-11-19)
    assert T._cand_product(c("여행 상품 판매 대행"), t) is None                       # 어느 제품군 낱말도 없으면 모델에
    assert T._cand_product(c("본사 소재지는 서울, 화장품 도매"), t)[0] == "가까움"      # '소재지'는 다른 제품군 아님
    assert T._cand_product(c("화장품"), {"products": "배터리 소재"}) is None          # 분석대상 제품군을 모르면 모델에


def test_r1_industry_pack_computer():
    """업종 팩(2026-11-19): 분석대상 품목으로 팩을 고름. 컴퓨터 팩은 한국표준산업분류 해설서 예시 품목에서 만든 낱말."""
    from korean_tax_mcp import tp_review as T
    t = {"products": "컴퓨터 및 주변장치·소프트웨어", "description": "해외 제조사 제품을 수입해 국내 리셀러에 도매"}
    assert T._pack_for(t)["id"] == "computer"
    assert T._pack_for({"products": "화장품"})["id"] == "cosmetics"
    assert T._pack_for({"products": "여행 상품"}) is None
    c = lambda d: {"name": "X", "description": d}
    assert T._cand_product(c("노트북 PC와 모니터, 키보드를 국내 대리점에 공급"), t)[0] == "가까움"
    r = T._cand_product(c("수영복과 방수복을 백화점에 판매"), t)
    assert r[0] == "다름" and "업종 팩 computer" in r[1]
    assert T._cand_product(c("컴퓨터와 수영복을 함께 판매"), t) is None             # 섞이고 비중을 모르면 모델에
    for p in T.PACKS:                                                                # 팩마다 출처·업종코드가 붙어 있어야 함
        assert p["출처"] and p["업종코드"]


def test_r1_industry_code_cross_check():
    """업종코드 교차 확인(2026-11-19): 원문 낱말과 DART 등록 업종코드를 같이 본다. 엇갈리면 '업종코드 오등록 의심'으로 사람 확인, 코드만으로 가까움은 주지 않음."""
    from korean_tax_mcp import tp_review as T
    t = {"products": "컴퓨터 및 주변장치·소프트웨어"}
    c = lambda d, code: {"name": "X", "description": d, "industry_code": code}
    assert T._code_rel("46510", ["46510"])[0] == "같음" and T._code_rel("465", ["46510"])[0] == "넓음"
    assert T._code_rel("46413", ["46510"])[0] == "다름" and T._code_rel(None, ["46510"])[0] is None
    assert T._cand_product(c("노트북 PC와 모니터를 공급", "46510"), t)[0] == "가까움"
    r = T._cand_product(c("노트북 PC와 모니터를 공급", "46413"), t)                # 원문은 컴퓨터, 코드는 의류
    assert r[0] == "불명" and T.CODE_CONFLICT in r[1]
    r = T._cand_product(c("수영복과 방수복을 판매", "46510"), t)                     # 원문은 다른 제품, 코드는 컴퓨터
    assert r[0] == "불명" and T.CODE_CONFLICT in r[1]
    assert T._cand_product(c("수영복과 방수복을 판매", "46413"), t)[0] == "다름"
    assert T._cand_product(c("회사는 2001년에 설립되었습니다.", "46413"), t)[0] == "다름"  # 낱말 없음 + 코드 다름
    assert T._cand_product(c("회사는 2001년에 설립되었습니다.", "46510"), t) is None      # 코드만으로 가까움 X
    assert T._cand_product(c("회사는 2001년에 설립되었습니다.", "465"), t) is None
    assert T._cand_product(c("회사는 2001년에 설립되었습니다.", None), t) is None
    assert T._pack_for({"products": "전문의약품 완제품"})["id"] == "pharma"


def test_r4_r2_need_text_in_candidate():
    """R4·R2 '다름'은 후보 원문에 서술이 있을 때만(2026-11-19): 연구개발·자체 브랜드 서술 없이 '제조·판매업 영위'로 추정한 R4 다름은 불명,
    제조 여부가 같다고 도구가 정했는데 거래단계·판매채널 서술 없이 낸 R2 다름은 불명. 남의 브랜드 상품 판매는 자체 브랜드가 아님."""
    tested = {"role": "판매", "products": "해외 브랜드 기초·색조 화장품 완제품", "description": "제조·연구개발 없음, 자체 브랜드 없음"}
    def run(desc, sig, prod=None):
        c = {"name": "가", "description": desc, **({"production": prod} if prod else {})}
        j = {"판정": [{"후보": "가", "신호": sig, "판정": "다름", "확신도": "높음", "근거 문장": desc.split(". ")[0]}]}
        return next(x for x in T.review(tested, [c], judgments=j)["후보별 권고"][0]["신호"] if x["신호"] == sig)
    r = run("당사는 화장품 제조ㆍ판매업등의 사업을 영위하고 있습니다.", "R4")
    assert r["판정"] == "불명" and r["AI 판정"] == "다름"
    assert run("250여 개의 화장품 브랜드 상품을 판매하는 온라인 쇼핑몰을 운영합니다.", "R4")["판정"] == "불명"
    assert run("대표 브랜드인 '가나다'와 2021년 런칭한 비건 브랜드가 있습니다.", "R4")["판정"] == "다름"
    nofac = {"no_own_facility": ["당사는 자체 생산설비 없이 외주가공 형태로 생산합니다."], "own_production": []}
    r = run("당사는 화장품, 건강기능식품 판매를 주요 사업으로 운영하고 있습니다.", "R2", nofac)
    assert r["판정"] == "불명" and r["AI 판정"] == "다름"
    assert run("당사는 화장품을 온라인 자사몰에서 소비자에게 직접 판매합니다.", "R2", nofac)["판정"] == "다름"


def test_sales_channel_input_and_more_info():
    """사업보고서 판매경로(sales_channel, 2026-11-19): 후보 원문에 더해 R2 서술 조건과 근거 대조에 씀.
    '추가 정보 확인 필요'는 불명인 R1~R4 가운데 알면 권고가 바뀔 수 있는 신호만."""
    tested = {"role": "판매", "products": "해외 브랜드 기초·색조 화장품 완제품", "description": "제조·연구개발 없음, 자체 브랜드 없음"}
    nofac = {"no_own_facility": ["당사는 자체 생산설비 없이 외주가공 형태로 생산합니다."], "own_production": []}
    sc = {"value": {"topics": {"판매경로": "국내 면세점과 대형 유통업체에 도매로 공급하고 있습니다."}, "shares": []}, "status": "확보"}
    c = {"name": "가", "description": "당사는 화장품 판매를 주요 사업으로 합니다.", "production": nofac, "sales_channel": sc}
    assert "면세점" in T._channel_text(c) and "면세점" in T._cand_text(c)
    j = {"판정": [{"후보": "가", "신호": "R2", "판정": "다름", "확신도": "높음", "근거 문장": "국내 면세점과 대형 유통업체에 도매로 공급하고 있습니다."}]}
    r = T.review(tested, [c], judgments=j)["후보별 권고"][0]
    s2 = next(x for x in r["신호"] if x["신호"] == "R2")
    assert s2["판정"] == "다름" and s2["판정 주체"] == "AI(문장)" and "면세점" in s2["근거 문장"] and "면세점" in s2["도구 규칙"]   # 거래단계는 도구가 문장으로 정하지 않고 관련 문장만 보여 줌 — 판매경로 원문으로 확인되는 판정을 받음
    c2 = {"name": "나", "description": "당사는 화장품 판매를 주요 사업으로 합니다.", "production": nofac}
    r = T.review(tested, [c2], judgments={"판정": [{"후보": "나", "신호": "R2", "판정": "다름", "확신도": "높음", "근거 문장": "당사는 화장품 판매를 주요 사업으로 합니다."}]})["후보별 권고"][0]
    assert next(x for x in r["신호"] if x["신호"] == "R2")["판정"] == "불명"
    for m in r.get("추가 정보 확인 필요", []):                              # 넣었다면 그 신호를 알면 권고가 실제로 바뀌어야 함
        assert m["신호"] in ("R1", "R2", "R3", "R4") and m["알면 바뀔 수 있는 권고"]
    assert T.MORE_INFO["R2"].startswith("판매채널")


def test_funnel_layer1_function_type(monkeypatch):
    """깔때기 1층(2026-11-19 결정): 기능 대분류가 분석대상과 다르면 제외하고 문장 판정을 묻지 않는다.
    매출 구성을 못 읽으면 재화 원가·재고의 상품 비율로 가르고, 둘 다 없으면 사람 확인. 숫자 자료를 넘기지 않은 호출은 1층을 건너뜀."""
    tested = {"role": "판매", "products": "화장품"}
    mfg = {"name": "제조", "description": "화장품을 직접 생산합니다.", "mix": {"product": 0.95, "merchandise": 0.05, "coverage": 1.0},
           "production": {"own_production": ["생산능력 1,000만 개"]}}
    brand = {"name": "브랜드", "description": "화장품 브랜드사입니다.", "goods_merch_ratio": 0.1, "production": {"machinery_account": "없음", "machinery_evidence": "기계장치 계정 없음"}}
    dist = {"name": "유통", "description": "화장품 도매업을 영위합니다.", "mix": {"product": 0.0, "merchandise": 0.98, "coverage": 1.0}}
    unknown = {"name": "모름", "description": "화장품 도매업을 영위합니다.", "mix": {"coverage": 2.5}}
    plain = {"name": "숫자없음", "description": "화장품 도매업을 영위합니다."}
    calls = []
    monkeypatch.setattr(solar, "mode", lambda: "solar_cloud")
    monkeypatch.setattr(solar, "where", lambda *a: "Solar(테스트)")
    def fake(prompt, max_tokens=0, timeout=0):
        calls.append(prompt)
        return {"판정": []}
    monkeypatch.setattr(solar, "chat_json", fake)
    r = T.review(tested, [mfg, brand, dist, unknown, plain])
    by = {x["후보"]: x for x in r["후보별 권고"]}
    assert by["제조"]["권고"] == "제외 후보" and by["제조"]["깔때기"]["층"] == 1 and "직접" in by["제조"]["깔때기"]["세부"]
    assert by["브랜드"]["권고"] == "제외 후보" and "위탁 브랜드" in by["브랜드"]["깔때기"]["세부"] and "상품 비율 10%" in by["브랜드"]["깔때기"]["대분류 근거"]
    assert by["유통"]["깔때기"]["대분류"] == "B" and by["유통"]["권고"] != "제외 후보"
    assert by["모름"]["권고"] == "사람 확인" and "판단불가" in by["모름"]["이유"]
    assert by["숫자없음"]["깔때기"]["대분류"] == "자료 없음"
    assert not any("[제조]" in p or "[브랜드]" in p for p in calls) and any("[유통]" in p for p in calls)   # 1층 제외 후보는 모델에 묻지 않음


def test_funnel_related_ratio_is_human_check_and_layer5_not_exclusion():
    """판례 보정(2026-11-19): 특수관계 거래 비중만 높으면 사람 확인(의존도만으로 특수관계 아님, 2009두24122).
    사업부문(R12)·수출(R8) 차이는 제외도 사람 확인도 아니고 보고서에 차이만 적는다."""
    tested = {"role": "판매", "products": "화장품"}
    a = {"name": "가", "description": "화장품 도매업", "related_purchase": 0.6}
    b = {"name": "나", "description": "화장품 도매업과 부동산 임대업"}
    j = {"판정": [{"후보": n, "신호": k, "판정": "가까움", "근거 문장": "화장품 도매업", "확신도": "높음"} for n in ("가", "나") for k in ("R1", "R2", "R3", "R4")]
         + [{"후보": "나", "신호": "R12", "판정": "다름", "근거 문장": "화장품 도매업과 부동산 임대업", "확신도": "높음"}]}
    by = {x["후보"]: x for x in T.review(tested, [a, b], judgments=j)["후보별 권고"]}
    assert by["가"]["권고"] == "사람 확인" and "특수관계" in by["가"]["이유"]
    assert by["나"]["권고"] == "포함" and "R12 차이는 제외 사유가 아님" in by["나"]["이유"]


def test_recommend_not_include_when_product_and_trade_level_both_unknown():
    """품목·거래단계를 둘 다 모르면 '포함'이 아니라 사람 확인(2026-11-19 측정에서 둘 다 불명인 후보가 포함으로 나옴)."""
    rows = {"R1": {"판정": "불명"}, "R2": {"판정": "불명"}, "R3": {"판정": "가까움"}, "R4": {"판정": "가까움"}}
    rec, why = T._recommend(rows)
    assert rec == "사람 확인" and "모두 불명" in why
    rec, _ = T._recommend({**rows, "R2": {"판정": "가까움"}})
    assert rec == "포함"


# ---------- 2026-12-25: 못 한 검사를 맨 위에, 업종 코드 점검, 모델 추출 저장·재사용 ----------
def test_missed_checks_on_top_not_silently_skipped_1225(monkeypatch):
    monkeypatch.setattr(solar, "mode", lambda: "host_ai")
    tested = {"role": "판매", "products": "산업용 기계", "channel": "수입 도매"}
    cands = [{"name": "가", "description": "산업용 기계 도매업", "industry_code": "46539", "mix": {"merchandise": 0.9, "product": 0.1, "coverage": 1.0}, "related_sales": 0.0, "related_purchase": 0.1},
             {"name": "나", "description": "공작기계 제조업", "industry_code": "2922"},
             {"name": "다", "description": "기계 도매업", "industry_code": "4653", "goods_merch_ratio": 0.9}]
    j = {"판정": [{"후보": n, "신호": k, "판정": "가까움", "근거 문장": d, "확신도": "높음"}
                 for n, d in (("가", "산업용 기계 도매업"), ("나", "공작기계 제조업"), ("다", "기계 도매업")) for k in ("R1", "R2", "R3", "R4")]}
    r = T.review(tested, cands, judgments=j)
    assert list(r)[0] == "못 한 검사"                                         # 결과 맨 위
    top = r["못 한 검사"]
    assert any(t.startswith("제조·유통 가르기(1층)를 못 한 후보 1곳(전체 3곳)") and "나" in t for t in top)
    assert any(t.startswith("특수관계 거래 비중(0층)을 못 본 후보 2곳(전체 3곳)") for t in top)
    by = {x["후보"]: x for x in r["후보별 권고"]}
    assert "1층 기능 대분류(제조·유통)를 못 함" in by["나"]["이유"] and "선별에서 미확인으로 남음" in by["나"]["이유"]
    assert "못 함" not in by["가"]["이유"] and "못 함" not in by["가"]["깔때기"]
    chk = r["업종 코드 점검"]
    assert chk["다른 업종 후보 수"] == 1 and chk["후보"] == ["나"] and "45~47" in chk["안내"] and "등록 코드만으로 빼지는 않고" in chk["안내"]
    full = T.review(tested, cands[:1], judgments=j)
    assert "업종 코드 점검" not in full and len(full["못 한 검사"]) == 1                # 2026-12-26: 매입 ÷ 매출원가만 있으면 합산(÷ 매출)을 다 못 봄
    assert full["못 한 검사"][0].startswith("특수관계 거래 합산(수익+비용 ÷ 매출)을 다 못 본 후보 1곳(전체 1곳)") and "S9c" in full["못 한 검사"][0]
    step1 = T.review(tested, cands)                                           # 1/2 단계(사용자 AI에게 넘기는 답)에도 맨 위에
    assert list(step1)[0] == "못 한 검사" and step1["못 한 검사"] == top
    assert any("분석대상 기능이 없음" in t for t in T.review({"products": "기계"}, cands[:1], judgments=j)["못 한 검사"])


def test_related_50_stays_human_check_with_screen_note_1225(monkeypatch):
    """판례 정답(2009두24122: 매입 53% 의존만으로 특수관계 아님)대로 권고는 사람 확인 — 한쪽 50%는 실질 지배 신호로 표시만(2026-12-26),
    합산 25% 이상일 때 선별에서 기본으로 빠지고 되살릴 수 있다는 것을 신호에 적는다."""
    monkeypatch.setattr(solar, "mode", lambda: "host_ai")
    c = {"name": "가", "description": "화장품 도매업", "related_purchase": 0.6}
    j = {"판정": [{"후보": "가", "신호": k, "판정": "가까움", "근거 문장": "화장품 도매업", "확신도": "높음"} for k in ("R1", "R2", "R3", "R4")]}
    rec = T.review({"role": "판매", "products": "화장품"}, [c], judgments=j)["후보별 권고"][0]
    r5 = next(s for s in rec["신호"] if s["신호"] == "R5")
    assert rec["권고"] == "사람 확인" and r5["판정"] == "다름" and "실질 지배 신호" in r5["이유"] and "선별에서" not in r5   # 한쪽 50% — 선별 판정선 아님
    assert "처리" in r5["특수관계 거래 비중"]["의존 신호"] and "표시만" in r5["특수관계 거래 비중"]["의존 신호"]["처리"]
    big = T.review({"role": "판매", "products": "화장품"}, [{**c, "related_sales": 0.3}], judgments=j)["후보별 권고"][0]
    r5 = next(s for s in big["신호"] if s["신호"] == "R5")
    assert big["권고"] == "사람 확인" and "기본으로 빠짐" in r5["선별에서"] and "해외 통례" in r5["선별에서"] and "법령 기준이 아님" in r5["선별에서"] and "accept" in r5["선별에서"]
    low = T.review({"role": "판매", "products": "화장품"}, [{**c, "related_purchase": 0.2}], judgments=j)["후보별 권고"][0]
    assert "선별에서" not in next(s for s in low["신호"] if s["신호"] == "R5")


def test_model_extraction_is_stored_once_and_reused_1225(monkeypatch):
    """같은 입력이면 모델을 다시 부르지 않고 저장분을 씀 — 다시 돌려도 결과가 같다. 입력이 바뀐 후보만 새로 부른다."""
    monkeypatch.setattr(solar, "mode", lambda: "solar_cloud")
    monkeypatch.setattr(solar, "where", lambda *a: "Solar(테스트)")
    t = {"role": "판매", "products": "화장품", "channel": "도매"}
    cands = [{"name": f"c{i}", "description": f"화장품 도매 {i}"} for i in range(4)]
    calls = []
    flip = {"v": "가까움"}

    def fake(prompt, max_tokens=0, timeout=0):
        names = [c["name"] for c in cands if f"[{c['name']}]" in prompt]
        calls.append(names)
        return {"판정": [{"후보": n, "신호": "R16", "판정": flip["v"], "근거 문장": "화장품 도매", "확신도": "높음"} for n in names]}

    monkeypatch.setattr(solar, "chat_json", fake)
    a = T.review(t, cands)
    n1 = len(calls)
    assert n1 == 2 and "판정 재사용" not in a                                  # 후보 4곳을 3곳씩 나눠 두 번 — 모델에는 참고 신호 묶음만 물음
    flip["v"] = "다름"                                                         # 모델이 이번에는 다르게 답하더라도
    b = T.review(t, cands)
    assert len(calls) == n1 and b["판정 재사용"]["후보 수"] == 4                 # 다시 부르지 않음
    assert [x["권고"] for x in a["후보별 권고"]] == [x["권고"] for x in b["후보별 권고"]]
    sig = lambda r: {x["후보"]: {s["신호"]: (s["판정"], s.get("원문 확인")) for s in x["신호"]} for x in r["후보별 권고"]}
    assert sig(a) == sig(b)
    cands[1] = {"name": "c1", "description": "화장품 도매 1 (설명이 바뀜)"}       # 원문이 바뀐 후보만 새로
    c = T.review(t, cands)
    assert calls[n1:] == [["c1"]] and c["판정 재사용"]["후보 수"] == 3
    monkeypatch.setenv("KOREAN_TAX_MCP_TP_FACTS", "0")                          # 끄면 늘 새로
    k = len(calls)
    T.review(t, cands)
    assert len(calls) == k + 2
    assert T._facts_path().exists() and "tp-facts" in str(T._facts_path())      # 시험은 임시 폴더에만 씀


# ---------- 2026-12-25(2): 계산 MCP 프로필 그대로 받기, 반복 판정과 판정 갈림 ----------
def _pv(v, status="확보"):
    return {"value": v, "status": status, "evidence": {}, "note": ""}


PROFILE = {"company_id": "X1", "company_name": "가상기계상사", "industry_code": "46539", "business_desc": _pv("산업용 기계를 수입해 국내 제조업체에 도매로 판매한다."),
           "mix_product": _pv(0.05), "mix_merchandise": _pv(0.9), "mix_service": _pv(0.05), "mix_sw_license": _pv(None, "불명-못찾음"), "mix_platform_fee": _pv(None, "불명-못찾음"),
           "mix_coverage": _pv(1.0), "goods_merch_ratio": _pv(0.95), "inv_to_sales": _pv(0.2), "rnd_ratio": _pv(None, "불명-없음"), "advert_ratio": _pv(0.004),
           "related_sales_ratio": _pv(0.01), "related_purchase_ratio": _pv(None, "불명-못찾음"), "sales_channel": _pv(None, "불명-못찾음"), "production": _pv(None, "불명-못찾음")}


def test_profile_is_read_by_rule_not_retyped_1225():
    c = T.from_profile(PROFILE)
    assert c["name"] == "가상기계상사" and c["description"].startswith("산업용 기계") and c["industry_code"] == "46539"
    assert c["rnd"] == 0.0 and c["advert"] == 0.004 and c["inv"] == 0.2 and c["related_sales"] == 0.01 and "related_purchase" not in c   # 계정 없음은 0, 못 찾음은 모름
    assert c["mix"] == {"product": 0.05, "merchandise": 0.9, "service": 0.05, "coverage": 1.0} and c["goods_merch_ratio"] == 0.95
    assert "sales_channel" not in c and "production" not in c
    same = {"name": "이미 후보 꼴", "description": "x"}
    assert T.from_profile(same) is same
    none = T.from_profile({**PROFILE, "mix_coverage": _pv(None, "불명-못찾음"), "goods_merch_ratio": _pv(None, "불명-못찾음")})
    assert "mix" not in none and none["goods_merch_ratio"] is None


def test_review_accepts_profiles_and_numbers_cut_model_targets_1225(monkeypatch):
    monkeypatch.setattr(solar, "mode", lambda: "host_ai")
    tested = {"role": "판매", "products": "산업용 기계", "channel": "수입 도매", "advert": 0.005, "rnd": 0.0, "inv": 0.15}
    step1 = T.review(tested, [PROFILE])
    assert step1["판정할 신호"]["가상기계상사"] and "R3" not in step1["판정할 신호"]["가상기계상사"] and "R4" not in step1["판정할 신호"]["가상기계상사"]   # 광고·연구개발은 숫자로
    assert step1["숫자 판정(도구)"]["가상기계상사"]["R4"]["판정"] == "가까움" and len(step1["못 한 검사"]) == 1 and step1["못 한 검사"][0].startswith("특수관계 거래 합산(수익+비용 ÷ 매출)을 다 못 본 후보 1곳")   # 매출 쪽 1%만 앎
    hand = {"name": "가상기계상사", "description": PROFILE["business_desc"]["value"]}                      # 숫자를 빼고 손으로 옮기면 모델 몫이 늘어남
    assert {"R3", "R4"} <= set(T.review(tested, [hand])["판정할 신호"]["가상기계상사"])


def test_repeat_does_not_move_recommendation_1225(monkeypatch):
    """권고를 정하는 신호는 사실 규칙이 정한다 — 모델이 회차마다 핵심 신호를 다르게 답해도 권고는 같고, 참고 신호가 갈린 것만 따로 적는다. 회차별 저장분은 다시 돌려도 그대로."""
    monkeypatch.setattr(solar, "mode", lambda: "solar_cloud")
    monkeypatch.setattr(solar, "where", lambda *a: "Solar(테스트)")
    t = {"role": "판매", "products": "화장품", "channel": "도매", "limited_risk": True}
    cands = [{"name": "갈림", "description": "화장품 도매업을 한다. 온라인 소매 판매도 한다. 자체 브랜드 연구개발을 한다."}, {"name": "한결", "description": "화장품 도매업을 한다."}]
    calls = {"n": 0}

    def fake(prompt, max_tokens=0, timeout=0):
        calls["n"] += 1
        run = T._RUN["n"]
        out = []
        for c in cands:
            if f"[{c['name']}]" not in prompt:
                continue
            for k in ("R1", "R2", "R3", "R4", "R16"):                                   # 핵심 신호를 물은 적이 없는데 답해도 쓰지 않음
                bad = c["name"] == "갈림" and run >= 1
                out.append({"후보": c["name"], "신호": k, "판정": "다름" if bad else "가까움", "확신도": "높음",
                            "근거 문장": "화장품 도매업을 한다. 온라인 소매 판매도 한다. 자체 브랜드 연구개발을 한다." if c["name"] == "갈림" else "화장품 도매업을 한다."})
        return {"판정": out}

    monkeypatch.setattr(solar, "chat_json", fake)
    r = T.review_repeat(t, cands, repeat=3)
    by = {x["후보"]: x for x in r["후보별 권고"]}
    assert len(set(by["갈림"]["회차별 권고"])) == 1 and by["갈림"]["권고"] == "사람 확인"                 # 자체 브랜드 연구개발(R4)은 규칙이 읽고, 거래단계(R2)는 문장으로 정하지 않아 불명
    sig = {s["신호"]: s for s in by["갈림"]["신호"]}
    assert sig["R2"]["판정"] == "불명" and sig["R4"]["판정"] == "다름" and sig["R2"]["판정 주체"] == sig["R4"]["판정 주체"] == "도구(사실 규칙)"
    assert [d["신호"] for d in by["갈림"]["갈린 신호"]] == ["R16"] and by["갈림"]["선별에 넘길 값"] == "사람 확인|사람 확인|사람 확인"
    assert len(set(by["한결"]["회차별 권고"])) == 1 and "갈린 신호" not in by["한결"]
    assert r["판정 반복"]["횟수"] == 3 and r["판정 반복"]["판정 갈림 후보"] == [] and "판정 갈림" not in r["집계"] and "회차가 달라도 권고는 같음" in r["판정 반복"]["안내"]
    n1 = calls["n"]
    again = T.review_repeat(t, cands, repeat=3)
    assert calls["n"] == n1 and {x["후보"]: x["회차별 권고"] for x in again["후보별 권고"]} == {x["후보"]: x["회차별 권고"] for x in r["후보별 권고"]}   # 회차별 저장분 재사용
    assert T._RUN["n"] == 0
    one = T.review(t, cands)                                                         # 한 번만 부르면 종전대로(0회차 저장분)
    assert calls["n"] == n1 and "판정 반복" not in one and "회차별 권고" not in one["후보별 권고"][0]
    from korean_tax_mcp import server as S
    assert S.tp_comparability_review(t, cands, repeat=2)["판정 반복"]["횟수"] == 2
    monkeypatch.setattr(solar, "mode", lambda: "host_ai")                            # 사용자 AI 판정 방식에서는 반복하지 않는다고 알림
    assert "반복하지 않고" in S.tp_comparability_review(t, cands, repeat=3)["판정 반복"]["안내"]
    assert "한 번만 판정" in S.tp_comparability_review(t, cands, judgments={"판정": []}, repeat=3)["판정 반복"]["안내"]


def test_run_number_is_per_call_not_shared_across_threads_1225():
    """회차 값은 호출마다 따로 — 다른 스레드가 회차를 바꾸는 중에도 이 호출은 자기 회차(0)를 읽는다."""
    import threading
    seen, go, done = {}, threading.Event(), threading.Event()

    def other():
        T._RUN["n"] = 2
        go.set()
        done.wait(2)

    th = threading.Thread(target=other)
    th.start()
    go.wait(2)
    seen["mine"] = T._RUN["n"]
    done.set()
    th.join()
    assert seen["mine"] == 0

def test_repeat_failed_run_is_not_a_split_1225(monkeypatch):
    """한 회차의 모델 호출이 실패한 것은 판정이 흔들린 것이 아니다 — 갈림으로 세지 않고, 묶음 검사는 합친 권고로 다시 센다."""
    monkeypatch.setattr(solar, "mode", lambda: "solar_cloud")
    monkeypatch.setattr(solar, "where", lambda *a: "Solar(테스트)")
    t = {"role": "판매", "products": "화장품", "channel": "도매"}
    monkeypatch.setattr(T, "SOLAR_CHUNK", 1)
    cands = [{"name": "한결", "description": "화장품 도매업을 한다."}, {"name": "다른곳", "description": "화장품 도매업을 한다."}]

    def fake(prompt, max_tokens=0, timeout=0):
        if T._RUN["n"] == 1 and "[한결]" in prompt:
            raise RuntimeError("연결 실패")
        return {"판정": [{"후보": "한결" if "[한결]" in prompt else "다른곳", "신호": k, "판정": "가까움", "확신도": "높음", "근거 문장": "화장품 도매업을 한다."} for k in ("R1", "R2", "R3", "R4")]}

    monkeypatch.setattr(solar, "chat_json", fake)
    r = T.review_repeat(t, cands, repeat=3)
    x = {y["후보"]: y for y in r["후보별 권고"]}["한결"]
    assert x["회차별 권고"][1] == "판정 실패" and x["권고"] != "판정 갈림" and x["권고"] != "포함" and "받지 못해" in x["이유"]
    o = {y["후보"]: y for y in r["후보별 권고"]}["다른곳"]
    assert "판정 실패" not in x["선별에 넘길 값"] and r["판정 반복"]["권고가 한 번이라도 달랐던 후보 수"] == 0
    assert o["권고"] == "사람 확인" and o["선별에 넘길 값"] == "사람 확인|사람 확인|사람 확인"   # 거래단계를 도구가 정하지 못해 포함으로 가지 않음
    assert x["권고"] == "사람 확인" and x["선별에 넘길 값"] == "사람 확인|사람 확인" and x["물을 것"]   # 받은 회차만 넘기고 통과로 굳지 않음
    assert r["판정 실패 후보"]["회차"] == {"한결": [2]} and r["판정 반복"]["판정 갈림 후보"] == []
    n_inc = sum(y["권고"] == "포함" for y in r["후보별 권고"])
    assert any(f"포함 권고 {n_inc}개" in c["결과"] for c in r["묶음 검사"] if c["검사"] == "표본 수")


def test_missed_check_wording_differs_when_data_was_given_1225(monkeypatch):
    """자료를 넘겼는데 가르지 못한 후보에게 '자료를 넘기라'고 안내하지 않는다."""
    monkeypatch.setattr(solar, "mode", lambda: "host_ai")
    tested = {"role": "판매", "products": "산업용 기계"}
    cands = [{"name": "넘김", "description": "기계 도매업", "goods_merch_ratio": None, "related_sales": 0.0}, {"name": "안 넘김", "description": "기계 도매업", "related_sales": 0.0}]
    top = T.review(tested, cands)["못 한 검사"]
    given = next(t for t in top if "넘김" in t.split(": ")[-1].split(", ") and "가르지 못함" in t)
    assert "넘기세요" not in given and "안 넘김" not in given.split(": ")[-1]
    absent = next(t for t in top if "넘기세요" in t)
    assert absent.endswith("안 넘김")


def test_fact_store_cap_applies_after_merge_1225(monkeypatch):
    """저장 상한은 디스크에 있던 것과 합친 뒤에 건다 — 합치고 나서 상한을 넘지 않는다."""
    monkeypatch.setattr(T, "FACTS_MAX", 3)
    T._facts_save({f"k{i}": [i] for i in range(3)})
    T._facts_save({"k3": [3], "k4": [4]})
    assert list(T._facts_load()) == ["k2", "k3", "k4"]


def test_core_signals_are_decided_by_fact_rules_not_by_model_1225(monkeypatch):
    """권고를 정하는 신호는 모델에 묻지 않는다 — 원문 낱말·공시 숫자에서 뽑은 사실에 규칙을 적용하고, 값마다 출처를 붙인다."""
    monkeypatch.setattr(solar, "mode", lambda: "solar_cloud")
    monkeypatch.setattr(solar, "where", lambda *a: "Solar(테스트)")
    asked = []

    def fake(prompt, max_tokens=0, timeout=0):
        asked.append(prompt)
        return {"판정": []}

    monkeypatch.setattr(solar, "chat_json", fake)
    t = {"role": "판매", "limited_risk": True, "products": "산업용 기계", "channel": "수입해 국내 제조업체에 도매로 판매", "description": "연구개발 없음", "advert": 0.005, "rnd": 0.0}
    cands = [{"name": "도매", "description": "산업용 기계를 수입해 국내 제조업체에 공급한다.", "industry_code": "46539", "advert": 0.004, "rnd": 0.0},
             {"name": "소매겸업", "description": "공구를 대리점에 공급한다. 직영점에서도 판다. 기업부설연구소에서 자체 개발한다."},
             {"name": "말없음", "description": "기계 판매업을 영위하고 있습니다."},
             {"name": "코드만", "description": "기계 판매업을 영위하고 있습니다.", "industry_code": "47"}]
    r = T.review(t, cands)
    assert all("R1 취급 품목" not in p_ and "R2 거래단계" not in p_ for p_ in asked) and "모델은 이 신호를 판정하지 않으므로" in r["판정 방식"]
    by = {x["후보"]: x for x in r["후보별 권고"]}
    sig = lambda n: {s["신호"]: s for s in by[n]["신호"]}
    assert sig("도매")["R2"]["판정"] == "불명" and "국내 제조업체에 공급" in sig("도매")["R2"]["이유"] and sig("도매")["R2"]["판정 주체"] == "도구(사실 규칙)" and "근거 못 찾음" in sig("도매")["R2"]["규칙"]
    assert sig("소매겸업")["R2"]["판정"] == "불명" and "직영점" in sig("소매겸업")["R2"]["이유"] and sig("소매겸업")["R4"]["판정"] == "다름" and by["소매겸업"]["권고"] == "사람 확인"
    assert sig("말없음")["R2"]["판정"] == "불명" and "문장으로 정하지 않음" in sig("말없음")["R2"]["이유"]
    assert sig("코드만")["R2"]["판정"] == "불명" and any(f["항목"] == "등록 업종코드" and f["뽑은 주체"] == "공시 값" for f in by["코드만"]["사실"])   # 업종코드만으로 거래단계를 정하지 않음
    assert sig("도매")["R1"]["판정"] == "가까움" and sig("도매")["R1"]["사실"]["일치 수준"] == "용도·제품군"
    assert {f["항목"] for f in by["소매겸업"]["사실"]} >= {"사업 설명 첫 문장", "연구개발·자체 브랜드 서술"}
    t2 = {**t, "product_words": {"same": ["산업용 기계", "공작기계"], "other": ["공구", "농업용"]}}       # 사용자가 제품군 낱말을 주면 같은 잣대로 판정
    by2 = {x["후보"]: {s["신호"]: s for s in x["신호"]} for x in T.review(t2, cands)["후보별 권고"]}
    assert by2["도매"]["R1"]["판정"] == "가까움" and by2["소매겸업"]["R1"]["판정"] == "다름" and by2["말없음"]["R1"]["판정"] == "불명"
    assert "product_words" in T.review({**t, "product_words": {"same": "기계"}}, cands)["error"]
    a, b = T.review(t, cands), T.review(t, list(reversed(cands)))                                       # 같은 입력이면 순서를 바꿔도 후보별 결과가 같음
    pick = lambda r: {x["후보"]: (x["권고"], [(s["신호"], s["판정"]) for s in x["신호"]]) for x in r["후보별 권고"]}
    assert pick(a) == pick(b)


def test_fact_clash_between_text_and_numbers_is_shown_1225():
    """원문 낱말과 공시 숫자가 엇갈리면 '사실 엇갈림'에 두 값과 출처를 함께 보여 준다. 숫자 값의 출처(공시 접수번호·계정)는 '사실'에 그대로 적는다."""
    t = {"role": "판매", "products": "기계", "channel": "국내 제조업체에 도매"}
    prof = {"company_name": "가상기계판매", "industry_code": "46539", "business_desc": {"value": "당사는 농업용 기계 제조 및 판매업을 영위하고 있습니다.", "status": "확보"},
            "mix_product": {"value": 0.1}, "mix_merchandise": {"value": 0.9}, "mix_service": {"value": 0.0}, "mix_coverage": {"value": 1.0, "evidence": {"rcept_no": "20250101000001"}},
            "advert_ratio": {"value": 0.002, "status": "확보", "evidence": {"rcept_no": "20250101000001", "account": "광고선전비"}}}
    x = T.review(t, [prof], judgments={"판정": []})["후보별 권고"][0]
    s2 = next(s for s in x["신호"] if s["신호"] == "R2")
    assert x["사실 엇갈림"][0]["항목"] == "직접 제조 여부" and len(x["사실 엇갈림"][0]["값들"]) == 2 and "매출 구성 숫자를 따름" in x["사실 엇갈림"][0]["처리"]
    assert s2["판정"] == "불명" and s2["사실"]["후보 제조"] == "안 함"
    f = {z["항목"]: z for z in x["사실"]}
    assert "20250101000001" in f["광고선전비/매출"]["출처"] and "광고선전비" in f["광고선전비/매출"]["출처"] and f["기능 대분류(매출 구성)"]["값"] == "유통"
    hand = T.review(t, [{"name": "손입력", "description": "기계 도매업을 한다.", "advert": 0.01}], judgments={"판정": []})["후보별 권고"][0]
    assert next(z for z in hand["사실"] if z["항목"] == "광고선전비/매출")["출처"].startswith("입력값")


def test_review_fixes_stage_words_and_unknown_judgment_1225():
    """검토 반영: 사용자 쪽 판정이 불명이면 규칙의 '못 정함'을 그대로 두고, 거래단계는 도구가 문장으로 정하지 않고 관련 문장만 보여 준다."""
    j0 = {"판정": []}
    rec = lambda t, c, j=j0: T.review(t, [c], judgments=j)["후보별 권고"][0]
    sig = lambda x, k: next(s for s in x["신호"] if s["신호"] == k)
    t = {"role": "판매", "products": "산업용 기계", "channel": "국내 제조업체에 도매", "advert": 0.01, "rnd": 0.0}
    c = {"name": "가", "description": "산업용 기계를 수입해 국내 제조업체에 공급한다.", "advert": 0.012, "rnd": 0.0}
    c0 = {"name": "가", "description": "국내 제조업체에 공급한다.", "advert": 0.012, "rnd": 0.0}     # 무엇을 파는지 서술이 없음 — 품목은 규칙이 못 정함
    assert rec(t, c0)["권고"] == "사람 확인"
    unk = {"판정": [{"후보": "가", "신호": "R1", "판정": "불명", "이유": "모름", "근거 문장": "", "확신도": "낮음"}]}
    fake = {"판정": [{"후보": "가", "신호": "R1", "판정": "가까움", "이유": "같음", "근거 문장": "공작기계를 전문으로 판매한다", "확신도": "높음"}]}
    for j in (unk, fake):                                                              # 불명, 또는 지어낸 근거로 낮춰진 판정 — 포함으로 가지 않음
        x = rec(t, c0, j)
        assert x["권고"] == "사람 확인" and sig(x, "R1")["판정"] == "불명" and sig(x, "R1")["판정 주체"] == "도구(사실 규칙)"
    ok = {"판정": [{"후보": "가", "신호": "R1", "판정": "가까움", "이유": "같음", "근거 문장": "국내 제조업체에 공급한다.", "확신도": "높음"}]}
    assert sig(rec(t, c0, ok), "R1")["판정"] == "가까움"                                 # 원문으로 확인되는 판정은 받음
    t2 = {"role": "판매", "limited_risk": True, "products": "화장품", "channel": "국내 도매상에 1차 도매"}
    a = rec(t2, {"name": "나", "description": "화장품을 국내 대리점에 공급한다. 자체 브랜드를 보유하고 있다."})
    assert sig(a, "R2")["판정"] == "불명" and "국내 대리점에 공급" in sig(a, "R2")["이유"] and a["권고"] != "제외 후보"   # 거래단계는 관련 문장만 보여 줌
    b = rec(t2, {"name": "다", "description": "화장품 도소매업을 영위하고 있다. 자체 브랜드를 보유하고 있다."})
    assert sig(b, "R2")["판정"] == "불명" and b["권고"] != "제외 후보"
    t3 = {"role": "판매", "limited_risk": True, "products": "화장품", "advert": 0.01, "rnd": 0.0}
    d = rec(t3, {"name": "라", "description": "화장품을 해외 제조사로부터 공급받아 판매한다. 당사는 중소기업에 해당한다.", "advert": 0.01, "rnd": 0.0})
    assert sig(d, "R2")["판정"] == "불명" and d["권고"] != "포함"                           # 누구에게 파는지 서술이 없음
    r = T.review({"role": "판매", "products": "산업용 기계"}, [c], judgments=j0)
    assert "모델 판정만" not in str(r["업종 팩"]) and "product_words" in str(r["업종 팩"])
    mix = rec({"role": "판매", "products": "화장품"}, {"name": "마", "description": "화장품과 건강기능식품을 대리점에 공급한다."})
    assert "업종 팩이 없고" not in sig(mix, "R1")["이유"]
    pw = {"role": "판매", "products": "산업용 기계", "product_words": {"same": ["산업용 기계"]}}
    assert sig(rec(pw, {"name": "바", "description": "산업용기계 및 부품을 대리점에 공급한다."}), "R1")["판정"] == "가까움"   # 띄어쓰기 차이는 같은 낱말


def test_r1_general_rule_levels_1225():
    """품목 일반 규칙(업종 팩이 없는 품목): 분석대상 제품군 낱말을 후보의 매출 구성 품목 이름·사업 목적 문장과 대조하고, 걸린 낱말과 출처를 보여 준다. 못 가르면 불명."""
    t = {"role": "판매", "products": "해외 본사가 만든 산업용 기계·공작기계 완제품과 부품", "channel": "국내 제조업체에 도매", "advert": 0.005, "rnd": 0.0}
    mk = lambda n, d, **k: {"name": n, "description": d, "advert": 0.004, "rnd": 0.0, "industry_code": "46539", **k}
    cands = [mk("구체", "가상공작 주식회사(이하 \"회사\")는 2001년에 설립되어 공작기계 및 관련 부품의 수입과 판매를 주요 사업목적으로 하고 있습니다."),
             mk("용도", "가상풍력기계 주식회사(이하 \"당사\")는 산업용기계장치의 수입판매를 목적으로 설립되었습니다."),
             mk("넓음", "당사는 유체관련 기계 및 장비의 판매를 목적으로 설립되었습니다."),
             mk("용도다름", "당사는 농업용 기계의 판매를 주된 사업목적으로 설립되었습니다."),
             mk("묶음", "회사는 정밀측정기기의 수입과 판매를 주요 사업목적으로 하고 있습니다."),
             mk("다름", "회사는 군수용 전자부품의 판매를 주요 목적으로 하고 있습니다."),
             mk("없음", "당사는 2001년에 설립되었으며 본사는 서울에 있습니다."),
             mk("품목행", "당사는 2001년에 설립되었습니다.", product_rows=[{"label": "상품매출"}, {"label": "공작기계 / 머시닝센터", "amount": 100}]),
             mk("계정뿐", "당사는 2001년에 설립되었습니다.", product_rows=[{"label": "상품매출", "amount": 90}, {"label": "용역매출", "amount": 10}]),
             mk("밖에만", "당사는 2001년에 설립되었습니다. 업종: 도소매(공작기계). 회사는 식품의 판매를 주요 사업목적으로 하고 있습니다."),
             mk("섞임", "당사는 2001년에 설립되었습니다.", product_rows=[{"label": "공작기계", "amount": 20}, {"label": "식품", "amount": 80}]),
             mk("다른품목", "당사는 2001년에 설립되었습니다.", product_rows=[{"label": "식품", "amount": 70}, {"label": "상품매출", "amount": 30}]),
             # 매출 줄 이름이 상표라 낱말이 없어도, 사업 목적 문장에 낱말이 있으면 다름으로 굳히지 않음
             mk("브랜드행", "회사는 공작기계의 수입과 판매를 주요 사업목적으로 하고 있습니다.", product_rows=[{"label": "가상브랜드A", "amount": 60}, {"label": "가상브랜드B", "amount": 40}])]
    by = {x["후보"]: x for x in T.review(t, cands, judgments={"판정": []})["후보별 권고"]}
    r1 = lambda n: next(s for s in by[n]["신호"] if s["신호"] == "R1")
    got = {n: (r1(n)["판정"], r1(n)["사실"].get("일치 수준")) for n in by}
    assert got == {"구체": ("가까움", "구체 낱말"), "용도": ("가까움", "용도·제품군"), "넓음": ("가까움", "넓은 제품군"), "용도다름": ("불명", "용도 다름"),
                   "묶음": ("불명", "같은 묶음의 다른 낱말"), "다름": ("불명", "낱말 없음"), "다른품목": ("불명", "낱말 없는 품목이 매출 절반 이상"), "없음": ("불명", None), "품목행": ("가까움", "구체 낱말"),
                   "계정뿐": ("불명", None), "밖에만": ("불명", "품목 서술 밖에만 낱말"), "섞임": ("불명", "낱말 없는 품목이 매출 절반 이상"), "브랜드행": ("가까움", "구체 낱말")}
    assert r1("넓음")["확신도"] == "낮음" and "1.129" in r1("넓음")["이유"] and "제6조②4호" in r1("넓음")["이유"]
    assert "공작기계" in r1("구체")["근거 문장"] and "매출 구성 품목" in r1("품목행")["근거 문장"] and "가상공작" not in r1("구체")["근거 문장"]   # 회사 이름은 품목으로 읽지 않음
    assert all(by[n]["권고"] == "사람 확인" for n in ("용도다름", "묶음", "없음", "다름")) and "낱말이 없다는 것만으로" in r1("다름")["이유"]
    assert by["구체"]["권고"] == "사람 확인" and "거래단계(R2)" in by["구체"]["이유"]      # 품목이 가까워도 거래단계를 도구가 정하지 못하면 포함으로 가지 않음
    assert "제6조①1호가목" in r1("구체")["규칙"] and "근거 못 찾음" in r1("구체")["규칙"]
    assert any(f["항목"] == "품목 서술" for f in by["구체"]["사실"])
    r2 = next(s for s in by["구체"]["신호"] if s["신호"] == "R2")
    assert "제6조①6호" in r2["규칙"] and "1.130" in r2["규칙"]
    pk = T.review({"role": "판매", "products": "화장품"}, [{"name": "가", "description": "화장품과 건강기능식품을 대리점에 공급한다."}], judgments={"판정": []})["후보별 권고"][0]
    assert next(s for s in pk["신호"] if s["신호"] == "R1")["판정"] == "불명"            # 업종 팩이 있는 품목은 팩이 앞섬 — 섞이면 정하지 않음
    assert T.from_profile({"company_name": "가상", "mix_coverage": {"value": 1.0, "evidence": {"rcept_no": "1", "rows": [{"label": "공작기계", "amount": 5, "category": "goods"}]}}})["product_rows"] == [{"label": "공작기계", "amount": 5}]


def test_trade_level_is_not_read_from_sentences_1225():
    """거래단계(R2)는 도구가 문장을 읽어 정하지 않는다 — 제조 여부가 다르면 다름, 같으면 불명으로 두고 관련 문장을 보여 주며, 원문으로 확인되는 사용자 쪽 판정만 받는다."""
    tw = {"role": "판매", "limited_risk": True, "products": "화장품", "channel": "국내 도매상에 1차 도매", "advert": 0.01, "rnd": 0.0}
    def r2(desc, j=None):
        x = T.review(tw, [{"name": "가", "description": desc, "advert": 0.01, "rnd": 0.0}], judgments=j or {"판정": []})["후보별 권고"][0]
        return next(s for s in x["신호"] if s["신호"] == "R2"), x["권고"]
    for d in ("화장품을 국내 대리점에 공급한다.", "화장품을 직영점에서 판매한다.", "화장품을 국내 소매업체에 공급한다.", "소매는 하지 않는다. 대리점에 공급한다.",
              "화장품을 해외 제조사로부터 공급받아 판매한다.", "온라인몰 매출 비중은 0.5%로 크지 않다."):
        s, rec = r2(d)
        assert s["판정"] == "불명" and rec != "포함" and rec != "제외 후보" and s["판정 주체"] == "도구(사실 규칙)", d
        assert s["사실"]["거래단계 관련 문장"] and all(x in d for x in s["사실"]["거래단계 관련 문장"]), d   # 보여 주는 문장은 원문 그대로
    s, _ = r2("당사는 2001년에 설립되었다.")
    assert s["판정"] == "불명" and "서술이 없음" in s["이유"] and "거래단계 관련 문장" not in s["사실"]
    s, _ = r2("당사는 CGMP 인증 공장에서 화장품을 생산하여 고객사에 공급합니다.")
    assert s["판정"] == "다름" and "제조" in s["이유"]                                      # 제조 여부가 다르면 거래단계를 보지 않아도 다름
    ok = {"판정": [{"후보": "가", "신호": "R2", "판정": "가까움", "이유": "소매업체에 넘기는 도매", "근거 문장": "화장품을 국내 소매업체에 공급한다.", "확신도": "보통"}]}
    assert r2("화장품을 국내 소매업체에 공급한다.", ok)[0]["판정"] == "가까움"
    bad = {"판정": [{"후보": "가", "신호": "R2", "판정": "가까움", "이유": "도매", "근거 문장": "당사는 도매상에만 판매하고 있습니다", "확신도": "높음"}]}
    assert r2("화장품을 국내 소매업체에 공급한다.", bad)[0]["판정"] == "불명"                  # 지어낸 근거의 판정은 받지 않음


def test_trade_level_related_sentences_and_reason_1225():
    """검토 반영: 관련 문장은 뒤쪽 문장까지 보여 주고 넘치면 수를 알림, 날짜·소수점의 점에서 자르지 않음, 제조 여부를 모르면 '같음'이라고 쓰지 않음."""
    tw = {"role": "판매", "products": "화장품", "channel": "국내 도매상에 1차 도매"}
    r2 = lambda d: next(s for s in T.review(tw, [{"name": "가", "description": d}], judgments={"판정": []})["후보별 권고"][0]["신호"] if s["신호"] == "R2")
    s = r2("화장품 판매를 주요 사업으로 한다. 판매 품목은 기초화장품이다. 판매 실적은 증가했다. 일반 소비자에게 직영 매장에서 직접 판다.")
    assert "일반 소비자에게 직영 매장에서 직접 판다" in s["사실"]["거래단계 관련 문장"]
    s = r2("당사는 2001. 3. 2. 설립되어 화장품을 대리점에 공급한다. 온라인 매출 비중은 0.5%이다.")
    assert s["사실"]["거래단계 관련 문장"] == ["당사는 2001. 3. 2. 설립되어 화장품을 대리점에 공급한다", "온라인 매출 비중은 0.5%이다"]
    s = r2(" ".join(f"화장품 {i}호 품목을 판매한다." for i in range(10)))
    assert len(s["사실"]["거래단계 관련 문장"]) == 8 and "그 밖에 2문장 더 있음" in s["이유"]
    s = r2("화장품을 국내 대리점에 판매한다.")
    assert ("제조 여부는 같음" in s["이유"]) == (s["사실"]["후보 제조"] == s["사실"]["분석대상 제조"])


def test_r1_general_rule_review_fixes_1225():
    """검토 반영: 일반 품목 규칙은 다름을 내지 않음, 이름 없는 매출 줄·이상한 금액은 세지 않음, 분석대상 글의 조사, 제품군 낱말 묶음이 다르면 불명, 회사 이름·'소재하며'는 품목이 아님."""
    def r1(products, desc, **k):
        x = T.review({"role": "판매", "products": products, "channel": "도매"}, [{"name": "가", "description": desc, **k}], judgments={"판정": []})["후보별 권고"][0]
        return next(s for s in x["신호"] if s["신호"] == "R1"), x["권고"]
    s, rec = r1("산업용 기계·공작기계", "당사는 공장을 보유하고 생산설비로 직접 생산합니다.", product_rows=[{"amount": 70}, {"label": None, "amount": 5}, {"label": "공작기계", "amount": 30}])
    assert s["판정"] == "가까움" and "None" not in str(s) and rec != "제외 후보"                 # 이름 없는 줄을 다른 품목으로 세지 않음
    assert T.from_profile({"company_name": "가상", "mix_coverage": {"value": 1.0, "evidence": {"rows": [{"label": None, "amount": 5}, {"label": "공작기계", "amount": True}]}}})["product_rows"] == [{"label": "공작기계"}]
    s, _ = r1("공작기계가 주력", "당사는 2001년에 설립되었습니다.", product_rows=[{"label": "공작기계", "amount": 40}, {"label": "식품", "amount": 60}])
    assert s["판정"] == "불명" and "공작기계" in s["사실"]["분석대상 제품군 낱말"] and s["사실"]["다른 품목의 매출 비중"].startswith("60%")
    for rows in ([{"label": "공작기계", "amount": 50}, {"label": "식품", "amount": 50}], [{"label": "식품", "amount": 100}], [{"label": "식품", "amount": float("nan")}, {"label": "의류", "amount": 10}]):
        s, rec = r1("공작기계", "당사는 공장을 보유하고 생산설비로 직접 생산합니다.", product_rows=rows)
        assert s["판정"] != "다름" and rec != "제외 후보", rows                                # 낱말이 없다는 것으로 다름·제외를 만들지 않음
    assert r1("반도체 장비", "당사는 반도체 소재의 판매를 주요 사업으로 영위하고 있습니다.")[0]["판정"] == "불명"
    assert r1("반도체 장비", "당사는 반도체 장비의 판매를 주요 사업으로 영위하고 있습니다.")[0]["판정"] == "가까움"
    assert r1("소재", "당사는 서울에 소재하며 식품의 판매를 주요 사업으로 영위하고 있습니다.")[0]["판정"] == "불명"
    assert r1("기계", "주식회사 가상기계는 식품 도매업을 주요 사업으로 영위하고 있습니다.")[0]["판정"] == "불명"
    # 재검토 반영
    import subprocess, sys
    code = ("from korean_tax_mcp import tp_review as T; x = T.review({'role': '판매', 'products': '원자재', 'channel': '도매'}, [{'name': '가', 'description': '회사는 원자재의 판매를 주요 사업으로 영위하고 있습니다.'}], "
            "judgments={'판정': []})['후보별 권고'][0]; print(next(s['판정'] for s in x['신호'] if s['신호'] == 'R1'))")
    got = {subprocess.run([sys.executable, "-c", code], capture_output=True, text=True, env={**os.environ, "PYTHONHASHSEED": str(k)}).stdout.strip() for k in range(4)}
    assert got == {"가까움"}, got                                                           # 실행마다 같은 결과
    for d in ("당사는 산업용 기계제품의 판매를 주요 사업으로 영위하고 있습니다.", "당사는 기계부품의 판매를 주요 사업으로 영위하고 있습니다."):
        assert r1("산업용 기계", d)[0]["판정"] == "가까움", d
    s, _ = r1("반도체 장비", "당사는 2001년에 설립되었습니다.", product_rows=[{"label": "반도체 소재", "amount": 60}, {"label": "반도체 장비", "amount": 40}])
    assert s["판정"] == "불명" and s["사실"]["같은 제품군 품목의 매출 비중"].startswith("40%") and s["사실"]["일치 수준"] == "같은 제품군 비중 절반 미만"
    s, _ = r1("반도체 장비", "당사는 반도체 분야 회사로 2001년에 설립되었습니다.", product_rows=[{"label": "반도체 소재", "amount": 100}, {"label": "반도체 장비"}, {"label": "식품", "amount": 50}])
    assert s["판정"] == "불명" and s["사실"]["일치 수준"] == "같은 제품군 비중 절반 미만" and s["사실"]["같은 제품군 품목의 매출 비중"].startswith("0%")   # 낱말이 걸린 줄에 금액이 없으면 가까움을 주지 않음
    assert r1("자동차 용품", "당사는 의료용품의 판매를 주요 사업으로 영위하고 있습니다.")[0]["판정"] == "불명"          # '용품'은 형식어 — 낱말로 세지 않음
    assert r1("기계", "당사는 기계용품의 판매를 주요 사업으로 영위하고 있습니다.")[0]["판정"] == "가까움"
    assert T._drop_josa("디스플레이 트레이 공작기계가 제품이 장비는 부품은") == "디스플레이 트레이 공작기계 제품 장비 부품"
    assert r1("공작기계", "당사는 2001년에 설립되었습니다.", product_rows=[{"label": "공작기계", "amount": 10 ** 400}])[0]["판정"] in ("가까움", "불명")


def test_model_facts_are_checked_against_source_1225():
    """문장을 읽는 일은 모델, 대조와 판정은 도구: 사용자 AI가 넣은 사실은 인용문이 그 원문에 글자 그대로 있을 때만 규칙에 들어가고, 지어낸 인용은 버린다. 받은 사실은 저장해 다시 쓰고, 받을 때마다 값이 다르면 '사실 갈림'."""
    t = {"role": "판매", "limited_risk": True, "products": "산업용 기계", "channel": "국내 제조업체에 도매", "description": "연구개발 없음"}
    cands = [{"name": "가", "description": "가상기계 주식회사는 산업용 기계를 수입하여 국내 소매업체에 공급하고 있다. 당사는 광고 및 판촉 활동을 수행하지 아니하며 본사 지침을 따른다."},
             {"name": "나", "description": "가상상사 주식회사는 산업용 기계를 직영 소매점에서 일반 소비자에게 판매한다."},
             {"name": "다", "description": "가상유통 주식회사는 산업용 기계를 국내 대리점에 공급한다. 자체 브랜드를 보유하고 있다."},
             {"name": "라", "description": "가상정밀 주식회사는 2001년에 설립되었다. 취급 품목은 산업용 기계 일체이다. 국내 대리점에 공급한다."}]
    sig = lambda r, n, k: next(s for x in r["후보별 권고"] if x["후보"] == n for s in x["신호"] if s["신호"] == k)
    cand = lambda r, n: next(x for x in r["후보별 권고"] if x["후보"] == n)
    first = T.review(t, cands)
    assert first["mode"] == "host_ai" and "facts" in first["단계"]
    ask = first["사실 요청"]["후보별 뽑을 항목과 관련 문장"]
    assert any("소매업체에 공급" in x for x in ask["가"]["거래단계"]) and ask["분석대상"]["거래단계"] == ["산업용 기계 국내 제조업체에 도매 연구개발 없음"] and "주된 품목" in ask["라"]
    base = T.review(t, cands, judgments={"판정": []})
    assert all(sig(base, n, "R2")["판정"] == "불명" for n in "가나다라") and sig(base, "라", "R1")["판정"] == "불명" and sig(base, "다", "R4")["판정"] == "다름"
    fake = [{"후보": "가", "항목": "거래단계", "값": "소매", "인용문": "당사는 일반 소비자에게 직접 판매하고 있다"},                     # 원문에 없는 문장
            {"후보": "가", "항목": "거래단계", "값": "소매", "인용문": "직영 소매점에서 일반 소비자에게 판매한다"},                       # 다른 후보의 문장
            {"후보": "가", "항목": "거래단계", "값": "도매", "인용문": "국내 소매업체에 납품하고 있다"},                               # 한 낱말을 바꾼 문장
            {"후보": "가", "항목": "거래단계", "값": "도매", "인용문": "공급"},                                                    # 너무 짧아 대조가 안 됨
            {"후보": "가", "항목": "거래단계", "값": "직판", "인용문": "국내 소매업체에 공급하고 있다"},                               # 받지 않는 값
            {"후보": "가", "항목": "판매 방식", "값": "도매", "인용문": "국내 소매업체에 공급하고 있다"},                              # 받지 않는 항목
            {"후보": "없는 회사", "항목": "거래단계", "값": "도매", "인용문": "국내 소매업체에 공급하고 있다"},
            {"후보": "분석대상", "항목": "거래단계", "값": "소매", "인용문": "소비자에게 직접 판매하는 소매"},                          # 분석대상 입력에 없는 문장
            {"후보": "라", "항목": "주된 품목", "값": "공작기계", "인용문": "취급 품목은 산업용 기계 일체이다"}]                        # 값이 인용문 안에 없음
    r = T.review(t, cands, facts={"사실": fake})
    assert r["모델이 읽은 사실"]["이번에 받은 항목 수(대조 통과)"] == 0 and r["모델이 읽은 사실"]["버린 수"] == len(fake)
    assert "다른 후보(나)" in r["모델이 읽은 사실"]["버린 사실"][1]["버린 까닭"]
    assert all(sig(r, n, "R2")["판정"] == "불명" for n in "가나다라") and sig(r, "라", "R1")["판정"] == "불명"   # 지어낸 인용은 판정을 움직이지 못함
    half = T.review(t, cands, facts={"사실": [{"후보": "가", "항목": "거래단계", "값": "도매", "인용문": "국내 소매업체에 공급하고 있다"}]})
    assert sig(half, "가", "R2")["판정"] == "불명" and "분석대상 쪽" in sig(half, "가", "R2")["이유"]       # 분석대상 쪽 사실이 없으면 비교하지 않음(도매로 가정하지 않음)
    good = [{"후보": "분석대상", "항목": "거래단계", "값": "도매", "인용문": "국내 제조업체에 도매"},
            {"후보": "가", "항목": "광고·마케팅 수행", "값": "안 함", "인용문": "당사는 광고 및 판촉 활동을 수행하지 아니하며"},
            {"후보": "나", "항목": "거래단계", "값": "소매", "인용문": "직영 소매점에서  일반 소비자에게 판매한다."},              # 띄어쓰기·문장부호 차이는 허용
            {"후보": "라", "항목": "주된 품목", "값": "산업용 기계", "인용문": "취급 품목은 산업용 기계 일체이다"}]
    r = T.review(t, cands, facts={"사실": good + fake[:1]})
    assert r["모델이 읽은 사실"]["이번에 받은 항목 수(대조 통과)"] == 4 and r["모델이 읽은 사실"]["버린 수"] == 1 and r["판정 주체"] == "없음(사실만 받음)"
    a2 = sig(r, "가", "R2")
    assert a2["판정"] == "가까움" and a2["판정 주체"].startswith("도구(사실 규칙)") and "모델" in a2["판정 주체"] and "국내 소매업체에 공급하고 있다" in a2["근거 문장"]
    assert sig(r, "나", "R2")["판정"] == "다름" and sig(r, "가", "R3")["판정"] == "가까움" and sig(r, "라", "R1")["판정"] == "가까움" and sig(r, "다", "R2")["판정"] == "불명"
    assert any(f["뽑은 주체"] == T.FACT_WHO and f["항목"] == "거래단계" for f in cand(r, "가")["사실"])
    again = T.review(t, cands, judgments={"판정": []})                                   # 사실을 다시 넣지 않아도 저장분으로 같은 결과
    assert [sig(again, n, k)["판정"] for n, k in (("가", "R2"), ("나", "R2"), ("가", "R3"), ("라", "R1"))] == ["가까움", "다름", "가까움", "가까움"]
    left = again["사실 요청"]["후보별 뽑을 항목과 관련 문장"]
    assert {"가", "나", "라"} <= set(again["모델이 읽은 사실"]["저장분을 쓴 후보"]) and "거래단계" not in left.get("가", {}) and "분석대상" not in left and "거래단계" in left["다"]   # 받은 사실은 다시 묻지 않음
    clash = T.review(t, cands, facts={"사실": [{"후보": "다", "항목": "연구개발·자체 브랜드", "값": "없음", "인용문": "자체 브랜드를 보유하고 있다"}]})
    assert sig(clash, "다", "R4")["판정"] == "불명"                                      # 낱말 규칙(있음)과 모델(없음)이 다르면 어느 쪽도 쓰지 않음
    assert any(x["항목"] == "연구개발·자체 브랜드" for x in cand(clash, "다")["사실 엇갈림"])
    split = T.review(t, cands, facts={"사실": [{"후보": "가", "항목": "거래단계", "값": "소매", "인용문": "국내 소매업체에 공급하고 있다"}]})
    g = cand(split, "가")["사실 갈림"][0]
    assert sig(split, "가", "R2")["판정"] == "불명" and g["항목"] == "거래단계" and {x["값"] for x in g["값들"]} == {"도매", "소매"} and all("국내 소매업체에 공급" in x["출처"] for x in g["값들"])


def test_gold_g01_trade_level_by_facts_1225():
    """판례 G01: 거래단계를 도구가 문장으로 읽지 않으면 차이가 광고비 하나라 '사람 확인' — 후보·분석대상 문장을 인용문으로 거래단계 사실을 넣으면 규칙이 다름으로 정해 '제외 후보'."""
    g = next(x for x in GOLD if x["id"] == "G01")
    n = g["candidate"]["name"]
    rec = lambda r: (r["후보별 권고"][0]["권고"], next(s["판정"] for s in r["후보별 권고"][0]["신호"] if s["신호"] == "R2"))
    assert rec(T.review(g["tested"], [g["candidate"]], judgments={"판정": []})) == ("사람 확인", "불명")
    facts = {"사실": [{"후보": n, "항목": "거래단계", "값": "도매", "인용문": "종합 도매업체이다"}, {"후보": n, "항목": "거래단계", "값": "소매", "인용문": "직영점을 운영하며 소매 판매도 한다"},
                    {"후보": "분석대상", "항목": "거래단계", "값": "도매", "인용문": "일본 내 양판점·도매상에 판매하는 판매자회사"}]}
    r = T.review(g["tested"], [g["candidate"]], facts=facts)
    assert r["모델이 읽은 사실"]["버린 수"] == 0 and rec(r) == ("제외 후보", "다름") and g["정답 권고"] == "제외 후보"


def test_trade_level_fact_rejects_industry_label_1225():
    """'도소매업' 같은 업종 분류 표현은 거래단계 사실로 받지 않음 — 판매 상대가 적힌 문장만."""
    c = {"name": "가", "description": "가상상사 주식회사는 기계부품 도ㆍ소매업을 사업목적으로 설립되었다. 당사는 국내 제조업체에 도매로 공급한다."}
    t = {"role": "판매", "products": "기계부품", "channel": "국내 제조업체에 도매로 판매"}
    f = lambda v, q: {"후보": "가", "항목": "거래단계", "값": v, "인용문": q}
    r = T.review(t, [c], facts={"사실": [f("도매", "기계부품 도ㆍ소매업을 사업목적으로"), f("소매", "기계부품 도ㆍ소매업을 사업목적으로"), f("도소매", "기계부품 도ㆍ소매업을 사업목적으로"),
                                      f("도매", "국내 제조업체에 도매로 공급한다")]})
    m = r["모델이 읽은 사실"]
    assert m["이번에 받은 항목 수(대조 통과)"] == 1 and m["버린 수"] == 3 and all("업종 분류" in d["버린 까닭"] for d in m["버린 사실"])
    assert "업종 분류" in T.FACT_ITEMS["거래단계"]["묻는 것"]


def test_model_facts_review_fixes_1225():
    """검토 반영: 제조 말이 없는 후보는 모델 사실로 채움(엇갈림 아님), 품목 사실을 넣어도 불명이면 포함하지 않음, role이 없고 후보 제조가 불명이면 거래단계만으로 가까움을 주지 않음,
    분석대상 쪽 사실 요청, 갈림은 '저장분 바꿈'으로 풂, 형식이 틀려도 멈추지 않음, 분석대상 입력과 모델 사실이 다르면 알림."""
    sig = lambda r, k, n="가": next(s for x in r["후보별 권고"] if x["후보"] == n for s in x["신호"] if s["신호"] == k)
    cand = lambda r, n="가": next(x for x in r["후보별 권고"] if x["후보"] == n)
    f = lambda who, it, v, q: {"후보": who, "항목": it, "값": v, "인용문": q}
    t = {"role": "판매", "limited_risk": True, "products": "산업용 기계", "channel": "국내 제조업체에 도매로 판매"}
    c = {"name": "가", "description": "가상상사 주식회사는 산업용 기계를 해외에서 들여와 국내 대리점에 공급한다. 당사는 물건을 만들지 않고 사서 판다."}
    tq, cq = f("분석대상", "거래단계", "도매", "국내 제조업체에 도매로 판매"), f("가", "거래단계", "도매", "국내 대리점에 공급한다")
    r = T.review(t, [c], facts={"사실": [tq, cq, f("가", "직접 제조", "안 함", "당사는 물건을 만들지 않고 사서 판다")]})
    assert sig(r, "R2")["판정"] == "가까움" and not [x for x in cand(r).get("사실 엇갈림", []) if x["항목"] == "직접 제조 여부"]
    # 품목 사실을 넣었는데 품목이 여전히 불명이면 포함하지 않음
    c2 = {"name": "나", "description": "가상무역 주식회사는 2001년에 설립되었다. 취급 품목은 식품 포장재이다. 당사는 국내 대리점에 공급한다."}
    base = T.review(t, [c2], judgments={"판정": []})
    r = T.review(t, [c2], facts={"사실": [f("나", "주된 품목", "식품 포장재", "취급 품목은 식품 포장재이다")]})
    assert sig(r, "R1", "나")["판정"] == "불명" and cand(r, "나")["권고"] == cand(base, "나")["권고"] == "사람 확인"
    # role이 없고 후보 제조가 불명이면 거래단계가 같아도 가까움을 주지 않음
    t0 = {"products": "산업용 기계", "channel": "국내 제조업체에 도매로 판매"}
    c3 = {"name": "다", "description": "가상정공 주식회사는 산업용 기계의 제조 및 판매업을 영위한다. 당사는 국내 대리점에 공급한다."}
    r = T.review(t0, [c3], facts={"사실": [tq, f("다", "거래단계", "도매", "국내 대리점에 공급한다")]})
    assert sig(r, "R2", "다")["판정"] == "불명"
    # 후보 쪽 거래단계만 받았으면 분석대상 쪽을 물음
    c9 = {"name": "가", "description": "가상물산 주식회사는 산업용 기계를 들여와 국내 대리점에 공급한다."}
    r = T.review({**t, "channel": "국내 제조업체에 판매"}, [c9], facts={"사실": [cq]})
    ask = r["사실 요청"]["후보별 뽑을 항목과 관련 문장"]
    assert "거래단계" in ask["분석대상"] and "거래단계" not in ask.get("가", {}) and "직접 제조" in ask.get("가", {})
    # 갈림: 받을 때마다 값이 다르면 쓰지 않고, 사람이 확인한 사실을 '저장분 바꿈'으로 넣으면 풀림
    c4 = {"name": "라", "description": "가상유통 주식회사는 산업용 기계를 국내 대리점에 공급하고 직영점에서 소비자에게도 판매한다."}
    a, b = f("라", "거래단계", "도매", "국내 대리점에 공급하고"), f("라", "거래단계", "소매", "직영점에서 소비자에게도 판매한다")
    T.review(t, [c4], facts={"사실": [tq, a]})
    r = T.review(t, [c4], facts={"사실": [a, b]})
    assert cand(r, "라")["사실 갈림"] and sig(r, "R2", "라")["판정"] == "불명" and "저장분 바꿈" in cand(r, "라")["사실 갈림"][0]["처리"]
    assert sig(T.review(t, [c4], facts={"사실": [a, b]}), "R2", "라")["판정"] == "불명"          # 다시 넣기만 해서는 풀리지 않음
    r = T.review(t, [c4], facts={"사실": [a, b], "저장분 바꿈": True})
    assert not cand(r, "라").get("사실 갈림") and sig(r, "R2", "라")["판정"] == "다름"
    assert sig(T.review(t, [c4], judgments={"판정": []}), "R2", "라")["판정"] == "다름"
    # 형식이 틀려도 멈추지 않고 까닭을 남김
    for bad in ({"사실": [{"후보": ["가"], "항목": "거래단계", "값": "도매", "인용문": "국내 대리점에 공급한다"}]}, {"없는 칸": 1}, {"사실": "글"}):
        r = T.review(t, [c], facts=bad)
        assert "error" not in r and r["모델이 읽은 사실"]["버린 수"] >= 1
    # 분석대상 입력과 모델이 읽은 사실이 다르면 입력을 따르고 알림
    t2 = {**t, "description": "당사는 광고를 직접 집행한다는 말은 없고 본사 지침을 따른다."}
    r = T.review(t2, [c], facts={"사실": [f("분석대상", "광고·마케팅 수행", "함", "광고를 직접 집행한다는 말은 없고")]})
    assert any(x.get("대상") == "분석대상" and x["항목"] == "광고·마케팅 수행" for x in cand(r).get("사실 엇갈림", []))


def test_model_facts_review_fixes_2_1225():
    """재검토 반영: 업종 표현 거르기는 띄어쓰기를 지우지 않은 인용문에서, '저장분 바꿈'은 넣은 항목만, 분석대상의 제조·품목 사실은 받지 않음, 양쪽 다 서술이 없으면 한 번에 양쪽에 물음."""
    sig = lambda r, k, n="가": next(s for x in r["후보별 권고"] if x["후보"] == n for s in x["신호"] if s["신호"] == k)
    f = lambda who, it, v, q: {"후보": who, "항목": it, "값": v, "인용문": q}
    t = {"role": "판매", "limited_risk": True, "products": "산업용 기계", "channel": "국내 제조업체에 도매로 판매"}
    tq = f("분석대상", "거래단계", "도매", "국내 제조업체에 도매로 판매")
    c = {"name": "가", "description": "가상상사 주식회사는 산업용 기계를 국내 대리점에 공급하고 온라인몰에서도 소매로 판매한다. 일부는 국내 도소매업체에 공급한다. 당사는 물건을 만들지 않고 사서 판다. 당사는 광고를 하지 않는다."}
    r = T.review(t, [c], facts={"사실": [tq, f("가", "거래단계", "도매", "국내 대리점에 공급하고"), f("가", "거래단계", "소매", "온라인몰에서도 소매로 판매한다"),
                                      f("가", "직접 제조", "안 함", "당사는 물건을 만들지 않고 사서 판다"), f("가", "광고·마케팅 수행", "안 함", "당사는 광고를 하지 않는다")]})
    assert r["모델이 읽은 사실"]["버린 수"] == 0 and sig(r, "R2")["판정"] == "다름" and sig(r, "R3")["판정"] == "가까움"
    for q, n in (("국내 도소매업체에 공급한다", 0), ("기계 도소매업을 영위", 1), ("의류도소매업 및 수출입업", 1), ("도, 소매업을 목적으로", 1), ("국내 도ㆍ소매업체에 공급한다", 0),
                 ("쇼케이스 도소매와 제조 및 설치", 1), ("업태는 도/소매이고 종목은 기계", 1), ("업태: 도, 소매 종목: 기계", 1), ("국내 도/소매업체에 공급한다", 0), ("업종 및 주요사업 내용:도소매(기계기구)", 1), ("모터의 수리, 중개 및 도ㆍ소매업 등을", 1)):
        c2 = {"name": "나", "description": f"가상물산 주식회사는 {q}."}
        assert T.review(t, [c2], facts={"사실": [f("나", "거래단계", "도매", q)]})["모델이 읽은 사실"]["버린 수"] == n, q
    # 저장분 바꿈은 넣은 항목만
    r = T.review(t, [c], facts={"사실": [f("가", "거래단계", "도매", "국내 대리점에 공급하고")]})
    assert sig(r, "R2")["판정"] == "불명"                                                  # 도매+소매 뒤에 도매만 → 갈림
    r = T.review(t, [c], facts={"사실": [f("가", "거래단계", "도매", "국내 대리점에 공급하고"), f("가", "거래단계", "소매", "온라인몰에서도 소매로 판매한다")], "저장분 바꿈": True})
    assert sig(r, "R2")["판정"] == "다름" and sig(r, "R3")["판정"] == "가까움"              # 광고 사실은 그대로
    # 분석대상의 제조·품목은 사실로 받지 않음
    m = T.review(t, [c], facts={"사실": [f("분석대상", "직접 제조", "함", "국내 제조업체에 도매로 판매")]})["모델이 읽은 사실"]
    assert m["이번에 받은 항목 수(대조 통과)"] == 0 and "입력(role·products)" in m["버린 사실"][0]["버린 까닭"]
    # 양쪽 다 서술이 없으면 한 번에 양쪽에
    t3 = {"role": "판매", "products": "산업용 기계", "channel": "국내 제조업체에 판매함"}
    c3 = {"name": "다", "description": "가상정밀 주식회사는 산업용 기계를 국내 대리점에 공급한다."}
    ask = T.review(t3, [c3], judgments={"판정": []})["사실 요청"]["후보별 뽑을 항목과 관련 문장"]
    assert {"광고·마케팅 수행", "연구개발·자체 브랜드", "거래단계"} <= set(ask["분석대상"]) and {"광고·마케팅 수행", "연구개발·자체 브랜드"} <= set(ask["다"])
    # 조사 '-도' 뒤 쉼표('온라인몰에서도, 소매 고객에게')는 업종 표현이 아님
    c5 = {"name": "마", "description": "가상상회 주식회사는 산업용 기계를 국내 대리점에 공급한다. 직영 온라인몰에서도, 소매 고객에게 직접 판매한다. 당사는 물건을 만들지 않고 사서 판다."}
    r = T.review(t, [c5], facts={"사실": [f("마", "거래단계", "도매", "국내 대리점에 공급한다"), f("마", "거래단계", "소매", "직영 온라인몰에서도, 소매 고객에게 직접 판매한다"),
                                       f("마", "직접 제조", "안 함", "당사는 물건을 만들지 않고 사서 판다")]})
    assert r["모델이 읽은 사실"]["버린 수"] == 0 and sig(r, "R2", "마")["판정"] == "다름"
    # 저장분 바꿈은 마지막 회차에 합침 — 오래된 다른 항목이 밀려나지 않음
    c6 = {"name": "바", "description": "가상기공 주식회사는 산업용 기계를 국내 대리점에 공급하고 직영점에서 소비자에게도 판매한다. 당사는 연구소가 없다. 당사는 광고를 하지 않는다. 광고 대행사를 쓰지 않는다. 판촉 행사도 하지 않는다. 홍보 활동은 하지 않는다."}
    T.review(t, [c6], facts={"사실": [f("바", "연구개발·자체 브랜드", "없음", "당사는 연구소가 없다")]})
    for i, q in enumerate(("당사는 광고를 하지 않는다", "광고 대행사를 쓰지 않는다", "판촉 행사도 하지 않는다", "홍보 활동은 하지 않는다")):
        T.review(t, [c6], facts={"사실": [f("바", "광고·마케팅 수행", "안 함", q), f("바", "거래단계", "도매" if i % 2 else "소매", "국내 대리점에 공급하고" if i % 2 else "직영점에서 소비자에게도 판매한다")]})
    key = T._mf_key("바", T._fact_text(c6))
    assert len(T._facts_load()[key]) == T.FACT_KEEP == 5 and sig(T.review(t, [c6], judgments={"판정": []}), "R4", "바")["판정"] == "가까움"
    r = T.review(t, [c6], facts={"사실": [f("바", "거래단계", "도매", "국내 대리점에 공급하고"), f("바", "거래단계", "소매", "직영점에서 소비자에게도 판매한다")], "저장분 바꿈": True})
    assert sig(r, "R2", "바")["판정"] == "다름"
    assert sig(r, "R4", "바")["판정"] == "가까움"


def test_blockers_for_screen_1225():
    """사람 확인 후보마다 막는 사유를 전부 — 사유마다 받은 공시 자료에 서술이 없는지·있는데 못 정했는지·사람 판단인지와 무엇을 받으면 풀리는지. 권고·판정은 그대로."""
    t = {"role": "판매", "limited_risk": True, "products": "산업용 기계", "channel": "국내 제조업체에 도매로 판매"}
    cs = [{"name": "가", "description": "가상상사 주식회사는 계측기기의 판매를 목적으로 2001년에 설립되었다."},
          {"name": "나", "description": "가상물산 주식회사는 2001년에 설립되었다. 주요 고객은 국내 대리점이다."},
          {"name": "다", "description": "가상정공 주식회사는 산업용 기계의 제조 및 판매업을 영위한다."}]
    r = T.review(t, cs, judgments={"판정": []})
    by = {x["후보"]: x for x in r["후보별 권고"]}
    b = lambda n: {z["사유"]: z for z in by[n]["선별에 넘길 막는 사유"]}
    assert all(by[n]["권고"] == "사람 확인" for n in "가나다")
    assert b("가")["거래단계"]["상태"].startswith("공개 자료에 없음") and b("가")["품목"]["상태"].startswith("공개 자료에 있으나 불명")
    assert b("나")["거래단계"]["상태"].startswith("공개 자료에 있으나 불명") and "문장 1개" in b("나")["거래단계"]["상태"] and b("나")["품목"]["상태"].startswith("공개 자료에 없음")
    assert "제조 여부" in b("다") and "거래단계" not in b("다")
    assert all(z["받으면_풀리는_것"] and z["까닭"] for n in "가나다" for z in by[n]["선별에 넘길 막는 사유"])
    assert "주요 매출처 유형" in b("가")["거래단계"]["받으면_풀리는_것"] and "제품별 매출 구성" in b("가")["품목"]["받으면_풀리는_것"]
    assert "review_blockers" in r["계산 다음 단계"]
    lab = T.review(t, [{"name": "라", "description": "가상무역 주식회사는 기계기구 도소매업을 영위한다."}], judgments={"판정": []})["후보별 권고"][0]
    assert next(z for z in lab["선별에 넘길 막는 사유"] if z["사유"] == "거래단계")["상태"].startswith("공개 자료에 없음")      # 업종 표현은 판매 상대 서술이 아님
    g = next(x for x in GOLD if x["id"] == "G01")
    one = T.review(g["tested"], [g["candidate"]], judgments={"판정": []})["후보별 권고"][0]
    assert any(z["사유"] == "공시 숫자 차이" and z["상태"].startswith("자료는 있음") for z in one["선별에 넘길 막는 사유"])


def test_blockers_branches_1225():
    """막는 사유의 상태·받을 것이 실제 까닭과 맞는지 — 기능 대분류(판단불가·혼합), 분석대상 쪽 거래단계, 엇갈림, 원문 없음, 낱말 기준 없음, 업종 표현."""
    t = {"role": "판매", "limited_risk": True, "products": "산업용 기계", "channel": "국내 제조업체에 도매로 판매"}
    key = "선별에 넘길 막는 사유"

    def b(tested, cand, **kw):
        x = T.review(tested, [cand], **({"judgments": {"판정": []}} if "facts" not in kw else {}), **kw)["후보별 권고"][0]
        assert x["권고"] == "사람 확인"
        return {z["사유"]: z for z in x[key]}

    base = "가상상사 주식회사는 산업용 기계를 국내 대리점에 공급한다."
    m = b(t, {"name": "가", "description": base, "mix": {"coverage": 0.3}})
    assert "공시 숫자 차이" not in m and m["기능 대분류"]["상태"].startswith("공개 자료에 없음") and "매출 구성" in m["기능 대분류"]["받으면_풀리는_것"]
    m = b(t, {"name": "가", "description": base, "mix": {"product": 0.4, "merchandise": 0.3, "service": 0.3, "coverage": 1.0}})
    assert "공시 숫자 차이" not in m and m["기능 대분류 혼합"]["상태"].startswith("자료는 있음") and "제14조" not in m["기능 대분류 혼합"]["받으면_풀리는_것"]
    m = b(t, {"name": "가", "description": base})
    assert "거래단계" in m and m["분석대상 거래단계"]["상태"].startswith("분석대상 입력에 없음")          # 양쪽 다 없으면 둘 다 적음
    f = lambda who, item, v, q: {"후보": who, "항목": item, "값": v, "인용문": q}
    m = b(t, {"name": "가2", "description": base + " 당사는 물건을 만들지 않고 사서 판다."},
          facts={"사실": [f("가2", "거래단계", "도매", "국내 대리점에 공급한다"), f("가2", "직접 제조", "안 함", "당사는 물건을 만들지 않고 사서 판다")]})
    assert "거래단계" not in m and "분석대상" in m["분석대상 거래단계"]["받으면_풀리는_것"]               # 이미 넣은 후보 쪽을 다시 묻지 않음
    for d in ("가상무역 주식회사는 기계기구 도매업을 영위한다.", "가상무역 주식회사는 기계기구 소매업을 영위한다."):
        assert b(t, {"name": "라", "description": d})["거래단계"]["상태"].startswith("공개 자료에 없음")
    assert b(t, {"name": "라2", "description": "가상무역 주식회사는 기계기구를 도매업체와 소매점에 판매한다."})["거래단계"]["상태"].startswith("공개 자료에 있으나 불명")
    m = b({"role": "판매", "limited_risk": True, "channel": "국내 제조업체에 도매로 판매"}, {"name": "마", "description": ""})
    assert m["다른 사업 비중"]["상태"].startswith("공개 자료에 없음") and m["품목"]["상태"].startswith("공개 자료에 없음")
    m = b({"role": "판매", "limited_risk": True, "products": "기타", "channel": "x"}, {"name": "마2", "description": "가상상사 주식회사는 산업용 기계를 판매한다."})
    assert m["품목"]["상태"].startswith("분석대상 입력에 없음") and "product_words" in m["품목"]["받으면_풀리는_것"]
    ad = "가상상사 주식회사는 산업용 기계를 판매한다. 광고는 자체 기획하여 집행한다."
    m = b({**t, "channel": t["channel"] + ". 광고는 자체 기획하여 집행한다"}, {"name": "바", "description": ad})
    assert "분석대상 입력이 엇갈림" in m["분석대상 광고·마케팅 수행"]["상태"] and "분석대상 입력 정리" in m["분석대상 광고·마케팅 수행"]["받으면_풀리는_것"]
    m = b({**t, "channel": t["channel"] + ". 광고는 자체 기획하여 집행한다"}, {"name": "바2", "description": "가상상사 주식회사는 산업용 기계를 판매한다."})
    assert m["광고·마케팅 수행"]["상태"].startswith("공개 자료에 없음") and "분석대상 광고·마케팅 수행" in m      # 한쪽이 엇갈려도 다른 쪽 '없음'이 빠지지 않음
    m = b({"role": "판매", "products": "산업용 기계", "channel": "국내 제조업체에 도매로 판매"}, {"name": "사2", "description": ad},
          facts={"사실": [f("사2", "광고·마케팅 수행", "안 함", "광고는 자체 기획하여 집행한다")]})
    assert m["광고·마케팅 수행"]["상태"].startswith("자료는 있음") and m["분석대상 광고·마케팅 수행"]["상태"].startswith("분석대상 입력에 없음")
    m = b(t, {"name": "자", "description": "가상상사 주식회사는 산업용 기계를 판매한다.", "advert": 0.02, "rnd": 0.01})
    assert "분석대상의 광고선전비" in m["광고·마케팅 수행"]["받으면_풀리는_것"] and "서술·금액 0" not in m["광고·마케팅 수행"]["상태"] and "분석대상의 연구개발비" in m["연구개발·자체 브랜드"]["받으면_풀리는_것"]
    m = b({"role": "판매", "products": "산업용 기계", "channel": "국내 제조업체에 도매로 판매", "advert": 0.01, "rnd": 0.02}, {"name": "차", "description": "가상상사 주식회사는 산업용 기계를 판매한다."})
    for nm, w in (("광고·마케팅 수행", "광고선전비"), ("연구개발·자체 브랜드", "연구개발비")):          # 이미 넣은 분석대상 금액을 다시 받으라고 적지 않음
        assert f"후보의 {w}/매출" in m[nm]["받으면_풀리는_것"] and f"후보의 {w}/매출" in m["분석대상 " + nm]["받으면_풀리는_것"] and f"분석대상의 {w}" not in m["분석대상 " + nm]["받으면_풀리는_것"]
    m = b(t, {"name": "타", "description": "가상상사 주식회사는 산업용 기계를 판매한다."})
    assert "양쪽의 광고선전비/매출" in m["광고·마케팅 수행"]["받으면_풀리는_것"] and "양쪽의 연구개발비/매출" in m["연구개발·자체 브랜드"]["받으면_풀리는_것"]   # 양쪽 금액이 다 없으면 한쪽만 받으라고 적지 않음
    m = b(t, {"name": "카", "description": ad, "advert": 0.02}, facts={"사실": [f("카", "광고·마케팅 수행", "안 함", "광고는 자체 기획하여 집행한다")]})
    assert "분석대상의 광고선전비/매출" in m["광고·마케팅 수행"]["받으면_풀리는_것"]
    for d in ("가상무역 주식회사는 도매와 소매업을 영위한다.", "가상무역 주식회사는 소매유통업을 영위한다.", "가상무역 주식회사는 도매 및 소매업을 영위한다.", "가상무역 주식회사는 기계기구 도매 및 상품중개업을 영위한다.", "가상무역 주식회사는 도매·소매업을 영위한다."):
        assert b(t, {"name": "라3", "description": d})["거래단계"]["상태"].startswith("공개 자료에 없음")
    m = b(t, {"name": "사", "description": ad}, facts={"사실": [f("사", "광고·마케팅 수행", "안 함", "광고는 자체 기획하여 집행한다")]})
    assert m["광고·마케팅 수행"]["상태"].startswith("자료는 있음") and "엇갈림" in m["광고·마케팅 수행"]["까닭"]
    m = b({**t, "advert": 0.01}, {"name": "아", "description": "가상상사 주식회사는 산업용 기계를 판매한다.", "advert": 0.08})
    assert "공시 숫자 차이" in m and "광고·마케팅 수행 다름" not in m                                 # 같은 숫자 차이를 두 줄로 적지 않음


def test_related_party_amount_facts_1226():
    """도구가 특수관계 금액을 못 읽은 후보 — 주석 원문을 요청에 싣고, 모델이 읽은 금액은 인용문·숫자·단위 표기를 원문과 대조해 통과한 것만 곱하고 더한다. 0으로 간주하지 않는다."""
    t = {"role": "판매", "limited_risk": True, "products": "산업용 기계", "channel": "국내 제조업체에 도매로 판매"}
    note = "특수관계자와의 거래\n(단위: 천원)\n구분 | 회사명 | 매출 | 매입\n지배기업 | 가상홀딩스 | 1,200,000 | 300,000\n기타 | 가상물류 | 50,000 | 20,000\n합계 | 1,250,000 | 320,000"
    c = {"name": "가", "description": "가상상사 주식회사는 산업용 기계를 판매한다.", "related_note": {"text": note, "truncated": False, "need": ["매출", "매입"]}}
    c2 = {"name": "나", "description": "가상물산 주식회사는 산업용 기계를 판매한다."}
    r = T.review(t, [c, c2], judgments={"판정": []})
    ask = r["특수관계 사실 요청"]
    assert list(ask["후보별"]) == ["가"] and ask["후보별"]["가"]["주석 원문"] == note and ask["후보별"]["가"]["뽑을 항목"] == ["특수관계 매출 금액", "특수관계 매입 금액", "특수관계 그 밖의 거래"]
    f = lambda item, v, q, u="천원", uq="(단위: 천원)", who="가": {"후보": who, "항목": item, "값": v, "단위": u, "인용문": q, "단위 인용문": uq}
    tot = "합계 | 1,250,000 | 320,000"
    r = T.review(t, [c, c2], facts={"사실": [f("특수관계 매출 금액", "1,250,000", tot), f("특수관계 매입 금액", "320,000", tot)]})
    x = next(z for z in r["후보별 권고"] if z["후보"] == "가")["선별에 넘길 특수관계 값"]
    assert x["related_party_revenue"] == 1_250_000_000 and x["related_party_purchase"] == 320_000_000 and r["특수관계 사실 요청"]["후보별"]["가"]["뽑을 항목"] == ["특수관계 그 밖의 거래"]   # 그 밖의 수익·비용은 늘 물음
    assert "선별에 넘길 특수관계 값" not in next(z for z in r["후보별 권고"] if z["후보"] == "나")
    rows = [f("특수관계 매출 금액", "1,200,000", "지배기업 | 가상홀딩스 | 1,200,000 | 300,000"), f("특수관계 매출 금액", "50,000", "기타 | 가상물류 | 50,000 | 20,000")]
    r = T.review(t, [c, c2], facts={"사실": rows + rows})                                          # 거래 상대별 줄은 더하고, 같은 줄을 두 번 넣어도 한 번만
    x = next(z for z in r["후보별 권고"] if z["후보"] == "가")["선별에 넘길 특수관계 값"]
    assert x["related_party_revenue"] == 1_250_000_000 and "related_party_purchase" not in x and r["특수관계 사실 요청"]["후보별"]["가"]["뽑을 항목"] == ["특수관계 매입 금액", "특수관계 그 밖의 거래"]
    bad = [f("특수관계 매출 금액", "1,250,000", "합계 | 9,999,999 | 320,000"),            # 인용문이 원문에 없음
           f("특수관계 매출 금액", "1,250,001", tot),                                     # 숫자가 인용문에 없음
           f("특수관계 매출 금액", "250,000", tot),                                       # 숫자의 일부만
           f("특수관계 매출 금액", "1,250,000", tot, "백만원", "(단위: 천원)"),              # 단위가 표기와 다름
           f("특수관계 매출 금액", "1,250,000", tot, "천원", "(단위: 백만원)"),              # 단위 표기가 원문에 없음
           f("특수관계 매출 금액", "1,250,000", tot, "원", "(단위: 천원)"),
           f("특수관계 매출 금액", "1,250,000", tot, who="나"),                            # 주석 원문을 받지 않은 후보
           f("특수관계 매입 금액", "약 3억", tot)]
    r = T.review(t, [c, c2], facts={"사실": bad})
    assert len(r["모델이 읽은 사실"]["버린 특수관계 사실"]) == len(bad) and all("선별에 넘길 특수관계 값" not in z for z in r["후보별 권고"])
    r = T.review(t, [c, c2], facts={"사실": [f("특수관계 매입 금액", "항목 없음", "구분 | 회사명 | 매출 | 매입", "", "")]})   # 인용한 표 줄에 매입 칸이 있으면 '항목 없음'을 받지 않음(검토 반영)
    assert all("선별에 넘길 특수관계 값" not in z for z in r["후보별 권고"]) and "매입' 칸이 있음" in r["모델이 읽은 사실"]["버린 특수관계 사실"][0]["버린 까닭"]
    c_s = {**c, "related_note": {"text": "특수관계자와의 거래\n(단위: 천원)\n구분 | 회사명 | 매출\n지배기업 | 가상홀딩스 | 1,200,000\n합계 | 1,200,000", "truncated": False, "need": ["매출", "매입"]}}
    r = T.review(t, [c_s, c2], facts={"사실": [f("특수관계 매입 금액", "항목 없음", "구분 | 회사명 | 매출", "", "")]})
    x = next(z for z in r["후보별 권고"] if z["후보"] == "가")["선별에 넘길 특수관계 값"]
    assert x["related_party_purchase"] == 0 and "0으로 봄" in x["related_zero_basis"]["related_party_purchase"] and "제1024호" in x["related_zero_basis"]["related_party_purchase"]   # 주석 표에 없음 → 0으로 봄(2026-12-26)
    assert "data_gaps" not in x and any(e["상태"].startswith("0으로 봄") for e in x["근거"])
    r = T.review(t, [c_s, c2], facts={"사실": [f("특수관계 매입 금액", "항목 없음", "구분 | 회사명 | 매출", "", ""), f("특수관계 매입 금액", "1,200,000", "합계 | 1,200,000")]})
    assert all("선별에 넘길 특수관계 값" not in z for z in r["후보별 권고"]) and len(r["모델이 읽은 사실"]["버린 특수관계 사실"]) == 2
    # 검토 반영: 단위는 통째로, 같은 줄 두 번은 표기가 달라도 한 번, 소수·음수, 도구가 이미 읽은 항목
    got = lambda rows, cand=c: (lambda r: (next(z for z in r["후보별 권고"] if z["후보"] == cand["name"]).get("선별에 넘길 특수관계 값") or {}, r.get("모델이 읽은 사실", {}).get("버린 특수관계 사실", [])))(T.review(t, [cand, c2], facts={"사실": rows}))
    for u, uq in (("원", "원"), ("원", "원)"), ("천원", "천원"), ("원", "(단위: 천원)")):
        assert got([f("특수관계 매출 금액", "1,250,000", tot, u, uq)])[0] == {}                       # 단위 인용문은 '단위: ○원' 표기 그대로, 단위와 통째로 같아야
    big = {"name": "라", "description": "가상상사 주식회사는 산업용 기계를 판매한다.", "related_note": {"text": "특수관계자 거래 (단위: 십억원)\n구분 | 매출 | 매입\n합계 | 0.5 | 1,234.5\n가상물류 | (1,200) | 30\n당기 중 매출 654 백만원을 인식", "need": ["매출", "매입"]}}
    assert got([f("특수관계 매출 금액", "0.5", "합계 | 0.5 | 1,234.5", "억원", "(단위: 십억원)", "라")], big)[0] == {}
    assert got([f("특수관계 매출 금액", "0.5", "합계 | 0.5 | 1,234.5", "십억원", "(단위: 십억원)", "라")], big)[0]["related_party_revenue"] == 500_000_000
    for v in ("5", "1,234", "234.5"):
        assert got([f("특수관계 매입 금액", v, "합계 | 0.5 | 1,234.5", "십억원", "(단위: 십억원)", "라")], big)[0] == {}     # 소수의 일부만 맞는 값
    assert got([f("특수관계 매출 금액", "1,200", "가상물류 | (1,200) | 30", "십억원", "(단위: 십억원)", "라")], big)[0] == {}       # 괄호 음수
    assert got([f("특수관계 매출 금액", "654", "당기 중 매출 654 백만원을 인식", "백만원", "", "라")], big)[0]["related_party_revenue"] == 654_000_000   # 숫자 바로 뒤 단위
    assert got([f("특수관계 매출 금액", "654", "당기 중 매출 654 백만원을 인식", "천원", "(단위: 십억원)", "라")], big)[0] == {}
    twice = [f("특수관계 매출 금액", "1,250,000", tot), f("특수관계 매출 금액", "1250000", "합계 | 1,250,000 | 320,000 ", "천원", "(단위:천원)"), f("특수관계 매출 금액", "1,250,000", "합계 | 1,250,000")]
    assert got(twice)[0]["related_party_revenue"] == 1_250_000_000
    only = {**c, "name": "마", "related_note": {"text": note, "need": ["매입"]}}
    x, d = got([f("특수관계 매출 금액", "1,250,000", tot, who="마"), f("특수관계 매입 금액", "320,000", tot, who="마")], only)
    assert "related_party_revenue" not in x and x["related_party_purchase"] == 320_000_000 and "이미 읽은" in d[0]["버린 까닭"]
    r = T.review(t, [c, c2], facts={"사실": [f("특수관계 매출 금액", "1,250,000", tot, who="없는 회사")]})
    assert len(r["모델이 읽은 사실"]["버린 특수관계 사실"]) == 1 and not r["모델이 읽은 사실"]["버린 사실"]
    # 숫자·부호·단위는 원문 자리에서 읽음: 숫자 중간부터 인용, 소수점·괄호를 뺀 인용, 숫자에 붙은 단위와 다른 단위, 같은 줄의 다른 금액
    assert got([f("특수관계 매출 금액", "250,000", "250,000 | 320,000")])[0] == {}
    assert got([f("특수관계 매출 금액", "05", "합계 | 05 | 12345", "십억원", "(단위: 십억원)", "라")], big)[0] == {}
    assert got([f("특수관계 매입 금액", "12345", "합계 | 05 | 12345", "십억원", "(단위: 십억원)", "라")], big)[0] == {}
    assert got([f("특수관계 매출 금액", "1,200", "가상물류 | 1,200 | 30", "십억원", "(단위: 십억원)", "라")], big)[0] == {}
    assert got([f("특수관계 매출 금액", "654", "당기 중 매출 654 백만원을 인식", "십억원", "(단위: 십억원)", "라")], big)[0] == {}
    x, d = got([f("특수관계 매출 금액", "1,250,000", tot), f("특수관계 매출 금액", "320,000", tot)])
    assert x == {} and len(d) == 2 and all("같은 원문 줄" in z["버린 까닭"] for z in d)
    x, d = got([f("특수관계 매출 금액", "1,250,000", tot), f("특수관계 매출 금액", "1,250,000", tot, "원", "(단위: 천원)")])
    assert "related_party_revenue" not in x and "합계를 내지 않음" in x["data_gaps"]["related_party_revenue"] and len(d) == 1     # 같은 줄을 다른 단위로 한 번 더 — 버려진 것이 있으니 합계를 내지 않음
    multi = {"name": "사", "description": "가상상사 주식회사는 산업용 기계를 판매한다.", "related_note": {"text": "특수관계자 거래 (단위: 천원)\n가상물류 | 매출 | 500\n한국가상물류 | 매출 | 500\n자본금 1억 2,000만원을 출자\n특수관계자 | 매출 | 매입", "need": []}}
    assert got([f("특수관계 매출 금액", "500", "가상물류 | 매출 | 500", who="사"), f("특수관계 매출 금액", "500", "한국가상물류 | 매출 | 500", who="사")], multi)[0]["related_party_revenue"] == 1_000_000   # 다른 줄의 같은 금액은 따로
    assert got([f("특수관계 매출 금액", "2,000", "자본금 1억 2,000만원을 출자", "만원", "", "사")], multi)[0] == {}
    assert got([f("특수관계 매출 금액", "거래 없음 명시", "특수관계자 | 매출 | 매입", "", "", "사")], multi)[0] == {}                     # 표의 줄은 '거래 없음' 근거가 못 됨
    # 띄어 쓴 단위도 숫자에 붙은 단위, 넣은 사실 일부가 버려지면 남은 줄만 더하지 않고 다시 물음
    sp = {"name": "아", "description": "가상상사 주식회사는 산업용 기계를 판매한다.", "related_note": {"text": "특수관계자 거래 (단위: 십억원)\n당기 중 매출 654백만 원을 인식\n당기 중 매입은 12억 원이며 지분율 51%임\n지배기업 | 1,200 | 300\n기타 | 50 | 20", "need": ["매출", "매입"]}}
    assert got([f("특수관계 매출 금액", "654", "당기 중 매출 654백만 원을 인식", "십억원", "(단위: 십억원)", "아")], sp)[0].get("related_party_revenue") is None
    assert got([f("특수관계 매출 금액", "654", "당기 중 매출 654백만 원을 인식", "백만원", "", "아")], sp)[0]["related_party_revenue"] == 654_000_000
    assert got([f("특수관계 매입 금액", "12", "당기 중 매입은 12억 원이며", "십억원", "(단위: 십억원)", "아")], sp)[0].get("related_party_purchase") is None
    assert got([f("특수관계 매입 금액", "12", "당기 중 매입은 12억 원이며", "억원", "", "아")], sp)[0]["related_party_purchase"] == 1_200_000_000
    assert got([f("특수관계 매입 금액", "51", "12억 원이며 지분율 51%임", "십억원", "(단위: 십억원)", "아")], sp)[0].get("related_party_purchase") is None
    r = T.review(t, [sp, c2], facts={"사실": [f("특수관계 매출 금액", "1,200", "지배기업 | 1,200 | 300", "십억원", "(단위: 십억원)", "아"), f("특수관계 매출 금액", "300", "지배기업 | 1,200 | 300", "십억원", "(단위: 십억원)", "아"),
                                           f("특수관계 매출 금액", "50", "기타 | 50 | 20", "십억원", "(단위: 십억원)", "아")]})
    x = next(z for z in r["후보별 권고"] if z["후보"] == "아")["선별에 넘길 특수관계 값"]
    assert "related_party_revenue" not in x and "합계를 내지 않음" in x["data_gaps"]["related_party_revenue"] and "특수관계 매출 금액" in r["특수관계 사실 요청"]["후보별"]["아"]["뽑을 항목"]
    amt_s = {"name": "자", "description": "가상상사 주식회사는 산업용 기계를 판매한다.", "related_note": {"text": "특수관계자 거래\n당기 중 지배기업에 대한 매출은 654백만원입니다\n당기 중 지배기업으로부터의 매입은 12억 원입니다\n2024년 12월 31일 현재 특수관계자와의 매출ㆍ매입거래 내역은 없습니다", "need": ["매출", "매입"]}}
    assert got([f("특수관계 매출 금액", "거래 없음 명시", "당기 중 지배기업에 대한 매출은 654백만원입니다", "", "", "자")], amt_s)[0] == {}        # 금액이 적힌 문장은 '거래 없음' 근거가 못 됨
    assert got([f("특수관계 매입 금액", "거래 없음 명시", "당기 중 지배기업으로부터의 매입은 12억 원입니다", "", "", "자")], amt_s)[0] == {}
    assert got([f("특수관계 매입 금액", "거래 없음 명시", "2024년 12월 31일 현재 특수관계자와의 매출ㆍ매입거래 내역은 없습니다", "", "", "자")], amt_s)[0] == {}        # 날짜 숫자가 섞인 문장도 받지 않음
    assert got([f("특수관계 매입 금액", "거래 없음 명시", "현재 특수관계자와의 매출ㆍ매입거래 내역은 없습니다", "", "", "자")], amt_s)[0] == {}   # 숫자 없는 부분만 인용해도 그 줄에 숫자가 있으면 받지 않음
    dot = {"name": "차", "description": "가상상사 주식회사는 산업용 기계를 판매한다.", "related_note": {"text": "특수관계자 거래\n당기 중 지배기업에 대한 매출액은 1,250,000.\n전기 매출액은 1250000. 매입은 없습니다\n2024.12.31 현재 특수관계자와의 매출거래 내역은 없습니다\n2024-12-31 현재 특수관계자와의 매입거래 내역은 없습니다", "need": ["매출", "매입"]}}
    for q in ("당기 중 지배기업에 대한 매출액은 1,250,000.", "당기 중 지배기업에 대한 매출액은 1,250,000", "전기 매출액은 1250000. 매입은 없습니다"):
        assert got([f("특수관계 매출 금액", "거래 없음 명시", q, "", "", "차")], dot)[0] == {}                       # 숫자가 섞인 문장
    assert got([f("특수관계 매출 금액", "거래 없음 명시", "2024.12.31 현재 특수관계자와의 매출거래 내역은 없습니다", "", "", "차")], dot)[0] == {}
    assert got([f("특수관계 매입 금액", "거래 없음 명시", "2024-12-31 현재 특수관계자와의 매입거래 내역은 없습니다", "", "", "차")], dot)[0] == {}
    yr = {"name": "카", "description": "가상상사 주식회사는 산업용 기계를 판매한다.", "related_note": {"text": "특수관계자 거래 (단위: 백만원)\n당기 매출액은 2000입니다\n전기 매출액은 2024.5입니다\n당기 매입액은 12.5입니다\n전기 매입액은 1.25입니다\n기타 매출액은 654입니다\n기타 매출액은 1950.\n제 25 기 2025년 중 특수관계자와의 매출거래 내역은 없습니다\n2024/12/31 현재 특수관계자와의 매입거래 내역은 없습니다", "need": ["매출", "매입"]}}
    for q in ("당기 매출액은 2000입니다", "전기 매출액은 2024.5입니다", "당기 매입액은 12.5입니다", "전기 매입액은 1.25입니다", "기타 매출액은 654입니다", "기타 매출액은 1950."):
        assert got([f("특수관계 매출 금액", "거래 없음 명시", q, "", "", "카")], yr)[0] == {}, q                 # 숫자가 섞인 문장
    assert got([f("특수관계 매출 금액", "거래 없음 명시", "제 25 기 2025년 중 특수관계자와의 매출거래 내역은 없습니다", "", "", "카")], yr)[0] == {}
    assert got([f("특수관계 매입 금액", "거래 없음 명시", "2024/12/31 현재 특수관계자와의 매입거래 내역은 없습니다", "", "", "카")], yr)[0] == {}
    par = {"name": "타", "description": "가상상사 주식회사는 산업용 기계를 판매한다.", "related_note": {"text": "특수관계자 거래 (단위: 백만원)\n지배기업에 대한 매출(12억원) 외 특수관계자와의 거래 내역은 없습니다\n관계기업 매출 ( 50 억원 ) 외 거래 내역은 없습니다\n2024/12억원 외 특수관계자 거래 내역은 없습니다\n종속기업 매출액(12) 외 거래 내역은 없습니다\n(3) 당기 중 특수관계자와의 매입거래 내역은 없습니다", "need": ["매출", "매입"]}}
    for q in ("지배기업에 대한 매출(12억원) 외 특수관계자와의 거래 내역은 없습니다", "관계기업 매출 ( 50 억원 ) 외 거래 내역은 없습니다", "2024/12억원 외 특수관계자 거래 내역은 없습니다", "종속기업 매출액(12) 외 거래 내역은 없습니다"):
        assert got([f("특수관계 매출 금액", "거래 없음 명시", q, "", "", "타")], par)[0] == {}, q
    assert got([f("특수관계 매입 금액", "거래 없음 명시", "(3) 당기 중 특수관계자와의 매입거래 내역은 없습니다", "", "", "타")], par)[0]["related_party_purchase"] == 0   # 줄 앞 항목 번호는 금액이 아님(2026-12-26)
    assert got([f("특수관계 매입 금액", "거래 없음 명시", "당기 중 특수관계자와의 매입거래 내역은 없습니다", "", "", "타")], par)[0]["related_party_purchase"] == 0
    assert got([f("특수관계 매출 금액", "거래 없음 명시", "외 특수관계자와의 거래 내역은 없습니다", "", "", "타")], par)[0] == {}             # 금액 뒤에서 인용을 시작해도 줄 전체를 봄
    won = {**par, "name": "하", "related_note": {"text": "지배기업 매출 일억 외 특수관계자와의 거래 내역은 없습니다\n당기 중 특수관계자와의 매입거래 내역은 없습니다", "need": ["매출", "매입"]}}
    assert got([f("특수관계 매출 금액", "거래 없음 명시", "외 특수관계자와의 거래 내역은 없습니다", "", "", "하")], won)[0] == {}             # '원' 없는 한글 금액
    assert got([f("특수관계 매입 금액", "거래 없음 명시", "당기 중 특수관계자와의 매입거래 내역은 없습니다", "", "", "하")], won)[0]["related_party_purchase"] == 0
    han = {**par, "name": "파", "related_note": {"text": "지배기업 매출 일억원 외 특수관계자와의 거래 내역은 없습니다", "need": ["매출"]}}
    assert got([f("특수관계 매출 금액", "거래 없음 명시", "지배기업 매출 일억원 외 특수관계자와의 거래 내역은 없습니다", "", "", "파")], han)[0] == {}   # 한글로 적은 금액 단위
    # 원문이 거래 없음을 문장으로 명시 — 0으로 계산하고 근거를 남김. 표에 줄이 없을 뿐인 '항목 없음'과 구분
    none = {"name": "바", "description": "가상상사 주식회사는 산업용 기계를 판매한다.", "related_note": {"text": "특수관계자와의 거래\n당기와 전기 중 특수관계자와의 주요 매출ㆍ매입거래 내역은 없습니다.\n(단위: 원)\n특수관계자 | 계정과목 | 금액\n가상물류 | 외주비 | 154,484,750\n가상물류 | 지급수수료 | 82,940,000", "need": ["매출", "매입"]}}
    q0 = "특수관계자와의 주요 매출ㆍ매입거래 내역은 없습니다"
    x, _ = got([f("특수관계 매출 금액", "거래 없음 명시", q0, "", "", "바"), f("특수관계 매입 금액", "거래 없음 명시", q0, "", "", "바")], none)
    assert x["related_party_revenue"] == 0 and x["related_party_purchase"] == 0 and "data_gaps" not in x and all("거래 없음을 명시" in e["상태"] and e["근거"][0]["인용문"] == q0 for e in x["근거"])
    assert got([f("특수관계 매출 금액", "거래 없음 명시", "원문에 없는 문장입니다 거래 없음", "", "", "바")], none)[0] == {}
    x, d = got([f("특수관계 매입 금액", "거래 없음 명시", q0, "", "", "바"), f("특수관계 매입 금액", "항목 없음", "특수관계자 | 계정과목 | 금액", "", "", "바")], none)
    assert x == {} and len(d) == 2
    # 매출·매입 줄이 아닌 손익 거래(2026-12-26) — 방향(수익·비용·모름)별로 더해 선별의 그 밖의 열로(합산 S9c에 들어감)
    oth = lambda nm, v, q, dr="비용": {**f("특수관계 그 밖의 거래", v, q, "원", "(단위: 원)", "바"), "이름": nm, "방향": dr}
    ok2 = [oth("외주비", "154,484,750", "가상물류 | 외주비 | 154,484,750"), oth("지급수수료", "82,940,000", "가상물류 | 지급수수료 | 82,940,000")]
    x, d = got([f("특수관계 매입 금액", "항목 없음", "특수관계자 | 계정과목 | 금액", "", "", "바"), *ok2], none)
    assert x["related_party_purchase"] == 0 and "related_party_purchase" in x["related_zero_basis"] and d == []
    assert x["related_party_other_expense"] == 154_484_750 + 82_940_000 and "related_party_other" not in x and "related_party_other_income" not in x
    assert next(e for e in x["근거"] if e["항목"] == "특수관계 그 밖의 거래")["방향별 금액(원)"] == {"비용": 237_424_750}
    x, d = got([*ok2, oth("없는 이름", "82,940,000", "가상물류 | 지급수수료 | 82,940,000")], none)        # 하나라도 버려지면 남은 것만 더해 합계처럼 내지 않음
    assert "related_party_other_expense" not in x and "합계를 내지 않음" in x["data_gaps"]["related_party_other"] and len(d) == 1
    x, d = got([oth("외주비", "154,484,750", "가상물류 | 외주비 | 154,484,750", "모름"), oth("지급수수료", "82,940,000", "가상물류 | 지급수수료 | 82,940,000", "수익")], none)
    assert x["related_party_other"] == 154_484_750 and x["related_party_other_income"] == 82_940_000
    assert got([oth("외주비", "154,484,750", "가상물류 | 외주비 | 154,484,750", "지출")], none)[0] == {}          # 방향은 수익|비용|모름
    bs = {**none, "name": "가나", "related_note": {"text": "(단위: 원)\n특수관계자 | 자금대여 | 유형자산 취득 | 이자수익 | 배당금지급 | 매출\n가상물류 | 500,000 | 300,000 | 7,000 | 9,000 | 11,000", "need": ["그 밖의 수익·비용"]}}
    qb = "가상물류 | 500,000 | 300,000 | 7,000 | 9,000 | 11,000"
    ob = lambda nm, v, dr="모름": {"후보": "가나", "항목": "특수관계 그 밖의 거래", "이름": nm, "값": v, "단위": "원", "인용문": qb, "단위 인용문": "(단위: 원)", "방향": dr}
    x, d = got([ob("자금대여", "500,000"), ob("유형자산 취득", "300,000"), ob("이자수익", "7,000", "수익"), ob("배당금지급", "9,000"), ob("매출", "11,000")], bs)
    assert x["related_party_other_income"] == 7_000 and "related_party_other" not in x and "data_gaps" not in x     # 표의 제목 줄에 있는 이름도 받음
    assert [z["버린 까닭"].split("(")[0].split("'")[0] for z in d] == ["잔액·자금·자산 거래"] * 3 + ["매출·매입은 "]   # 잔액·자금 거래는 버려도 합계는 냄
    bs2 = {**none, "name": "가나", "related_note": {"text": "(단위: 원)\n특수관계자 | 매출채권 | 매입채무 | 미지급비용 | 미수수익 | 선급비용 | 상품매출 | 용역매출 | 원재료매입 | 대여금이자수익 | 지급보증수수료 | 배당금수익\n가상물류 | 1,100 | 1,200 | 1,300 | 1,400 | 1,500 | 1,600 | 1,700 | 1,800 | 1,900 | 2,000 | 2,100", "need": ["그 밖의 수익·비용"]}}
    qb2 = "가상물류 | 1,100 | 1,200 | 1,300 | 1,400 | 1,500 | 1,600 | 1,700 | 1,800 | 1,900 | 2,000 | 2,100"
    ob2 = lambda nm, v, dr="모름": {**ob(nm, v, dr), "인용문": qb2}
    x, d = got([ob2("매출채권", "1,100"), ob2("매입채무", "1,200"), ob2("미지급비용", "1,300", "비용"), ob2("미수수익", "1,400", "수익"), ob2("선급비용", "1,500", "비용"),
                ob2("상품매출", "1,600", "수익"), ob2("용역매출", "1,700", "수익"), ob2("원재료매입", "1,800", "비용"),
                ob2("대여금이자수익", "1,900", "수익"), ob2("지급보증수수료", "2,000", "비용"), ob2("배당금수익", "2,100", "수익")], bs2)
    assert [z["버린 까닭"].split("(")[0].split("'")[0] for z in d] == ["잔액·자금·자산 거래"] * 5 + ["매출·매입은 "] * 3   # 손익 낱말이 붙은 잔액·접두어 붙은 매출·매입도 받지 않음
    assert x["related_party_other_income"] == 1_900 + 2_100 and x["related_party_other_expense"] == 2_000 and "data_gaps" not in x   # 이자수익·지급보증수수료·배당금수익은 손익이라 받음
    # 검토 반영(2026-12-26 2차): 괄호·띄어쓰기가 붙은 매출·매입 이름도 막고, 잔액 낱말이 든 손익(채권이자수익 등)은 받음. 기부금·이자는 '사람이 볼 선택'
    bs3 = {**none, "name": "가나", "related_note": {"text": "(단위: 원)\n특수관계자 | 상품매출(국내) | 매출액 합계 | 원재료 매입(국내) | 채권이자수익 | 매출채권처분손실 | 임차보증금 이자 | 기부금 | 외주비\n가상물류 | 3,100 | 3,200 | 3,300 | 3,400 | 3,500 | 3,600 | 3,700 | 3,800", "need": ["그 밖의 수익·비용"]}}
    qb3 = "가상물류 | 3,100 | 3,200 | 3,300 | 3,400 | 3,500 | 3,600 | 3,700 | 3,800"
    ob3 = lambda nm, v, dr="모름": {**ob(nm, v, dr), "인용문": qb3}
    x, d = got([ob3("상품매출(국내)", "3,100", "수익"), ob3("매출액 합계", "3,200", "수익"), ob3("원재료 매입(국내)", "3,300", "비용"),
                ob3("채권이자수익", "3,400", "수익"), ob3("매출채권처분손실", "3,500", "비용"), ob3("임차보증금 이자", "3,600", "비용"), ob3("기부금", "3,700", "비용"), ob3("외주비", "3,800", "비용")], bs3)
    assert [z["버린 까닭"].split("'")[0] for z in d] == ["매출·매입은 "] * 3 and "data_gaps" not in x
    assert x["related_party_other_income"] == 3_400 and x["related_party_other_expense"] == 3_500 + 3_600 + 3_700 + 3_800
    picks = next(e for e in x["근거"] if e["항목"] == "특수관계 그 밖의 거래")["사람이 볼 선택"]
    pick = next(g for g in picks if g["종류"] == "기부금·이자")
    assert sorted(z["이름"] for z in pick["거래"]) == ["기부금", "임차보증금 이자", "채권이자수익"] and pick["금액(원)"] == 3_400 + 3_600 + 3_700 and "다시 불러" in pick["안내"]
    x, _ = got([ob3("외주비", "3,800", "비용")], bs3)
    assert "사람이 볼 선택" not in next(e for e in x["근거"] if e["항목"] == "특수관계 그 밖의 거래")
    # 검토 반영(2차-2): 미지급·미수·선급·선수 + 손익 낱말은 그 손익의 잔액, 소계·총계·구분자가 붙은 매출·매입도 중복
    for nm in ("미지급 임차료", "미지급이자", "미수이자", "선급보험료", "선수 임대료", "미지급 외주비", "매입채무 상각", "외상매출금", "받을어음"):
        assert T._rel_is_balance(nm), nm
    for nm in ("매출총계", "매출 소계", "매입 소계", "매출[국내]", "매출-국내", "매출/수출", "수출/매출", "매출·매입",
               "매출·국내", "매출ㆍ수출", "매출, 국내", "매출(국내)·수출", "매출 | 국내", "매출액｜국내", "매출 및 용역", "매출 및 매입", "용역매입",
               "상품 판매", "제품 판매액", "재화의 판매", "용역의 제공", "용역 제공", "상품 구입액", "원재료 구입", "자재 구입",
               "상품 구입비", "[매출]", "<매출>", "매출1)", "매입①", "영업수익(매출)", "영업수익",
               "매출(주1)", "매입(주2)", "상품매출(주3)", "매출(주석5)", "매출액(주1)", "매출액 (주1)", "매출 (주1,2)", "원재료 구입대금"):
        assert T._rel_is_sales_purchase(nm), nm
    for nm in ("임차료(미지급)", "이자(미수)", "이자 미수", "수수료 미수", "지급수수료 미지급", "보험료 선급", "임대료 선수",
               "가지급금", "가수금", "예수금", "선납세금", "사채", "리스부채", "재고자산", "유형자산", "무형자산", "사용권자산",
               "계약부채", "계약자산", "미청구공사", "초과청구공사", "금융자산", "충당부채", "퇴직급여충당부채", "순확정급여부채", "유동성장기부채",
               "이연법인세자산", "당기법인세부채", "건설중인자산", "토지", "건물", "기계장치",
               "매출채권 손실충당금", "손실충당금", "이자수익 잔액", "임차료 잔액", "수수료 기말잔액", "기초 잔액"):
        assert T._rel_is_balance(nm), nm
    for nm in ("미수금 연체이자", "채권이자수익", "임차보증금 이자", "지급수수료(본사)", "경영자문료-지배기업", "매출할인", "선수금이자",
               "매출채권손상차손", "매출채권 대손상각비", "대손충당금환입", "사채이자", "리스이자비용", "임대수익(임차)", "용역거래-제티노", "판매비와관리비", "수수료비용등",
               "판매수수료", "판매장려금", "유형자산처분이익", "자산수증이익", "건물임차료", "기타의 비용", "법인세비용",
               "손실충당금 환입", "대손상각비", "판매비", "영업외수익", "기타(*1) 수익"):
        assert not T._rel_is_balance(nm) and not T._rel_is_sales_purchase(nm), nm
    # 2026-12-26 3차: 윗첨자 각주·물건값(○○대금)은 매입, 합계·소계 단독 이름은 더하지 않음(일부 버림), 예금·예치금·금융상품은 잔액
    for nm in ("매출¹", "매입²", "상품대금", "물품대금", "원재료 대금", "자재대금", "제품대금", "부품 대금(주1)", "매출대금", "판매대금", "상품 판매대금"):
        assert T._rel_is_sales_purchase(nm), nm
    for nm in ("합계", "합 계", "소계", "기타 합계", "비용 합계", "수익 소계", "합계(주1)", "총계",
               "합계액", "합계금액", "당기 합계", "전기 합계", "특수관계자 합계", "영업외 합계", "총액", "누계", "Total", "Subtotal",
               "Grand Total", "Totals", "total amount", "TOTAL AMOUNT", "Sub-total", "합계:", "합계 -", "전체 합계", "전체",
               "합산", "합산액", "총합", "합계 1", "소계 1", "합계 및 소계", "Total 합계"):
        assert T._rel_is_total(nm), nm
    # 합계말 앞뒤에 거래 말이 붙으면 진짜 거래 — 버리지 않음
    for nm in ("합병수수료", "합병 관련 수수료", "총액 기준 수수료", "합계 수수료", "누계 수수료", "수수료합산", "이자 계", "계약금 이자",
               "설계용역비", "회계감사보수", "통합관리비", "집계용역", "전체 용역비", "총무비", "전기료", "총판수수료", "Total fee", "Sum assured 보험료",
               "grand 호텔 숙박비", "전체관리비"):
        assert not T._rel_is_total(nm), nm
    for nm in ("정기예금", "보통예금", "예치금", "단기금융상품", "장기금융상품", "지분증권", "출자금"):
        assert T._rel_is_balance(nm), nm
    for nm in ("예금이자", "예치금 이자수익", "공사대금이자", "용역수익", "수출", "임대수익", "지급수수료(주1)", "기타수익", "기타비용", "판매대행수수료"):
        assert not T._rel_is_balance(nm) and not T._rel_is_sales_purchase(nm) and not T._rel_is_total(nm), nm
    bs4 = {**none, "name": "가나", "related_note": {"text": "(단위: 원)\n특수관계자 | 용역수익 | 수출 | 임대수익 | 이자수익 | 합계\n가상물류 | 4,100 | 4,200 | 4,300 | 4,400 | 17,000", "need": ["그 밖의 수익·비용"]}}
    qb4 = "가상물류 | 4,100 | 4,200 | 4,300 | 4,400 | 17,000"
    ob4 = lambda nm, v, dr="모름": {**ob(nm, v, dr), "인용문": qb4}
    x, d = got([ob4("용역수익", "4,100", "수익"), ob4("수출", "4,200", "수익"), ob4("임대수익", "4,300", "수익"), ob4("이자수익", "4,400", "수익")], bs4)
    assert x["related_party_other_income"] == 4_100 + 4_200 + 4_300 + 4_400 and d == []
    picks = {g["종류"]: g for g in next(e for e in x["근거"] if e["항목"] == "특수관계 그 밖의 거래")["사람이 볼 선택"]}
    assert sorted(z["이름"] for z in picks["매출과 겹칠 수 있는 수익"]["거래"]) == ["수출", "용역수익", "임대수익"] and picks["매출과 겹칠 수 있는 수익"]["금액(원)"] == 12_600
    assert "두 번 더해짐" in picks["매출과 겹칠 수 있는 수익"]["안내"] and picks["기부금·이자"]["금액(원)"] == 4_400
    for nm in ("용역수입", "로열티수입", "임대료수익", "판매수수료수익", "용역수입금", "수입 용역", "용역 수입", "수입금액"):
        assert T._REL_AMBIG.search(T._norm(T._rel_core(nm))), nm
    pv = T._related_out({"name": "가나", "related_amounts": {"매출액": 100_000}}, T._related_facts({"사실": [ob4("용역수익", "4,100", "수익"), ob4("이자수익", "4,400", "수익")]}, {"가나": bs4})[0]["가나"])
    assert pv["특수관계 거래 비중(미리 보기)"]["사람이 볼 선택(원)"] == {"기부금·이자": 4_400, "매출과 겹칠 수 있는 수익": 4_100}
    x, d = got([ob4("용역수익", "4,100", "수익"), ob4("합계", "17,000", "수익")], bs4)      # 합계 줄은 버리고 그 갈래는 합계를 내지 않음
    assert "related_party_other_income" not in x and "합계를 내지 않음" in x["data_gaps"]["related_party_other"] and "합계·소계" in d[0]["버린 까닭"]
    x, _ = got([f("특수관계 그 밖의 거래", "항목 없음", "특수관계자 | 계정과목 | 금액", "", "", "바")], none)
    assert x["related_party_other_income"] == 0 and x["related_party_other_expense"] == 0 and "related_party_other" in x["related_zero_basis"]   # 표에 없음 → 0으로 봄
    acc = {**none, "name": "사", "related_note": {**none["related_note"], "text": none["related_note"]["text"] + "\n(단위: 천원)\n주주,종업원 | 단기대여금 | 1,229,715\n주주,종업원 | 미수수익 | 63,423"}}
    x, _ = got([f("특수관계 그 밖의 거래", "항목 없음", "특수관계자 | 계정과목 | 금액", "", "", "사")], acc)   # 경과 이자 잔액이 있으면 그 손익이 있음 — 0으로 보지 않음
    assert "related_party_other_income" not in x and "경과 이자" in x["data_gaps"]["related_party_other"] and "related_zero_basis" not in x
    acc0 = {**acc, "name": "아아", "related_note": {**acc["related_note"], "text": none["related_note"]["text"] + "\n주주,종업원 | 미수수익 | -"}}
    x, _ = got([f("특수관계 그 밖의 거래", "항목 없음", "특수관계자 | 계정과목 | 금액", "", "", "아아")], acc0)   # 잔액이 '-'면 0으로 봄
    assert x["related_party_other_income"] == 0
    # 열 이름이 '임대수익(임차)' — 괄호 금액은 괄호 안 말(임차=비용) 쪽(2026-12-26)
    pr = {**none, "name": "자자", "related_note": {"text": "(단위:천원)\n특수관계자 | 매출거래 | 매입거래 | 임대수익(임차) | 임대(차)보증금\n가상상사 | 602,055 | 328 | 1,800 | 5,000\n주주임원 | - | - | (10,800) | (30,000)", "need": ["그 밖의 수익·비용"]}}
    po = lambda v, q, dr: {**f("특수관계 그 밖의 거래", v, q, "천원", "(단위:천원)", "자자"), "이름": "임대수익(임차)", "방향": dr}
    x, d = got([po("1,800", "가상상사 | 602,055 | 328 | 1,800 | 5,000", "수익"), po("10,800", "주주임원 | - | - | (10,800) | (30,000)", "비용")], pr)
    assert x["related_party_other_income"] == 1_800_000 and x["related_party_other_expense"] == 10_800_000 and d == []
    x, d = got([po("10,800", "주주임원 | - | - | (10,800) | (30,000)", "수익")], pr)     # 괄호 금액인데 방향이 바깥 말 쪽 — 받지 않음
    assert "related_party_other_income" not in x and "괄호 금액" in d[0]["버린 까닭"]
    assert T._rel_paren_dir("임대수익(임차)") == "비용" and T._rel_paren_dir("이자비용(수익)") == "수익" and T._rel_paren_dir("지급수수료(본사)") is None and T._rel_paren_dir("기타판관비") is None
    x, d = got([{**po("30,000", "주주임원 | - | - | (10,800) | (30,000)", "비용")}], pr)          # 같은 줄 다른 칸(보증금)의 괄호 금액을 열 이름만 붙여 넣으면 받지 않음
    assert "related_party_other_expense" not in x and "칸" in d[0]["버린 까닭"]
    x, d = got([{**f("특수관계 그 밖의 거래", "10,800", "주주임원 | - | - | (10,800) | (30,000)", "천원", "(단위:천원)", "자자"), "이름": "주주임원", "방향": "비용"}], pr)
    assert d and "음수" in d[0]["버린 까닭"]                                      # 열 이름 괄호가 아니면 괄호 금액은 그대로 사람 확인
    x, _ = got([f("특수관계 그 밖의 거래", "거래 없음 명시", q0, "", "", "바")], none)
    assert x["related_party_other_income"] == 0 and x["related_party_other_expense"] == 0
    p = {"company_name": "다", "business_desc": {"value": "가상정공 주식회사는 산업용 기계를 판매한다.", "status": "확보", "evidence": {}, "note": ""},
         "related_note": {"value": {"text": note, "truncated": True, "chars": 20000, "need": ["매입"]}, "status": "확보", "evidence": {}, "note": ""}}
    a = T.review(t, [p], judgments={"판정": []})["특수관계 사실 요청"]["후보별"]["다"]
    assert a["뽑을 항목"] == ["특수관계 매입 금액", "특수관계 그 밖의 거래"] and a["잘림"] is True and "20000" in a["안내"]


def test_trade_stage_unconfirmed_marked_1226():
    """2026-12-26 결정: 공시로 거래단계를 확인하지 못한 후보는 빼지 않고 넣되 '회사에 확인할 것'으로 표시. 거래단계 '다름'은 지금처럼 막음."""
    near = lambda: {"판정": "가까움", "판정 주체": "도구(숫자)"}
    r2 = lambda **f: {"판정": "불명", "판정 주체": "도구(사실 규칙)", "이유": "후보 쪽 거래단계 사실(facts)이 없음",
                      "사실": {"후보 제조": "안 함", "분석대상 제조": "안 함", "분석대상 거래단계": ["도매"], "거래단계 관련 문장": [], **f}}
    rows = {"R1": near(), "R2": r2(), "R3": near(), "R4": near()}
    rec, why = T._recommend(rows)
    assert rec == "포함" and T.R2_UNCONFIRMED in why
    assert not any(b["사유"] == "거래단계" for b in T._blockers(rows, {"결과": "통과"}, {"name": "가", "description": "가상상사는 산업용 기계를 판매한다."}))
    mk = T._r2_marks(rows)
    assert mk[0]["사유"] == "거래단계" and mk[0]["상태"].startswith(T.BLOCK_NONE) and "reject" in mk[0]["처리"]
    assert T._recommend({**rows, "R2": r2(**{"분석대상 거래단계": []})})[0] == "사람 확인"        # 분석대상 쪽 입력이 없으면 그대로 막음
    assert T._recommend({**rows, "R2": r2(**{"후보 제조": "불명"})})[0] == "사람 확인"            # 제조 여부를 모르면 그대로 막음
    assert T._recommend({**rows, "R2": {**r2(), "판정": "다름"}})[0] == "사람 확인"               # 다름은 막음
    assert T._recommend({**rows, "R1": {"판정": "다름"}, "R2": {**r2(), "판정": "다름"}})[0] == "제외 후보"
    rec, why = T._recommend({**rows, "R1": {"판정": "불명", "판정 주체": "도구(사실 규칙)"}})        # 품목을 모르면 품목 사유로 사람 확인(거래단계는 표시)
    assert rec == "사람 확인" and "품목(R1)" in why and "모두 불명" not in why and T.R2_UNCONFIRMED in why
    rec, _ = T._recommend({**rows, "R3": {"판정": "불명"}, "R4": {"판정": "불명"}})                # 공시로 못 본 거래단계는 막는 불명으로 세지 않음
    assert rec == "포함"


def test_product_sentence_dot_inside_word_1226():
    """'수출입.도소매'처럼 낱말 사이에 붙은 점은 문장 끝이 아님 — 품목 문장을 찾음(2026-12-26)."""
    c = {"description": '주식회사 가상(이하 "회사"라 함)은 커피머신, 로스터 및 커피재료 등의 수출입.도소매 및 제조 판매를 주 사업목적으로 2014년 9월 18일자로 설립되었습니다.당사의 자본금은 30백만원입니다.'}
    assert T._cand_product_phrases(c) == [("사업 목적 문장", "커피머신, 로스터 및 커피재료 등의")]
    assert T._P_SENT.split("가는 나다.다음 문장") == ["가는 나다", "다음 문장"] and T._P_SENT.split("1,000.5원") == ["1,000.5원"]


def test_review_fixes_1226e():
    """검토 반영 — 도구 금액과 '항목 없음' 충돌, 거래단계 사실 갈림, 분석대상 제조 불명, 품목 불명(판정 주체 무관), '함.' 문장 끝."""
    c = {"name": "가", "description": "가상상사 주식회사는 산업용 기계를 판매한다.", "related_amounts": {"매출액": 1_000_000, "특수관계 매입": 300_000},
         "related_note": {"text": "특수관계자와의 거래\n구분 | 회사명 | 매출\n지배기업 | 가상홀딩스 | 1,200", "truncated": False, "need": ["매출", "매입"]}}
    rf = T._related_facts({"사실": [{"후보": "가", "항목": "특수관계 매입 금액", "값": "항목 없음", "인용문": "구분 | 회사명 | 매출"}]}, {"가": c})[0]["가"]
    x = T._related_out(c, rf)
    assert "related_party_purchase" not in x and "어느 쪽도 쓰지 않음" in x["data_gaps"]["related_party_purchase"] and T._rel_total(c, rf)["금액(원)"].get("매입") is None
    near = lambda: {"판정": "가까움"}
    r2 = {"판정": "불명", "판정 주체": "도구(사실 규칙)", "사실": {"후보 제조": "안 함", "분석대상 제조": "안 함", "분석대상 거래단계": ["도매"]}}
    rows = {"R1": near(), "R2": r2, "R3": near(), "R4": near()}
    assert T._recommend(rows)[0] == "포함"
    assert T._recommend({**rows, "R2": {**r2, "거래단계 사실 갈림": True}})[0] == "사람 확인"                          # 갈린 사실은 '공시로 못 봄'이 아님
    assert T._recommend({**rows, "R2": {**r2, "사실": {**r2["사실"], "분석대상 제조": "불명"}}})[0] == "사람 확인"     # 분석대상 제조를 모르면 막음
    rec, why = T._recommend({**rows, "R1": {"판정": "불명", "판정 주체": "AI"}})
    assert rec == "사람 확인" and "품목(R1)" in why                                                                   # 품목 불명은 판정 주체와 무관하게 막음
    assert T._P_SENT.split("기계를 판매함.당사는 수입한다") == ["기계를 판매함", "당사는 수입한다"]
