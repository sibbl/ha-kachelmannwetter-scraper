"""Contract for complete elapsed hours vs complete local calendar days."""

from datetime import UTC, date, datetime, timedelta
from zoneinfo import ZoneInfo

import pytest

from custom_components.kachelmannwetter_scraper.forecast import build_view
from custom_components.kachelmannwetter_scraper.models import Report

ZONE = ZoneInfo("Europe/Berlin")


def hours(now, count):
    return {
        now + timedelta(hours=i): {
            "temperature": i,
            "precipitation": 1,
            "wind_gust": i,
            "radiation": 10,
            "sun_hours": 0.25,
            "condition": "cloudy",
        }
        for i in range(1, count + 1)
    }


@pytest.mark.parametrize(
    ("day", "length"),
    [(date(2026, 3, 29), 23), (date(2026, 10, 25), 25), (date(2026, 12, 31), 24)],
)
def test_daily_interval_needs_all_local_hours(day, length):
    now = datetime.combine(day, datetime.min.time(), ZONE).astimezone(UTC)
    rows = hours(now, 48)
    rows[now] = {"temperature": -2}
    data = Report("musterstadt", ZONE.key, now, "model", {"temperature": 0}, hourly=rows)
    view = build_view(data, now + timedelta(minutes=30))
    assert view.daily[day]["precipitation"] == length
    assert view.daily[day]["temp_min"] == -2
    assert view.daily[day]["temp_max"] == length - 1
    assert view.aggregates["prec_sum_24h"] == 24
    assert view.aggregates["radiation_sum_24h"] == 240
    assert view.aggregates["gust_max_24h"] == 24
    assert view.horizon == 48
    del rows[now + timedelta(hours=4)]
    partial = build_view(data, now)
    assert partial.aggregates["prec_sum_3h"] == 3
    assert "prec_sum_6h" not in partial.aggregates
    assert "precipitation" not in partial.daily.get(day, {})
    assert partial.horizon == 3


def test_year_change_and_multi_day_totals():
    now = datetime(2026, 12, 31, 22, 30, tzinfo=UTC)
    days = {
        date(2026, 12, 31) + timedelta(days=i): {
            "temp_max": 30 if i == 0 else 20,
            "precipitation": i,
        }
        for i in range(14)
    }
    report = Report("local", ZONE.key, now, "analysis", {"temperature": 5}, daily=days)
    today = build_view(report, now)
    assert today.day(1)["precipitation"] == 1
    assert today.aggregates["trend_heat_days"] == 1
    assert today.aggregates["trend_precip_sum_14d"] == 91
    after = build_view(report, now + timedelta(minutes=30))
    assert after.day(0)["precipitation"] == 1
    assert "trend_heat_days" not in after.aggregates
    assert "trend_precip_sum_14d" not in after.aggregates


def test_instantaneous_temperatures_and_hourly_totals_cross_midnight_differently():
    midnight = datetime(2026, 12, 31, 23, tzinfo=UTC)
    rows = hours(midnight, 24)
    rows[midnight] = {"temperature": -10, "precipitation": 90}
    report = Report("test", ZONE.key, midnight, "model", {"temperature": -10}, hourly=rows)
    today = build_view(report, midnight).day(0)
    assert today["temp_min"] == -10
    assert today["temp_max"] == 23
    assert today["precipitation"] == 24
    del rows[midnight]
    today = build_view(report, midnight).day(0)
    assert "temp_min" not in today
    assert today["precipitation"] == 24


def test_forecast_horizon_ignores_metadata_without_weather():
    now = datetime(2026, 12, 31, 16, tzinfo=UTC)
    rows = hours(now, 2)
    rows[now + timedelta(hours=2)] = {"model_run": now.isoformat(), "is_day": True}
    data = Report("local", ZONE.key, now, "model", {"temperature": 1}, hourly=rows)
    assert build_view(data, now).horizon == 1


@pytest.mark.parametrize(
    ("symbol", "expected"),
    [
        ("cloudcoverage-8", "cloudy"),
        ("precipitation-rain1", "rainy"),
        ("sunshine_night", "clear-night"),
        ("sunshine", "sunny"),
        ("overcast", "cloudy"),
        ("partlycloudy3", "partlycloudy"),
        ("fog", "fog"),
        ("showersheavy", "pouring"),
        ("showers_rain_light", "rainy"),
        ("severethunderstorm", "lightning-rainy"),
        ("snowshowers", "snowy"),
        ("snowrain", "snowy-rainy"),
        ("wind", "windy"),
        ("unknown", None),
    ],
)
def test_supported_symbols(symbol, expected):
    from custom_components.kachelmannwetter_scraper.forecast import condition_for

    assert condition_for({"weather_symbol": symbol}) == expected
