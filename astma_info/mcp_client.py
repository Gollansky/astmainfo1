import asyncio
import json
import sys

from mcp import ClientSession, StdioServerParameters
from mcp.client.stdio import stdio_client

from astma_info.settings import ROOT


async def _invoke(name: str, arguments: dict) -> dict:
    parameters = StdioServerParameters(
        command=sys.executable, args=["-m", "astma_info.mcp_server"], cwd=str(ROOT)
    )
    async with asyncio.timeout(15), stdio_client(parameters) as (read, write):
        async with ClientSession(read, write) as session:
            await session.initialize()
            result = await session.call_tool(name, arguments)
            if result.isError or result.structuredContent is None:
                raise RuntimeError("MCP не вернул структурированный результат.")
            return result.structuredContent


def call_mcp(name: str, arguments: dict, hook) -> dict:
    result = asyncio.run(_invoke(name, arguments))
    hook.after_read("mcp_audit", json.dumps(result, ensure_ascii=False))
    return result
