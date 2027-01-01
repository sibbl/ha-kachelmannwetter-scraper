"""Public HA flow and local documents used by integration tests."""

import json
from datetime import UTC, datetime, timedelta

import pytest

DOMAIN = "kachelmannwetter_scraper"
NOW = datetime(2026, 12, 31, 15, 37, tzinfo=UTC)
SITE = "musterstadt"
ALL_GROUPS = ["current", "extended", "forecast", "astronomy", "station"]


def document(location=SITE, now=NOW):
    """Synthetic boundary input. Production and live tests never load this data."""
    hour = now.replace(minute=0)
    return {
        "version": 1,
        "location": location,
        "timezone": "Europe/Berlin",
        "kind": "analysis",
        "valid_at": now.isoformat(),
        "run": (hour - timedelta(hours=6)).isoformat(),
        "current": {
            "temperature": -2.5,
            "humidity": 85,
            "condition": "snowy",
            "is_day": True,
            "wind_direction": 225,
            "wind_speed": 2.5,
            "dew_point": -4,
            "precipitation_1h": 0,
            "pressure_msl": 1013.4,
            "visibility": 10,
            "uv_index": 0,
            "apparent_temperature": -5.0,
            "snow_amount": 0,
        },
        "station_time": hour.isoformat(),
        "station": {"station_temperature": -2.7, "station_precipitation_1h": 0},
        "hourly": [
            {
                "time": (hour + timedelta(hours=i)).isoformat(),
                "temperature": -3.5,
                "precipitation": i / 10,
                "condition": "snowy",
                "precip_probability": 20,
                "cloud_coverage": 95,
                "wind_gust": 4,
                "radiation": 10,
            }
            for i in range(1, 49)
        ],
        "daily": [
            {
                "date": (now.date() + timedelta(days=i)).isoformat(),
                "temp_max": 2 + i,
                "temp_min": -5,
                "temp_max_low": 1 + i,
                "temp_max_high": 4 + i,
                "condition": "snowy",
                "precip_probability": 60,
                "precipitation": i,
                "sun_hours": 3,
                "wind_gust": 5,
                "risks": [],
                "sunrise": (hour + timedelta(days=i, hours=-8)).isoformat(),
                "sunset": (hour + timedelta(days=i, hours=1)).isoformat(),
            }
            for i in range(14)
        ],
    }


@pytest.fixture
def hass_config_dir(tmp_path):
    """Isolate every instance in a clean, writable configuration directory."""
    return str(tmp_path)


@pytest.fixture
def local_file(hass, tmp_path, freezer, enable_custom_integrations):
    freezer.move_to(NOW)
    root = tmp_path / DOMAIN
    root.mkdir()

    def write(doc):
        file = root / (doc["location"] + ".json")
        file.write_text(json.dumps(doc))
        return file

    write(document())
    return write


async def flow(
    hass, location=SITE, *, source="local", groups=None, interval=60, name="Musterstadt"
):
    result = await hass.config_entries.flow.async_init(DOMAIN, context={"source": "user"})
    assert result["step_id"] == "user"
    result = await hass.config_entries.flow.async_configure(
        result["flow_id"], {"source": source}
    )
    assert result["step_id"] == ("station" if source == "dwd" else "location")
    result = await hass.config_entries.flow.async_configure(
        result["flow_id"],
        {
            "location": location,
            "name": name,
            "interval": interval,
            "groups": ALL_GROUPS if groups is None else groups,
        },
    )
    await hass.async_block_till_done()
    return result


@pytest.fixture
async def entry(hass, local_file):
    result = await flow(hass)
    assert result["type"] == "create_entry", result
    return result["result"]


@pytest.fixture(scope="session")
def capture():
    """Private, unmodified chart documents. Never substitute sample forecasts."""
    import os
    from pathlib import Path
    from types import SimpleNamespace

    from custom_components.kachelmannwetter_scraper.provider.access import site_id

    if not os.getenv("KWS_REAL_DIR") or not os.getenv("KWS_LOCATION"):
        pytest.skip("Set KWS_REAL_DIR and KWS_LOCATION for real chart comparisons")
    root = Path(os.environ["KWS_REAL_DIR"])
    source = root / "compact.html"
    return SimpleNamespace(
        root=root,
        location=site_id(os.environ["KWS_LOCATION"]),
        now=datetime.fromtimestamp(source.stat().st_mtime, UTC),
        compact=source.read_bytes(),
        trend=(root / "trend.html").read_bytes(),
    )
