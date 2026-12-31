"""Reproduce the opt-in DWD station menu from three local source files."""

import argparse
import csv
import json
import re
from html.parser import HTMLParser
from io import StringIO
from pathlib import Path


class Directory(HTMLParser):
    """Read only relative DWD product links, irrespective of label or layout."""

    def __init__(self, suffix: str) -> None:
        super().__init__()
        self.link = re.compile(r"(10[0-9]{3})" + re.escape(suffix))
        self.ids: set[str] = set()

    def handle_starttag(self, tag: str, attrs: list[tuple[str, str | None]]) -> None:
        if tag == "a" and (match := self.link.fullmatch(dict(attrs).get("href") or "")):
            self.ids.add(match[1])


def compile_catalog(synop: str, mosmix: str, poi: str) -> str:
    """Keep stations listed for both products. Refuse ambiguous identities."""
    forecast = Directory("/")
    forecast.feed(mosmix)
    observations = Directory("-BEOB.csv")
    observations.feed(poi)
    supported = forecast.ids & observations.ids
    catalog = {}
    for row in csv.DictReader(StringIO(synop), delimiter=";"):
        if (key := row["Kennung"]) not in supported:
            continue
        name = row["Stationsname"].strip()
        lat, lon = float(row["Geog_Breite"]), float(row["Geog_Laenge"])
        if not name or not (-90 <= lat <= 90 and -180 <= lon <= 180):
            raise ValueError(f"Bad station record for {key}")
        station = (name, round(lat, 5), round(lon, 5))
        if catalog.setdefault(key, station) != station:
            raise ValueError(f"Conflicting station identities for {key}")
    if not catalog:
        raise ValueError("No matching stations. Check the three product listings.")
    return (
        "{\n"
        + ",\n".join(
            f'  "{key}": {json.dumps(value, ensure_ascii=False)}'
            for key, value in sorted(catalog.items())
        )
        + "\n}\n"
    )


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("synop", type=Path, help="stationlist_synoptic_germany.csv")
    parser.add_argument("mosmix", type=Path, help="MOSMIX_L single_stations index HTML")
    parser.add_argument("poi", type=Path, help="POI weather_reports index HTML")
    args = parser.parse_args()
    print(
        compile_catalog(
            args.synop.read_text(encoding="utf-8-sig"),
            args.mosmix.read_text(encoding="utf-8"),
            args.poi.read_text(encoding="utf-8"),
        ),
        end="",
    )
