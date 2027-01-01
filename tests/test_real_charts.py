"""Private replay of actual documents. No live requests, substituted weather or time shifts."""

import json
import os
import re
from datetime import UTC, datetime, timedelta
from shutil import copy2
from unittest.mock import AsyncMock, call
from zoneinfo import ZoneInfo

import pytest

from custom_components.kachelmannwetter_scraper.forecast import build_view
from custom_components.kachelmannwetter_scraper.provider import ProviderError
from custom_components.kachelmannwetter_scraper.provider.access import ChartRequest, SiteAccess
from custom_components.kachelmannwetter_scraper.provider.compact import parse_compact
from custom_components.kachelmannwetter_scraper.provider.parser import (
    as_document,
    parse_document,
)
from custom_components.kachelmannwetter_scraper.provider.trend import with_trend
from custom_components.kachelmannwetter_scraper.provider.website import (
    SavedPageProvider,
    WebsiteProvider,
)


def _reference_series(data, name):
    """Independently decode only the observed JSON data literals, no JS evaluation."""
    active = re.sub(r"(?m)^\s*//.*$", "", data.decode())
    pos = active.index(f"name: '{name}'")
    offset = re.search(r"\bdata\s*:\s*", active[pos:])
    assert offset
    return json.JSONDecoder().raw_decode(active[pos + offset.end() :])[0]


@pytest.fixture
def compact(capture):
    return parse_compact(capture.compact, capture.location, capture.now)


@pytest.fixture
def combined(capture, compact):
    return with_trend(compact, capture.trend, capture.now)


def test_all_utc_hours_line_up_with_original_series(capture, compact):
    assert compact.kind == "model" and not compact.station
    assert compact.run and compact.run <= capture.now
    assert compact.timezone == "Europe/Berlin"
    assert parse_document(as_document(compact), capture.location) == compact
    points = _reference_series(capture.compact, "Temperatur")
    assert len(compact.hourly) == len(points) >= 24
    for series, key, scale in (
        ("Temperatur", "temperature", 1),
        ("Taupunkt", "dew_point", 1),
        ("Luftdruck (MSL)", "pressure_msl", 1),
        ("Mittelwind 10min", "wind_speed", 3.6),
        ("Windböen", "wind_gust", 3.6),
        ("Luftfeuchtigkeit", "humidity", 1),
        ("Schneehöhe", "snow_height", 1),
        ("Sonnenscheindauer", "sun_hours", 60),
        ("Regen", "rain_amount", 1),
        ("Schnee", "snow_amount", 1),
        ("Niederschlagssumme", "prec_total", 1),
    ):
        for point in _reference_series(capture.compact, series):
            if isinstance(point, dict):
                stamp, value = point["x"], point["y"]
                if point.get("hours", 1) != 1:
                    continue
            else:
                stamp, value = point
            time = datetime.fromtimestamp(stamp / 1000, UTC)
            if value is None:
                assert key not in compact.hourly[time]
            else:
                assert compact.hourly[time][key] == pytest.approx(value / scale, abs=1e-5)
    for when, row in compact.hourly.items():
        assert when.tzinfo == UTC
        if "rain_amount" in row and "snow_amount" in row:
            assert row["precipitation"] == pytest.approx(
                row["rain_amount"] + row["snow_amount"]
            )
    view = build_view(compact, capture.now)
    assert min(view.hourly) > capture.now
    for count in (1, 3, 6, 12, 24):
        amount = sum(row["precipitation"] for row in list(view.hourly.values())[:count])
        assert view.aggregates[f"prec_sum_{count}h"] == pytest.approx(amount)
    if min(compact.hourly) > capture.now:
        assert not compact.current


def test_compact_sums_only_for_full_calendar_days(capture, compact):
    zone = ZoneInfo(compact.timezone)
    assert compact.daily
    for key, field in (("rainsum", "precipitation"), ("sunsum", "sun_hours")):
        offset = re.search(rb"hccompact_" + key.encode() + rb"\s*=\s*", capture.compact)
        assert offset
        pairs = json.JSONDecoder().raw_decode(capture.compact[offset.end() :].decode())[0]
        for stamp, total in pairs:
            day = datetime.fromtimestamp(stamp / 1000, zone).date()
            start = datetime.combine(day, datetime.min.time(), zone)
            hours = (
                (start + timedelta(days=1)).astimezone(UTC) - start.astimezone(UTC)
            ) // timedelta(hours=1)
            provided = [
                t
                for t, row in compact.hourly.items()
                if t.astimezone(zone).date() == day and field in row
            ]
            if len(provided) == hours:
                assert compact.daily[day][field] == total
            else:
                assert field not in compact.daily.get(day, {})


def test_trend_all_days_and_bounds_including_missing_central_values(capture, combined):
    assert parse_document(as_document(combined), capture.location) == combined
    rows = [row for row in combined.daily.values() if "temp_max_low" in row]
    assert len(rows) == 14
    for name, key, scale in (
        ("Tmax", "temp_max", 1),
        ("Tmin", "temp_min", 1),
        ("Niederschlagsmenge", "precipitation", 1),
        ("Sonnenscheindauer", "sun_hours", 1),
        ("Windböen", "wind_gust", 3.6),
    ):
        observed = _reference_series(capture.trend, name)
        bounds = _reference_series(
            capture.trend, name + ("-Bandbreite" if name.startswith("T") else " (Bandbreite)")
        )
        prefix = "prec" if key == "precipitation" else key
        for row, value, pair in zip(rows, observed, bounds, strict=True):
            if value is None:
                assert key not in row
            else:
                assert row[key] == pytest.approx(value / scale, abs=1e-5)
            if pair and None not in pair:
                assert row[prefix + "_low"] == pytest.approx(min(pair) / scale, abs=1e-5)
                assert row[prefix + "_high"] == pytest.approx(max(pair) / scale, abs=1e-5)
    days = list(combined.daily)
    assert all(day == days[0] + timedelta(days=index) for index, day in enumerate(days))
    for day, row in combined.daily.items():
        if "is_weekend" in row:
            assert row["is_weekend"] == (day.weekday() >= 5)
    view = build_view(combined, capture.now)
    assert len(view.daily) == 14
    if len(combined.daily) == 14:
        assert view.aggregates["trend_precip_sum_14d"] == pytest.approx(
            sum(_reference_series(capture.trend, "Niederschlagsmenge"))
        )


def test_rendered_pages_match_independent_chart_responses(capture, compact, combined):
    if not all(
        (capture.root / name).is_file() for name in ("compact-dom.html", "trend-dom.html")
    ):
        pytest.skip("Optional rendered documents not supplied")
    assert (
        parse_compact(
            (capture.root / "compact-dom.html").read_bytes(), capture.location, capture.now
        )
        == compact
    )
    assert (
        with_trend(compact, (capture.root / "trend-dom.html").read_bytes(), capture.now)
        == combined
    )
    with pytest.raises(ProviderError, match="invalid_data"):
        parse_compact((capture.root / "compact-dom.html").read_bytes(), "1-other", capture.now)


async def test_loader_requests_only_selected_products_and_checks_each(
    capture, compact, combined
):
    fetcher = AsyncMock()
    fetcher.load.side_effect = [
        capture.compact,
        capture.trend,
        capture.compact,
        capture.compact,
        b"changed layout",
    ]
    source = WebsiteProvider(capture.location, fetcher, SiteAccess())
    assert await source.fetch(capture.now) == combined
    assert (
        await WebsiteProvider(capture.location, fetcher, SiteAccess(), trend=False).fetch(
            capture.now
        )
        == compact
    )
    with pytest.raises(ProviderError, match="invalid_data"):
        await source.fetch(capture.now)
    one = call(ChartRequest(capture.location))
    two = call(ChartRequest(capture.location, True))
    assert fetcher.load.await_args_list == [one, two, one, one, two]


async def test_saved_files_mtime_separate_trend_and_symlink(
    capture, compact, combined, tmp_path
):
    one = tmp_path / (capture.location + ".html")
    two = tmp_path / (capture.location + ".trend.html")
    copy2(capture.root / "compact.html", one)
    source = SavedPageProvider(tmp_path, capture.location)
    assert await source.fetch(capture.now + timedelta(hours=2)) == compact
    two.symlink_to(one)
    with pytest.raises(ProviderError, match="invalid_location"):
        await source.fetch(capture.now)
    two.unlink()
    two.mkdir()
    with pytest.raises(ProviderError, match="invalid_location"):
        await source.fetch(capture.now)
    two.rmdir()
    copy2(capture.root / "trend.html", two)
    assert await source.fetch(capture.now) == combined
    os.utime(two, (0, 0))
    with pytest.raises(ProviderError, match="expired"):
        await source.fetch(capture.now)


def test_missing_series_never_becomes_zero(capture, compact):
    # Remove series from the real response. Do not generate any replacement values.
    data = capture.compact.replace(b"hccompact_data_rain ", b"removed ").replace(
        b"hccompact_data_rainpop ", b"removed "
    )
    data = data.replace(b"hccompact_data_direction ", b"removed ")
    data = data.replace(b"hccompact_data_symbols ", b"removed ")
    report = parse_compact(data, capture.location, capture.now)
    for instant, row in report.hourly.items():
        assert row["temperature"] == compact.hourly[instant]["temperature"]
        assert not {
            "precipitation",
            "snow_amount",
            "precip_probability",
            "wind_direction",
            "weather_symbol",
        }.intersection(row)
    assert "prec_sum_1h" not in build_view(report, capture.now).aggregates


def test_null_temperature_preserves_alignment_and_partial_series_are_rejected(
    capture, compact
):
    pattern = rb"(name:\s*'Temperatur',\s*data:\s*\[\s*\[\d+,\s*)[^\]]+"
    changed, n = re.subn(pattern, rb"\g<1>null", capture.compact, count=1)
    assert n == 1
    updated = parse_compact(changed, capture.location, capture.now)
    first, second, *_ = compact.hourly
    assert "temperature" not in updated.hourly[first]
    assert updated.hourly[second] == compact.hourly[second]
    for key in ("symbols", "direction"):
        truncated = re.sub(
            rb"(hccompact_data_" + key.encode() + rb"\s*=\s*\[)[^,]*,",
            rb"\g<1>",
            capture.compact,
            count=1,
        )
        with pytest.raises(ProviderError, match="invalid_data"):
            parse_compact(truncated, capture.location, capture.now)
    with pytest.raises(ProviderError, match="expired"):
        parse_compact(capture.compact, capture.location, capture.now + timedelta(days=2))


def test_incomplete_or_duplicate_series_are_rejected(capture, compact):
    for data in (
        capture.compact + capture.compact,
        capture.compact.replace(b"hccompact_data_temp", b"ignored"),
        capture.compact.replace(b"name: 'Taupunkt'", b"name: 'Temperatur'"),
    ):
        with pytest.raises(ProviderError, match="invalid_data"):
            parse_compact(data, capture.location, capture.now)
    for trend in (
        capture.trend + capture.trend,
        capture.trend.replace(b"hc_data_14days_maxmin", b"ignored"),
        capture.trend.replace(b"name: 'Tmin'", b"name: 'Tmax'"),
    ):
        with pytest.raises(ProviderError, match="invalid_data"):
            with_trend(compact, trend, capture.now)


def test_corrupt_real_chart_repeated_cloud_and_daily_totals(capture):
    # Duplicate complete records rather than inserting any new values.
    cloud = re.compile(
        rb"(hccompact_data_clouds\s*=\s*\[.*?\bdata\s*:\s*\[)(\[\d+,\d+,[^\]]+\])", re.S
    )
    bad, count = cloud.subn(rb"\1\2,\2", capture.compact, count=1)
    assert count == 1
    with pytest.raises(ProviderError, match="invalid_data"):
        parse_compact(bad, capture.location, capture.now)
    totals = re.compile(rb"(hccompact_rainsum\s*=\s*\[\s*\[[^\]]+\]\s*,\s*)(\[[^\]]+\])")
    bad, count = totals.subn(rb"\1\2,\2", capture.compact, count=1)
    assert count == 1
    with pytest.raises(ProviderError, match="invalid_data"):
        parse_compact(bad, capture.location, capture.now)


def test_real_trend_without_optional_labels(capture, compact):
    shortened = capture.trend
    for name in ("ssym", "rint", "rtype", "weekdays"):
        shortened = shortened.replace(b"hc_data_14days_" + name.encode(), b"ignored")
    report = with_trend(compact, shortened, capture.now)
    assert report.daily
    assert all(
        "weather_symbol" not in row and "weekday" not in row for row in report.daily.values()
    )


def test_real_capture_must_not_claim_an_earlier_forecast_window(capture, compact):
    earlier = next(iter(compact.hourly)) - timedelta(hours=2)
    if earlier < compact.run:
        pytest.skip("This capture has no gap between model run and first valid hour")
    with pytest.raises(ProviderError, match="invalid_data"):
        parse_compact(capture.compact, capture.location, earlier)


def test_private_structure_report_does_not_expose_input(capture):
    from scripts.check_html import check

    result = check(
        capture.root / "compact.html", capture.location, None, capture.root / "trend.html"
    )
    assert result["status"] == "ok"
    assert result["future_hours"] >= 24 and result["days"] == 14
    assert not {capture.location, str(capture.root)} & set(result.values())
    assert set(result) == {"status", "current_fields", "future_hours", "days", "has_model_run"}


def test_midnight_preserves_only_the_current_published_day_and_elapsed_hours(combined):
    from dataclasses import replace

    from custom_components.kachelmannwetter_scraper.forecast import keep_today

    day = next(d for d, row in combined.daily.items() if "temp_max_low" in row)
    start = datetime.combine(day, datetime.min.time(), ZoneInfo(combined.timezone)).astimezone(
        UTC
    )
    hours = {stamp: row for stamp, row in combined.hourly.items() if stamp > start}
    daily = {d: row for d, row in combined.daily.items() if d > day}
    assert start in combined.hourly and hours
    # A truncated copy models the next cycle's missing first hour and first day.
    next_cycle = replace(combined, valid_at=start, hourly=hours, daily=daily)
    rolled = keep_today(next_cycle, combined, preserve_trend=True)
    assert rolled.daily[day] == combined.daily[day]
    assert rolled.hourly[start] == combined.hourly[start]
    assert min(rolled.hourly) == start
    assert day not in keep_today(next_cycle, combined).daily
    assert parse_document(as_document(rolled), combined.location) == rolled
    assert (
        day
        not in keep_today(next_cycle, replace(combined, daily={}), preserve_trend=True).daily
    )
    old = dict(combined.daily[day])
    del old["model_run"]
    assert (
        day
        not in keep_today(
            next_cycle, replace(combined, daily={day: old}), preserve_trend=True
        ).daily
    )
    old["model_run"] = (start - timedelta(days=1)).isoformat()
    assert (
        day
        not in keep_today(
            next_cycle, replace(combined, daily={day: old}), preserve_trend=True
        ).daily
    )


def test_trend_rows_match_visible_tooltip_text(capture, combined):
    """Check independent HTML strings that the page shows on hover."""
    from html import unescape

    from custom_components.kachelmannwetter_scraper.provider.charts import read_charts

    tooltips = read_charts(
        capture.trend, capture.location, "hc_data_14days_", frozenset({"word"})
    ).array("word")
    rows = [row for row in combined.daily.values() if "is_weekend" in row]
    checks = 0
    for html, row in zip(tooltips, rows, strict=True):
        text = unescape(re.sub(r"<[^>]*>", "", html)).replace("\xa0", " ")
        for label, key in (
            ("Sonnenscheindauer", "sun_hours"),
            ("Niederschlagsmenge", "precipitation"),
            ("Niederschlagswahrscheinlichkeit", "precip_probability"),
        ):
            if match := re.search(label + r":\s*(\d+(?:[,.]\d+)?)", text):
                value = float(match[1].replace(",", "."))
                assert row[key] == pytest.approx(value, abs=0.05)
                checks += 1
    assert checks >= len(rows)


async def test_browser_can_read_only_the_rendered_page(
    monkeypatch, capture, compact, combined
):
    from custom_components.kachelmannwetter_scraper.provider.browser import (
        PlaywrightPageLoader,
    )

    from .test_browser import page_without_chart_request

    for is_trend, name in ((False, "compact-dom.html"), (True, "trend-dom.html")):
        path = capture.root / name
        if not path.is_file():
            pytest.skip("Optional rendered documents not supplied")
        request = ChartRequest(capture.location, is_trend)
        client, page = page_without_chart_request(monkeypatch, request, path.read_text())
        data = await PlaywrightPageLoader._document(client, request)
        page.goto.assert_awaited_once()
        if is_trend:
            assert with_trend(compact, data, capture.now) == combined
        else:
            assert parse_compact(data, capture.location, capture.now) == compact


@pytest.mark.usefixtures("socket_enabled")
async def test_real_clients_against_local_chart_responses(monkeypatch, capture, combined):
    """Serve the original bytes locally. Only the optional browser loads an HTML shell."""
    from aiohttp import ClientSession, web
    from pytest_socket import socket_allow_hosts

    from custom_components.kachelmannwetter_scraper.provider import access, browser
    from custom_components.kachelmannwetter_scraper.provider.transport import (
        AiohttpPageLoader,
        CurlPageLoader,
    )

    socket_allow_hosts(["127.0.0.1"], allow_unix_socket=True)
    observed = []

    async def serve(request):
        for trend, data in ((False, capture.compact), (True, capture.trend)):
            spec = ChartRequest(capture.location, trend)
            if request.path == spec.path and dict(request.query) == spec.params:
                observed.append("trend" if trend else "compact")
                return web.Response(body=data, content_type="text/html", charset="utf-8")
            if request.path == spec.page.removeprefix(access.HOST):
                # Render no external content or captured scripts. Only fetch the chart.
                return web.Response(
                    text=f"<script>fetch({json.dumps(spec.url)})</script>",
                    content_type="text/html",
                    headers={
                        "Content-Security-Policy": (
                            "default-src 'none'; script-src 'unsafe-inline'; connect-src 'self'"
                        )
                    },
                )
        raise web.HTTPNotFound

    app = web.Application()
    app.router.add_get("/{rest:.*}", serve)
    runner = web.AppRunner(app, access_log=None)
    await runner.setup()
    try:
        site = web.TCPSite(runner, "127.0.0.1", 0)
        await site.start()
        ((host, port),) = runner.addresses
        assert host == "127.0.0.1"
        address = f"http://127.0.0.1:{port}"
        monkeypatch.setattr(access, "HOST", address)
        monkeypatch.setattr(browser, "HOST", address)
        async with ClientSession(trust_env=False) as session:
            clients = [CurlPageLoader(), AiohttpPageLoader(session)]
            if os.environ.get("KWS_TEST_CHROME") == "1":
                clients.append(browser.PlaywrightPageLoader(channel="chrome"))
            for loader in clients:
                provider = WebsiteProvider(capture.location, loader, SiteAccess())
                assert await provider.fetch(capture.now) == combined
                assert observed == ["compact", "trend"]
                observed.clear()
    finally:
        await runner.cleanup()
