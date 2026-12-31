"""Verify the comparison matrix against the pinned reference, offline.

Only run on a trusted local Git repository. The command extracts and imports
the reference integration from the documented revision in a temporary directory.
It instantiates platform objects with stand-in coordinators, never its API client.
"""

import argparse
import asyncio
import json
import re
import subprocess
import sys
import tarfile
from importlib.metadata import version
from io import BytesIO
from pathlib import Path
from tempfile import TemporaryDirectory
from types import SimpleNamespace

import pytest_socket
from homeassistant.components.sensor import SensorStateClass

from custom_components.kachelmannwetter_scraper.fields import DAILY, HOURLY

from .package import ROOT

REVISION = "e51acd5568f288de16312e4337f8c52a6a5beb8b"
MATRIX = (ROOT / "docs/referenz.md").read_text()


def read_source(repository: Path, folder: Path) -> None:
    data = subprocess.check_output(
        ["git", "--no-replace-objects", "-C", repository, "archive", "--format=tar", REVISION]
    )
    with tarfile.open(fileobj=BytesIO(data)) as archive:
        archive.extractall(folder, filter="data")
    assert (folder / "LICENSE").read_text() in MATRIX
    links = re.findall(
        r"^\[.+?\]: https://github.com/globus243/kachelmannwetter-ha/blob/(\S+)", MATRIX, re.M
    )
    assert links
    for target in links:
        revision, path = target.split("/", 1)
        assert revision == REVISION
        name, _, lines = path.partition("#L")
        source = folder / name
        assert source.is_file(), name
        if lines:
            first, last = map(int, lines.split("-L"))
            assert 1 <= first <= last <= len(source.read_text().splitlines()), target
    print(len(links), "file references and the MIT notice verified")


def coordinator(fields=()):
    return SimpleNamespace(data={"data": dict.fromkeys(fields)}, last_update_success=True)


async def verify(folder: Path) -> None:
    sys.path.insert(0, str(folder))
    from custom_components.kachelmannwetter import binary_sensor, sensor, weather

    source = folder / "custom_components/kachelmannwetter"
    assert Path(sensor.__file__).parent == source
    translations = [
        json.loads((source / "translations" / f"{language}.json").read_bytes())["entity"]
        for language in ("de", "en")
    ]
    rows = {}
    for line in MATRIX.splitlines():
        if line.startswith("| `") and line.count("|") == 8:
            values = [item.strip(" `") for item in line.split("|")]
            rows[values[1]] = values[2:6]
    assert len(rows) == 95
    for station, optional, count in [
        (None, (), 52),
        (coordinator(["temp"]), (), 58),
        (coordinator(), (), 91),
        (
            coordinator(d.key for d in sensor.STATION_SENSORS),
            [d.key for d in sensor.CURRENT_OPTIONAL_SENSORS],
            95,
        ),
    ]:
        data = SimpleNamespace(
            current=coordinator(optional),
            station=station,
            station_id="test",
            station_name="test",
            api=None,
            **{
                name: coordinator()
                for name in ("fc1h", "fc3h", "fc6h", "day3", "trend", "astro")
            },
        )
        entry = SimpleNamespace(entry_id="test", runtime_data=data)
        entities = []
        for module in (sensor, binary_sensor, weather):
            await module.async_setup_entry(None, entry, entities.extend)
        assert len({e.unique_id for e in entities}) == len(entities) == count
        for entity in entities:
            key = entity.unique_id.removeprefix("test_")
            device_id = "test_station" if key.startswith("station_") else "test"
            info = entity.device_info
            if isinstance(info, dict):
                info = SimpleNamespace(**info)
            assert info.identifiers == {("kachelmannwetter", device_id)}
            if key == "weather":
                assert rows[key][0] == info.name
                continue
            platform = "binary_sensor" if key == "is_day" else "sensor"
            names = [
                labels[platform][entity.translation_key]["name"] for labels in translations
            ]
            state_class = getattr(entity, "state_class", None)
            assert state_class in (None, SensorStateClass.MEASUREMENT)
            actual = [
                " / ".join(dict.fromkeys(names)),
                str(getattr(entity, "native_unit_of_measurement", None) or "\N{EN DASH}"),
                str(entity.device_class or "\N{EN DASH}"),
                "M" if state_class else "\N{EN DASH}",
            ]
            assert actual == rows[key], (key, actual, rows[key])
        print(len(entities), "unique entities matched")
    assert set(weather.HOURLY_EXTRAS.values()) <= HOURLY.keys()
    assert (
        set(weather.TREND_EXTRAS.values()) | set(weather.DAY3_EXTRAS.values()) <= DAILY.keys()
    )
    print(
        "Hourly and daily extra fields verified with Home Assistant", version("homeassistant")
    )


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("repository", type=Path)
    with TemporaryDirectory() as work:
        root = Path(work)
        read_source(parser.parse_args().repository, root)
        pytest_socket.disable_socket(allow_unix_socket=True)
        asyncio.run(verify(root))
