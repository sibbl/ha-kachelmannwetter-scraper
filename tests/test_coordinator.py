"""Simulate HA timers, failure and restoration through actual configuration entries."""

from datetime import timedelta

from .conftest import DOMAIN, NOW, document, flow
from .ha import common
from .http import Requests
from .test_dwd import CSV, KMZ
from .test_sensor import state
from .test_weather import get_forecast


async def advance(hass, freezer, elapsed):
    now = NOW + elapsed
    freezer.move_to(now)
    common.async_fire_time_changed(hass, now)
    await hass.async_block_till_done(wait_background_tasks=True)


async def test_one_fetch_per_hour_even_after_reload(hass, local_file, freezer, monkeypatch):
    http = Requests()
    for _ in range(3):
        http.add(KMZ)
        http.add(CSV)
    monkeypatch.setattr(
        "custom_components.kachelmannwetter_scraper.coordinator.async_get_clientsession",
        lambda hass: http.session,
    )
    result = await flow(hass, "10471", source="dwd")
    assert result["type"] == "create_entry", result
    entry = result["result"]
    assert float(state(hass, entry, "temperature").state) == 7
    assert float(state(hass, entry, "station_temperature").state) == 8.2
    assert len(http.urls) == 2
    await get_forecast(hass, entry, "daily")
    await get_forecast(hass, entry, "hourly")
    for _ in range(2):
        assert await hass.config_entries.async_reload(entry.entry_id)
        await hass.async_block_till_done()
        await entry.runtime_data.async_request_refresh()
    assert len(http.urls) == 2
    await advance(hass, freezer, timedelta(minutes=59))
    assert len(http.urls) == 2
    await advance(hass, freezer, timedelta(hours=1, seconds=2))
    assert len(http.urls) == 4
    assert float(state(hass, entry, "temperature").state) == 6.5
    await advance(hass, freezer, timedelta(hours=2, seconds=5))
    assert len(http.urls) == 6
    assert await hass.config_entries.async_unload(entry.entry_id)
    await advance(hass, freezer, timedelta(hours=4))
    assert len(http.urls) == 6


async def test_cached_data_and_exponential_backoff(hass, entry, local_file, freezer):
    path = local_file(document())
    path.write_text("<html>outage</html>")
    await advance(hass, freezer, timedelta(hours=1, seconds=2))
    assert state(hass, entry, "connection_status").state == "invalid_data"
    assert state(hass, entry, "stale", "binary_sensor").state == "on"
    assert state(hass, entry, "temperature").attributes["stale"] is True
    assert float(state(hass, entry, "temperature").state) == -2.5
    assert state(hass, entry, "last_success").state == NOW.isoformat()
    assert await hass.config_entries.async_reload(entry.entry_id)
    await hass.async_block_till_done()
    assert state(hass, entry, "consecutive_errors").state == "1"
    assert float(state(hass, entry, "temperature").state) == -2.5
    await advance(hass, freezer, timedelta(hours=2, seconds=5))
    assert state(hass, entry, "consecutive_errors").state == "2"
    await advance(hass, freezer, timedelta(hours=3, seconds=8))
    assert state(hass, entry, "consecutive_errors").state == "2"
    await advance(hass, freezer, timedelta(hours=4, seconds=10))
    assert state(hass, entry, "consecutive_errors").state == "3"
    await advance(hass, freezer, timedelta(hours=6, seconds=15))
    assert state(hass, entry, "temperature").state == "unavailable"
    assert state(hass, entry, "weather", "weather").state == "unavailable"
    assert state(hass, entry, "consecutive_errors").state == "3"
    fresh = document(now=NOW + timedelta(hours=8))
    fresh["current"]["temperature"] = 3.1
    local_file(fresh)
    await advance(hass, freezer, timedelta(hours=8, seconds=20))
    assert float(state(hass, entry, "temperature").state) == 3.1
    assert state(hass, entry, "consecutive_errors").state == "0"
    assert state(hass, entry, "stale", "binary_sensor").state == "off"


async def test_retry_after_applies_to_manual_refresh_and_survives_reload(
    hass, local_file, freezer, monkeypatch
):
    http = Requests()
    http.add(KMZ)
    http.add(status=429, retry="10800")
    http.add(KMZ)
    monkeypatch.setattr(
        "custom_components.kachelmannwetter_scraper.coordinator.async_get_clientsession",
        lambda hass: http.session,
    )
    entry = (await flow(hass, "10471", source="dwd", groups=["current"]))["result"]
    await advance(hass, freezer, timedelta(hours=1, seconds=1))
    assert len(http.urls) == 2
    assert state(hass, entry, "connection_status").state == "rate_limited"
    assert await hass.config_entries.async_reload(entry.entry_id)
    await advance(hass, freezer, timedelta(hours=3))
    await entry.runtime_data.async_refresh()
    assert len(http.urls) == 2
    await advance(hass, freezer, timedelta(hours=4, seconds=3))
    assert len(http.urls) == 3
    assert state(hass, entry, "connection_status").state == "ok"


async def test_remove_purges_private_cache(hass, entry, hass_storage):
    key = f"{DOMAIN}.{entry.entry_id}"
    assert key in hass_storage
    await hass.config_entries.async_remove(entry.entry_id)
    await hass.async_block_till_done()
    assert key not in hass_storage


async def test_rollover_at_exact_solar_event_and_midnight_without_fetch(
    hass, local_file, freezer
):
    from datetime import UTC, datetime

    sample = document()
    sample["daily"][0]["sunset"] = "2026-12-31T15:37:23Z"
    local_file(sample)
    entry = (await flow(hass, interval=480))["result"]
    assert state(hass, entry, "next_sunset").state == "2026-12-31T15:37:23+00:00"
    await advance(hass, freezer, timedelta(seconds=3))
    assert state(hass, entry, "is_day", "binary_sensor").state == "on"
    await advance(hass, freezer, timedelta(seconds=24))
    assert state(hass, entry, "is_day", "binary_sensor").state == "off"
    assert state(hass, entry, "next_sunset").state == "2027-01-01T16:00:00+00:00"
    assert state(hass, entry, "last_attempt").state == NOW.isoformat()
    await advance(hass, freezer, datetime(2026, 12, 31, 23, 0, 1, tzinfo=UTC) - NOW)
    assert state(hass, entry, "temp_max_today").attributes["date"] == "2027-01-01"
    assert state(hass, entry, "last_attempt").state == NOW.isoformat()


async def test_no_window_is_reported_as_zero_when_its_hours_are_missing(hass, local_file):
    sample = document()
    sample["hourly"] = []
    del sample["daily"][0]["risks"]
    sample["current"].pop("is_day")
    sample["daily"][0].pop("sunset")
    local_file(sample)
    entry = (await flow(hass))["result"]
    assert state(hass, entry, "forecast_hours").state == "unknown"
    assert state(hass, entry, "prec_sum_1h").state == "unknown"
    assert state(hass, entry, "risks_today").state == "unknown"
    assert state(hass, entry, "is_day", "binary_sensor").state == "unknown"


async def test_cached_dwd_model_rolls_at_exact_hour_without_station_or_http(
    hass, local_file, freezer, monkeypatch
):
    http = Requests()
    http.add(KMZ)
    http.add(CSV)
    monkeypatch.setattr(
        "custom_components.kachelmannwetter_scraper.coordinator.async_get_clientsession",
        lambda hass: http.session,
    )
    entry = (await flow(hass, "10471", source="dwd", interval=180))["result"]
    first = state(hass, entry, "last_attempt").state
    assert float(state(hass, entry, "temperature").state) == 7.0
    await advance(hass, freezer, timedelta(minutes=23, seconds=1))
    temperature = state(hass, entry, "temperature")
    assert float(temperature.state) == 6.5
    assert temperature.attributes["valid_at"] == "2026-12-31T16:00:00+00:00"
    weather = state(hass, entry, "weather", "weather")
    assert weather.attributes["valid_at"] == temperature.attributes["valid_at"]
    assert weather.attributes["temperature"] == 6.5
    assert weather.attributes["source"] == "model"
    assert weather.attributes["calculated_fields"] == [
        "apparent_temperature",
        "condition",
        "humidity",
    ]
    assert state(hass, entry, "last_attempt").state == first
    assert float(state(hass, entry, "station_temperature").state) == 8.2
    assert len(http.urls) == 2


async def test_failed_first_fetch_without_cache_is_visible_and_recovers(
    hass, local_file, freezer, hass_storage
):
    from .conftest import ALL_GROUPS, SITE

    local_file(document()).unlink()
    entry = common.MockConfigEntry(
        domain=DOMAIN,
        data={"location": SITE, "source": "local"},
        options={"groups": ALL_GROUPS, "interval": 60},
        unique_id="local:" + SITE,
    )
    entry.add_to_hass(hass)
    assert await hass.config_entries.async_setup(entry.entry_id)
    await hass.async_block_till_done()
    assert state(hass, entry, "temperature").state == "unavailable"
    assert state(hass, entry, "stale", "binary_sensor").state == "on"
    assert state(hass, entry, "connection_status").state == "invalid_location"
    assert state(hass, entry, "data_age").state == "unknown"
    assert state(hass, entry, "last_success").state == "unknown"
    assert state(hass, entry, "last_attempt").state == NOW.isoformat()
    key = f"{DOMAIN}.{entry.entry_id}"
    assert hass_storage[key]["data"]["report"] is None
    local_file(document(now=NOW + timedelta(hours=1)))
    await advance(hass, freezer, timedelta(hours=1, seconds=2))
    assert state(hass, entry, "connection_status").state == "ok"
    assert float(state(hass, entry, "temperature").state) == -2.5


async def test_older_or_future_observations_do_not_poison_a_good_cache(
    hass, entry, local_file, freezer
):
    older = document(now=NOW - timedelta(minutes=1))
    older["current"]["temperature"] = 33
    local_file(older)
    await advance(hass, freezer, timedelta(hours=1, seconds=2))
    assert state(hass, entry, "connection_status").state == "expired"
    assert float(state(hass, entry, "temperature").state) == -2.5
    local_file(document(now=NOW + timedelta(days=1)))
    await advance(hass, freezer, timedelta(hours=2, seconds=4))
    assert state(hass, entry, "connection_status").state == "invalid_data"
    assert state(hass, entry, "consecutive_errors").state == "2"
    assert state(hass, entry, "last_success").state == NOW.isoformat()


async def test_skipped_duplicate_calls_during_a_slow_read(
    hass, entry, local_file, freezer, monkeypatch
):
    import asyncio
    from unittest.mock import AsyncMock

    from custom_components.kachelmannwetter_scraper.provider.local import LocalProvider

    reader = LocalProvider.fetch
    busy = asyncio.Event()
    release = asyncio.Event()

    async def delayed(self, now):
        busy.set()
        await release.wait()
        return await reader(self, now)

    count = AsyncMock(side_effect=delayed)

    async def wrapper(self, now):
        return await count(self, now)

    monkeypatch.setattr(LocalProvider, "fetch", wrapper)
    local_file(document(now=NOW + timedelta(hours=1)))
    freezer.move_to(NOW + timedelta(hours=1))
    tasks = [asyncio.create_task(entry.runtime_data.async_refresh()) for _ in range(6)]
    await asyncio.wait_for(busy.wait(), 5)
    assert count.await_count == 1
    release.set()
    await asyncio.gather(*tasks)
    assert count.await_count == 1
    assert state(hass, entry, "consecutive_errors").state == "0"


async def test_station_observation_expires_independently(hass, local_file):
    sample = document()
    sample["station_time"] = (NOW - timedelta(hours=7)).isoformat()
    local_file(sample)
    entry = (await flow(hass))["result"]
    assert state(hass, entry, "station_temperature").state == "unavailable"
    assert float(state(hass, entry, "temperature").state) == -2.5


async def test_sun_and_twilight_states_use_the_best_time_reference(hass, local_file):
    sample = document()
    sample["daily"] = []
    sample["current"].update(condition="sunny", is_day=False)
    local_file(sample)
    entry = (await flow(hass))["result"]
    assert state(hass, entry, "is_day", "binary_sensor").state == "off"
    assert state(hass, entry, "day_length").state == "unknown"
    assert state(hass, entry, "weather", "weather").state == "clear-night"


async def test_older_station_reading_cannot_replace_last_valid_measurement(
    hass, entry, local_file, freezer
):
    changed = document(now=NOW + timedelta(hours=1))
    changed["station_time"] = (NOW - timedelta(hours=1)).isoformat()
    changed["station"]["station_temperature"] = 20
    local_file(changed)
    await advance(hass, freezer, timedelta(hours=1, seconds=2))
    assert state(hass, entry, "connection_status").state == "expired"
    assert float(state(hass, entry, "station_temperature").state) == -2.7
    assert state(hass, entry, "last_success").state == NOW.isoformat()


def release_on_close(monkeypatch, coordinator, release):
    """Simulate a response arriving just as the entry is shutting down."""
    stop = coordinator._stop_clock

    def stop_and_release():
        stop()
        release.set()

    monkeypatch.setattr(coordinator, "_stop_clock", stop_and_release)


async def test_removal_during_a_manual_refresh_does_not_restore_cache_or_clock(
    hass, entry, freezer, hass_storage, monkeypatch
):
    import asyncio

    from custom_components.kachelmannwetter_scraper.provider.local import LocalProvider
    from custom_components.kachelmannwetter_scraper.provider.parser import parse_document

    running = asyncio.Event()
    release = asyncio.Event()

    async def delayed(self, now):
        running.set()
        await release.wait()
        return parse_document(document(now=now), self.location)

    monkeypatch.setattr(LocalProvider, "fetch", delayed)
    coordinator = entry.runtime_data
    freezer.move_to(NOW + timedelta(hours=1))
    task = asyncio.create_task(coordinator.async_refresh())
    await asyncio.wait_for(running.wait(), 5)
    release_on_close(monkeypatch, coordinator, release)
    await asyncio.wait_for(hass.config_entries.async_remove(entry.entry_id), 5)
    await task
    await hass.async_block_till_done()
    assert f"{DOMAIN}.{entry.entry_id}" not in hass_storage
    assert coordinator._cancel_tick is None


async def test_station_requests_obey_the_clock_when_options_change(
    hass, local_file, monkeypatch, freezer
):
    http = Requests()
    for payload in [KMZ, KMZ, CSV, KMZ]:
        http.add(payload)
    monkeypatch.setattr(
        "custom_components.kachelmannwetter_scraper.coordinator.async_get_clientsession",
        lambda hass: http.session,
    )
    entry = (await flow(hass, "10471", source="dwd", groups=["current"]))["result"]
    assert len(http.urls) == 1
    for station, before in [(True, 1), (False, 3)]:
        form = await hass.config_entries.options.async_init(entry.entry_id)
        result = await hass.config_entries.options.async_configure(
            form["flow_id"],
            {"groups": ["current", "station"] if station else ["current"], "interval": 60},
        )
        assert result["type"] == "create_entry"
        await hass.async_block_till_done(wait_background_tasks=True)
        assert len(http.urls) == before
        if station:
            assert state(hass, entry, "station_temperature").state == "unknown"
            await advance(hass, freezer, timedelta(hours=1, seconds=2))
            assert float(state(hass, entry, "station_temperature").state) == 8.2
        else:
            await advance(hass, freezer, timedelta(hours=2, seconds=5))
    assert len(http.urls) == 4
    assert [path.endswith(".csv") for path in http.urls] == [False, False, True, False]


async def test_storage_errors_do_not_leak_a_path_or_drop_valid_data(
    hass, entry, local_file, freezer, monkeypatch, caplog
):
    from unittest.mock import AsyncMock

    from homeassistant.exceptions import HomeAssistantError

    from custom_components.kachelmannwetter_scraper import coordinator

    private_path = "private-location-file.json"
    broken = AsyncMock()
    broken.async_load.side_effect = HomeAssistantError(private_path)
    broken.async_save.side_effect = HomeAssistantError(private_path)
    monkeypatch.setattr(coordinator, "storage", lambda *_args: broken)
    assert await hass.config_entries.async_reload(entry.entry_id)
    await hass.async_block_till_done()
    broken.async_load.assert_awaited_once()
    broken.async_save.assert_awaited_once()
    assert state(hass, entry, "connection_status").state == "ok"
    assert float(state(hass, entry, "temperature").state) == -2.5
    assert "Weather cache could not be read" in caplog.text
    assert "Could not save weather cache" in caplog.text
    assert private_path not in caplog.text
    broken.async_save.side_effect = None
    changed = document(now=NOW + timedelta(hours=1))
    changed["current"]["temperature"] = 4.2
    local_file(changed)
    await advance(hass, freezer, timedelta(hours=1, seconds=3))
    assert float(state(hass, entry, "temperature").state) == 4.2
    assert broken.async_save.await_count == 2


async def test_removal_waits_for_an_in_progress_storage_write(
    hass, entry, local_file, freezer, hass_storage, monkeypatch
):
    """The removal callback must not race the last save from a manual refresh."""
    import asyncio

    coordinator = entry.runtime_data
    write = coordinator.store.async_save
    writing = asyncio.Event()
    release = asyncio.Event()
    closing = asyncio.Event()
    shutdown = coordinator._stop_clock

    def stop_clock():
        shutdown()
        closing.set()

    async def delayed(data):
        writing.set()
        await release.wait()
        await write(data)

    monkeypatch.setattr(coordinator.store, "async_save", delayed)
    monkeypatch.setattr(coordinator, "_stop_clock", stop_clock)
    freezer.move_to(NOW + timedelta(hours=1))
    local_file(document(now=NOW + timedelta(hours=1)))
    refresh = asyncio.create_task(coordinator.async_refresh())
    await asyncio.wait_for(writing.wait(), 5)
    remove = asyncio.create_task(hass.config_entries.async_remove(entry.entry_id))
    try:
        await asyncio.wait_for(closing.wait(), 5)
        await asyncio.sleep(0)
    finally:
        release.set()
        await asyncio.gather(remove, refresh)
    await hass.async_block_till_done()
    assert f"{DOMAIN}.{entry.entry_id}" not in hass_storage
    assert coordinator._cancel_tick is None


async def test_reload_during_manual_request_preserves_server_cooldown(
    hass, local_file, monkeypatch, freezer
):
    """The retiring coordinator and its successor must not issue a second GET."""
    import asyncio
    from contextlib import asynccontextmanager

    http = Requests()
    http.add(KMZ)
    http.add(status=429, retry="10800")
    http.add(KMZ)
    blocked = asyncio.Event()
    release = asyncio.Event()

    @asynccontextmanager
    async def delayed(*args, **kwargs):
        async with http.get(*args, **kwargs) as response:
            if response.status == 429:
                blocked.set()
                await release.wait()
            yield response

    http.session.get = delayed
    monkeypatch.setattr(
        "custom_components.kachelmannwetter_scraper.coordinator.async_get_clientsession",
        lambda hass: http.session,
    )
    entry = (await flow(hass, "10471", source="dwd", groups=["current"]))["result"]
    first = entry.runtime_data
    freezer.move_to(NOW + timedelta(hours=1))
    manual = asyncio.create_task(first.async_refresh())
    await asyncio.wait_for(blocked.wait(), 5)
    release_on_close(monkeypatch, first, release)
    assert await asyncio.wait_for(hass.config_entries.async_reload(entry.entry_id), 5)
    await manual
    await hass.async_block_till_done()
    assert len(http.urls) == 2
    assert state(hass, entry, "connection_status").state == "rate_limited"
    assert state(hass, entry, "consecutive_errors").state == "1"
    assert first._cancel_tick is None
    await advance(hass, freezer, timedelta(hours=3))
    assert len(http.urls) == 2
    await advance(hass, freezer, timedelta(hours=4, seconds=2))
    assert len(http.urls) == 3
    assert state(hass, entry, "connection_status").state == "ok"


async def test_reload_during_scheduled_request_keeps_the_new_weather(
    hass, entry, local_file, monkeypatch, freezer
):
    """HA cancels a config entry's background work when its platforms unload."""
    import asyncio

    from custom_components.kachelmannwetter_scraper.provider.local import LocalProvider

    reads = 0
    busy = asyncio.Event()
    release = asyncio.Event()
    fetch = LocalProvider.fetch

    async def delayed(self, now):
        nonlocal reads
        reads += 1
        busy.set()
        await release.wait()
        return await fetch(self, now)

    monkeypatch.setattr(LocalProvider, "fetch", delayed)
    now = NOW + timedelta(hours=1, seconds=3)
    sample = document(now=now.replace(second=0))
    sample["current"]["temperature"] = 4.1
    local_file(sample)
    old = entry.runtime_data
    freezer.move_to(now)
    common.async_fire_time_changed(hass, now)
    await asyncio.wait_for(busy.wait(), 5)
    release_on_close(monkeypatch, old, release)
    assert await asyncio.wait_for(hass.config_entries.async_reload(entry.entry_id), 5)
    await hass.async_block_till_done(wait_background_tasks=True)
    assert old._cancel_tick is None
    assert float(state(hass, entry, "temperature").state) == 4.1
    assert reads == 1
    assert state(hass, entry, "last_success").state == now.isoformat()


async def test_failed_platform_unload_keeps_the_working_coordinator(
    hass, entry, local_file, freezer, monkeypatch
):
    """If HA cannot unload a platform, its active entities still need updates."""
    from unittest.mock import AsyncMock

    from custom_components.kachelmannwetter_scraper import async_unload_entry

    coordinator = entry.runtime_data
    with monkeypatch.context() as change:
        change.setattr(
            hass.config_entries, "async_unload_platforms", AsyncMock(return_value=False)
        )
        assert not await async_unload_entry(hass, entry)
    sample = document(now=NOW + timedelta(hours=1))
    sample["current"]["temperature"] = 1.4
    local_file(sample)
    await advance(hass, freezer, timedelta(hours=1, seconds=3))
    assert entry.runtime_data is coordinator
    assert float(state(hass, entry, "temperature").state) == 1.4
