"""HA Store format. Only validated, normalized reports reach persistent storage."""

from dataclasses import dataclass
from datetime import datetime, timedelta
from typing import Any

from homeassistant.core import HomeAssistant
from homeassistant.helpers.storage import Store

from .const import DOMAIN
from .models import Report
from .provider import ProviderError
from .provider.parser import as_document, parse_document, timestamp


@dataclass(frozen=True, slots=True)
class Snapshot:
    """An acquisition failure changes health metadata, never the last good data."""

    report: Report | None = None
    success: datetime | None = None
    attempted: datetime | None = None
    failures: int = 0
    error: str | None = None
    retry_after: datetime | None = None

    def due(self, interval: timedelta) -> datetime | None:
        if self.attempted is None:
            return None
        delay = min(interval * 2 ** min(8, max(0, self.failures - 1)), timedelta(days=1))
        due = self.attempted + delay
        return max(due, self.retry_after) if self.retry_after else due

    def serialize(self) -> dict[str, Any]:
        return {
            "report": as_document(self.report) if self.report else None,
            "success": self.success.isoformat() if self.success else None,
            "attempted": self.attempted.isoformat() if self.attempted else None,
            "failures": self.failures,
            "error": self.error,
            "retry_after": self.retry_after.isoformat() if self.retry_after else None,
        }


def restore(raw: dict[str, Any], location: str, now: datetime) -> Snapshot:
    """Run the same parser as for new files, including the location check."""

    def when(key: str) -> datetime | None:
        return timestamp(raw[key]) if raw[key] else None

    try:
        report = parse_document(raw["report"], location) if raw["report"] else None
        result = Snapshot(
            report,
            when("success"),
            when("attempted"),
            raw["failures"],
            raw["error"],
            when("retry_after"),
        )
        if (
            not isinstance(result.failures, int)
            or isinstance(result.failures, bool)
            or result.failures < 0
            or bool(result.failures) != (result.error is not None)
            or not result.attempted
            or result.attempted > now + timedelta(minutes=5)
            or (result.success and result.success > result.attempted)
            or (not result.failures and result.success != result.attempted)
            or (not result.failures and result.retry_after is not None)
            or (report is None) != (result.success is None)
            or (
                report is not None
                and result.success is not None
                and any(
                    t is not None and t > result.success + timedelta(minutes=5)
                    for t in (report.valid_at, report.run, report.station_time)
                )
            )
            or result.error
            not in {
                None,
                "invalid_data",
                "invalid_location",
                "cannot_connect",
                "rate_limited",
                "forbidden",
                "http_error",
                "invalid_proxy",
                "proxy_error",
                "browser_unavailable",
                "browser_required",
                "client_unavailable",
                "expired",
            }
        ):
            raise ValueError
        return result
    except ValueError, KeyError, TypeError, ProviderError, OverflowError:
        return Snapshot()


def storage(hass: HomeAssistant, entry_id: str) -> Store[dict[str, Any]]:
    return Store(
        hass,
        1,
        f"{DOMAIN}.{entry_id}",
        private=True,
        atomic_writes=True,
        serialize_in_event_loop=False,
    )
