"""Exercise the optional browser's response handling without connecting to a site."""

import asyncio
from types import SimpleNamespace
from unittest.mock import AsyncMock, MagicMock, Mock

import pytest

from custom_components.kachelmannwetter_scraper.provider import ProviderError, browser
from custom_components.kachelmannwetter_scraper.provider.access import ChartRequest
from custom_components.kachelmannwetter_scraper.provider.browser import PlaywrightPageLoader

REQUEST = ChartRequest("1-test")
PROXY = "http://proxy.example:3128"


class BrowserError(Exception):
    pass


@pytest.mark.parametrize(
    "url",
    [
        REQUEST.page,
        REQUEST.url.replace("https:", "http:"),
        REQUEST.url.replace(".com", ".com.example"),
        REQUEST.url.replace("city_id=1", "city_id=2"),
        REQUEST.url.replace("celsius", "fahrenheit"),
        REQUEST.url + "&city_id=2",
        REQUEST.url + "&unit_p=hpa",
        REQUEST.url + "&value=x" * 51,
        ChartRequest("1-test", True).url,
    ],
)
def test_unrelated_or_ambiguous_browser_response_is_ignored(url):
    assert not browser._matches(url, REQUEST)
    assert browser._matches(REQUEST.url, REQUEST)


async def test_optional_import_failure_is_safe(monkeypatch):
    def missing(_name):
        raise ModuleNotFoundError

    monkeypatch.setattr(browser, "importlib", SimpleNamespace(import_module=missing))
    with pytest.raises(ProviderError, match="browser_unavailable"):
        await PlaywrightPageLoader().load(REQUEST)


@pytest.mark.parametrize(
    ("case", "code"),
    [
        ("ok", None),
        ("no_landing", None),
        ("empty", "invalid_data"),
        ("huge", "invalid_data"),
        ("bad_url", "invalid_data"),
        ("launch", "browser_unavailable"),
        ("socket", "cannot_connect"),
        ("timeout", "cannot_connect"),
        ("cancel", "cancel"),
        ("redirect", "http_error"),
        ("denied", "forbidden"),
        ("replaced", "forbidden"),
        ("unavailable", "rate_limited"),
    ],
)
async def test_private_context_and_passive_observer(monkeypatch, case, code):
    api = MagicMock(Error=BrowserError)
    monkeypatch.setattr(browser, "playwright_api", AsyncMock(return_value=api))
    launch = AsyncMock()
    api.async_playwright.return_value.__aenter__.return_value.chromium.launch = launch
    client = launch.return_value
    context = client.new_context.return_value
    page = context.new_page.return_value
    page.on = Mock()
    page.remove_listener = Mock()
    page.url = "https://example.invalid/" if case == "bad_url" else REQUEST.page
    if case == "launch":
        launch.side_effect = BrowserError("private proxy details")

    def reply(url, status, resource):
        return SimpleNamespace(
            url=url,
            status=status,
            headers={"retry-after": "7200"},
            request=SimpleNamespace(resource_type=resource, method="GET"),
            body=AsyncMock(return_value=b"" if case == "empty" else b"response bytes"),
        )

    landing = reply(REQUEST.page, {"denied": 403, "redirect": 302}.get(case, 200), "document")
    chart = reply(REQUEST.url, 429 if case == "unavailable" else 200, "xhr")
    if case == "socket":
        chart.body.side_effect = BrowserError("private proxy details")
    if case == "huge":
        chart.headers["content-length"] = str(browser.MAX_HTML + 1)

    async def goto(url, **kwargs):
        assert url == REQUEST.page and kwargs["wait_until"] == "commit"
        if case == "cancel":
            raise asyncio.CancelledError
        if case == "timeout":
            raise TimeoutError
        event, observe = page.on.call_args.args
        assert event == "response"
        observe(landing)
        observe(reply(REQUEST.page, 403 if case == "replaced" else 200, "document"))
        observe(reply("https://example.invalid/other", 200, "xhr"))
        observe(chart)
        observe(chart)
        return None if case == "no_landing" else landing

    page.goto.side_effect = goto
    engine = PlaywrightPageLoader(PROXY, "chrome")
    assert PROXY not in repr(engine)
    if code == "cancel":
        with pytest.raises(asyncio.CancelledError):
            await engine.load(REQUEST)
    elif code is not None:
        with pytest.raises(ProviderError, match=f"^{code}$") as exc:
            await engine.load(REQUEST)
        if case == "unavailable":
            assert exc.value.retry_after
    else:
        assert await engine.load(REQUEST) == b"response bytes"
        chart.body.assert_awaited_once()
    assert launch.call_args.kwargs["proxy"] == {"server": PROXY}
    assert launch.call_args.kwargs["channel"] == "chrome"
    assert launch.call_args.kwargs["chromium_sandbox"]
    if case != "launch":
        context.route.assert_not_called()
        context.close.assert_awaited_once()
        client.close.assert_awaited_once()
        page.remove_listener.assert_called_once()


def page_without_chart_request(monkeypatch, request, document):
    monkeypatch.setattr(browser, "_CHART_TIMEOUT", 0)
    page = SimpleNamespace(
        goto=AsyncMock(return_value=None),
        on=Mock(),
        remove_listener=Mock(),
        url=request.page,
        content=AsyncMock(return_value=document),
    )
    context = SimpleNamespace(new_page=AsyncMock(return_value=page), close=AsyncMock())
    return SimpleNamespace(new_context=AsyncMock(return_value=context)), page


@pytest.mark.parametrize(
    ("html", "redirected", "error"),
    [
        ("<title>Access denied</title>", False, "forbidden"),
        ("<main></main>", True, "invalid_data"),
        ("<main></main>", False, None),
    ],
)
async def test_missing_xhr_never_reloads_or_accepts_a_denial(
    monkeypatch, html, redirected, error
):
    client, page = page_without_chart_request(monkeypatch, REQUEST, html)
    if redirected:
        page.url = "https://example.invalid/"
    if error is not None:
        with pytest.raises(ProviderError, match=error):
            await PlaywrightPageLoader._document(client, REQUEST)
    else:
        with pytest.raises(TimeoutError):
            await PlaywrightPageLoader._document(client, REQUEST)
    page.goto.assert_awaited_once()
    assert page.content.await_count == int(not redirected)
