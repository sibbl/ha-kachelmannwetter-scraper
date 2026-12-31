"""Public snapshot contract, including time and unit semantics."""

from datetime import UTC, date, datetime

import pytest

from custom_components.kachelmannwetter_scraper.provider import ProviderError
from custom_components.kachelmannwetter_scraper.provider.parser import parse_document


def test_local_snapshot_keeps_zeros_and_gaps():
    report = parse_document(
        {
            "version": 1,
            "location": "musterstadt",
            "timezone": "Europe/Berlin",
            "valid_at": "2026-12-31T23:00:00+01:00",
            "kind": "analysis",
            "current": {"temperature": "-1,25", "precipitation_1h": 0, "humidity": None},
        },
        "musterstadt",
    )
    assert report.current == {"temperature": -1.25, "precipitation_1h": 0}
    assert report.valid_at == datetime(2026, 12, 31, 22, tzinfo=UTC)


def test_forecast_and_station_round_trip_does_not_change_units_or_fold():
    from custom_components.kachelmannwetter_scraper.provider.parser import as_document

    report = parse_document(
        {
            "version": 1,
            "location": "musterstadt",
            "timezone": "Europe/Berlin",
            "valid_at": "2026-10-25T01:00+02:00",
            "kind": "model",
            "run": "2026-10-24T18:00Z",
            "units": {
                "temperature": "K",
                "wind_speed": "km/h",
                "station_wind_speed": "kn",
                "pressure_msl": "Pa",
                "precipitation": "in",
            },
            "current": {
                "temperature": 273.15,
                "wind_speed": 36,
                "condition": "clear-night",
                "is_day": False,
            },
            "station_time": "2026-10-25T01:00+02:00",
            "station": {"station_wind_speed": 10, "station_temperature": 0},
            "hourly": [
                {
                    "time": "2026-10-25T02:00+02:00",
                    "temperature": 270.15,
                    "pressure_msl": 101325,
                    "precipitation": 1,
                },
                {
                    "time": "2026-10-25T02:00+01:00",
                    "temperature": 271.15,
                    "condition": "snowy",
                },
            ],
            "daily": [
                {
                    "date": "2026-10-25",
                    "temp_min": -5,
                    "temp_max": 0,
                    "risks": [],
                    "precip_probability": 95,
                    "sunrise": "2026-10-25T06:00Z",
                }
            ],
        },
        "musterstadt",
    )
    assert report.current == {
        "temperature": 0,
        "wind_speed": 10,
        "condition": "clear-night",
        "is_day": False,
    }
    assert report.station["station_wind_speed"] == 5.14444
    assert list(report.hourly.values()) == [
        {"temperature": -3, "pressure_msl": 1013.25, "precipitation": 25.4},
        {"temperature": -2, "condition": "snowy"},
    ]
    assert parse_document(as_document(report), report.location) == report


def base():
    return {
        "version": 1,
        "location": "local",
        "timezone": "Europe/Berlin",
        "valid_at": "2026-03-29T00:00+01:00",
        "kind": "model",
        "current": {"temperature": 1, "condition": "cloudy"},
    }


def test_metric_conversion_and_symbol():
    raw = base() | {
        "current": {
            "temperature": 32,
            "wind_speed": 0,
            "pressure_msl": 101.45,
            "weather_symbol": "cloudy2",
            "cloud_coverage": 7,
            "snow_height": 0.08,
            "sun_hours_1h": 30,
            "visibility": 12500,
            "wind_direction": 360,
            "wmo_code": 0,
        },
        "units": {
            "temperature": "°F",
            "pressure_msl": "kPa",
            "wind_speed": "mph",
            "visibility": "m",
            "cloud_coverage": "okta",
            "sun_hours_1h": "min",
            "snow_height": "m",
        },
    }
    assert parse_document(raw, "local").current == {
        "temperature": 0,
        "wind_speed": 0,
        "pressure_msl": 1014.5,
        "weather_symbol": "cloudy2",
        "cloud_coverage": 87.5,
        "snow_height": 8,
        "sun_hours_1h": 0.5,
        "visibility": 12.5,
        "wind_direction": 360,
        "wmo_code": 0,
    }


@pytest.mark.parametrize(
    "change",
    [
        {"version": True},
        {"location": "other"},
        {"timezone": "Mars/New_York"},
        {"timezone": "Europe/" + "a" * 640},
        {"kind": "unknown"},
        {"valid_at": "2026-01-01T10:00"},
        {"current": {}},
        {"current": {"temperature": True}},
        {"current": {"temperature": "NaN"}},
        {"current": {"wind_speed": "inf"}},
        {"current": {"humidity": 101}},
        {"current": {"wind_direction": 361}},
        {"current": {"temperature": -300}},
        {"current": {"pressure_msl": 100123}},
        {"current": {"wind_speed": -1}},
        {"current": {"precipitation_current": -0.1}},
        {"current": {"uv_index": -1}},
        {"current": {"wmo_code": 10.2}},
        {"current": {"is_day": 1}},
        {"current": {"condition": "warm"}},
        {"current": {"weather_symbol": False}},
        {"current": {"wmo_code": 0}, "units": {"wmo_code": "km"}},
        {"current": {"precipitation_1h": 1e308}, "units": {"precipitation_1h": "in"}},
        {"units": {"temperature": "unknown"}},
        {"station": {"station_temperature": -3}},
        {"hourly": [{"time": "2026-01-01T01:15Z"}]},
        {"hourly": [{"time": "2026-10-25T02:00:00+02:00"}, {"time": "2026-10-25T00:00:00Z"}]},
        {"daily": [{"date": "2026-01-01"}, {"date": "2026-01-01"}]},
        {"daily": [{"date": "2026-01-01", "temp_min": 5, "temp_max": 0}]},
        {"daily": [{"date": "2026-01-01", "risks": "thunderstorm"}]},
        {"daily": [{"date": date.fromordinal(739617 + i).isoformat()} for i in range(33)]},
    ],
)
def test_bad_structure_or_invalid_data_cannot_replace_the_cache(change):
    with pytest.raises(ProviderError, match="invalid_data"):
        parse_document(base() | change, "local")


@pytest.mark.parametrize(
    "change",
    [
        {"current": {"sun_hours_1h": 1.1}},
        {"station": {"station_sun_hours_1h": 1.5}, "station_time": "2026-03-28T15:00Z"},
        {"hourly": [{"time": "2026-03-29T00:00Z", "sun_hours": 1.01}]},
        {"daily": [{"date": "2026-03-29", "sun_hours": 24}]},
        {"daily": [{"date": "2026-03-29", "is_weekend": "false"}]},
        {"units": {"humidity": "okta"}, "current": {"humidity": 2}},
        {"units": []},
        {"daily": {}},
        {"hourly": {}},
        {"current": {"weather_symbol": " "}},
        {"current": {"condition": "sunny", "time": "not a time"}},
        {"current": {"temperature": 5, "bogus": None}},
    ],
)
def test_inconsistent_field_types_and_durations(change):
    with pytest.raises(ProviderError, match="invalid_data"):
        parse_document(base() | change, "local")
