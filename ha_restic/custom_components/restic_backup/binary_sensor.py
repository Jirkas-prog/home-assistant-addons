"""Restic Backup job, schedule, connectivity and recovery indicators."""

from homeassistant.components.binary_sensor import BinarySensorDeviceClass, BinarySensorEntity
from homeassistant.config_entries import ConfigEntry
from homeassistant.core import HomeAssistant
from homeassistant.helpers.entity_platform import AddEntitiesCallback

from . import ResticCoordinator
from .const import SWITCHES
from .entity import ResticEntity

PARALLEL_UPDATES = 0
CLASSES = {
    "running": BinarySensorDeviceClass.RUNNING,
    "problem": BinarySensorDeviceClass.PROBLEM,
    "sources_connected": BinarySensorDeviceClass.CONNECTIVITY,
    "targets_connected": BinarySensorDeviceClass.CONNECTIVITY,
}


async def async_setup_entry(
    hass: HomeAssistant, entry: ConfigEntry, async_add_entities: AddEntitiesCallback
) -> None:
    """Register six binary sensors."""
    async_add_entities(ResticBinarySensor(entry.runtime_data, key) for key in SWITCHES)


class ResticBinarySensor(ResticEntity, BinarySensorEntity):
    """One boolean value from the app."""

    def __init__(self, coordinator: ResticCoordinator, key: str) -> None:
        super().__init__(coordinator, "binary_sensor", key)
        self._attr_device_class = CLASSES.get(key)

    @property
    def is_on(self) -> bool:
        """Keep false distinct from sensor unavailability."""
        return self.coordinator.data["state"][self.key]
