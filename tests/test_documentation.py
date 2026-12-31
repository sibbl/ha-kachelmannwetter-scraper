"""Tests for the examples users copy from the German documentation."""

import json
import re
from datetime import datetime
from hashlib import sha256
from urllib.parse import unquote, urlsplit

import yaml
from homeassistant.setup import async_setup_component

from custom_components.kachelmannwetter_scraper.provider.dwd import parse_dwd
from custom_components.kachelmannwetter_scraper.provider.parser import parse_document
from scripts.catalog import ROOT, tables, update_reference

from .ha import common
from .test_dwd import CSV, FIXTURES, KMZ
from .test_sensor import entity_id

README = (ROOT / "README.md").read_text()
EXAMPLES = [yaml.safe_load(block) for block in re.findall(r"```yaml\n(.*?)```", README, re.S)]


def test_readme_covers_entire_catalog_and_matrix():
    assert tables() in README
    ref = (ROOT / "docs/referenz.md").read_text()
    assert ref == update_reference(ref)
    assert len(EXAMPLES) == 5
    assert {item["forecast_type"] for item in EXAMPLES[0]["cards"]} == {"hourly", "daily"}
    assert all(item["type"] == "custom:mushroom-entity-card" for item in EXAMPLES[1]["cards"])


def test_internal_links_point_to_existing_files_and_headings():
    docs = [
        ROOT / "README.md",
        ROOT / "CHANGELOG.md",
        ROOT / "SECURITY.md",
        FIXTURES / "README.md",
        *ROOT.glob("docs/*.md"),
        *ROOT.glob("custom_components/*/*.md"),
    ]
    for doc in docs:
        contents = re.sub(r"```.*?```|`[^`]*`", "", doc.read_text(), flags=re.S)
        definitions = set(re.findall(r"^\[([^]]+)\]: ", contents, re.M))
        assert set(re.findall(r"\]\[([^]]+)\]", contents)) <= definitions, doc
        for href in re.findall(r"\]\(([^)]+)\)", contents):
            link = urlsplit(href)
            if link.scheme or link.netloc:
                continue
            target = (doc.parent / unquote(link.path)).resolve() if link.path else doc
            assert target.is_relative_to(ROOT) and target.exists(), (doc, href)
            if link.fragment:
                headings = re.findall(r"^#+ (.+)$", target.read_text(), re.M)
                anchors = {
                    re.sub(r"[^\w -]", "", heading.lower()).replace(" ", "-")
                    for heading in headings
                }
                assert unquote(link.fragment) in anchors, (doc, href)


def test_archived_observations_and_forecasts_match_the_published_checksums():
    records = re.findall(
        r"^([a-f0-9]{64})  (10471\.(?:kmz|csv))$", (FIXTURES / "README.md").read_text(), re.M
    )
    assert len(records) == 2
    for digest, name in records:
        assert sha256((FIXTURES / name).read_bytes()).hexdigest() == digest


def test_json_examples_have_original_dwd_timestamps_and_values():
    description = (ROOT / "docs/datenformat.md").read_text()
    examples = [
        json.loads((FIXTURES / "10471.json").read_text()),
        *(json.loads(block) for block in re.findall(r"```json\n(.*?)```", description, re.S)),
    ]
    assert len(examples) == 2
    when = datetime.fromisoformat("2026-12-31T16:04:22.349907+00:00")
    original = parse_dwd(KMZ, CSV, "10471", when)
    for example in examples:
        report = parse_document(example, "10471")
        assert report.valid_at == original.valid_at
        assert report.run == original.run
        assert report.station_time == original.station_time
        assert report.current.items() <= original.current.items()
        assert report.station.items() <= original.station.items()
        for instant, values in report.hourly.items():
            assert values.items() <= original.hourly[instant].items()


async def test_readme_actions_return_results(hass, entry):
    from homeassistant.helpers import config_validation as cv
    from homeassistant.helpers.script import Script

    real_id = entity_id(hass, entry, "weather", "weather")
    for action, expected in zip(EXAMPLES[2:4], (48, 14), strict=True):
        target = action["target"]["entity_id"]
        # The installed language determines the generated registry id.
        script = Script(
            hass,
            cv.SCRIPT_SCHEMA([action | {"target": {"entity_id": real_id}}]),
            "Forecast example",
            "test",
        )
        result = await script.async_run()
        assert result
        assert target == "weather.kachelmannwetter_musterstadt"
        assert (
            len(result.variables[action["response_variable"]][real_id]["forecast"]) == expected
        )


async def test_readme_automation_suppresses_stale_data(hass):
    example = EXAMPLES[-1]
    stale = example["conditions"][0]["entity_id"]
    rain = example["triggers"][0]["entity_id"]
    calls = common.async_mock_service(hass, "persistent_notification", "create")
    hass.states.async_set(stale, "on")
    hass.states.async_set(rain, "0")
    assert await async_setup_component(hass, "automation", {"automation": [example]})
    await hass.async_block_till_done()
    for flag, count in (("on", 0), ("off", 1)):
        hass.states.async_set(stale, flag)
        hass.states.async_set(rain, "1")
        await hass.async_block_till_done()
        hass.states.async_set(rain, "3.2")
        await hass.async_block_till_done()
        assert len(calls) == count
    assert "3.2 mm" in calls[0].data["message"]
