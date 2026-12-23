"""Sensor platform for the Morphy Richards Alexa Kettle."""

from __future__ import annotations

from homeassistant.components.sensor import (
    SensorDeviceClass,
    SensorEntity,
    SensorStateClass,
)
from homeassistant.const import EntityCategory
from homeassistant.core import HomeAssistant
from homeassistant.helpers.entity_platform import AddConfigEntryEntitiesCallback

from .const import CONF_ENDPOINT, STATUS_LABELS, WATER_LEVEL_LABELS
from .coordinator import MorphyKettleConfigEntry, MorphyKettleCoordinator
from .entity import MorphyKettleEntity
from .models import KettleEndpoint


async def async_setup_entry(
    hass: HomeAssistant,
    entry: MorphyKettleConfigEntry,
    async_add_entities: AddConfigEntryEntitiesCallback,
) -> None:
    """Set up Morphy kettle sensors."""
    coordinator = entry.runtime_data
    endpoint = KettleEndpoint.from_dict(entry.data[CONF_ENDPOINT])
    async_add_entities(
        [
            MorphyWaterTemperatureSensor(coordinator, endpoint),
            MorphyWaterLevelSensor(coordinator, endpoint),
            MorphyStatusSensor(coordinator, endpoint),
            MorphyDescaleCountdownSensor(coordinator, endpoint),
        ]
    )


class MorphyWaterTemperatureSensor(MorphyKettleEntity, SensorEntity):
    """Current water temperature."""

    _attr_device_class = SensorDeviceClass.TEMPERATURE
    _attr_state_class = SensorStateClass.MEASUREMENT
    _attr_suggested_display_precision = 0

    def __init__(
        self, coordinator: MorphyKettleCoordinator, endpoint: KettleEndpoint
    ) -> None:
        """Initialise the water temperature sensor."""
        super().__init__(coordinator, endpoint, "water_temperature")

    @property
    def native_value(self) -> float | None:
        """Return the current water temperature."""
        return self.kettle.water_temperature

    @property
    def native_unit_of_measurement(self) -> str:
        """Return °C or °F from the kettle temperature-unit mode."""
        return self.kettle.ha_temperature_unit


class MorphyWaterLevelSensor(MorphyKettleEntity, SensorEntity):
    """Current water level."""

    _attr_device_class = SensorDeviceClass.ENUM
    _attr_options = list(WATER_LEVEL_LABELS.values())

    def __init__(
        self, coordinator: MorphyKettleCoordinator, endpoint: KettleEndpoint
    ) -> None:
        """Initialise the water level sensor."""
        super().__init__(coordinator, endpoint, "water_level")

    @property
    def native_value(self) -> str | None:
        """Return the current water level label."""
        return self.kettle.water_level


class MorphyStatusSensor(MorphyKettleEntity, SensorEntity):
    """Current kettle status."""

    _attr_device_class = SensorDeviceClass.ENUM
    _attr_options = list(STATUS_LABELS.values())

    def __init__(
        self, coordinator: MorphyKettleCoordinator, endpoint: KettleEndpoint
    ) -> None:
        """Initialise the status sensor."""
        super().__init__(coordinator, endpoint, "status")

    @property
    def native_value(self) -> str | None:
        """Return the current status label."""
        return self.kettle.status


class MorphyDescaleCountdownSensor(MorphyKettleEntity, SensorEntity):
    """Boils remaining before descaling is recommended."""

    _attr_entity_category = EntityCategory.DIAGNOSTIC
    _attr_state_class = SensorStateClass.MEASUREMENT
    _attr_native_unit_of_measurement = "boils"
    _attr_suggested_display_precision = 0

    def __init__(
        self, coordinator: MorphyKettleCoordinator, endpoint: KettleEndpoint
    ) -> None:
        """Initialise the descale countdown sensor."""
        super().__init__(coordinator, endpoint, "descale_countdown")

    @property
    def native_value(self) -> float | None:
        """Return the descale countdown."""
        return self.kettle.descale_countdown
