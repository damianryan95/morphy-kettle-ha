"""Data update coordinator for the Morphy Richards Alexa Kettle."""

from __future__ import annotations

import logging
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
    configured_scan_interval,
    polling_interval_for_status,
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
        idle = configured_scan_interval(dict(entry.options))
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

    def _apply_poll_interval(self, state: KettleState) -> None:
        idle = configured_scan_interval(dict(self.config_entry.options))
        seconds = polling_interval_for_status(state.status, idle)
        self.update_interval = timedelta(seconds=seconds)

    async def _async_update_data(self) -> KettleState:
        """Fetch the latest kettle state from Alexa."""
        try:
            await self.client.async_login_stored()
            state = await self.client.async_get_state(self.endpoint_id)
        except CannotAuthenticate as err:
            raise ConfigEntryAuthFailed(
                "Amazon authentication failed; reauthenticate the kettle"
            ) from err
        except (CannotConnect, CannotRetrieveData, MorphyKettleError) as err:
            raise UpdateFailed(f"Error communicating with Amazon: {err}") from err
        self.persist_login_data()
        self._apply_poll_interval(state)
        return state

    async def async_after_control(self) -> None:
        """Persist session data and refresh immediately after a mutation."""
        self.persist_login_data()
        await self.async_request_refresh()
