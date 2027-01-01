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

Connect with the default settings. Your AI finds and calls the tools it needs with `find_tool`.

## How it works

Judgment and conclusions stay with your AI and a professional. This server fetches the sources.

```mermaid
flowchart LR
  Q["AI question in English or Korean<br/>law, article, date, facts"]
  Q --> N["5 tools shown first<br/>your AI finds the rest with find_tool"]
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

Step-by-step details are in the [guide](https://github.com/UpstageAI/korean-tax-mcp/blob/main/docs/guide-en.md).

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

**More**

- [All tools and sources](https://github.com/UpstageAI/korean-tax-mcp/blob/main/docs/tools-en.md)
- [Guide](https://github.com/UpstageAI/korean-tax-mcp/blob/main/docs/guide-en.md): how it works in detail · using the three servers together · foreign companies, expats and Korean subsidiaries · English output · agent developers · recommended system prompt · authorship, review and evaluation · notes

**Links** — [Korean README](https://github.com/UpstageAI/korean-tax-mcp/blob/main/README.md) · [Site](https://upstageai.github.io/korean-tax-mcp/) · [Use cases for foreign companies and expats](https://upstageai.github.io/korean-tax-mcp/use-cases/) · [llms.txt](https://github.com/UpstageAI/korean-tax-mcp/blob/main/llms.txt) · [CHANGELOG](https://github.com/UpstageAI/korean-tax-mcp/blob/main/CHANGELOG.md) · companions [korean-tax-calc-mcp](https://github.com/UpstageAI/korean-tax-calc-mcp) (calculation) · [korean-report-hwpx](https://github.com/UpstageAI/korean-report-hwpx) (HWPX documents)

---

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

## Advanced and developer settings

Most users can skip this. Read it only if you want to fix the initial tool list in advance or serve over HTTP.

### Transport

- The default transport is stdio. To serve over HTTP, run `korean-tax-mcp --http` (default `127.0.0.1:8000`, path `/mcp`; change with `--host` and `--port`).
- To listen on an address other than this machine, `KOREAN_TAX_MCP_HTTP_TOKEN` and `KOREAN_TAX_MCP_HTTP_HOSTS` are required. Saving Word files (`build_tax_memo`) is not available in HTTP mode.

### Tool groups: turn on only what you need

- A new connection lists the statute tools (`find_article`, `law_article`), the ruling tools (`search_tax_rulings`, `get_tax_ruling`) and `find_tool`. Find other tools with `find_tool(query="addenda")`. Over stdio, or HTTP with the older protocol, open a group with `find_tool(group="history")`, then refresh the tool list to add its tools. Over HTTP with the new protocol (2026-07-28), groups cannot be opened during a conversation, so choose them in the [startup setting](#tool-groups-turn-on-only-what-you-need). Pass the relevant date (YYYYMMDD) as `as_of` when reading a statute.
- To start with the full list, add `--tool-profile full` to the server arguments or set `"KOREAN_TAX_MCP_TOOL_PROFILE": "full"` in its `env`, then reconnect.
- `find_tool()` returns the group names, and `find_tool(group=...)` returns the tools visible after opening it. If a group cannot be opened, the error message gives the reason.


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

The groups in the ["All tools" table](https://github.com/UpstageAI/korean-tax-mcp/blob/main/docs/tools-en.md) are for description only and differ from the group names here.

---

Sources: NTS Tax Law Information System (taxlaw.nts.go.kr) · Ministry of Government Legislation, National Law Information Open API · NTS "2025 Casebook of Tax Interpretations" · OECD "Transfer Pricing Guidelines for Multinational Enterprises and Tax Administrations 2022"

MIT © 2026 Upstage · Created by Mia (Seungmi Yoon)

Maintainer / Contact: Seungmi Yoon (Upstage) · seungmi.yoon@upstage.ai — bug reports and feature requests via GitHub Issues, business inquiries by email
