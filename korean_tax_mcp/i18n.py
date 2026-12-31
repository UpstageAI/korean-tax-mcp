"""영문 결과(lang="en") — 결과 키·상태값을 영어로. 짧은 본문(제목·요지) 번역은 기본적으로 사용자 AI(호스트)가 하고,
Solar 설정(UPSTAGE_API_KEY 또는 온프렘)이 있을 때만 Solar 기계 번역.

원문이 한국어뿐인 해석·판례·통칙 본문은 번역하지 않고 원문을 둔다(길고, 인용은 원문 기준이어야 하므로).
"""
import json
import re
from functools import lru_cache
from pathlib import Path

KEYS = {
    "요건별 판정": "requirement_findings", "주의·한계": "notes_and_limits",
    "판정 근거(행위시점)": "offshore_basis_at_event", "무엇을 가르는가": "question_addressed",
    "기준 날짜": "edition_selection_date", "그 판의 조문 위치": "provision_in_edition", "적용 부칙": "applicable_addenda",
    "계산 MCP 입력": "calculation_inputs", "대조 시행본": "reference_edition", "대조 범위": "edition_coverage",
    "국제거래 정의": "international_transaction_definition", "같은 문언 판": "edition_with_matching_excerpt",
    "확인 방법": "verification_method", "조문 상태": "article_status",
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
    "요건·기타": "conditions", "지분요건(%)": "ownership_pct", "기타(%)": "other_pct", "개정 문서 언급": "amending_documents", "검색어": "query", "후보수": "candidates", "id": "id", "error": "error", "오류 종류": "error_kind", "오류 안내": "error_hint", "번역": "translation", "판단 안내": "host_ai_instructions", "후보": "candidates", "사실관계": "facts", "우리 논리": "our_view",
    "갈린 지점": "deciding_points", "이긴 쪽이 입증한 것": "what_winners_proved", "진 쪽에 부족했던 것": "what_losers_lacked", "안내": "guidance", "부분 결과": "partial_result", "연결 안내": "connection_note", "발췌 위치": "excerpts_at",
    "조세심판원 결정례": "tax_tribunal_decisions", "지방세 안내": "local_tax_note", "전체건수": "total_count",
    "참조결정": "referenced_decisions", "관련법령": "related_statutes", "주문": "holding", "지방세": "local_tax",
    # 모의 2차(2026-11-04) #34·#35 — lang='en'인데 한국어로 남던 키
    # timing_rules
    "규칙": "rules", "시기": "timing", "예외": "exception", "예외 적용": "exception_applies_from", "관련 세목": "related_taxes", "여기서 기산": "counted_from_here", "정의": "definition",
    "확인 시행본": "verified_versions", "세목별 건수": "rules_per_tax", "구분 목록": "available_types", "기준일 주의": "as_of_warning",
    # cfc_requirements_guide
    "적용 배제": "exemptions", "예외적 적용": "re_application", "부칙별 적용 시점": "timing_by_addenda", "기본값으로 계산되는 칸": "calc_defaults_used",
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
    "맥락_위치": "context_locations", "빠진 호": "missing_items","일치 없음": "no_match", "항_호_목록": "paragraph_item_list", "앞30자": "first_30_chars", "그림": "images",
    "법령명 안내": "law_name_note", "법령명 경고": "law_name_warning", "일치 문장": "matching_sentences", "관련 부칙": "related_addenda",
    "조문별 적용례·경과조치": "article_application_and_transitional_provisions",
    "선택 판 부칙": "selected_edition_addenda", "뒤 개정 시행일": "later_effective_date_provisions",
    "찾아본 범위": "search_scope", "같은 시행일 판": "same_effective_date_editions",
    "부칙": "addenda", "기준일 결정": "date_selection", "뒤 개정 적용례": "later_amendment_provisions",
    # tax_treaty · treaty_withholding_rates — 현행 협정 발효일·지방소득세
    "발령일": "promulgated_date", "소관": "jurisdiction",
    "서명일": "signed", "최초 협정 발효일": "original_treaty_in_force", "발효일 주의": "in_force_note",
    "관련 문서": "related_documents", "종전 협정 문서": "superseded_treaty_documents",
    "지방소득세": "local_income_tax", "대상조세 포함": "covered_by_treaty",
    "조항": "clause", "근거(국문)": "basis_ko", "세율 안내": "rates_note", "판례 변경": "overruled_by",
    "인용 날짜": "cited_date", "기준일 구분": "as_of_type", "목록 완전": "complete_list",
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
    # 2026-12-26 1.0 전 — 영어 결과에 한국어로 남던 칸 이름 전부(데이터 키 표 DATA_KEYED는 그대로 둠)
    "1호 재화·용역의 종류 및 특성": "item1_goods_services_characteristics", "20% 사례": "twenty_percent_cases", "2016~2026 같은 것": "same_2016_2026",
    "2027.1.1. 시행 개정": "amendment_effective_2027_01_01", "2027.1.1. 이후 개시하는 과세연도": "tax_years_beginning_on_or_after_2027_01_01",
    "2027.1.1. 이후 확인분": "confirmed_on_or_after_2027_01_01", "2호 사업활동의 기능": "item2_functions", "3호 거래에 수반되는 위험": "item3_risks",
    "4호 사용되는 자산": "item4_assets_used", "5호 계약 조건": "item5_contract_terms", "6호 경제 여건(지리적 시장·거래단계·규모)": "item6_economic_circumstances",
    "7호 사업전략": "item7_business_strategy", "AI 생성 표시 안내": "ai_generated_notice_guidance", "AI 판정": "ai_verdict", "OECD 지침": "oecd_guidelines",
    "OECD 지침 문단": "oecd_guideline_paragraphs", "Solar 설정 방법": "solar_setup", "facts 키": "facts_keys", "income_item 값": "income_item_values",
    "reason(부득이한 인출 사유)": "reason_unavoidable_withdrawal", "residency_check 결과": "residency_check_result",
    "source(연금계좌 재원)": "source_pension_account_funds", "가목": "item_ga", "가산율(%)": "gross_up_rate_pct", "각하·기타": "dismissed_other",
    "갈린 신호": "split_signals", "감면기간": "relief_period", "감면율": "relief_rate", "같은 것(2016~2026)": "same_2016_2026_items", "개정": "amendment",
    "개정 식별 정보": "amendment_identifiers", "거래 내용(제2항)": "transaction_content_para2", "거래 유형": "transaction_type",
    "거래 유형 특칙": "transaction_type_special_rules", "거래단계 관련 문장": "trade_level_sentences", "거래에 수반되는 위험(3호, 제10조)": "risks_item3",
    "거래의 독립성": "transaction_independence", "거주지국": "country_of_residence", "검색 문맥": "search_context",
    "검색 종류": "search_kind", "검색 표시": "search_label", "게시 약정 없음": "no_posting_agreement", "게시 약정 있음": "posting_agreement",
    "결손금 소급공제": "loss_carryback", "결정": "decision", "결정 수령일": "decision_received_date", "결정 이유(판단 끝부분)": "decision_reasoning",
    "결정 트리": "decision_tree", "결정일": "decided_on", "겹침": "overlap", "경과조치": "transitional_measures", "경로": "path",
    "경제 여건(6호)": "economic_circumstances_item6", "계약 조건(5호)": "contract_terms_item5", "고발 때 압수물건 인계처": "seized_items_handover_on_referral",
    "고유무형자산": "unique_intangibles", "고정된 장소": "fixed_place", "고지 수령일 시행본": "edition_at_notice_receipt", "공급일": "supply_date",
    "공통 규정": "common_provisions", "과밀억제권역 본점·공장(제13조제1항)": "overcrowded_area_hq_factory_art13_1", "과세 범위": "taxable_scope",
    "과세(월)": "taxable_monthly", "과세기간": "tax_period", "과세기간별 변화": "changes_by_tax_period", "과세연도": "tax_year",
    "과세이연": "tax_deferral", "과세전적부심사": "pre_assessment_review", "관련 결정례": "related_decisions", "관련 문단": "related_paragraphs",
    "관련 해석": "related_rulings", "관행(근거 약함, 바꿀 수 있음)": "practice_weak_basis", "구간": "period", "구절 다름": "wording_differs", "국내": "domestic",
    "국내개인": "domestic_individual", "국내과세사업자": "domestic_taxable_business", "국내면세사업자": "domestic_exempt_business",
    "국세와 다른 점": "differences_from_national_tax", "국세청 실무": "nts_practice", "권고가 한 번이라도 달랐던 후보 수": "candidates_with_changed_recommendation",
    "귀속 판단의 사정(판례)": "attribution_factors_case_law", "귀속(제1항)": "attribution_para1", "귀속연도": "attribution_year", "규모": "size", "그 밖": "other",
    "그 밖(독립성·세분화·규모)": "other_independence_segmentation_size", "그 밖의 경로": "other_paths", "그대로인 것": "unchanged", "근거 문장들": "evidence_sentences",
    "근거 없음": "no_basis", "근거 층": "basis_layer", "근거 확인": "basis_check", "금액": "amount", "기간 계산 근거": "period_calculation_basis",
    "기간 계산 안내": "period_calculation_guidance", "기간 규칙": "period_rules", "기간 종료": "period_end", "기능": "functions", "기능 유사성": "functional_similarity",
    "기록": "record", "기산사실일": "start_event_date", "기업 구분": "enterprise_type", "기업 규모 구분": "enterprise_size_type",
    "기준 금액(2016~2026 같음)": "threshold_amounts_2016_2026", "기준일 조문과 상세": "base_date_article_detail", "기타소득금액": "other_income_amount",
    "기타소득금액 합계": "other_income_amount_total", "기한": "deadline", "기한 경과": "deadline_passed", "기한 근거": "deadline_basis", "기한 일수": "deadline_days",
    "까닭": "why", "깔때기": "funnel", "나목": "item_na", "날짜": "on_date", "날짜별 규정": "rules_by_date", "날짜에 따라 달라지는 것": "changes_by_date",
    "남은 불확실성": "remaining_uncertainty", "납세자": "taxpayer", "납세자 승(인용·취소)": "taxpayer_won_granted",
    "납세자 주장": "taxpayer_claim", "납세자 패(기각)": "taxpayer_lost_rejected", "넘기는 키": "passed_key", "다른 경로": "other_path",
    "다른 경로 안내": "other_path_guidance", "다른 조문 확인": "check_other_article", "다목": "item_da", "다음에 부를 도구": "next_tools", "단계별 근거": "basis_by_step",
    "단서": "proviso", "단순경비율(직전 수입금액 미만)": "simple_expense_rate_below", "달라지는 것": "changes", "달력상 말일": "calendar_last_day",
    "당사자별 기능·자산·위험": "far_by_party", "대기업 보조선": "large_enterprise_reference_line", "대도시 법인(제13조제2항)": "metropolitan_corporation_art13_2",
    "대분류": "function_class", "대분류 근거": "function_class_basis", "대응표": "correspondence_table", "대조": "comparison", "대체 조회": "alternative_lookup",
    "대통령령으로 정하는 자": "persons_prescribed_by_decree", "도구 규칙": "tool_rule", "도구가 못 정한 핵심 신호": "core_signals_undecided_by_tool",
    "동시 적용": "concurrent_application", "마지막 날": "last_day", "맞는 상황": "suitable_when", "맞음": "consistent", "매출 쪽": "revenue_side",
    "먼저 볼 방법": "method_to_check_first", "면세 유형": "exempt_categories", "면제": "exemption", "모순": "contradiction", "못 한 검사": "checks_not_done",
    "못 함": "undecided", "문단": "para", "문단 수": "paragraph_count", "문서": "document", "미등록 특허 판례": "unregistered_patent_cases",
    "미용 목적 의료 과세 범위": "cosmetic_medical_taxable_scope", "미확인": "unconfirmed", "받는 쪽별로 쓰는 도구": "tools_by_recipient",
    "받으면_풀리는_것": "resolved_if_received", "받은 날 안내": "receipt_date_guidance", "발령번호": "issuance_number", "방법": "method", "방향 모름": "direction_unknown",
    "배당 유형": "dividend_types", "번호": "number", "범위": "coverage", "범칙행위": "tax_offense", "범칙행위 범위": "tax_offense_scope", "법령 시행본": "statute_edition",
    "법인·다주택 주택(제13조의2제1항)": "corporate_multi_home_art13_2_1", "법인세율(%)": "corporate_tax_rate_pct", "법정": "statutory",
    "법정(준용)": "statutory_by_reference", "변경 범위": "scope_of_change", "변경된 판례": "overruled_cases",
    "변동 공휴일 확인 전 예상 마지막 날": "expected_last_day_before_holiday_check", "변화": "change", "별표": "annex", "별표 목록": "annex_list", "보고서": "report",
    "보고서 항목": "report_items", "보고서에 반영할 점": "points_for_report", "보기별": "by_option", "복식부기(직전 수입금액 이상)": "double_entry_at_or_above",
    "부담 위험": "risks_borne", "부칙 근거": "addenda_basis", "부칙 적용례": "addenda_application", "분석대상 근거": "tested_party_basis", "분석대상 당사자": "tested_party",
    "분석대상 제조": "tested_party_manufactures", "분석대상 제품군 낱말": "tested_product_words", "분석대상 쪽 서술": "tested_party_description",
    "분석요소 대응": "comparability_factor_mapping", "분석절차": "analysis_procedure", "비과세 업종": "nontaxable_business",
    "비과세(월)": "nontaxable_monthly", "비교가능 거래": "comparable_transactions", "비교가능성 분석요소": "comparability_factors",
    "비교대상 독립성": "comparable_independence", "비용 구분": "expense_type", "비용 쪽": "expense_side", "빠진 갈래": "missing_branches", "뽑은 주체": "extracted_by",
    "사건": "case_ref", "사건 판단": "case_holding", "사건일": "event_date", "사람 확인": "human_review", "사례": "examples", "사실": "facts_found",
    "사실 규칙 판정(도구)": "fact_rule_verdicts_tool", "사실 요청": "fact_request", "사업소득 아님": "not_business_income", "사업자에게 준 견본품": "samples_to_businesses",
    "사업전략(7호)": "business_strategy_item7", "사업활동의 기능(2호)": "functions_item2", "사용되는 자산(4호)": "assets_used_item4", "사유": "grounds",
    "사유 구분": "reason_type", "사적연금(연금계좌)": "private_pension_account", "사치성재산(제13조제5항)": "luxury_property_art13_5", "사후 관리": "post_management",
    "사후관리 사유": "post_management_triggers", "사후관리 적용": "post_management_application", "산식": "computation", "산출방법": "pricing_methods",
    "산출방법 적합성": "method_suitability", "상반 근거": "conflicting_basis", "상속개시일": "inheritance_date", "상속개시일별 변화": "changes_by_inheritance_date",
    "선": "line", "선별에 넘길 값": "values_for_screen", "선별에 넘길 막는 사유": "blockers_for_screen", "선정": "selection", "선정 기준값": "selection_thresholds",
    "선택 기준": "selection_criteria", "선택 답": "chosen_answer", "세무공무원 지명권자": "official_designation_authority", "세분화 방지": "anti_fragmentation",
    "세율 확신도": "rate_confidence", "소득 유형": "income_types", "소득세율(%)": "income_tax_rate_pct", "송달 근거": "service_basis", "수록 연도": "published_year",
    "수익·비용 양쪽 합산": "revenue_and_expense_combined", "시작 문단": "start_paragraph", "시행령 개정(2020~2025)": "decree_amendments_2020_2025", "시행본": "edition_used",
    "시행일·일반 적용례": "effective_date_general_application", "시행일과 비교": "compared_with_effective_date", "실질 지배 기준(특수관계)": "de_facto_control_test",
    "실질적 관리장소": "place_of_effective_management", "심사청구·심판청구": "review_or_tribunal_appeal", "알면 바뀔 수 있는 권고": "recommendations_that_may_change",
    "약정 없이 준 현금": "cash_without_agreement", "양도일": "transfer_date", "양도일별 변화": "changes_by_transfer_date", "업종": "industry",
    "업종 구분": "industry_classification", "업종 팩": "industry_pack", "업종코드": "industry_code", "없는조": "missing_articles",
    "연금소득공제": "pension_income_deduction", "연도 기준": "year_basis", "연도별 변화": "changes_by_year", "연도별로 달라지는 것": "changes_by_year_items",
    "연락사무소": "liaison_office", "영세율 유형": "zero_rate_categories", "영장 없는 압수·수색 2호": "warrantless_search_item2", "예로 확인한 사건": "example_cases_checked",
    "예외 근거": "exception_basis", "예외 유형": "exception_types", "오류": "errors", "왜 합산인가": "why_combined",
    "외국법인 기준": "foreign_corporation_test", "요구 판정": "required_verdict", "요청 법령": "requested_statute", "용역 PE": "service_pe", "우편 제출": "postal_filing",
    "우회·다단계 거래(제3항)": "indirect_multistep_para3", "우회거래 추정(제4항)": "indirect_presumption_para4", "원문 대조": "source_comparison",
    "쟁점별 증빙 목록": "evidence_by_issue", "사실 기준일": "fact_date", "다툴 사실": "disputed_facts",
    "맞춘 표 세목": "matched_tax", "맞춘 표 쟁점": "matched_topic", "미일치 사유": "unmatched_reason", "부칙 확인 호출": "addenda_calls",
    "증빙": "supporting_documents", "근거 조문": "supporting_articles", "다음 호출": "next_call",
    "원문 대조 기준일": "source_comparison_date", "원문 발췌": "source_excerpt", "원문 위치": "source_location", "원문 위치(미열람)": "source_location_unread",
    "원문 판정": "source_verdict", "원본전체건수": "original_total_count", "원천징수 시점": "withholding_timing", "원천징수세액(소득세)": "withholding_income_tax",
    "위원회 정원": "committee_size", "위촉위원": "appointed_members", "위탁 기관 구분": "agency_type", "위탁제조 요건": "contract_manufacturing_requirements",
    "위험 분석": "risk_analysis", "위험 분석 순서": "risk_analysis_steps", "의존 신호": "dependence_signal", "이 상속개시일": "this_inheritance_date",
    "이 조 관련": "related_to_this_article", "이유들": "reasons", "이의신청": "objection", "이의신청 후 심판청구": "tribunal_after_objection", "일반": "general",
    "날짜 대조": "date_check",
    "일반 적용례": "general_application", "일부 인용": "partially_granted", "일자 기준": "date_basis", "일치 수준": "match_level",
    "읽는 법": "how_to_read", "읽은 범위": "scope_read", "입력 사실": "input_facts", "입력 안내": "input_guidance", "입력 형식": "input_format", "입력값": "input_values",
    "자산": "assets", "작성방법": "how_to_prepare", "장": "chapter", "장애인 등 구분": "disability_type", "재판소": "tribunal",
    "재화·용역의 특성(시행규칙 제6조①1호)": "goods_services_characteristics_item1", "쟁점 목록": "issue_list", "쟁점별": "by_issue", "적용": "application",
    "적용 규정": "applicable_provisions", "적용 기준": "applicable_basis", "적용 시행본": "applied_edition", "적용 절차": "application_steps", "적용값": "applied_value",
    "적용례": "application_rule", "적합성": "suitability", "전문": "full_text", "전원합의체 판결": "en_banc_decision", "전제": "premise", "전체": "all", "절": "section",
    "절 수": "section_count", "접수처": "filing_office", "접수처 구분 기준": "filing_office_rule", "접수처 근거": "filing_office_basis",
    "접수처 안내": "filing_office_guidance", "정상가격 범위 — 사분위": "arm_length_range_interquartile", "정확일치": "exact_match", "제1항 통상 청구": "ordinary_claim_para1",
    "제24조 원문": "article24_text", "제도": "regime", "제도 구분": "regime_type", "제외 후보": "exclude_candidates", "제출 의무": "filing_obligation",
    "제출 특례": "filing_special_rule", "제출 특례 안내": "filing_special_rule_guidance", "제품": "products", "제품 행(국내)": "product_rows_domestic",
    "제품군": "product_group", "조문별 적용례": "application_by_article", "조세조약": "tax_treaty", "조약 조회": "treaty_lookup",
    "조약에서 확인할 조항": "treaty_articles_to_check", "조정·처분": "adjustment_and_disposition", "조회": "lookup", "종속대리인": "dependent_agent", "주제": "topic",
    "주체": "actor", "주택 무상취득(제13조의2제2항)": "gratuitous_home_acquisition_art13_2_2", "준비적·보조적 활동 제외": "preparatory_auxiliary_exclusion",
    "준비할 사실·자료": "facts_documents_to_prepare", "중간정산 사유": "interim_settlement_reasons", "중견": "mid_sized", "중소": "sme",
    "중소기업 특별세액감면": "sme_special_tax_reduction", "지급 대상": "payment_subject", "지급일": "payment_date", "지급일별 변화": "changes_by_payment_date_list",
    "지급일별로 달라지는 것": "changes_by_payment_date_items", "지급일에 따라 달라지는 것": "changes_depending_on_payment_date", "지급자": "payer",
    "지방소득세율(%)": "local_income_tax_rate_pct", "지원 범위": "supported_range", "지원 시기 밖 날짜": "dates_outside_supported_range", "지원 시작일": "supported_from",
    "지위": "legal_status", "직원 구분": "employee_type", "직접 심판청구": "direct_tribunal_appeal", "진술": "statement", "질문지": "questionnaire",
    "차이 없음": "no_difference", "차이 조정": "comparability_adjustment", "참고선": "reference_lines", "창업 시기": "startup_period",
    "창업 시기별 감면율": "relief_rate_by_startup_period", "창업 초기 회사": "early_stage_company", "창업벤처중소기업": "startup_venture_sme",
    "창업중소기업 세액감면": "startup_sme_tax_reduction", "처분 수령일": "disposition_received_date", "처분 없는 종결 심의": "closure_without_disposition_review",
    "청구 뒤": "after_claim", "청구 마감일": "claim_deadline", "초과": "exceeds", "최근_오류": "recent_errors", "최종 답 검증": "final_answer_check",
    "추가 정보 확인 필요": "more_information_needed", "출처": "source", "층": "layer", "통고처분과 공소시효": "notice_disposition_and_limitation",
    "통상 청구(제1항)": "ordinary_claim", "퇴직일별 변화": "changes_by_retirement_date", "특례 구분": "special_rule_type", "특수관계 거래 비중": "related_party_share",
    "특수관계 매입 비중": "related_purchase_share", "특수관계 매출 비중": "related_sales_share", "특칙": "special_rule", "틀림": "inconsistent",
    "판단 필요": "judgment_needed", "판매연동수수료": "sales_linked_commission", "판시": "court_holding", "판정 갈림 후보": "candidates_with_split_verdicts",
    "판정 반복": "repeated_verdicts", "판정 방식": "verdict_method", "판정 범위": "verdict_scope", "판정 재사용": "verdict_reuse", "판정들": "verdicts",
    "판정하지 않는 것": "not_judged", "판정하지 않는 부분": "not_judged_parts", "판정하지 않는 사유의 문언": "wording_of_not_judged_reason", "포함": "include",
    "포함 장소": "included_places", "표": "table", "필요 사실": "required_facts", "필요 자료": "required_documents", "필요경비": "necessary_expenses",
    "필터후건수": "filtered_count", "한계": "limits", "한국어": "korean", "한도": "cap", "한시 특례": "temporary_special_rule", "함께 볼 것": "see_also",
    "함께 확인": "check_together", "합계": "total", "합계(%)": "total_pct", "합산": "combined", "합산 기준": "combination_basis", "항목 구분": "item_type",
    "해당": "applies", "해당 보기": "matching_options", "해석·판례 안내": "rulings_guidance", "해외 무상 발송": "free_overseas_shipment",
    "해외개인·해외법인": "overseas_individual_or_corporation",
    "핵심": "key_point", "행위일에 따라 달라지는 것": "changes_by_act_date",
    "행정소송 안내": "litigation_guidance", "현재 규칙": "current_rule", "현행 여부": "is_current", "형식": "format", "호": "item_no", "호 목록": "item_list",
    "호출": "call", "확인 범위": "checked_scope", "확인 상태": "check_status", "확인 필요": "to_confirm", "확인일": "checked_date", "확인할 것": "to_check",
    "확인할 부칙": "addenda_to_check", "확인할 조": "articles_to_check", "확인할 조문": "provisions_to_check", "환급세액": "refund_amount", "환산": "annualized",
    "회의 구성(제3조 사건 등)": "meeting_composition_art3", "회의 구성(제3조 외 사건의 기간 연장·범위 확대·양벌규정)": "meeting_composition_other",
    "회차별 권고": "recommendations_by_run", "횟수": "runs", "후발적 사유(제2항)": "subsequent_events_para2", "후보 수": "candidate_count",
    "후보 제조": "candidate_manufactures", "후보 쪽 서술": "candidate_description", "후보 품목 서술": "candidate_product_description", "후보별": "by_candidate",
    "후보별 뽑을 항목과 관련 문장": "items_and_sentences_by_candidate", "후보조": "candidate_articles", "후속": "follow_up",
    "그 해 기준": "rules_for_the_year", "1주택 비과세 고가주택(기준시가 초과)": "one_home_high_value_threshold", "주택임대 2천만원 이하": "home_rental_up_to_20m",
    "간주임대료 소형주택(주택 수 제외)": "deemed_rent_small_homes_excluded", "간주임대료 2주택 기준": "deemed_rent_two_home_rule",
    "성실신고확인(해당 과세기간 수입금액 이상)": "faithful_filing_confirmation_thresholds", "조림 임목 비과세 한도": "afforestation_timber_exemption_cap", "문제": "problems",
    "별표 3의3 연도별 추가 업종": "annex3_3_added_industries_by_year", "추가 업종 적용 시작": "added_industry_effective_from", "세율표": "rate_table",
    "특례배당소득": "special_dividend_income", "사업연도": "business_year", "그 해에 쓸 수 있는 제도": "regimes_available_that_year", "제외": "exclusions",
    "인원_환산": "headcount_conversion", "공제액(한도 적용)": "deduction_with_cap", "가업상속 재산가액": "family_business_property_value", "공제액": "deduction",
    "시행령을 기다리는 것": "awaiting_decree", "기간": "duration", "자산 기준": "asset_test", "고용": "employment", "신고": "filing", "계산": "calculation",
    "지급보증수수료 회신": "guarantee_fee_rulings", "회신": "reply", "실질귀속자 해석": "beneficial_owner_rulings", "가능한 결과": "possible_outcomes",
    "막힌 사실": "blocking_facts", "2027.1.1. 달라진 것": "changed_on_2027_01_01", "증여의제일": "deemed_gift_date", "증여의제": "deemed_gift", "증여시기": "gift_timing",
    "납세의무": "tax_liability", "세액 계산 요소": "tax_computation_elements", "부과제척기간": "assessment_limitation_period", "법인 연계": "corporate_link",
    "평가기준일": "valuation_date", "의제 문언": "deeming_wording", "납세의무자": "taxpayers_liable", "납세의무 근거": "liability_basis", "연대납세의무": "joint_liability",
    "물적납세의무": "secondary_property_liability", "과세 관할": "tax_jurisdiction", "과세표준": "tax_base", "과세최저한": "de_minimis_threshold", "평가": "valuation",
    "신고기한": "filing_deadline", "세대생략 할증": "generation_skipping_surcharge", "법정신고기한": "statutory_filing_deadline", "납세의무 성립": "liability_arises",
    "기산일": "start_date", "안 날부터 1년 특례": "one_year_from_knowledge_rule", "불복·판결 뒤": "after_appeal_or_judgment", "부동산": "real_estate",
    "부동산 실권리자명의 등기에 관한 법률": "real_estate_real_name_act", "세금 쪽": "tax_side", "합산 해석": "aggregation_rulings",
    "경과조치 주의": "transitional_measure_caution", "주주명부가 없을 때": "when_no_shareholder_register", "증여의제일 확정 여부": "deemed_gift_date_fixed",
    "판정 자료": "evidence_for_determination", "증여일": "gift_date", "더 있음": "more", "없는 문단": "missing_paragraphs", "처분기한(년)": "disposal_deadline_years",
    "미확인 참조": "unverified_references", "2029 시행 예정본": "edition_scheduled_2029", "판정함": "judged", "판정하지 않음": "not_judged_rows", "행": "rows",
    "답에 따라 바뀌는 것": "changes_by_answer", "수령일": "receipt_date", "연금 구분": "pension_type", "계좌": "account",
    "원천징수세율(연금수령)": "withholding_rate_pension_receipt", "분리과세 기준": "separate_taxation_threshold",
    "세액공제 받은 납입액·운용수익": "credited_contributions_and_earnings", "비율": "rate",
    "연금외수령 원천징수세율": "non_pension_withdrawal_rate", "연금 실제 수령연차": "actual_receipt_year",
    "연금외수령(세액공제분·운용수익)": "non_pension_withdrawal_credited_and_earnings", "기준금액": "threshold_amount", "선택 특례": "elective_rule", "처리": "handling",
    "퇴직일": "retirement_date", "기간별 배수": "multiplier_by_period", "배수": "multiplier", "한도액": "cap_amount", "한도 대상 금액": "amount_subject_to_cap",
    "근로소득으로 보는 금액": "amount_treated_as_wages", "빼는 활동": "excluded_activities", "구성요소": "components", "거래": "transaction",
    "매입세액공제": "input_tax_credit", "해석 주의": "ruling_caution", "쓴 도구": "tools_used", "판정하지 않은 부분": "parts_not_judged", "검색": "search",
    "시가": "market_value", "면세포기": "exemption_waiver", "선택": "choice", "행위일": "act_date", "구성요건": "elements_of_offense", "법정형": "statutory_penalty",
    "병과·가중·감경": "cumulation_aggravation_mitigation", "부정한 행위": "fraudulent_acts", "기수 시기": "completion_timing",
    "신고에 따라 정부가 부과·징수하는 조세": "taxes_assessed_by_government", "그 밖의 조세(신고납부)": "self_assessed_taxes", "입력한 분석대상": "tested_party_input",
    "본점": "head_office", "업종 주의": "industry_caution", "결정례": "decisions", "업종 분류 주의": "industry_classification_caution", "창업일": "startup_date",
    "지역": "region", "청년창업": "youth_startup", "청년창업 요건": "youth_startup_requirements", "받는 사람": "recipient_type", "형태": "form", "질문 목록": "questions",
    "질문 안내": "question_guidance", "rows 키": "rows_keys", "고발": "criminal_referral", "거래순이익률 지표": "tnmm_indicators",
    "모델이 읽은 사실": "model_extracted_facts", "이번에 받은 항목 수(대조 통과)": "accepted_items_this_call", "버린 사실": "rejected_facts", "버린 수": "rejected_count",
    "저장분을 쓴 후보": "candidates_using_saved_facts", "판정 실패 후보": "candidates_failed_judgment", "후보 거래단계": "candidate_trade_level",
    "분석대상 거래단계": "tested_trade_level", "회사에 확인할 것": "ask_the_company", "인용문": "quote", "버린 까닭": "rejection_reason", "후보 엇갈림": "candidate_conflicts",
    "사실 엇갈림": "fact_conflicts", "값들": "values", "거래단계 사실 갈림": "trade_level_fact_split", "사실 갈림": "fact_splits",
    "특수관계 사실 요청": "related_party_fact_request", "영세율 첨부서류": "zero_rate_documents", "서류": "documents", "제출": "submission",
    "비과세(연)": "nontaxable_annual", "과세(연)": "taxable_annual", "외국인 단일세율": "foreigner_flat_rate",
    "과세기간 주의": "tax_period_caution", "다른 업종 후보 수": "candidates_other_industry", "배당소득(원)": "dividend_income_won",
    "버린 특수관계 사실": "rejected_related_party_facts", "실명 환원": "return_to_real_name", "업종 코드 점검": "industry_code_check", "일용근로자": "daily_worker",
    "뽑을 항목": "items_to_extract", "주석 원문": "note_text", "잘림": "truncated",
    "외국법인": "foreign_corporation", "내국법인": "domestic_corporation", "비거주자": "nonresident",
    # foreign_gift_requirements_guide(2026-12-26)
    "수증자가 거주자": "resident_recipient", "수증자가 비거주자·국내 재산": "nonresident_recipient_domestic_property",
    # foreign_resident_scope_guide(2026-12-26)
    "함께 바뀌는 것": "also_affected",
    # foreign_asset_transfer_guide(2026-12-26)
    "5년이 되는 날": "five_year_mark_date", "과세 방식": "taxation_method", "기본공제": "basic_deduction", "소득 구분": "income_category",
    "예정신고": "preliminary_return", "이어진 첫날": "continuous_since", "자산 종류": "asset_kind", "확정신고": "final_return", "장기보유 특별공제": "long_term_holding_deduction",
    # exit_tax_requirements_guide(2026-12-26)
    "출국일": "departure_date", "거주기간 계산": "residence_period_count", "창": "window", "구간별 일수": "days_by_segment", "셈법": "counting_method",
    "합계 일수": "total_days", "합계 연수": "total_years", "대상 주식등": "shares_in_scope", "넣은 구간": "input_period", "센 구간": "counted_period",
    "일수": "days", "거주기간 셈법": "residence_counting_method",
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
    "주제 다름 의심 — 본문 대조 필요": "possible topic mismatch — compare the full text",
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
    "검증 범위 밖 법령": "statute outside verification scope", "날짜 불일치": "date mismatch",
    "여러 건, 날짜 필요": "multiple documents, date required", "후보 확인 불가": "cannot verify candidates",
    "날짜 대조 안 함(일자 기준 미상)": "date not compared (date basis unknown)",
    "날짜 대조 안 함(등록일만 있음)": "date not compared (registration date only)",
    "인용 날짜가 등록일보다 뒤임": "cited date is later than the registration date",
    "등록일만으로 다른 해에 인용된 문서를 특정할 수 없음": "registration date alone cannot identify a document cited with an earlier year",
    "인용 날짜 또는 등록일이 유효하지 않음": "invalid citation or registration date",
    "등록일": "registration date", "문서번호 표기일": "date in document number", "문서번호 색인일": "date in ruling number index",
    "선고일": "judgment date", "의결일자": "decision date",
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


# 키가 데이터인 표 — 입력값(되돌려 넣는 값)·사용자가 준 이름(후보·당사자)·조문 항목 이름이 키라 영어 결과에서도
# 키를 그대로 둔다(번역하면 다시 넣을 때 못 알아봄). 값은 몇 층까지 데이터 키인지. 이 표 밖의 한국어 키는 시험이 막는다.
DATA_KEYED = {"income_item 값": 1, "facts 키": 1, "배당 유형": 1, "소득 유형": 1, "rows": 1, "rows 키": 1,
              "당사자별 기능·자산·위험": 1, "후보별 뽑을 항목과 관련 문장": 2, "사실 규칙 판정(도구)": 2, "후보별": 1,
              "판정할 신호": 1, "숫자 판정(도구)": 1, "형식": 99,
              "단순경비율(직전 수입금액 미만)": 1, "복식부기(직전 수입금액 이상)": 1, "성실신고확인(해당 과세기간 수입금액 이상)": 1,
              "쟁점": 1, "감면율": 1, "related_amounts": 1}
DATA_KEYED_UNDER = {("사실 요청", "항목"): 1, ("offshore_kind", "요건"): 1}   # 그 부모 아래에서만 데이터 키인 것
# 키 일부가 데이터인 표 — 번역표에 있는 키는 영어로, 없는 키(받지 못한 법령 이름 등)는 그대로
OPEN_KEYED = {"부분 결과"}
# 도구 입력의 고를 수 있는 값이 결과에서 키로 쓰이는 것 — 영어 결과에서도 그대로(그 값을 다시 넣으므로). 번역표에 넣지 않는다
INPUT_VALUE_KEYS = {"해외금융계좌", "해외현지법인", "해외부동산", "해외신탁", "공적연금", "이연퇴직소득", "건설현장",
                    "납세자 승", "과세관청 승", "일부"}   # 외국법인·내국법인·비거주자는 다른 도구에서 칸 이름이라 넣지 않음(번역함)
KEY_PATTERNS = [(re.compile(r"^(\d{8}) 등록일 조문$"), r"article_as_of_registration_\1")]


def _key(k):
    if not isinstance(k, str): return k   # 숫자 키(연도 등)
    if k in KEYS: return KEYS[k]
    for p, r in KEY_PATTERNS:
        if p.match(k): return p.sub(r, k)
    return k


@lru_cache(maxsize=1)
def _appeal_texts_en():
    table = Path(__file__).with_name("data") / "appeal_evidence_en.json"
    return json.loads(table.read_text(encoding="utf-8"))


_APPEAL_KEYS = {"사실": "fact", "종류": "document", "구분": "category", "조문": "article", "사유": "reason"}


def _appeal_english(obj):
    """증빙 칸 안의 문구만 번역한다. 사용자 입력·후속 호출 인자·조문 원문은 인용 그대로 둔다."""
    if isinstance(obj, dict):
        return {
            _APPEAL_KEYS.get(k, _key(k)): v if k in ("쟁점", "원문 발췌", "인자") else _appeal_english(v)
            for k, v in obj.items()
        }
    if isinstance(obj, list):
        return [_appeal_english(v) for v in obj]
    if isinstance(obj, str):
        if obj.startswith("충돌한 세목: "):
            from .appeal_evidence import TAX_NAMES_EN
            names = obj.removeprefix("충돌한 세목: ").split(", ")
            return "Conflicting taxes: " + ", ".join(TAX_NAMES_EN[name] for name in names)
        if obj.startswith("시행본 미확인 — 대조 범위 밖"):
            return re.sub(r"시행본 미확인 — 대조 범위 밖\(시행일 ([\d-]+), 조회 기준일 ([\d-]+)\)",
                          r"Edition unverified — outside the recorded range (effective \1, checked through \2)", obj)
        return _appeal_texts_en().get(obj, obj)
    return obj


def localize(obj, keep=0, parent=None):
    if isinstance(obj, dict):
        out = {}
        for k, v in obj.items():
            name = k if keep else _key(k)
            dk = isinstance(v, dict) and not keep   # 데이터 키 표는 값이 사전일 때만
            sub = keep if keep >= 99 else max(keep - 1, DATA_KEYED.get(k, 0) if dk else 0, DATA_KEYED_UNDER.get((parent, k), 0) if dk else 0)
            if not keep and k == "쟁점별 증빙 목록":
                out[name] = _appeal_english(v)
            elif not keep and k in DATA_MAPS and isinstance(v, dict):
                a, b = DATA_MAPS[k]
                out[name] = [{a: localize(x), b: localize(y)} for x, y in v.items()]
            else:
                out[name] = localize(v, sub, k)
        return out
    if isinstance(obj, list): return [localize(v, keep, parent) for v in obj]
    if parent == "오류 종류":
        return obj
    if parent == "기준일 구분" and not keep:
        return {"기본": "default", "절차": "procedure"}.get(obj, obj)
    if isinstance(obj, str): return obj if keep >= 99 else _val(obj)   # 99: 되돌려 넣는 형식 — 아래 모든 층의 키·값 그대로
    return obj


_HANGUL = re.compile("[가-힣]")


def untranslated_keys(obj, keep=0, parent=None, found=None):
    """결과에서 영어로 바뀌지 않는 키(데이터 키 표 밖) — 시험용. 한국어 결과와 이미 영어로 바꾼 결과 모두 받는다.
    같은 사전에서 두 키가 같은 영어 이름이 되면 '충돌: …'으로 함께 낸다."""
    found = set() if found is None else found
    en = {KEYS.get(k, k): k for k in (*DATA_KEYED, *OPEN_KEYED, *(b for _a, b in DATA_KEYED_UNDER), *(a for a, _b in DATA_KEYED_UNDER))}
    ko = lambda k: en.get(k, k)   # 영어 결과의 부모 이름을 한국어 이름으로 되돌려 표를 찾는다
    if isinstance(obj, dict):
        names = {}
        for k, v in obj.items():
            if not keep:
                name = _key(k)
                if isinstance(name, str) and _HANGUL.search(name) and k not in INPUT_VALUE_KEYS and not (ko(parent) in OPEN_KEYED and name == k): found.add(k)
                if name in names: found.add(f"충돌: {names[name]} / {k} → {name}")
                names[name] = k
            dk = isinstance(v, dict) and not keep
            sub = keep if keep >= 99 else max(keep - 1, DATA_KEYED.get(ko(k), 0) if dk else 0, DATA_KEYED_UNDER.get((ko(parent), ko(k)), 0) if dk else 0)
            if not (not keep and k in DATA_MAPS and isinstance(v, dict)):
                untranslated_keys(v, sub, k, found)
    elif isinstance(obj, list):
        for v in obj: untranslated_keys(v, keep, parent, found)
    return found


_NO_TRANSLATION_SENT = "No translation text sent to Upstage Solar."
_SHORT_FIELDS = ("title", "summary", "issue", "answer", "rule", "item", "excerpt")


def translate_short(items, fields=_SHORT_FIELDS):
    """기존 호출에는 Solar 처리 여부만 반환한다."""
    done, _ = _translate_short_with_note(items, fields)
    return done


def _translate_short_with_note(items, fields):
    """짧은 한국어 필드를 한 번에 번역하고, Solar 처리 여부와 번역 요청의 전송 안내를 돌려준다."""
    from . import solar
    if not solar.available():
        return False, _NO_TRANSLATION_SENT
    slots = []
    def walk(o):
        if isinstance(o, dict):
            for k, v in o.items():
                if k == "evidence_by_issue": continue  # 이미 번역한 증빙 칸의 입력 쟁점과 원문은 보존
                if k in fields and isinstance(v, str) and re.search(r"[가-힣]", v) and len(v) <= 600: slots.append((o, k))
                else: walk(v)
        elif isinstance(o, list):
            for v in o: walk(v)
    walk(items)
    if not slots:
        return True, _NO_TRANSLATION_SENT
    src = {str(i): o[k] for i, (o, k) in enumerate(slots[:60])}
    destination = "on-prem Solar" if solar.mode() == "solar_onprem" else "Upstage cloud Solar"
    try:
        out = solar.chat_json("Translate each Korean tax-law string to concise professional English. Keep document numbers and article numbers as is. "
                              "Return JSON with the same keys.\n" + json.dumps(src, ensure_ascii=False), max_tokens=4000)
    except Exception:
        return False, f"Translation request to {destination} failed. Delivery unconfirmed."
    note = f"Text sent to {destination}."
    translated = False
    for i, (o, k) in enumerate(slots[:60]):
        t = out.get(str(i)) if isinstance(out, dict) else None
        if isinstance(t, str) and t.strip():
            o[k + "_ko"] = o[k]
            o[k] = t.strip()
            translated = True
    if translated:
        note += f" Translated by {solar.where('en')}."
    return True, note


def _has_korean_text(value):
    """영문 응답에 표시할 한국어가 남았는지 본다. URL은 인용할 때 그대로 쓴다."""
    if isinstance(value, str):
        return bool(re.search("[가-힣ㄱ-ㅣᄀ-ᇿ]", re.sub(r"https?://[^\s<>]+", "", value)))
    if isinstance(value, dict):
        return any(_has_korean_text(k) or _has_korean_text(v) for k, v in value.items())
    if isinstance(value, (list, tuple)):
        return any(_has_korean_text(item) for item in value)
    return False


def english(result, translate=True):
    r = localize(result)
    if isinstance(r, dict) and "error" not in r:
        from . import solar
        done, note = _translate_short_with_note(r, _SHORT_FIELDS) if translate else (False, _NO_TRANSLATION_SENT)
        if done:
            r["language_note"] = note
            r.setdefault("translation_mode", solar.mode())
            if solar.mode() in ("solar_cloud", "solar_onprem"):
                r["ai_generated_notice"] = "Judgments, summaries and translations in this result were written by generative AI (Upstage Solar Pro 4). Check them against the cited sources."
        else:
            has_korean = _has_korean_text(r)
            r["language_note"] = f"Korean sources retained. {note}" if has_korean else note
            r["translation_mode"] = "host_ai"
            r["host_ai_translate"] = (
                "Pair translations with Korean originals. Preserve document numbers, article numbers and URLs."
                if has_korean else "none"
            )
    return r
