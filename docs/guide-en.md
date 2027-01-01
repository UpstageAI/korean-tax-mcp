# korean-tax-mcp guide

[README](https://github.com/UpstageAI/korean-tax-mcp/blob/main/README-EN.md) · [All tools](https://github.com/UpstageAI/korean-tax-mcp/blob/main/docs/tools-en.md) · [한국어](https://github.com/UpstageAI/korean-tax-mcp/blob/main/docs/guide.md)

## How it works

```mermaid
flowchart LR
  Q["AI question in English or Korean<br/>law, article, date, facts"]
  Q --> N["5 tools shown first<br/>find_tool to search or turn on a group<br/>new HTTP protocol: set groups at start"]
  N --> A["Statutes<br/>version in force, delegation<br/>addenda, annexes, admin rules"]
  N --> B["Rulings and cases<br/>rulings, court and tribunal decisions<br/>basic rules, execution standards"]
  N --> C["Base year<br/>bundle per tax type<br/>timing rules"]
  N --> D["17 requirement guides<br/>credits, incentives, income types<br/>one-house, succession, VAT exemption"]
  N --> E["Transfer pricing<br/>methods, FAR analysis<br/>local file outline, decisions, OECD"]
  N --> F["Foreign companies and expats<br/>96 treaties, withholding caps<br/>residency test, permanent establishment"]
  N --> G["Compare and verify<br/>statements, options, citations<br/>against the text"]
  A -.-> S1[("law.go.kr Open API")]
  B -.-> S2[("taxlaw.nts.go.kr")]
  B -.->|Tax Tribunal| S1
  C -.-> S1
  C -.-> S2
  F -.-> S2
  G -.-> S1
  D -.-> S3[("Built-in tables<br/>checked against statutes and addenda")]
  E -.-> S3
  F -.-> S3
  A --> R["Result, lang=en available<br/>text, in-force date, doc no., link<br/>requirements, judgment, limits"]
  B --> R
  C --> R
  D --> R
  E --> R
  F --> R
  G --> R
  R --> K["korean-tax-calc-mcp<br/>amounts and statutory forms"]
  R --> H["korean-report-hwpx<br/>review memo as HWPX"]
```

## How it works in detail

1. **Statutes** — give `law_article` a law name, an article and a base date (`as_of`) to look up the article. Without a date, today is used.
   - Delegated provisions (Act → Decree → Rule) come along with `with_delegation=True`.
   - Condition phrases in the text (‘only if’, ‘applies mutatis mutandis’ and the like) are excerpted as ‘읽기 주의’ (reading notes). When a long article is shortened, excerpts from the omitted part are kept first.
   - Addenda: give `law_article` an `as_of` and `with_addenda=True` to get the addenda of the same version and the application rules for that article. To compare addenda across several amendments, use `article_addenda`.
   - Annexes such as rate or useful-life tables: with a number such as '별표 1' (Annex 1) you get the annex text of that version; with '별표' alone you get the list of annexes. Names not found among statutes (administrative rules such as the Foreign Exchange Transactions Regulation or NTS notices) are looked up as administrative rules.
   - To see which version was checked and how far, read the fields that come with the result (verification scope, scope and the like).
2. **Rulings and cases** — searches the NTS system for rulings, court and tribunal decisions, basic rules and execution standards, with document numbers, links and full text. A question with several issues is searched issue by issue (`search_rulings_by_issue`). Tax Tribunal decisions come from law.go.kr (special administrative appeal decisions; `search_tribunal_decisions`, `get_tribunal_decision`, `LAW_OC` needed), and local-tax questions get them added in the same call. Wins and losses on the same issue can be compared (`compare_outcomes`), or matched against your facts (`compare_with_case`). Give `tax_appeal_path` the day a notice (or an appeal decision) was received and a base date, and it returns, for each appeal route, the governing articles, the last filing day and a status such as ‘기한 내’ (within the deadline) or ‘기한 지남’ (deadline passed) (national tax appeals to the Tax Tribunal and pre-assessment review, local tax objection authorities; weekends and 2026–2027 public holidays applied automatically). When the last day cannot be fixed, the decision and its reason appear in the status and reason fields of the result.
3. **Base year** — gathers the statute, basic rules and rulings for the base date of each tax type and flags changes against today's text (`research_issue`). If the statute cannot be fetched, it still returns the reason together with the basic rules, rulings and cases it did get. Timing rules (income recognition, VAT supply time) come first from the `timing_rules` table (169 rules).
4. **Requirement guides** — for rules whose conditions change by tax year or date of the act, returns the conditions checked against that year's statute and addenda: R&D tax credit (`rnd_credit_requirements_guide`, 2016–2026), employment credits (`employment_credit_requirements_guide`, 2018–2026), SME incentives (`sme_tax_incentives_guide`), seven income types (wage, interest, dividend, business, pension, other, retirement — `wage_income_guide` etc., 2016–2026), one-house CGT exemption (`one_house_exemption_guide`), family business succession (`family_business_succession_guide`), VAT exemption and zero rating (`vat_exempt_zero_rate_guide`), nominee-held property (`nominee_trust_guide`), tax crime provisions (`tax_crime_guide`), tax crime investigation procedure (`tax_crime_procedure_guide`) and tax audit procedure (`tax_audit_procedure_check`). Given a list of employees or costs, the credit guides judge each item. What could not be confirmed is listed under limits.
5. **Transfer pricing** — applicable rules and arm's-length methods (`transfer_pricing_guide`), functions-assets-risks analysis (`transfer_pricing_far`), the 24-item local file outline (`transfer_pricing_report`), decisions on 10 issues including comparable selection and independence (`transfer_pricing_cases`), an AI comparability review of each candidate comparable (`tp_comparability_review` — per case-law signal such as products, trade level and marketing: verdict, quoted evidence and layered sources (statute, NTS basic rules, OECD Guidelines, NTS practice guide, cases), then include / human review / exclude; people approve or amend) and OECD Guidelines paragraphs (`oecd_tp_guidelines`). Comparable screening thresholds come with their nature (statute, NTS basic rule, practice), source and date, in the calculator's input format. It does not compute or judge an arm's-length price.
6. **Treaties, residency and PE** — text of 96 tax treaties (Korean and English), reduced rates on dividends, interest and royalties, and a 3-step resident / non-resident test (`residency_check`). `permanent_establishment_guide` tests a Korean permanent establishment element by element under Corporate Tax Act Art. 94 and Income Tax Act Art. 120 (2016–2026).
7. **Compare and verify** — checks statements against the statute text word by word (`verify_statement`, `judge_options`) and checks that cited document numbers and articles exist (`verify_citations`).
   - `judge_options`: checks several statements against articles in one call. In the default mode, with `check_options=True` or the evaluation-only parameter `selected_answer`, each statement gets a verdict checked against the text, and when the sources point different ways both are shown as `상반 근거` (conflicting evidence) and the verdict stays ‘판단 불가’ (cannot decide). `mode="evidence"` gathers the source text for each statement without a verdict.
   - `verify_citations` uses the cited date to distinguish documents with the same number. Use `as_of` for statutes and `procedure_as_of` for procedural articles.
     If a single candidate has only a registration date, a later cited date gives “date mismatch”, an earlier year gives “cannot verify candidates”, and a date in the same year up to and including registration confirms only the document number.
   - `correction_claim_deadline` classifies the grounds for a correction claim and gives its filing deadline.

More example questions:

- *"Show recent rulings and cases that cite Corporate Tax Act Art. 52."* → `rulings_by_article`
- *"Gather the statute, basic rules and rulings on Corporate Tax Act Art. 52 for the 2019 business year."* → `research_issue`
- *"'Condolence gifts are deductible without receipts up to KRW 100,000 each' — does that match Decree Art. 41 as in force in 2026?"* → `verify_statement`
- *"An employee hired in 2021 at 31 served two years in the military. Does this employee count as a youth employee for the employment increase credit?"* → `employment_credit_requirements_guide`
- *"Show the addenda for the 2025 amendment of the integrated employment credit: from which hires does it apply?"* → `article_addenda`
- *"Show Corporate Tax Act Art. 52 as in force on 2024-12-31 together with the addenda of that version."* → `law_article` (`as_of`, `with_addenda=True`)
- *"I think I overpaid 2023 global income tax. By when can I file a correction claim?"* → `correction_claim_deadline`
- *"We got the tax audit advance notice 10 days before the audit started. Is the procedure valid?"* → `tax_audit_procedure_check`

## Using the three servers together

```mermaid
flowchart LR
  U["Tax question<br/>English or Korean"] --> L["korean-tax-mcp<br/>basis: statutes, rulings, treaties, requirements, PE"]
  U --> F["find_tool<br/>korean-tax-calc-mcp"]
  F -->|matching calculator| C
  F -.->|no calculator: ready statute lookup| L
  L -->|"qualifying amounts, treaty caps"| C["korean-tax-calc-mcp<br/>calculation, adjustments, statutory forms"]
  C -.->|"statute check pointers"| L
  C --> X["Review workbook"]
  L --> H["korean-report-hwpx<br/>review memo as HWPX"]
  C --> H
```

[korean-tax-calc-mcp](https://github.com/UpstageAI/korean-tax-calc-mcp) turns the statutes and rulings found here into computed amounts, limits and determinations and fills the statutory Excel forms (corporate tax forms, VAT return, withholding return and more, with a summary sheet). [korean-report-hwpx](https://github.com/UpstageAI/korean-report-hwpx) turns the findings into an agency-format review memo or report in HWPX (Hangul). With all of them installed, "find the basis → compute → fill the form" runs in one conversation. This server alone is enough for statutes and cases.

## For foreign companies, expats and Korean subsidiaries

If you are a foreign parent company with a Korean subsidiary, a Korean company paying foreign suppliers, an expat working in Korea, or an adviser to any of them, these tools cover the cross-border questions. All of them take `lang="en"`.

| Question | Tool |
|---|---|
| Am I (or my seconded employee) a Korean tax resident? Which country wins under the treaty tie-breaker? | `residency_check` (rules, no key), then `residency_report` for a written review |
| Does a foreign company or non-resident have a permanent establishment in Korea under domestic law? | `permanent_establishment_guide` (Corporate Tax Act Art. 94 and 94-2, Income Tax Act Art. 120, by year 2016–2026), then `tax_treaty` for the treaty PE article |
| Is a foreign-incorporated company a Korean corporation, is an outbound payment Korean-source income, and who is the taxpayer when the named holder differs from the real one? | `corporate_residence_guide` (Corporate Tax Act Art. 2; Art. 1 through 2018) → `domestic_source_income_guide` (Corporate Tax Act Art. 93, Income Tax Act Art. 119) → `substance_attribution_guide` (Framework Act on National Taxes Art. 14, LCITA Art. 3; Art. 2-2 through 2020) |
| What does the Korea–X treaty say on residence, business profits, permanent establishment, etc.? | `tax_treaty` — 96 treaties, official English text where available |
| What is the treaty cap on dividends, interest or royalties paid to country X, and does it include local income tax? | `treaty_withholding_rates` — each rate with its own clause, shareholding condition, and the PE, related-party, source-rule and benefit-limitation clauses |
| What rate applies to royalties (patent, know-how, trademark, copyright, software) paid to a foreign company, and what is the procedure? | `royalty_withholding_guide` — element-by-element judgment (characterization → Korean source → rate → procedure → gross-up → transfer pricing) and a decision path to 0, 10, 15 or 20 percent; compute the tax with `nonresident_withholding` in the calculation MCP |
| What rate applies to interest paid to a foreign company, and how do the application, timing and net-of-tax clause work? | `interest_withholding_guide` — characterization (a guarantee fee is not interest) → Korean source → rate (14 or 20 percent) → treaty cap and local income tax → beneficial owner, application (before payment, three years), timing (accrued, capitalized) → gross-up → thin capitalization and arm's length interest, with calculator arguments |
| Which transfer pricing rule and method applies to an intercompany transaction? How do I write the Local File? | `transfer_pricing_guide`, `transfer_pricing_far`, `transfer_pricing_report`, `transfer_pricing_cases`, `oecd_tp_guidelines`, `tp_comparability_review` → Korean comparable candidates, profile comparison and the arm's length range in the calculator: `kr_comparable_candidates`, `kr_comparable_profile_compare`, `tp_comparable_screen`, `arm_length_range` |
| What do the NTS guidebooks say? | `search_nts_publications` — full text of NTS publications, including the 2026 tax guidebook for companies expanding overseas (해외진출기업을 위한 세무 가이드북), the tax guide for foreign corporations and foreign-invested companies (외국법인 및 외국인투자기업 납세안내) and the year-end tax settlement guide for foreigners |
| Flat tax rate for foreign employees, overseas work allowance, dividend and interest withholding, VAT zero-rating for services to foreign businesses | `wage_income_guide`, `dividend_income_guide`, `interest_income_guide`, `vat_exempt_zero_rate_guide` |
| How has the NTS ruled on this cross-border issue? | `search_tax_rulings` with `tax="국조"` (international tax), then `get_tax_ruling` |

Example questions:

- *"What is the treaty withholding rate on royalties a Korean subsidiary pays to its US parent? Quote the clause and tell me whether local income tax is on top (lang=en)."*
- *"A US citizen is seconded to our Seoul subsidiary for two years and keeps a home in the US. Is this employee a Korean tax resident for 2026, and how does the Korea–US treaty tie-breaker apply?"*
- *"Search the NTS publications for what the 2026 overseas-expansion tax guidebook says about reporting overseas subsidiaries."*

For the numbers — withholding tax on payments to non-residents (`nonresident_withholding`), VAT reverse charge on services from foreign suppliers (`vat_reverse_charge`), expat cost recharges (`expat_cost_recharge`), dividends from foreign subsidiaries (`foreign_subsidiary_dividend`), the flat tax for foreign workers (`foreign_worker_flat_tax`), the foreign expert reduction (`foreign_expert_income_reduction`), branch profits tax (`branch_profits_tax`), non-resident capital gains withholding (`nonresident_capital_gains_withholding`), non-resident inheritance and gift tax (`nonresident_inheritance_gift`), exit tax on emigration (`emigration_exit_tax`), foreign tax credits and CFC rules — install the companion [korean-tax-calc-mcp](https://github.com/UpstageAI/korean-tax-calc-mcp). Worked examples with real calls and results: [use cases](https://upstageai.github.io/korean-tax-mcp/use-cases/).

## English output

Every tool takes `lang="en"`:

- English field names and labels (`doc_no`, `summary`, `effective_date`, …)
- Tax treaties: official English text
- Statutes: official English translation from the Korea Legislation Research Institute (not legally binding; the Korean text prevails). Requires your `LAW_OC` key to be approved for English laws (open.law.go.kr → OPEN API → 영문법령)
- Rulings, decisions, basic rules: originals are Korean only. By default they are returned in Korean with a `host_ai_translate` instruction so your AI translates them (nothing sent to Upstage). Optionally, with `UPSTAGE_API_KEY`, titles and summaries are machine-translated by Upstage Solar (originals kept in `*_ko`); full texts stay Korean

Ask your agent in English, e.g. *"Find recent NTS rulings on deemed interest for loans to related parties (lang=en)"* or *"Show the dividend article of the Korea–US tax treaty in English."*

## For agent developers

- Tool names are English, and every tool description starts with a one-line English summary followed by the Korean description. A question → tool table is in [llms.txt](https://github.com/UpstageAI/korean-tax-mcp/blob/main/llms.txt).
- If you build an agent with Anthropic's BM25 tool search (`tool_search_tool_bm25_20251119`), it does not match Hangul queries — search with English keywords (tool descriptions start with English) or use the regex tool search (`tool_search_tool_regex_20251119`), which matches Korean terms. Verified 2026-11-14: Korean words present verbatim in the descriptions returned 0 results; English keywords matched.

## Recommended system prompt

Five rules that tell the AI when to call the tools and when to trust their answers. The server instructions carry the same rules, but some clients weight them lightly or ignore them. Adding the block below to your system prompt (Claude Desktop project instructions, Claude Code `CLAUDE.md`, or other custom instructions) makes the AI follow them more closely.

```text
When answering Korean tax questions, use korean-tax-mcp and korean-tax-calc-mcp as follows.
1. For every amount and every judgment, first check whether a tool exists. If you do not know the name, use find_tool (korean-tax-calc-mcp); for timing of income or supply, check timing_rules first.
2. If a tool exists, call it before calculating by hand.
3. If the tool result differs from your own calculation, do not pick one right away. Recheck the inputs, open the deciding provision with law_article, and match its requirements to the facts one by one.
4. If no provision shows the tool is wrong, use the tool result. If you use a different value, state the reason (input error or article number) in one line.
5. If two values come out (before/after apportionment, total vs. taxable part, etc.), answer only the one the question asks for.
```

## Authorship (Solar Pro 4, Claude, Codex), review (Codex, Claude) and evaluation

**Authorship notice**

- Code: the first releases (0.1.0–0.6.0) were written with Anthropic Claude. From 0.7.0 to 0.12.16 (October–November 2026), Upstage Solar Pro 4 (Solar Code CLI) wrote the feature skeletons and Claude fixed and tested them. Since then Claude and OpenAI Codex write new tools, fixes and cleanups.
- Solar Pro 4 today: it no longer writes code; it is used for verification. In the evaluation below, Solar Pro 4 answers tax questions using only these servers' tools, which checks that the tools return the right evidence. As an optional feature (`UPSTAGE_API_KEY`) it also writes fact comparisons, outcome summaries, English translations and residency reports.
- Code review: a model other than the one that wrote the change reviews it. OpenAI Codex does this; when Codex wrote the change or is unavailable, a Claude model other than the author reviews it in a fresh session. Google Antigravity also reviewed in December 2026. Until November 2026, CodeSolar, a Solar Pro 4-based PR review tool (since discontinued), did the review.
- Merge conditions: the review passes and the full test suite passes. Changes that should not alter behavior are merged only when tool output matches the previous version.
- Answer keys and sources: test answers and result citations come from the original texts of Korean statutes (in-force versions and addenda) from the Ministry of Government Legislation, and from National Tax Service rulings and Tax Tribunal decisions.
- Per-version changes are in the [CHANGELOG](https://github.com/UpstageAI/korean-tax-mcp/blob/main/CHANGELOG.md).

**Evaluation:** an end-to-end evaluation in which Solar Pro 4 uses these MCP servers as tools to answer Korean tax questions is in the `eval/` folder. Per-tool accuracy is measured in `bench/`.

## Notes

- Rulings and court decisions reflect the law at the time they were issued. Check the article in force for your tax year with `law_article` (`as_of`).
- NTS public lookups are cached for one day and spaced 0.5 seconds apart. Execution standards are given as item, page and link only.
- When the public services (law.go.kr, taxlaw.nts.go.kr) are slow or under maintenance, the affected tools return an error.
- The appeal and tax audit procedure guides are checked against versions and addenda up to a point set in the tool. For later dates up to today, they answer with the same rules only when the law.go.kr history shows no new version, and add `edition_history_recheck` to the result (needs `LAW_OC`). If no last day or decision comes back, read the status and reason fields of the result and check the article for that date (`as_of` of `law_article`) and its addenda yourself.
- The timing rules table (`timing_rules`) follows the versions checked when the table was compiled, listed in the result under `확인 시행본` (`verified_versions`). For cases that may involve a recent amendment, check the article with `law_article`.
