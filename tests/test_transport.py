"""One explicit network route, no fallback on denial, shared by the public providers."""

from contextlib import asynccontextmanager

import pytest

from custom_components.kachelmannwetter_scraper.provider import ProviderError
from custom_components.kachelmannwetter_scraper.provider.access import ChartRequest
from custom_components.kachelmannwetter_scraper.provider.client import DwdProvider
from custom_components.kachelmannwetter_scraper.provider.transport import (
    AiohttpPageLoader,
    normalize_proxy,
)

from .http import Requests
from .test_dwd import CSV, KMZ, NOW

PROXY = "http://proxy.example:3128"


@pytest.mark.parametrize(
    ("text", "expected"),
    [
        (None, None),
        (" ", None),
        ("  HTTP://Proxy.example:3128/ ", PROXY),
        ("https://proxy.example:443", "https://proxy.example:443"),
        ("http://[::1]:8000", "http://[::1]:8000"),
        ("http://127.0.0.1:8080", "http://127.0.0.1:8080"),
    ],
)
def test_normalized_proxy(text, expected):
    assert normalize_proxy(text) == expected


@pytest.mark.parametrize(
    "text",
    [
        "socks5://proxy.example:8080",
        "proxy.example:8000",
        "http://proxy.example",
        "https://proxy.example:0",
        "https://proxy.example:65536",
        "http://proxy.example:eighty",
        "http://proxy.example:8000/path",
        "http://proxy.example:8000?query",
        "http://proxy.example:8000#fragment",
        "http://proxy.example:8080,other.example:80",
        PROXY.replace("://", "://test:private@"),
        PROXY.replace("://", "://test@"),
        "http://:8080",
        PROXY.replace("proxy.example", "[::1"),
        "http://proxy.\nexample:8080",
        "http://proxy%2eexample:8080",
        "http://proxy.example\\evil:8080",
        "http://-test.example:8080",
        "http://proxy..example:80",
        "http://" + "a" * 256 + ":8080",
    ],
)
def test_reject_ambiguous_proxy_and_credentials(text):
    with pytest.raises(ProviderError, match=r"^invalid_proxy$"):
        normalize_proxy(text)


async def test_proxy_for_both_products_and_light_html_loader():
    http = Requests()
    http.add(KMZ)
    http.add(CSV)
    http.add(b"")
    http.add(status=403)
    seen = []

    @asynccontextmanager
    async def record(url, **kwargs):
        seen.append(kwargs["proxy"])
        async with http.get(url, **kwargs) as result:
            yield result

    http.session.get = record
    client = DwdProvider(http.session, "10471", True, proxy=PROXY)
    loader = AiohttpPageLoader(http.session, PROXY)
    assert "proxy.example" not in repr(client) + repr(loader)
    await client.fetch(NOW)
    assert await loader.load(ChartRequest("1-test")) == b""
    with pytest.raises(ProviderError, match=r"^forbidden$"):
        await loader.load(ChartRequest("1-test"))
    assert seen == [PROXY] * 4
    assert len(http.urls) == 4


@pytest.mark.usefixtures("socket_enabled")
async def test_local_connect_denied_never_becomes_a_direct_get():
    """An actual CONNECT is answered locally. There is no remote lookup or connection."""
    import asyncio

    from aiohttp import ClientSession
    from pytest_socket import socket_allow_hosts

    socket_allow_hosts(["127.0.0.1"], allow_unix_socket=True)
    lines = []

    async def proxy(reader, writer):
        request = await reader.readuntil(b"\r\n\r\n")
        lines.append(request.splitlines()[0])
        writer.write(
            b"HTTP/1.1 407 Proxy Authentication Required\r\nContent-Length: 0\r\n\r\n"
        )
        await writer.drain()
        writer.close()
        await writer.wait_closed()

    async with (
        await asyncio.start_server(proxy, "127.0.0.1", 0) as server,
        ClientSession() as session,
    ):
        port = server.sockets[0].getsockname()[1]
        address = f"http://127.0.0.1:{port}"
        from custom_components.kachelmannwetter_scraper.provider.transport import (
            CurlPageLoader,
        )

        for client in (AiohttpPageLoader(session, address), CurlPageLoader(address)):
            with pytest.raises(ProviderError, match=r"^proxy_error$"):
                await client.load(ChartRequest("1-test"))
    assert lines == [b"CONNECT kachelmannwetter.com:443 HTTP/1.1"] * 2


def test_normalized_proxy_rejects_ambiguous_authority():
    with pytest.raises(ProviderError, match="invalid_proxy"):
        normalize_proxy("http://proxy.example:03128")


@pytest.mark.parametrize(
    ("status", "code"),
    [
        (200, None),
        (401, "forbidden"),
        (403, "forbidden"),
        (404, "invalid_location"),
        (407, "proxy_error"),
        (429, "rate_limited"),
        (451, "forbidden"),
        (302, "http_error"),
        (500, "http_error"),
    ],
)
async def test_curl_stream_status_and_route(monkeypatch, status, code):
    from unittest.mock import MagicMock

    from curl_cffi import CurlOpt, requests

    from custom_components.kachelmannwetter_scraper.provider.transport import CurlPageLoader

    session = MagicMock()
    monkeypatch.setattr(requests, "Session", session)
    get = session.return_value.__enter__.return_value.get
    request = ChartRequest("1-test", trend=True)

    def send(url, *, headers, proxy, timeout, content_callback):
        assert url == request.url and headers == request.headers
        assert proxy == PROXY and timeout == (5, 10)
        assert content_callback(b"") == 0
        assert content_callback(b"abc") == 3
        assert content_callback(b"de") == 2
        return MagicMock(status_code=status, headers={"Retry-After": "8000"})

    get.side_effect = send
    client = CurlPageLoader(PROXY)
    assert PROXY not in repr(client)
    if code:
        with pytest.raises(ProviderError, match=f"^{code}$") as exc:
            await client.load(request)
        assert exc.value.retry_after is not None
    else:
        assert await client.load(request) == b"abcde"
    get.assert_called_once()
    session.assert_called_once_with(
        impersonate="chrome",
        trust_env=False,
        discard_cookies=True,
        allow_redirects=False,
        retry=0,
        curl_options={CurlOpt.NOPROXY: ""},
    )
    session.return_value.__exit__.assert_called_once()


@pytest.mark.parametrize(
    ("cause", "code"),
    [
        ("overflow", "invalid_data"),
        ("overflow_success", "invalid_data"),
        ("timeout", "cannot_connect"),
        ("connect", "cannot_connect"),
        ("proxy", "proxy_error"),
        ("import", "client_unavailable"),
    ],
)
async def test_curl_failures_bounded_and_redacted(monkeypatch, cause, code):
    from unittest.mock import MagicMock

    from curl_cffi import CurlOpt, requests

    from custom_components.kachelmannwetter_scraper.provider.transport import (
        MAX_HTML,
        CurlPageLoader,
    )

    session = MagicMock()
    monkeypatch.setattr(requests, "Session", session)
    get = session.return_value.__enter__.return_value.get

    def send(url, **kwargs):
        assert kwargs["proxy"] is None
        if cause == "overflow_success":
            kwargs["content_callback"](b"." * (MAX_HTML + 1))
            return MagicMock(status_code=200, headers={})
        if cause == "overflow":
            assert kwargs["content_callback"](b"." * (MAX_HTML + 1)) != MAX_HTML + 1
        if cause == "proxy":
            raise requests.exceptions.ProxyError(PROXY)
        if cause == "timeout":
            raise TimeoutError
        if cause == "import":
            raise ImportError
        raise requests.exceptions.RequestException(url)

    get.side_effect = send
    with pytest.raises(ProviderError, match=f"^{code}$"):
        await CurlPageLoader().load(ChartRequest("1-test"))
    assert session.call_args.kwargs["curl_options"] == {CurlOpt.PROXY: ""}
    get.assert_called_once()
