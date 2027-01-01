"""HA diagnostics. Deliberately exclude config entries, paths, IDs and raw values."""

from typing import Any

from homeassistant.core import HomeAssistant

from .const import WEB
from .coordinator import WeatherEntry
from .forecast import has_forecast


async def async_get_config_entry_diagnostics(
    hass: HomeAssistant, entry: WeatherEntry
) -> dict[str, Any]:
    c = entry.runtime_data
    snap, view = c.data, c.view
    due = None if c.source == WEB and snap.error == "forbidden" else snap.due(c.interval)
    return {
        "source": c.source,
        "groups": sorted(c.groups),
        "interval_minutes": int(c.interval.total_seconds() // 60),
        "stale": c.stale,
        "expired": c.expired,
        "failures": snap.failures,
        "status": snap.error or ("expired" if c.expired else "ok"),
        "last_attempt": snap.attempted.isoformat() if snap.attempted else None,
        "last_success": snap.success.isoformat() if snap.success else None,
        "next_attempt": due.isoformat() if due else None,
        "model_run": snap.report.run.isoformat() if snap.report and snap.report.run else None,
        "hourly_rows": sum(has_forecast(row, daily=False) for row in view.hourly.values())
        if view
        else None,
        "daily_rows": sum(has_forecast(row, daily=True) for row in view.daily.values())
        if view
        else None,
    }
