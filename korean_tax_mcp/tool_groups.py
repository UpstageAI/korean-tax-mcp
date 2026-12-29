"""Tax-law tool groups advertised by the finder."""

GROUPS = {
    "statutes": ("조문 조회·검색·시점별 조사", (
        "law_article", "find_article", "research_issue", "timing_rules",
    )),
    "history": ("개정 연혁·부칙 적용례", ("article_history", "article_addenda")),
    "rulings": ("판례·해석례·통칙·집행기준", (
        "search_tax_rulings", "search_rulings_by_issue", "get_tax_ruling", "rulings_by_article",
        "basic_rules", "execution_standards", "casebook_search", "compare_outcomes", "compare_with_case",
        "search_tribunal_decisions", "get_tribunal_decision",
    )),
    "procedure": ("불복·경정청구·세무조사·조세범 절차", (
        "tax_appeal_path", "correction_claim_deadline", "tax_audit_procedure_check",
        "tax_crime_guide", "tax_crime_procedure_guide",
    )),
    "local_tax": ("지방세 이의신청·심판례·취득세 중과·감면·주민세·법인지방소득세", (
        "tax_appeal_path", "search_tribunal_decisions", "get_tribunal_decision", "acquisition_surcharge_guide", "majority_shareholder_acquisition_guide", "local_business_tax_guide", "local_tax_relief_guide",
    )),
    "income": ("소득 구분·과세 요건", (
        "interest_income_guide", "dividend_income_guide", "wage_income_guide", "business_income_guide",
        "pension_income_guide", "retirement_income_guide", "other_income_guide", "sponsorship_payment_guide",
    )),
    "property": ("주택 양도·가업승계·명의신탁", (
        "one_house_exemption_guide", "family_business_succession_guide", "nominee_trust_guide",
    )),
    "business": ("중소기업 감면·연구개발·고용 공제·부가가치세", (
        "sme_tax_incentives_guide", "rnd_credit_requirements_guide",
        "employment_credit_requirements_guide", "vat_exempt_zero_rate_guide",
    )),
    "international": ("국제조세·거주자·조세조약·원천징수", (
        "residency_check", "residency_report", "tax_treaty", "treaty_withholding_rates",
        "permanent_establishment_guide", "royalty_withholding_guide", "interest_withholding_guide",
        "corporate_residence_guide", "domestic_source_income_guide", "substance_attribution_guide", "cfc_requirements_guide", "exit_tax_requirements_guide", "foreign_gift_requirements_guide", "foreign_asset_transfer_guide", "foreign_resident_scope_guide", "offshore_case_guide", "treaty_benefit_guide", "global_minimum_tax_scope",
        "related_party_interest_guide", "foreign_pass_through_entity_guide", "tp_adjustment_followup_guide",
        "tp_special_transactions_guide",
    )),
    "transfer_pricing": ("이전가격·정상가격·OECD 지침", (
        "transfer_pricing_guide", "transfer_pricing_far", "transfer_pricing_report",
        "transfer_pricing_cases", "tp_comparability_review", "oecd_tp_guidelines", "tp_adjustment_followup_guide",
        "tp_special_transactions_guide",
    )),
    "verification": ("진술·인용 검증", ("verify_statement", "judge_options", "verify_citations")),
    "documents": ("서식·발간책자·문서 검색·메모 작성", (
        "search_forms", "search_nts_publications", "search_local_documents", "tax_memo_guide", "build_tax_memo",
    )),
}

CORE = frozenset({"find_tool", "law_article", "find_article", "search_tax_rulings", "get_tax_ruling"})
