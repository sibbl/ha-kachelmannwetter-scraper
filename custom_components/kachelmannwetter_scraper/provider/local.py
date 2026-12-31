"""Read an explicitly named file under the HA config directory."""

import asyncio
import json
import re
from dataclasses import dataclass
from datetime import datetime
from pathlib import Path
from typing import Any

from ..models import Report
from . import ProviderError
from .parser import parse_document

LOCATION_ID = re.compile(r"[a-z0-9][a-z0-9_-]{0,63}")
MAX_BYTES = 1_048_576


def local_ids(directory: Path) -> list[str]:
    """Return selectable names only. Do not follow links to unrelated files."""
    if directory.is_symlink() or not directory.is_dir():
        return []
    return sorted(
        p.stem
        for p in directory.glob("*.json")
        if LOCATION_ID.fullmatch(p.stem) and not p.is_symlink() and p.is_file()
    )


def _unique(items: list[tuple[str, Any]]) -> dict[str, Any]:
    result = dict(items)
    if len(result) != len(items):
        raise ValueError
    return result


@dataclass(frozen=True)
class LocalProvider:
    """A local snapshot is never refreshed by shifting its timestamps."""

    directory: Path
    location: str

    async def fetch(self, now: datetime) -> Report:
        return await asyncio.to_thread(self._load)

    def _load(self) -> Report:
        if not LOCATION_ID.fullmatch(self.location):
            raise ProviderError("invalid_location")
        path = self.directory / f"{self.location}.json"
        try:
            if self.directory.is_symlink() or path.is_symlink() or not path.is_file():
                raise ProviderError("invalid_location")
            with path.open("rb") as stream:
                raw = stream.read(MAX_BYTES + 1)
            if len(raw) > MAX_BYTES:
                raise ValueError
            doc = json.loads(raw.decode("utf-8"), object_pairs_hook=_unique)
        except OSError as err:
            raise ProviderError("cannot_connect") from err
        except (ValueError, RecursionError) as err:
            raise ProviderError("invalid_data") from err
        return parse_document(doc, self.location)
