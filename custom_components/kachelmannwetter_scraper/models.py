"""Home Assistant independent data types. All point-in-time keys are in UTC."""

from dataclasses import dataclass, field
from datetime import date, datetime

type Value = float | str | bool | list[str]
type Values = dict[str, Value]


@dataclass(frozen=True, slots=True)
class Report:
    """One location. Hourly timestamps denote the END of an accumulation."""

    location: str
    timezone: str
    valid_at: datetime
    kind: str
    current: Values
    run: datetime | None = None
    hourly: dict[datetime, Values] = field(default_factory=dict)
    daily: dict[date, Values] = field(default_factory=dict)
    station_time: datetime | None = None
    station: Values = field(default_factory=dict)


def numeric(row: Values, key: str) -> float | None:
    value = row.get(key)
    return value if isinstance(value, int | float) and not isinstance(value, bool) else None


def label(row: Values, key: str) -> str | None:
    value = row.get(key)
    return value if isinstance(value, str) else None
