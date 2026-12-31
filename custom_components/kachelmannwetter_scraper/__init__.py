"""Kachelmannwetter Scraper. Keep HA imports out of the standalone data provider."""

from typing import TYPE_CHECKING

if TYPE_CHECKING:
    from homeassistant.core import HomeAssistant

    from .coordinator import WeatherEntry


PLATFORMS = ("sensor", "binary_sensor", "weather")


async def async_setup_entry(hass: HomeAssistant, entry: WeatherEntry) -> bool:
    from .coordinator import WeatherCoordinator

    coordinator = WeatherCoordinator(hass, entry)
    await coordinator.async_config_entry_first_refresh()
    entry.runtime_data = coordinator
    await hass.config_entries.async_forward_entry_setups(entry, PLATFORMS)
    return True


async def async_unload_entry(hass: HomeAssistant, entry: WeatherEntry) -> bool:
    if not await hass.config_entries.async_unload_platforms(entry, PLATFORMS):
        return False
    # Finish a pending acquisition before HA cancels the entry's background
    # tasks. A subsequent reload must see the latest result or Retry-After.
    await entry.runtime_data.async_shutdown()
    return True


async def async_remove_entry(hass: HomeAssistant, entry: WeatherEntry) -> None:
    from .cache import storage

    await storage(hass, entry.entry_id).async_remove()
