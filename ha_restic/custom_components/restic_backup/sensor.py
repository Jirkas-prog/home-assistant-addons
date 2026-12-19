"""Restic Backup status, progress, timestamps and disk counts."""

from datetime import datetime

from homeassistant.components.sensor import SensorDeviceClass, SensorEntity
from homeassistant.config_entries import ConfigEntry
from homeassistant.const import PERCENTAGE
from homeassistant.core import HomeAssistant
from homeassistant.helpers.entity_platform import AddEntitiesCallback

from . import ResticCoordinator
from .const import ACTIONS, STATUSES
from .entity import ResticEntity

PARALLEL_UPDATES = 0
KEYS = ("status", "action", "progress", "last_success", "source_count", "target_count")


async def async_setup_entry(
    hass: HomeAssistant, entry: ConfigEntry, async_add_entities: AddEntitiesCallback
) -> None:
    """Register six sensors."""
    async_add_entities(ResticSensor(entry.runtime_data, key) for key in KEYS)


class ResticSensor(ResticEntity, SensorEntity):
    """One typed reading from the app."""

    def __init__(self, coordinator: ResticCoordinator, key: str) -> None:
        super().__init__(coordinator, "sensor", key)
        if key in ("status", "action"):
            self._attr_device_class = SensorDeviceClass.ENUM
            self._attr_options = list(STATUSES if key == "status" else ACTIONS)
        elif key == "progress":
            self._attr_native_unit_of_measurement = PERCENTAGE
        elif key == "last_success":
            self._attr_device_class = SensorDeviceClass.TIMESTAMP

    @property
    def native_value(self) -> str | int | float | datetime | None:
        """An absent timestamp or progress value deliberately remains unknown."""
        return self.coordinator.data["state"][self.key]
