"""Shared entity base for the Morphy Richards Alexa Kettle."""

from __future__ import annotations

from homeassistant.helpers.device_registry import DeviceInfo
from homeassistant.helpers.update_coordinator import CoordinatorEntity

from .const import DEFAULT_MODEL, DOMAIN, MANUFACTURER_MORPHY
from .coordinator import MorphyKettleCoordinator
from .models import KettleEndpoint, KettleState


class MorphyKettleEntity(CoordinatorEntity[MorphyKettleCoordinator]):
    """Base class for Morphy kettle entities."""

    _attr_has_entity_name = True

    def __init__(
        self,
        coordinator: MorphyKettleCoordinator,
        endpoint: KettleEndpoint,
        key: str,
    ) -> None:
        """Initialise the entity."""
        super().__init__(coordinator)
        self._endpoint = endpoint
        self._attr_unique_id = f"{endpoint.endpoint_id}_{key}"
        self._attr_translation_key = key
        self._attr_device_info = DeviceInfo(
            identifiers={(DOMAIN, endpoint.endpoint_id)},
            name=endpoint.friendly_name,
            manufacturer=endpoint.manufacturer or MANUFACTURER_MORPHY,
            model=endpoint.model or DEFAULT_MODEL,
            sw_version=endpoint.software_version,
        )

    @property
    def kettle(self) -> KettleState:
        """Return the latest coordinator kettle state."""
        return self.coordinator.data

    @property
    def available(self) -> bool:
        """Return True when coordinator data is present."""
        if not super().available or self.coordinator.data is None:
            return False
        if self.translation_key == "connectivity":
            return True
        return self.kettle.connected is not False
