"""One acquisition for all entities. Chart loaders never probe a location URL."""

import asyncio
import logging
from dataclasses import dataclass, field
from datetime import UTC, datetime, timedelta
from pathlib import Path

from ..models import Report
from . import ProviderError
from .access import ChartRequest, SiteAccess, site_id
from .charts import check_document
from .compact import parse_compact
from .transport import MAX_HTML, PageLoader
from .trend import with_trend

_LOGGER = logging.getLogger(__name__)


@dataclass(frozen=True, slots=True, repr=False)
class WebsiteProvider:
    """Fetch one or two charts, validating the first before starting the second."""

    location: str
    loader: PageLoader
    access: SiteAccess
    trend: bool = True
    browser: PageLoader | None = None

    async def _load(self, request: ChartRequest) -> bytes:
        product = "trend" if request.trend else "compact"
        _LOGGER.debug("Requesting Kachelmannwetter %s", product)
        raw = await self.loader.load(request)
        try:
            check_document(raw)
        except ProviderError as err:
            # Only a JS page can trigger the optional normal browser navigation.
            # In particular no fallback on HTTP errors, denials, or malformed charts.
            if err.code != "browser_required" or self.browser is None:
                raise
            _LOGGER.debug("Opening %s in the configured browser", product)
            return await self.browser.load(request)
        return raw

    async def fetch(self, now: datetime) -> Report:
        key = site_id(self.location)
        self.access.check(key, now)
        try:
            html = await self._load(ChartRequest(key))
            report = await asyncio.to_thread(parse_compact, html, key, now)
            if self.trend:
                self.access.check(key, now)
                daily = await self._load(ChartRequest(key, trend=True))
                report = await asyncio.to_thread(with_trend, report, daily, now)
            return report
        except ProviderError as err:
            self.access.pause(key, err, now)
            raise


@dataclass(frozen=True, slots=True)
class SavedPageProvider:
    """Parse saved charts or rendered pages. Never run scripts or load links."""

    directory: Path = field(repr=False)
    location: str = field(repr=False)

    def _read(self, now: datetime) -> Report:
        key = site_id(self.location)
        path = self.directory / f"{key}.html"
        trend = self.directory / f"{key}.trend.html"
        try:
            if self.directory.is_symlink() or path.is_symlink() or not path.is_file():
                raise ProviderError("invalid_location")
            with path.open("rb") as stream:
                # A re-read must not turn a saved document into a new forecast.
                modified = datetime.fromtimestamp(path.stat().st_mtime, UTC)
                data = stream.read(MAX_HTML + 1)
            captured_at = min(modified, now)
            report = parse_compact(data, key, captured_at)
            if trend.is_symlink():
                raise ProviderError("invalid_location")
            if trend.exists():
                if not trend.is_file():
                    raise ProviderError("invalid_location")
                if (
                    abs(trend.stat().st_mtime - modified.timestamp())
                    > timedelta(hours=1).total_seconds()
                ):
                    raise ProviderError("expired")
                with trend.open("rb") as stream:
                    report = with_trend(report, stream.read(MAX_HTML + 1), captured_at)
            return report
        except OSError, OverflowError:
            raise ProviderError("cannot_connect") from None

    async def fetch(self, now: datetime) -> Report:
        return await asyncio.to_thread(self._read, now)
