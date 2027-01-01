"""Strict, versioned interchange format. Only normalized values enter the cache."""

from datetime import UTC, date, datetime, time, timedelta
from math import isfinite
from typing import Any
from zoneinfo import ZoneInfo

from ..fields import (
    CONDITIONS,
    CURRENT_FIELDS,
    DAILY,
    DAILY_LABELS,
    DEGREES,
    DURATION,
    HOURLY,
    PERCENT,
    PRECIP,
    PRESSURE,
    STATION,
    TEMPERATURE,
    TIMESTAMP,
    WIND,
)
from ..models import Report, Values
from . import ProviderError

# (input, canonical) -> (factor, offset)
_CONVERSIONS = {
    ("K", TEMPERATURE): (1, -273.15),
    ("°F", TEMPERATURE): (5 / 9, -32 * 5 / 9),
    ("km/h", WIND): (1 / 3.6, 0),
    ("kn", WIND): (1.852 / 3.6, 0),
    ("mph", WIND): (0.44704, 0),
    ("Pa", PRESSURE): (0.01, 0),
    ("kPa", PRESSURE): (10, 0),
    ("in", PRECIP): (25.4, 0),
    ("kg/m²", PRECIP): (1, 0),
    ("m", "km"): (0.001, 0),
    ("m", "cm"): (100, 0),
    ("min", DURATION): (1 / 60, 0),
    ("s", DURATION): (1 / 3600, 0),
    ("kJ/m²", "Wh/m²"): (1 / 3.6, 0),
    ("okta", PERCENT): (12.5, 0),
}


def timestamp(raw: str) -> datetime:
    """Require an explicit offset, including on both sides of the autumn fold."""
    instant = datetime.fromisoformat(raw)
    if instant.tzinfo is None:
        raise ValueError
    return instant.astimezone(UTC)


def number(value: Any) -> float:
    """Parse comma or dot decimals. A boolean is not a measurement."""
    if isinstance(value, bool):
        raise ValueError
    result = float(value.replace(",", ".") if isinstance(value, str) else value)
    if not isfinite(result):
        raise ValueError
    return result


def normalized(key: str, raw: Any, unit: str | None, source: str | None) -> float:
    """Normalize once. Reject unsupported conversions and out-of-range values."""
    value = number(raw)
    if source == "okta" and "cloud_coverage" not in key:
        raise ValueError
    if source != unit:
        if source is None or unit is None:
            raise ValueError
        factor, offset = _CONVERSIONS[source, unit]
        value = value * factor + offset
    if not isfinite(value):
        raise ValueError
    if unit == PERCENT and not 0 <= value <= 100:
        raise ValueError
    if unit == DEGREES and not 0 <= value <= 360:
        raise ValueError
    if unit == TEMPERATURE and not -150 <= value <= 100:
        raise ValueError
    if unit == PRESSURE and key != "station_pressure_change" and not 100 <= value <= 1200:
        raise ValueError
    if (
        unit in {WIND, PRECIP, DURATION, "K", "cm", "km", "W/m²", "Wh/m²", "kJ/m²", "J/cm²"}
        and value < 0
    ):
        raise ValueError
    if key == "uv_index" and value < 0:
        raise ValueError
    if key.endswith("sun_hours_1h") and value > 1:
        raise ValueError
    if key == "wmo_code" and (not value.is_integer() or not 0 <= value <= 99):
        raise ValueError
    return round(value, 5)


def _values(
    row: dict[str, Any], fields: dict[str, str | None], units: dict[str, str]
) -> Values:
    result: Values = {}
    for key, raw in row.items():
        if (fields is DAILY and key == "date") or (fields is HOURLY and key == "time"):
            continue
        unit = fields[key]
        if raw is None:
            continue
        if key in {"is_day", "thunderstorm", "is_weekend"}:
            if not isinstance(raw, bool):
                raise ValueError
            result[key] = raw
        elif key == "condition":
            if raw not in CONDITIONS:
                raise ValueError
            result[key] = raw
        elif key == "weather_symbol" or key in DAILY_LABELS:
            if not isinstance(raw, str) or not raw.strip() or len(raw) > 64:
                raise ValueError
            result[key] = raw
        elif key == "risks":
            if not isinstance(raw, list) or not all(
                isinstance(s, str) and len(s) <= 100 for s in raw
            ):
                raise ValueError
            result[key] = raw
        elif unit == TIMESTAMP:
            result[key] = timestamp(raw).isoformat()
        else:
            result[key] = normalized(key, raw, unit, units.get(key, unit))
    return result


def parse_document(doc: dict[str, Any], location: str) -> Report:
    """Validate a whole snapshot, including its identity and sequence of instants."""
    try:
        if (
            doc["version"] != 1
            or isinstance(doc["version"], bool)
            or doc["location"] != location
        ):
            raise ValueError
        zone = ZoneInfo(doc["timezone"])
        if doc["kind"] not in {"analysis", "model", "station"}:
            raise ValueError
        units = doc.get("units", {})
        if (
            not isinstance(units, dict)
            or not isinstance(doc.get("hourly", []), list)
            or not isinstance(doc.get("daily", []), list)
        ):
            raise ValueError
        current = _values(doc["current"], CURRENT_FIELDS, units)
        station = _values(doc.get("station", {}), STATION, units)
        station_time = timestamp(doc["station_time"]) if station else None
        run = timestamp(doc["run"]) if doc.get("run") is not None else None
        hourly: dict[datetime, Values] = {}
        for hour in doc.get("hourly", []):
            instant = timestamp(hour["time"])
            if instant in hourly or instant.minute or instant.second or instant.microsecond:
                raise ValueError
            values = _values(hour, HOURLY, units)
            if "sun_hours" in values and number(values["sun_hours"]) > 1:
                raise ValueError
            hourly[instant] = values
        if not current and not (
            doc["kind"] == "model"
            and run
            and any("temperature" in row for row in hourly.values())
        ):
            raise ValueError
        daily: dict[date, Values] = {}
        for day in doc.get("daily", []):
            day_key = date.fromisoformat(day["date"])
            values = _values(day, DAILY, units)
            if day_key in daily:
                raise ValueError
            start = datetime.combine(day_key, time.min, zone)
            duration = (start + timedelta(days=1)).astimezone(UTC) - start.astimezone(UTC)
            for key in ("sun_hours", "sun_hours_low", "sun_hours_high", "sun_max_pos"):
                if key in values and number(values[key]) > duration.total_seconds() / 3600:
                    raise ValueError
            for low, high in (
                ("temp_min", "temp_max"),
                ("temp_min_low", "temp_min_high"),
                ("temp_max_low", "temp_max_high"),
                ("prec_low", "prec_high"),
                ("wind_gust_low", "wind_gust_high"),
                ("sun_hours_low", "sun_hours_high"),
            ):
                if (
                    low in values
                    and high in values
                    and number(values[low]) > number(values[high])
                ):
                    raise ValueError
            daily[day_key] = values
        if len(hourly) > 400 or len(daily) > 32:
            raise ValueError
        return Report(
            location,
            doc["timezone"],
            timestamp(doc["valid_at"]),
            doc["kind"],
            current,
            run,
            dict(sorted(hourly.items())),
            dict(sorted(daily.items())),
            station_time,
            station,
        )
    except (AttributeError, KeyError, OSError, TypeError, ValueError, OverflowError) as err:
        raise ProviderError("invalid_data") from err


def as_document(report: Report) -> dict[str, Any]:
    """The cache uses the same validation on restore as a new local file."""
    return {
        "version": 1,
        "location": report.location,
        "timezone": report.timezone,
        "valid_at": report.valid_at.isoformat(),
        "kind": report.kind,
        "current": report.current,
        "run": report.run.isoformat() if report.run else None,
        "station_time": report.station_time.isoformat() if report.station_time else None,
        "station": report.station,
        "hourly": [{"time": t.isoformat(), **row} for t, row in report.hourly.items()],
        "daily": [{"date": d.isoformat(), **row} for d, row in report.daily.items()],
    }
