"""Location selection, validation and options without a geocoding service."""

from datetime import datetime, timedelta
from math import asin, cos, radians, sin, sqrt
from pathlib import Path
from typing import Any

import probatio
from homeassistant.config_entries import (
    ConfigEntry,
    ConfigFlow,
    ConfigFlowResult,
    OptionsFlowWithReload,
)
from homeassistant.const import CONF_NAME
from homeassistant.core import HomeAssistant, callback
from homeassistant.helpers.selector import (
    NumberSelector,
    NumberSelectorConfig,
    NumberSelectorMode,
    SelectOptionDict,
    SelectSelector,
    SelectSelectorConfig,
    SelectSelectorMode,
    TextSelector,
)
from homeassistant.util import dt as dt_util

from .cache import Snapshot
from .const import (
    CONF_GROUPS,
    CONF_INTERVAL,
    CONF_LOCATION,
    CONF_SOURCE,
    DEFAULT_GROUPS,
    DOMAIN,
    DWD,
    GROUPS,
    LOCAL,
    MAX_INTERVAL,
    MIN_INTERVAL,
)
from .coordinator import acquire, provider_for
from .provider import Provider, ProviderError
from .provider.client import stations
from .provider.local import local_ids


async def _preview(
    hass: HomeAssistant, provider: Provider, unique: str, interval: timedelta
) -> Snapshot:
    """Keep server cooldowns across new flows, including before an entry exists."""
    now = dt_util.utcnow()
    cooldowns: dict[str, datetime] = hass.data.setdefault(f"{DOMAIN}_configure_retry", {})
    if cooldowns.get(unique, now) > now:
        raise ProviderError("rate_limited")
    cooldowns.pop(unique, None)
    try:
        return await acquire(provider, now, interval)
    except ProviderError as err:
        if err.retry_after or err.code == "rate_limited":
            cooldowns[unique] = max(
                now + timedelta(minutes=MIN_INTERVAL), err.retry_after or now
            )
        raise


def _options(defaults: dict[str, Any]) -> dict[Any, Any]:
    return {
        probatio.Optional(CONF_NAME, default=defaults.get(CONF_NAME, "")): TextSelector(),
        probatio.Required(
            CONF_INTERVAL, default=defaults.get(CONF_INTERVAL, MIN_INTERVAL)
        ): NumberSelector(
            NumberSelectorConfig(
                min=MIN_INTERVAL,
                max=MAX_INTERVAL,
                step=1,
                mode=NumberSelectorMode.BOX,
                unit_of_measurement="min",
            )
        ),
        probatio.Required(
            CONF_GROUPS, default=defaults.get(CONF_GROUPS, list(DEFAULT_GROUPS))
        ): SelectSelector(
            SelectSelectorConfig(options=list(GROUPS), multiple=True, translation_key="groups")
        ),
    }


def _settings(data: dict[str, Any], default: str) -> dict[str, Any]:
    interval = data[CONF_INTERVAL]
    if not MIN_INTERVAL <= interval <= MAX_INTERVAL or int(interval) != interval:
        raise ValueError
    name = data.get(CONF_NAME, "").strip() or default
    if len(name) > 80:
        raise ValueError
    return {CONF_NAME: name, CONF_INTERVAL: int(interval), CONF_GROUPS: data[CONF_GROUPS]}


def _nearby(lat: float, lon: float) -> list[SelectOptionDict]:
    """Sort in-process. No HA coordinates leave the system."""
    rows: list[tuple[int, str, str]] = []
    for key, (name, y, x) in stations().items():
        a = (
            sin(radians(y - lat) / 2) ** 2
            + cos(radians(lat)) * cos(radians(y)) * sin(radians(x - lon) / 2) ** 2
        )
        km = round(12742 * asin(sqrt(a)))
        rows.append((km, name, key))
    return [
        SelectOptionDict(value=key, label=f"{name} · {key} · {km} km")
        for km, name, key in sorted(rows)
    ]


class WeatherConfigFlow(ConfigFlow, domain=DOMAIN):
    """Choose the source explicitly before making any network request."""

    VERSION = 1

    @staticmethod
    @callback
    def async_get_options_flow(config_entry: ConfigEntry) -> OptionsFlowWithReload:
        return WeatherOptionsFlow()

    async def async_step_user(
        self, user_input: dict[str, Any] | None = None
    ) -> ConfigFlowResult:
        if user_input is not None:
            if user_input[CONF_SOURCE] == DWD:
                return await self.async_step_station()
            return await self.async_step_location()
        return self.async_show_form(
            step_id="user",
            data_schema=probatio.Schema(
                {
                    probatio.Required(CONF_SOURCE, default=LOCAL): SelectSelector(
                        SelectSelectorConfig(
                            options=[LOCAL, DWD],
                            translation_key="source",
                            mode=SelectSelectorMode.LIST,
                        )
                    )
                }
            ),
        )

    async def async_step_location(
        self, user_input: dict[str, Any] | None = None
    ) -> ConfigFlowResult:
        return await self._location(LOCAL, user_input)

    async def async_step_station(
        self, user_input: dict[str, Any] | None = None
    ) -> ConfigFlowResult:
        return await self._location(DWD, user_input)

    async def _location(
        self, source: str, user_input: dict[str, Any] | None
    ) -> ConfigFlowResult:
        errors = {}
        if source == DWD:
            options = await self.hass.async_add_executor_job(
                _nearby, self.hass.config.latitude, self.hass.config.longitude
            )
        else:
            ids = await self.hass.async_add_executor_job(
                local_ids, Path(self.hass.config.path(DOMAIN))
            )
            options = [SelectOptionDict(value=key, label=key) for key in ids]
        if user_input is not None:
            key = user_input[CONF_LOCATION].strip().lower()
            unique = f"{source}:{key}"
            await self.async_set_unique_id(unique)
            self._abort_if_unique_id_configured()
            try:
                title = f"Kachelmannwetter {key}"
                if source == DWD:
                    catalog = await self.hass.async_add_executor_job(stations)
                    if key not in catalog:
                        raise ProviderError("invalid_location")
                    title = f"DWD {catalog[key][0]}"
                settings = _settings(user_input, title)
                client = provider_for(
                    self.hass, source, key, "station" in settings[CONF_GROUPS]
                )
                initial = await _preview(
                    self.hass, client, unique, timedelta(minutes=settings[CONF_INTERVAL])
                )
            except ValueError:
                errors["base"] = "invalid_settings"
            except ProviderError as err:
                errors["base"] = err.code
            else:
                # The setup consumes this one-shot preview, avoiding a second GET.
                self.hass.data.setdefault(DOMAIN, {})[unique] = initial
                return self.async_create_entry(
                    title=settings[CONF_NAME],
                    data={CONF_SOURCE: source, CONF_LOCATION: key},
                    options=settings,
                )
        default = options[0]["value"] if options else probatio.UNDEFINED
        schema = probatio.Schema(
            {
                probatio.Required(CONF_LOCATION, default=default): SelectSelector(
                    SelectSelectorConfig(
                        options=options,
                        custom_value=source == LOCAL,
                        mode=SelectSelectorMode.DROPDOWN,
                    )
                ),
                **_options(user_input or {}),
            }
        )
        return self.async_show_form(
            step_id="station" if source == DWD else "location",
            data_schema=self.add_suggested_values_to_schema(schema, user_input),
            errors=errors,
            description_placeholders={"directory": f"/config/{DOMAIN}/"}
            if source == LOCAL
            else None,
        )


class WeatherOptionsFlow(OptionsFlowWithReload):
    async def async_step_init(
        self, user_input: dict[str, Any] | None = None
    ) -> ConfigFlowResult:
        errors = {}
        entry = self.config_entry
        if user_input is not None:
            try:
                options = _settings(user_input, entry.title)
            except ValueError:
                errors["base"] = "invalid_settings"
            else:
                self.hass.config_entries.async_update_entry(entry, title=options[CONF_NAME])
                return self.async_create_entry(data=options)
        return self.async_show_form(
            step_id="init",
            data_schema=probatio.Schema(_options(dict(entry.options))),
            errors=errors,
        )
