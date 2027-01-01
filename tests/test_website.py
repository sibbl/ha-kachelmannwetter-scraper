"""One shared, bounded transport per location. No outward access in tests."""

import asyncio
from datetime import timedelta
from unittest.mock import AsyncMock

import pytest

from custom_components.kachelmannwetter_scraper.provider import ProviderError
from custom_components.kachelmannwetter_scraper.provider.access import (
    ChartRequest,
    SiteAccess,
    site_id,
)
from custom_components.kachelmannwetter_scraper.provider.transport import AiohttpPageLoader
from custom_components.kachelmannwetter_scraper.provider.website import (
    SavedPageProvider,
    WebsiteProvider,
)

from .conftest import NOW
from .http import Requests

LOCATION = "1-test"
PAGE = "https://kachelmannwetter.com/de/vorhersage/1-test/kompakt1x1"


def test_location_is_local_and_no_url_can_override_the_request():
    assert site_id(PAGE) == site_id(LOCATION) == LOCATION
    assert site_id(PAGE + "?q=private#extra") == LOCATION
    assert site_id(PAGE.replace("kompakt1x1", "14-tage-trend")) == LOCATION
    compact = ChartRequest(LOCATION)
    assert compact.page == PAGE
    assert "private" not in ChartRequest(site_id(PAGE + "?q=private")).url
    assert compact.params["city_id"] == "1"
    assert compact.params["unit_t"] == "celsius" and compact.params["unit_v"] == "kmh"
    assert compact.params["m"] == "sui-hd"
    assert compact.headers["Referer"] == PAGE
    assert compact.url.startswith("https://kachelmannwetter.com/de/ajax_pub/fccompact?")
    trend = ChartRequest(LOCATION, True)
    assert trend.page.endswith("/14-tage-trend")
    assert trend.url.startswith("https://kachelmannwetter.com/de/ajax_pub/weathertrend14days?")
    assert trend.params["tz"] == "Europe/Berlin"
    assert LOCATION not in repr(compact)


@pytest.mark.parametrize(
    "text",
    [
        "",
        "0-x",
        "not-a-location",
        "1-../a",
        "1-\\",
        "../1-test",
        "1-" + "x" * 63,
        PAGE.replace(".com", ".com.example"),
        PAGE.replace("https:", "http:"),
        PAGE.replace("1-test", ".."),
        "1-é",
        "1-a/other",
    ],
)
def test_location_cannot_inject_paths_or_change_hosts(text):
    with pytest.raises(ProviderError, match="invalid_location"):
        site_id(text)


@pytest.mark.parametrize(
    ("status", "code"),
    [
        (401, "forbidden"),
        (403, "forbidden"),
        (404, "invalid_location"),
        (429, "rate_limited"),
        (500, "http_error"),
        (302, "http_error"),
    ],
)
async def test_bad_status_stops_the_cycle_and_never_switches_transport(status, code):
    http = Requests()
    http.add(status=status)
    access = SiteAccess()
    browser = AsyncMock()
    source = WebsiteProvider(
        LOCATION, AiohttpPageLoader(http.session), access, browser=browser
    )
    with pytest.raises(ProviderError, match=f"^{code}$"):
        await source.fetch(NOW)
    if code in {"forbidden", "rate_limited"}:
        with pytest.raises(ProviderError, match=f"^{code}$"):
            access.check("1-alias", NOW + timedelta(minutes=30))
        if code == "forbidden":
            access.check("2-test", NOW)
        else:
            with pytest.raises(ProviderError, match="rate_limited"):
                access.check("2-test", NOW)
        access.check(LOCATION, NOW + timedelta(days=1))
    browser.load.assert_not_called()
    assert http.urls == [ChartRequest(LOCATION).url]


@pytest.mark.parametrize(
    ("payload", "code"),
    [
        (b"<main>changed layout</main>", "invalid_data"),
        (b"<title>Access Denied</title>", "forbidden"),
        (b"<title>Challenge Validation</title>", "browser_required"),
        (b"<p>Not a forecast</p>", "invalid_data"),
    ],
)
async def test_browser_is_opt_in_and_not_used_on_denial_or_layout_change(payload, code):
    http = Requests()
    http.add(payload)
    fallback = AsyncMock() if code != "browser_required" else None
    source = WebsiteProvider(
        LOCATION, AiohttpPageLoader(http.session), SiteAccess(), browser=fallback
    )
    with pytest.raises(ProviderError, match=f"^{code}$"):
        await source.fetch(NOW)
    assert len(http.urls) == 1
    if fallback:
        fallback.load.assert_not_called()


async def test_opt_in_js_page_handling_uses_same_product_once():
    loader = AsyncMock()
    loader.load.return_value = b"<script>akamai.interstitial()</script>"
    fallback = AsyncMock()
    fallback.load.side_effect = ProviderError("forbidden")
    source = WebsiteProvider(LOCATION, loader, SiteAccess(), browser=fallback)
    with pytest.raises(ProviderError, match="forbidden"):
        await source.fetch(NOW)
    loader.load.assert_awaited_once_with(ChartRequest(LOCATION))
    fallback.load.assert_awaited_once_with(ChartRequest(LOCATION))


async def test_retry_after_applies_to_the_site_even_if_the_loader_changes():
    until = NOW + timedelta(hours=5)
    loader = AsyncMock()
    loader.load.side_effect = ProviderError("http_error", until)
    access = SiteAccess()
    with pytest.raises(ProviderError, match="http_error"):
        await WebsiteProvider(LOCATION, loader, access).fetch(NOW)
    with pytest.raises(ProviderError, match="rate_limited") as err:
        await WebsiteProvider("2-test", AsyncMock(), access).fetch(NOW + timedelta(hours=2))
    assert err.value.retry_after == until


async def test_cancel_does_not_change_site_state():
    loader = AsyncMock()
    loader.load.side_effect = asyncio.CancelledError
    access = SiteAccess()
    with pytest.raises(asyncio.CancelledError):
        await WebsiteProvider(LOCATION, loader, access).fetch(NOW)
    access.check(LOCATION, NOW)


async def test_local_files_are_bounded_and_symlinks_are_rejected(tmp_path, monkeypatch):
    file = tmp_path / f"{LOCATION}.html"
    saved = SavedPageProvider(tmp_path, LOCATION)
    assert str(tmp_path) not in repr(saved)
    with pytest.raises(ProviderError, match="invalid_location"):
        await saved.fetch(NOW)
    other = tmp_path / "other"
    other.write_bytes(b"")
    file.symlink_to(other)
    with pytest.raises(ProviderError, match="invalid_location"):
        await saved.fetch(NOW)
    file.unlink()
    file.write_bytes(b"<body>no chart</body>")
    with pytest.raises(ProviderError, match="invalid_data"):
        await saved.fetch(NOW)

    def unavailable(*args, **kwargs):
        raise OSError

    monkeypatch.setattr(type(file), "open", unavailable)
    with pytest.raises(ProviderError, match="cannot_connect"):
        await saved.fetch(NOW)
