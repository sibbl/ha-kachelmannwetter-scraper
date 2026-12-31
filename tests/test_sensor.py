"""Integration-facing registry, units and sources."""

from homeassistant.helpers import device_registry as dr
from homeassistant.helpers import entity_registry as er

from .conftest import DOMAIN, NOW, document, flow


def entity_id(hass, entry, key, platform="sensor"):
    registry = er.async_get(hass)
    result = registry.async_get_entity_id(platform, DOMAIN, f"{entry.entry_id}_{key}")
    assert result, key
    return result


def state(hass, entry, key, platform="sensor"):
    return hass.states.get(entity_id(hass, entry, key, platform))


async def test_location_has_one_device_and_distinct_sources(hass, entry):
    devices = dr.async_entries_for_config_entry(dr.async_get(hass), entry.entry_id)
    assert len(devices) == 1
    entities = er.async_entries_for_config_entry(er.async_get(hass), entry.entry_id)
    assert {e.device_id for e in entities} == {devices[0].id}
    assert len({e.unique_id for e in entities}) == len(entities)
    temp = state(hass, entry, "temperature")
    assert float(temp.state) == -2.5
    assert temp.attributes["unit_of_measurement"] == "°C"
    assert temp.attributes["device_class"] == "temperature"
    assert temp.attributes["state_class"] == "measurement"
    assert temp.attributes["source"] == "analysis"
    assert state(hass, entry, "station_temperature").attributes["source"] == "station"
    assert state(hass, entry, "wind_cardinal").state == "sw"
    assert state(hass, entry, "precipitation_1h").state in {"0", "0.0"}
    assert state(hass, entry, "rain_probability").state == "unknown"
    assert state(hass, entry, "risks_today").state == "0"
    assert state(hass, entry, "is_day", "binary_sensor").state == "on"
    assert state(hass, entry, "stale", "binary_sensor").state == "off"
    assert state(hass, entry, "prec_sum_3h").attributes["source"] == "calculated"
    assert float(state(hass, entry, "prec_sum_3h").state) == 0.6
    assert state(hass, entry, "precip_probability_tomorrow").attributes["date"] == "2027-01-01"
    assert state(hass, entry, "next_sunrise").state == "2027-01-01T07:00:00+00:00"
    assert float(state(hass, entry, "day_length").state) == 9
    assert state(hass, entry, "last_success").state == NOW.isoformat()


async def test_independent_locations_and_unload(hass, entry, local_file):
    second = document("dresden")
    second["current"]["temperature"] = 3.4
    local_file(second)
    other = (await flow(hass, "dresden", name="Dresden", groups=["current"]))["result"]
    assert float(state(hass, other, "temperature").state) == 3.4
    assert float(state(hass, entry, "temperature").state) == -2.5
    assert await hass.config_entries.async_unload(entry.entry_id)
    await hass.async_block_till_done()
    assert (
        state(hass, entry, "temperature") is None
        or state(hass, entry, "temperature").state == "unavailable"
    )
    assert float(state(hass, other, "temperature").state) == 3.4


async def test_dwd_only_registers_supported_keys_and_marks_derivations(
    hass, local_file, monkeypatch
):
    from .http import Requests
    from .test_dwd import CSV, KMZ

    http = Requests()
    http.add(KMZ)
    http.add(CSV)
    monkeypatch.setattr(
        "custom_components.kachelmannwetter_scraper.coordinator.async_get_clientsession",
        lambda hass: http.session,
    )
    entry = (await flow(hass, "10471", source="dwd"))["result"]
    registered = er.async_entries_for_config_entry(er.async_get(hass), entry.entry_id)
    keys = {e.unique_id.removeprefix(entry.entry_id + "_") for e in registered}
    assert not keys & {
        "station_leaf_wet",
        "soil_temperature",
        "risks_today",
        "trend_heat_days",
    }
    assert {"prec_sum_24h", "moon_phase", "temperature", "station_visibility"} <= keys
    assert state(hass, entry, "humidity").attributes["source"] == "calculated"
    assert state(hass, entry, "apparent_temperature").attributes["source"] == "calculated"
    assert state(hass, entry, "moon_phase").attributes["phase"] in {"waxing", "waning"}
    assert state(hass, entry, "station_visibility").attributes["source"] == "station"
    assert len(http.urls) == 2


async def test_dwd_pressure_difference_is_calculated_and_keeps_its_time_range(
    hass, local_file, monkeypatch
):
    from .http import Requests
    from .test_dwd import CSV, KMZ

    http = Requests()
    http.add(KMZ)
    http.add(CSV)
    monkeypatch.setattr(
        "custom_components.kachelmannwetter_scraper.coordinator.async_get_clientsession",
        lambda hass: http.session,
    )
    entry = (await flow(hass, "10471", source="dwd"))["result"]
    for _ in range(2):
        tendency = state(hass, entry, "station_pressure_change")
        assert float(tendency.state) == -0.3
        assert tendency.attributes["source"] == "calculated"
        assert tendency.attributes["provider"] == "dwd"
        assert tendency.attributes["unit_of_measurement"] == "hPa"
        assert tendency.attributes["pressure_reference"] == "mean_sea_level"
        assert tendency.attributes["period_start"] == "2026-12-31T12:00:00+00:00"
        assert tendency.attributes["measured_at"] == "2026-12-31T15:00:00+00:00"
        assert state(hass, entry, "station_pressure_msl").attributes["source"] == "station"
        assert await hass.config_entries.async_reload(entry.entry_id)
        await hass.async_block_till_done()
    assert len(http.urls) == 2
