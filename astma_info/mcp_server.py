"""Локальный MCP-сервер. Запускается хостом как дочерний процесс stdio."""

import asyncio
import csv
from decimal import Decimal, ROUND_HALF_UP

from mcp import types
from mcp.server import Server
from mcp.server.stdio import stdio_server

from astma_info.settings import ROOT
from astma_info.tool_schema import PEAK_FLOW_SCHEMAS, PEAK_FLOW_TITLES

server = Server("astma-info-peak-flow")


def load_rows() -> list[dict[str, str]]:
    with (ROOT / "data" / "peak_flow_readings.csv").open(encoding="utf-8", newline="") as stream:
        return list(csv.DictReader(stream))


def get_peak_flow_reading(date: str, period: str | None = None) -> dict:
    # Запрос без года допустим, когда дата и период определяют единственную строку.
    matches = [row for row in load_rows() if row["date"].endswith(date) and (
        period is None or row["period"] == period
    )]
    if len(matches) != 1:
        return {"found": False, "ambiguous": len(matches) > 1}
    row = matches[0]
    return {"found": True, "fragment_id": row["code"], "version": "demo-v1", "row": row}


def calculate_peak_flow_percent(code: str) -> dict:
    row = next((row for row in load_rows() if row["code"] == code), None)
    if row is None:
        return {"found": False}
    reading = int(row["pef_l_min"])
    personal_best = int(row["personal_best_l_min"])
    if reading <= 0 or personal_best <= 0:
        raise ValueError("Показание и личное лучшее значение должны быть больше нуля.")
    percent = (Decimal(reading) * 100 / personal_best).quantize(Decimal("0.1"), rounding=ROUND_HALF_UP)
    return {
        "found": True,
        "fragment_id": f"{code}-PCT",
        "version": "demo-v1",
        "code": code,
        "pef_l_min": reading,
        "personal_best_l_min": personal_best,
        "percent": float(percent),
    }


@server.list_tools()
async def list_tools():
    return [
        types.Tool(name=name, description=PEAK_FLOW_TITLES[name], inputSchema=schema)
        for name, schema in PEAK_FLOW_SCHEMAS.items()
    ]


@server.call_tool()
async def call_tool(name: str, arguments: dict):
    if name == "get_peak_flow_reading":
        return get_peak_flow_reading(**arguments)
    if name == "calculate_peak_flow_percent":
        return calculate_peak_flow_percent(**arguments)
    raise ValueError("Неизвестный инструмент")


async def main():
    async with stdio_server() as (reader, writer):
        await server.run(reader, writer, server.create_initialization_options())


if __name__ == "__main__":
    asyncio.run(main())
