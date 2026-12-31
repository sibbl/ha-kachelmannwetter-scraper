"""Opt-in verification with two requests to DWD. Run as python -m scripts.check_dwd."""

import asyncio
from datetime import UTC, datetime

from aiohttp import ClientSession, TraceConfig

from custom_components.kachelmannwetter_scraper.provider.client import DwdProvider


async def main() -> None:
    trace = TraceConfig()
    paths = []

    async def record(session, context, params):
        paths.append(params.url.path)

    trace.on_request_start.append(record)
    now = datetime.now(UTC)
    async with ClientSession(trace_configs=[trace]) as session:
        report = await DwdProvider(session, "10471", True).fetch(now)
    assert len(paths) == 2
    print("DWD Open Data · Leipzig-Holzhausen · CC BY 4.0", now.isoformat())
    print("HTTP", len(paths), paths)
    print("Run", report.run, "model", report.valid_at, report.current)
    print("Observed", report.station_time, report.station)
    print("Hours", len(report.hourly), "first", min(report.hourly), "last", max(report.hourly))


if __name__ == "__main__":
    asyncio.run(main())
