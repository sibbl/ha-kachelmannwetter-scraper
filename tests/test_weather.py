"""Call HA's forecast service instead of inspecting a legacy state attribute."""

from datetime import UTC, datetime, timedelta
from zoneinfo import ZoneInfo

import pytest

from .test_sensor import entity_id, state


async def get_forecast(hass, entry, kind):
    entity = entity_id(hass, entry, "weather", "weather")
    result = await hass.services.async_call(
        "weather",
        "get_forecasts",
        {"entity_id": entity, "type": kind},
        blocking=True,
        return_response=True,
    )
    return result[entity]["forecast"]


async def test_weather_cards_and_hourly_action(hass, entry):
    weather = state(hass, entry, "weather", "weather")
    assert weather.state == "snowy"
    assert weather.attributes["temperature"] == -2.5
    assert weather.attributes["apparent_temperature"] == -5
    assert weather.attributes["visibility"] == 10
    assert "forecast" not in weather.attributes
    hours = await get_forecast(hass, entry, "hourly")
    assert len(hours) == 48
    assert hours[0]["datetime"] == "2026-12-31T16:00:00+00:00"
    assert hours[0]["precipitation_probability"] == 20
    assert hours[0]["temperature"] == -3.5
    assert hours[0]["precipitation"] == 0.1
    assert hours[0]["condition"] == "snowy"


async def test_daily_action_respects_location_not_ha_timezone(hass, entry):
    days = await get_forecast(hass, entry, "daily")
    assert len(days) == 14
    assert days[0]["temperature"] == 2
    assert days[0]["templow"] == -5
    assert days[0]["precipitation"] == 0
    assert days[0]["temp_max_low"] == 1
    assert days[0]["temp_max_high"] == 4
    local = datetime.fromisoformat(days[1]["datetime"]).astimezone(ZoneInfo("Europe/Berlin"))
    assert local.isoformat() == "2027-01-01T00:00:00+01:00"


async def test_local_symbol_conversion_and_reference_forecast_extras(hass, local_file):
    from .conftest import document, flow

    doc = document()
    del doc["current"]["condition"]
    doc["current"]["weather_symbol"] = "partlycloudy2"
    hour = doc["hourly"][0]
    del hour["condition"]
    hour.update(
        weather_symbol="sunshine_night",
        sun_hours=0,
        prec_6h=1.5,
        snow_amount_12h=0,
        temp_min_6h=-8,
        wind_gust_3h=12.0,
    )
    day = doc["daily"][0]
    del day["condition"]
    day.update(
        weather_symbol="showers_heavy",
        prec_type="rain",
        sun_hours_relative=40,
        thunderstorm=False,
        is_weekend=False,
        weekday="Thursday",
    )
    local_file(doc)
    result = await flow(hass)
    assert result["type"] == "create_entry", result
    entry = result["result"]
    assert state(hass, entry, "weather", "weather").state == "partlycloudy"
    assert state(hass, entry, "condition").attributes["source"] == "calculated"
    assert state(hass, entry, "condition_today").state == "pouring"
    first = (await get_forecast(hass, entry, "hourly"))[0]
    assert first["condition"] == "clear-night"
    for field in ("sun_hours", "prec_6h", "snow_amount_12h", "temp_min_6h", "wind_gust_3h"):
        assert first[field] == hour[field]
    today = (await get_forecast(hass, entry, "daily"))[0]
    assert today["condition"] == "pouring"
    assert today["prec_type"] == "rain"
    assert today["is_weekend"] is False
    assert today["sun_hours_relative"] == 40
    assert today["thunderstorm"] is False


async def test_symbol_unknown_never_invents_condition_and_honors_explicit_values(
    hass, local_file
):
    from .conftest import document, flow

    doc = document()
    doc["current"]["weather_symbol"] = "sunshine"
    del doc["hourly"][0]["condition"]
    doc["hourly"][0]["weather_symbol"] = "unrecognized"
    local_file(doc)
    entry = (await flow(hass))["result"]
    assert state(hass, entry, "weather", "weather").state == "snowy"
    assert (await get_forecast(hass, entry, "hourly"))[0].get("condition") is None


async def test_open_cards_receive_new_forecasts_and_expiry_without_an_extra_read(
    hass, entry, local_file, freezer, monkeypatch
):
    """Use HA's subscription API, the same surface its frontend websocket listens to."""
    from homeassistant.components.weather.const import DATA_COMPONENT

    from custom_components.kachelmannwetter_scraper.provider.local import LocalProvider

    from .conftest import NOW, document
    from .test_coordinator import advance

    entity = hass.data[DATA_COMPONENT].get_entity(entity_id(hass, entry, "weather", "weather"))
    updates = {"hourly": [], "daily": []}
    unsubscribe = [
        entity.async_subscribe_forecast(kind, values.append)
        for kind, values in updates.items()
    ]
    calls = []
    read = LocalProvider.fetch

    async def counted(self, now):
        calls.append(now)
        return await read(self, now)

    monkeypatch.setattr(LocalProvider, "fetch", counted)
    try:
        await entity.async_update_listeners(None)
        assert len(updates["daily"][-1]) == 14
        assert len(updates["hourly"][-1]) == 48
        await advance(hass, freezer, timedelta(minutes=24))
        assert not calls
        assert len(updates["hourly"][-1]) == 47
        changed = document(now=NOW + timedelta(hours=1))
        changed["hourly"][0]["temperature"] = 11
        changed["daily"][0]["temp_max"] = 14
        path = local_file(changed)
        await advance(hass, freezer, timedelta(hours=1, seconds=2))
        assert len(calls) == 1
        assert updates["hourly"][-1][0]["temperature"] == 11
        assert updates["daily"][-1][0]["temperature"] == 14
        path.unlink()
        await advance(hass, freezer, timedelta(hours=2, seconds=3))
        assert updates["hourly"][-1] and updates["daily"][-1]
        await advance(hass, freezer, timedelta(hours=7, seconds=3))
        assert updates["hourly"][-1] is None
        assert updates["daily"][-1] is None
    finally:
        for cancel in unsubscribe:
            cancel()


async def test_forecast_standard_units_follow_registry_extra_fields_stay_native(hass, entry):
    from homeassistant.helpers import entity_registry as er

    weather_id = entity_id(hass, entry, "weather", "weather")
    registry = er.async_get(hass)
    registry.async_update_entity_options(
        weather_id,
        "weather",
        {"temperature_unit": "°F", "precipitation_unit": "in", "wind_speed_unit": "mph"},
    )
    await hass.async_block_till_done()
    current = hass.states.get(weather_id).attributes
    assert current["temperature_unit"] == "°F"
    assert 27 <= current["temperature"] <= 28
    assert current["wind_speed_unit"] == "mph"
    assert 5 < current["wind_speed"] < 6
    hours = await get_forecast(hass, entry, "hourly")
    days = await get_forecast(hass, entry, "daily")
    assert 25 <= hours[0]["temperature"] <= 26
    assert 35 <= days[0]["temperature"] <= 36
    assert days[0]["temp_max_low"] == 1


@pytest.mark.parametrize(
    ("date", "length", "fold_offsets"),
    [("2026-03-29", 23, []), ("2026-10-25", 25, [2, 1])],
)
async def test_real_weather_actions_across_berlin_clock_change(
    hass, local_file, freezer, date, length, fold_offsets
):
    """Use UTC keys through the service, including both 02:00 readings in October."""
    from .conftest import document, flow

    zone = ZoneInfo("Europe/Berlin")
    start = datetime.fromisoformat(date).replace(tzinfo=zone).astimezone(UTC)
    freezer.move_to(start)
    sample = document(now=start)
    sample["daily"] = []
    sample["hourly"] = [
        {
            "time": (start + timedelta(hours=i)).isoformat(),
            "temperature": i,
            "precipitation": 1,
            "condition": "cloudy",
        }
        for i in range(52)
    ]
    local_file(sample)
    entry = (await flow(hass))["result"]
    days = await get_forecast(hass, entry, "daily")
    assert len(days) == 2
    assert datetime.fromisoformat(days[0]["datetime"]) == start
    assert datetime.fromisoformat(days[1]["datetime"]) == start + timedelta(hours=length)
    assert days[0]["precipitation"] == length
    assert days[0]["temperature"] == length - 1
    assert days[0]["templow"] == 0
    assert float(state(hass, entry, "prec_sum_24h").state) == 24
    hours = await get_forecast(hass, entry, "hourly")
    times = [datetime.fromisoformat(row["datetime"]).astimezone(zone) for row in hours]
    assert len({t.astimezone(UTC) for t in times}) == 51
    offsets = [
        t.utcoffset().total_seconds() / 3600
        for t in times
        if t.date().isoformat() == date and t.hour == 2
    ]
    assert offsets == fold_offsets


async def test_minimal_station_file_has_no_synthetic_weather_or_run(hass, local_file):
    from .conftest import NOW, document, flow

    sample = document()
    for field in ("run", "station", "station_time", "daily", "hourly"):
        del sample[field]
    sample["kind"] = "station"
    sample["current"] = {"temperature": 0}
    local_file(sample)
    entry = (await flow(hass))["result"]
    weather = state(hass, entry, "weather", "weather")
    assert weather.state == "unknown"
    assert weather.attributes["temperature"] == 0
    assert weather.attributes["source"] == "station"
    assert "model_run" not in weather.attributes
    assert "humidity" not in weather.attributes
    assert state(hass, entry, "temperature").attributes["measured_at"] == NOW.isoformat()
    assert state(hass, entry, "station_temperature").state == "unknown"
    assert state(hass, entry, "model_run").state == "unknown"
    assert state(hass, entry, "is_day", "binary_sensor").state == "unknown"
    for kind in ("hourly", "daily"):
        assert not await get_forecast(hass, entry, kind)


async def test_daily_sensor_and_weather_action_mark_mixed_model_runs(hass, local_file):
    from .conftest import document, flow

    sample = document()
    sample["daily"] = []
    runs = ["2026-12-31T03:00:00+00:00", "2026-12-31T09:00:00+00:00"]
    for i, row in enumerate(sample["hourly"]):
        row["model_run"] = runs[0 if i < 10 else 1]
    local_file(sample)
    entry = (await flow(hass))["result"]
    days = await get_forecast(hass, entry, "daily")
    assert len(days) == 1
    assert days[0]["model_runs"] == runs
    temp = state(hass, entry, "temp_max_tomorrow")
    assert temp.attributes["model_runs"] == runs
    assert temp.attributes["source"] == "calculated"
    assert float(temp.state) == days[0]["temperature"] == -3.5
    assert state(hass, entry, "temp_max_today").state == "unknown"


async def test_hourly_night_icons_use_native_daytime_and_preserve_missing_values(
    hass, local_file
):
    """The native card uses is_daytime for a partly cloudy sun or moon icon."""
    from .conftest import document, flow

    doc = document()
    for hour, daylight in zip(doc["hourly"][:3], (False, True, None), strict=True):
        hour.update(condition="partlycloudy", is_day=daylight)
    local_file(doc)
    entry = (await flow(hass))["result"]
    first, second, third = (await get_forecast(hass, entry, "hourly"))[:3]
    assert first["is_daytime"] is first["is_day"] is False
    assert second["is_daytime"] is second["is_day"] is True
    assert "is_daytime" not in third and "is_day" not in third
    assert "is_daytime" not in (await get_forecast(hass, entry, "daily"))[0]


async def test_mosmix_forecasts_send_sunrise_and_sunset_to_the_native_card(
    hass, local_file, monkeypatch
):
    from .conftest import flow
    from .http import Requests
    from .test_dwd import KMZ

    http = Requests()
    http.add(KMZ)
    monkeypatch.setattr(
        "custom_components.kachelmannwetter_scraper.coordinator.async_get_clientsession",
        lambda hass: http.session,
    )
    entry = (await flow(hass, "10471", source="dwd", groups=[]))["result"]
    hours = await get_forecast(hass, entry, "hourly")
    days = entry.runtime_data.data.report.daily
    for hour in hours:
        stamp = datetime.fromisoformat(hour["datetime"])
        day = days[stamp.astimezone(ZoneInfo("Europe/Berlin")).date()]
        sunrise = datetime.fromisoformat(day["sunrise"])
        sunset = datetime.fromisoformat(day["sunset"])
        assert hour["is_daytime"] is (sunrise <= stamp < sunset)
    assert {hour["is_daytime"] for hour in hours} == {True, False}
    assert len(http.urls) == 1


async def test_live_snapshot_daily_totals_stop_at_the_last_complete_interval(
    hass, local_file, freezer
):
    """Replay the 15 UTC model run. The last day ends one precipitation hour early."""
    import json
    from decimal import Decimal

    from .conftest import flow
    from .test_dwd import FIXTURES

    doc = json.loads((FIXTURES / "10471-15z.json").read_text())
    freezer.move_to("2026-12-31T19:05:50+00:00")
    local_file(doc)
    entry = (await flow(hass, "10471", name="Leipzig-Holzhausen"))["result"]
    assert float(state(hass, entry, "temperature").state) == 5.7
    assert float(state(hass, entry, "station_temperature").state) == 4.8
    assert state(hass, entry, "forecast_hours").state == "243"
    hours = await get_forecast(hass, entry, "hourly")
    days = await get_forecast(hass, entry, "daily")
    assert len(hours) == 243
    assert len(days) == 10
    for row, original in zip(hours, doc["hourly"], strict=True):
        assert row["datetime"] == original["time"]
        assert row["temperature"] == original["temperature"]
        assert row["precipitation"] == original["precipitation"]

    # Group by local date, including the precipitation period ending at the
    # next midnight. Compute the check independently from the HA aggregation.
    zone = ZoneInfo(doc["timezone"])
    points = [
        (datetime.fromisoformat(row["time"]).astimezone(zone), row) for row in doc["hourly"]
    ]
    for index, forecast in enumerate(days, start=1):
        midnight = datetime(2027, 1, index, tzinfo=zone)
        assert datetime.fromisoformat(forecast["datetime"]) == midnight
        temperatures = [row["temperature"] for t, row in points if t.date() == midnight.date()]
        amounts = [
            Decimal(str(row["precipitation"]))
            for t, row in points
            if (t - timedelta(hours=1)).date() == midnight.date()
        ]
        assert len(temperatures) == 24
        assert forecast["temperature"] == max(temperatures)
        assert forecast["templow"] == min(temperatures)
        if index == 10:
            assert len(amounts) == 23
            assert "precipitation" not in forecast
        else:
            assert len(amounts) == 24
            assert forecast["precipitation"] == float(sum(amounts))
    assert days[0]["precipitation"] == 2.3
    assert days[3]["precipitation"] == 0
