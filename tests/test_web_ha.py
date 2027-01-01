"""HA setup, retries, safe diagnostics and private weather replay with no network."""

import json
from contextlib import asynccontextmanager
from datetime import timedelta
from shutil import copy2
from unittest.mock import AsyncMock

import pytest
from homeassistant.config_entries import ConfigEntryState
from homeassistant.helpers import device_registry as dr
from homeassistant.helpers import entity_registry as er

from custom_components.kachelmannwetter_scraper import config_flow
from custom_components.kachelmannwetter_scraper.diagnostics import (
    async_get_config_entry_diagnostics,
)
from custom_components.kachelmannwetter_scraper.provider import ProviderError
from custom_components.kachelmannwetter_scraper.provider.access import ChartRequest
from custom_components.kachelmannwetter_scraper.provider.browser import PlaywrightPageLoader
from custom_components.kachelmannwetter_scraper.provider.transport import CurlPageLoader

from .conftest import DOMAIN
from .ha import common
from .http import Requests
from .test_coordinator import advance
from .test_dwd import KMZ
from .test_sensor import state
from .test_transport import PROXY
from .test_weather import get_forecast
from .test_website import LOCATION
from .test_website import PAGE as URL

SOURCE = "kachelmannwetter"


@pytest.fixture
def network(monkeypatch):
    http = Requests()
    # pytest-socket does not intercept native libcurl. Always isolate that boundary.
    http.native = AsyncMock(side_effect=AssertionError("Unexpected curl request"))
    monkeypatch.setattr(CurlPageLoader, "load", http.native)
    http.routes = []

    @asynccontextmanager
    async def record(url, **kwargs):
        http.routes.append(kwargs["proxy"])
        async with http.get(url, **kwargs) as result:
            yield result

    http.session.get = record
    monkeypatch.setattr(
        "custom_components.kachelmannwetter_scraper.coordinator.async_get_clientsession",
        lambda hass: http.session,
    )
    monkeypatch.setattr(
        "custom_components.kachelmannwetter_scraper.coordinator.async_create_clientsession",
        lambda hass, **kwargs: http.session,
    )
    return http


async def open_form(hass, source=SOURCE):
    start = await hass.config_entries.flow.async_init(DOMAIN, context={"source": "user"})
    return await hass.config_entries.flow.async_configure(start["flow_id"], {"source": source})


async def setup_web(hass, **options):
    form = await open_form(hass)
    assert form["step_id"] == "web"
    assert set(form["data_schema"].schema) == {
        "location",
        "name",
        "interval",
        "groups",
        "proxy",
        "engine",
        "trend",
    }
    result = await hass.config_entries.flow.async_configure(
        form["flow_id"], {"location": URL, **options}
    )
    await hass.async_block_till_done()
    return result


async def change(hass, entry, **settings):
    flow = await hass.config_entries.options.async_init(entry.entry_id)
    result = await hass.config_entries.options.async_configure(flow["flow_id"], settings)
    await hass.async_block_till_done(wait_background_tasks=True)
    return result


@pytest.mark.parametrize(
    ("options", "error"),
    [
        (
            {"location": "https://example.invalid/de/vorhersage/123-test/kompakt1x1"},
            "invalid_location",
        ),
        ({"proxy": PROXY.replace("://", "://test:private@")}, "invalid_proxy"),
        ({"proxy": "invalid:/path"}, "invalid_proxy"),
    ],
)
async def test_invalid_web_settings_have_no_side_effects(
    hass, local_file, network, options, error
):
    result = await setup_web(hass, **options)
    assert result["type"] == "form" and result["errors"] == {"base": error}
    for key in result["data_schema"].schema:
        assert "private" not in str(key.description)
    assert not hass.config_entries.async_entries(DOMAIN)
    assert not network.urls


async def test_missing_engine_has_no_fallback(hass, local_file, network, monkeypatch):
    monkeypatch.setattr(
        config_flow,
        "playwright_api",
        AsyncMock(side_effect=ProviderError("browser_unavailable")),
    )
    form = await setup_web(hass, engine="playwright")
    assert form["errors"] == {"base": "browser_unavailable"}
    assert not network.urls


async def test_options_validate_proxy_change_remove_and_update_dwd(
    hass, local_file, network, freezer
):
    network.add(KMZ)
    network.add(KMZ)
    form = await open_form(hass, "dwd")
    assert "proxy" in form["data_schema"].schema
    result = await hass.config_entries.flow.async_configure(
        form["flow_id"], {"location": "10471", "proxy": PROXY}
    )
    await hass.async_block_till_done()
    entry = result["result"]
    assert entry.options["proxy"] == PROXY and network.routes == [PROXY]
    invalid = await change(hass, entry, proxy=PROXY.replace("://", "://test:private@"))
    assert invalid["errors"] == {"base": "invalid_proxy"}
    hass.config_entries.options.async_abort(invalid["flow_id"])
    assert entry.options["proxy"] == PROXY
    clear = await change(hass, entry, proxy="")
    assert clear["type"] == "create_entry" and "proxy" not in entry.options
    assert network.routes == [PROXY]
    await advance(hass, freezer, timedelta(hours=1, seconds=2))
    assert network.routes == [PROXY, None]


@pytest.mark.parametrize(
    ("body", "status", "code"),
    [
        (b"<html>No forecast</html>", 200, "invalid_data"),
        (b"<title>Access Denied</title>", 200, "forbidden"),
        (b"", 403, "forbidden"),
        (b"", 404, "invalid_location"),
        (b"", 429, "rate_limited"),
        (b"", 500, "http_error"),
    ],
)
async def test_no_preflight_even_when_first_document_is_missing(
    hass, local_file, network, body, status, code
):
    network.add(body, status=status)
    result = await setup_web(hass, engine="aiohttp", location=URL + "?ignored=private#section")
    assert result["type"] == "create_entry"
    entry = result["result"]
    assert entry.data == {"source": SOURCE, "location": LOCATION}
    assert entry.state is ConfigEntryState.LOADED
    assert state(hass, entry, "connection_status").state == code
    assert state(hass, entry, "weather", "weather").state == "unavailable"
    assert state(hass, entry, "temperature").state == "unavailable"
    assert state(hass, entry, "stale", "binary_sensor").state == "on"
    await entry.runtime_data.async_request_refresh()
    assert await hass.config_entries.async_reload(entry.entry_id)
    await hass.async_block_till_done()
    assert network.urls == [ChartRequest(LOCATION).url]
    assert state(hass, entry, "connection_status").state == code


async def _at(hass, freezer, time):
    freezer.move_to(time)
    common.async_fire_time_changed(hass, time)
    await hass.async_block_till_done(wait_background_tasks=True)


async def test_default_native_client_no_probe_and_no_retries_after_denial(
    hass, local_file, network, freezer
):
    network.native.side_effect = ProviderError("forbidden")
    result = await setup_web(hass)
    entry = result["result"]
    assert entry.options["engine"] == "curl_cffi"
    assert entry.options["trend"] is True
    assert isinstance(entry.runtime_data.provider.loader, CurlPageLoader)
    assert state(hass, entry, "connection_status").state == "forbidden"
    assert entry.runtime_data.update_interval is None
    assert (await async_get_config_entry_diagnostics(hass, entry))["next_attempt"] is None
    assert (await change(hass, entry, engine="aiohttp", proxy=PROXY))["type"] == "create_entry"
    await advance(hass, freezer, timedelta(hours=30))
    await entry.runtime_data.async_request_refresh()
    assert not network.urls
    network.native.assert_awaited_once_with(ChartRequest(LOCATION))
    assert state(hass, entry, "weather", "weather").state == "unavailable"
    assert state(hass, entry, "connection_status").state == "forbidden"


async def test_default_location_aliases_and_independent_sites(hass, local_file, network):
    network.native.side_effect = ProviderError("cannot_connect")
    one = (await setup_web(hass))["result"]
    assert one.unique_id == SOURCE + ":1"
    assert (await setup_web(hass, location="1-alias"))["reason"] == "already_configured"
    two = (await setup_web(hass, location="2-other"))["result"]
    assert one.entry_id != two.entry_id and two.unique_id == SOURCE + ":2"
    assert network.native.await_count == 2
    assert (
        state(hass, one, "temperature").entity_id != state(hass, two, "temperature").entity_id
    )


@pytest.mark.parametrize("engine", ["playwright", "playwright_chrome", "auto"])
async def test_opt_in_browser_composition(hass, local_file, network, monkeypatch, engine):
    monkeypatch.setattr(config_flow, "playwright_api", AsyncMock())
    pages = AsyncMock(side_effect=ProviderError("browser_unavailable"))
    monkeypatch.setattr(PlaywrightPageLoader, "load", pages)
    network.native.side_effect = None
    network.native.return_value = b"<title>Challenge Validation</title>"
    result = await setup_web(hass, engine=engine, proxy=PROXY)
    entry = result["result"]
    provider = entry.runtime_data.provider
    browser = provider.browser if engine == "auto" else provider.loader
    assert isinstance(browser, PlaywrightPageLoader)
    assert browser.proxy == PROXY
    assert browser.channel == ("chrome" if engine != "playwright" else None)
    pages.assert_awaited_once_with(ChartRequest(LOCATION))
    assert network.native.await_count == int(engine == "auto")
    assert state(hass, entry, "connection_status").state == "browser_unavailable"
    assert not network.urls


async def test_real_reports_restart_options_timers_and_recovery(
    hass, local_file, network, freezer, capture, caplog, hass_storage
):
    freezer.move_to(capture.now)
    network.native.side_effect = [capture.compact, capture.trend]
    result = await setup_web(hass, location=capture.location, name="Private test", proxy=PROXY)
    assert result["type"] == "create_entry"
    entry = result["result"]
    assert entry.state is ConfigEntryState.LOADED
    assert len(dr.async_entries_for_config_entry(dr.async_get(hass), entry.entry_id)) == 1
    registered = er.async_entries_for_config_entry(er.async_get(hass), entry.entry_id)
    assert len({entity.device_id for entity in registered}) == 1 and len(registered) == 62
    assert not any("station_temperature" in entity.unique_id for entity in registered)
    weather = state(hass, entry, "weather", "weather")
    assert weather.attributes["source"] == "model" and weather.attributes["provider"] == SOURCE
    assert state(hass, entry, "data_source").state == SOURCE
    report = entry.runtime_data.data.report
    if not report.current:
        assert (
            weather.state == "unknown" and state(hass, entry, "temperature").state == "unknown"
        )
    hourly = await get_forecast(hass, entry, "hourly")
    daily = await get_forecast(hass, entry, "daily")
    assert len(hourly) >= 24 and len(daily) == 14
    assert daily[0]["temp_max_low"] <= daily[0]["temp_max_high"]
    assert float(state(hass, entry, "prec_sum_3h").state) == pytest.approx(
        sum(row["precipitation"] for row in hourly[:3])
    )
    assert state(hass, entry, "prec_sum_3h").attributes["source"] == "calculated"
    assert "model_run" in state(hass, entry, "temp_max_tomorrow").attributes
    await entry.runtime_data.async_refresh()
    assert await hass.config_entries.async_reload(entry.entry_id)
    await hass.async_block_till_done()
    assert await get_forecast(hass, entry, "daily") == daily
    diag = json.dumps(await async_get_config_entry_diagnostics(hass, entry))
    assert all(
        v not in diag
        for v in (
            PROXY,
            "proxy.example",
            capture.location,
            capture.location.partition("-")[0],
            "https://",
            entry.title,
        )
    )
    saved = json.dumps(hass_storage[f"{DOMAIN}.{entry.entry_id}"])
    assert "proxy.example" not in saved and "<script" not in saved and "https://" not in saved
    assert "proxy.example" not in caplog.text
    changed = await change(
        hass, entry, engine="aiohttp", proxy=PROXY, name="Other", trend=False
    )
    assert changed["type"] == "create_entry"
    assert state(hass, entry, "weather", "weather").entity_id == weather.entity_id
    assert network.native.await_count == 2 and not network.urls
    start = report.valid_at + timedelta(hours=1)
    await _at(hass, freezer, start)
    projected = state(hass, entry, "temperature")
    assert float(projected.state) == report.hourly[start]["temperature"]
    assert projected.attributes["model_run"] == report.run.isoformat()
    for key in ("apparent_temperature", "precipitation_1h", "condition"):
        assert state(hass, entry, key).attributes["source"] == "calculated"
    assert state(hass, entry, "is_day", "binary_sensor").attributes["source"] == "calculated"
    assert (
        "apparent_temperature"
        in state(hass, entry, "weather", "weather").attributes["calculated_fields"]
    )
    for sensor, keys in (
        ("precipitation_1h", ("rain_amount", "snow_amount")),
        ("precip_probability", ("prec_prob_1mm", "prec_prob_10mm")),
    ):
        attrs = state(hass, entry, sensor).attributes
        for key in keys:
            assert attrs.get(key) == report.hourly[start].get(key)
    assert not network.urls
    network.add(status=500)
    await _at(hass, freezer, capture.now + timedelta(hours=1, seconds=2))
    assert state(hass, entry, "connection_status").state == "http_error"
    assert state(hass, entry, "stale", "binary_sensor").state == "on"
    assert (await get_forecast(hass, entry, "hourly"))[0] == hourly[1]
    assert network.routes == [PROXY]
    network.add(capture.compact)
    await _at(hass, freezer, capture.now + timedelta(hours=2, seconds=5))
    assert state(hass, entry, "connection_status").state == "ok"
    assert state(hass, entry, "stale", "binary_sensor").state == "off"
    assert network.urls == [ChartRequest(capture.location).url] * 2
    assert network.routes == [PROXY] * 2 and network.native.await_count == 2
    assert len(await get_forecast(hass, entry, "daily")) < 14
    assert await hass.config_entries.async_unload(entry.entry_id)
    await _at(hass, freezer, capture.now + timedelta(hours=4))
    assert len(network.urls) == 2


async def test_real_saved_files_offline_flow(
    hass, local_file, network, freezer, capture, tmp_path
):
    freezer.move_to(capture.now)
    for name, suffix in (("compact.html", ".html"), ("trend.html", ".trend.html")):
        copy2(capture.root / name, tmp_path / DOMAIN / (capture.location + suffix))
    form = await open_form(hass, "html")
    assert "proxy" not in form["data_schema"].schema
    result = await hass.config_entries.flow.async_configure(
        form["flow_id"], {"location": capture.location}
    )
    await hass.async_block_till_done()
    entry = result["result"]
    assert state(hass, entry, "connection_status").state == "ok"
    assert len(await get_forecast(hass, entry, "daily")) == 14
    assert not network.urls and not network.native.await_count


async def test_declined_first_request_exposes_only_diagnostics(hass, local_file, network):
    from custom_components.kachelmannwetter_scraper.binary_sensor import IsDay
    from custom_components.kachelmannwetter_scraper.catalog import SENSORS
    from custom_components.kachelmannwetter_scraper.sensor import WeatherSensor
    from custom_components.kachelmannwetter_scraper.weather import ForecastWeather

    network.native.side_effect = ProviderError("forbidden")
    entry = (await setup_web(hass))["result"]
    weather = ForecastWeather(entry, "weather")
    assert not weather.available and weather.condition is None
    assert weather.extra_state_attributes == {}
    day = IsDay(entry, "is_day")
    assert day.is_on is None and day.extra_state_attributes == {}
    spec = next(spec for spec in SENSORS if spec.key == "temperature")
    value = WeatherSensor(entry, spec)
    assert not value.available and value.native_value is None
    assert value.extra_state_attributes == {}
    assert state(hass, entry, "data_age").state == "unknown"
    assert state(hass, entry, "last_success").state == "unknown"
    assert state(hass, entry, "last_attempt").state != "unknown"
    assert state(hass, entry, "consecutive_errors").state == "1"
    assert state(hass, entry, "forecast_hours").state == "unknown"
    network.native.assert_awaited_once()


async def test_outdated_client_or_source_does_not_make_an_unintended_request(
    hass, local_file, network
):
    from custom_components.kachelmannwetter_scraper.coordinator import provider_for

    with pytest.raises(ProviderError, match="invalid_settings"):
        provider_for(hass, SOURCE, LOCATION, False, engine="outdated")
    with pytest.raises(ProviderError, match="invalid_location"):
        provider_for(hass, "outdated", LOCATION, False)
    assert not network.urls
    network.native.assert_not_awaited()


async def test_trend_retry_after_keeps_last_complete_pair_across_reload(
    hass, local_file, freezer, network, capture
):
    freezer.move_to(capture.now)
    retry = capture.now + timedelta(hours=5)
    network.native.side_effect = [
        capture.compact,
        capture.trend,
        capture.compact,
        ProviderError("rate_limited", retry),
        capture.compact,
        capture.trend,
    ]
    entry = (await setup_web(hass, location=capture.location))["result"]
    first = entry.runtime_data.data
    assert not first.failures
    await _at(hass, freezer, capture.now + timedelta(hours=1, seconds=2))
    assert network.native.await_count == 4
    assert entry.runtime_data.data.report is first.report
    assert state(hass, entry, "connection_status").state == "rate_limited"
    assert state(hass, entry, "stale", "binary_sensor").state == "on"
    assert await hass.config_entries.async_reload(entry.entry_id)
    await _at(hass, freezer, retry - timedelta(seconds=1))
    await entry.runtime_data.async_refresh()
    assert network.native.await_count == 4
    assert entry.runtime_data.data.report == first.report
    assert len(await get_forecast(hass, entry, "daily")) >= 13
    await _at(hass, freezer, retry + timedelta(seconds=3))
    assert network.native.await_count == 6
    assert state(hass, entry, "connection_status").state == "ok"
    assert state(hass, entry, "stale", "binary_sensor").state == "off"
    assert entry.runtime_data.data.retry_after is None
