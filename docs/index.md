# Korean Tax MCP — Korean tax law for AI agents

Free, open-source MCP servers that let AI assistants answer Korean tax questions with the statute behind every answer.

- **[Use cases for foreign companies, expats and Korean subsidiaries](use-cases/)** — royalty withholding to a US parent, 183-day residency, expat cost recharges, VAT reverse charge, the 2026 100% exclusion for foreign subsidiary dividends
- **Korean tax law MCP** (77 tools: statutes as in force on any date, NTS rulings, court and tribunal cases, 96 tax treaties, residency and permanent establishment tests): [GitHub](https://github.com/UpstageAI/korean-tax-mcp) · [PyPI](https://pypi.org/project/korean-tax-mcp/) · [llms.txt](https://github.com/UpstageAI/korean-tax-mcp/blob/main/llms.txt)
- **Korean tax calculator MCP** (140 tools: corporate, income, VAT, withholding, foreign worker flat tax, transfer pricing and more, with statute citations; English tool descriptions): [GitHub](https://github.com/UpstageAI/korean-tax-calc-mcp) · [PyPI](https://pypi.org/project/korean-tax-calc-mcp/) · [llms.txt](https://github.com/UpstageAI/korean-tax-calc-mcp/blob/main/llms.txt)
- **Korean government document MCP** (7 tools: official reports as HWPX): [GitHub](https://github.com/UpstageAI/korean-report-hwpx) · [PyPI](https://pypi.org/project/korean-report-hwpx/)

Install (Claude Desktop / Claude Code): `uvx korean-tax-mcp`, `uvx korean-tax-calc-mcp` and `uvx korean-report-hwpx`.

The tax law server starts with statute and ruling lookups. Call `find_tool()` to browse groups, then `find_tool(group="history")` and refresh the list to add tools. Start with `--tool-profile full` to use the original full list. Stateless HTTP clients also start with the short list and cannot open groups during a conversation, so choose groups when starting the server.

*Not tax advice — verify against the statute and with a qualified professional.*
