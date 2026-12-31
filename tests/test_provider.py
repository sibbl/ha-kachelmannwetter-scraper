"""Test requests using recorded responses and an isolated loopback server."""

from datetime import UTC, datetime, timedelta
from email.utils import format_datetime

import pytest
from aiohttp import ServerDisconnectedError

from custom_components.kachelmannwetter_scraper.provider import ProviderError
from custom_components.kachelmannwetter_scraper.provider.client import DwdProvider

from .http import Requests
from .test_dwd import CSV, KMZ, NOW


@pytest.mark.parametrize("with_station", [False, True])
async def test_requests_are_bounded_by_product_count(with_station):
    http = Requests()
    http.add(KMZ)
    http.add(CSV)
    report = await DwdProvider(http.session, "10471", with_station).fetch(NOW)
    assert bool(report.station) is with_station
    assert len(http.urls) == (2 if with_station else 1)
    assert all(url.startswith("https://opendata.dwd.de/weather/") for url in http.urls)


@pytest.mark.parametrize(
    ("status", "code", "retry"),
    [
        (302, "http_error", None),
        (403, "forbidden", None),
        (404, "invalid_location", None),
        (429, "rate_limited", "7200"),
        (503, "http_error", format_datetime(NOW + timedelta(hours=2))),
        (500, "http_error", "invalid"),
    ],
)
async def test_http_errors_stop_cycle(status, code, retry):
    http = Requests()
    http.add(b"", status, retry)
    started = datetime.now(UTC)
    with pytest.raises(ProviderError) as err:
        await DwdProvider(http.session, "10471", True).fetch(NOW)
    assert err.value.code == code
    if status == 429:
        received = err.value.retry_after - timedelta(hours=2)
        assert started <= received <= datetime.now(UTC)
    else:
        assert err.value.retry_after == (NOW + timedelta(hours=2) if status == 503 else None)
    assert len(http.urls) == 1


@pytest.mark.parametrize(
    "error",
    [TimeoutError(), ServerDisconnectedError(), b"x" * 1_048_577, b"<html>challenge</html>"],
)
async def test_invalid_or_failed_fetch(error):
    http = Requests()
    http.add(error)
    with pytest.raises(ProviderError):
        await DwdProvider(http.session, "10471", False).fetch(NOW)
    assert len(http.urls) == 1


async def test_arbitrary_urls_are_rejected_before_io():
    http = Requests()
    with pytest.raises(ProviderError):
        await DwdProvider(http.session, "../untrusted", False).fetch(NOW)
    assert not http.urls


@pytest.mark.parametrize(
    ("header", "expect_max"),
    [("99999999999999999999999", True), ("Thu, 31 Dec 2026 15:00:00", False)],
)
async def test_unusual_retry_after(header, expect_max):
    http = Requests()
    http.add(status=429, retry=header)
    with pytest.raises(ProviderError) as err:
        await DwdProvider(http.session, "10471", False).fetch(NOW)
    assert err.value.retry_after == (datetime.max.replace(tzinfo=UTC) if expect_max else None)


async def test_invalid_forecast_never_triggers_second_product_request():
    http = Requests()
    http.add(b"<html>forecast not available</html>")
    http.add(CSV)
    with pytest.raises(ProviderError, match="invalid_data"):
        await DwdProvider(http.session, "10471", True).fetch(NOW)
    assert len(http.urls) == 1


async def test_station_failure_invalidates_the_whole_cycle():
    http = Requests()
    http.add(KMZ)
    http.add(status=429, retry="7500")
    started = datetime.now(UTC)
    with pytest.raises(ProviderError, match="rate_limited") as err:
        await DwdProvider(http.session, "10471", True).fetch(NOW)
    assert len(http.urls) == 2
    received = err.value.retry_after - timedelta(seconds=7500)
    assert started <= received <= datetime.now(UTC)


async def test_request_log_can_be_counted_without_exposing_location(caplog):
    import logging

    from custom_components.kachelmannwetter_scraper.provider import client

    http = Requests()
    http.add(KMZ)
    http.add(CSV)
    with caplog.at_level(logging.DEBUG, logger=client.__name__):
        await DwdProvider(http.session, "10471", True).fetch(NOW)
    messages = [r.getMessage() for r in caplog.records if r.name == client.__name__]
    assert messages == ["Requesting DWD MOSMIX_L", "Requesting DWD POI"]
    assert len(messages) == len(http.urls)


@pytest.mark.usefixtures("socket_enabled")
async def test_real_http_streams_disconnect_and_throttling_without_internet(monkeypatch):
    """Use actual aiohttp request/response parsing on loopback only."""
    import asyncio

    from aiohttp import ClientSession, ClientTimeout, web
    from aiohttp.test_utils import TestServer
    from pytest_socket import socket_allow_hosts

    from custom_components.kachelmannwetter_scraper.provider import client

    socket_allow_hosts(["127.0.0.1"], allow_unix_socket=True)
    sent = []
    release = asyncio.Event()
    retry = NOW + timedelta(hours=5)

    async def serve(request):
        sent.append(request.path)
        match len(sent):
            case 1:
                return web.Response(body=KMZ)
            case 2:
                return web.Response(body=CSV)
            case 3:
                return web.Response(status=302, headers={"Location": "/unexpected"})
            case 4:
                return web.Response(
                    status=429, headers={"Retry-After": format_datetime(retry, usegmt=True)}
                )
            case 5:
                response = web.StreamResponse(headers={"Content-Length": str(len(KMZ))})
                await response.prepare(request)
                await response.write(KMZ[:100])
                request.transport.close()
                return response
            case 6:
                await release.wait()
                return web.Response(body=KMZ)
        return web.Response(status=500)

    app = web.Application()
    app.router.add_get("/{path:.*}", serve)
    async with TestServer(app, host="127.0.0.1") as server, ClientSession() as session:
        monkeypatch.setattr(client, "BASE", str(server.make_url("/weather")))
        provider = DwdProvider(session, "10471", True)
        report = await provider.fetch(NOW)
        assert report.station["station_pressure_change"] == -0.3
        assert report.current["temperature"] == 7
        with pytest.raises(ProviderError, match="http_error"):
            await provider.fetch(NOW)
        with pytest.raises(ProviderError, match="rate_limited") as error:
            await provider.fetch(NOW)
        assert error.value.retry_after == retry
        with pytest.raises(ProviderError, match="cannot_connect"):
            await provider.fetch(NOW)
        monkeypatch.setattr(client, "TIMEOUT", ClientTimeout(sock_read=0.1, total=2))
        try:
            with pytest.raises(ProviderError, match="cannot_connect"):
                await provider.fetch(NOW)
        finally:
            release.set()
    model = "/weather/local_forecasts/mos/MOSMIX_L/single_stations/10471/kml/MOSMIX_L_LATEST_10471.kmz"
    assert sent == [model, "/weather/weather_reports/poi/10471-BEOB.csv", *([model] * 4)]
