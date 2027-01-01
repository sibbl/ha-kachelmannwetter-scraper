"""HA's single-coordinator weather API handles subscriptions and unit conversion."""

from datetime import UTC, datetime, time
from typing import Any, cast
from zoneinfo import ZoneInfo

from homeassistant.components.weather import Forecast, SingleCoordinatorWeatherEntity
from homeassistant.components.weather.const import WeatherEntityFeature
from homeassistant.const import (
    UnitOfLength,
    UnitOfPrecipitationDepth,
    UnitOfPressure,
    UnitOfSpeed,
    UnitOfTemperature,
)
from homeassistant.core import HomeAssistant, callback
from homeassistant.helpers.entity_platform import AddConfigEntryEntitiesCallback

from .const import DWD, HTML, WEB
from .coordinator import WeatherCoordinator, WeatherEntry
from .entity import WeatherBase
from .fields import BOUNDS, DAILY_EXTRAS, HOURLY_EXTRAS
from .forecast import has_forecast
from .models import Values, label, numeric
from .provider.compact import DERIVED
from .provider.dwd import DERIVED_FIELDS

PARALLEL_UPDATES = 0


async def async_setup_entry(
    hass: HomeAssistant,
    entry: WeatherEntry,
    async_add_entities: AddConfigEntryEntitiesCallback,
) -> None:
    async_add_entities([ForecastWeather(entry, "weather")])


def _percent(row: Values, name: str) -> int | None:
    value = numeric(row, name)
    return round(value) if value is not None else None


def _forecast(when: datetime, row: Values, daily: bool) -> Forecast:
    """Extra fields remain in the canonical units documented in README."""
    result = Forecast(
        datetime=when.astimezone(UTC).isoformat(),
        condition=label(row, "condition"),
        native_temperature=numeric(row, "temp_max" if daily else "temperature"),
        native_templow=numeric(row, "temp_min"),
        native_apparent_temperature=numeric(row, "apparent_temperature"),
        native_dew_point=numeric(row, "dew_point"),
        humidity=numeric(row, "humidity"),
        native_pressure=numeric(row, "pressure_msl"),
        native_precipitation=numeric(row, "precipitation"),
        precipitation_probability=_percent(row, "precip_probability"),
        native_wind_speed=numeric(row, "wind_speed"),
        native_wind_gust_speed=numeric(row, "wind_gust"),
        wind_bearing=numeric(row, "wind_direction"),
        cloud_coverage=_percent(row, "cloud_coverage"),
        uv_index=numeric(row, "uv_index"),
    )
    fields = {key: value for key, value in result.items() if value is not None}
    for key in (
        *BOUNDS,
        *HOURLY_EXTRAS,
        *DAILY_EXTRAS,
        "model_runs",
        "model_run",
        "air_temperature_5cm",
        "sun_hours",
        "rain_probability",
        "sun_probability",
        "wind_gust_3h",
        "visibility",
        "soil_temperature",
        "air_mass_temperature",
        "thunderstorm_probability",
        "weather_symbol",
        "wmo_code",
        "snow_amount",
        "snow_height",
        "is_day",
        "global_radiation",
        "radiation",
        "temperature_uncertainty",
        "cloud_coverage_low",
        "cloud_coverage_medium",
        "cloud_coverage_high",
        "risks",
        "prec_prob_10mm",
        "frost_probability",
        "snow_line",
    ):
        if key in row:
            fields[key] = row[key]
    if not daily:
        # HA's hourly card uses this flag to choose the sun or moon icon.
        # Keep the reference field is_day as well for existing automations.
        if isinstance(daylight := row.get("is_day"), bool):
            fields["is_daytime"] = daylight
        for period in (6, 24):
            if (value := numeric(row, f"precipitation_{period}h")) is not None:
                fields.setdefault(f"prec_{period}h", value)
    return cast(Forecast, fields)


class ForecastWeather(WeatherBase, SingleCoordinatorWeatherEntity[WeatherCoordinator]):
    _attr_name = None
    _attr_native_precipitation_unit = UnitOfPrecipitationDepth.MILLIMETERS
    _attr_native_temperature_unit = UnitOfTemperature.CELSIUS
    _attr_native_wind_speed_unit = UnitOfSpeed.METERS_PER_SECOND
    _attr_native_pressure_unit = UnitOfPressure.HPA
    _attr_native_visibility_unit = UnitOfLength.KILOMETERS
    _attr_supported_features = (
        WeatherEntityFeature.FORECAST_DAILY | WeatherEntityFeature.FORECAST_HOURLY
    )

    @property
    def condition(self) -> str | None:
        return self.coordinator.condition

    @property
    def native_temperature(self) -> float | None:
        return numeric(self.current, "temperature")

    @property
    def native_dew_point(self) -> float | None:
        return numeric(self.current, "dew_point")

    @property
    def native_apparent_temperature(self) -> float | None:
        return numeric(self.current, "apparent_temperature")

    @property
    def native_pressure(self) -> float | None:
        return numeric(self.current, "pressure_msl")

    @property
    def native_wind_speed(self) -> float | None:
        return numeric(self.current, "wind_speed")

    @property
    def native_wind_gust_speed(self) -> float | None:
        return numeric(self.current, "wind_gust")

    @property
    def wind_bearing(self) -> float | None:
        return numeric(self.current, "wind_direction")

    @property
    def native_visibility(self) -> float | None:
        return numeric(self.current, "visibility")

    @property
    def humidity(self) -> float | None:
        return numeric(self.current, "humidity")

    @property
    def uv_index(self) -> float | None:
        return numeric(self.current, "uv_index")

    @property
    def cloud_coverage(self) -> int | None:
        return _percent(self.current, "cloud_coverage")

    @property
    def extra_state_attributes(self) -> dict[str, Any]:
        report = self.coordinator.data.report
        if not report:
            return {}
        attrs = self.provenance(report.kind)
        attrs["valid_at"] = (self.coordinator.projected_at or report.valid_at).isoformat()
        if report.run:
            attrs["model_run"] = report.run.isoformat()
        if self.coordinator.source == DWD:
            attrs["calculated_fields"] = sorted(DERIVED_FIELDS.intersection(self.current))
        elif self.coordinator.source in {WEB, HTML}:
            fields = set(DERIVED.intersection(self.current))
            if self.condition:
                fields.add("condition")
            attrs["calculated_fields"] = sorted(fields)
            if self.coordinator.projected_at is not None:
                row = report.hourly.get(self.coordinator.projected_at, {})
                if run := label(row, "model_run"):
                    attrs["model_run"] = run
        elif "condition" not in self.current and self.condition:
            attrs["calculated_fields"] = ["condition"]
        return attrs

    @callback
    def _async_forecast_hourly(self) -> list[Forecast] | None:
        view = self.coordinator.view
        if not self.available or not view:
            return None
        return [
            _forecast(when, row, False)
            for when, row in view.hourly.items()
            if has_forecast(row, daily=False)
        ]

    @callback
    def _async_forecast_daily(self) -> list[Forecast] | None:
        report, view = self.coordinator.data.report, self.coordinator.view
        if not self.available or not report or not view:
            return None
        tz = ZoneInfo(report.timezone)
        return [
            _forecast(datetime.combine(day, time.min, tz), row, True)
            for day, row in view.daily.items()
            if has_forecast(row, daily=True)
        ]
