"""residency_check 도구의 조립 — 조세조약 거주자 조문 조회와 결과 틀. 판정 규칙은 judgment에 있다."""


from ..lawcore.calls import CallBudgetExceeded


def treaty_lookup(country, treaty):
    """상대국이 있으면 조세조약 거주자 조문을 찾아 stage3에 넘길 정보를 만든다. treaty는 ntis.treaty."""
    treaty_info: dict | None = None
    if country:
        # tax_treaty 도구로 실제 조회 시도 (오프라인에서는 mock/실패해도 정상 진행)
        try:
            t = treaty(country, "", "거주자")
            if t and "조문" in t:
                arts = [a for a in t["조문"] if "거주자" in (a.get("제목") or "").lower()
                        or "address" in (a.get("제목") or "").lower()
                        or "resident" in (a.get("제목") or "").lower()
                        or "과세상의 주소" in (a.get("제목") or "")]
                if arts:
                    txt = arts[0].get("본문", "")
                    treaty_info = {
                        "country": country,
                        "발효일": t.get("발효일", ""),
                        "article": arts[0].get("조", ""),
                        "article_title": arts[0].get("제목", ""),
                        "article_text": txt[:500],
                        "link": t.get("링크", ""),
                        "source": "tax_treaty (실제 NTIS 조회)",
                    }
                else:
                    treaty_info = {
                        "country": country,
                        "발효일": t.get("발효일", ""),
                        "article": "(거주자 조문 특정 못 함)",
                        "article_text": "(조세조약 거주자 조문을 tax_treaty로 확인 필요)",
                        "link": t.get("링크", ""),
                        "source": "tax_treaty (실제 NTIS 조회 — 거주자 조문 특정 안 됨)",
                    }
        except CallBudgetExceeded:
            raise
        except Exception:
            # tax_treaty 조회 실패: treaty_info 없음 → stage3에서 미체결국/확인 필요로 처리
            pass

    return treaty_info


def check_output(result, _lang, english):
    """run_check 결과를 도구 응답 틀로 옮긴다. _lang이 'en'이면 판정 낱말만 영어로 바꾼다(english는 i18n.english)."""
    # ── 출력 구성 ──────────────────────────────────────────────────────────
    def L(text): return english({"_": text})["_"] if _lang == "en" else text
    def s1label(): return {"거주자": "resident", "비거주자": "non-resident", "판단 보류": "pending"}[result.stage1.overall] if _lang == "en" else result.stage1.overall
    def s2label(): return {"이중거주자": "dual resident", "이중거주자 아님": "not dual resident", "확인 필요": "needs confirmation"}[result.stage2.dual] if _lang == "en" else result.stage2.dual
    def s3label():
        if _lang != "en":
            return result.stage3.outcome
        o = result.stage3.outcome
        # tie-break 결과는 "상대국(미국) 거주자"처럼 나라 이름이 붙어 나온다.
        if o.startswith("상대국(") and o.endswith(") 거주자"):
            return f"foreign resident ({o[len('상대국('):-len(') 거주자')]})"
        return {"한국 거주자": "Korea resident", "상대국 거주자": "foreign resident",
                "양국 과세(미체결국)": "taxed in both countries (no treaty)", "판정 보류": "pending"}.get(o, o)
    def finallabel(): return {"거주자": "resident", "비거주자": "non-resident", "이중거주자(조세조약 적용 필요)": "dual resident (treaty tie-break needed)", "판정 보류": "pending", "양국 과세(미체결국)": "taxed in both countries (no treaty)"}[result.final_outcome] if _lang == "en" else result.final_outcome

    return {
        "입력": result.input_digest,
        "법리": result.legal_principle,
        "1단계(소득세법)": {
            "주소 판정": result.stage1.addr_judgment,
            "주소 근거 조문": result.stage1.addr_article,
            "주소 판단 근거": result.stage1.addr_reason,
            "거소 판정": result.stage1.residence_judgment,
            "국내 체류일수": result.stage1.residence_days,
            "거소 근거 조문": result.stage1.residence_article,
            "거소 판단 근거": result.stage1.residence_reason,
            "파견 특례(§3) 적용": "적용" if result.stage1.dispatch_special else "미적용",
            "파견 특례 근거": result.stage1.dispatch_reason,
            "1단계 종합": s1label(),
            "1단계 종합 근거": result.stage1.overall_reason,
        },
        "2단계(이중거주자)": {
            "이중거주자 여부": s2label(),
            "판단 근거": result.stage2.reason,
            "증명책임": result.stage2.burden_of_proof,
        },
        "3단계(조세조약 tie-break)": {
            "조세조약 체결 여부": "체결(조회 성공)" if (result.treaty_info and result.treaty_info.get("source") == "tax_treaty (실제 NTIS 조회)") else ("체결 전제(오프라인 mock)" if result.treaty_info else "미체결/확인 필요"),
            "tie-break 적용": "적용(이중거주자)" if result.stage3.tie_break_applied else "미적용",
            "결정 단계": result.stage3.decisive_stage or "(해당 없음)",
            "최종 거주지국": s3label(),
            "3단계 근거": result.stage3.reason,
            "조세조약 조문·원문": result.stage3.article_note or "(조약 정보 없음)",
        },
        "최종 판정": finallabel(),
        "최종 판정 근거": result.final_reason,
        "유사 판례 top3": [
            {
                "법원": p.court, "사건번호": p.case_no, "선고일": p.date,
                "사건명": p.case_name, "결론": p.conclusion,
                "판결요지": p.holding,
                "사실관계": p.facts,
                "비고": p.misc,
            }
            for p in result.similar_cases
        ],
        "판단이 갈리는 지점·추가 확인 사항": result.conflicting_points,
        "주의": "본 판정은 rules.md 기반 데모용 규칙이며, 실제 조세 판단에는 현행 법령·확정 판례 확인과 조세 전문가 검토가 필요하다.",
    }
