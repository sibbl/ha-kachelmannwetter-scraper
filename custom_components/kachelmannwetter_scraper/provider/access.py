"""Extract a location from a shared link, then build a fixed first-party URL."""

import re
from dataclasses import dataclass, field
from datetime import datetime, timedelta
from urllib.parse import urlencode

from . import ProviderError

HOST = "https://kachelmannwetter.com"
PREFIX = "/de/vorhersage/"
SUFFIX = "/kompakt1x1"
_SLUG = re.compile(r"[1-9][0-9]{0,9}-[a-z0-9]+(?:-[a-z0-9]+)*")


def site_id(value: str) -> str:
    """Extract only the location. There is no URL probe or location lookup."""
    candidate = value.strip().split("?", 1)[0].split("#", 1)[0]
    if candidate.startswith(HOST + PREFIX):
        candidate = candidate.removeprefix(HOST + PREFIX).split("/", 1)[0]
    # The identifier also becomes part of a filename. It must be one path
    # component and cannot contain credentials, escape sequences or slashes.
    if len(candidate) > 64 or not _SLUG.fullmatch(candidate):
        raise ProviderError("invalid_location")
    return candidate


@dataclass(frozen=True, slots=True, repr=False)
class ChartRequest:
    """A fixed metric product, with separate browser page and HTTP chart URLs."""

    location: str
    trend: bool = False

    @property
    def page(self) -> str:
        suffix = "/14-tage-trend" if self.trend else SUFFIX
        return f"{HOST}{PREFIX}{site_id(self.location)}{suffix}"

    @property
    def path(self) -> str:
        return "/de/ajax_pub/weathertrend14days" if self.trend else "/de/ajax_pub/fccompact"

    @property
    def params(self) -> dict[str, str]:
        result = {
            "lang": "de",
            "unit_t": "celsius",
            "unit_v": "kmh",
            "unit_l": "metrisch",
            "unit_r": "joule",
            "unit_p": "hpa",
            "nf": "pointcomma",
            "tf": "1",
            "_cb": "1",
            "city_id": site_id(self.location).partition("-")[0],
        }
        if self.trend:
            result.update(version="v3.3", tz="Europe/Berlin")
        else:
            result.update(m="sui-hd", mos_station_id="", c="")
        return result

    @property
    def url(self) -> str:
        return f"{HOST}{self.path}?{urlencode(self.params)}"

    @property
    def headers(self) -> dict[str, str]:
        return {
            "Referer": self.page,
            "X-Requested-With": "XMLHttpRequest",
            "Accept-Language": "de-DE,de;q=0.9",
            "Accept": "*/*",
        }


@dataclass(slots=True)
class SiteAccess:
    """A server's waiting period applies even when the page loader changes."""

    _pause: datetime | None = None
    _denied: dict[str, datetime] = field(default_factory=dict, repr=False)

    def pause(self, location: str, exc: ProviderError, now: datetime) -> None:
        if exc.code == "forbidden":
            self._denied[location.partition("-")[0]] = now + timedelta(days=1)
        if exc.code == "rate_limited" or exc.retry_after:
            self._pause = max(
                now + timedelta(hours=1), self._pause or now, exc.retry_after or now
            )

    def check(self, location: str, now: datetime) -> None:
        key = location.partition("-")[0]
        if self._denied.get(key, now) > now:
            raise ProviderError("forbidden")
        self._denied.pop(key, None)
        if self._pause and now < self._pause:
            raise ProviderError("rate_limited", self._pause)
