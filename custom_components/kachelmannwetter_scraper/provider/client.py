"""Bounded opt-in DWD traffic. There is deliberately no general URL fetcher."""

import asyncio
import json
import logging
from dataclasses import dataclass
from datetime import UTC, datetime, timedelta
from email.utils import parsedate_to_datetime
from functools import cache
from pathlib import Path

from aiohttp import ClientError, ClientSession, ClientTimeout

from ..models import Report
from . import ProviderError
from .dwd import parse_dwd, with_observations
from .local import MAX_BYTES

BASE = "https://opendata.dwd.de/weather"
TIMEOUT = ClientTimeout(total=15, connect=5, sock_read=10)
_LOGGER = logging.getLogger(__name__)


@cache
def stations() -> dict[str, tuple[str, float, float]]:
    """Read the local subset with both MOSMIX and POI. Call from a worker."""
    raw = json.loads(Path(__file__).with_name("stations.json").read_bytes())
    return {key: (name, lat, lon) for key, (name, lat, lon) in raw.items()}


def _retry_after(value: str | None) -> datetime | None:
    """Relative delays start on receipt, even for the second request of a cycle."""
    if not value:
        return None
    try:
        if value.isascii() and value.isdigit():
            return datetime.now(UTC) + timedelta(seconds=int(value))
        instant = parsedate_to_datetime(value)
        if instant.tzinfo is not None:
            return instant.astimezone(UTC)
    except OverflowError:
        return datetime.max.replace(tzinfo=UTC)
    except ValueError:
        pass
    return None


@dataclass(frozen=True)
class DwdProvider:
    """One forecast document and optionally one observation file per cycle."""

    session: ClientSession
    location: str
    with_station: bool

    async def _read(self, path: str) -> bytes:
        try:
            async with self.session.get(
                f"{BASE}/{path}", timeout=TIMEOUT, allow_redirects=False
            ) as response:
                if response.status != 200:
                    code = {
                        403: "forbidden",
                        404: "invalid_location",
                        429: "rate_limited",
                    }.get(response.status, "http_error")
                    raise ProviderError(
                        code, _retry_after(response.headers.get("Retry-After"))
                    )
                buf = bytearray()
                async for chunk in response.content.iter_chunked(65536):
                    buf.extend(chunk)
                    if len(buf) > MAX_BYTES:
                        raise ProviderError("invalid_data")
                return bytes(buf)
        except (ClientError, TimeoutError) as err:
            raise ProviderError("cannot_connect") from err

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
