"""Public keys, language files and the documented reference must agree."""

import json
from pathlib import Path

import pytest
from homeassistant.helpers import entity_registry as er
from homeassistant.helpers import translation

from custom_components.kachelmannwetter_scraper.catalog import SENSORS, dwd_source, html_source
from custom_components.kachelmannwetter_scraper.fields import (
    CONDITIONS,
    CURRENT_FIELDS,
    DAILY,
    STATION,
    TIMESTAMP,
)

from .conftest import ALL_GROUPS, DOMAIN, document, flow
from .test_sensor import state

ROOT = Path(__file__).resolve().parents[1]
COMPONENT = ROOT / "custom_components" / DOMAIN


def _strings(data, prefix=""):
    """Map dotted HA translation keys to the strings in a locale file."""
    strings = {}
    for key, value in data.items():
        if isinstance(value, dict):
            strings.update(_strings(value, f"{prefix}{key}."))
        else:
            strings[prefix + key] = value
    return strings


def test_translation_keys_are_complete_and_unique():
    english = json.loads((COMPONENT / "strings.json").read_text())
    assert json.loads((COMPONENT / "translations/en.json").read_text()) == english
    sensors = {s.key for s in SENSORS}
    assert len(sensors) == len(SENSORS) == 138
    assert sum(dwd_source(s) is not None for s in SENSORS) == 97
    assert sum(html_source(s) is not None for s in SENSORS) == 59
    for language in ("de", "en"):
        data = json.loads((COMPONENT / f"translations/{language}.json").read_text())
        assert _strings(data).keys() == _strings(english).keys()
        assert set(data["entity"]["sensor"]) == sensors
        assert set(data["entity"]["binary_sensor"]) == {"is_day", "stale"}
        assert set(data["selector"]["groups"]["options"]) == set(ALL_GROUPS)
        assert set(data["selector"]["source"]["options"]) == {
            "local",
            "dwd",
            "html",
            "kachelmannwetter",
        }
        assert len({d["name"] for d in data["entity"]["sensor"].values()}) == len(sensors)
    from homeassistant.components import weather

    assert {
        getattr(weather, name)
        for name in dir(weather)
        if name.startswith("ATTR_CONDITION_") and name != "ATTR_CONDITION_CLASS"
    } == CONDITIONS


@pytest.mark.parametrize(
    ("language", "temperature", "compass", "stale"),
    [("de", "Temperatur", "NO", "Daten veraltet"), ("en", "Temperature", "NE", "Stale data")],
)
async def test_ha_loads_every_ui_string_and_localizes_entities(
    hass, local_file, language, temperature, compass, stale
):
    """Verify HA's actual translation loader, including the config and options forms."""
    await hass.config.async_update(language=language)
    sample = document()
    sample["current"]["wind_direction"] = 45
    local_file(sample)
    entry = (await flow(hass))["result"]
    resources = json.loads((COMPONENT / f"translations/{language}.json").read_text())
    for category, expected in resources.items():
        loaded = await translation.async_get_translations(hass, language, category, {DOMAIN})
        for key, text in _strings(expected, f"component.{DOMAIN}.{category}.").items():
            assert text and loaded[key] == text

    assert state(hass, entry, "temperature").attributes["friendly_name"].endswith(temperature)
    alert = state(hass, entry, "stale", "binary_sensor")
    assert alert.attributes["friendly_name"].endswith(stale)
    direction = state(hass, entry, "wind_cardinal")
    assert direction.state == "ne"
    assert (
        translation.async_translate_state(
            hass, direction.state, "sensor", DOMAIN, "wind_cardinal", "enum"
        )
        == compass
    )


def test_all_reference_rows_have_a_defined_outcome():
    reference = (ROOT / "docs/referenz.md").read_text()
    rows = [
        line.split("|")
        for line in reference.splitlines()
        if line.startswith("| `") and line.count("|") == 9
    ]
    assert len(rows) == len({row[1] for row in rows}) == 95
    mapped = {row[6].strip(" `") for row in rows}
    assert len(mapped) == 95
    assert mapped - {s.key for s in SENSORS} == {"is_day", "weather", "Entfällt"}
    supported = {s.key for s in SENSORS if dwd_source(s)} | {"weather", "is_day"}
    assert len(mapped & supported) == 58
    assert {
        row[6].strip(" `") for row in rows if row[8].strip() != "\N{EN DASH}"
    } == mapped & supported
    html = {s.key for s in SENSORS if html_source(s)} | {"weather", "is_day"}
    assert {
        row[6].strip(" `") for row in rows if row[7].strip() != "\N{EN DASH}"
    } == mapped & html


def _all_values(fields):
    values = {}
    for key, unit in fields.items():
        if unit == TIMESTAMP:
            values[key] = "2026-12-31T16:00:00Z"
        elif key in ("is_day", "is_weekend", "thunderstorm"):
            values[key] = False
        elif key == "condition":
            values[key] = "snowy"
        elif key == "risks":
            values[key] = ["snow"]
        elif unit is None and key not in {"uv_index", "wmo_code"}:
            values[key] = "snow"
        elif unit == "hPa":
            values[key] = 1000 if key != "station_pressure_change" else -2
        else:
            values[key] = 1
    return values


async def test_every_registered_entity_can_publish_a_non_missing_value(hass, local_file):
    data = document()
    data["current"] = _all_values(CURRENT_FIELDS)
    data["station"] = _all_values(STATION)
    data["daily"][0].update(_all_values(DAILY))
    data["daily"][0]["sunrise"] = "2026-12-31T15:40:00Z"
    local_file(data)
    result = await flow(hass)
    assert result["type"] == "create_entry", result
    entry = result["result"]
    registered = er.async_entries_for_config_entry(er.async_get(hass), entry.entry_id)
    assert len(registered) == 141
    for spec in SENSORS:
        sensor = state(hass, entry, spec.key)
        assert sensor.state not in ("unknown", "unavailable"), spec.key
        assert sensor.attributes.get("friendly_name"), spec.key
    assert state(hass, entry, "weather", "weather").state == "snowy"
    for key in ["is_day", "stale"]:
        assert state(hass, entry, key, "binary_sensor").state == "off"


def test_custom_icons_and_weather_states_match_the_ha_options():
    icons = json.loads((COMPONENT / "icons.json").read_text())["entity"]
    assert icons["binary_sensor"]["is_day"]["state"]["on"] == "mdi:weather-sunny"
    assert set(icons["sensor"]) <= {s.key for s in SENSORS}
    for lang in ("de", "en"):
        data = json.loads((COMPONENT / "translations" / f"{lang}.json").read_text())
        sensors = data["entity"]["sensor"]
        for key in (
            "condition",
            "condition_today",
            "condition_tomorrow",
            "condition_day_after_tomorrow",
        ):
            assert (
                set(sensors[key]["state"]) == set(icons["sensor"][key]["state"]) == CONDITIONS
            )
        assert len(sensors["wind_cardinal"]["state"]) == 16


async def test_weather_and_cardinal_enum_options_have_translations(hass, entry):
    for key in (
        "wind_cardinal",
        "condition",
        "condition_today",
        "condition_tomorrow",
        "condition_day_after_tomorrow",
    ):
        attrs = state(hass, entry, key).attributes
        assert attrs["device_class"] == "enum"
        assert state(hass, entry, key).state in attrs["options"]
        for lang in ("de", "en"):
            data = json.loads((COMPONENT / "translations" / f"{lang}.json").read_text())
            assert set(attrs["options"]) == set(data["entity"]["sensor"][key]["state"])
