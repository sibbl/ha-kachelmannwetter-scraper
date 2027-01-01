"""One projection per site, reused for all forecast sensors and weather cards."""

from collections.abc import Callable, Iterable
from dataclasses import dataclass, replace
from datetime import UTC, date, datetime, time, timedelta
from math import exp
from zoneinfo import ZoneInfo

from .models import Report, Values, label, numeric

HOUR = timedelta(hours=1)
DAY = timedelta(days=1)
PERIODS = (1, 3, 6, 12, 24)
SUFFIXES = ("today", "tomorrow", "day_after_tomorrow")


def keep_today(report: Report, previous: Report, *, preserve_trend: bool = False) -> Report:
    """Retain valid earlier hours and the current day's last published trend.

    A compact run can begin next hour. Never backfill future gaps. The trend
    can roll forward to tomorrow before a complete day of model hours exists.
    Preserve the original timestamp of every retained value.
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
    daily = report.daily
    if (
        preserve_trend
        and today not in daily
        and (old_day := previous.daily.get(today))
        and (run := label(old_day, "model_run"))
        and report.valid_at - datetime.fromisoformat(run) < DAY
    ):
        daily = {today: old_day, **daily}
    return replace(report, hourly=earlier | report.hourly, daily=daily)


def apparent_temperature(row: Values) -> float | None:
    """Steadman approximation in the shade, using 10 m wind in m/s."""
    t, humidity, wind = (
        numeric(row, key) for key in ("temperature", "humidity", "wind_speed")
    )
    if t is None or humidity is None or wind is None:
        return None
    vapor_pressure = humidity / 100 * 6.105 * exp(17.27 * t / (237.7 + t))
    return round(t + 0.33 * vapor_pressure - 0.7 * wind - 4, 2)


def condition_for(row: Values) -> str | None:
    """Prefer a supplied HA condition, then translate known local weather symbols."""
    if condition := label(row, "condition"):
        return condition
    symbol = label(row, "weather_symbol")
    if row.get("thunderstorm") is True:
        return (
            "lightning-rainy"
            if symbol and symbol.startswith("precipitation-")
            else "lightning"
        )
    if not symbol:
        return None
    # These are the independent cloud and precipitation icons observed
    # on the trend. A code is not an hourly cloud percentage.
    match symbol:
        case "cloudcoverage-6":
            return "partlycloudy"
        case "cloudcoverage-8":
            return "cloudy"
    parts = symbol.lower().removeprefix("precipitation-").split("_")
    match parts[0].rstrip("0123456789"):
        case "sunshine" | "sunny" | "clear":
            return "clear-night" if "night" in parts or row.get("is_day") is False else "sunny"
        case "cloudy" | "overcast":
            return "cloudy"
        case "partlycloudy" | "fair":
            return "partlycloudy"
        case "fog" | "mist":
            return "fog"
        case "showersheavy" | "rainheavy":
            return "pouring"
        case "rain" | "showers" | "raindrizzle" | "drizzle":
            return "pouring" if "heavy" in parts else "rainy"
        case "thunderstorm" | "severethunderstorm":
            return "lightning-rainy"
        case "snow" | "snowheavy" | "snowshowers" | "snowshowersheavy":
            return "snowy-rainy" if "rain" in parts else "snowy"
        case "snowrain" | "snowrainshowers" | "freezingrain":
            return "snowy-rainy"
        case "wind":
            return "windy"
    return None


def _with_condition(row: Values) -> Values:
    if "condition" not in row and (value := condition_for(row)):
        return row | {"condition": value}
    return row


def has_forecast(row: Values, *, daily: bool) -> bool:
    """Keep astronomy and ancillary fields out of weather forecast counts."""
    return (
        ("temp_max" if daily else "temperature") in row
        or "condition" in row
        or "precipitation" in row
    )


@dataclass(frozen=True, slots=True)
class ForecastView:
    today: date
    hourly: dict[datetime, Values]
    daily: dict[date, Values]
    aggregates: Values
    horizon: int | None

    def day(self, offset: int) -> Values:
        return self.daily.get(self.today + offset * DAY, {})


def _aggregate(
    dest: Values,
    target: str,
    rows: Iterable[Values],
    field: str,
    operation: Callable[[list[float]], float],
) -> None:
    """Incomplete periods stay unknown. A dry hour is a real zero."""
    values = []
    for row in rows:
        value = numeric(row, field)
        if value is None:
            return
        values.append(value)
    if values:
        dest.setdefault(target, round(operation(values), 4))


def _calendar_day(report: Report, day: date, tz: ZoneInfo) -> Values:
    row = _with_condition(report.daily.get(day, {})).copy()
    # Do UTC arithmetic between local midnights. The two 02:00 readings in
    # autumn must remain distinct keys. Precipitation is stamped at hour end.
    start = datetime.combine(day, time.min, tz).astimezone(UTC)
    end = datetime.combine(day + DAY, time.min, tz).astimezone(UTC)
    rows = [report.hourly.get(start + i * HOUR, {}) for i in range((end - start) // HOUR + 1)]
    # Temperature is instantaneous. Midnight belongs to the new day while
    # the amount for the hour ENDING at midnight belongs to the previous day.
    _aggregate(row, "temp_max", rows[:-1], "temperature", max)
    _aggregate(row, "temp_min", rows[:-1], "temperature", min)
    _aggregate(row, "precipitation", rows[1:], "precipitation", sum)
    _aggregate(row, "sun_hours", rows[1:], "sun_hours", sum)
    _aggregate(row, "wind_gust", rows[1:], "wind_gust", max)
    runs = {run for hour in rows if isinstance(run := hour.get("model_run"), str)}
    if len(runs) > 1:
        row["model_runs"] = sorted(runs)
    # A noon symbol is representative only. Never turn hourly probabilities
    # into a daily probability by summing or taking their maximum.
    noon = datetime.combine(day, time(12), tz).astimezone(UTC)
    if "temp_max" in row and (condition := condition_for(report.hourly.get(noon, {}))):
        row.setdefault("condition", condition)
    return row


def build_view(report: Report, now: datetime) -> ForecastView:
    """Roll the current local day and windows without performing I/O."""
    tz = ZoneInfo(report.timezone)
    today = now.astimezone(tz).date()
    base = now.astimezone(UTC).replace(minute=0, second=0, microsecond=0)
    hourly = {
        t: _with_condition(row)
        for t, row in report.hourly.items()
        if t > base and row.keys() - {"model_run", "is_day"}
    }
    horizon = 0
    while has_forecast(hourly.get(base + (horizon + 1) * HOUR, {}), daily=False):
        horizon += 1
    daily = {
        day: values
        for index in range(14)
        if (values := _calendar_day(report, day := today + index * DAY, tz))
    }
    # The trend can start tomorrow. Keep all 14 published dates when
    # there is no weather forecast for the incomplete current day.
    if not has_forecast(daily.get(today, {}), daily=True):
        end_day = today + 14 * DAY
        if end_day in report.daily:
            daily[end_day] = _calendar_day(report, end_day, tz)
    out: Values = {}
    next_hours = [hourly.get(base + i * HOUR, {}) for i in range(1, 25)]
    for count in PERIODS:
        _aggregate(out, f"prec_sum_{count}h", next_hours[:count], "precipitation", sum)
    _aggregate(out, "radiation_sum_24h", next_hours, "radiation", sum)
    _aggregate(out, "temp_min_24h", next_hours, "temperature", min)
    _aggregate(out, "temp_max_24h", next_hours, "temperature", max)
    _aggregate(out, "gust_max_24h", next_hours, "wind_gust", max)
    trend = [row for row in daily.values() if has_forecast(row, daily=True)]
    if len(trend) == 14:
        _aggregate(out, "trend_precip_sum_14d", trend, "precipitation", sum)
        _aggregate(
            out,
            "trend_heat_days",
            trend,
            "temp_max",
            lambda temps: sum(t >= 30 for t in temps),
        )
    return ForecastView(today, hourly, daily, out, horizon or None)
