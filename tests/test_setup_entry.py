"""Setup tests for the dedicated Amazon aiohttp session."""

from __future__ import annotations

from typing import Any
from unittest.mock import AsyncMock, MagicMock, patch

import pytest
from tests.fixtures import ENDPOINT_ID, SYNTHETIC_LOGIN_DATA

pytest.importorskip("homeassistant")
pytest.importorskip("pytest_homeassistant_custom_component")

from custom_components.morphy_kettle.const import (
    CONF_COUNTRY,
    CONF_ENDPOINT,
    CONF_LOGIN_DATA,
    DOMAIN,
)
from custom_components.morphy_kettle.models import KettleEndpoint, KettleState
from homeassistant.core import HomeAssistant
from pytest_homeassistant_custom_component.common import MockConfigEntry

pytestmark = pytest.mark.asyncio


def _entry() -> MockConfigEntry:
    kettle = KettleEndpoint(
        endpoint_id=ENDPOINT_ID,
        friendly_name="Kitchen Kettle",
        manufacturer="Morphy Richards",
        model="A2IYH9HSBA9KDU",
        software_version="1.2.3",
    )
    return MockConfigEntry(
        domain=DOMAIN,
        unique_id=ENDPOINT_ID,
        data={
            CONF_COUNTRY: "GB",
            CONF_LOGIN_DATA: SYNTHETIC_LOGIN_DATA,
            CONF_ENDPOINT: kettle.as_dict(),
        },
    )


async def test_setup_entry_uses_dedicated_clientsession(
    hass: HomeAssistant, enable_custom_integrations: Any
) -> None:
    """The loaded config entry talks to Amazon on its own CookieJar session."""
    entry = _entry()
    entry.add_to_hass(hass)
    session = MagicMock()
    state = KettleState(endpoint_id=ENDPOINT_ID, status_raw="OFF")

    with (
        patch(
            "custom_components.morphy_kettle.async_create_clientsession",
            return_value=session,
        ) as create_session,
        patch(
            "custom_components.morphy_kettle.MorphyKettleClient.async_login_stored",
            AsyncMock(return_value=SYNTHETIC_LOGIN_DATA),
        ),
        patch(
            "custom_components.morphy_kettle.MorphyKettleClient.async_get_state",
            AsyncMock(return_value=state),
        ),
        patch(
            "custom_components.morphy_kettle.MorphyKettleClient.login_data",
            SYNTHETIC_LOGIN_DATA,
        ),
    ):
        assert await hass.config_entries.async_setup(entry.entry_id)
        await hass.async_block_till_done()

    create_session.assert_called_once_with(hass)
    assert entry.runtime_data.client._session is session
    assert await hass.config_entries.async_unload(entry.entry_id)
