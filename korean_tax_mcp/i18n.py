"""영문 결과(lang="en") — 결과 키·상태값을 영어로. 짧은 본문(제목·요지) 번역은 기본적으로 사용자 AI(호스트)가 하고,
Solar 설정(UPSTAGE_API_KEY 또는 온프렘)이 있을 때만 Solar 기계 번역.

원문이 한국어뿐인 해석·판례·통칙 본문은 번역하지 않고 원문을 둔다(길고, 인용은 원문 기준이어야 하므로).
"""
import json
import re

KEYS = {
    # tax_audit_procedure_check
    "확인 기준일": "verified_through",
    "연혁 재확인": "edition_history_recheck", "앞날 기준일": "future_as_of", "확인한 날": "checked_on",
    "확인 시작일": "recheck_from", "확인 끝일": "recheck_through", "시행 예정 개정": "scheduled_amendments", "반영한 개정": "reviewed_amendments", "개정 조문": "amended_articles",
    "판단": "assessment", "원문 대조일": "text_checked_on", "공포번호": "promulgation_no",
    "기준일 시행 원문 확인": "in_force_text_verified", "기준일 시행 중": "in_force_as_of",
    "추가 필요 사실": "additional_facts_needed", "통지 간격(일)": "actual_notice_days",
    "법정 통지 간격(일)": "required_notice_days", "기간(일)": "period_days",
    "기산 사건일": "trigger_date", "통지기한": "notice_deadline",
    # tp_comparability_review(2026-11-17)
    "후보별 권고": "recommendations", "권고": "recommendation", "신호": "signals", "판정": "verdict", "근거 문장": "quoted_evidence", "원문 확인": "quote_check", "AI 원래 판정": "model_verdict", "확신도": "confidence", "판례": "cases", "볼 포인트": "what_to_check", "사람이 볼 것": "for_human_review", "묶음 검사": "group_checks", "승인 안내": "approval", "판정 주체": "judged_by", "조정 가능": "adjustable", "신호 설명": "signal_guide", "기준값": "thresholds", "집계": "counts", "판정할 신호": "signals_to_judge", "숫자 판정(도구)": "numeric_verdicts_tool", "후보 원문": "candidate_texts", "판정 형식": "judgment_format", "무시한 판정": "ignored_judgments", "묻는 것": "question", "검사": "check",
    "결과": "results", "주의": "note", "구분": "type", "문서번호": "doc_no", "제목": "title", "요지": "summary", "세목": "tax",
    "일자": "date", "링크": "url", "등록일": "registered", "관련조문": "cited_statutes", "본문": "text",
    "법령": "law", "조": "article", "기준": "edition", "통칙": "rule", "항목": "item", "쪽": "page", "적용 시행일": "effective_date",
    "위임체계": "delegation_chain", "단계": "level", "기본통칙": "basic_rules", "집행기준": "execution_standards", "해석": "rulings",
    "관계": "relation", "이유": "reason", "사실관계 차이": "fact_differences", "요약": "summary", "기준일": "base_date",
    "기준일 근거": "base_date_basis", "그 해 조문(3단)": "statutes_at_base_date", "현행과 비교": "vs_current",
    "기준일 시행본": "version_at_base_date", "현행 시행본": "current_version", "조문 변경": "article_changed",
    "해석·판례": "rulings_and_decisions", "기준일 조문과": "vs_base_date_text", "인용": "citation", "비슷한 번호": "similar_numbers",
    "조문": "articles", "국가": "country", "발효일": "in_force_since", "영문 제목": "title_en", "책자": "publication",
    "발간일": "published", "분야": "area", "담당": "department", "발췌": "excerpt", "파일": "file", "점수": "score", "색인": "index",
    "회신일": "reply_date", "쟁점": "issue", "답변요지": "answer", "체결국": "treaty_countries",
    "법령명": "law", "제한세율": "withholding_caps", "이름": "name", "시행일": "effective", "공포일": "promulgated", "제개정": "amendment_type",
    "상태": "status", "이 조 변경": "article_change", "연혁": "history", "내용": "content", "세법": "tax_law", "소득": "income", "세율": "rates", "세율(%)": "rate_pct", "근거": "basis",
    "요건·기타": "conditions", "지분요건(%)": "ownership_pct", "기타(%)": "other_pct", "개정 문서 언급": "amending_documents", "검색어": "query", "후보수": "candidates", "id": "id", "error": "error", "번역": "translation", "판단 안내": "host_ai_instructions", "후보": "candidates", "사실관계": "facts", "우리 논리": "our_view",
    "갈린 지점": "deciding_points", "이긴 쪽이 입증한 것": "what_winners_proved", "진 쪽에 부족했던 것": "what_losers_lacked", "안내": "guidance", "부분 결과": "partial_result", "연결 안내": "connection_note", "발췌 위치": "excerpts_at",
    "조세심판원 결정례": "tax_tribunal_decisions", "지방세 안내": "local_tax_note", "전체건수": "total_count",
    "참조결정": "referenced_decisions", "관련법령": "related_statutes", "주문": "holding", "지방세": "local_tax",
    # 모의 2차(2026-11-04) #34·#35 — lang='en'인데 한국어로 남던 키
    # timing_rules
    "규칙": "rules", "시기": "timing", "예외": "exception", "예외 적용": "exception_applies_from", "관련 세목": "related_taxes", "여기서 기산": "counted_from_here", "정의": "definition",
    "확인 시행본": "verified_versions", "세목별 건수": "rules_per_tax", "구분 목록": "available_types", "기준일 주의": "as_of_warning",
    # cfc_requirements_guide
    "적용 배제": "exemptions", "예외적 적용": "re_application", "적용 시점(부칙)": "timing_by_addenda", "기본값으로 계산되는 칸": "calc_defaults_used",
    # corporate_residence_guide · domestic_source_income_guide · substance_attribution_guide
    "효과": "effect", "시나리오": "scenario", "국제거래": "cross_border", "함께 걸리는 규정": "linked_rules", "규정": "rule_name", "수취인": "recipient",
    "추가로 넣을 인자": "more_args", "고리": "links", "부를 도구": "tools_to_call", "확인할 사실": "facts_to_check", "신고·자료 제출 판정": "reporting_verdicts", "신고·자료 제출": "reporting_duties",
    "혜택": "benefit", "절차": "procedure", "적용 규칙": "rules_in_force", "역할별 과세": "charge_by_role", "최저한세율": "minimum_rate",
    "유형": "case", "요소": "elements", "추징": "clawback", "주택 수 판단": "house_count_rules", "감면": "relief", "감면 한도": "relief_cap", "감면 계산": "relief_computation",
    "최소납부": "minimum_payment", "공통 규칙": "general_rules", "다루는 감면": "relief_covered", "중과기준세율": "surcharge_base_rate", "식": "formula",
    "산출세액": "computed_tax", "감면액": "relief_amount", "납부할 취득세": "tax_payable", "요건": "requirements", "순서": "order", "적용 순서": "order_of_application", "기준 연도": "fiscal_year", "차입 법인": "borrower",
    "드러날 가능성": "exposure", "드러날 가능성 안내": "exposure_note", "등급": "grade", "대상": "subject", "의무": "duty", "미이행": "non_compliance", "자료 경로": "information_channel", "적용 시기": "applies_from",
    # law_article · find_article
    "원문(한국어)": "original_korean", "목차": "toc", "개요": "outline", "이 조가 속한 곳": "located_in", "같은 곳 조문": "sibling_articles",
    "연결": "links", "상위": "upper", "하위": "lower", "참고(공식표만)": "reference_official_table_only", "항": "paragraph", "구절": "phrase",
    "확인": "evidence", "다음 단계": "next_step", "계산 다음 단계": "next_calculation", "도구": "tool", "용도": "purpose", "인자": "arguments", "채울 인자": "arguments_to_fill", "적용 기준일": "as_of_date", "기준일 안내": "as_of_note", "다시 조회": "retry_with",
    "설명": "explanation", "고르는 법": "how_to_pick", "신고기한 보정": "filing_deadline_adjusted", "예": "example", "최근 개정": "recent_amendment", "시행 예정 개정 안내": "upcoming_amendment_notice", "요청 항": "requested_paragraph", "요청 위치": "requested_location",
    "요청 호": "requested_item", "반환 범위": "scope", "항 목록": "paragraph_list", "항 번호": "paragraph_no", "첫 문장": "first_sentence",
    "길이": "length", "잘린 항": "truncated_paragraph", "생략된 항": "omitted_paragraphs", "읽기 주의": "reading_notes", "종류": "kind",
    "원문": "original_text", "위치": "location", "일치_위치": "match_locations",
    "읽기 주의 전체 건수": "reading_note_count", "읽기 주의 위치별 건수": "reading_notes_by_location",
    "읽기 주의 다시 조회": "reading_notes_followup",
    "AI 생성 표시": "ai_generated_notice",
    "맥락_위치": "context_locations", "일치 없음": "no_match", "항_호_목록": "paragraph_item_list", "앞30자": "first_30_chars", "그림": "images",
    "법령명 안내": "law_name_note", "법령명 경고": "law_name_warning", "일치 문장": "matching_sentences", "관련 부칙": "related_addenda",
    "부칙": "addenda",
    # tax_treaty · treaty_withholding_rates — 현행 협정 발효일·지방소득세
    "발령일": "promulgated_date", "소관": "jurisdiction",
    "서명일": "signed", "최초 협정 발효일": "original_treaty_in_force", "발효일 주의": "in_force_note",
    "관련 문서": "related_documents", "종전 협정 문서": "superseded_treaty_documents",
    "지방소득세": "local_income_tax", "대상조세 포함": "covered_by_treaty",
    "조항": "clause", "근거(국문)": "basis_ko", "세율 안내": "rates_note", "판례 변경": "overruled_by",
    # verify_citations · casebook_search
    "형식 미인식": "unrecognized", "생략": "omitted", "사례집에 없는 말": "terms_not_in_casebook",
    # residency_check
    "입력": "input", "법리": "legal_principle", "1단계(소득세법)": "stage1_income_tax_act", "주소 판정": "domicile_judgment",
    "주소 근거 조문": "domicile_article", "주소 판단 근거": "domicile_reason", "거소 판정": "residence_judgment",
    "국내 체류일수": "days_in_korea", "거소 근거 조문": "residence_article", "거소 판단 근거": "residence_reason",
    "파견 특례(§3) 적용": "dispatch_special_rule", "파견 특례 근거": "dispatch_reason", "1단계 종합": "stage1_result",
    "1단계 종합 근거": "stage1_reason", "2단계(이중거주자)": "stage2_dual_residence", "이중거주자 여부": "dual_resident",
    "판단 근거": "reason", "증명책임": "burden_of_proof", "3단계(조세조약 tie-break)": "stage3_treaty_tie_break",
    "조세조약 체결 여부": "treaty_status", "tie-break 적용": "tie_break_applied", "결정 단계": "deciding_step",
    "최종 거주지국": "residence_country", "3단계 근거": "stage3_reason", "조세조약 조문·원문": "treaty_article_text",
    "최종 판정": "final_outcome", "최종 판정 근거": "final_reason", "유사 판례 top3": "similar_cases_top3", "법원": "court",
    "사건번호": "case_no", "선고일": "decision_date", "사건명": "case_name", "결론": "conclusion", "판결요지": "holding",
    "비고": "remarks", "판단이 갈리는 지점·추가 확인 사항": "open_points",
    # 2026-11-16 조세심판원 사건번호 검색, 이전가격 비교대상 선정 기준
    "검색 방식": "search_mode", "문서번호 확인": "doc_no_note", "판단 위치": "reasoning_in", "비교대상 선정": "comparable_selection",
    "비교대상 선정 기준": "comparable_selection_criteria", "넘길 값": "pass_to_calc", "확인 질문": "check_questions", "질문": "question", "역할": "role",
    "성격": "nature", "근거 강도": "basis_strength", "출처 구분": "source_types", "키": "key", "값": "value", "뜻": "meaning",
}
# 키가 데이터(법령 조문명·세목)인 표 — 영어 결과에선 [{이름, 값}] 목록으로 바꿔 키를 영어로 둔다
DATA_MAPS = {"확인 시행본": ("provision", "effective_date"), "세목별 건수": ("tax", "count"),
             "읽기 주의 위치별 건수": ("location", "count")}
VALUES = {
    "질의회신": "NTS reply", "사전답변": "advance ruling", "과세기준자문": "tax base advisory", "판례": "court decision",
    "심판청구": "Tax Tribunal decision", "이의신청": "objection decision", "심사청구": "NTS review decision", "판례·결정": "decision",
    "별표": "annex", "서식": "form", "바뀜": "changed", "그대로": "unchanged", "현행": "current", "시행예정": "upcoming", "기준": "baseline",
    "배당": "dividends", "이자": "interest", "사용료": "royalties",
    "법률": "Act", "시행령": "Enforcement Decree", "시행규칙": "Enforcement Rule",
    "확인": "verified", "국세청 DB 미확인": "not found in NTS database", "조회 실패": "lookup failed", "조문 없음": "article not found",
    "미검증": "not verified", "법령명 미확인": "law name not found", "지지": "supports", "반대": "contradicts", "구별 필요": "distinguish",
    "같은 시행본": "same version", "등록일 미상": "date unknown", "확인 불가": "cannot check",
    "법인세": "corporate tax", "부가가치세": "VAT", "종합소득세": "income tax", "양도소득세": "capital gains tax",
    "상속증여세": "inheritance & gift tax", "법인": "corporate tax", "부가": "VAT", "소득": "income tax", "양도": "capital gains tax", "지방": "local tax",
    "상증": "inheritance & gift tax", "국기": "Framework Act on National Taxes", "국조": "international tax", "종부": "comprehensive real estate tax",
    "국징": "national tax collection", "조특": "tax incentives", "국세기본": "basic national tax", "국제조세": "international tax", "조세특례": "tax incentives",
    # timing_rules 구분·세목
    "공통": "common", "납세의무 성립": "tax liability established", "손익 귀속": "income/expense attribution",
    "재화 공급시기": "time of supply (goods)", "용역 공급시기": "time of supply (services)", "공급시기 특례": "time of supply (special rules)",
    "사업소득 수입시기": "receipt timing (business income)", "배당소득 수입시기": "receipt timing (dividend income)",
    "이자소득 수입시기": "receipt timing (interest income)", "기타소득 수입시기": "receipt timing (other income)",
    "근로소득 수입시기": "receipt timing (employment income)", "연금소득 수입시기": "receipt timing (pension income)",
    "퇴직소득 수입시기": "receipt timing (retirement income)", "동업기업 소득 수입시기": "receipt timing (partnership income)",
    "귀속연도": "attribution year",
    # verify_citations 결과
    "형식 미인식": "format not recognized", "항 없음": "paragraph not found", "호 없음": "item not found",
    # law_article 연결 근거
    "원문인용": "quoted in text", "공식표": "official table",
    # residency_check 라벨
    "적용": "applied", "미적용": "not applied", "체결(조회 성공)": "treaty in force (looked up)",
    "체결 전제(오프라인 mock)": "treaty assumed (offline mock)", "미체결/확인 필요": "no treaty / to be confirmed",
    "(해당 없음)": "(n/a)", "(조약 정보 없음)": "(no treaty information)",
}
PATTERNS = [
    (r"^다른 시행본\((\d+)\)이나 이 조 본문 동일$", r"different version (\1), same article text"),
    (r"^조문 개정 후\((\d+)\) — 인용 전 차이 확인$", r"issued after amendment (\1) — check differences before citing"),
    (r"^있음 — 현행 조문을 그대로 적용하면 안 됨$", "changed — do not apply the current text"),
    (r"^없음\(법률 조문 본문 동일\)$", "unchanged (Act article text identical)"),
]
NOTES = {
    "이 조의 필요한 항·호를 paragraph로 지정하세요.": "Set paragraph to the relevant paragraph or item.",
    "해당 공포일을 promulgated로 지정해 부칙을 조회하세요.": "Set promulgated to the date of promulgation.",
    "해석·판례는 회신·선고 당시 법 기준 — 적용 연도 조문과 대조": "Rulings reflect the law when issued — compare with the statute in force for the relevant year.",
    "확인은 '존재'만 뜻함 — 인용한 내용이 그 문서·조문의 내용과 맞는지는 본문으로 확인": "'verified' means the item exists — check the text to confirm the cited content.",
}


def _val(v):
    if v in VALUES: return VALUES[v]
    if v in NOTES: return NOTES[v]
    for p, r in PATTERNS:
        if re.match(p, v): return re.sub(p, r, v)
    return v


def localize(obj):
    if isinstance(obj, dict):
        out = {}
        for k, v in obj.items():
            if k in DATA_MAPS and isinstance(v, dict):
                a, b = DATA_MAPS[k]
                out[KEYS.get(k, k)] = [{a: localize(x), b: localize(y)} for x, y in v.items()]
            else:
                out[KEYS.get(k, k)] = localize(v)
        return out
    if isinstance(obj, list): return [localize(v) for v in obj]
    if isinstance(obj, str): return _val(obj)
    return obj


def translate_short(items, fields=("title", "summary", "issue", "answer", "rule", "item", "excerpt")):
    """결과 안의 짧은 한국어 필드를 Solar로 영어 번역(한 번 호출에 묶음). 키 없으면 그대로."""
    from . import solar
    if not solar.available(): return False
    slots = []
    def walk(o):
        if isinstance(o, dict):
            for k, v in o.items():
                if k in fields and isinstance(v, str) and re.search(r"[가-힣]", v) and len(v) <= 600: slots.append((o, k))
                else: walk(v)
        elif isinstance(o, list):
            for v in o: walk(v)
    walk(items)
    if not slots: return True
    src = {str(i): o[k] for i, (o, k) in enumerate(slots[:60])}
    try:
        out = solar.chat_json("Translate each Korean tax-law string to concise professional English. Keep document numbers and article numbers as is. "
                              "Return JSON with the same keys.\n" + json.dumps(src, ensure_ascii=False), max_tokens=4000)
    except Exception:
        return False
    for i, (o, k) in enumerate(slots[:60]):
        t = out.get(str(i))
        if isinstance(t, str) and t.strip(): o[k + "_ko"] = o[k]; o[k] = t.strip()
    return True


def english(result, translate=True):
    r = localize(result)
    if isinstance(r, dict) and "error" not in r:
        from . import solar
        done = translate_short(r) if translate else False
        if done:
            r["language_note"] = f"Titles and summaries machine-translated by {solar.where('en')} (originals in *_ko); full texts are original Korean."
            r.setdefault("translation_mode", solar.mode())
            if solar.mode() in ("solar_cloud", "solar_onprem"):
                r["ai_generated_notice"] = "Judgments, summaries and translations in this result were written by generative AI (Upstage Solar Pro 4). Check them against the cited sources."
        else:
            r["language_note"] = ("Official English texts (tax treaties, English statutes) are returned as is. Other source texts are original Korean "
                                  "(nothing was sent to Upstage).")
            r["translation_mode"] = "host_ai"
            r["host_ai_translate"] = ("Translate the Korean strings (titles, summaries, issues, answers, excerpts) into English yourself when presenting them. "
                                      "Keep document numbers, article numbers and URLs unchanged; quote the Korean original next to any sentence you rely on; "
                                      "do not add content that is not in the text.")
    return r
