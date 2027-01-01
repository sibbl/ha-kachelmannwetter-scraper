"""14-day chart. The date axis has no year and central temperatures may end early."""

import re
from datetime import UTC, date, datetime, timedelta
from typing import Any
from zoneinfo import ZoneInfo

from ..fields import DAILY
from ..forecast import DAY
from ..models import Report
from . import ProviderError
from .charts import Charts, read_charts
from .parser import as_document, normalized, parse_document

_SERIES = {
    "maxmin": {"Tmax": ("temp_max", "°C"), "Tmin": ("temp_min", "°C")},
    "sun": {"Sonnenscheindauer": ("sun_hours", "h")},
    "rain": {"Niederschlagsmenge": ("precipitation", "mm")},
    "wind": {"Windböen": ("wind_gust", "km/h")},
}
_SINGLE = {
    "sun_rel": "sun_hours_relative",
    "sun_maxpos": "sun_max_pos",
    "prob": "precip_probability",
}
_KEYS = frozenset(
    {*_SERIES, *_SINGLE, "xaxis", "xaxis2", "rtype", "rint", "weekdays", "ssym", "tsym"}
)
_WEEKDAYS = ("Mo", "Di", "Mi", "Do", "Fr", "Sa", "So")
_RUN = re.compile(r"Prognose vom\s+(\d\d)\.(\d\d)\.(\d{4}),\s*(\d{1,2})z\b", re.I)


def _dates(charts: Charts, today: date) -> list[date]:
    labels = charts.array("xaxis")
    if not 1 <= len(labels) <= 14:
        raise ValueError
    # Anchor within a narrow window around the capture date. Consecutive
    # calendar arithmetic handles leap days and December -> January.
    start = next(
        day
        for delta in (-1, 0, 1)
        if (day := today + delta * DAY).strftime("%d.%m.") == labels[0]
    )
    days = [start + i * DAY for i in range(len(labels))]
    if [day.strftime("%d.%m.") for day in days] != labels:
        raise ValueError
    if "xaxis2" in charts.raw and charts.array("xaxis2") != [
        _WEEKDAYS[d.weekday()] for d in days
    ]:
        raise ValueError
    return days


def _add_series(rows: list[dict[str, Any]], charts: Charts) -> None:
    seen: set[tuple[str, bool]] = set()
    for name, mapping in _SERIES.items():
        for label, series in charts.series(name):
            base = label.removesuffix("-Bandbreite").removesuffix(" (Bandbreite)")
            if base not in mapping:
                continue
            field, unit = mapping[base]
            bounds = base != label
            if (field, bounds) in seen:
                raise ValueError
            seen.add((field, bounds))
            for row, raw in zip(rows, series, strict=True):
                if raw is None:
                    continue
                if bounds:
                    # The site emits Tmin from high to low, Tmax from low to high.
                    # Never create a midpoint for a missing central forecast.
                    a, b = raw
                    if a is None or b is None:
                        continue
                    lo, hi = sorted(normalized(field, v, DAILY[field], unit) for v in (a, b))
                    prefix = "prec" if field == "precipitation" else field
                    row[f"{prefix}_low"] = lo
                    row[f"{prefix}_high"] = hi
                else:
                    row[field] = normalized(field, raw, DAILY[field], unit)
    if ("temp_max", False) not in seen or ("temp_min", False) not in seen:
        raise ValueError


def _add_symbols(rows: list[dict[str, Any]], charts: Charts) -> None:
    """Keep only the chart's short icon identifiers. Missing icons carry no value."""
    for key, field, pattern in (
        ("rtype", "prec_type", r"[a-z_-]{1,24}"),
        ("rint", "prec_intensity", r"[0-9]{1,2}"),
        ("weekdays", "weekday", r"[A-Za-z]{2,12}"),
        ("ssym", "weather_symbol", r"[0-9]{1,2}"),
        ("tsym", "thunderstorm", r"[0-9]{1,2}"),
    ):
        if key not in charts.raw:
            continue
        for row, raw in zip(rows, charts.array(key), strict=True):
            if raw is None or raw in ("", "null") or type(raw) not in (int, str):
                continue
            value = str(raw)
            if not re.fullmatch(pattern, value):
                continue
            if key == "ssym":
                row[field] = "cloudcoverage-" + value
            elif key == "tsym":
                # The site displays a thunderstorm icon for positive codes.
                # This isn't a probability. Never interpret a blank as "no".
                if int(value) > 0:
                    row[field] = True
            else:
                row[field] = value
    for row in rows:
        if "prec_type" in row and int(row.get("prec_intensity", 0)) > 0:
            row["weather_symbol"] = "precipitation-" + row["prec_type"] + row["prec_intensity"]


def with_trend(report: Report, data: bytes, now: datetime) -> Report:
    """Add dated forecasts from the trend, preserving the separate model runs."""
    try:
        charts = read_charts(data, report.location, "hc_data_14days_", _KEYS)
        zone = ZoneInfo(report.timezone)
        dates = _dates(charts, now.astimezone(zone).date())
        rows: list[dict[str, Any]] = [
            {"date": d.isoformat(), "is_weekend": d.weekday() >= 5} for d in dates
        ]
        if match := _RUN.search(" ".join(charts.notes)):
            day, month, year, hour = map(int, match.groups())
            run = datetime(year, month, day, hour, tzinfo=UTC)
            if run > now + timedelta(minutes=5) or now - run >= timedelta(days=1):
                raise ProviderError("expired")
            for row in rows:
                row["model_run"] = run.isoformat()
        _add_series(rows, charts)
        for key, field in _SINGLE.items():
            if key in charts.raw:
                for row, value in zip(rows, charts.array(key), strict=True):
                    if value is not None:
                        row[field] = value
        _add_symbols(rows, charts)
        if not any("temp_max" in row or "precipitation" in row for row in rows):
            raise ValueError
        doc = as_document(report)
        by_date = {row["date"]: row for row in doc["daily"]}
        for row in rows:
            # Keep each daily product internally consistent. Never ascribe
            # partial or older compact values to the trend's run.
            by_date[row["date"]] = row
        doc["daily"] = list(by_date.values())
        return parse_document(doc, report.location)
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
