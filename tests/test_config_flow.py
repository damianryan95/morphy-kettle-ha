"""Config flow and reauth tests.

These tests use Home Assistant when it is installed. Parser and mutation tests
do not require Home Assistant.
"""

from __future__ import annotations

import logging
from typing import Any
from unittest.mock import AsyncMock, MagicMock, patch

import pytest
from tests.fixtures import (
    ENDPOINT_ID,
    OTHER_ENDPOINT_ID,
    SYNTHETIC_LOGIN_DATA,
    kettle_endpoint,
)

pytest.importorskip("homeassistant")
pytest.importorskip("pytest_homeassistant_custom_component")

from custom_components.morphy_kettle.api import (
    CannotAuthenticate,
    CannotConnect,
    CannotRegisterDevice,
    CannotRetrieveData,
    MorphyKettleError,
)
from custom_components.morphy_kettle.const import (
    CONF_BOIL_SCAN_INTERVAL,
    CONF_COUNTRY,
    CONF_ENDPOINT,
    CONF_LOGIN_DATA,
    CONF_OTP,
    CONF_SCAN_INTERVAL,
    DOMAIN,
)
from custom_components.morphy_kettle.models import KettleEndpoint
from homeassistant.config_entries import SOURCE_REAUTH, SOURCE_USER
from homeassistant.const import CONF_PASSWORD, CONF_USERNAME
from homeassistant.core import HomeAssistant
from homeassistant.data_entry_flow import FlowResultType
from pytest_homeassistant_custom_component.common import MockConfigEntry

pytestmark = pytest.mark.asyncio

USER_INPUT = {
    CONF_COUNTRY: "GB",
    CONF_USERNAME: "user@example.com",
    CONF_PASSWORD: "secret-password",
    CONF_OTP: "123456",
}


def _kettle(endpoint_id: str = ENDPOINT_ID, name: str = "Kitchen Kettle") -> KettleEndpoint:
    raw = kettle_endpoint(endpoint_id, name=name)
    return KettleEndpoint(
        endpoint_id=raw["endpointId"],
        friendly_name=name,
        manufacturer="Morphy Richards",
        model="A2IYH9HSBA9KDU",
        software_version="1.2.3",
    )


async def test_user_flow_creates_entry_without_secrets(
    hass: HomeAssistant, enable_custom_integrations: Any
) -> None:
    """Successful setup stores session data and never stores password or OTP."""
    with (
        patch(
            "custom_components.morphy_kettle.config_flow.MorphyKettleClient.async_login_interactive",
            AsyncMock(return_value=SYNTHETIC_LOGIN_DATA),
        ),
        patch(
            "custom_components.morphy_kettle.config_flow.MorphyKettleClient.async_discover_kettles",
            AsyncMock(return_value=[_kettle()]),
        ),
        patch(
            "custom_components.morphy_kettle.async_setup_entry",
            AsyncMock(return_value=True),
        ),
    ):
        result = await hass.config_entries.flow.async_init(
            DOMAIN, context={"source": SOURCE_USER}
        )
        assert result["type"] is FlowResultType.FORM
        result = await hass.config_entries.flow.async_configure(
            result["flow_id"], USER_INPUT
        )

    assert result["type"] is FlowResultType.CREATE_ENTRY
    data = result["data"]
    assert data[CONF_COUNTRY] == "GB"
    assert data[CONF_LOGIN_DATA] == SYNTHETIC_LOGIN_DATA
    assert data[CONF_ENDPOINT]["endpoint_id"] == ENDPOINT_ID
    assert CONF_PASSWORD not in data
    assert CONF_OTP not in data
    assert CONF_USERNAME not in data
    assert "secret-password" not in str(data)
    assert "123456" not in str(data)


async def test_user_flow_invalid_auth(
    hass: HomeAssistant, enable_custom_integrations: Any, caplog: pytest.LogCaptureFixture
) -> None:
    """Invalid Amazon credentials stay on the form."""
    with patch(
        "custom_components.morphy_kettle.config_flow.MorphyKettleClient.async_login_interactive",
        AsyncMock(side_effect=CannotAuthenticate("bad otp")),
    ):
        result = await hass.config_entries.flow.async_init(
            DOMAIN, context={"source": SOURCE_USER}
        )
        result = await hass.config_entries.flow.async_configure(
            result["flow_id"], USER_INPUT
        )

    assert result["type"] is FlowResultType.FORM
    assert result["errors"]["base"] == "invalid_auth"
    assert "Amazon sign-in failed during kettle setup: bad otp" in caplog.text
    assert "secret-password" not in caplog.text
    assert "123456" not in caplog.text


@pytest.mark.parametrize(
    ("side_effect", "error_key", "log_fragment"),
    [
        (CannotRegisterDevice("register failed"), "invalid_auth", "register failed"),
        (CannotConnect("offline"), "cannot_connect", "offline"),
        (
            CannotRetrieveData("Request failed: Not Found"),
            "cannot_retrieve_data",
            "during login: Request failed: Not Found",
        ),
        (MorphyKettleError("graphql failed"), "cannot_retrieve_data", "graphql failed"),
    ],
)
async def test_user_flow_logs_underlying_errors(
    hass: HomeAssistant,
    enable_custom_integrations: Any,
    caplog: pytest.LogCaptureFixture,
    side_effect: Exception,
    error_key: str,
    log_fragment: str,
) -> None:
    """Config flow warnings include the Amazon error and omit secrets."""
    caplog.set_level(logging.WARNING)
    with patch(
        "custom_components.morphy_kettle.config_flow.MorphyKettleClient.async_login_interactive",
        AsyncMock(side_effect=side_effect),
    ):
        result = await hass.config_entries.flow.async_init(
            DOMAIN, context={"source": SOURCE_USER}
        )
        result = await hass.config_entries.flow.async_configure(
            result["flow_id"], USER_INPUT
        )

    assert result["type"] is FlowResultType.FORM
    assert result["errors"]["base"] == error_key
    assert log_fragment in caplog.text
    assert "secret-password" not in caplog.text
    assert "123456" not in caplog.text
    assert "user@example.com" not in caplog.text


async def test_user_flow_logs_discovery_phase(
    hass: HomeAssistant,
    enable_custom_integrations: Any,
    caplog: pytest.LogCaptureFixture,
) -> None:
    """Discovery failures name the discovery phase and omit secrets."""
    caplog.set_level(logging.WARNING)
    with (
        patch(
            "custom_components.morphy_kettle.config_flow.MorphyKettleClient.async_login_interactive",
            AsyncMock(return_value=SYNTHETIC_LOGIN_DATA),
        ),
        patch(
            "custom_components.morphy_kettle.config_flow.MorphyKettleClient.async_discover_kettles",
            AsyncMock(side_effect=CannotRetrieveData("Request failed: Not Found")),
        ),
    ):
        result = await hass.config_entries.flow.async_init(
            DOMAIN, context={"source": SOURCE_USER}
        )
        result = await hass.config_entries.flow.async_configure(
            result["flow_id"], USER_INPUT
        )

    assert result["type"] is FlowResultType.FORM
    assert result["errors"]["base"] == "cannot_retrieve_data"
    assert "during discovery: Request failed: Not Found" in caplog.text
    assert "secret-password" not in caplog.text
    assert "123456" not in caplog.text
    assert "user@example.com" not in caplog.text


async def test_user_flow_uses_dedicated_clientsession(
    hass: HomeAssistant, enable_custom_integrations: Any
) -> None:
    """Login and discovery use a dedicated session that is detached afterwards."""
    session = MagicMock()
    with (
        patch(
            "custom_components.morphy_kettle.config_flow.async_create_clientsession",
            return_value=session,
        ) as create_session,
        patch(
            "custom_components.morphy_kettle.config_flow.MorphyKettleClient.async_login_interactive",
            AsyncMock(return_value=SYNTHETIC_LOGIN_DATA),
        ),
        patch(
            "custom_components.morphy_kettle.config_flow.MorphyKettleClient.async_discover_kettles",
            AsyncMock(return_value=[_kettle()]),
        ),
        patch(
            "custom_components.morphy_kettle.async_setup_entry",
            AsyncMock(return_value=True),
        ),
    ):
        result = await hass.config_entries.flow.async_init(
            DOMAIN, context={"source": SOURCE_USER}
        )
        result = await hass.config_entries.flow.async_configure(
            result["flow_id"], USER_INPUT
        )

    assert result["type"] is FlowResultType.CREATE_ENTRY
    create_session.assert_called_once()
    assert create_session.call_args.args[0] is hass
    assert create_session.call_args.kwargs.get("auto_cleanup") is False
    session.detach.assert_called_once()


async def test_user_flow_selects_from_multiple_kettles(
    hass: HomeAssistant, enable_custom_integrations: Any
) -> None:
    """When several kettles are found, the user picks one endpoint."""
    kettles = [_kettle(), _kettle(OTHER_ENDPOINT_ID, "Utility Kettle")]
    with (
        patch(
            "custom_components.morphy_kettle.config_flow.MorphyKettleClient.async_login_interactive",
            AsyncMock(return_value=SYNTHETIC_LOGIN_DATA),
        ),
        patch(
            "custom_components.morphy_kettle.config_flow.MorphyKettleClient.async_discover_kettles",
            AsyncMock(return_value=kettles),
        ),
        patch(
            "custom_components.morphy_kettle.async_setup_entry",
            AsyncMock(return_value=True),
        ),
    ):
        result = await hass.config_entries.flow.async_init(
            DOMAIN, context={"source": SOURCE_USER}
        )
        result = await hass.config_entries.flow.async_configure(
            result["flow_id"], USER_INPUT
        )
        assert result["type"] is FlowResultType.FORM
        assert result["step_id"] == "select_kettle"
        result = await hass.config_entries.flow.async_configure(
            result["flow_id"], {CONF_ENDPOINT: OTHER_ENDPOINT_ID}
        )

    assert result["type"] is FlowResultType.CREATE_ENTRY
    assert result["data"][CONF_ENDPOINT]["endpoint_id"] == OTHER_ENDPOINT_ID


async def test_reauth_updates_login_data_without_secrets(
    hass: HomeAssistant, enable_custom_integrations: Any
) -> None:
    """Reauth replaces login_data and still omits password and OTP."""
    entry = MockConfigEntry(
        domain=DOMAIN,
        unique_id=ENDPOINT_ID,
        data={
            CONF_COUNTRY: "GB",
            CONF_LOGIN_DATA: {"access_token": "old"},
            CONF_ENDPOINT: _kettle().as_dict(),
        },
    )
    entry.add_to_hass(hass)

    with (
        patch(
            "custom_components.morphy_kettle.config_flow.MorphyKettleClient.async_login_interactive",
            AsyncMock(return_value=SYNTHETIC_LOGIN_DATA),
        ),
        patch(
            "custom_components.morphy_kettle.config_flow.MorphyKettleClient.async_discover_kettles",
            AsyncMock(return_value=[_kettle()]),
        ),
        patch(
            "custom_components.morphy_kettle.async_setup_entry",
            AsyncMock(return_value=True),
        ),
    ):
        result = await hass.config_entries.flow.async_init(
            DOMAIN,
            context={"source": SOURCE_REAUTH, "entry_id": entry.entry_id},
            data=entry.data,
        )
        assert result["type"] is FlowResultType.FORM
        result = await hass.config_entries.flow.async_configure(
            result["flow_id"],
            {
                CONF_USERNAME: "user@example.com",
                CONF_PASSWORD: "secret-password",
                CONF_OTP: "123456",
            },
        )

    assert result["type"] is FlowResultType.ABORT
    assert result["reason"] == "reauth_successful"
    assert entry.data[CONF_LOGIN_DATA] == SYNTHETIC_LOGIN_DATA
    assert CONF_PASSWORD not in entry.data
    assert CONF_OTP not in entry.data


async def test_reauth_logs_underlying_errors(
    hass: HomeAssistant,
    enable_custom_integrations: Any,
    caplog: pytest.LogCaptureFixture,
) -> None:
    """Reauth warnings include the Amazon error and omit secrets."""
    caplog.set_level(logging.WARNING)
    entry = MockConfigEntry(
        domain=DOMAIN,
        unique_id=ENDPOINT_ID,
        data={
            CONF_COUNTRY: "GB",
            CONF_LOGIN_DATA: {"access_token": "old"},
            CONF_ENDPOINT: _kettle().as_dict(),
        },
    )
    entry.add_to_hass(hass)

    with patch(
        "custom_components.morphy_kettle.config_flow.MorphyKettleClient.async_login_interactive",
        AsyncMock(side_effect=CannotRetrieveData("session cookies missing")),
    ):
        result = await hass.config_entries.flow.async_init(
            DOMAIN,
            context={"source": SOURCE_REAUTH, "entry_id": entry.entry_id},
            data=entry.data,
        )
        result = await hass.config_entries.flow.async_configure(
            result["flow_id"],
            {
                CONF_USERNAME: "user@example.com",
                CONF_PASSWORD: "secret-password",
                CONF_OTP: "123456",
            },
        )

    assert result["type"] is FlowResultType.FORM
    assert result["errors"]["base"] == "cannot_retrieve_data"
    assert "session cookies missing" in caplog.text
    assert "reauthentication login" in caplog.text
    assert "secret-password" not in caplog.text
    assert "123456" not in caplog.text


async def test_options_flow_sets_scan_interval(
    hass: HomeAssistant, enable_custom_integrations: Any
) -> None:
    """Options flow stores a clamped idle polling interval."""
    entry = MockConfigEntry(
        domain=DOMAIN,
        unique_id=ENDPOINT_ID,
        data={
            CONF_COUNTRY: "GB",
            CONF_LOGIN_DATA: SYNTHETIC_LOGIN_DATA,
            CONF_ENDPOINT: _kettle().as_dict(),
        },
        options={CONF_SCAN_INTERVAL: 60, CONF_BOIL_SCAN_INTERVAL: 5},
    )
    entry.add_to_hass(hass)

    result = await hass.config_entries.options.async_init(entry.entry_id)
    assert result["type"] is FlowResultType.FORM
    result = await hass.config_entries.options.async_configure(
        result["flow_id"],
        {CONF_SCAN_INTERVAL: 90, CONF_BOIL_SCAN_INTERVAL: 8},
    )
    assert result["type"] is FlowResultType.CREATE_ENTRY
    assert result["data"][CONF_SCAN_INTERVAL] == 90
    assert result["data"][CONF_BOIL_SCAN_INTERVAL] == 8
