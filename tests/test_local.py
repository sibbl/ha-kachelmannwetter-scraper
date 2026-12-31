"""Only explicitly selected, bounded files may become a weather snapshot."""

import json
from datetime import UTC, datetime

import pytest

from custom_components.kachelmannwetter_scraper.provider import ProviderError
from custom_components.kachelmannwetter_scraper.provider.local import LocalProvider, local_ids

NOW = datetime(2026, 12, 31, 15, tzinfo=UTC)


async def test_validate_directory_and_import(tmp_path):
    payload = {
        "version": 1,
        "location": "musterstadt",
        "timezone": "Europe/Berlin",
        "kind": "analysis",
        "valid_at": NOW.isoformat(),
        "current": {"temperature": 0},
    }
    (tmp_path / "musterstadt.json").write_text(json.dumps(payload))
    (tmp_path / "other.json").symlink_to(tmp_path / "musterstadt.json")
    assert local_ids(tmp_path) == ["musterstadt"]
    assert (await LocalProvider(tmp_path, "musterstadt").fetch(NOW)).current == {
        "temperature": 0
    }
    for location in ("other", "../escape", "https://example.com", "missing", ""):
        with pytest.raises(ProviderError):
            await LocalProvider(tmp_path, location).fetch(NOW)


@pytest.mark.parametrize(
    "data",
    [
        b"<html>layout changed</html>",
        b"[]",
        b"{}",
        b"null",
        b"{",
        b" " * 1_048_577,
        b"\xff",
        b'{"a":1,"a":2}',
    ],
)
async def test_never_accept_html_or_invalid_bytes(tmp_path, data):
    (tmp_path / "demo.json").write_bytes(data)
    with pytest.raises(ProviderError):
        await LocalProvider(tmp_path, "demo").fetch(NOW)


async def test_missing_folder_and_unreadable_file(tmp_path, monkeypatch):
    from pathlib import Path

    assert local_ids(tmp_path / "absent") == []
    path = tmp_path / "weather.json"
    path.touch()

    def denied(*args, **kwargs):
        raise PermissionError("cannot read private path")

    monkeypatch.setattr(Path, "open", denied)
    with pytest.raises(ProviderError, match="cannot_connect"):
        await LocalProvider(tmp_path, "weather").fetch(NOW)
