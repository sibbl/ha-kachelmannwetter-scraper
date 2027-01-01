"""Sensor catalog. Keys are stable across renames and localization changes."""

from dataclasses import dataclass

from .fields import (
    CURRENT,
    DAY_FIELDS,
    EVENTS,
    EXTENDED,
    PRECIP,
    STATION,
    TEMPERATURE,
    TIMESTAMP,
    WIND,
)
from .forecast import PERIODS, SUFFIXES
from .provider.compact import DERIVED, HTML_FIELDS
from .provider.dwd import DERIVED_FIELDS, MODEL_FIELDS, STATION_FIELDS


@dataclass(frozen=True, slots=True)
class SensorSpec:
    key: str
    group: str
    unit: str | None = None
    field: str | None = None
    offset: int | None = None


AGGREGATES = {
    **{f"prec_sum_{hours}h": PRECIP for hours in PERIODS},
    "radiation_sum_24h": "Wh/m²",
    "temp_min_24h": TEMPERATURE,
    "temp_max_24h": TEMPERATURE,
    "gust_max_24h": WIND,
    "trend_precip_sum_14d": PRECIP,
    "trend_heat_days": "d",
}
DIAGNOSTICS = {
    "last_success": TIMESTAMP,
    "last_attempt": TIMESTAMP,
    "data_age": "min",
    "model_run": TIMESTAMP,
    "connection_status": None,
    "consecutive_errors": None,
    "data_source": None,
    "forecast_hours": "h",
}
SENSORS = (
    *(SensorSpec(key, "current", unit) for key, unit in CURRENT.items()),
    SensorSpec("wind_cardinal", "current"),
    *(SensorSpec(key, "extended", unit) for key, unit in EXTENDED.items()),
    *(SensorSpec(key, "station", unit) for key, unit in STATION.items()),
    *(SensorSpec(key, "forecast", unit) for key, unit in AGGREGATES.items()),
    *(
        SensorSpec(f"{key}_{suffix}", "forecast", unit, key, offset)
        for offset, suffix in enumerate(SUFFIXES)
        for key, unit in (DAY_FIELDS | {"condition": None}).items()
    ),
    SensorSpec("risks_today", "forecast"),
    *(SensorSpec(f"next_{event}", "astronomy", TIMESTAMP, event) for event in EVENTS),
    SensorSpec("moon_phase", "astronomy", "%"),
    SensorSpec("moon_illumination", "astronomy", "%"),
    SensorSpec("day_length", "astronomy", "h"),
    *(SensorSpec(key, "diagnostic", unit) for key, unit in DIAGNOSTICS.items()),
)


def dwd_source(spec: SensorSpec) -> str | None:
    """Supported source per field, independent of temporary gaps in a product."""
    match spec.group:
        case "diagnostic":
            return "diagnostic"
        case "station":
            if spec.key == "station_pressure_change":
                return "calculated"
            return "station" if spec.key in STATION_FIELDS else None
        case "current" | "extended":
            if spec.key in DERIVED_FIELDS:
                return "calculated"
            return "model" if spec.key in MODEL_FIELDS else None
        case "astronomy":
            if spec.field in {"moonrise", "moonset", "full_moon", "new_moon"}:
                return None
            return "calculated"
        case "forecast":
            if spec.key.startswith("trend_") or spec.key == "risks_today":
                return None
            return None if spec.field == "precip_probability" else "calculated"
    return None


def html_source(spec: SensorSpec) -> str | None:
    """HTML capabilities, independent of the layout or contents of a live page."""
    if spec.group == "diagnostic":
        return "diagnostic"
    if spec.group == "forecast":
        if spec.key in {"risks_today", "radiation_sum_24h"}:
            return None
        if spec.field == "precip_probability":
            return "trend"
        if spec.field == "condition":
            return "calculated"
        return "daily" if spec.field else "calculated"
    if spec.key in DERIVED:
        return "calculated"
    return "compact" if spec.key in HTML_FIELDS else None
