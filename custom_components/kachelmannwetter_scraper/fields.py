"""Public field keys and canonical units shared by import, sensors and forecasts."""

TEMPERATURE = "°C"
WIND = "m/s"
PRECIP = "mm"
PERCENT = "%"
PRESSURE = "hPa"
DEGREES = "°"
DURATION = "h"
TIMESTAMP = "timestamp"

CURRENT: dict[str, str | None] = {
    "temperature": TEMPERATURE,
    "dew_point": TEMPERATURE,
    "humidity": PERCENT,
    "pressure_msl": PRESSURE,
    "wind_speed": WIND,
    "wind_gust": WIND,
    "wind_direction": DEGREES,
    "cloud_coverage": PERCENT,
    "precipitation_1h": PRECIP,
    "sun_hours_1h": DURATION,
    "snow_amount": PRECIP,
    "snow_height": "cm",
    "wmo_code": None,
    "weather_symbol": None,
    "precipitation_current": PRECIP,
    "precipitation_6h": PRECIP,
    "precipitation_24h": PRECIP,
    "wind_gust_3h": WIND,
    "condition": None,
}
EXTENDED: dict[str, str | None] = {
    "apparent_temperature": TEMPERATURE,
    "air_temperature_5cm": TEMPERATURE,
    "soil_temperature": TEMPERATURE,
    "temperature_uncertainty": "K",
    "air_mass_temperature": TEMPERATURE,
    "precip_probability": PERCENT,
    "rain_probability": PERCENT,
    "snow_line": "m",
    "thunderstorm_probability": PERCENT,
    "sun_probability": PERCENT,
    "cloud_coverage_low": PERCENT,
    "cloud_coverage_medium": PERCENT,
    "cloud_coverage_high": PERCENT,
    "uv_index": None,
    "global_radiation": "W/m²",
    "visibility": "km",
    "frost_probability": PERCENT,
}
STATION: dict[str, str | None] = {
    f"station_{key}": TEMPERATURE
    for key in (
        "temperature",
        "dew_point",
        "wet_bulb_temp",
        "temp_5cm",
        "temp_5cm_min",
        "temp_min_12h",
        "temp_max_12h",
        "temp_min_1h",
        "temp_max_1h",
        "soil_temp_10",
        "soil_temp_20",
        "soil_temp_80",
        "soil_temp_120",
    )
}
STATION.update(
    {
        "station_humidity": PERCENT,
        "station_cloud_coverage": PERCENT,
        "station_visibility": "km",
        "station_sun_hours_1h": DURATION,
        "station_pressure_msl": PRESSURE,
        "station_pressure_qfe": PRESSURE,
        "station_pressure_change": PRESSURE,
        "station_wind_speed": WIND,
        "station_wind_direction": DEGREES,
        "station_wind_gust": WIND,
        "station_wind_gust_10m": WIND,
        "station_wind_gust_1h": WIND,
        "station_snow_height": "cm",
        "station_precipitation": PRECIP,
        **{
            f"station_precipitation_{period}": PRECIP
            for period in ("10m", "1h", "3h", "6h", "12h", "24h")
        },
        "station_global_radiation_10m": "kJ/m²",
        "station_global_radiation_1h": "kJ/m²",
        "station_global_radiation_24h": "J/cm²",
        "station_leaf_wet": PERCENT,
        **{f"station_soil_humidity_{depth}": PERCENT for depth in (10, 20, 30, 60)},
        **{f"station_soil_water_pot_{depth}": "kPa" for depth in (10, 30, 60)},
    }
)
EVENTS = (
    "sunrise",
    "sunset",
    "solar_noon",
    "civil_dawn",
    "civil_dusk",
    "nautical_dawn",
    "nautical_dusk",
    "astronomical_dawn",
    "astronomical_dusk",
    "moonrise",
    "moonset",
    "full_moon",
    "new_moon",
)
ASTRONOMY = {
    **dict.fromkeys(EVENTS, TIMESTAMP),
    "moon_illumination": PERCENT,
    "moon_phase": PERCENT,
}
DAY_FIELDS = {
    "temp_min": TEMPERATURE,
    "temp_max": TEMPERATURE,
    "precipitation": PRECIP,
    "precip_probability": PERCENT,
    "sun_hours": DURATION,
    "wind_gust": WIND,
}
BOUNDS = {
    f"{key}_{limit}": unit
    for key, unit in {
        "temp_max": TEMPERATURE,
        "temp_min": TEMPERATURE,
        "prec": PRECIP,
        "wind_gust": WIND,
        "sun_hours": DURATION,
    }.items()
    for limit in ("low", "high")
}
CURRENT_FIELDS = CURRENT | EXTENDED | {"is_day": None}
HOURLY_EXTRAS = {
    "rain_amount": PRECIP,
    "prec_prob_1mm": PERCENT,
    "prec_prob_10mm": PERCENT,
    **dict.fromkeys(("prec_6h", "prec_12h", "prec_24h", "prec_total"), PRECIP),
    **dict.fromkeys(("snow_amount_6h", "snow_amount_12h", "snow_amount_24h"), PRECIP),
    **dict.fromkeys(
        ("temp_min_6h", "temp_max_6h", "temp_min_12h", "temp_max_12h"), TEMPERATURE
    ),
}
DAILY_LABELS = ("weekday", "prec_type", "prec_intensity", "prec_word", "cloud_word")
DAILY_EXTRAS = {
    **dict.fromkeys(DAILY_LABELS),
    "thunderstorm": None,
    "is_weekend": None,
    "sun_hours_relative": PERCENT,
    "sun_max_pos": DURATION,
}
HOURLY = CURRENT_FIELDS | {
    **HOURLY_EXTRAS,
    "model_run": TIMESTAMP,
    "precipitation": PRECIP,
    "sun_hours": DURATION,
    "radiation": "Wh/m²",
}
DAILY = (
    CURRENT_FIELDS
    | DAY_FIELDS
    | BOUNDS
    | ASTRONOMY
    | DAILY_EXTRAS
    | {
        "model_run": TIMESTAMP,
        "risks": None,
        "prec_prob_10mm": PERCENT,
    }
)
CONDITIONS = frozenset(
    {
        "clear-night",
        "cloudy",
        "exceptional",
        "fog",
        "hail",
        "lightning",
        "lightning-rainy",
        "partlycloudy",
        "pouring",
        "rainy",
        "snowy",
        "snowy-rainy",
        "sunny",
        "windy",
        "windy-variant",
    }
)
