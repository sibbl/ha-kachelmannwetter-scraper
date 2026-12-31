"""Public DWD Open Data, Leipzig-Holzhausen, archived 2026-12-31."""

from datetime import UTC, date, datetime
from pathlib import Path

import pytest

from custom_components.kachelmannwetter_scraper.provider import ProviderError
from custom_components.kachelmannwetter_scraper.provider.dwd import parse_dwd
from custom_components.kachelmannwetter_scraper.provider.parser import (
    as_document,
    parse_document,
)

FIXTURES = Path(__file__).parent / "fixtures"
NOW = datetime(2026, 12, 31, 15, 37, tzinfo=UTC)
KMZ = (FIXTURES / "10471.kmz").read_bytes()
CSV = (FIXTURES / "10471.csv").read_bytes()


def test_observations_and_model_are_independent():
    report = parse_dwd(KMZ, CSV, "10471", NOW)
    assert report.run == datetime(2026, 12, 31, 9, tzinfo=UTC)
    assert report.valid_at == datetime(2026, 12, 31, 15, tzinfo=UTC)
    assert report.kind == "model"
    assert report.current["temperature"] == 7.0
    assert report.current["precipitation_1h"] == 0.1
    assert report.current["condition"] == "rainy"
    assert report.station_time == report.valid_at
    assert report.station["station_temperature"] == 8.2
    assert report.station["station_precipitation_1h"] == 0
    assert report.station["station_wind_speed"] == pytest.approx(2.77778)
    assert "station_precipitation_6h" not in report.station
    assert len(report.hourly) == 247
    assert report.hourly[datetime(2026, 12, 31, 16, tzinfo=UTC)]["temperature"] == 6.5
    assert report.daily[date(2026, 12, 31)]["sunrise"].startswith("2026-12-31T07:15")
    assert parse_document(as_document(report), "10471") == report


@pytest.mark.parametrize(
    ("kmz", "csv", "station"),
    [
        (b"<html>not KML</html>", CSV, "10471"),
        (KMZ, b"<html>404</html>", "10471"),
        (KMZ, CSV, "10469"),
        (KMZ, CSV.replace(b"10471", b"10469"), "10471"),
    ],
)
def test_reject_incomplete_or_wrong_location(kmz, csv, station):
    with pytest.raises(ProviderError):
        parse_dwd(kmz, csv, station, NOW)


@pytest.mark.parametrize(
    ("code", "daylight", "expected"),
    [
        (0, False, "clear-night"),
        (1, True, "sunny"),
        (2, True, "partlycloudy"),
        (3, True, "cloudy"),
        (45, True, "fog"),
        (68, True, "snowy-rainy"),
        (65, True, "pouring"),
        (61, True, "rainy"),
        (71, True, "snowy"),
        (89, True, "hail"),
        (95, True, "lightning-rainy"),
        (9, True, None),
    ],
)
def test_model_weather_conditions(code, daylight, expected):
    from custom_components.kachelmannwetter_scraper.provider.dwd import wmo_condition

    assert wmo_condition(code, daylight) == expected


def rezip(raw, name="station.kml"):
    from io import BytesIO
    from zipfile import ZipFile

    file = BytesIO()
    with ZipFile(file, "w") as archive:
        archive.writestr(name, raw)
    return file.getvalue()


def model_xml():
    from io import BytesIO
    from zipfile import ZipFile

    with ZipFile(BytesIO(KMZ)) as archive:
        return archive.read(archive.namelist()[0])


@pytest.mark.parametrize(
    ("raw", "name"),
    [
        (b"<xml>", "wrong-file.txt"),
        (b"<!DOCTYPE x><x/>", "data.kml"),
        (b"<html>not KML</html>", "data.kml"),
        (model_xml().replace(b"2026-12-31T10:00", b"2026-12-31T11:00"), "badtime.kml"),
        (model_xml().replace(b'elementName="TTT"', b'elementName="Td"'), "duplicate.kml"),
        (model_xml().replace(b'elementName="TTT"', b'elementName="missing"'), "missing.kml"),
        (model_xml().replace(b"281.45", b"281.45 283.15", 1), "axis.kml"),
    ],
)
def test_changed_or_unsafe_archive_is_not_accepted(raw, name):
    with pytest.raises(ProviderError):
        parse_dwd(rezip(raw, name), None, "10471", NOW)


def test_changed_station_units_rejected():
    with pytest.raises(ProviderError):
        parse_dwd(KMZ, CSV.replace(b"Grad C", b"Grad F"), "10471", NOW)


def test_warm_season_no_astronomical_dawn_and_missing_parameters():
    # Deliberately generated format test, not a meteorological sample.
    stamp = datetime(2026, 6, 21, 10, tzinfo=UTC)
    xml = model_xml().replace(b"2026-12-31", b"2026-06-21").replace(b"2027-01-", b"2026-07-")
    for key in ["Td", "SunD1", "Rad1h", "RR1c"]:
        xml = xml.replace(
            f'elementName="{key}"'.encode(), f'elementName="other_{key}"'.encode()
        )
    data = parse_dwd(rezip(xml), None, "10471", stamp)
    assert "astronomical_dawn" not in data.daily[stamp.date()]
    assert "humidity" not in data.current
    assert "precipitation_1h" not in data.current


def test_extra_values_without_extra_requests():
    report = parse_dwd(KMZ, CSV, "10471", NOW)
    assert report.station["station_cloud_coverage"] == 100
    assert report.station["station_visibility"] == 75
    assert report.station["station_precipitation_3h"] == 0
    assert "station_sun_hours_1h" not in report.station
    assert "soil_temperature" not in report.current
    assert "air_temperature_5cm" in report.current
    assert report.current["apparent_temperature"] == pytest.approx(3, abs=1.5)
    assert 0 < report.daily[NOW.date()]["moon_phase"] < 100
    assert 0 < report.daily[NOW.date()]["moon_illumination"] < 100
    assert "thunderstorm_probability" not in report.current
    assert report.hourly[report.valid_at]["model_run"] == report.run.isoformat()


def test_model_change_reuses_only_past_hours_for_complete_days():
    from datetime import timedelta

    from custom_components.kachelmannwetter_scraper.forecast import build_view
    from custom_components.kachelmannwetter_scraper.provider.dwd import keep_today

    old = parse_dwd(KMZ, None, "10471", NOW)
    later = NOW + timedelta(hours=12)
    # Simulate the following run using a clipped axis of the same official sample.
    from dataclasses import replace

    run = later.replace(minute=0) - timedelta(hours=1)
    rows = {
        t: row | {"model_run": run.isoformat()} for t, row in old.hourly.items() if t > run
    }
    del rows[run + timedelta(hours=30)]
    new = replace(old, valid_at=later.replace(minute=0), run=run, hourly=rows)
    assert "temp_max" not in build_view(new, later).day(0)
    combined = keep_today(new, old)
    assert min(combined.hourly) == datetime(2026, 12, 31, 23, tzinfo=UTC)
    assert run + timedelta(hours=30) not in combined.hourly
    assert parse_document(as_document(combined), "10471") == combined
    today = build_view(combined, later).day(0)
    assert today["temp_max"] == build_view(old, later).day(0)["temp_max"]
    assert today["model_runs"] == [old.run.isoformat(), run.isoformat()]
    assert "model_runs" not in build_view(combined, later).day(1)


def test_empty_measurement_record_is_an_error():
    import csv
    from io import StringIO

    lines = CSV.splitlines(keepends=True)
    row = next(csv.reader(StringIO(lines[3].decode("latin-1")), delimiter=";"))
    empty = ";".join(row[:2] + ["---"] * (len(row) - 2))
    with pytest.raises(ProviderError):
        parse_dwd(KMZ, b"".join(lines[:3]) + empty.encode(), "10471", NOW)


def test_reject_ambiguous_time_reference_or_duplicate_station_columns():
    for invalid in (
        CSV.replace(b"Uhrzeit (UTC)", b"Uhrzeit (local)"),
        CSV.replace(b"horizontal_visibility", b"cloud_cover_total"),
    ):
        with pytest.raises(ProviderError):
            parse_dwd(KMZ, invalid, "10471", NOW)


def test_station_missing_optional_columns_and_unsupported_units():
    with pytest.raises(ProviderError):
        parse_dwd(KMZ, CSV.replace(b"hPa", b"Pa"), "10471", NOW)
    doc = model_xml().replace(b'elementName="FF"', b'elementName="missing"')
    report = parse_dwd(rezip(doc), None, "10471", NOW)
    assert "apparent_temperature" not in report.current
    assert "humidity" in report.current


def test_reject_invalid_mosmix_format_or_duration():
    import re

    sunshine = re.sub(
        rb'(elementName="SunD1">.*?<dwd:value>\s*)\S+',
        rb"\g<1>3601",
        model_xml(),
        count=1,
        flags=re.DOTALL,
    )
    for invalid in [
        model_xml().replace(b"http://www.opengis.net/kml/2.2", b"wrong-schema"),
        model_xml().replace(b"12.42,51.32,141.0", b"120.42,151.32,141.0"),
        sunshine,
    ]:
        with pytest.raises(ProviderError):
            parse_dwd(rezip(invalid), None, "10471", NOW)


def test_original_parameters_and_day_assignment_from_raw_products():
    """Calculate an independent checksum of UTC hours across New Year's midnight."""
    from csv import reader
    from decimal import Decimal
    from xml.etree import ElementTree

    from custom_components.kachelmannwetter_scraper.forecast import build_view, has_forecast

    when = datetime(2026, 12, 31, 16, 4, tzinfo=UTC)
    report = parse_dwd(KMZ, CSV, "10471", when)
    view = build_view(report, when)
    raw = ElementTree.fromstring(model_xml())
    axis = [datetime.fromisoformat(el.text) for el in raw.findall(".//{*}TimeStep")]
    raw_series = {
        next(iter(f.attrib.values())): f.findtext("{*}value").split()
        for f in raw.findall(".//{*}Forecast")
    }
    assert len(axis) == len(set(axis)) == 247
    for i, dt in enumerate(axis):
        assert report.hourly[dt]["temperature"] == float(
            Decimal(raw_series["TTT"][i]) - Decimal("273.15")
        )
        assert report.hourly[dt]["precipitation"] == float(raw_series["RR1c"][i])
    assert len(view.hourly) == view.horizon == 240
    assert sum(has_forecast(row, daily=True) for row in view.daily.values()) == 9
    # In Leipzig CET, the 24 hours ENDING at 00:00-23:00 UTC on Jan 1
    # are the 24 precipitation intervals of the whole local calendar day.
    jan1 = [i for i, dt in enumerate(axis) if dt.date() == date(2027, 1, 1)]
    amount = sum(Decimal(raw_series["RR1c"][i]) for i in jan1)
    assert view.day(1)["precipitation"] == float(amount) == 2.9
    assert view.day(1)["temp_min"] == 3.4
    assert view.day(1)["temp_max"] == 6.3
    assert view.aggregates["prec_sum_24h"] == 0
    assert "precipitation" not in view.day(0)
    header, _, _, latest, *_ = reader(CSV.decode("latin-1").splitlines(), delimiter=";")
    assert latest[:2] == ["31.12.26", "15:00"]
    assert latest[header.index("dry_bulb_temperature_at_2_meter_above_ground")] == "8,2"
    assert latest[header.index("precipitation_amount_last_hour")] == "0"


def test_station_uses_newest_complete_row_even_if_order_changes():
    lines = CSV.splitlines(keepends=True)
    shuffled = b"".join(lines[:3] + lines[4:] + [lines[3]])
    assert parse_dwd(KMZ, shuffled, "10471", NOW) == parse_dwd(KMZ, CSV, "10471", NOW)
    with pytest.raises(ProviderError, match="invalid_data"):
        parse_dwd(KMZ, CSV + b"\n" + lines[3], "10471", NOW)


def test_unknown_kml_encoding_is_a_provider_error():
    xml = b'<?xml version="1.0" encoding="Unknown-weather-encoding"?><kml/>'
    with pytest.raises(ProviderError, match="invalid_data"):
        parse_dwd(rezip(xml), None, "10471", NOW)


def test_all_imported_model_series_and_missing_markers_against_raw_kml():
    """Independently verify units, hour axes and source field selection for all 28 series."""
    from decimal import Decimal
    from xml.etree import ElementTree

    report = parse_dwd(KMZ, None, "10471", NOW)
    doc = ElementTree.fromstring(model_xml())
    fields = {
        next(iter(f.attrib.values())): f.findtext("{*}value").split()
        for f in doc.findall(".//{*}Forecast")
    }
    axis = [datetime.fromisoformat(node.text) for node in doc.findall(".//{*}TimeStep")]
    # Pairs of DWD short name and expected field, grouped by the conversion
    # specified in MetElementDefinition.xml. Do not use the parser's lookup table.
    checks = [
        ("TTT", "temperature"),
        ("Td", "dew_point"),
        ("TX", "temp_max_12h"),
        ("TN", "temp_min_12h"),
        ("T5cm", "air_temperature_5cm"),
        ("E_TTT", "temperature_uncertainty"),
        ("PPPP", "pressure_msl"),
        ("VV", "visibility"),
        ("SunD1", "sun_hours"),
        ("Rad1h", "radiation"),
        ("DD", "wind_direction"),
        ("FF", "wind_speed"),
        ("FX1", "wind_gust"),
        ("FX3", "wind_gust_3h"),
        ("N", "cloud_coverage"),
        ("Nl", "cloud_coverage_low"),
        ("Nm", "cloud_coverage_medium"),
        ("Nh", "cloud_coverage_high"),
        ("RR1c", "precipitation"),
        ("RR6c", "precipitation_6h"),
        ("RRhc", "prec_12h"),
        ("RRdc", "precipitation_24h"),
        ("RRS1c", "snow_amount"),
        ("ww", "wmo_code"),
        ("wwP", "precip_probability"),
        ("wwL", "rain_probability"),
        ("wwT", "thunderstorm_probability"),
        ("PSd00", "sun_probability"),
    ]
    for field, key in checks:
        for instant, raw in zip(axis, fields[field], strict=True):
            values = report.hourly[instant]
            if raw == "-":
                assert key not in values, (instant, field)
                continue
            value = Decimal(raw)
            if field in {"TTT", "Td", "TX", "TN", "T5cm"}:
                value -= Decimal("273.15")
            if field in {"PPPP", "VV", "SunD1", "Rad1h"}:
                value /= {"PPPP": 100, "VV": 1000, "SunD1": 3600, "Rad1h": Decimal("3.6")}[
                    field
                ]
            assert values[key] == pytest.approx(float(value), abs=0.0000051), (instant, field)
            if key == "radiation":
                assert values["global_radiation"] == values[key]


def test_all_poi_columns_against_each_of_the_25_archived_observations():
    """Compare using the archived column positions, independent of production names."""
    from custom_components.kachelmannwetter_scraper.provider.dwd import with_observations

    report = parse_dwd(KMZ, None, "10471", NOW)
    header = CSV.splitlines()[:3]
    rows = CSV.splitlines()[3:]
    assert len(rows) == 25
    fields = {
        2: "cloud_coverage",
        5: "dew_point",
        9: "temperature",
        14: "visibility",
        17: "temp_max_12h",
        21: "wind_gust_1h",
        22: "wind_direction",
        23: "wind_speed",
        26: "temp_min_12h",
        27: "temp_5cm_min",
        30: "precipitation_24h",
        31: "precipitation_3h",
        32: "precipitation_6h",
        33: "precipitation_1h",
        34: "precipitation_12h",
        36: "pressure_msl",
        37: "humidity",
        39: "temp_5cm",
        40: "snow_height",
        41: "sun_hours_1h",
    }
    for raw in rows:
        result = with_observations(report, b"\n".join([*header, raw]))
        columns = raw.decode("latin-1").split(";")
        day, stamp = columns[:2]
        assert result.station_time.strftime("%d.%m.%y %H:%M %z") == f"{day} {stamp} +0000"
        expected = {}
        for index, key in fields.items():
            if columns[index] != "---":
                value = float(columns[index].replace(",", "."))
                divisor = {21: 3.6, 23: 3.6, 41: 60}.get(index, 1)
                expected[f"station_{key}"] = round(value / divisor, 5)
        assert result.station == expected


def test_three_hour_pressure_change_uses_exact_utc_pairs_including_midnight():
    from datetime import timedelta
    from decimal import Decimal

    from custom_components.kachelmannwetter_scraper.provider.dwd import with_observations

    report = parse_dwd(KMZ, None, "10471", NOW)
    header = CSV.splitlines()[:3]
    rows = CSV.splitlines()[3:]

    def pressure(row):
        return Decimal(row.split(b";")[36].decode().replace(",", "."))

    # The archived CSV is in reverse chronological order. Reload each subset
    # in the opposite order and compare all 22 possible three-hour pairs.
    for index in range(len(rows) - 3):
        data = b"\n".join([*header, *reversed(rows[index:])])
        measured = with_observations(report, data)
        older = datetime.strptime(
            rows[index + 3][:14].decode() + " +0000", "%d.%m.%y;%H:%M %z"
        )
        assert measured.station_time - older == timedelta(hours=3)
        difference = pressure(rows[index]) - pressure(rows[index + 3])
        assert measured.station["station_pressure_change"] == float(difference)


@pytest.mark.parametrize(
    ("past_pressure", "expected"), [(b"995,9", 0), (b"995,1", 0.8), (b"---", None)]
)
def test_pressure_tendency_requires_both_observations(past_pressure, expected):
    lines = CSV.splitlines()
    lines[6] = lines[6].replace(b"996,2", past_pressure)
    report = parse_dwd(KMZ, b"\n".join(lines), "10471", NOW)
    assert report.station.get("station_pressure_change") == expected
    # Other measurements are not substitutes, even if they are nearly 3 h old.
    del lines[6]
    missing = parse_dwd(KMZ, b"\n".join(lines), "10471", NOW)
    assert "station_pressure_change" not in missing.station
    lines = CSV.splitlines()
    lines[3] = lines[3].replace(b"995,9", b"---")
    missing = parse_dwd(KMZ, b"\n".join(lines), "10471", NOW)
    assert "station_pressure_change" not in missing.station


def test_invalid_earlier_pressure_cannot_be_used_as_a_valid_difference():
    for replacement in [b"invalid", b"3,1", b"996,2;wrong_column_count"]:
        with pytest.raises(ProviderError, match="invalid_data"):
            parse_dwd(KMZ, CSV.replace(b"996,2", replacement), "10471", NOW)
