"""Exports are an allowlist, never dumps of the cache or the entry."""

import json

from custom_components.kachelmannwetter_scraper.diagnostics import (
    async_get_config_entry_diagnostics,
)


async def test_no_location_or_weather_data_in_export(hass, entry):
    data = await async_get_config_entry_diagnostics(hass, entry)
    # Keep new data private by default. Review new public fields explicitly.
    assert set(data) == {
        "source",
        "groups",
        "interval_minutes",
        "stale",
        "expired",
        "failures",
        "status",
        "last_attempt",
        "last_success",
        "next_attempt",
        "model_run",
        "hourly_rows",
        "daily_rows",
    }
    text = json.dumps(data).lower()
    for secret in (
        "musterstadt",
        entry.entry_id.lower(),
        "berlin",
        "temperature",
        "longitude",
        "latitude",
        "/config/",
        "station_id",
    ):
        assert secret not in text
    assert data["source"] == "local"
    assert data["hourly_rows"] == 48
    assert data["daily_rows"] == 14
    assert data["stale"] is False
    assert data["failures"] == 0
