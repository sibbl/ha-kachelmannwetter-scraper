"""One acquisition clock per entry, independent of the number of entities."""

import asyncio
import logging
from datetime import UTC, datetime, time, timedelta
from pathlib import Path
from zoneinfo import ZoneInfo

from aiohttp import DummyCookieJar
from homeassistant.config_entries import ConfigEntry
from homeassistant.core import CALLBACK_TYPE, HomeAssistant, callback
from homeassistant.exceptions import HomeAssistantError
from homeassistant.helpers.aiohttp_client import (
    async_create_clientsession,
    async_get_clientsession,
)
from homeassistant.helpers.event import async_track_point_in_utc_time
from homeassistant.helpers.update_coordinator import DataUpdateCoordinator
from homeassistant.util import dt as dt_util

from .cache import Snapshot, restore, storage
from .const import (
    CONF_ENGINE,
    CONF_GROUPS,
    CONF_INTERVAL,
    CONF_LOCATION,
    CONF_PROXY,
    CONF_SOURCE,
    CONF_TREND,
    DEFAULT_ENGINE,
    DEFAULT_GROUPS,
    DOMAIN,
    DWD,
    HTML,
    LOCAL,
    MAX_INTERVAL,
    MIN_INTERVAL,
    WEB,
)
from .fields import EVENTS
from .forecast import DAY, HOUR, ForecastView, build_view, condition_for, keep_today
from .models import Report, Values, label
from .provider import Provider, ProviderError
from .provider.access import SiteAccess
from .provider.browser import PlaywrightPageLoader
from .provider.client import DwdProvider
from .provider.compact import current_fields
from .provider.dwd import model_current
from .provider.local import LocalProvider
from .provider.parser import timestamp
from .provider.transport import AiohttpPageLoader, CurlPageLoader, PageLoader
from .provider.website import SavedPageProvider, WebsiteProvider

_LOGGER = logging.getLogger(__name__)
type WeatherEntry = ConfigEntry[WeatherCoordinator]


@callback
def provider_for(
    hass: HomeAssistant,
    source: str,
    location: str,
    station: bool,
    *,
    proxy: str | None = None,
    engine: str = DEFAULT_ENGINE,
    trend: bool = True,
) -> Provider:
    if source == LOCAL:
        return LocalProvider(Path(hass.config.path(DOMAIN)), location)
    if source == HTML:
        return SavedPageProvider(Path(hass.config.path(DOMAIN)), location)
    if source == DWD:
        return DwdProvider(async_get_clientsession(hass), location, station, proxy)
    if source == WEB:
        loader: PageLoader
        fallback = None
        if engine in {DEFAULT_ENGINE, "auto"}:
            loader = CurlPageLoader(proxy)
            if engine == "auto":
                fallback = PlaywrightPageLoader(proxy, "chrome")
        elif engine == "aiohttp":
            # HA owns the connector and detaches this private session on
            # unload. Never send cookies from other integrations to the site.
            session = async_create_clientsession(hass, cookie_jar=DummyCookieJar())
            loader = AiohttpPageLoader(session, proxy)
        elif engine in {"playwright", "playwright_chrome"}:
            loader = PlaywrightPageLoader(
                proxy, "chrome" if engine == "playwright_chrome" else None
            )
        else:
            raise ProviderError("invalid_settings")
        access = hass.data.setdefault(f"{DOMAIN}_access", SiteAccess())
        return WebsiteProvider(location, loader, access, trend, fallback)
    raise ProviderError("invalid_location")


def expiry(interval: timedelta) -> timedelta:
    return max(3 * interval, timedelta(hours=6))


async def acquire(
    provider: Provider,
    now: datetime,
    interval: timedelta,
    previous: Report | None = None,
) -> Snapshot:
    """Validate timestamps before accepting a new snapshot, including at setup."""
    report = await provider.fetch(now)
    if any(
        t is not None and t > now + timedelta(minutes=5)
        for t in (report.valid_at, report.run, report.station_time)
    ):
        raise ProviderError("invalid_data")
    if (
        now - report.valid_at >= expiry(interval)
        or (previous and report.valid_at < previous.valid_at)
        or (previous and previous.run and report.run and report.run < previous.run)
        or (
            previous
            and previous.station_time
            and report.station_time
            and report.station_time < previous.station_time
        )
        or (
            isinstance(provider, DwdProvider)
            and report.run
            and now - report.run > timedelta(hours=12)
        )
    ):
        raise ProviderError("expired")
    if (
        isinstance(provider, (DwdProvider, WebsiteProvider, SavedPageProvider))
        and previous
        and now - previous.valid_at < expiry(interval)
    ):
        report = keep_today(
            report,
            previous,
            preserve_trend=isinstance(provider, WebsiteProvider) and provider.trend,
        )
    return Snapshot(report, now, now)


class WeatherCoordinator(DataUpdateCoordinator[Snapshot]):
    """The coordinator always publishes health, even during extended outages."""

    def __init__(self, hass: HomeAssistant, entry: WeatherEntry) -> None:
        super().__init__(hass, _LOGGER, name=DOMAIN, config_entry=entry)
        self.source: str = entry.data[CONF_SOURCE]
        self.location: str = entry.data[CONF_LOCATION]
        self.groups = frozenset(entry.options.get(CONF_GROUPS, DEFAULT_GROUPS))
        self.interval = timedelta(
            minutes=max(
                MIN_INTERVAL, min(MAX_INTERVAL, entry.options.get(CONF_INTERVAL, MIN_INTERVAL))
            )
        )
        self.provider = provider_for(
            hass,
            self.source,
            self.location,
            "station" in self.groups,
            proxy=entry.options.get(CONF_PROXY),
            engine=entry.options.get(CONF_ENGINE, DEFAULT_ENGINE),
            trend=entry.options.get(CONF_TREND, True),
        )
        self.store = storage(hass, entry.entry_id)
        self.data = Snapshot()
        self.view: ForecastView | None = None
        self.conditions: Values = {}
        self.projected_at: datetime | None = None
        self._cancel_tick: CALLBACK_TYPE | None = None
        self._closed = False
        self._idle = asyncio.Event()
        self._idle.set()
        self._preview: Snapshot | None = hass.data.get(DOMAIN, {}).pop(entry.unique_id, None)

    async def async_shutdown(self) -> None:
        """Stop scheduling refreshes and wait for an outstanding transaction."""
        if not self._closed:
            self._closed = True
            self._stop_clock()
            await super().async_shutdown()
        await self._idle.wait()

    async def _async_setup(self) -> None:
        if self._preview is not None:
            self.data = self._preview
            self._preview = None
            await self._save(self.data)
        else:
            try:
                raw = await self.store.async_load()
            except HomeAssistantError:
                _LOGGER.warning("Weather cache could not be read")
            else:
                if raw:
                    self.data = await self.hass.async_add_executor_job(
                        restore, raw, self.location, dt_util.utcnow()
                    )

    async def _save(self, data: Snapshot) -> None:
        # A manual refresh can run in a service task outside the entry. Let HA
        # finish a pending disk write before a reload or removal reads the store.
        assert self.config_entry is not None
        write = self.config_entry.async_create_task(
            self.hass, self.store.async_save(data.serialize()), "Save weather cache"
        )
        try:
            await asyncio.shield(write)
        except HomeAssistantError:
            _LOGGER.warning("Could not save weather cache")

    @callback
    def _stop_clock(self) -> None:
        if self._cancel_tick:
            self._cancel_tick()
            self._cancel_tick = None

    @callback
    def _project(self, report: Report | None, now: datetime) -> None:
        """One local timer for all hour, midnight, event and freshness changes."""
        self._stop_clock()
        self.view = build_view(report, now) if report else None
        self.conditions = report.current if report else {}
        self.projected_at = None
        if not report or not self.view:
            return

        if self.source in {DWD, WEB, HTML}:
            # A longer polling interval must not freeze the hourly model. The
            # cache age and the station's observation time never move with it.
            hour = now.replace(minute=0, second=0, microsecond=0)
            project = model_current if self.source == DWD else current_fields
            self.conditions = project(report.hourly.get(hour, {}))
            self.projected_at = hour

        tz = ZoneInfo(report.timezone)
        transitions = [
            now.replace(minute=0, second=0, microsecond=0) + HOUR,
            datetime.combine(self.view.today + DAY, time.min, tz).astimezone(UTC),
        ]
        for instant in (report.valid_at, report.station_time):
            if instant:
                transitions.extend(
                    (instant + 2 * self.interval, instant + expiry(self.interval))
                )
        transitions.extend(
            timestamp(raw)
            for row in report.daily.values()
            for key in EVENTS
            if (raw := label(row, key))
        )
        self._cancel_tick = async_track_point_in_utc_time(
            self.hass, self._tick, min(t for t in transitions if t > now)
        )

    @callback
    def _tick(self, scheduled: datetime) -> None:
        self._cancel_tick = None
        self._project(self.data.report, dt_util.utcnow())
        self.async_update_listeners()

    @property
    def daylight(self) -> bool | None:
        if self.view:
            rise = label(self.view.day(0), "sunrise")
            setting = label(self.view.day(0), "sunset")
            if rise and setting:
                return timestamp(rise) <= dt_util.utcnow() < timestamp(setting)
        if self.data.report:
            value = self.conditions.get("is_day")
            if isinstance(value, bool):
                return value
        return None

    @property
    def condition(self) -> str | None:
        if not self.data.report:
            return None
        value = condition_for(self.conditions)
        if value in ("sunny", "clear-night") and (day := self.daylight) is not None:
            return "sunny" if day else "clear-night"
        return value

    @property
    def age(self) -> timedelta | None:
        if not (report := self.data.report):
            return None
        return max(timedelta(), dt_util.utcnow() - report.valid_at)

    @property
    def stale(self) -> bool:
        age = self.age
        return self.data.failures > 0 or age is None or age >= self.interval * 2

    @property
    def expired(self) -> bool:
        age = self.age
        return age is None or age >= expiry(self.interval)

    async def _acquire_and_save(self, previous: Snapshot, now: datetime) -> Snapshot:
        try:
            result = await acquire(self.provider, now, self.interval, previous.report)
        except ProviderError as err:
            result = Snapshot(
                previous.report,
                previous.success,
                now,
                previous.failures + 1,
                err.code,
                err.retry_after,
            )
            if not previous.failures:
                _LOGGER.warning(
                    "Weather source unavailable (%s), keeping cached data", err.code
                )
        else:
            if previous.failures:
                _LOGGER.info("Weather source available again")
        await self._save(result)
        return result

    async def _async_update_data(self) -> Snapshot:
        now = dt_util.utcnow()
        result = self.data
        due = result.due(self.interval)
        # A denial is not a transient connection failure. Never retry
        # through a changed browser or proxy, including after HA restarts.
        if self.source == WEB and result.error == "forbidden":
            self.update_interval = None
            self._project(result.report, now)
            return result
        if due is None or now >= due:
            self._idle.clear()
            try:
                result = await self._acquire_and_save(result, now)
            finally:
                self._idle.set()
            if self._closed:
                return result
        # Manual refreshes and reloads must not postpone the original deadline.
        # HA may round its monotonic timer down by a fraction of a second.
        deadline = result.due(self.interval) or now + self.interval
        self.update_interval = (
            None
            if self.source == WEB and result.error == "forbidden"
            else max(timedelta(seconds=1), min(timedelta(days=1), deadline - dt_util.utcnow()))
        )
        self._project(result.report, dt_util.utcnow())
        return result
