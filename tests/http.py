"""Simulate the aiohttp boundary, including context-manager and stream errors."""

from collections import deque
from contextlib import asynccontextmanager
from types import SimpleNamespace
from unittest.mock import Mock

from aiohttp import ClientSession


class Requests:
    def __init__(self):
        self.queue = deque()
        self.urls = []
        self.session = Mock(spec=ClientSession)
        self.session.get = self.get

    def add(self, data=b"", status=200, retry=None):
        self.queue.append((data, status, retry))

    @asynccontextmanager
    async def get(self, url, **kwargs):
        assert kwargs["allow_redirects"] is False
        assert 0 < kwargs["timeout"].total <= 20
        self.urls.append(url)
        data, status, retry = self.queue.popleft()
        if isinstance(data, Exception):
            raise data

        async def chunks(size):
            for start in range(0, len(data), size):
                yield data[start : start + size]

        yield SimpleNamespace(
            status=status,
            content=SimpleNamespace(iter_chunked=chunks),
            headers={"Retry-After": retry} if retry else {},
        )
