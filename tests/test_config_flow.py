"""User and options flows as exercised by the HA frontend."""

import probatio
import pytest
from homeassistant.config_entries import ConfigEntryState
from homeassistant.data_entry_flow import InvalidData

from .conftest import DOMAIN, SITE, flow


async def test_setup_and_duplicate(hass, local_file):
    result = await flow(hass)
    assert result["type"] == "create_entry"
    entry = result["result"]
    assert entry.unique_id == "local:" + SITE
    assert entry.data == {"source": "local", "location": SITE}
    assert entry.options["interval"] == 60
    assert entry.state is ConfigEntryState.LOADED
    assert entry.runtime_data.data.report.current["temperature"] == -2.5
    duplicate = await flow(hass, name="Neuer Name")
    assert duplicate["reason"] == "already_configured"
    assert len(hass.config_entries.async_entries(DOMAIN)) == 1


async def test_invalid_location_without_network(hass, local_file):
    result = await flow(hass, "../wrong")
    assert result["type"] == "form"
    assert result["errors"] == {"base": "invalid_location"}
    assert not hass.config_entries.async_entries(DOMAIN)


async def test_config_uses_canonical_id_and_honors_minimum(hass, local_file):
    with pytest.raises(probatio.Invalid):
        await flow(hass, interval=59)
    result = await flow(hass, " MUSTERSTADT ", interval=60.5)
    assert result["errors"] == {"base": "invalid_settings"}
    hass.config_entries.flow.async_abort(result["flow_id"])
    valid = await flow(hass, " MUSTERSTADT ", interval=90)
    assert valid["result"].unique_id == "local:" + SITE
    assert valid["result"].options["interval"] == 90


async def test_enabling_and_disabling_groups_preserves_identity(hass, entry):
    from homeassistant.helpers import device_registry as dr
    from homeassistant.helpers import entity_registry as er

    from .test_sensor import entity_id

    original = entity_id(hass, entry, "temperature")
    station = entity_id(hass, entry, "station_temperature")
    registry = er.async_get(hass)
    station_entry = registry.async_update_entity(station, name="Meine Messung")
    await hass.async_block_till_done()
    (device,) = dr.async_entries_for_config_entry(dr.async_get(hass), entry.entry_id)
    for groups in (["current"], ["current", "station"]):
        result = await hass.config_entries.options.async_init(entry.entry_id)
        assert result["step_id"] == "init"
        result = await hass.config_entries.options.async_configure(
            result["flow_id"], {"name": "Mein Standort", "interval": 120, "groups": groups}
        )
        assert result["type"] == "create_entry"
        await hass.async_block_till_done(wait_background_tasks=True)
        assert entry.state is ConfigEntryState.LOADED
        assert entry.options["interval"] == 120
        assert entity_id(hass, entry, "temperature") == original
        (current,) = dr.async_entries_for_config_entry(dr.async_get(hass), entry.entry_id)
        assert current.id == device.id
        assert current.name == "Mein Standort"
        if "station" in groups:
            assert entity_id(hass, entry, "station_temperature") == station
            assert float(hass.states.get(station).state) == -2.7
            assert registry.async_get(station).id == station_entry.id
            assert registry.async_get(station).name == "Meine Messung"
        else:
            assert hass.states.get(station) is None
            assert registry.async_get(station) is None


async def test_invalid_options_name_is_not_saved(hass, entry):
    result = await hass.config_entries.options.async_init(entry.entry_id)
    result = await hass.config_entries.options.async_configure(
        result["flow_id"], {"name": "A" * 81, "interval": 60, "groups": []}
    )
    assert result["errors"] == {"base": "invalid_settings"}
    assert entry.title == "Musterstadt"


async def test_source_can_be_empty_when_flow_opens(hass, local_file):
    from .conftest import document

    local_file(document()).unlink()
    result = await flow(hass)
    assert result["errors"] == {"base": "invalid_location"}


async def test_reject_invalid_station_before_any_http(hass, local_file, monkeypatch):
    from .http import Requests

    http = Requests()
    monkeypatch.setattr(
        "custom_components.kachelmannwetter_scraper.coordinator.async_get_clientsession",
        lambda hass: http.session,
    )
    with pytest.raises(InvalidData) as exc:
        await flow(hass, "41000", source="dwd")
    assert exc.value.path == ["location"]
    assert not hass.config_entries.async_entries(DOMAIN)
    assert not http.urls


async def test_expired_data_is_not_accepted_at_setup(hass, local_file):
    from datetime import timedelta

    from .conftest import NOW, document

    local_file(document(now=NOW - timedelta(days=1)))
    result = await flow(hass)
    assert result["errors"] == {"base": "expired"}


async def test_rate_limit_at_setup_survives_resubmission(
    hass, local_file, freezer, monkeypatch
):
    from datetime import timedelta

    from .conftest import ALL_GROUPS, NOW
    from .http import Requests
    from .test_dwd import CSV, KMZ

    http = Requests()
    http.add(status=429, retry="7200")
    http.add(KMZ)
    http.add(CSV)
    monkeypatch.setattr(
        "custom_components.kachelmannwetter_scraper.coordinator.async_get_clientsession",
        lambda hass: http.session,
    )
    result = await flow(hass, "10471", source="dwd")
    assert result["errors"] == {"base": "rate_limited"}
    params = {"location": "10471", "name": "", "interval": 60, "groups": ALL_GROUPS}
    freezer.move_to(NOW + timedelta(minutes=75))
    again = await hass.config_entries.flow.async_configure(result["flow_id"], params)
    assert again["errors"] == result["errors"]
    assert len(http.urls) == 1
    hass.config_entries.flow.async_abort(result["flow_id"])
    blocked = await flow(hass, "10471", source="dwd")
    assert blocked["errors"] == result["errors"]
    assert len(http.urls) == 1
    freezer.move_to(NOW + timedelta(hours=2))
    done = await hass.config_entries.flow.async_configure(blocked["flow_id"], params)
    await hass.async_block_till_done()
    assert done["type"] == "create_entry"
    assert len(http.urls) == 3


async def test_station_only_form_limits_choices_to_known_stations(hass, local_file):
    result = await hass.config_entries.flow.async_init(DOMAIN, context={"source": "user"})
    form = await hass.config_entries.flow.async_configure(result["flow_id"], {"source": "dwd"})
    assert form["step_id"] == "station"
    station = form["data_schema"].schema["location"]
    assert station.config["custom_value"] is False
    assert len(station.config["options"]) == 206
    assert any(
        option["value"] == "10471" and "Leipzig-Holzhausen" in option["label"]
        for option in station.config["options"]
    )


async def test_opt_out_does_not_remove_other_entry_or_manually_disabled_entities(
    hass, entry, local_file
):
    from homeassistant.helpers import entity_registry as er

    from .conftest import document
    from .test_sensor import entity_id

    registry = er.async_get(hass)
    user_disabled = entity_id(hass, entry, "station_temperature")
    registry.async_update_entity(user_disabled, disabled_by=er.RegistryEntryDisabler.USER)
    await hass.async_block_till_done()
    local_file(document("sachsen"))
    other = (await flow(hass, "sachsen", name="Sachsen"))["result"]
    other_station = entity_id(hass, other, "station_temperature")
    for groups in (["current"], ["station"]):
        form = await hass.config_entries.options.async_init(entry.entry_id)
        await hass.config_entries.options.async_configure(
            form["flow_id"], {"interval": 60, "groups": groups}
        )
        await hass.async_block_till_done(wait_background_tasks=True)
        assert registry.async_get(other_station) is not None
        assert float(hass.states.get(other_station).state) == -2.7
    assert registry.async_get(user_disabled).disabled_by == er.RegistryEntryDisabler.USER


async def test_suggest_leipzig_station_from_local_config_and_default_options(
    hass, local_file, monkeypatch
):
    """Opening the list is offline. The default groups need only MOSMIX."""
    from homeassistant.helpers import entity_registry as er

    from custom_components.kachelmannwetter_scraper.provider.client import stations

    from .http import Requests
    from .test_dwd import KMZ

    # Exact coordinates of a published DWD station.
    _, latitude, longitude = (await hass.async_add_executor_job(stations))["10471"]
    await hass.config.async_update(latitude=latitude, longitude=longitude)
    http = Requests()
    http.add(KMZ)
    monkeypatch.setattr(
        "custom_components.kachelmannwetter_scraper.coordinator.async_get_clientsession",
        lambda hass: http.session,
    )
    start = await hass.config_entries.flow.async_init(DOMAIN, context={"source": "user"})
    form = await hass.config_entries.flow.async_configure(start["flow_id"], {"source": "dwd"})
    schema = form["data_schema"]
    assert schema.schema["location"].config["options"][0] == {
        "value": "10471",
        "label": "Leipzig-Holzhausen · 10471 · 0 km",
    }
    assert not http.urls
    result = await hass.config_entries.flow.async_configure(form["flow_id"], {})
    await hass.async_block_till_done()
    entry = result["result"]
    assert entry.title == "DWD Leipzig-Holzhausen"
    assert entry.unique_id == "dwd:10471"
    assert entry.options["interval"] == 60
    assert "station" not in entry.options["groups"]
    assert len(er.async_entries_for_config_entry(er.async_get(hass), entry.entry_id)) == 79
    duplicate = await flow(hass, "10471", source="dwd")
    assert duplicate["reason"] == "already_configured"
    assert len(http.urls) == 1 and http.urls[0].endswith("_10471.kmz")


async def test_no_optional_sensors_preserves_weather_and_health(hass, local_file):
    from homeassistant.helpers import entity_registry as er

    from .test_weather import get_forecast

    result = await flow(hass, groups=[])
    entry = result["result"]
    records = er.async_entries_for_config_entry(er.async_get(hass), entry.entry_id)
    assert len(records) == 11
    assert len({r.device_id for r in records}) == 1
    assert len(await get_forecast(hass, entry, "hourly")) == 48
    assert len(await get_forecast(hass, entry, "daily")) == 14


async def test_retry_after_seconds_start_when_the_second_response_arrives(
    hass, local_file, freezer, monkeypatch
):
    """Time spent obtaining both products must not shorten a server's pause."""
    from contextlib import asynccontextmanager
    from datetime import timedelta

    from .conftest import ALL_GROUPS, NOW
    from .http import Requests
    from .test_dwd import CSV, KMZ

    http = Requests()
    http.add(KMZ)
    http.add(status=429, retry="3600")
    http.add(KMZ)
    http.add(CSV)
    received = NOW + timedelta(seconds=14)

    @asynccontextmanager
    async def delayed_get(url, **kwargs):
        async with http.get(url, **kwargs) as response:
            if response.status == 429:
                freezer.move_to(received)
            yield response

    http.session.get = delayed_get
    monkeypatch.setattr(
        "custom_components.kachelmannwetter_scraper.coordinator.async_get_clientsession",
        lambda hass: http.session,
    )
    form = await flow(hass, "10471", source="dwd")
    assert form["errors"] == {"base": "rate_limited"}
    params = {"location": "10471", "interval": 60, "groups": ALL_GROUPS}
    freezer.move_to(received + timedelta(seconds=3599))
    blocked = await hass.config_entries.flow.async_configure(form["flow_id"], params)
    assert blocked["errors"] == form["errors"]
    assert len(http.urls) == 2
    freezer.move_to(received + timedelta(seconds=3600))
    done = await hass.config_entries.flow.async_configure(form["flow_id"], params)
    await hass.async_block_till_done()
    assert done["type"] == "create_entry"
    assert len(http.urls) == 4
