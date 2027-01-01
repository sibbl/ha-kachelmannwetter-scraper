"""Install the ZIP into an isolated, loopback-only HA Container and exercise the UI APIs.

Run from the repository root with python -m scripts.smoke. Never uses the host
HA configuration, auth tokens, a fixed port, or the host's network namespace.
"""

import argparse
import asyncio
import itertools
import json
import os
import re
import secrets
import subprocess
import time
from datetime import UTC, datetime, timedelta
from pathlib import Path
from shutil import copy2, copyfile
from tempfile import TemporaryDirectory
from zipfile import ZipFile
from zoneinfo import ZoneInfo

import requests
import yaml
from aiohttp import ClientSession

from custom_components.kachelmannwetter_scraper.catalog import SENSORS, html_source
from custom_components.kachelmannwetter_scraper.provider.access import site_id
from tests.conftest import ALL_GROUPS, SITE, document

from .package import DOMAIN, ROOT, build

CORE_VERSION = "2026.12.4"
CONFIG = """homeassistant:
  name: Smoke
  # Public DWD station 10471. No residential coordinates.
  latitude: 51.31509
  longitude: 12.44623
  elevation: 120
  time_zone: Europe/Berlin
  unit_system: metric
  country: DE
  currency: EUR
  language: de
http:
api:
auth:
config:
diagnostics:
frontend:
onboarding:
person:
websocket_api:
logger:
  default: warning
  logs:
    custom_components.kachelmannwetter_scraper.provider.client: debug
    custom_components.kachelmannwetter_scraper.provider.website: debug
"""

CARD_CONFIG = """lovelace:
  dashboards:
    weather-test:
      mode: yaml
      title: Wettertest
      filename: weather-test.yaml
"""

MUSHROOM_CONFIG = """  resource_mode: yaml
  resources:
    - url: /local/mushroom.js
      type: module
"""


def dashboard(
    entities: dict[str, str], *, live: bool, mushroom: bool, charts: bool = False
) -> dict:
    """Render the README examples, with headings identifying the test data."""
    weather_id = entities["weather"]
    examples = re.findall(r"```yaml\n(.*?)```", (ROOT / "README.md").read_text(), re.DOTALL)
    stack = yaml.safe_load(examples[0])
    for card, title in zip(stack["cards"], ("Stunden", "Tage"), strict=True):
        if charts:
            card.update(entity=weather_id, name=f"Kachelmannwetter · {title}")
        elif live:
            card.update(entity=weather_id, name=f"DWD Leipzig-Holzhausen · {title}")
        else:
            assert card["entity"] == weather_id
            card["name"] = f"Musterstadt · {title} · Testdaten"
    if mushroom:
        group = yaml.safe_load(examples[1])
        for card, field in zip(group["cards"], ("temperature", "prec_sum_3h"), strict=True):
            if charts:
                card["entity"] = entities[field]
            else:
                assert card["entity"] == entities[field]
        stack["cards"].append(group)
    return {"views": [{"title": "Wettertest", "cards": [stack]}]}


def docker(*args: str) -> str:
    return subprocess.run(
        ["docker", *args],
        check=True,
        text=True,
        stdout=subprocess.PIPE,
        stderr=subprocess.STDOUT,
        timeout=180,
    ).stdout.strip()


def until(check, seconds=100, poll=1):
    deadline = time.monotonic() + seconds
    while time.monotonic() < deadline:
        try:
            if value := check():
                return value
        except requests.ConnectionError, requests.Timeout:
            pass
        time.sleep(poll)
    raise TimeoutError(f"Timeout waiting for {check.__name__}")


class Instance:
    def __init__(self, name):
        self.name = name
        self.http = requests.Session()
        self.http.trust_env = False
        self.token = ""

    def ready(self):
        binding = docker("port", self.name, "8123/tcp")
        assert binding.startswith("127.0.0.1:") and "\n" not in binding, binding
        self.base = "http://" + binding
        endpoint = "/api/config" if self.token else "/api/onboarding"
        until(lambda: self.http.get(self.base + endpoint, timeout=3).ok)
        print("HA online", self.base, flush=True)

    def call(self, path, data=None):
        if self.token and time.monotonic() >= self.refresh_at:
            # HA access tokens expire after 30 minutes. Use the same test client
            # even if Docker selected a different loopback port after restart.
            self.authorize(
                {
                    "grant_type": "refresh_token",
                    "client_id": self.client,
                    "refresh_token": self.refresh,
                }
            )
        response = self.http.request(
            "POST" if data is not None else "GET",
            self.base + "/api/" + path,
            json=data,
            timeout=45,
        )
        if not response.ok:
            raise RuntimeError(f"HA API HTTP {response.status_code}")
        return response.json()

    def login(self):
        client = self.base + "/"
        self.password = secrets.token_urlsafe(24)
        code = self.call(
            "onboarding/users",
            {
                "name": "Local smoke",
                "username": "smoke",
                "password": self.password,
                "client_id": client,
                "language": "de",
            },
        )["auth_code"]
        self.client = client
        self.authorize({"grant_type": "authorization_code", "client_id": client, "code": code})
        print("Core", self.call("config")["version"], flush=True)

    def authorize(self, data):
        token = self.http.post(
            self.base + "/auth/token", data=data, headers={"Authorization": None}, timeout=15
        )

        token.raise_for_status()
        credentials = token.json()
        self.token = credentials["access_token"]
        self.refresh_at = time.monotonic() + credentials["expires_in"] - 120
        if "refresh_token" in credentials:
            self.refresh = credentials["refresh_token"]
        self.http.headers["Authorization"] = "Bearer " + self.token

    def configure(self, location, title, *, live=False, duplicate=False, charts=None):
        path = "config/config_entries/flow"
        init = self.call(path, {"handler": DOMAIN})
        assert init.get("step_id") == "user", init
        url = path + "/" + init["flow_id"]
        source = charts or ("dwd" if live else "local")
        form = self.call(url, {"source": source})
        assert (
            form.get("step_id")
            == {
                "dwd": "station",
                "local": "location",
                "kachelmannwetter": "web",
                "html": "html",
            }[source]
        )
        done = self.call(
            url,
            {
                "location": location,
                "name": title,
                "groups": ["current", "extended", "forecast"] if charts else ALL_GROUPS,
                "interval": 60,
            },
        )
        if duplicate:
            assert done.get("type") == "abort" and done.get("reason") == "already_configured"
            print("Duplicate site declined", flush=True)
            return None
        assert done.get("type") == "create_entry", done.get("errors", done.get("type"))

        def entry():
            return next(
                (
                    e["entry_id"]
                    for e in self.call("config/config_entries/entry?domain=" + DOMAIN)
                    if e["state"] == "loaded" and e["title"] == title
                ),
                None,
            )

        entry_id = until(entry)
        print("Config Flow OK", flush=True)
        return entry_id

    async def registry(self, entry_id, expected=141):
        async with (
            ClientSession() as session,
            session.ws_connect(self.base + "/api/websocket") as ws,
        ):
            assert (await ws.receive_json(timeout=10))["type"] == "auth_required"
            await ws.send_json({"type": "auth", "access_token": self.token})
            assert (await ws.receive_json(timeout=10))["type"] == "auth_ok"
            await ws.send_json({"id": 1, "type": "config/entity_registry/list"})
            message = await ws.receive_json(timeout=15)
            assert message["success"], message.get("error")
            records = [r for r in message["result"] if r["config_entry_id"] == entry_id]
            assert len({r["device_id"] for r in records}) == 1 and records[0]["device_id"]
            entities = {
                r["unique_id"].removeprefix(entry_id + "_"): r["entity_id"] for r in records
            }
            assert len(entities) == expected, len(entities)
            print("Registry", len(records), "entities on one device", flush=True)
            print(
                {
                    k: entities[k]
                    for k in (
                        "weather",
                        "temperature",
                        "prec_sum_3h",
                        "stale",
                        "last_success",
                        "station_temperature",
                    )
                    if k in entities
                },
                flush=True,
            )
            return records[0]["device_id"], entities

    def state(self, key):
        return self.call("states/" + self.entities[key])

    def restart_from_stopped(self):
        docker("start", self.name)
        self.ready()
        until(
            lambda: (
                self.http.get(
                    self.base + "/api/states/" + self.entities["temperature"], timeout=3
                ).ok
            )
        )

    def check_outage(self, cache: Path, source: Path):
        """Exercise a corrupt file, stale cache, expiry and recovery with real HA."""
        self.configure(SITE, "Duplicate", duplicate=True)
        second = source.with_name("zweiter-testort.json")
        write_fixture(second, -7.5)
        other_id = self.configure(second.stem, "Zweiter Testort")
        other_device, other = asyncio.run(self.registry(other_id))
        assert self.device != other_device
        assert self.entities.keys() == other.keys()
        assert set(self.entities.values()).isdisjoint(other.values())
        last_success = self.call("states/" + other["last_success"])["state"]
        self.call(
            "services/homeassistant/update_entity",
            {"entity_id": [*self.entities.values(), *other.values()]},
        )
        for stage in ("corrupt", "expired", "recovered"):
            docker("stop", "--timeout", "45", self.name)
            saved = json.loads(cache.read_text())
            snapshot = saved["data"]
            now = datetime.now(UTC).replace(microsecond=0)
            due = (now - timedelta(minutes=61)).isoformat()
            if stage == "recovered":
                snapshot["attempted"] = due
                write_fixture(source, 2.5)
            else:
                # Only age the stopped container's synthetic snapshot. Preserve
                # the original hourly and daily forecast data and all errors.
                stamp = (now - timedelta(hours=7)).isoformat() if stage == "expired" else due
                snapshot["success"] = stamp
                run = datetime.fromisoformat(stamp) - timedelta(hours=6)
                snapshot["report"].update(
                    valid_at=stamp, station_time=stamp, run=run.isoformat()
                )
                if stage == "corrupt":
                    snapshot["attempted"] = due
                    source.write_text("<html>not weather data</html>")
            cache.write_text(json.dumps(saved))
            self.restart_from_stopped()
            until(lambda: self.call("config")["state"] == "RUNNING")
            assert self.call("states/" + other["last_success"])["state"] == last_success
            assert float(self.call("states/" + other["temperature"])["state"]) == -7.5
            assert self.call("states/" + other["stale"])["state"] == "off"
            other_hours = self.forecasts("hourly", other["weather"])
            assert len(other_hours) in (47, 48) and other_hours[0]["temperature"] <= -7.5
            diag = self.call("diagnostics/config_entry/" + self.entry_id)["data"]
            if stage == "recovered":
                assert diag["failures"] == 0 and not diag["expired"]
                self.check(2.5)
            else:
                assert diag["status"] == "invalid_data" and diag["failures"] == 1
                assert diag["stale"] and diag["expired"] == (stage == "expired")
                assert diag["last_success"] == snapshot["success"]
                assert self.state("stale")["state"] == "on"
                if stage == "corrupt":
                    assert float(self.state("temperature")["state"]) == 1.5
                    assert self.state("temperature")["attributes"]["stale"]
                    assert self.forecasts("hourly")
                else:
                    assert diag["last_attempt"] == snapshot["attempted"]
                    for key in ("temperature", "station_temperature", "weather"):
                        assert self.state(key)["state"] == "unavailable"
            print(
                "Outage check",
                stage,
                diag["status"],
                self.state("temperature")["state"],
                "second site unchanged",
                flush=True,
            )

    def forecasts(self, kind, entity=None):
        entity = entity or self.entities["weather"]
        result = self.call(
            "services/weather/get_forecasts?return_response",
            {"type": kind, "entity_id": entity},
        )
        return result["service_response"][entity]["forecast"]

    def check_charts(self, source, location):
        """Check real forecasts and the actual normalized cache through HA's API."""
        status = self.state("connection_status")["state"]
        print("Chart connection", status, flush=True)
        assert status == "ok", status
        assert self.state("data_source")["state"] == source
        # A local copy can already be older than two polling intervals.
        # Re-reading such a file must never reset its age.
        age_minutes = int(self.state("data_age")["state"])
        stale = source == "html" and age_minutes >= 120
        assert self.state("stale")["state"] == ("on" if stale else "off")
        weather = self.state("weather")
        current = self.state("temperature")
        assert weather["attributes"]["source"] == "model"
        assert current["attributes"]["provider"] == source
        diag = self.call("diagnostics/config_entry/" + self.entry_id)
        serial = json.dumps(diag).lower()
        assert location not in serial and location.partition("-")[0] not in serial
        assert diag["data"]["source"] == source
        assert not diag["data"]["expired"]
        assert diag["data"]["stale"] == stale
        assert self.state("model_run")["state"] != "unknown"
        print(
            "Model run",
            self.state("model_run")["state"],
            "current hour known",
            current["state"] != "unknown",
            flush=True,
        )
        if current["state"] != "unknown":
            assert -80 <= float(current["state"]) <= 60
            assert abs(float(current["state"]) - weather["attributes"]["temperature"]) <= 0.1
            assert weather["state"] == self.state("condition")["state"]
        forecasts = {}
        for kind in ("hourly", "daily"):
            rows = self.forecasts(kind)
            instants = [datetime.fromisoformat(r["datetime"]) for r in rows]
            assert instants == sorted(set(instants))
            assert len(instants) == diag["data"][kind + "_rows"]
            assert instants and all(t.tzinfo for t in instants)
            if kind == "hourly":
                assert len(rows) >= 24
                assert all(
                    after - before == timedelta(hours=1)
                    for before, after in itertools.pairwise(instants)
                )
            else:
                assert 1 <= len(rows) <= 14
                assert all(t.astimezone(ZoneInfo("Europe/Berlin")).hour == 0 for t in instants)
                assert any("temp_max_low" in r and "temp_min_high" in r for r in rows)
            for row in rows:
                if row.get("temperature") is not None:
                    assert -80 <= row["temperature"] <= 60
                if row.get("precipitation") is not None:
                    assert row["precipitation"] >= 0
                if row.get("precipitation_probability") is not None:
                    assert 0 <= row["precipitation_probability"] <= 100
            print(kind, len(rows), instants[0], instants[-1], flush=True)
            forecasts[kind] = rows
        for period in (1, 3, 6, 12, 24):
            values = [row.get("precipitation") for row in forecasts["hourly"][:period]]
            sensor = self.state(f"prec_sum_{period}h")
            if None in values:
                assert sensor["state"] == "unknown"
            else:
                assert abs(float(sensor["state"]) - sum(values)) < 0.01
        print("HA forecasts, precipitation windows and diagnostics OK", flush=True)
        return forecasts

    def check_live(self):
        """Check model and observation independently, without a fixed temperature."""
        assert self.state("data_source")["state"] == "dwd"
        assert self.state("connection_status")["state"] == "ok"
        assert self.state("stale")["state"] == "off"
        weather = self.state("weather")
        print("DWD Leipzig-Holzhausen 10471, CC BY 4.0", weather["state"], flush=True)
        assert weather["attributes"]["source"] == "model"
        assert weather["state"] == self.state("condition")["state"]
        model_time = datetime.fromisoformat(weather["attributes"]["valid_at"])
        for key in (
            "temperature",
            "station_temperature",
            "precipitation_1h",
            "station_precipitation_1h",
        ):
            sensor = self.state(key)
            attrs = sensor["attributes"]
            station = key.startswith("station_")
            assert attrs["source"] == ("station" if station else "model")
            time_key = "measured_at" if station else "valid_at"
            timestamp = datetime.fromisoformat(attrs[time_key])
            assert timestamp.tzinfo and timestamp <= datetime.now(UTC) + timedelta(minutes=5)
            if not station:
                assert timestamp == model_time
            print(
                key, sensor["state"], attrs["unit_of_measurement"], attrs[time_key], flush=True
            )
            if "temperature" in key:
                assert -60 <= float(sensor["state"]) <= 60
            elif sensor["state"] != "unknown":
                assert float(sensor["state"]) >= 0
        print("Model run", self.state("model_run")["state"], flush=True)
        change = self.state("station_pressure_change")
        if change["state"] not in ("unknown", "unavailable"):
            metadata = change["attributes"]
            assert metadata["source"] == "calculated"
            assert metadata["pressure_reference"] == "mean_sea_level"
            start = datetime.fromisoformat(metadata["period_start"])
            end = datetime.fromisoformat(metadata["measured_at"])
            assert end - start == timedelta(hours=3)
            assert metadata["unit_of_measurement"] == "hPa"
            pressure = self.state("station_pressure_msl")
            assert pressure["attributes"]["measured_at"] == metadata["measured_at"]
            print("Station pressure", pressure["state"], "hPa", end, flush=True)
            print("Station pressure change", change["state"], "hPa", start, end, flush=True)
        diag = self.call("diagnostics/config_entry/" + self.entry_id)
        assert "leipzig" not in json.dumps(diag).lower()
        assert '"10471"' not in json.dumps(diag["data"])
        assert diag["data"]["source"] == "dwd"
        for kind in ("hourly", "daily"):
            forecast = self.forecasts(kind)
            instants = [datetime.fromisoformat(row["datetime"]) for row in forecast]
            assert instants == sorted(set(instants))
            assert len(instants) == diag["data"][kind + "_rows"]
            assert len(instants) >= (24 if kind == "hourly" else 3)
            assert all(dt.tzinfo is not None for dt in instants)
            if kind == "hourly":
                assert instants[0] == model_time + timedelta(hours=1)
                assert {row["is_daytime"] for row in forecast} == {True, False}
                assert all(row["is_daytime"] is row["is_day"] for row in forecast)
                amounts = [row.get("precipitation") for row in forecast[:3]]
                if None not in amounts:
                    total = float(self.state("prec_sum_3h")["state"])
                    assert abs(total - sum(amounts)) < 0.01
                    print(
                        "Three recorded forecast periods", amounts, "total", total, flush=True
                    )
            else:
                assert len(instants) <= 14
                assert all(
                    dt.astimezone(ZoneInfo("Europe/Berlin")).hour == 0 for dt in instants
                )
                print(
                    "First forecast day, min/max °C and total mm",
                    forecast[0].get("templow"),
                    forecast[0].get("temperature"),
                    forecast[0].get("precipitation"),
                    flush=True,
                )
            print(kind, len(forecast), instants[0], instants[-1], flush=True)

    def check(self, temperature):
        until(
            lambda: (
                self.http.get(
                    self.base + "/api/states/" + self.entities["weather"], timeout=3
                ).ok
            )
        )
        assert self.state("weather")["state"] == "snowy"
        assert float(self.state("temperature")["state"]) == temperature
        assert float(self.state("station_temperature")["state"]) == -2.7
        assert self.state("stale")["state"] == "off"
        assert self.state("connection_status")["state"] == "ok"
        for kind, count in (("hourly", 48), ("daily", 14)):
            forecasts = self.forecasts(kind)
            assert count - 1 <= len(forecasts) <= count, (kind, len(forecasts))
            assert "temperature" in forecasts[0]
            print(kind, len(forecasts), forecasts[0]["datetime"], flush=True)
        diag = self.call("diagnostics/config_entry/" + self.entry_id)
        assert SITE not in json.dumps(diag).lower()
        assert diag["data"]["source"] == "local"
        print("Temperature", temperature, "diagnostics OK", flush=True)

    def cards(self, output: Path, *, mushroom: bool, options: bool):
        """Optional browser check against this temporary instance only."""
        from playwright.sync_api import sync_playwright

        assert self.base.startswith("http://127.0.0.1:")
        with sync_playwright() as pw:
            browser = pw.chromium.launch(channel="chrome")
            page = browser.new_page(
                locale="de-DE",
                timezone_id="Europe/Berlin",
                viewport={"width": 950, "height": 980},
                device_scale_factor=2,
            )
            page.route(
                "**/*",
                lambda route: (
                    route.continue_()
                    if route.request.url.startswith(self.base + "/")
                    else route.abort()
                ),
            )
            page.goto(self.base + "/weather-test/0")
            page.locator("input[name=username]").fill("smoke")
            password = page.locator("input[type=password]")
            password.fill(self.password)
            password.press("Enter")
            cards = page.locator("hui-weather-forecast-card")
            for index in range(2):
                card = cards.nth(index)
                card.wait_for(state="visible")
                card.locator(".forecast").first.wait_for(state="visible")
            assert cards.count() == 2
            if mushroom:
                custom = page.locator("mushroom-entity-card")
                for index, (name, field, unit) in enumerate(
                    (
                        ("Temperatur", "temperature", "°C"),
                        ("Niederschlag in 3 h", "prec_sum_3h", "mm"),
                    )
                ):
                    card = custom.nth(index)
                    card.get_by_text(name, exact=True).wait_for(state="visible")
                    state = self.state(field)["state"]
                    shown = " ".join(card.aria_snapshot().split())
                    if state == "unknown":
                        assert "Unbekannt" in shown, shown
                    else:
                        expected = f"{float(state):.1f}".replace(".", ",")
                        assert f"{expected} {unit}" in shown, shown
                assert custom.count() == 2
                print(
                    "Two Mushroom cards rendered",
                    custom.nth(0).aria_snapshot(),
                    custom.nth(1).aria_snapshot(),
                    flush=True,
                )
            page.evaluate("document.fonts.ready")
            output.parent.mkdir(exist_ok=True, parents=True)
            page.locator("hui-vertical-stack-card").screenshot(
                path=output, animations="disabled"
            )
            print("Two native weather cards rendered", output, flush=True)
            if options:
                self.check_options(page)
            browser.close()

    def check_options(self, page):
        """Change the entry through the German frontend and restore it."""
        page.goto(self.base + "/config/integrations/integration/" + DOMAIN)
        expected = set(self.entities.values())
        charts = self.state("data_source")["state"] in {"html", "kachelmannwetter"}

        def loaded():
            return {s["entity_id"] for s in self.call("states")} & expected

        def click(label):
            page.get_by_role("button", name=label, exact=True).click()

        def entry_title():
            return next(
                item["title"]
                for item in self.call("config/config_entries/entry?domain=" + DOMAIN)
                if item["entry_id"] == self.entry_id
            )

        original_title = entry_title()
        assert loaded() == expected
        if charts:
            # Inspect the real web form without submitting a second location.
            click("Dienst hinzufügen")
            source = page.get_by_role("radio", name="Kachelmannwetter · Kompakt")
            source.wait_for(state="visible")
            assert source.is_checked()
            click("OK")
            location = page.get_by_role("textbox", name="URL oder Ortskennung")
            location.wait_for(state="visible")
            assert page.get_by_role("textbox", name="Proxy").input_value() == ""
            # Core 2026.10 renders the switch label as an adjacent paragraph.
            assert "14-Tage-Trend abrufen" in page.locator("body").aria_snapshot()
            assert page.get_by_role("switch").is_checked()
            assert page.get_by_role("checkbox").count() == 3
            assert page.get_by_role("radio").count() == 5
            assert page.get_by_role("radio", name="curl_cffi · Chrome-Profil").is_checked()
            click("Schließen")
            location.wait_for(state="hidden")
            print("Web form defaults, proxy field and all five clients OK", flush=True)
        group = "Weitere Wetterwerte" if charts else "Stationsmessungen"
        reduced_count = 57 if charts else 97
        for enabled in (False, True):
            title = original_title if enabled else "Umbenannter Testort"
            click("Konfigurieren")
            page.get_by_role("textbox", name="Gerätename").fill(title)
            page.get_by_role("spinbutton").fill("60" if enabled else "90")
            page.get_by_text(group, exact=True).click()
            click("OK")
            click("Fertigstellen")
            count = len(expected) if enabled else reduced_count
            until(lambda expected_count=count: len(loaded()) == expected_count, seconds=20)
            assert entry_title() == title
            assert self.state("temperature")["attributes"]["friendly_name"].startswith(title)
            if not charts:
                assert (self.entities["station_temperature"] in loaded()) == enabled
            print(title, group, enabled, count, "original entity IDs", flush=True)
        assert loaded() == expected
        if not charts:
            assert float(self.state("station_temperature")["state"]) == -2.7


def write_fixture(path: Path, temperature: float, *, aged: bool = False) -> None:
    now = datetime.now(UTC).replace(microsecond=0)
    data = document(location=path.stem, now=now.replace(minute=0, second=0))
    # Keep the initial synthetic report consistent with a controlled backdate.
    valid_at = now - timedelta(hours=1) if aged else now
    data["valid_at"] = valid_at.isoformat()
    data["station_time"] = valid_at.isoformat()
    data["current"]["temperature"] = temperature
    today = now.astimezone(ZoneInfo("Europe/Berlin")).date()
    for i, row in enumerate(data["daily"]):
        row["date"] = (today + timedelta(days=i)).isoformat()
        row["temp_max"] = 2 + i % 4
        row["temp_max_low"] = row["temp_max"] - 1
        row["temp_max_high"] = row["temp_max"] + 2
        row["condition"] = ("snowy", "cloudy", "partlycloudy", "rainy")[i % 4]
    for i, row in enumerate(data["hourly"]):
        row["temperature"] = temperature - (i % 5) / 2
    path.write_text(json.dumps(data))


def run(
    *,
    real_hour: bool,
    cards: Path | None = None,
    live: bool = False,
    mushroom_js: Path | None = None,
    options: bool = False,
    outage: bool = False,
    minimum: bool = False,
    kachelmann_live: bool = False,
    replay: bool = False,
) -> None:
    charts = "kachelmannwetter" if kachelmann_live else "html" if replay else None
    location = site_id(os.environ["KWS_LOCATION"]) if charts else None
    version = (
        json.loads((ROOT / "hacs.json").read_text())["homeassistant"]
        if minimum
        else CORE_VERSION
    )
    name = "kws-smoke-" + secrets.token_hex(5)
    instance = Instance(name)
    with TemporaryDirectory(prefix="kws-smoke-") as directory:
        config = Path(directory).resolve()
        with ZipFile(build()) as archive:
            archive.extractall(config)
        config_text = CONFIG + (CARD_CONFIG if cards else "")
        if mushroom_js:
            (config / "www").mkdir()
            copyfile(mushroom_js, config / "www" / "mushroom.js")
            config_text += MUSHROOM_CONFIG
        (config / "configuration.yaml").write_text(config_text)
        if cards:
            # Only create a temporary HA user. The other onboarding steps would
            # otherwise set up unrelated third-party services automatically.
            (config / ".storage").mkdir()
            (config / ".storage" / "onboarding").write_text(
                json.dumps(
                    {
                        "key": "onboarding",
                        "version": 4,
                        "minor_version": 1,
                        "data": {"done": ["core_config", "analytics", "integration"]},
                    }
                )
            )
        (config / DOMAIN).mkdir()
        path = config / DOMAIN / f"{SITE}.json"
        if replay:
            saved = Path(os.environ["KWS_REAL_DIR"])
            for src, suffix in (("compact.html", ".html"), ("trend.html", ".trend.html")):
                copy2(saved / src, config / DOMAIN / f"{location}{suffix}")
        elif not live and not charts:
            write_fixture(path, -2.5, aged=not real_hour)
        docker(
            "run",
            "--detach",
            "--name",
            name,
            "-p",
            "127.0.0.1::8123",
            "--user",
            f"{os.getuid()}:{os.getgid()}",
            "-v",
            f"{config}:/config",
            "--entrypoint",
            "python",
            f"ghcr.io/home-assistant/home-assistant:{version}",
            "-m",
            "homeassistant",
            "--config",
            "/config",
            "--skip-pip",
        )
        print("Temporary container", name, flush=True)
        try:
            instance.ready()
            instance.login()
            until(lambda: instance.call("config")["state"] == "RUNNING")
            assert instance.call("config")["version"] == version
            instance.entry_id = instance.configure(
                os.environ["KWS_LOCATION"] if charts else "10471" if live else SITE,
                "Kachelmannwetter"
                if charts
                else "DWD Leipzig-Holzhausen"
                if live
                else "Kachelmannwetter Musterstadt",
                live=live,
                charts=charts,
            )
            instance.device, instance.entities = asyncio.run(
                instance.registry(
                    instance.entry_id,
                    sum(1 for s in SENSORS if html_source(s)) + 3
                    if charts
                    else 100
                    if live
                    else 141,
                )
            )
            if charts:
                forecasts = instance.check_charts(charts, location)
            if cards:
                panel = dashboard(
                    instance.entities,
                    live=live,
                    mushroom=bool(mushroom_js),
                    charts=bool(charts),
                )
                (config / "weather-test.yaml").write_text(json.dumps(panel))
                instance.cards(cards, mushroom=bool(mushroom_js), options=options)
                if options:
                    assert asyncio.run(
                        instance.registry(instance.entry_id, len(instance.entities))
                    ) == (
                        instance.device,
                        instance.entities,
                    )
            if live:
                instance.check_live()
            elif not charts:
                instance.check(-2.5)
            first = instance.state("last_success")["state"]
            print("Initial successful acquisition", first, flush=True)
            instance.call(
                "services/homeassistant/update_entity",
                {"entity_id": list(instance.entities.values())},
            )
            assert instance.state("last_success")["state"] == first
            docker("stop", "--timeout", "45", name)
            file = config / ".storage" / f"{DOMAIN}.{instance.entry_id}"
            if charts:
                cache = json.loads(file.read_text())["data"]
                report = cache["report"]
                assert report["location"] == location
                assert len(report["hourly"]) >= len(forecasts["hourly"])
                assert len(report["daily"]) >= len(forecasts["daily"])
                assert cache["attempted"] == cache["success"]
                assert not any(
                    term in json.dumps(cache).lower()
                    for term in ("<script", "proxy", "cookie", "https://")
                )
            if not charts and not live and not real_hour:
                # The only simulated state is elapsed time in this stopped test
                # instance. Keep the shipping code and its 60 minute limit intact.
                cache = json.loads(file.read_text())
                stamp = (datetime.now(UTC) - timedelta(minutes=59, seconds=15)).isoformat()
                cache["data"].update(attempted=stamp, success=stamp)
                file.write_text(json.dumps(cache))
            if not live and not charts:
                write_fixture(path, 1.5)
            instance.restart_from_stopped()
            if charts:
                assert instance.state("last_success")["state"] == first
                instance.check_charts(charts, location)
            elif live:
                assert instance.state("last_success")["state"] == first
                instance.check_live()
            else:
                assert float(instance.state("temperature")["state"]) == -2.5
            if (not live and not charts) or real_hour:
                print("Restart and restored cache OK. Awaiting automatic cycle.", flush=True)

                def updated_since_restart():
                    if live or charts:
                        return instance.state("last_attempt")["state"] != first
                    return instance.state("temperature")["state"] == "1.5"

                until(
                    updated_since_restart,
                    3800 if real_hour else 105,
                    poll=60 if real_hour else 1,
                )
                updated = instance.state("last_success")["state"]
                print("Automatic acquisition", updated, flush=True)
                elapsed = (
                    datetime.fromisoformat(updated) - datetime.fromisoformat(first)
                ).total_seconds()
                print("Actual interval (s)", elapsed, flush=True)
                if real_hour:
                    assert 3600 <= elapsed <= 3660
                if charts:
                    instance.check_charts(charts, location)
                    assert instance.state("temperature")["state"] not in (
                        "unknown",
                        "unavailable",
                    )
                    if cards:
                        instance.cards(
                            cards.with_stem(cards.stem + "-updated"),
                            mushroom=bool(mushroom_js),
                            options=False,
                        )
                elif live:
                    instance.check_live()
                else:
                    instance.check(1.5)
            if outage:
                instance.check_outage(file, path)
            docker("stop", "--timeout", "45", name)
            logs = docker("logs", name)
            errors = [
                line
                for line in logs.splitlines()
                if " ERROR " in line or "Traceback" in line or "Detected blocking call" in line
            ]
            assert not errors, errors[:8]
            cycles = 1 + int(real_hour) if live else 0
            for product in ("MOSMIX_L", "POI"):
                requests_started = logs.count(f"Requesting DWD {product}")
                print(product, "GETs issued", requests_started, flush=True)
                assert requests_started == cycles
            for product in ("compact", "trend"):
                count = logs.count(f"Requesting Kachelmannwetter {product}")
                print(product, "GETs issued", count, flush=True)
                assert count == (1 + int(real_hour) if kachelmann_live else 0)
            mode = charts or ("live DWD" if live else "automatic update")
            print(f"PASS {mode} and restart, no errors or blocking calls", flush=True)
        except BaseException:
            if not charts:
                print(docker("logs", "--tail", "45", name), flush=True)
            else:
                logs = docker("logs", name)
                print(
                    "Weather requests before failure",
                    logs.count("Requesting Kachelmannwetter"),
                    flush=True,
                )
            raise
        finally:
            instance.http.close()
            docker("rm", "-f", name)


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument(
        "--real-hour",
        action="store_true",
        help="Wait 60 real minutes instead of ageing the temporary cache",
    )
    parser.add_argument(
        "--dwd-live",
        dest="live",
        action="store_true",
        help="Use live DWD data for 10471. A second cycle runs only with --real-hour.",
    )
    parser.add_argument("--cards", type=Path, help="Also test Chrome and save a screenshot")
    parser.add_argument(
        "--mushroom-js", type=Path, help="Local Mushroom module for the README card test"
    )
    parser.add_argument(
        "--options",
        action="store_true",
        help="Check settings and toggle a sensor group in the German UI",
    )
    parser.add_argument(
        "--outage", action="store_true", help="Also test invalid data, expiry and recovery"
    )
    parser.add_argument(
        "--minimum",
        action="store_true",
        help="Use the HA Container version declared in hacs.json",
    )
    parser.add_argument(
        "--kachelmann-live",
        action="store_true",
        help="Fetch the configured compact forecast and trend with the default client",
    )
    parser.add_argument(
        "--replay",
        action="store_true",
        help="Use unmodified documents in KWS_REAL_DIR instead of contacting the site",
    )
    args = parser.parse_args()
    if args.kachelmann_live or args.replay:
        if sum((args.kachelmann_live, args.replay, args.live)) > 1 or args.outage:
            parser.error("Choose one weather source and omit fixture-specific options")
        if not os.environ.get("KWS_LOCATION") or (
            args.replay and not os.environ.get("KWS_REAL_DIR")
        ):
            parser.error("Set KWS_LOCATION and, for offline replay, KWS_REAL_DIR")
    if (args.options or args.mushroom_js) and (not args.cards or args.live):
        parser.error(
            "--options and --mushroom-js require --cards and are unavailable with --dwd-live"
        )
    if args.outage and (args.live or args.real_hour):
        parser.error("--outage requires the short local test with simulated cache ages")
    run(**vars(args))
