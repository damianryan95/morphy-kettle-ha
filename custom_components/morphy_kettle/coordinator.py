"""Data update coordinator for the Morphy Richards Alexa Kettle."""

from __future__ import annotations

import logging
from collections.abc import Awaitable, Callable
from datetime import timedelta

from aioamazondevices.exceptions import (
    CannotAuthenticate,
    CannotConnect,
    CannotRetrieveData,
)
from homeassistant.config_entries import ConfigEntry
from homeassistant.core import HomeAssistant
from homeassistant.exceptions import ConfigEntryAuthFailed
from homeassistant.helpers.update_coordinator import DataUpdateCoordinator, UpdateFailed

from .api import MorphyKettleClient, MorphyKettleError
from .const import (
    CONF_LOGIN_DATA,
    DOMAIN,
    configured_boil_scan_interval,
    configured_scan_interval,
    polling_interval_for_state,
)
from .models import KettleState

_LOGGER = logging.getLogger(__name__)

type MorphyKettleConfigEntry = ConfigEntry[MorphyKettleCoordinator]


class MorphyKettleCoordinator(DataUpdateCoordinator[KettleState]):
    """Poll kettle state and persist refreshed Amazon session data."""

    config_entry: MorphyKettleConfigEntry

    def __init__(
        self,
        hass: HomeAssistant,
        entry: MorphyKettleConfigEntry,
        client: MorphyKettleClient,
        endpoint_id: str,
    ) -> None:
        """Initialise the coordinator."""
        self.client = client
        self.endpoint_id = endpoint_id
        self._last_options = dict(entry.options)
        idle = configured_scan_interval(self._last_options)
        super().__init__(
            hass,
            _LOGGER,
            name=DOMAIN,
            config_entry=entry,
            update_interval=timedelta(seconds=idle),
        )

    def persist_login_data(self) -> None:
        """Write refreshed login_stored_data back to the config entry."""
        login_data = self.client.login_data
        if not login_data:
            return
        if login_data == self.config_entry.data.get(CONF_LOGIN_DATA):
            return
        self.hass.config_entries.async_update_entry(
            self.config_entry,
            data={**self.config_entry.data, CONF_LOGIN_DATA: login_data},
        )

    def async_apply_options(self) -> None:
        """Apply idle and boil scan-interval option changes without reloading."""
        options = dict(self.config_entry.options)
        if options == self._last_options:
            return
        self._last_options = options
        if self.data is not None:
            self._apply_poll_interval(self.data)
            return
        idle = configured_scan_interval(options)
        self.update_interval = timedelta(seconds=idle)

    def _apply_poll_interval(self, state: KettleState) -> None:
        options = dict(self.config_entry.options)
        idle = configured_scan_interval(options)
        boil = configured_boil_scan_interval(options)
        seconds = polling_interval_for_state(
            state.status, state.power_on, idle, boil
        )
        self.update_interval = timedelta(seconds=seconds)

    async def _async_ensure_authenticated(self) -> None:
        """Resume the stored Amazon session when no live session exists."""
        if self.client.is_authenticated:
            return
        await self.client.async_login_stored()

    async def _async_with_session_retry[T](
        self, operation: Callable[[], Awaitable[T]]
    ) -> T:
        """Run an Amazon call, refreshing the stored session once on auth failure."""
        await self._async_ensure_authenticated()
        try:
            return await operation()
        except CannotAuthenticate:
            await self.client.async_login_stored()
            return await operation()

    async def _async_update_data(self) -> KettleState:
        """Fetch the latest kettle state from Alexa."""
        try:
            state = await self._async_with_session_retry(
                lambda: self.client.async_get_state(self.endpoint_id)
            )
        except CannotAuthenticate as err:
            raise ConfigEntryAuthFailed(
                "Amazon authentication failed; reauthenticate the kettle"
            ) from err
        except (CannotConnect, CannotRetrieveData, MorphyKettleError) as err:
            raise UpdateFailed(f"Error communicating with Amazon: {err}") from err
        self.persist_login_data()
        self._apply_poll_interval(state)
        return state

    async def _async_mutate(self, operation: Callable[[], Awaitable[None]]) -> None:
        """Send one control mutation, retrying once if the session expired."""
        try:
            await self._async_with_session_retry(operation)
        except CannotAuthenticate as err:
            raise ConfigEntryAuthFailed(
                "Amazon authentication failed; reauthenticate the kettle"
            ) from err
        await self.async_after_control()

    async def async_set_power(self, turn_on: bool) -> None:
        """Turn kettle power on or off."""
        await self._async_mutate(
            lambda: self.client.async_set_power(self.endpoint_id, turn_on)
        )

    async def async_set_toggle(self, instance: str, turn_on: bool) -> None:
        """Turn a kettle toggle on or off."""
        await self._async_mutate(
            lambda: self.client.async_set_toggle(
                self.endpoint_id, instance, turn_on
            )
        )

    async def async_set_mode(self, instance: str, mode: str) -> None:
        """Set a kettle mode instance."""
        await self._async_mutate(
            lambda: self.client.async_set_mode(self.endpoint_id, instance, mode)
        )

    async def async_after_control(self) -> None:
        """Persist session data and refresh immediately after a mutation."""
        self.persist_login_data()
        # async_refresh skips the 10 s request-refresh cooldown so Boil on/off
        # applies the new poll interval as soon as the control call returns.
        await self.async_refresh()
