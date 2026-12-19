"""Local, read-only Restic Backup integration."""

from __future__ import annotations

from datetime import timedelta
import logging
from typing import Any

from homeassistant.config_entries import ConfigEntry
from homeassistant.const import CONF_HOST, CONF_TOKEN, Platform
from homeassistant.core import HomeAssistant
from homeassistant.exceptions import ConfigEntryAuthFailed
from homeassistant.helpers.update_coordinator import DataUpdateCoordinator, UpdateFailed

from .api import CannotConnect, InvalidAuth, WrongInstance, async_fetch
from .const import CONF_INSTANCE, DOMAIN

PLATFORMS = (Platform.SENSOR, Platform.BINARY_SENSOR)


class ResticCoordinator(DataUpdateCoordinator[dict[str, Any]]):
    """Share one request and one availability signal among all entities."""

    def __init__(self, hass: HomeAssistant, entry: ConfigEntry) -> None:
        super().__init__(
            hass,
            logging.getLogger(__name__),
            name=DOMAIN,
            config_entry=entry,
            update_interval=timedelta(seconds=15),
            always_update=False,
        )
        self._entry = entry

    async def _async_update_data(self) -> dict[str, Any]:
        data = self._entry.data
        try:
            return await async_fetch(
                self.hass, data[CONF_HOST], data[CONF_TOKEN], data[CONF_INSTANCE]
            )
        except InvalidAuth:
            raise ConfigEntryAuthFailed("Restic Backup rejected the pairing token") from None
        except WrongInstance:
            raise UpdateFailed("The Restic Backup instance has changed") from None
        except CannotConnect:
            raise UpdateFailed("Restic Backup telemetry is unavailable") from None


async def async_setup_entry(hass: HomeAssistant, entry: ConfigEntry) -> bool:
    """Load a verified instance before creating the device and platform entities."""
    coordinator = ResticCoordinator(hass, entry)
    await coordinator.async_config_entry_first_refresh()
    entry.runtime_data = coordinator
    await hass.config_entries.async_forward_entry_setups(entry, PLATFORMS)
    return True


async def async_unload_entry(hass: HomeAssistant, entry: ConfigEntry) -> bool:
    """Unload both platforms and stop their shared polling."""
    return await hass.config_entries.async_unload_platforms(entry, PLATFORMS)
