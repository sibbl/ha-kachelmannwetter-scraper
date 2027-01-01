"""One device per entry, irrespective of optional groups or display name."""

from typing import Any

from homeassistant.helpers.device_registry import DeviceEntryType, DeviceInfo
from homeassistant.helpers.update_coordinator import CoordinatorEntity

from .const import DOMAIN, DWD, HTML, NAME, WEB
from .coordinator import WeatherCoordinator, WeatherEntry
from .models import Values


class WeatherBase(CoordinatorEntity[WeatherCoordinator]):
    _attr_has_entity_name = True

    def __init__(self, entry: WeatherEntry, key: str) -> None:
        super().__init__(entry.runtime_data)
        self._attr_unique_id = f"{entry.entry_id}_{key}"
        dwd = self.coordinator.source == DWD
        self._attr_device_info = DeviceInfo(
            identifiers={(DOMAIN, entry.entry_id)},
            name=entry.title,
            entry_type=DeviceEntryType.SERVICE,
            manufacturer=NAME,
            model={DWD: "DWD Open Data", HTML: "HTML", WEB: "Kachelmannwetter · HTML"}.get(
                self.coordinator.source, "JSON"
            ),
        )
        self._attr_attribution = (
            "Deutscher Wetterdienst (DWD), CC BY 4.0 · MOSMIX / POI, normalized"
            if dwd
            else "Kachelmannwetter"
            if self.coordinator.source == WEB
            else None
        )

    @property
    def available(self) -> bool:
        return not self.coordinator.expired

    @property
    def current(self) -> Values:
        return self.coordinator.conditions

    def provenance(self, source: str) -> dict[str, Any]:
        return {
            "source": source,
            "provider": self.coordinator.source,
            "stale": self.coordinator.stale,
        }
