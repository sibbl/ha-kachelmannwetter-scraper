"""Restoration must not turn a corrupt record into a fresh acquisition."""

from datetime import timedelta

import pytest

from custom_components.kachelmannwetter_scraper.cache import Snapshot, restore
from custom_components.kachelmannwetter_scraper.provider.parser import parse_document

from .conftest import NOW, SITE, document


@pytest.mark.parametrize(
    "change",
    [
        {"report": "corrupted"},
        {"attempted": None},
        {"success": None},
        {"success": (NOW + timedelta(days=1)).isoformat()},
        {"error": "path to a private file"},
        {"failures": -1},
        {"failures": True},
        {"failures": 1, "error": None},
        {"failures": 0, "error": "invalid_data"},
        {"report": document("wrong-location")},
        {"report": document(now=NOW + timedelta(days=1))},
        {"report": document() | {"run": (NOW + timedelta(minutes=6)).isoformat()}},
        {"report": document() | {"station_time": (NOW + timedelta(minutes=6)).isoformat()}},
        {"attempted": (NOW + timedelta(days=1)).isoformat()},
    ],
)
def test_inconsistent_cache_is_discarded(change):
    original = Snapshot(parse_document(document(), SITE), NOW, NOW)
    assert restore(original.serialize() | change, SITE, NOW) == Snapshot()


def test_no_report_yet_obeys_saved_backoff():
    assert Snapshot().due(timedelta(hours=1)) is None
    status = Snapshot(attempted=NOW, failures=123, error="cannot_connect")
    assert restore(status.serialize(), SITE, NOW) == status
    assert status.due(timedelta(hours=1)) == NOW + timedelta(days=1)
