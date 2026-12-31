"""Adapter for DWD MOSMIX_L single-station forecasts and POI reports.

Field definitions: https://opendata.dwd.de/weather/lib/MetElementDefinition.xml
No weather observations are substituted for model values or vice versa.
"""

import csv
from dataclasses import replace
from datetime import UTC, date, datetime, time, timedelta
from io import BytesIO, StringIO
from math import cos, exp, tau
from xml.etree import ElementTree as ET
from zipfile import BadZipFile, ZipFile
from zlib import error as ZlibError
from zoneinfo import ZoneInfo

from astral import Observer
from astral.moon import phase
from astral.sun import dawn, dusk, noon, sunrise, sunset

from ..fields import CURRENT_FIELDS, HOURLY, STATION
from ..models import Report, Values
from . import ProviderError
from .parser import normalized, number, timestamp

ZONE = "Europe/Berlin"
PRESSURE_PERIOD = timedelta(hours=3)
MAX_KML = 2_097_152
_KML = "{http://www.opengis.net/kml/2.2}"
_DWD = "{https://opendata.dwd.de/weather/lib/pointforecast_dwd_extension_V1_0.xsd}"
# MOSMIX accumulations are for the previous hour. Missing fields are '-'.
_MODEL = {
    "TTT": ("temperature", "K"),
    "TX": ("temp_max_12h", "K"),
    "TN": ("temp_min_12h", "K"),
    "T5cm": ("air_temperature_5cm", "K"),
    "E_TTT": ("temperature_uncertainty", "K"),
    "Td": ("dew_point", "K"),
    "PPPP": ("pressure_msl", "Pa"),
    "FF": ("wind_speed", "m/s"),
    "DD": ("wind_direction", "°"),
    "FX1": ("wind_gust", "m/s"),
    "FX3": ("wind_gust_3h", "m/s"),
    "N": ("cloud_coverage", "%"),
    "Nl": ("cloud_coverage_low", "%"),
    "Nm": ("cloud_coverage_medium", "%"),
    "Nh": ("cloud_coverage_high", "%"),
    "RR1c": ("precipitation", "kg/m²"),
    "RR6c": ("precipitation_6h", "kg/m²"),
    "RRhc": ("prec_12h", "kg/m²"),
    "RRdc": ("precipitation_24h", "kg/m²"),
    "RRS1c": ("snow_amount", "kg/m²"),
    "wwP": ("precip_probability", "%"),
    "wwL": ("rain_probability", "%"),
    "wwT": ("thunderstorm_probability", "%"),
    "VV": ("visibility", "m"),
    "SunD1": ("sun_hours", "s"),
    "PSd00": ("sun_probability", "%"),
    "Rad1h": ("radiation", "kJ/m²"),
    "ww": ("wmo_code", None),
}
# Validate both POI header rows so changes to units cannot silently corrupt data.
_OBS = {
    "cloud_cover_total": ("cloud_coverage", "%"),
    "horizontal_visibility": ("visibility", "km"),
    "total_time_of_sunshine_during_last_hour": ("sun_hours_1h", "min"),
    "dry_bulb_temperature_at_2_meter_above_ground": ("temperature", "Grad C"),
    "dew_point_temperature_at_2_meter_above_ground": ("dew_point", "Grad C"),
    "relative_humidity": ("humidity", "%"),
    "pressure_reduced_to_mean_sea_level": ("pressure_msl", "hPa"),
    "mean_wind_speed_during last_10_min_at_10_meters_above_ground": ("wind_speed", "km/h"),
    "mean_wind_direction_during_last_10 min_at_10_meters_above_ground": (
        "wind_direction",
        "Grad",
    ),
    "maximum_wind_speed_last_hour": ("wind_gust_1h", "km/h"),
    "precipitation_amount_last_hour": ("precipitation_1h", "mm"),
    "precipitation_amount_last_3_hours": ("precipitation_3h", "mm"),
    "precipitation_amount_last_6_hours": ("precipitation_6h", "mm"),
    "precipitation_last_12_hours": ("precipitation_12h", "mm"),
    "precipitation_amount_last_24_hours": ("precipitation_24h", "mm"),
    "maximum_temperature_last_12_hours_2_meters_above_ground": ("temp_max_12h", "Grad C"),
    "minimum_temperature_last_12_hours_2_meters_above_ground": ("temp_min_12h", "Grad C"),
    "temperature_at_5_cm_above_ground": ("temp_5cm", "Grad C"),
    "minimum_temperature_last_12_hours_5_cm_above_ground": ("temp_5cm_min", "Grad C"),
    "total_snow_depth": ("snow_height", "cm"),
}
_CURRENT_NAMES = {
    "precipitation": "precipitation_1h",
    "radiation": "global_radiation",
    "sun_hours": "sun_hours_1h",
}
DERIVED_FIELDS = frozenset({"humidity", "condition", "apparent_temperature", "wind_cardinal"})
MODEL_FIELDS = frozenset(_CURRENT_NAMES.get(k, k) for k, _ in _MODEL.values())
STATION_FIELDS = frozenset(f"station_{k}" for k, _ in _OBS.values())


def _observation(data: bytes, station_id: str) -> tuple[datetime, Values]:
    rows = csv.reader(StringIO(data.decode("latin-1")), delimiter=";")
    header, units, labels = next(rows), next(rows), next(rows)
    if (
        header[0] != "surface observations"
        or units[0] != station_id
        or labels[1] != "Uhrzeit (UTC)"
        or len(set(header)) != len(header)
    ):
        raise ValueError
    # Keep one coherent observation. Sorting the input differently must not
    # silently make a previous reading look like the latest report.
    by_time: dict[datetime, list[str]] = {}
    for record in rows:
        if not record:
            continue
        stamp = datetime.strptime(f"{record[0]} {record[1]} +0000", "%d.%m.%y %H:%M %z")
        if stamp in by_time or len(record) != len(header):
            raise ValueError
        by_time[stamp] = record
    when = max(by_time)
    row = by_time[when]
    earlier = by_time.get(when - PRESSURE_PERIOD)
    result: Values = {}
    for column, (name, unit, value) in enumerate(zip(header, units, row, strict=True)):
        if name not in _OBS or value in {"", "---"}:
            continue
        key, expected = _OBS[name]
        if unit != expected:
            raise ValueError
        field = f"station_{key}"
        amount = normalized(
            field, value, STATION[field], {"Grad C": "°C", "Grad": "°"}.get(unit, unit)
        )
        result[field] = amount
        # A QFF difference needs two sea-level pressures exactly three hours
        # apart. Never replace a missing endpoint with the nearest value.
        if (
            field == "station_pressure_msl"
            and earlier is not None
            and earlier[column] not in {"", "---"}
        ):
            past = normalized(field, earlier[column], STATION[field], unit)
            result["station_pressure_change"] = round(amount - past, 5)
    if not result:
        raise ValueError
    return when, result


def with_observations(report: Report, data: bytes) -> Report:
    """Attach the station data only after both responses have passed validation."""
    try:
        when, station = _observation(data, report.location)
    except (ValueError, KeyError, IndexError, StopIteration, csv.Error, OverflowError) as err:
        raise ProviderError("invalid_data") from err
    return replace(report, station_time=when, station=station)


def wmo_condition(code: int, daylight: bool) -> str | None:
    """Significant weather codes in the MOSMIX subset of WMO 4677."""
    if code in (0, 1):
        return "sunny" if daylight else "clear-night"
    if code == 2:
        return "partlycloudy"
    if code == 3:
        return "cloudy"
    if code in (45, 48):
        return "fog"
    if code in (56, 57, 66, 67, 68, 69, 83, 84):
        return "snowy-rainy"
    if code in (65, 82):
        return "pouring"
    if 50 <= code <= 65 or code in (80, 81):
        return "rainy"
    if 70 <= code <= 79 or code in (85, 86):
        return "snowy"
    if code in (87, 88, 89, 90, 96, 99):
        return "hail"
    if 91 <= code <= 98:
        return "lightning-rainy"
    return None


def _sun(observer: Observer, day: date) -> Values:
    # Astral uses a 28-step lunation. The illuminated fraction is an
    # approximation from the phase angle, not a station measurement.
    lunation = phase(day) / 28
    events: Values = {
        "sunrise": sunrise(observer, day).isoformat(),
        "sunset": sunset(observer, day).isoformat(),
        "solar_noon": noon(observer, day).isoformat(),
        "moon_phase": round(lunation * 100, 2),
        "moon_illumination": round(50 * (1 - cos(tau * lunation)), 2),
    }
    for name, angle in (("civil", 6), ("nautical", 12), ("astronomical", 18)):
        try:
            events[f"{name}_dawn"] = dawn(observer, day, angle).isoformat()
            events[f"{name}_dusk"] = dusk(observer, day, angle).isoformat()
        except ValueError:
            # There is no astronomical twilight on some summer nights.
            continue
    return events


def _derive(row: Values, is_day: bool) -> None:
    row["is_day"] = is_day
    if "sun_hours" in row and number(row["sun_hours"]) > 1:
        raise ValueError
    if "radiation" in row:
        # A one-hour energy in Wh/m² gives the average power in W/m².
        row["global_radiation"] = row["radiation"]
    if "wmo_code" in row and (
        condition := wmo_condition(int(number(row["wmo_code"])), is_day)
    ):
        row["condition"] = condition
    if "temperature" in row and "dew_point" in row:
        # Magnus approximation over water, with supersaturation limited to 100 %.
        t, td = number(row["temperature"]), number(row["dew_point"])
        humidity = min(
            100.0, round(100 * exp(17.62 * (td / (243.12 + td) - t / (243.12 + t))), 2)
        )
        row["humidity"] = humidity
        if "wind_speed" in row:
            # Steadman apparent temperature in the shade. Wind at 10 m in m/s.
            vapor_pressure = humidity / 100 * 6.105 * exp(17.27 * t / (237.7 + t))
            row["apparent_temperature"] = round(
                t + 0.33 * vapor_pressure - 0.7 * number(row["wind_speed"]) - 4, 2
            )


def _unpack(data: bytes) -> ET.Element:
    with ZipFile(BytesIO(data)) as archive:
        (member,) = archive.infolist()
        if not member.filename.lower().endswith(".kml") or member.file_size > MAX_KML:
            raise ValueError
        raw = archive.read(member)
    if b"<!DOCTYPE" in raw or b"\x00" in raw:
        raise ValueError
    return ET.fromstring(raw)


def model_current(row: Values) -> Values:
    """Translate a MOSMIX hour to the present-conditions schema."""
    return {
        _CURRENT_NAMES.get(key, key): value
        for key, value in row.items()
        if key in CURRENT_FIELDS or key in _CURRENT_NAMES
    }


def parse_dwd(
    kmz: bytes, observations: bytes | None, station_id: str, now: datetime
) -> Report:
    """Parse both products in a worker. Reject wrong stations and broken axes."""
    try:
        root = _unpack(kmz)
        (point,) = root.findall(f".//{_KML}Placemark")
        if root.tag != f"{_KML}kml" or point.findtext(f"{_KML}name") != station_id:
            raise ValueError
        coords = point.findtext(f".//{_KML}coordinates", "").split(",")
        lat, lon = number(coords[1]), number(coords[0])
        if not (-90 <= lat <= 90 and -180 <= lon <= 180):
            raise ValueError
        observer = Observer(latitude=lat, longitude=lon)
        zone = ZoneInfo(ZONE)
        (issue,) = root.findall(f".//{_DWD}IssueTime")
        run = timestamp(issue.text or "")
        times = [timestamp(el.text or "") for el in root.findall(f".//{_DWD}TimeStep")]
        if (
            not 1 <= len(times) <= 300
            or times != sorted(set(times))
            or any(t.minute or t.second or t.microsecond for t in times)
        ):
            raise ValueError
        hours: dict[datetime, Values] = {t: {"model_run": run.isoformat()} for t in times}
        seen: set[str] = set()
        for series in point.findall(f".//{_DWD}Forecast"):
            param = series.attrib[f"{_DWD}elementName"]
            if param not in _MODEL:
                continue
            if param in seen:
                raise ValueError
            seen.add(param)
            key, unit = _MODEL[param]
            values = series.findtext(f"{_DWD}value", "").split()
            for when, value in zip(times, values, strict=True):
                if value != "-":
                    hours[when][key] = normalized(key, value, HOURLY[key], unit)
        days: dict[date, Values] = {}
        for when, row in hours.items():
            day = when.astimezone(zone).date()
            if day not in days:
                days[day] = _sun(observer, day)
            events = days[day]
            _derive(
                row,
                timestamp(str(events["sunrise"])) <= when < timestamp(str(events["sunset"])),
            )
        valid = now.astimezone(UTC).replace(minute=0, second=0, microsecond=0)
        current = model_current(hours[valid])
        if "temperature" not in current or not any(
            t > valid and "temperature" in hours[t] for t in times
        ):
            raise ValueError
        report = Report(station_id, ZONE, valid, "model", current, run, hours, days)
    except (
        ValueError,
        LookupError,
        TypeError,
        EOFError,
        OSError,
        ET.ParseError,
        BadZipFile,
        ZlibError,
        RuntimeError,
        OverflowError,
    ) as err:
        raise ProviderError("invalid_data") from err
    return with_observations(report, observations) if observations is not None else report


def keep_today(report: Report, previous: Report) -> Report:
    """Keep earlier model hours of this local day when the next run starts.

    Never patch gaps inside a new run, or fill its future from a prior run.
    Every retained record carries its original model issue time.
    """
    tz = ZoneInfo(report.timezone)
    today = report.valid_at.astimezone(tz).date()
    midnight = datetime.combine(today, time.min, tz).astimezone(UTC)
    first = min(report.hourly)
    earlier = {
        t: row
        for t, row in previous.hourly.items()
        if midnight <= t < first and t <= report.valid_at
    }
    return replace(report, hourly=earlier | report.hourly) if earlier else report
