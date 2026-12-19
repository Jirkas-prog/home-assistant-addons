"""Shared device and registry identity for Restic Backup."""

from homeassistant.helpers.device_registry import DeviceEntryType, DeviceInfo
from homeassistant.helpers.update_coordinator import CoordinatorEntity

from . import ResticCoordinator
from .const import DOMAIN, NAME


class ResticEntity(CoordinatorEntity[ResticCoordinator]):
    """A read-only value of one paired backup service."""

    _attr_has_entity_name = True

    def __init__(self, coordinator: ResticCoordinator, platform: str, key: str) -> None:
        super().__init__(coordinator)
        instance = coordinator.data["instance"]
        self.key = key
        self._attr_translation_key = key
        self._attr_unique_id = f"{instance}_{key}"
        # A default suggestion only. The entity registry keeps user changes.
        self.entity_id = f"{platform}.{DOMAIN}_{key}"
        self._attr_device_info = DeviceInfo(
            identifiers={(DOMAIN, instance)},
            entry_type=DeviceEntryType.SERVICE,
            name=NAME,
            manufacturer="Jirkas-prog",
            model="Home Assistant app",
            sw_version=coordinator.data["version"],
        )
