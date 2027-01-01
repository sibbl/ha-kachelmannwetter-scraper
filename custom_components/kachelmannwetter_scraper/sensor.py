"""Current values, station observations, local forecasts and health."""

from datetime import datetime
from typing import Any

from homeassistant.components.sensor import (
    SensorDeviceClass,
    SensorEntity,
    SensorEntityDescription,
    SensorStateClass,
)
from homeassistant.const import EntityCategory
from homeassistant.core import HomeAssistant, callback
from homeassistant.helpers import entity_registry as er
from homeassistant.helpers.entity_platform import AddConfigEntryEntitiesCallback
from homeassistant.helpers.event import async_track_utc_time_change
from homeassistant.util import dt as dt_util

from .catalog import SENSORS, SensorSpec, dwd_source, html_source
from .const import DOMAIN, DWD, HTML, LOCAL, WEB
from .coordinator import WeatherEntry, expiry
from .entity import WeatherBase
from .fields import BOUNDS, CONDITIONS, DEGREES, PRESSURE, TEMPERATURE, TIMESTAMP, WIND
from .forecast import DAY, SUFFIXES
from .models import Values, label, numeric
from .provider.dwd import PRESSURE_PERIOD
from .provider.parser import timestamp

PARALLEL_UPDATES = 0
_COMPASS = (
    "n",
    "nne",
    "ne",
    "ene",
    "e",
    "ese",
    "se",
    "sse",
    "s",
    "ssw",
    "sw",
    "wsw",
    "w",
    "wnw",
    "nw",
    "nnw",
)
_CLASSES = {
    TEMPERATURE: SensorDeviceClass.TEMPERATURE,
    "K": SensorDeviceClass.TEMPERATURE_DELTA,
    WIND: SensorDeviceClass.WIND_SPEED,
    DEGREES: SensorDeviceClass.WIND_DIRECTION,
    PRESSURE: SensorDeviceClass.ATMOSPHERIC_PRESSURE,
    "mm": SensorDeviceClass.PRECIPITATION,
    "km": SensorDeviceClass.DISTANCE,
    "m": SensorDeviceClass.DISTANCE,
    "cm": SensorDeviceClass.DISTANCE,
    "W/m²": SensorDeviceClass.IRRADIANCE,
    "h": SensorDeviceClass.DURATION,
    "min": SensorDeviceClass.DURATION,
    TIMESTAMP: SensorDeviceClass.TIMESTAMP,
}
_SPECIAL_CLASSES = {
    "humidity": SensorDeviceClass.HUMIDITY,
    "station_humidity": SensorDeviceClass.HUMIDITY,
    "station_pressure_qfe": SensorDeviceClass.PRESSURE,
    "station_pressure_change": None,
}
_ENUMS = {
    "wind_cardinal": list(_COMPASS),
    "condition": sorted(CONDITIONS),
    **{f"condition_{suffix}": sorted(CONDITIONS) for suffix in SUFFIXES},
    "data_source": [LOCAL, DWD, HTML, WEB],
    "connection_status": [
        "ok",
        "expired",
        "invalid_data",
        "invalid_location",
        "cannot_connect",
        "rate_limited",
        "forbidden",
        "http_error",
        "invalid_proxy",
        "proxy_error",
        "browser_unavailable",
        "browser_required",
        "client_unavailable",
    ],
}


def _description(spec: SensorSpec) -> SensorEntityDescription:
    unit, key = spec.unit, spec.key
    cls = _SPECIAL_CLASSES.get(key, _CLASSES.get(unit)) if unit else None
    state = None
    if key in _ENUMS:
        cls = SensorDeviceClass.ENUM
    elif spec.group in ("current", "station", "extended") and (unit or key == "uv_index"):
        state = (
            SensorStateClass.MEASUREMENT_ANGLE
            if unit == DEGREES
            else SensorStateClass.MEASUREMENT
        )
    return SensorEntityDescription(
        key=key,
        translation_key=key,
        native_unit_of_measurement=None if unit == TIMESTAMP else unit,
        device_class=cls,
        state_class=state,
        options=_ENUMS.get(key),
        entity_category=EntityCategory.DIAGNOSTIC if spec.group == "diagnostic" else None,
        suggested_display_precision=1 if unit in (TEMPERATURE, WIND, "mm", PRESSURE) else None,
    )


def _supported(spec: SensorSpec, source: str) -> bool:
    if source == DWD:
        return dwd_source(spec) is not None
    if source in {HTML, WEB}:
        return html_source(spec) is not None
    return True


async def async_setup_entry(
    hass: HomeAssistant,
    entry: WeatherEntry,
    async_add_entities: AddConfigEntryEntitiesCallback,
) -> None:
    groups = entry.runtime_data.groups
    # Omitting a previously loaded entity alone leaves an unavailable state
    # in HA. Remove only deselected catalog entries for this config entry.
    # HA keeps their registry metadata for restoration by the same unique ID.
    deselected = {
        f"{entry.entry_id}_{spec.key}"
        for spec in SENSORS
        if spec.group != "diagnostic" and spec.group not in groups
    }
    if deselected:
        registry = er.async_get(hass)
        for entity in er.async_entries_for_config_entry(registry, entry.entry_id):
            if (
                entity.domain == "sensor"
                and entity.platform == DOMAIN
                and entity.unique_id in deselected
            ):
                registry.async_remove(entity.entity_id)
    async_add_entities(
        WeatherSensor(entry, spec)
        for spec in SENSORS
        if (spec.group == "diagnostic" or spec.group in groups)
        and _supported(spec, entry.runtime_data.source)
    )


class WeatherSensor(WeatherBase, SensorEntity):
    """Expose normalized data. No I/O in state properties."""

    def __init__(self, entry: WeatherEntry, spec: SensorSpec) -> None:
        super().__init__(entry, spec.key)
        self.spec = spec
        self.entity_description = _description(spec)

    async def async_added_to_hass(self) -> None:
        await super().async_added_to_hass()
        if self.spec.key == "data_age":
            self.async_on_remove(
                async_track_utc_time_change(self.hass, self._refresh_age, second=0)
            )

    @callback
    def _refresh_age(self, now: datetime) -> None:
        self.async_write_ha_state()

    @property
    def available(self) -> bool:
        if self.spec.group == "diagnostic":
            return True
        report = self.coordinator.data.report
        if (
            self.spec.group == "station"
            and report
            and report.station_time
            and dt_util.utcnow() - report.station_time >= expiry(self.coordinator.interval)
        ):
            return False
        return super().available

    def _health(self) -> datetime | float | str | None:
        c = self.coordinator
        snap = c.data
        match self.spec.key:
            case "last_success":
                return snap.success
            case "last_attempt":
                return snap.attempted
            case "model_run":
                return snap.report.run if snap.report else None
            case "connection_status":
                return snap.error or ("expired" if c.expired else "ok")
            case "consecutive_errors":
                return snap.failures
            case "data_source":
                return c.source
            case "forecast_hours":
                return c.view.horizon if c.view and not c.expired else None
            case "data_age":
                return int(age.total_seconds() // 60) if (age := c.age) is not None else None
        return None

    def _astronomy(self, today: Values) -> datetime | float | None:
        if self.spec.key == "day_length":
            rise, setting = label(today, "sunrise"), label(today, "sunset")
            if rise and setting and timestamp(setting) >= timestamp(rise):
                return round((timestamp(setting) - timestamp(rise)).total_seconds() / 3600, 2)
            return None
        if not self.spec.field:
            return numeric(today, self.spec.key)
        report = self.coordinator.data.report
        if not report:
            return None
        now = dt_util.utcnow()
        return min(
            (
                instant
                for row in report.daily.values()
                if (raw := label(row, self.spec.field)) and (instant := timestamp(raw)) > now
            ),
            default=None,
        )

    @property
    def native_value(self) -> datetime | float | str | None:
        spec = self.spec
        c = self.coordinator
        report = c.data.report
        if spec.group == "diagnostic":
            return self._health()
        if not report or not c.view:
            return None
        if spec.group == "astronomy":
            return self._astronomy(c.view.day(0))
        if spec.key == "condition":
            return c.condition
        if spec.key == "wind_cardinal":
            bearing = numeric(self.current, "wind_direction")
            return (
                _COMPASS[int((bearing + 11.25) // 22.5) % 16] if bearing is not None else None
            )
        if spec.key == "risks_today":
            risks = c.view.day(0).get("risks")
            return len(risks) if isinstance(risks, list) else None
        if spec.offset is not None and spec.field:
            value = c.view.day(spec.offset).get(spec.field)
        elif spec.group == "forecast":
            value = c.view.aggregates.get(spec.key)
        elif spec.group == "station":
            value = report.station.get(spec.key)
        else:
            value = self.current.get(spec.key)
        return value if isinstance(value, float | int | str) else None

    @property
    def extra_state_attributes(self) -> dict[str, Any]:
        spec, c = self.spec, self.coordinator
        report = c.data.report
        if spec.group == "diagnostic" or not report or not c.view:
            return {}
        if spec.group == "station":
            pressure_change = c.source == DWD and spec.key == "station_pressure_change"
            attrs = self.provenance("calculated" if pressure_change else "station")
            if report.station_time:
                attrs["measured_at"] = report.station_time.isoformat()
                attrs["stale"] |= dt_util.utcnow() - report.station_time >= 2 * c.interval
                if pressure_change:
                    attrs["pressure_reference"] = "mean_sea_level"
                    attrs["period_start"] = (report.station_time - PRESSURE_PERIOD).isoformat()
            return attrs
        if spec.group == "astronomy":
            attrs = self.provenance(
                "calculated" if spec.key == "day_length" or c.source == DWD else "astronomy"
            )
            if (
                spec.key == "moon_phase"
                and (phase := numeric(c.view.day(0), spec.key)) is not None
            ):
                attrs["phase"] = (
                    "new_moon"
                    if phase in (0, 100)
                    else "full_moon"
                    if phase == 50
                    else "waxing"
                    if phase < 50
                    else "waning"
                )
            return attrs
        if spec.group == "forecast":
            if spec.key == "risks_today":
                attrs = self.provenance("calculated")
                attrs["date"] = c.view.today.isoformat()
                for offset, key in enumerate(("risks", "risks_tomorrow")):
                    if "risks" in c.view.day(offset):
                        attrs[key] = c.view.day(offset)["risks"]
                return attrs
            if spec.offset is not None and spec.field:
                day = c.view.today + spec.offset * DAY
                row = c.view.day(spec.offset)
                attrs = self.provenance(
                    "model" if spec.field in report.daily.get(day, {}) else "calculated"
                )
                attrs["date"] = day.isoformat()
                if "model_run" in row and spec.field in report.daily.get(day, {}):
                    attrs["model_run"] = row["model_run"]
                if "model_runs" in row:
                    attrs["model_runs"] = row["model_runs"]
                if spec.field == "precip_probability":
                    attrs.update(row)
                else:
                    attrs.update(
                        {
                            key: row[key]
                            for key in BOUNDS
                            if key in row
                            and key.startswith(
                                spec.field.replace("precipitation", "prec") + "_"
                            )
                        }
                    )
                return attrs
            attrs = self.provenance("calculated")
            if spec.key == "trend_heat_days":
                attrs.update(
                    threshold=30,
                    days=[
                        {"date": day.isoformat(), "temp_max": row["temp_max"]}
                        for day, row in c.view.daily.items()
                        if (temp := numeric(row, "temp_max")) is not None and temp >= 30
                    ],
                )
            return attrs
        calculated = (
            spec.key == "wind_cardinal"
            or (spec.key == "condition" and "condition" not in self.current)
            or (c.source == DWD and dwd_source(spec) == "calculated")
            or (c.source in {WEB, HTML} and html_source(spec) == "calculated")
        )
        attrs = self.provenance("calculated" if calculated else report.kind)
        if c.source in {WEB, HTML} and c.projected_at:
            row = report.hourly.get(c.projected_at, {})
            if run := label(row, "model_run"):
                attrs["model_run"] = run
            if spec.key == "precipitation_1h":
                attrs.update(
                    {key: row[key] for key in ("rain_amount", "snow_amount") if key in row}
                )
            if spec.key == "precip_probability":
                attrs.update(
                    {
                        key: row[key]
                        for key in ("prec_prob_1mm", "prec_prob_10mm")
                        if key in row
                    }
                )
        attrs["measured_at" if report.kind == "station" else "valid_at"] = (
            c.projected_at or report.valid_at
        ).isoformat()
        return attrs
