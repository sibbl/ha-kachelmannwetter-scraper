"""Bounded opt-in DWD traffic. There is deliberately no general URL fetcher."""

import asyncio
import json
import logging
from dataclasses import dataclass, field
from datetime import datetime
from functools import cache
from pathlib import Path

from aiohttp import ClientSession

from ..models import Report
from . import ProviderError
from .dwd import parse_dwd, with_observations
from .local import MAX_BYTES
from .transport import TIMEOUT, download

BASE = "https://opendata.dwd.de/weather"
_LOGGER = logging.getLogger(__name__)


@cache
def stations() -> dict[str, tuple[str, float, float]]:
    """Read the local subset with both MOSMIX and POI. Call from a worker."""
    raw = json.loads(Path(__file__).with_name("stations.json").read_bytes())
    return {key: (name, lat, lon) for key, (name, lat, lon) in raw.items()}


@dataclass(frozen=True)
class DwdProvider:
    """One forecast document and optionally one observation file per cycle."""

    session: ClientSession = field(repr=False)
    location: str
    with_station: bool
    proxy: str | None = field(default=None, repr=False)

    async def _read(self, path: str) -> bytes:
        return await download(
            self.session,
            f"{BASE}/{path}",
            proxy=self.proxy,
            limit=MAX_BYTES,
            client_timeout=TIMEOUT,
        )

    async def fetch(self, now: datetime) -> Report:
        station = self.location
        if station not in await asyncio.to_thread(stations):
            raise ProviderError("invalid_location")
        _LOGGER.debug("Requesting DWD MOSMIX_L")
        kmz = await self._read(
            f"local_forecasts/mos/MOSMIX_L/single_stations/{station}/kml/MOSMIX_L_LATEST_{station}.kmz"
        )
        report = await asyncio.to_thread(parse_dwd, kmz, None, station, now)
        if not self.with_station:
            return report
        _LOGGER.debug("Requesting DWD POI")
        observations = await self._read(f"weather_reports/poi/{station}-BEOB.csv")
        return await asyncio.to_thread(with_observations, report, observations)
