"""The Morphy Richards Alexa Kettle integration."""

from __future__ import annotations

from pathlib import Path

from homeassistant.const import Platform
from homeassistant.core import HomeAssistant
from homeassistant.exceptions import ConfigEntryAuthFailed, ConfigEntryNotReady
from homeassistant.helpers.aiohttp_client import async_create_clientsession
from homeassistant.helpers.storage import STORAGE_DIR

from .api import (
    CannotAuthenticate,
    CannotConnect,
    MorphyKettleClient,
    MorphyKettleError,
)
from .const import CONF_COUNTRY, CONF_ENDPOINT, CONF_LOGIN_DATA, DEFAULT_COUNTRY, DOMAIN
from .coordinator import MorphyKettleConfigEntry, MorphyKettleCoordinator
from .models import KettleEndpoint

PLATFORMS: list[Platform] = [
    Platform.BINARY_SENSOR,
    Platform.SELECT,
    Platform.SENSOR,
    Platform.SWITCH,
]


async def async_setup_entry(
    hass: HomeAssistant, entry: MorphyKettleConfigEntry
) -> bool:
    """Set up Morphy Richards Alexa Kettle from a config entry."""
    endpoint = KettleEndpoint.from_dict(entry.data[CONF_ENDPOINT])
    session = async_create_clientsession(hass)
    client = MorphyKettleClient(
        session=session,
        country=str(entry.data.get(CONF_COUNTRY) or DEFAULT_COUNTRY),
        save_path=Path(hass.config.path(STORAGE_DIR, DOMAIN)),
        login_data=entry.data[CONF_LOGIN_DATA],
    )
    try:
        await client.async_login_stored()
    except CannotAuthenticate as err:
        raise ConfigEntryAuthFailed(
            "Amazon authentication failed; reauthenticate the kettle"
        ) from err
    except (CannotConnect, MorphyKettleError) as err:
        raise ConfigEntryNotReady(
            f"Unable to connect to Amazon: {err}"
        ) from err

    coordinator = MorphyKettleCoordinator(hass, entry, client, endpoint.endpoint_id)
    await coordinator.async_config_entry_first_refresh()
    coordinator.persist_login_data()

    entry.runtime_data = coordinator
    await hass.config_entries.async_forward_entry_setups(entry, PLATFORMS)
    entry.async_on_unload(entry.add_update_listener(_async_reload_entry))
    return True


async def _async_reload_entry(
    hass: HomeAssistant, entry: MorphyKettleConfigEntry
) -> None:
    """Reload the entry when options change."""
    await hass.config_entries.async_reload(entry.entry_id)


async def async_unload_entry(
    hass: HomeAssistant, entry: MorphyKettleConfigEntry
) -> bool:
    """Unload a config entry."""
    return await hass.config_entries.async_unload_platforms(entry, PLATFORMS)
