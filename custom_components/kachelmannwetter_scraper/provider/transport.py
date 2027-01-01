"""Small, replaceable page loader and bounded downloads. No Home Assistant imports."""

import asyncio
import re
from dataclasses import dataclass, field
from datetime import UTC, datetime, timedelta
from email.utils import parsedate_to_datetime
from ipaddress import IPv6Address
from typing import Protocol
from urllib.parse import urlsplit

from aiohttp import (
    ClientError,
    ClientHttpProxyError,
    ClientProxyConnectionError,
    ClientSession,
    ClientTimeout,
)

from . import ProviderError
from .access import ChartRequest

TIMEOUT = ClientTimeout(total=15, connect=5, sock_read=10)
MAX_HTML = 4 * 1024 * 1024
AGENT = "KachelmannwetterScraper"
USER_AGENT = f"{AGENT} (+https://github.com/sibbl/ha-kachelmannwetter-scraper)"
_LABEL = re.compile(r"[a-z0-9](?:[a-z0-9-]{0,61}[a-z0-9])?")


class PageLoader(Protocol):
    """Read one requested chart. Never share credentials or retry on denial."""

    async def load(self, request: ChartRequest) -> bytes: ...


def normalize_proxy(raw: str | None) -> str | None:
    """Accept an explicit HTTP(S) proxy only. Reject secrets, PAC and bypass lists."""
    text = (raw or "").strip()
    if not text:
        return None
    try:
        if (
            len(text) > 280
            or not text.isascii()
            or any(c in text for c in ("?", "#", "%", "@", "\\"))
            or any(ord(c) < 33 or ord(c) == 127 for c in text)
        ):
            raise ValueError
        parts = urlsplit(text)
        host = parts.hostname
        port = parts.port
        if (
            not host
            or not port
            or parts.scheme not in ("http", "https")
            or parts.path not in ("", "/")
            or len(host) > 253
        ):
            raise ValueError
        if ":" in host:
            host = f"[{IPv6Address(host)}]"
        elif not all(_LABEL.fullmatch(label) for label in host.split(".")):
            raise ValueError
        if parts.netloc.lower() != f"{host}:{port}":
            raise ValueError
        return f"{parts.scheme}://{host}:{port}"
    except ValueError:
        raise ProviderError("invalid_proxy") from None


def retry_after(value: str | None) -> datetime | None:
    """Relative delays start on receipt, even for the second request of a cycle."""
    if not value:
        return None
    try:
        if value.isascii() and value.isdigit():
            return datetime.now(UTC) + timedelta(seconds=int(value))
        instant = parsedate_to_datetime(value)
        if instant.tzinfo is not None:
            return instant.astimezone(UTC)
    except OverflowError:
        return datetime.max.replace(tzinfo=UTC)
    except ValueError:
        pass
    return None


def check_status(status: int, retry: str | None) -> None:
    if status != 200:
        code = {
            401: "forbidden",
            403: "forbidden",
            404: "invalid_location",
            407: "proxy_error",
            429: "rate_limited",
            451: "forbidden",
        }.get(status, "http_error")
        raise ProviderError(code, retry_after(retry))


async def download(
    session: ClientSession,
    url: str,
    *,
    proxy: str | None,
    limit: int,
    client_timeout: ClientTimeout = TIMEOUT,
    headers: dict[str, str] | None = None,
) -> bytes:
    """Perform exactly one GET. Preserve TLS verification even with a proxy."""
    try:
        async with session.get(
            url,
            timeout=client_timeout,
            allow_redirects=False,
            proxy=normalize_proxy(proxy),
            headers=headers,
        ) as response:
            check_status(response.status, response.headers.get("Retry-After"))
            buf = bytearray()
            async for chunk in response.content.iter_chunked(65536):
                if len(buf) + len(chunk) > limit:
                    raise ProviderError("invalid_data")
                buf.extend(chunk)
            return bytes(buf)
    except ClientHttpProxyError, ClientProxyConnectionError:
        raise ProviderError("proxy_error") from None
    except ClientError, TimeoutError:
        raise ProviderError("cannot_connect") from None


@dataclass(frozen=True, slots=True)
class AiohttpPageLoader:
    """Use HA's existing aiohttp session. No browser or extra dependency."""

    session: ClientSession = field(repr=False)
    proxy: str | None = field(default=None, repr=False)

    async def load(self, request: ChartRequest) -> bytes:
        return await download(
            self.session,
            request.url,
            proxy=self.proxy,
            limit=MAX_HTML,
            headers={"User-Agent": USER_AGENT, **request.headers},
        )


@dataclass(frozen=True, slots=True)
class CurlPageLoader:
    """The native curl_cffi client is also shipped in both tested HA images."""

    proxy: str | None = field(default=None, repr=False)

    def _read(self, request: ChartRequest) -> bytes:
        # Keep the optional native library import and all its I/O off HA's loop.
        from curl_cffi import CurlECode, CurlOpt, requests
        from curl_cffi.curl import CURL_WRITEFUNC_ERROR

        proxy = normalize_proxy(self.proxy)
        data = bytearray()
        too_large = False

        def collect(chunk: bytes) -> int:
            nonlocal too_large
            if len(data) + len(chunk) > MAX_HTML:
                too_large = True
                return CURL_WRITEFUNC_ERROR
            data.extend(chunk)
            return len(chunk)

        # libcurl can read *_PROXY and NO_PROXY independently of requests.
        # Either use exactly the route from the HA entry, or connect directly.
        options = {CurlOpt.NOPROXY: ""} if proxy else {CurlOpt.PROXY: ""}
        try:
            with requests.Session(
                impersonate="chrome",
                trust_env=False,
                discard_cookies=True,
                allow_redirects=False,
                retry=0,
                curl_options=options,
            ) as session:
                result = session.get(
                    request.url,
                    headers=request.headers,
                    proxy=proxy,
                    timeout=(5, 10),
                    content_callback=collect,
                )
                check_status(result.status_code, result.headers.get("Retry-After"))
                if too_large:
                    raise ProviderError("invalid_data")
        except requests.exceptions.ProxyError:
            raise ProviderError("proxy_error") from None
        except (requests.exceptions.RequestException, OSError, TimeoutError) as err:
            # libcurl can report an unsuccessful CONNECT (including 407)
            # as a generic connection error before any target response.
            if proxy and getattr(err, "code", None) in {
                CurlECode.COULDNT_RESOLVE_PROXY,
                CurlECode.COULDNT_CONNECT,
                CurlECode.PROXY,
            }:
                raise ProviderError("proxy_error") from None
            if too_large:
                raise ProviderError("invalid_data") from None
            raise ProviderError("cannot_connect") from None
        return bytes(data)

    async def load(self, request: ChartRequest) -> bytes:
        try:
            return await asyncio.to_thread(self._read, request)
        except ImportError:
            raise ProviderError("client_unavailable") from None
