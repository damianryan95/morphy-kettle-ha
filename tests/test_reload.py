"""Regression tests for session reuse and config-entry reload behaviour."""

from __future__ import annotations

from collections.abc import Iterator
from contextlib import contextmanager
from datetime import timedelta
from typing import Any
from unittest.mock import AsyncMock, MagicMock, patch

import pytest
from tests.fixtures import ENDPOINT_ID, SYNTHETIC_LOGIN_DATA

pytest.importorskip("homeassistant")
pytest.importorskip("pytest_homeassistant_custom_component")

from aioamazondevices.exceptions import CannotAuthenticate
from custom_components.morphy_kettle.const import (
    CONF_COUNTRY,
    CONF_ENDPOINT,
    CONF_LOGIN_DATA,
    CONF_SCAN_INTERVAL,
    DOMAIN,
)
from custom_components.morphy_kettle.models import KettleEndpoint, KettleState
from homeassistant.config_entries import ConfigEntryState
from homeassistant.core import HomeAssistant
from homeassistant.exceptions import ConfigEntryAuthFailed
from pytest_homeassistant_custom_component.common import MockConfigEntry

pytestmark = pytest.mark.asyncio

REFRESHED_LOGIN_DATA = {
    **SYNTHETIC_LOGIN_DATA,
    "access_token": "rotated-access-token",
}


def _entry(*, scan_interval: int | None = None) -> MockConfigEntry:
    kettle = KettleEndpoint(
        endpoint_id=ENDPOINT_ID,
        friendly_name="Kitchen Kettle",
        manufacturer="Morphy Richards",
        model="A2IYH9HSBA9KDU",
        software_version="1.2.3",
    )
    options = {CONF_SCAN_INTERVAL: scan_interval} if scan_interval is not None else {}
    return MockConfigEntry(
        domain=DOMAIN,
        unique_id=ENDPOINT_ID,
        data={
            CONF_COUNTRY: "GB",
            CONF_LOGIN_DATA: SYNTHETIC_LOGIN_DATA,
            CONF_ENDPOINT: kettle.as_dict(),
        },
        options=options,
    )


def _idle_state() -> KettleState:
    return KettleState(endpoint_id=ENDPOINT_ID, status_raw="1")


def _authenticate(coordinator: Any, login_data: dict[str, Any]) -> None:
    api = MagicMock()
    api._session_state_data.login_stored_data = login_data
    coordinator.client._api = api
    coordinator.client._login_data = login_data


@contextmanager
def _amazon_patches(
    *,
    login: AsyncMock,
    get_state: AsyncMock,
    login_data: dict[str, Any] | None = SYNTHETIC_LOGIN_DATA,
) -> Iterator[None]:
    patches = [
        patch(
            "custom_components.morphy_kettle.async_create_clientsession",
            return_value=MagicMock(),
        ),
        patch(
            "custom_components.morphy_kettle.MorphyKettleClient.async_login_stored",
            login,
        ),
        patch(
            "custom_components.morphy_kettle.MorphyKettleClient.async_get_state",
            get_state,
        ),
    ]
    if login_data is not None:
        patches.append(
            patch(
                "custom_components.morphy_kettle.MorphyKettleClient.login_data",
                login_data,
            )
        )
    with patches[0], patches[1], patches[2]:
        if login_data is None:
            yield
            return
        with patches[3]:
            yield


async def _setup_loaded_entry(
    hass: HomeAssistant,
    entry: MockConfigEntry,
    *,
    login: AsyncMock | None = None,
    get_state: AsyncMock | None = None,
) -> tuple[AsyncMock, AsyncMock]:
    login_mock = login or AsyncMock(return_value=SYNTHETIC_LOGIN_DATA)
    get_state_mock = get_state or AsyncMock(return_value=_idle_state())
    with _amazon_patches(login=login_mock, get_state=get_state_mock):
        entry.add_to_hass(hass)
        assert await hass.config_entries.async_setup(entry.entry_id)
        await hass.async_block_till_done()
    return login_mock, get_state_mock


async def test_persist_login_data_does_not_reload_entry(
    hass: HomeAssistant, enable_custom_integrations: Any
) -> None:
    """Saving refreshed Amazon cookies must not unload kettle entities."""
    entry = _entry()
    await _setup_loaded_entry(hass, entry)
    coordinator = entry.runtime_data
    _authenticate(coordinator, REFRESHED_LOGIN_DATA)

    with patch.object(
        hass.config_entries, "async_reload", AsyncMock(return_value=True)
    ) as reload_entry:
        coordinator.persist_login_data()
        await hass.async_block_till_done()

    reload_entry.assert_not_called()
    assert entry.state is ConfigEntryState.LOADED
    assert entry.runtime_data is coordinator
    assert entry.data[CONF_LOGIN_DATA] == REFRESHED_LOGIN_DATA


async def test_options_update_changes_poll_interval_without_reload(
    hass: HomeAssistant, enable_custom_integrations: Any
) -> None:
    """Idle scan-interval option changes apply in place."""
    entry = _entry(scan_interval=60)
    await _setup_loaded_entry(hass, entry)
    coordinator = entry.runtime_data
    assert coordinator.update_interval == timedelta(seconds=60)

    with patch.object(
        hass.config_entries, "async_reload", AsyncMock(return_value=True)
    ) as reload_entry:
        hass.config_entries.async_update_entry(
            entry, options={CONF_SCAN_INTERVAL: 90}
        )
        await hass.async_block_till_done()

    reload_entry.assert_not_called()
    assert entry.state is ConfigEntryState.LOADED
    assert entry.runtime_data is coordinator
    assert coordinator.update_interval == timedelta(seconds=90)


async def test_polls_reuse_authenticated_session(
    hass: HomeAssistant, enable_custom_integrations: Any
) -> None:
    """Later coordinator polls must not log in again while the session is live."""
    entry = _entry()
    login_mock, get_state_mock = await _setup_loaded_entry(hass, entry)
    coordinator = entry.runtime_data
    _authenticate(coordinator, SYNTHETIC_LOGIN_DATA)
    login_mock.reset_mock()
    get_state_mock.reset_mock()

    with _amazon_patches(login=login_mock, get_state=get_state_mock):
        await coordinator.async_refresh()
        await coordinator._async_update_data()

    login_mock.assert_not_called()
    assert get_state_mock.await_count == 2
    assert coordinator.client.is_authenticated


async def test_poll_refreshes_session_once_on_cannot_authenticate(
    hass: HomeAssistant, enable_custom_integrations: Any
) -> None:
    """An expired session is refreshed once and the poll is retried once."""
    entry = _entry()
    await _setup_loaded_entry(hass, entry)
    coordinator = entry.runtime_data
    _authenticate(coordinator, SYNTHETIC_LOGIN_DATA)
    login_mock = AsyncMock(return_value=SYNTHETIC_LOGIN_DATA)
    get_state_mock = AsyncMock(
        side_effect=[CannotAuthenticate("expired"), _idle_state()]
    )

    with _amazon_patches(login=login_mock, get_state=get_state_mock):
        state = await coordinator._async_update_data()

    login_mock.assert_awaited_once()
    assert get_state_mock.await_count == 2
    assert state.endpoint_id == ENDPOINT_ID


async def test_poll_raises_auth_failed_after_retry(
    hass: HomeAssistant, enable_custom_integrations: Any
) -> None:
    """A second CannotAuthenticate after refresh starts reauthentication."""
    entry = _entry()
    await _setup_loaded_entry(hass, entry)
    coordinator = entry.runtime_data
    _authenticate(coordinator, SYNTHETIC_LOGIN_DATA)
    login_mock = AsyncMock(return_value=SYNTHETIC_LOGIN_DATA)

    with (
        _amazon_patches(
            login=login_mock,
            get_state=AsyncMock(side_effect=CannotAuthenticate("still expired")),
        ),
        pytest.raises(ConfigEntryAuthFailed),
    ):
        await coordinator._async_update_data()

    login_mock.assert_awaited_once()


async def test_control_mutation_retries_once_on_cannot_authenticate(
    hass: HomeAssistant, enable_custom_integrations: Any
) -> None:
    """Control mutations refresh the stored session once and retry once."""
    entry = _entry()
    await _setup_loaded_entry(hass, entry)
    coordinator = entry.runtime_data
    _authenticate(coordinator, SYNTHETIC_LOGIN_DATA)
    login_mock = AsyncMock(return_value=SYNTHETIC_LOGIN_DATA)
    set_power = AsyncMock(side_effect=[CannotAuthenticate("expired"), None])
    get_state_mock = AsyncMock(return_value=_idle_state())

    with (
        _amazon_patches(login=login_mock, get_state=get_state_mock),
        patch(
            "custom_components.morphy_kettle.MorphyKettleClient.async_set_power",
            set_power,
        ),
        patch.object(
            hass.config_entries, "async_reload", AsyncMock(return_value=True)
        ) as reload_entry,
    ):
        await coordinator.async_set_power(True)
        await hass.async_block_till_done()

    login_mock.assert_awaited_once()
    assert set_power.await_count == 2
    reload_entry.assert_not_called()
    assert entry.state is ConfigEntryState.LOADED
