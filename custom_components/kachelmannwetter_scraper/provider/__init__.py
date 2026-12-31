"""A provider is responsible for one location and one entire refresh."""

from datetime import datetime
from typing import Protocol

from ..models import Report


class ProviderError(Exception):
    """Stable error code, independent of sensitive input or request URLs."""

    def __init__(self, code: str, retry_after: datetime | None = None) -> None:
        super().__init__(code)
        self.code = code
        self.retry_after = retry_after


class Provider(Protocol):
    """Implemented without a Home Assistant dependency."""

    async def fetch(self, now: datetime) -> Report:
        """Fetch, validate and normalize a complete snapshot."""
        ...
