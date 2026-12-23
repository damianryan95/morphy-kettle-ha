"""Binary sensor platform for the Morphy Richards Alexa Kettle."""

from __future__ import annotations

from homeassistant.components.binary_sensor import (
    BinarySensorDeviceClass,
    BinarySensorEntity,
)
from homeassistant.const import EntityCategory
from homeassistant.core import HomeAssistant
from homeassistant.helpers.entity_platform import AddConfigEntryEntitiesCallback

from .const import CONF_ENDPOINT
from .coordinator import MorphyKettleConfigEntry, MorphyKettleCoordinator
from .entity import MorphyKettleEntity
from .models import KettleEndpoint


async def async_setup_entry(
    hass: HomeAssistant,
    entry: MorphyKettleConfigEntry,
    async_add_entities: AddConfigEntryEntitiesCallback,
) -> None:
    """Set up Morphy kettle binary sensors."""
    coordinator = entry.runtime_data
    endpoint = KettleEndpoint.from_dict(entry.data[CONF_ENDPOINT])
    async_add_entities([MorphyConnectivitySensor(coordinator, endpoint)])


class MorphyConnectivitySensor(MorphyKettleEntity, BinarySensorEntity):
    """Kettle cloud connectivity."""

    _attr_device_class = BinarySensorDeviceClass.CONNECTIVITY
    _attr_entity_category = EntityCategory.DIAGNOSTIC

    def __init__(
        self, coordinator: MorphyKettleCoordinator, endpoint: KettleEndpoint
    ) -> None:
        """Initialise the connectivity sensor."""
        super().__init__(coordinator, endpoint, "connectivity")

    @property
    def is_on(self) -> bool | None:
        """Return True when Alexa reports the kettle as reachable."""
        return self.kettle.connected
