"""Switch platform for the Morphy Richards Alexa Kettle."""

from __future__ import annotations

from collections.abc import Callable
from dataclasses import dataclass
from typing import Any

from homeassistant.components.switch import SwitchEntity, SwitchEntityDescription
from homeassistant.const import EntityCategory
from homeassistant.core import HomeAssistant
from homeassistant.exceptions import HomeAssistantError
from homeassistant.helpers.entity_platform import AddConfigEntryEntitiesCallback

from .api import MorphyKettleError
from .const import (
    CONF_ENDPOINT,
    INSTANCE_DESCALE_RESET,
    INSTANCE_KEEP_WARM,
    INSTANCE_MORPHY,
)
from .coordinator import MorphyKettleConfigEntry, MorphyKettleCoordinator
from .entity import MorphyKettleEntity
from .models import KettleEndpoint, KettleState


@dataclass(frozen=True, kw_only=True)
class MorphySwitchEntityDescription(SwitchEntityDescription):
    """Describes a Morphy kettle switch."""

    value_fn: Callable[[KettleState], bool | None]
    instance: str | None = None
    is_power: bool = False


SWITCHES: tuple[MorphySwitchEntityDescription, ...] = (
    MorphySwitchEntityDescription(
        key="boil",
        translation_key="boil",
        is_power=True,
        value_fn=lambda state: state.power_on,
    ),
    MorphySwitchEntityDescription(
        key="keep_warm",
        translation_key="keep_warm",
        instance=INSTANCE_KEEP_WARM,
        value_fn=lambda state: state.keep_warm,
    ),
    MorphySwitchEntityDescription(
        key="morphy",
        translation_key="morphy",
        instance=INSTANCE_MORPHY,
        entity_category=EntityCategory.CONFIG,
        value_fn=lambda state: state.morphy,
    ),
    MorphySwitchEntityDescription(
        key="descale_reset",
        translation_key="descale_reset",
        instance=INSTANCE_DESCALE_RESET,
        entity_category=EntityCategory.CONFIG,
        entity_registry_enabled_default=False,
        value_fn=lambda state: state.descale_reset,
    ),
)


async def async_setup_entry(
    hass: HomeAssistant,
    entry: MorphyKettleConfigEntry,
    async_add_entities: AddConfigEntryEntitiesCallback,
) -> None:
    """Set up Morphy kettle switches."""
    coordinator = entry.runtime_data
    endpoint = KettleEndpoint.from_dict(entry.data[CONF_ENDPOINT])
    async_add_entities(
        MorphyKettleSwitch(coordinator, endpoint, description)
        for description in SWITCHES
    )


class MorphyKettleSwitch(MorphyKettleEntity, SwitchEntity):
    """A controllable kettle switch."""

    entity_description: MorphySwitchEntityDescription

    def __init__(
        self,
        coordinator: MorphyKettleCoordinator,
        endpoint: KettleEndpoint,
        description: MorphySwitchEntityDescription,
    ) -> None:
        """Initialise the switch."""
        super().__init__(coordinator, endpoint, description.key)
        self.entity_description = description

    @property
    def is_on(self) -> bool | None:
        """Return True if the switch is on."""
        return self.entity_description.value_fn(self.kettle)

    async def async_turn_on(self, **kwargs: Any) -> None:
        """Turn the switch on."""
        await self._async_set_state(True)

    async def async_turn_off(self, **kwargs: Any) -> None:
        """Turn the switch off."""
        await self._async_set_state(False)

    async def _async_set_state(self, turn_on: bool) -> None:
        try:
            if self.entity_description.is_power:
                await self.coordinator.client.async_set_power(
                    self._endpoint.endpoint_id, turn_on
                )
            else:
                instance = self.entity_description.instance
                if instance is None:
                    raise HomeAssistantError("Toggle instance is missing")
                await self.coordinator.client.async_set_toggle(
                    self._endpoint.endpoint_id, instance, turn_on
                )
        except MorphyKettleError as err:
            raise HomeAssistantError(str(err)) from err
        await self.coordinator.async_after_control()
