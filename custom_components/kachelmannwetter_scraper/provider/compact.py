"""Decode the German, metric compact 1x1 chart without running its JavaScript."""

import re
from datetime import UTC, datetime, time, timedelta
from html import unescape
from typing import Any
from zoneinfo import ZoneInfo

from ..fields import CURRENT_FIELDS, HOURLY
from ..forecast import apparent_temperature, condition_for
from ..models import Report, Values, numeric
from . import ProviderError
from .access import site_id
from .charts import Charts, read_charts
from .parser import normalized, parse_document

ZONE = "Europe/Berlin"
# Metric chart labels. The actual wind series is km/h, not the separate
# 'windarr' vector used by Highcharts to draw wind barbs.
_GROUPS = {
    "data_temp": {"Temperatur": ("temperature", "°C"), "Taupunkt": ("dew_point", "°C")},
    "data_wind": {
        "Mittelwind 10min": ("wind_speed", "km/h"),
        "Windböen": ("wind_gust", "km/h"),
    },
    "data_pressure": {"Luftdruck (MSL)": ("pressure_msl", "hPa")},
    "data_sun": {"Sonnenscheindauer": ("sun_hours", "min")},
    "data_rain": {"Regen": ("rain_amount", "mm"), "Schnee": ("snow_amount", "mm")},
    "data_rainsum": {"Niederschlagssumme": ("prec_total", "mm")},
    "data_snowheight": {"Schneehöhe": ("snow_height", "cm")},
    "data_humidity": {"Luftfeuchtigkeit": ("humidity", "%")},
}
_KEYS = frozenset(
    {
        *_GROUPS,
        "model_starttime",
        "data_symbols",
        "data_direction",
        "data_rainpop",
        "data_clouds",
        "sunsum",
        "rainsum",
    }
)
_LAYERS = (
    "cloud_coverage_low",
    "cloud_coverage_medium",
    "cloud_coverage_high",
    "cloud_coverage",
)
_PROBABILITIES = {"0.1": "precip_probability", "1": "prec_prob_1mm", "10": "prec_prob_10mm"}
_CURRENT = {"precipitation": "precipitation_1h", "sun_hours": "sun_hours_1h"}
DERIVED = frozenset({"wind_cardinal", "condition", "apparent_temperature", "precipitation_1h"})
HTML_FIELDS = frozenset(
    {
        *(
            _CURRENT.get(key, key)
            for group in _GROUPS.values()
            for key, _ in group.values()
            if key in CURRENT_FIELDS or key in _CURRENT
        ),
        *_LAYERS,
        *DERIVED,
        "wind_direction",
        "weather_symbol",
        "precip_probability",
    }
)


def current_fields(row: Values) -> Values:
    return {
        _CURRENT.get(key, key): value
        for key, value in row.items()
        if key in CURRENT_FIELDS or key in _CURRENT
    }


def _hour(value: Any) -> datetime:
    if isinstance(value, bool) or not re.fullmatch(r"[0-9]{13}", str(value)):
        raise ValueError
    stamp = int(value)
    if stamp % 3_600_000:
        raise ValueError
    return datetime.fromtimestamp(stamp // 1000, UTC)


def _points(data: list[Any], field: str, unit: str) -> dict[datetime, float]:
    result: dict[datetime, float] = {}
    seen = set()
    for point in data:
        if isinstance(point, dict):
            when, value = _hour(point["x"]), point["y"]
            # Accumulations covering three/six hours are not single hours.
            if point.get("hours", 1) != 1 or point.get("z", 3600000) != 3600000:
                continue
        else:
            stamp, value = point
            when = _hour(stamp)
        if when in seen:
            raise ValueError
        seen.add(when)
        if value is not None:
            result[when] = normalized(field, value, HOURLY[field], unit)
    return result


def _columns(charts: Charts) -> dict[str, dict[datetime, float]]:
    columns: dict[str, dict[datetime, float]] = {}
    for key, mapping in _GROUPS.items():
        for label, points in charts.series(key):
            if label not in mapping:
                continue
            field, unit = mapping[label]
            if field in columns:
                raise ValueError
            columns[field] = _points(points, field, unit)
    for label, points in charts.series("data_rainpop"):
        text = unescape(re.sub(r"<[^>]*>", " ", label))
        match = re.search(r">\s*(\d+(?:[.,]\d+)?)\s*mm", text)
        if not match:
            continue
        limit = match[1].replace(",", ".").removesuffix(".0")
        if limit not in _PROBABILITIES:
            continue
        field = _PROBABILITIES[limit]
        if field in columns:
            raise ValueError
        columns[field] = _points(points, field, "%")
    for _, points in charts.series("data_clouds"):
        for stamp, layer, value in points:
            when = _hour(stamp)
            if value is None or type(layer) is not int or not 0 <= layer < len(_LAYERS):
                continue
            field = _LAYERS[layer]
            target = columns.setdefault(field, {})
            if when in target:
                raise ValueError
            target[when] = normalized(field, value, "%", "%")
    return columns


def _join(charts: Charts, run: datetime) -> dict[datetime, Values]:
    columns = _columns(charts)
    # Positional arrays are tied to the original temperature axis. Preserve
    # null slots for alignment, and refuse a shifted or duplicate axis.
    temperatures = next(
        data for label, data in charts.series("data_temp") if label == "Temperatur"
    )
    axis = [_hour(p["x"] if isinstance(p, dict) else p[0]) for p in temperatures]
    if not 2 <= len(axis) <= 400 or axis != sorted(set(axis)):
        raise ValueError
    hours: dict[datetime, Values] = {
        stamp: {field: column[stamp] for field, column in columns.items() if stamp in column}
        for stamp in axis
    }
    for key in ("data_symbols", "data_direction"):
        if key not in charts.raw:
            continue
        vector = charts.array(key)
        for stamp, raw in zip(axis, vector, strict=True):
            if raw is None or raw == "":
                continue
            row = hours[stamp]
            if key == "data_direction":
                row["wind_direction"] = normalized("wind_direction", raw, "°", "°")
            elif isinstance(raw, str) and re.fullmatch("[a-zA-Z0-9_-]{1,64}", raw):
                row["weather_symbol"] = raw
                if condition_for(row):
                    row["is_day"] = "night" not in raw.lower().split("_")
            else:
                raise ValueError
    for row in hours.values():
        row["model_run"] = run.isoformat()
        rain, snow = numeric(row, "rain_amount"), numeric(row, "snow_amount")
        if rain is not None and snow is not None:
            row["precipitation"] = round(rain + snow, 5)
        if (apparent := apparent_temperature(row)) is not None:
            row["apparent_temperature"] = apparent
    return hours


def _calendar_sums(
    charts: Charts, hours: dict[datetime, Values], run: datetime
) -> list[dict[str, Any]]:
    """Use the site's own sums for complete local days, never its partial edge days."""
    zone = ZoneInfo(ZONE)
    days: dict[str, dict[str, Any]] = {}
    for key, field, unit in (("rainsum", "precipitation", "mm"), ("sunsum", "sun_hours", "h")):
        if key not in charts.raw:
            continue
        for stamp, value in charts.array(key):
            day = _hour(stamp).astimezone(zone).date()
            start = datetime.combine(day, time.min, zone)
            end = (start + timedelta(days=1)).astimezone(UTC)
            instant = start.astimezone(UTC)
            while instant < end and field in hours.get(instant, {}):
                instant += timedelta(hours=1)
            if value is None or instant != end:
                continue
            date_key = day.isoformat()
            row = days.setdefault(date_key, {"date": date_key, "model_run": run.isoformat()})
            if field in row:
                raise ValueError
            row[field] = normalized(field, value, unit, unit)
    return list(days.values())


def parse_compact(data: bytes, location: str, now: datetime) -> Report:
    """Parse a real metric chart or its containing DOM. A cold start may be future-only."""
    key = site_id(location)
    try:
        charts = read_charts(data, key, "hccompact_", _KEYS)
        (raw,) = charts.raw["model_starttime"]
        run = _hour(raw.strip("'\""))
        if run > now + timedelta(minutes=5) or now - run >= timedelta(days=1):
            raise ProviderError("expired")
        hours = _join(charts, run)
        valid = now.astimezone(UTC).replace(minute=0, second=0, microsecond=0)
        if not any(t > valid and "temperature" in row for t, row in hours.items()):
            raise ProviderError("expired")
        if min(hours) > valid + timedelta(hours=1):
            raise ValueError
        return parse_document(
            {
                "location": key,
                "version": 1,
                "timezone": ZONE,
                "kind": "model",
                "valid_at": valid.isoformat(),
                "current": current_fields(hours.get(valid, {})),
                "run": run.isoformat(),
                "hourly": [{"time": t.isoformat(), **v} for t, v in hours.items()],
                "daily": _calendar_sums(charts, hours, run),
            },
            key,
        )
    except (
        ValueError,
        KeyError,
        IndexError,
        TypeError,
        OSError,
        StopIteration,
        OverflowError,
        RecursionError,
        SyntaxError,
        AssertionError,
    ):
        raise ProviderError("invalid_data") from None
