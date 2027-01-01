"""Generate the README entity tables and the source columns of the reference matrix."""

import json
from pathlib import Path

from custom_components.kachelmannwetter_scraper.catalog import SENSORS, dwd_source, html_source
from custom_components.kachelmannwetter_scraper.const import DOMAIN
from custom_components.kachelmannwetter_scraper.fields import TIMESTAMP

ROOT = Path(__file__).resolve().parents[1]
LANG = ROOT / "custom_components" / DOMAIN / "translations/de.json"
GROUP_NAMES = {
    "current": "Aktuelles Wetter",
    "extended": "Weitere Wetterwerte",
    "forecast": "Vorhersage und Summen",
    "astronomy": "Sonne und Mond",
    "station": "Stationsmessungen",
    "diagnostic": "Diagnose",
}
SOURCES = {
    "model": "MOSMIX",
    "compact": "Kompakt",
    "trend": "Trend",
    "daily": "Trend / Kompakt",
    "station": "POI",
    "calculated": "Berechnet",
    "diagnostic": "Diagnose",
    None: "\N{EN DASH}",
}
SPECIAL_UNITS = {
    "connection_status": "Status",
    "data_source": "Quelle",
    "risks_today": "Anzahl",
    "consecutive_errors": "Anzahl",
    "wmo_code": "Code",
    "uv_index": "Index",
}
START = "<!-- catalog:start -->"
END = "<!-- catalog:end -->"


def tables() -> str:
    translations = json.loads(LANG.read_text())["entity"]["sensor"]
    lines = [START, ""]
    for group, display in GROUP_NAMES.items():
        specs = [s for s in SENSORS if s.group == group]
        count = sum(dwd_source(s) is not None for s in specs)
        html_count = sum(html_source(s) is not None for s in specs)
        lines.extend(
            [
                f"### {display}",
                "",
                f"{len(specs)} Sensoren mit JSON, {html_count} mit Kachelmannwetter, {count} mit DWD.",
                "",
                "| Anzeigename | Schlüssel | Einheit oder Typ | Kachelmannwetter | DWD |",
                "|---|---|---|---|---|",
            ]
        )
        for spec in specs:
            name = translations[spec.key]["name"]
            unit = "Zeitstempel" if spec.unit == TIMESTAMP else spec.unit
            unit = unit or SPECIAL_UNITS.get(spec.key, "Text")
            lines.append(
                f"| {name} | `{spec.key}` | {unit} | {SOURCES[html_source(spec)]} | {SOURCES[dwd_source(spec)]} |"
            )
        lines.append("")
    lines.append(END)
    return "\n".join(lines)


def update_reference(text: str) -> str:
    sources = {spec.key: SOURCES[dwd_source(spec)] for spec in SENSORS}
    sources.update(weather="MOSMIX", is_day="Berechnet", Entfällt=SOURCES[None])
    html = {spec.key: SOURCES[html_source(spec)] for spec in SENSORS}
    html.update(weather="Kompakt / Trend", is_day="Berechnet", Entfällt=SOURCES[None])
    output = []
    for line in text.splitlines():
        if line.startswith("| ID-Endung |"):
            line = (
                line.split("Umsetzung im Scraper")[0]
                + "Umsetzung im Scraper | Kachelmannwetter | DWD |"
            )
        elif line.startswith("|---|---|---|---|---|---|"):
            line = "|---|---|---|---|---|---|---|---|"
        elif line.startswith("| `") and line.count("|") in (7, 8, 9):
            cells = line.split("|")
            target = cells[6].strip(" `")
            line = "|".join(cells[:7]) + f"| {html[target]} | {sources[target]} |"
        output.append(line)
    return "\n".join(output) + "\n"


if __name__ == "__main__":
    readme = ROOT / "README.md"
    reference = ROOT / "docs/referenz.md"
    before, remainder = readme.read_text().split(START)
    _, after = remainder.split(END)
    readme.write_text(before + tables() + after)
    reference.write_text(update_reference(reference.read_text()))
