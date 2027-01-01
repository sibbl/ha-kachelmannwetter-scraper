"""Current day/night and stale-data status."""

from typing import Any

from homeassistant.components.binary_sensor import BinarySensorEntity
from homeassistant.components.binary_sensor.const import BinarySensorDeviceClass
from homeassistant.const import EntityCategory
from homeassistant.core import HomeAssistant
from homeassistant.helpers.entity_platform import AddConfigEntryEntitiesCallback

from .const import HTML, WEB
from .coordinator import WeatherEntry
from .entity import WeatherBase

PARALLEL_UPDATES = 0


async def async_setup_entry(
    hass: HomeAssistant,
    entry: WeatherEntry,
    async_add_entities: AddConfigEntryEntitiesCallback,
) -> None:
    async_add_entities([DataStale(entry, "stale"), IsDay(entry, "is_day")])


class DataStale(WeatherBase, BinarySensorEntity):
    _attr_translation_key = "stale"
    _attr_entity_category = EntityCategory.DIAGNOSTIC
    _attr_device_class = BinarySensorDeviceClass.PROBLEM

    @property
    def available(self) -> bool:
        return True

    @property
    def is_on(self) -> bool:
        return self.coordinator.stale


class IsDay(WeatherBase, BinarySensorEntity):
    _attr_translation_key = "is_day"

    @property
    def is_on(self) -> bool | None:
        return self.coordinator.daylight

    @property
    def extra_state_attributes(self) -> dict[str, Any]:
        report = self.coordinator.data.report
        view = self.coordinator.view
        if not report or not view:
            return {}
        calculated = self.coordinator.source in {WEB, HTML} or (
            "sunrise" in view.day(0) and "sunset" in view.day(0)
        )
        return self.provenance("calculated" if calculated else report.kind)
