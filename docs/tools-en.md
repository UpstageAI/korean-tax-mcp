# korean-tax-mcp: all tools and sources

[README](https://github.com/UpstageAI/korean-tax-mcp/blob/main/README-EN.md) · [Guide](https://github.com/UpstageAI/korean-tax-mcp/blob/main/docs/guide-en.md) · [한국어](https://github.com/UpstageAI/korean-tax-mcp/blob/main/docs/tools.md)

## All tools (77)

| Group | Tool | What it does |
|---|---|---|
| Statutes (4) | `law_article` | text in force on a date with its in-force date, delegated provisions, reading notes (condition phrases); with `with_addenda=True`, the addenda and application rules of the same version |
| | `find_article` | find articles by keyword |
| | `article_history` | when an article changed, upcoming amendments |
| | `article_addenda` | addenda — from when an amendment applies (effective date, application rules, transitional rules) |
| Rulings and cases (10) | `search_tax_rulings` | rulings and court/tribunal decisions |
| | `search_rulings_by_issue` | split a multi-issue question and search per issue, most relevant plus recent per issue |
| | `get_tax_ruling` | full text of a document |
| | `search_tribunal_decisions` | Tax Tribunal decisions (special administrative appeal decisions) search — national and local tax, also by case number ('2023서9158') |
| | `get_tribunal_decision` | full text of one Tax Tribunal decision |
| | `tax_appeal_path` | national tax appeal routes (Tax Tribunal appeal after a notice or after an objection, refused correction claims, pre-assessment review) and litigation prerequisites, plus the filing authority and 90-day deadline for a first local tax objection — give the notice receipt date and a base date to get the governing articles, last day and status for each route; weekends and 2026–2027 public holidays applied automatically. When the last day cannot be fixed, the decision and its reason are in the status and reason fields of the result. For each entry in `issues`, supply an `issue` and an optional `fact_date`. Specify the tax in `local_tax_item`, the entry’s `tax` field or the issue name. A match returns the tax, topic, disputed facts and supporting documents. Otherwise the entry gives the reason and a lookup to try next. A citation is marked checked when an excerpt is on record and the fact date falls within its recorded date range. Use the suggested `article_addenda` calls to check application and transitional provisions separately. |
| | `rulings_by_article` | rulings citing a given article |
| | `basic_rules` | NTS basic rules |
| | `execution_standards` | execution standards: item, page, link |
| | `casebook_search` | NTS 2025 casebook (96 cases) |
| Base year (2) | `research_issue` | statute, rules and rulings for the base date; changes vs today — if the statute lookup fails, returns the reason and the remaining sources |
| | `timing_rules` | timing rules table — tax liability establishment, profit/loss attribution, income receipt timing, VAT supply timing |
| Requirement guides and checks (22) | `rnd_credit_requirements_guide` | R&D tax credit requirements by tax year — recognized lab, eligible staff, controlling-shareholder executives excluded, grant-funded spending excluded, excluded activities, records; per-person, per-cost and per-contractor checks (STTCA Enforcement Decree Table 6, Enforcement Rule Art. 7, 2016–2026) |
| | `employment_credit_requirements_guide` | Employment tax credit requirements by tax year — regular and youth-or-equivalent employees, headcount rules, follow-up rules, overlap with the startup reduction, carryforward, with per-employee checks (STTCA Art. 29-7 and 29-8, 2018–2026) |
| | `sme_tax_incentives_guide` | SME tax incentives guide — startup reduction, venture startup, special reduction and loss carryback: eligibility, rates and statutory basis by founding date, region and industry |
| | `interest_income_guide` | Interest income guide by payment date — scope, private lending vs. lending business, savings-insurance exemption, separate taxation and KRW 20M threshold, withholding rates (2016–2026) |
| | `dividend_income_guide` | Dividend income guide by payment date — scope and deemed dividends, gross-up eligibility and rate (10% for payments from 2024-01-01), KRW 20M threshold, withholding, timing, dividend credit outline (2016–2026) |
| | `wage_income_guide` | Wage income requirements by tax year and payment date — tax-exempt allowance caps (meals, own car, childcare, childbirth support, overtime, overseas work, invention pay), daily-worker status, flat rate for foreign employees (2016–2026) |
| | `business_income_guide` | Business income requirements by tax year — scope, exemptions (one-house rental 0.9→1.2bn), house rental separate taxation and deemed rent, bookkeeping duty, sincere-filing confirmation, expense ratios (2016–2026) |
| | `pension_income_guide` | Pension income requirements by receipt date — public vs. account pensions, pension-type withdrawal conditions, other withdrawals, unavoidable withdrawals, separate-taxation threshold (12M→15M), withholding, exemptions (2016–2026) |
| | `other_income_guide` | Other income requirements — item, deemed expense rate (80→70→60%), minimum threshold, separate taxation, withholding, exemptions (2016–2026) |
| | `sponsorship_payment_guide` | Sponsorship fees and products given in Korea (product seeding, VAT only) by recipient (resident individual, VAT or VAT-exempt business, non-resident individual or company) — withholding basis, evidence, VAT, values for the calculation server, fact questions (2026–) |
| | `retirement_income_guide` | Retirement income requirements by retirement date — scope, actual retirement, interim settlement, executive cap (3x 2012–2019, 2x from 2020), service-years deduction (2023 table), deferral (2016–2026) |
| | `one_house_exemption_guide` | One-house household CGT exemption by transfer date — holding/residence periods, adjustment-area residence rule, temporary two-house disposal deadlines, high-priced house threshold (KRW 0.9bn/1.2bn), inheritance/elderly-parent/marriage/rural-house special cases (2016–2026) |
| | `family_business_succession_guide` | Family business inheritance deduction requirements by date of inheritance — revenue cap, deduction cap, decedent and heir requirements, post-inheritance management and recapture, payment deferral (2016–2026) |
| | `vat_exempt_zero_rate_guide` | VAT exemption and zero-rating by supply date — exempt supplies (Art. 26), waiver, zero-rating (Arts. 21–25, Decree Art. 33 conditions) and attachments (2016–2026) |
| | `nominee_trust_guide` | Deemed gift on nominee-held property (IGTA Art. 45-2) by deemed gift date — covered assets, tax-avoidance presumption and rebuttal, failure to transfer title, timing and valuation date, taxpayer (actual owner from 2019-01-01, nominee's property liability), aggregation, assessment period, repeated-taxation case law, corporate links, Real Estate Real Name Act pointer (from 2016-01-01) |
| | `tax_crime_guide` | Tax crime provisions as in force on the date of the act — applicable article, elements, statutory penalty, amount thresholds, aggravated punishment, complaint requirement, limitation period, corporate liability (acts from 2016-01-01) |
| | `tax_crime_procedure_guide` | Tax crime investigation procedure by date — selection triggers, deliberation committee, investigation, notice disposition/complaint/no-charge, who decides, complaint duties, deadlines, limitation suspension (from 2016-01-01) |
| | `tax_audit_procedure_check` | Tax audit procedure check under the National Tax Basic Act — repeat audits, advance notice, postponement, duration and extensions, scope expansion, and results notice with date-specific citations (advance notice from 2024-01-01, other issues from 2026-07-01, up to the verification date in the response) |
| | `local_business_tax_guide` | Check business and employee resident tax requirements, payroll exemptions, SME hiring relief and corporate local income tax allocation against the law in force on the reference date |
| | `majority_shareholder_acquisition_guide` | Majority shareholder deemed acquisitions — requirements and statutory evidence on the acquisition date, incorporation exclusion, share history and calculation inputs |
| | `acquisition_surcharge_guide` | Heavier acquisition tax rates — corporate and multi-home housing (12%/8%), gifted housing in regulated areas, corporations in the overconcentration zone, head office or factory construction, luxury property and their overlaps, with exceptions and clawback (Local Tax Act arts. 13, 13-2, 13-3, 16) |
| | `local_tax_relief_guide` | Local tax relief — first-home acquisition tax relief requirements, cap (KRW 2 million; KRW 3 million for small homes and homes in depopulation areas) and clawback, plus the general minimum-payment, clawback and no-overlap rules (Restriction of Special Local Taxation Act arts. 36-3, 177-2, 178, 180) |
| Transfer pricing (6) | `transfer_pricing_guide` | transfer pricing guide — applicable rule (ITA Act vs CITA art.52), arm's length methods, selection criteria, transaction-specific rules, comparable selection criteria (independence and quartile basic rules, related-party sales and purchase share signals (50% human review, gift-tax reference line, no automatic exclusion), threshold sources, values to pass to the calculator) |
| | `transfer_pricing_far` | functions-assets-risks analysis — risk allocation steps, tested party candidate, method suitability and profit level indicators |
| | `transfer_pricing_report` | transfer pricing report outline following the Korean Local File form (24 items: how to write, facts, basis, OECD paragraphs, decisions) |
| | `transfer_pricing_cases` | transfer pricing decisions by issue (10 issues, incl. comparable selection and independence) — taxpayer wins, upheld assessments and split outcomes side by side |
| | `tp_comparability_review` | AI comparability review of candidate comparables — verdict per case-law signal (products, trade level, marketing, R&D, related-party share, size, inventory) with quoted evidence, confidence and cases; quotes not found in the source are downgraded to unknown; recommends include / human review / exclude (Solar or the host AI) |
| | `oecd_tp_guidelines` | OECD Transfer Pricing Guidelines 2022 — paragraph lookup, keyword search, crosswalk to the Korean statute (1,391 paragraphs) |
| Compare and judge (6) | `verify_citations` | do cited document numbers and articles exist — a result for each citation; why one could not be confirmed is in the status and reason fields of the result |
| | `verify_statement` | one statement vs statute text |
| | `judge_options` | check several statements against 1–5 articles at once — quote and check each with `check_options=True`, verify the final choice with `selected_answer` (evaluation only), gather source text only with `mode="evidence"`; conflicting evidence is shown under `상반 근거` with ‘판단 불가’ (cannot decide) |
| | `compare_outcomes` | taxpayer wins vs losses on one issue |
| | `compare_with_case` | your facts vs rulings: supports / contradicts / distinguish |
| | `correction_claim_deadline` | classifies ordinary and subsequent grounds for national tax correction claims and calculates the filing deadline |
| Tax memo (2) | `tax_memo_guide` | logic line for a tax memo or opinion — 3-point executive summary, question, short answer, facts and assumptions, issues in examiner order (characterization, taxability, rate, treaty, procedure, related taxes), calculation, risks, next steps, footnotes — with the JSON schema and an illustrative example of the shape (English / Korean, made-up case) |
| | `build_tax_memo` | validates the structure against that line and writes a Word .docx with real footnotes (Korean memos: `audience='both'` adds a one-page plain-language version for the owner) — checks: 3-point summary, rule, application, conclusion and citation per issue, summary amounts vs the calculation table, totals, footnote ids, optional blocks (key-figures table, review of past handling, action list, limitations), and when Excel workings are sent (`head.workings`) whether the calculator check result (`workings_check`) is recorded, plus a length check against `target_pages` (default 5). Amounts marked as having unconfirmed credit conditions or unsupported calculations, and the totals that include them, are held back from being final. No file on errors; fix warnings and rebuild. Saved inside `KOREAN_TAX_MCP_WORK_DIR` (default `~/korean-tax-mcp`) |
| Treaties, residency, PE (22) | `tax_treaty` | treaties with 96 countries (Korean / English) |
| | `treaty_withholding_rates` | withholding caps on dividends, interest, royalties |
| | `residency_check` | 3-stage residence determination (rules) |
| | `residency_report` | review report (your own AI by default, Solar optional) |
| | `permanent_establishment_guide` | Korean PE test under domestic law (CITA Art. 94, ITA Art. 120) by element and year, 2016–2026 |
| | `corporate_residence_guide` | Domestic vs foreign corporation — head office, main office, place of effective management (CITA Art. 2; Art. 1 through 2018), by year 2016–2026 |
| | `domestic_source_income_guide` | Korean-source income by item (CITA Art. 93, ITA Art. 119) and how it is taxed — return or withholding |
| | `substance_attribution_guide` | Substance-over-form attribution (Framework Act Art. 14, LCITA Art. 3; Art. 2-2 through 2020) — nominee assets, base and conduit companies, roundabout transactions |
| | `cfc_requirements_guide` | CFC rule check (LCITA Arts. 27–29) — low-tax test, small-income, active-business and holding-company exemptions, listed industries and passive income, split by business year and filing date; returns arguments for the calc server's `cfc_deemed_dividend` |
| | `exit_tax_requirements_guide` | Departure (exit) tax requirement check (Income Tax Act Art. 118-9) — 5 of the last 10 years of domicile/residence counted from dates, prior-year-end major shareholder, 2027 foreign-share exclusions, by departure date; arguments for the calculation server's `emigration_exit_tax` |
| | `foreign_gift_requirements_guide` | Foreign-gift gift tax requirement check (LCITA Art. 35, former Art. 21) — donor pays when a resident gives foreign property to a nonresident, exemption test by gift date, other cases routed to the Inheritance and Gift Tax Act Art. 4-2; arguments for the calculation server's `foreign_gift_tax` |
| | `foreign_asset_transfer_guide` | Foreign asset capital gains check (Income Tax Act Arts. 118-2 to 118-8; foreign shares under Art. 94(1)(3)(c) and Art. 118(2) from 2020) — resident on the transfer date and continuously domiciled or resident in Korea for 5+ years (periods counted by date), with rates, basic deduction and filing dates by transfer date; arguments for the calculation server's `stock_capital_gains_tax` |
| | `foreign_resident_scope_guide` | Short-term foreign resident check (Income Tax Act Art. 3(1) proviso) — 5 years or less of domicile or residence in the 10 years to the end of the tax year (periods counted by date) means foreign-source income is taxed only when paid in or remitted to Korea; overseas account reporting exemption (LCITA Art. 54) and overseas investment reporting exclusion (Art. 58) by year; arguments for the calculation server's `overseas_account_reporting` |
| | `offshore_case_guide` | Four-link walkthrough of an offshore case — nexus of the person, nexus of the income, attribution, disclosure — with the tool for each link and overseas reporting duties and penalties |
| | `treaty_benefit_guide` | Treaty-benefit check — treaty in force, treaty residence, beneficial ownership (overseas investment vehicles), roundabout transactions, application procedure, refund-claim window |
| | `global_minimum_tax_scope` | Global minimum tax scope — multinational group, EUR 750 million revenue test, excluded entities, domestic constituent entity, rules in force by fiscal year and the return deadline |
| | `related_party_interest_guide` | Interest paid to foreign controlling shareholders and related parties — thin capitalization, the 30% earnings-stripping cap, hybrid instruments and their order, by fiscal year |
| | `tp_adjustment_followup_guide` | Check temporary reservation, exclusions, return confirmation, disposition of unreturned amounts, and mutual agreement and corresponding adjustment procedures against the editions in force |
| | `tp_special_transactions_guide` | Check cost sharing, third-party transactions and offsets against the Act and Decree in force on the reference date |
| | `foreign_pass_through_entity_guide` | Elective pass-through treatment for foreign transparent entities — entity, local taxation of investors, eligible investor, application, effects and withdrawal, by application or filing date |
| | `royalty_withholding_guide` | withholding on cross-border royalties: characterization, Korean source (CITA Art. 93 item 8), treaty cap, local income tax, procedure (Art. 98-6), gross-up, transfer pricing, by payment date 2016–2026, individual recipients under the Income Tax Act, with the 2025 en banc decision on unregistered patents |
| | `interest_withholding_guide` | withholding on cross-border interest: characterization (guarantee fees told apart), Korean source (CITA Art. 93 item 1), rate (14 or 20 percent), treaty cap, local income tax, beneficial owner, application (before payment, three years, 2026 filing duty), timing (accrued, capitalized, waived), gross-up; thin capitalization and the interest cap go to the calculation MCP; by payment date 2016–2026, individual recipients under the Income Tax Act |
| Documents (3) | `search_forms` | annexes and official forms |
| | `search_nts_publications` | NTS guidebooks |
| | `search_local_documents` | PDFs on your PC (`KOREAN_TAX_MCP_DOCS`) |

## Sources

| Source | Scope | Where from | Tools |
|---|---|---|---|
| Statutes (Acts, Decrees, Rules) | version in force, history, addenda, annexes and forms | law.go.kr Open API (per call) | `law_article`, `find_article`, `article_history`, `article_addenda`, `search_forms` |
| Administrative rules | notices, directives, e.g. Foreign Exchange Transactions Regulation | law.go.kr Open API | `law_article` |
| Rulings, court and tribunal decisions | summary search and full text | taxlaw.nts.go.kr | `search_tax_rulings`, `search_rulings_by_issue`, `get_tax_ruling`, `rulings_by_article` |
| Tax Tribunal decisions | national and local taxes | law.go.kr | `search_tribunal_decisions`, `get_tribunal_decision` |
| Basic rules, execution standards | full text of basic rules; item, page and link for execution standards | taxlaw.nts.go.kr | `basic_rules`, `execution_standards` |
| Tax treaties | 96 treaties (Korean and English), reduced rates | taxlaw.nts.go.kr | `tax_treaty`, `treaty_withholding_rates` |
| NTS publications | full-text search | taxlaw.nts.go.kr | `search_nts_publications` |
| NTS 2025 casebook of tax interpretations | 96 cases | bundled | `casebook_search` |
| OECD Transfer Pricing Guidelines 2022 | 1,391 paragraphs (English), crosswalk to Korean law | bundled | `oecd_tp_guidelines` |
| Timing rules | 169 rules on tax liability, income recognition, supply time, transfer and gift acquisition dates, local tax limitation start dates | bundled (checked against statutes) | `timing_rules` |
| Transfer pricing tables | methods, comparable selection criteria, 24-item local file outline, decisions on 10 issues | bundled | `transfer_pricing_guide`, `transfer_pricing_far`, `transfer_pricing_report`, `transfer_pricing_cases` |
| Tax crime rules | acts on or after 2016-01-01 — Punishment of Tax Offenses Act art. 3–22, Aggravated Punishment Act art. 8, 8-2, 16 | bundled (checked against the versions in force 2015-12-29, 2019-01-01, 2021-01-01 and the 2018 addenda) | `tax_crime_guide`, `tax_crime_procedure_guide` |
| Incentive requirement rules | R&D 2016–2026, employment 2018–2026, SME incentives | bundled (checked against each year's statute, addenda and rulings) | `rnd_credit_requirements_guide`, `employment_credit_requirements_guide`, `sme_tax_incentives_guide` |
| Tax type and income type rules | Income Tax Act, Inheritance and Gift Tax Act, VAT Act, Real Estate Real Name Act, 2016–2026 versions and addenda | bundled | `interest_income_guide`, `dividend_income_guide`, `wage_income_guide`, `business_income_guide`, `pension_income_guide`, `other_income_guide`, `retirement_income_guide`, `one_house_exemption_guide`, `family_business_succession_guide`, `vat_exempt_zero_rate_guide`, `nominee_trust_guide` |
| Residency rules | Income Tax Act art. 1-2, Decree arts. 2, 2-2, 3, treaty tie-breaker | bundled, treaties fetched | `residency_check`, `residency_report` |
| Permanent establishment rules | Corporate Tax Act art. 94 and 94-2, Income Tax Act art. 120, 2016–2026 | bundled | `permanent_establishment_guide` |
| Corporate residence, Korean-source income and substance-over-form rules | Corporate Tax Act art. 2 (art. 1 through 2018) and 93, Income Tax Act art. 119, Framework Act art. 14, LCITA art. 3 (art. 2-2 through 2020), 2016–2026 | bundled | `corporate_residence_guide`, `domestic_source_income_guide`, `substance_attribution_guide` |
| Your own documents | PDFs in a folder you set | local (`KOREAN_TAX_MCP_DOCS`) | `search_local_documents` |

Bundled tables return the statute version and the date they were checked. Re-check against the statute for your tax year with `law_article` (`as_of`).
