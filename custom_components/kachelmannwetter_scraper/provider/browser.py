"""Optional, local Playwright implementation. No browser is installed at runtime."""

import asyncio
import importlib
from dataclasses import dataclass, field
from types import ModuleType
from typing import Any
from urllib.parse import parse_qs, urlsplit

from . import ProviderError
from .access import HOST, ChartRequest
from .charts import check_document
from .transport import MAX_HTML, check_status, normalize_proxy

_CHART_TIMEOUT = 20


async def playwright_api() -> ModuleType:
    """Only import the optional dependency off the event loop."""
    try:
        return await asyncio.to_thread(importlib.import_module, "playwright.async_api")
    except ImportError, OSError:
        raise ProviderError("browser_unavailable") from None


def _matches(url: str, request: ChartRequest) -> bool:
    """Accept only the requested first-party city, product and metric units."""
    try:
        target = urlsplit(url)
        if f"{target.scheme}://{target.netloc}" != HOST or target.path != request.path:
            return False
        query = parse_qs(target.query, keep_blank_values=True, max_num_fields=50)
    except ValueError:
        return False
    expected = request.params
    return query.get("city_id") == [expected["city_id"]] and all(
        key not in query or query[key] == [expected[key]]
        for key in ("unit_t", "unit_v", "unit_p", "unit_l", "lang")
    )


@dataclass(frozen=True, slots=True)
class PlaywrightPageLoader:
    """Observe the chart response in a clean browser context, without interception."""

    proxy: str | None = field(default=None, repr=False)
    channel: str | None = None

    async def load(self, request: ChartRequest) -> bytes:
        proxy = normalize_proxy(self.proxy)
        api = await playwright_api()
        started = False
        try:
            async with asyncio.timeout(45), api.async_playwright() as pw:
                browser = await pw.chromium.launch(
                    channel=self.channel,
                    headless=False,
                    chromium_sandbox=True,
                    proxy={"server": proxy} if proxy else None,
                    timeout=10000,
                )
                started = True
                try:
                    return await self._document(browser, request)
                finally:
                    await browser.close()
        except api.Error, OSError, TimeoutError, NotImplementedError:
            raise ProviderError(
                "cannot_connect" if started else "browser_unavailable"
            ) from None

    @staticmethod
    async def _document(browser: Any, request: ChartRequest) -> bytes:
        context = await browser.new_context(accept_downloads=False)
        page = await context.new_page()
        matched = asyncio.get_running_loop().create_future()

        def observe(response: Any) -> None:
            if matched.done() or response.request.method != "GET":
                return
            if response.url == request.page:
                if response.status >= 400:
                    matched.set_result(response)
                return
            if response.request.resource_type in {"fetch", "xhr"} and _matches(
                response.url, request
            ):
                matched.set_result(response)

        page.on("response", observe)
        try:
            # The first document can be replaced by the site's own JavaScript.
            # A response listener installed before goto sees both navigations.
            landing = await page.goto(request.page, wait_until="commit", timeout=20000)
            if landing is not None:
                check_status(landing.status, landing.headers.get("retry-after"))
            try:
                response = await asyncio.wait_for(matched, timeout=_CHART_TIMEOUT)
            except TimeoutError:
                # The site may embed the series in its own document instead of
                # issuing a separate XHR. Inspect this page without reloading it.
                if page.url != request.page:
                    raise ProviderError("invalid_data") from None
                document: bytes = (await page.content()).encode()
                check_document(document)
                marker = (
                    b"hc_data_14days_xaxis" if request.trend else b"hccompact_model_starttime"
                )
                if marker not in document:
                    raise
                return document
            check_status(response.status, response.headers.get("retry-after"))
            if page.url != request.page:
                raise ProviderError("invalid_data")
            length = response.headers.get("content-length", "")
            if length and (
                not length.isdecimal() or len(length) > 10 or int(length) > MAX_HTML
            ):
                raise ProviderError("invalid_data")
            data: bytes = await response.body()
            check_document(data)
            return data
        finally:
            page.remove_listener("response", observe)
            await context.close()
