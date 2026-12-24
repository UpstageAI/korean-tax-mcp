"""Measure offline tools/list replies: python -m scripts.measure_tool_catalog [--format json].

Count Unicode characters in descriptions and compact JSON; estimate tokens by
rounding UTF-8 bytes / 4 up once per row. The response excludes the RPC envelope.
"""

import argparse
import asyncio
import json
import sys

from mcp import ClientSession, StdioServerParameters
from mcp.client.stdio import stdio_client

from korean_tax_mcp.tool_groups import GROUPS


def compact(value):
    return json.dumps(value, ensure_ascii=False, separators=(",", ":"))


def measure(result):
    tools = result.tools
    descriptions = "".join(tool.description or "" for tool in tools)
    schemas = "".join(compact(tool.input_schema) for tool in tools)
    reply = result.model_dump(mode="json", by_alias=True, exclude_unset=True)
    body = compact(reply)
    return {
        "tools": len(tools),
        "description_chars": len(descriptions),
        "input_schema_chars": len(schemas),
        "combined_chars": len(descriptions) + len(schemas),
        "combined_approx_tokens": (len((descriptions + schemas).encode("utf-8")) + 3) // 4,
        "response_chars": len(body),
        "response_approx_tokens": (len(body.encode("utf-8")) + 3) // 4,
    }


async def measurements():
    params = StdioServerParameters(command=sys.executable, args=["-m", "korean_tax_mcp", "--tool-profile", "default"])
    async with stdio_client(params) as streams, ClientSession(*streams) as client:
        await client.initialize()
        rows = {"default": measure(await client.list_tools())}

        async def choose(group):
            result = await client.call_tool("find_tool", {"group": group})
            if result.is_error:
                raise RuntimeError(f"Could not select catalog group {group}")

        await choose("full")
        rows["full"] = measure(await client.list_tools())
        for group in GROUPS:
            await choose("default")
            await choose(group)
            rows[group] = measure(await client.list_tools())
    return rows


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--format", choices=("table", "json"), default="table")
    args = parser.parse_args()
    rows = asyncio.run(measurements())
    if args.format == "json":
        print(json.dumps(rows, ensure_ascii=False, indent=2))
        return
    columns = rows["default"].keys()
    print("| profile | " + " | ".join(columns) + " |")
    print("|---|" + "---:|" * len(columns))
    for name, row in rows.items():
        print("| " + name + " | " + " | ".join(f"{n:,}" for n in row.values()) + " |")


if __name__ == "__main__":
    main()
