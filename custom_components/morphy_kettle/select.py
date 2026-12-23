"""Select platform for the Morphy Richards Alexa Kettle."""

from __future__ import annotations

from homeassistant.components.select import SelectEntity
from homeassistant.const import EntityCategory
from homeassistant.core import HomeAssistant
from homeassistant.exceptions import HomeAssistantError
from homeassistant.helpers.entity_platform import AddConfigEntryEntitiesCallback

from .api import MorphyKettleError
from .const import (
    CONF_ENDPOINT,
    INSTANCE_LIGHT_CONTROL,
    INSTANCE_PRESET,
    INSTANCE_TEMPERATURE_UNIT,
    LIGHT_CONTROL_LABELS,
    TEMPERATURE_UNIT_LABELS,
)
from .coordinator import MorphyKettleConfigEntry, MorphyKettleCoordinator
from .entity import MorphyKettleEntity
from .models import KettleEndpoint


async def async_setup_entry(
    hass: HomeAssistant,
    entry: MorphyKettleConfigEntry,
    async_add_entities: AddConfigEntryEntitiesCallback,
) -> None:
    """Set up Morphy kettle selects."""
    coordinator = entry.runtime_data
    endpoint = KettleEndpoint.from_dict(entry.data[CONF_ENDPOINT])
    async_add_entities(
        [
            MorphyPresetSelect(coordinator, endpoint),
            MorphyLightControlSelect(coordinator, endpoint),
            MorphyTemperatureUnitSelect(coordinator, endpoint),
        ]
    )


class MorphyPresetSelect(MorphyKettleEntity, SelectEntity):
    """Target temperature preset, switching between °C and °F labels."""

    def __init__(
        self, coordinator: MorphyKettleCoordinator, endpoint: KettleEndpoint
    ) -> None:
        """Initialise the preset select."""
        super().__init__(coordinator, endpoint, "target_temperature")

    @property
    def options(self) -> list[str]:
        """Return the six presets for the active temperature unit."""
        return self.kettle.preset_options

    @property
    def current_option(self) -> str | None:
        """Return the current preset label if it belongs to the active unit."""
        current = self.kettle.preset
        if current in self.options:
            return current
        return None

    async def async_select_option(self, option: str) -> None:
        """Set the kettle preset."""
        mode = self.kettle.preset_value_for_option(option)
        if mode is None:
            raise HomeAssistantError(f"Unknown temperature preset: {option}")
        try:
            await self.coordinator.client.async_set_mode(
                self._endpoint.endpoint_id, INSTANCE_PRESET, mode
            )
        except MorphyKettleError as err:
            raise HomeAssistantError(str(err)) from err
        await self.coordinator.async_after_control()


class MorphyLightControlSelect(MorphyKettleEntity, SelectEntity):
    """Kettle light control mode."""

    _attr_options = list(LIGHT_CONTROL_LABELS.values())

    def __init__(
        self, coordinator: MorphyKettleCoordinator, endpoint: KettleEndpoint
    ) -> None:
        """Initialise the light control select."""
        super().__init__(coordinator, endpoint, "light_control")

    @property
    def current_option(self) -> str | None:
        """Return the current light mode."""
        return self.kettle.light_control

    async def async_select_option(self, option: str) -> None:
        """Set the light control mode."""
        mode = next(
            (
                value
                for value, label in LIGHT_CONTROL_LABELS.items()
                if label == option
            ),
            None,
        )
        if mode is None:
            raise HomeAssistantError(f"Unknown light control option: {option}")
        try:
            await self.coordinator.client.async_set_mode(
                self._endpoint.endpoint_id, INSTANCE_LIGHT_CONTROL, mode
            )
        except MorphyKettleError as err:
            raise HomeAssistantError(str(err)) from err
        await self.coordinator.async_after_control()


class MorphyTemperatureUnitSelect(MorphyKettleEntity, SelectEntity):
    """Kettle temperature unit."""

    _attr_entity_category = EntityCategory.CONFIG
    _attr_options = list(TEMPERATURE_UNIT_LABELS.values())

    def __init__(
        self, coordinator: MorphyKettleCoordinator, endpoint: KettleEndpoint
    ) -> None:
        """Initialise the temperature unit select."""
        super().__init__(coordinator, endpoint, "temperature_unit")

    @property
    def current_option(self) -> str | None:
        """Return the current temperature unit."""
        return self.kettle.temperature_unit

    async def async_select_option(self, option: str) -> None:
        """Set the temperature unit."""
        mode = next(
            (
                value
                for value, label in TEMPERATURE_UNIT_LABELS.items()
                if label == option
            ),
            None,
        )
        if mode is None:
            raise HomeAssistantError(f"Unknown temperature unit: {option}")
        try:
            await self.coordinator.client.async_set_mode(
                self._endpoint.endpoint_id, INSTANCE_TEMPERATURE_UNIT, mode
            )
        except MorphyKettleError as err:
            raise HomeAssistantError(str(err)) from err
        await self.coordinator.async_after_control()
