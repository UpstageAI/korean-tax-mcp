# korean-tax-mcp — Korea Tax Law MCP

<!-- mcp-name: io.github.UpstageAI/korean-tax-mcp -->

[![PyPI](https://img.shields.io/pypi/v/korean-tax-mcp)](https://pypi.org/project/korean-tax-mcp/) [![MCP Registry](https://img.shields.io/badge/MCP%20Registry-korean--tax--mcp-blue)](https://registry.modelcontextprotocol.io/v0/servers?search=korean-tax-mcp) [![License: MIT](https://img.shields.io/badge/License-MIT-green.svg)](https://github.com/UpstageAI/korean-tax-mcp/blob/main/LICENSE) [![Built with Upstage Solar Pro 4](https://img.shields.io/badge/Built%20with-Upstage%20Solar%20Pro%204-7A3FF2)](https://www.upstage.ai/) · [한국어](https://github.com/UpstageAI/korean-tax-mcp/blob/main/README.md)

**Korea (South Korea) tax law for AI agents.** Ask a Korean tax question and this MCP server returns **the statute as in force on the relevant date, NTS rulings, court cases and Tax Tribunal decisions, with document numbers and links** (full profile: 77 tools — 76 read-only; `build_tax_memo` alone writes one Word file. These are task tools; the full list also includes the read-only `find_tool`). It covers addenda and annexes, NTS basic rules and execution standards, 96 tax treaties and treaty withholding rates, a 3-step residency test, a permanent establishment (PE) test, transfer pricing, and 17 requirement guides whose conditions change by tax year (tax credits and incentives, income types, one-house exemption, family business succession, VAT exemption, nominee property, tax crimes). Every tool takes `lang="en"`. Amounts and statutory forms come from the companion server [korean-tax-calc-mcp](https://github.com/UpstageAI/korean-tax-calc-mcp).

![Demo: facts in → issue-by-issue legal analysis (related party, company-house exception, denial of unfair transactions) → similar Tax Tribunal decisions → draft review memo (HWPX)](https://raw.githubusercontent.com/UpstageAI/korean-tax-mcp/main/docs/demo.gif)

<sub>Video: Claude app (Cowork) + this server + [korean-report-hwpx](https://github.com/UpstageAI/korean-report-hwpx). A "company-provided house for the CEO" case (based on Tax Tribunal decision 조심2017부0367, with company names and figures changed) is analysed requirement by requirement, similar tribunal decisions are attached, and a draft review memo is produced (published 2026-11-08).</sub>

> Not tax advice. Results show sources and computations for review; confirm filings and appeals with a tax professional. AI-generated parts are marked — [full notices](#disclaimer-and-ai-notice).

Stuck, or missing something you need? [Open a GitHub issue](https://github.com/UpstageAI/korean-tax-mcp/issues/new/choose) (do not include personal data or API keys).

## Install

```bash
claude mcp add korean-tax -- uvx korean-tax-mcp
```

```json
{
  "mcpServers": {
    "korean-tax": {
      "command": "uvx",
      "args": ["korean-tax-mcp"],
      "env": { "LAW_OC": "optional", "UPSTAGE_API_KEY": "optional" }
    },
    "korean-tax-calc": { "command": "uvx", "args": ["korean-tax-calc-mcp"] },
    "korean-report-hwpx": { "command": "uvx", "args": ["korean-report-hwpx"] }
  }
}
```

Most tools work without any key. Only statute lookups and Tax Tribunal decisions need `LAW_OC` (free, [open.law.go.kr](https://open.law.go.kr)). The last two entries (calculator and document companions) are optional.

- The default transport is stdio. To serve over HTTP, run `korean-tax-mcp --http` (default `127.0.0.1:8000`, path `/mcp`; change with `--host` and `--port`).
- To listen on an address other than this machine, `KOREAN_TAX_MCP_HTTP_TOKEN` and `KOREAN_TAX_MCP_HTTP_HOSTS` are required. Saving Word files (`build_tax_memo`) is not available in HTTP mode.
- A new connection lists the statute tools (`find_article`, `law_article`), the ruling tools (`search_tax_rulings`, `get_tax_ruling`) and `find_tool`. Find other tools with `find_tool(query="addenda")`. Over stdio, or HTTP with the older protocol, open a group with `find_tool(group="history")`, then refresh the tool list to add its tools. Over HTTP with the new protocol (2026-07-28), groups cannot be opened during a conversation, so choose them in the [startup setting](#tool-groups-turn-on-only-what-you-need). Pass the relevant date (YYYYMMDD) as `as_of` when reading a statute.
- To start with the full list, add `--tool-profile full` to the server arguments or set `"KOREAN_TAX_MCP_TOOL_PROFILE": "full"` in its `env`, then reconnect.
- `find_tool()` returns the group names, and `find_tool(group=...)` returns the tools visible after opening it. If a group cannot be opened, the error message gives the reason.

### Tool groups: turn on only what you need

A longer tool list gives the AI more to read on every request. Start with the five tools shown first and turn on only the groups you need.

| Group name | Tools in it |
|---|---|
| `statutes` | statute lookup, search and research by date |
| `history` | amendment history, addenda and application rules |
| `rulings` | cases, rulings, basic rules, execution standards |
| `procedure` | appeals, correction claims, tax audits, tax crime procedure |
| `local_tax` | local tax objections, tribunal decisions, heavier acquisition tax, relief, resident tax, corporate local income tax |
| `income` | income types and taxation requirements |
| `property` | home transfers, family business succession, nominee-held property |
| `business` | SME incentives, R&D and employment credits, VAT |
| `international` | international tax, residency, tax treaties, withholding |
| `transfer_pricing` | transfer pricing, arm's length price, OECD Guidelines |
| `verification` | statement and citation checks |
| `documents` | forms, NTS publications, document search, memo writing |

- **Turn on during a conversation** (stdio, or HTTP with the older protocol): call `find_tool(group="group name")`, then refresh the tool list. Each group is added to the first five tools and to any groups already on, for that connection only.
- **Turn off** (stdio, or HTTP with the older protocol): `find_tool(group="default")` goes back to the first five tools. A single group cannot be turned off by itself, so go back and turn on the ones you still need.
- **Turn on at startup**: put group names in the `--tool-profile` argument or in `KOREAN_TAX_MCP_TOOL_GROUPS` under `env`. Separate several names with commas.
- **HTTP with the new protocol (2026-07-28)**: no connection state is kept between requests, so groups cannot be turned on during a conversation. The same five tools are shown first. If you need more, start the server with group names in the startup setting above, or with `full` to show every tool. Tools missing from the list can still be found with `find_tool(query=...)` and called by name.
- **With the companion server**: korean-tax-calc-mcp has different group names, and its groups do not add up: the last one turned on replaces the one before. Do not give both servers the same group setting. This server does not start if a group name is unknown.
- **Tool limit**: turning on `full` in both servers gives more than 256 tools. Models that accept at most 256 tools per request, such as Solar, may reject the request, so turn on only the groups you need.

The groups in the "All tools" table below are for description only and differ from the group names here.

## How it works

```mermaid
flowchart LR
  Q["AI question in English or Korean<br/>law, article, date, facts"]
  Q --> A["Statutes<br/>version in force, delegation<br/>addenda, annexes, admin rules"]
  Q --> B["Rulings and cases<br/>rulings, court and tribunal decisions<br/>basic rules, execution standards"]
  Q --> C["Base year<br/>bundle per tax type<br/>timing rules"]
  Q --> D["17 requirement guides<br/>credits, incentives, income types<br/>one-house, succession, VAT exemption"]
  Q --> E["Transfer pricing<br/>methods, FAR analysis<br/>local file outline, decisions, OECD"]
  Q --> F["Foreign companies and expats<br/>96 treaties, withholding caps<br/>residency test, permanent establishment"]
  Q --> G["Compare and verify<br/>statements, options, citations<br/>against the text"]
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

Judgment and conclusions stay with your AI and a professional. This server fetches the sources.

## Try asking

| Question | Tool |
|---|---|
| *"Show Corporate Tax Act Enforcement Rule Art. 43 as in force on 2023-12-31."* | `law_article` (`as_of`) |
| *"Find rulings and cases on two issues separately: deemed interest on loans to related parties, and non-deductible interest on non-business assets."* | `search_rulings_by_issue` → `get_tax_ruling` |
| *"Tax Tribunal decisions on recapture of an acquisition tax reduction."* | `search_tribunal_decisions` → `get_tribunal_decision` |
| *"I received a Seoul acquisition tax notice on 2026-11-03. Where and by when do I file an objection?"* | `tax_appeal_path` (`tax_system="지방세"`) |
| *"Is a second home in a regulated area taxed at the heavier acquisition tax rate? What about first-home relief?"* | `acquisition_surcharge_guide`, `local_tax_relief_guide` |
| *"Our company has only a dedicated R&D department. Do the CEO's 2024 wages qualify for the R&D tax credit?"* | `rnd_credit_requirements_guide` |
| *"A US citizen CEO spent 200 days in Korea last year; family stays in the US. Is the CEO a Korean tax resident?"* | `residency_check` → `residency_report` |
| *"Our US engineers will install equipment at a Korean plant for 7 months. Does that create a permanent establishment?"* | `permanent_establishment_guide` → `tax_treaty` |
| *"The company is incorporated in Hong Kong, but the board and the CEO sit in Seoul. Is it taxed as a Korean corporation?"* | `corporate_residence_guide` → `substance_attribution_guide` |
| *"A case with foreign accounts and a shell company — where do I start, and which filings were missed?"* | `offshore_case_guide` |
| *"Can I apply the treaty rate to a dividend paid through a foreign fund?"* | `treaty_benefit_guide` → `treaty_withholding_rates` |
| *"What is the treaty cap on royalties a Korean subsidiary pays to its US parent? Quote the clause."* | `treaty_withholding_rates` |
| *"Turn the sources and numbers we found into a tax memo (Word)."* | `tax_memo_guide` → statute, treaty and calculator tools → `build_tax_memo` |
| *"We pay patent royalties to our US parent and the patent is not registered in Korea. What rate do we withhold, and when must the reduced-rate application be received?"* | `royalty_withholding_guide` → `treaty_withholding_rates` |
| *"We pay interest on a loan from our overseas parent. The reduced-rate application is three years old — can we still use the treaty rate? Do we withhold on accrued interest now?"* | `interest_withholding_guide` → `treaty_withholding_rates` |
| *"Which transfer pricing method applies to sales to our US distributor? Show decisions too."* | `transfer_pricing_guide` → `transfer_pricing_cases` |

After reading an article, use `law_article(with_delegation=True)` to check its delegated provisions. Use `article_addenda` with the event date (`event_date`) to check application and transitional rules, then `rulings_by_article` to find rulings and decisions on that article.

**Links** — [Korean README](https://github.com/UpstageAI/korean-tax-mcp/blob/main/README.md) · [Site](https://upstageai.github.io/korean-tax-mcp/) · [Use cases for foreign companies and expats](https://upstageai.github.io/korean-tax-mcp/use-cases/) · [llms.txt](https://github.com/UpstageAI/korean-tax-mcp/blob/main/llms.txt) · [CHANGELOG](https://github.com/UpstageAI/korean-tax-mcp/blob/main/CHANGELOG.md) · companions [korean-tax-calc-mcp](https://github.com/UpstageAI/korean-tax-calc-mcp) (calculation) · [korean-report-hwpx](https://github.com/UpstageAI/korean-report-hwpx) (HWPX documents)

---

<details>
<summary><b>How it works in detail</b></summary>

1. **Statutes** — give `law_article` a law name, an article and a base date (`as_of`) to look up the article. Without a date, today is used.
   - Delegated provisions (Act → Decree → Rule) come along with `with_delegation=True`.
   - Condition phrases in the text (‘only if’, ‘applies mutatis mutandis’ and the like) are excerpted as ‘읽기 주의’ (reading notes). When a long article is shortened, excerpts from the omitted part are kept first.
   - Addenda: give `law_article` an `as_of` and `with_addenda=True` to get the addenda of the same version and the application rules for that article. To compare addenda across several amendments, use `article_addenda`.
   - Annexes such as rate or useful-life tables: with a number such as '별표 1' (Annex 1) you get the annex text of that version; with '별표' alone you get the list of annexes. Names not found among statutes (administrative rules such as the Foreign Exchange Transactions Regulation or NTS notices) are looked up as administrative rules.
   - To see which version was checked and how far, read the fields that come with the result (verification scope, scope and the like).
2. **Rulings and cases** — searches the NTS system for rulings, court and tribunal decisions, basic rules and execution standards, with document numbers, links and full text. A question with several issues is searched issue by issue (`search_rulings_by_issue`). Tax Tribunal decisions come from law.go.kr (special administrative appeal decisions; `search_tribunal_decisions`, `get_tribunal_decision`, `LAW_OC` needed), and local-tax questions get them added in the same call. Wins and losses on the same issue can be compared (`compare_outcomes`), or matched against your facts (`compare_with_case`). Give `tax_appeal_path` the day a notice (or an appeal decision) was received and a base date, and it returns, for each appeal route, the governing articles, the last filing day and a status such as ‘기한 내’ (within the deadline) or ‘기한 지남’ (deadline passed) (national tax appeals to the Tax Tribunal and pre-assessment review, local tax objection authorities; weekends and 2026–2027 public holidays applied automatically). When the last day cannot be fixed, the decision and its reason appear in the status and reason fields of the result.
3. **Base year** — gathers the statute, basic rules and rulings for the base date of each tax type and flags changes against today's text (`research_issue`). If the statute cannot be fetched, it still returns the reason together with the basic rules, rulings and cases it did get. Timing rules (income recognition, VAT supply time) come first from the `timing_rules` table (90 rules).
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

</details>

<details>
<summary><b>Using the three servers together</b></summary>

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

</details>

<details>
<summary><b>For foreign companies, expats and Korean subsidiaries</b></summary>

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

</details>

<details>
<summary><b>English output</b></summary>

Every tool takes `lang="en"`:

- English field names and labels (`doc_no`, `summary`, `effective_date`, …)
- Tax treaties: official English text
- Statutes: official English translation from the Korea Legislation Research Institute (not legally binding; the Korean text prevails). Requires your `LAW_OC` key to be approved for English laws (open.law.go.kr → OPEN API → 영문법령)
- Rulings, decisions, basic rules: originals are Korean only. By default they are returned in Korean with a `host_ai_translate` instruction so your AI translates them (nothing sent to Upstage). Optionally, with `UPSTAGE_API_KEY`, titles and summaries are machine-translated by Upstage Solar (originals kept in `*_ko`); full texts stay Korean

Ask your agent in English, e.g. *"Find recent NTS rulings on deemed interest for loans to related parties (lang=en)"* or *"Show the dividend article of the Korea–US tax treaty in English."*

</details>

<details>
<summary><b>For agent developers</b></summary>

- Tool names are English, and every tool description starts with a one-line English summary followed by the Korean description. A question → tool table is in [llms.txt](https://github.com/UpstageAI/korean-tax-mcp/blob/main/llms.txt).
- If you build an agent with Anthropic's BM25 tool search (`tool_search_tool_bm25_20251119`), it does not match Hangul queries — search with English keywords (tool descriptions start with English) or use the regex tool search (`tool_search_tool_regex_20251119`), which matches Korean terms. Verified 2026-11-14: Korean words present verbatim in the descriptions returned 0 results; English keywords matched.

</details>

<details>
<summary><b>All tools (77)</b></summary>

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

</details>

<details>
<summary><b>Sources</b></summary>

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
| Timing rules | 168 rules on tax liability, income recognition, supply time, transfer and gift acquisition dates, local tax limitation start dates | bundled (checked against statutes) | `timing_rules` |
| Transfer pricing tables | methods, comparable selection criteria, 24-item local file outline, decisions on 10 issues | bundled | `transfer_pricing_guide`, `transfer_pricing_far`, `transfer_pricing_report`, `transfer_pricing_cases` |
| Tax crime rules | acts on or after 2016-01-01 — Punishment of Tax Offenses Act art. 3–22, Aggravated Punishment Act art. 8, 8-2, 16 | bundled (checked against the versions in force 2015-12-29, 2019-01-01, 2021-01-01 and the 2018 addenda) | `tax_crime_guide`, `tax_crime_procedure_guide` |
| Incentive requirement rules | R&D 2016–2026, employment 2018–2026, SME incentives | bundled (checked against each year's statute, addenda and rulings) | `rnd_credit_requirements_guide`, `employment_credit_requirements_guide`, `sme_tax_incentives_guide` |
| Tax type and income type rules | Income Tax Act, Inheritance and Gift Tax Act, VAT Act, Real Estate Real Name Act, 2016–2026 versions and addenda | bundled | `interest_income_guide`, `dividend_income_guide`, `wage_income_guide`, `business_income_guide`, `pension_income_guide`, `other_income_guide`, `retirement_income_guide`, `one_house_exemption_guide`, `family_business_succession_guide`, `vat_exempt_zero_rate_guide`, `nominee_trust_guide` |
| Residency rules | Income Tax Act art. 1-2, Decree arts. 2, 2-2, 3, treaty tie-breaker | bundled, treaties fetched | `residency_check`, `residency_report` |
| Permanent establishment rules | Corporate Tax Act art. 94 and 94-2, Income Tax Act art. 120, 2016–2026 | bundled | `permanent_establishment_guide` |
| Corporate residence, Korean-source income and substance-over-form rules | Corporate Tax Act art. 2 (art. 1 through 2018) and 93, Income Tax Act art. 119, Framework Act art. 14, LCITA art. 3 (art. 2-2 through 2020), 2016–2026 | bundled | `corporate_residence_guide`, `domestic_source_income_guide`, `substance_attribution_guide` |
| Your own documents | PDFs in a folder you set | local (`KOREAN_TAX_MCP_DOCS`) | `search_local_documents` |

Bundled tables return the statute version and the date they were checked. Re-check against the statute for your tax year with `law_article` (`as_of`).

</details>

<details>
<summary><b>Keys and data transmission</b></summary>

| Key | Used for |
|---|---|
| none | rulings, basic rules, standards, casebook, treaties, forms, publications, outcome comparison, requirement guides, transfer pricing, residency and PE tests |
| `LAW_OC` (free, [open.law.go.kr](https://open.law.go.kr)) | statute lookup, find, history, addenda, Tax Tribunal decisions, base-year bundle, statement comparison, citation check (statutes) |
| `UPSTAGE_API_KEY` (optional) | Solar does fact comparison, outcome summaries, translation and the residency report; otherwise your AI does |
| `KOREAN_TAX_MCP_SOLAR_BASE_URL` (optional) | in-house Solar on a closed network; set `KOREAN_TAX_MCP_SOLAR_KEY` (in-house key) and `KOREAN_TAX_MCP_MODEL` (model name) if needed |
| `KOREAN_TAX_MCP_DOCS` (optional) | PDF folder searched by `search_local_documents` |
| `KOREAN_TAX_MCP_WORK_DIR` (optional) | folder where `build_tax_memo` saves Word files (default `~/korean-tax-mcp`; `output_dir` must stay inside it) |
| `KOREAN_TAX_MCP_HTTP_TOKEN`, `KOREAN_TAX_MCP_HTTP_HOSTS` (HTTP mode) | required when listening on an address other than this machine — access token and allowed hosts; `KOREAN_TAX_MCP_HTTP_ORIGINS` to allow browser origins |
| `KOREAN_TAX_MCP_CACHE_TTL` (optional) | statute and NTS cache lifetime in seconds (default 86400). The legacy `KTM_CACHE_TTL` alone applies only to statutes |
| `KOREAN_TAX_MCP_TODAY` (optional) | fixes the 'today' used when `as_of` is omitted (`YYYYMMDD` or `YYYY-MM-DD`; blank means today in Korea), to reproduce and compare results for the same date |
| `KOREAN_TAX_MCP_TOOL_GROUPS`, `KOREAN_TAX_MCP_TOOL_PROFILE` (optional) | tools shown at startup; separate several groups with commas. Precedence is `--tool-profile`, then groups, then profile |

Legacy names (`KTM_…`, `KTCM_TOOL_GROUPS`, and `KTCM_TOOL_PROFILE`) remain supported throughout 1.x. The new name takes precedence when both are set.

- **Data transmission** — By default the server calls only the public APIs of the Ministry of Government Legislation and the National Tax Service, and AI judgment, summaries, translation and the residency report are done by your own AI — nothing is sent to Upstage. Optional: when `UPSTAGE_API_KEY` is set, Solar performs the comparison, summary, translation and report, and then the input is sent to the Upstage API (api.upstage.ai) — **do not enter personal or other sensitive data**. In air-gapped environments, set `KOREAN_TAX_MCP_SOLAR_BASE_URL` to an in-house Solar to avoid any external transmission.

</details>

<details>
<summary><b>Recommended system prompt</b></summary>

Five rules that tell the AI when to call the tools and when to trust their answers. The server instructions carry the same rules, but some clients weight them lightly or ignore them. Adding the block below to your system prompt (Claude Desktop project instructions, Claude Code `CLAUDE.md`, or other custom instructions) makes the AI follow them more closely.

```text
When answering Korean tax questions, use korean-tax-mcp and korean-tax-calc-mcp as follows.
1. For every amount and every judgment, first check whether a tool exists. If you do not know the name, use find_tool (korean-tax-calc-mcp); for timing of income or supply, check timing_rules first.
2. If a tool exists, call it before calculating by hand.
3. If the tool result differs from your own calculation, do not pick one right away. Recheck the inputs, open the deciding provision with law_article, and match its requirements to the facts one by one.
4. If no provision shows the tool is wrong, use the tool result. If you use a different value, state the reason (input error or article number) in one line.
5. If two values come out (before/after apportionment, total vs. taxable part, etc.), answer only the one the question asks for.
```

</details>

<details>
<summary><b>Authorship (Solar Pro 4, Claude, Codex), review (Antigravity, Claude) and evaluation</b></summary>

**Authorship notice**

- Code: Anthropic Claude and OpenAI Codex write new tools, fixes and cleanups on top of the original skeleton written by Upstage Solar Pro 4.
- Code review: a model other than the one that wrote the change reviews it. Google Antigravity does this; when Antigravity is unavailable, a different Claude model than the author reviews it in a fresh session. Earlier versions were reviewed by CodeSolar (service since discontinued).
- Merge conditions: the review passes and the full test suite passes. Changes that should not alter behavior are merged only when tool output matches the previous version.
- Answer keys and sources: test answers and result citations come from the original texts of Korean statutes (in-force versions and addenda) from the Ministry of Government Legislation, and from National Tax Service rulings and Tax Tribunal decisions.
- Per-version changes are in the [CHANGELOG](https://github.com/UpstageAI/korean-tax-mcp/blob/main/CHANGELOG.md).

**Evaluation:** an end-to-end evaluation in which Solar Pro 4 uses these MCP servers as tools to answer Korean tax questions is in the `eval/` folder. Per-tool accuracy is measured in `bench/`.

</details>

<details>
<summary><b>Notes</b></summary>

- Rulings and court decisions reflect the law at the time they were issued. Check the article in force for your tax year with `law_article` (`as_of`).
- NTS public lookups are cached for one day and spaced 0.5 seconds apart. Execution standards are given as item, page and link only.
- When the public services (law.go.kr, taxlaw.nts.go.kr) are slow or under maintenance, the affected tools return an error.
- The appeal and tax audit procedure guides are checked against versions and addenda up to a point set in the tool. For later dates up to today, they answer with the same rules only when the law.go.kr history shows no new version, and add `edition_history_recheck` to the result (needs `LAW_OC`). If no last day or decision comes back, read the status and reason fields of the result and check the article for that date (`as_of` of `law_article`) and its addenda yourself.
- The timing rules table (`timing_rules`) follows the versions checked when the table was compiled, listed in the result under `확인 시행본` (`verified_versions`). For cases that may involve a recent amendment, check the article with `law_article`.

</details>

<details>
<summary><b>Disclaimer and AI notice (full text)</b></summary>

### Disclaimer and AI notice

**Disclaimer** — Results from this tool are **not tax advice**. They are reference material that finds and shows tax-law sources. For actual filing, tax audits, or appeals, consult a qualified professional (tax accountant, CPA, or attorney). Verify rulings, decisions, and statutes by following the original source links.

This tool does not perform **tax agent services under Article 2 of the Certified Tax Accountant Act** (preparing tax adjustment statements, representing filings or appeals, tax consultation); only certified tax accountants and registered CPAs or attorneys may do so (Article 20). It is software that finds and shows public statutes, rulings and decisions. The demo's "company-provided house for the CEO" review shows retrieval and organisation only — it does not judge facts or propose a response strategy. Please confirm the facts and your response together with a tax professional (tax accountant, CPA or attorney).

**AI use notice**

- **Lookups, searches and rule-based determinations** (`search_tax_rulings`, `get_tax_ruling`, `law_article`, `residency_check`, requirement guides, `permanent_establishment_guide`, etc.) are performed by code — no generative AI is involved.
- **Results written by generative AI**: fact comparison (`compare_with_case`), win/loss summary (`compare_outcomes` with `explain=True`), English translation (`lang="en"`), and the residence review report (`residency_report`) are written by generative AI (default: your own AI; optional: Upstage Solar Pro 4).
- When Solar writes a result (`mode: "solar_cloud"` or `"solar_onprem"`), the result includes an `AI 생성 표시` field, in line with Article 31 of the Basic Act on the Development and Trustworthy Use of Artificial Intelligence.
- When your own AI judges (`mode: "host_ai"`), no AI generation marker is added to the result; instead the instruction text includes "표시하세요" (mark it as AI-generated when presenting to the user). The actual marking is performed by your AI tool.

</details>

---

Sources: NTS Tax Law Information System (taxlaw.nts.go.kr) · Ministry of Government Legislation, National Law Information Open API · NTS "2025 Casebook of Tax Interpretations" · OECD "Transfer Pricing Guidelines for Multinational Enterprises and Tax Administrations 2022"

MIT © 2026 Upstage · Created by Mia (Seungmi Yoon)

Maintainer / Contact: Seungmi Yoon (Upstage) · seungmi.yoon@upstage.ai — bug reports and feature requests via GitHub Issues, business inquiries by email
