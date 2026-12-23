"""Coordinator tests for boil-aware polling cadence."""

from __future__ import annotations

import asyncio
from collections.abc import Iterator
from contextlib import contextmanager
from datetime import timedelta
from typing import Any
from unittest.mock import AsyncMock, MagicMock, patch

import pytest
from tests.fixtures import ENDPOINT_ID, SYNTHETIC_LOGIN_DATA

pytest.importorskip("homeassistant")
pytest.importorskip("pytest_homeassistant_custom_component")

from custom_components.morphy_kettle.const import (
    ACTIVE_SCAN_INTERVAL,
    CONF_BOIL_SCAN_INTERVAL,
    CONF_COUNTRY,
    CONF_ENDPOINT,
    CONF_LOGIN_DATA,
    CONF_SCAN_INTERVAL,
    DEFAULT_BOIL_SCAN_INTERVAL,
    DEFAULT_SCAN_INTERVAL,
    DOMAIN,
    STATUS_HEATING,
    STATUS_KEEPING_WARM,
    STATUS_OFF,
)
from custom_components.morphy_kettle.models import KettleEndpoint, KettleState
from homeassistant.core import HomeAssistant
from homeassistant.util import dt as dt_util
from pytest_homeassistant_custom_component.common import (
    MockConfigEntry,
    async_fire_time_changed,
)

pytestmark = pytest.mark.asyncio


def _entry(
    *,
    scan_interval: int = DEFAULT_SCAN_INTERVAL,
    boil_scan_interval: int = DEFAULT_BOIL_SCAN_INTERVAL,
) -> MockConfigEntry:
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
        options={
            CONF_SCAN_INTERVAL: scan_interval,
            CONF_BOIL_SCAN_INTERVAL: boil_scan_interval,
        },
    )


def _state(
    *,
    status: str | None = STATUS_OFF,
    power_on: bool | None = False,
) -> KettleState:
    return KettleState(
        endpoint_id=ENDPOINT_ID,
        connected=True,
        status=status,
        power_on=power_on,
    )


@contextmanager
def _amazon_patches(
    *,
    login: AsyncMock,
    get_state: AsyncMock,
    set_power: AsyncMock | None = None,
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
        patch(
            "custom_components.morphy_kettle.MorphyKettleClient.login_data",
            SYNTHETIC_LOGIN_DATA,
        ),
    ]
    if set_power is not None:
        patches.append(
            patch(
                "custom_components.morphy_kettle.MorphyKettleClient.async_set_power",
                set_power,
            )
        )
    with patches[0], patches[1], patches[2], patches[3]:
        if set_power is None:
            yield
            return
        with patches[4]:
            yield


async def _setup_loaded_entry(
    hass: HomeAssistant,
    entry: MockConfigEntry,
    get_state: AsyncMock,
    *,
    set_power: AsyncMock | None = None,
) -> None:
    login = AsyncMock(return_value=SYNTHETIC_LOGIN_DATA)
    with _amazon_patches(login=login, get_state=get_state, set_power=set_power):
        entry.add_to_hass(hass)
        assert await hass.config_entries.async_setup(entry.entry_id)
        await hass.async_block_till_done()


async def test_coordinator_uses_boil_polling_while_boil_is_active(
    hass: HomeAssistant, enable_custom_integrations: Any
) -> None:
    """Boil on or Heating switches the coordinator to the boil polling interval."""
    entry = _entry()
    get_state = AsyncMock(return_value=_state())
    await _setup_loaded_entry(hass, entry, get_state)
    coordinator = entry.runtime_data
    assert coordinator.update_interval == timedelta(seconds=DEFAULT_SCAN_INTERVAL)

    get_state.return_value = _state(status=STATUS_OFF, power_on=True)
    with _amazon_patches(
        login=AsyncMock(return_value=SYNTHETIC_LOGIN_DATA), get_state=get_state
    ):
        await coordinator.async_refresh()
    assert coordinator.update_interval == timedelta(seconds=DEFAULT_BOIL_SCAN_INTERVAL)

    get_state.return_value = _state(status=STATUS_HEATING, power_on=True)
    with _amazon_patches(
        login=AsyncMock(return_value=SYNTHETIC_LOGIN_DATA), get_state=get_state
    ):
        await coordinator.async_refresh()
    assert coordinator.update_interval == timedelta(seconds=DEFAULT_BOIL_SCAN_INTERVAL)

    get_state.return_value = _state(status=STATUS_HEATING, power_on=False)
    with _amazon_patches(
        login=AsyncMock(return_value=SYNTHETIC_LOGIN_DATA), get_state=get_state
    ):
        await coordinator.async_refresh()
    assert coordinator.update_interval == timedelta(seconds=DEFAULT_BOIL_SCAN_INTERVAL)

    get_state.return_value = _state(status=STATUS_KEEPING_WARM, power_on=False)
    with _amazon_patches(
        login=AsyncMock(return_value=SYNTHETIC_LOGIN_DATA), get_state=get_state
    ):
        await coordinator.async_refresh()
    assert coordinator.update_interval == timedelta(seconds=ACTIVE_SCAN_INTERVAL)

    get_state.return_value = _state(status=STATUS_OFF, power_on=False)
    with _amazon_patches(
        login=AsyncMock(return_value=SYNTHETIC_LOGIN_DATA), get_state=get_state
    ):
        await coordinator.async_refresh()
    assert coordinator.update_interval == timedelta(seconds=DEFAULT_SCAN_INTERVAL)


async def test_turning_boil_on_starts_boil_polling_immediately(
    hass: HomeAssistant, enable_custom_integrations: Any
) -> None:
    """Turning Boil on refreshes at once and starts the boil polling cadence."""
    entry = _entry()
    get_state = AsyncMock(return_value=_state())
    set_power = AsyncMock()
    await _setup_loaded_entry(hass, entry, get_state, set_power=set_power)
    coordinator = entry.runtime_data
    assert coordinator.update_interval == timedelta(seconds=DEFAULT_SCAN_INTERVAL)

    get_state.return_value = _state(status=STATUS_OFF, power_on=True)
    with _amazon_patches(
        login=AsyncMock(return_value=SYNTHETIC_LOGIN_DATA),
        get_state=get_state,
        set_power=set_power,
    ):
        await coordinator.async_set_power(True)
        await hass.async_block_till_done()

    set_power.assert_awaited_once_with(ENDPOINT_ID, True)
    assert coordinator.data.power_on is True
    assert coordinator.update_interval == timedelta(seconds=DEFAULT_BOIL_SCAN_INTERVAL)

    get_state.return_value = _state(status=STATUS_OFF, power_on=False)
    with _amazon_patches(
        login=AsyncMock(return_value=SYNTHETIC_LOGIN_DATA),
        get_state=get_state,
        set_power=set_power,
    ):
        await coordinator.async_set_power(False)
        await hass.async_block_till_done()

    assert coordinator.update_interval == timedelta(seconds=DEFAULT_SCAN_INTERVAL)


async def test_boil_polls_do_not_overlap(
    hass: HomeAssistant, enable_custom_integrations: Any
) -> None:
    """Scheduled boil polls wait for the previous refresh to finish."""
    in_flight = 0
    max_in_flight = 0
    started = 0

    async def _slow_get_state(_endpoint_id: str) -> KettleState:
        nonlocal in_flight, max_in_flight, started
        started += 1
        in_flight += 1
        max_in_flight = max(max_in_flight, in_flight)
        await asyncio.sleep(0.05)
        in_flight -= 1
        return _state(status=STATUS_HEATING, power_on=True)

    entry = _entry()
    get_state = AsyncMock(side_effect=_slow_get_state)
    await _setup_loaded_entry(hass, entry, get_state)
    coordinator = entry.runtime_data
    assert coordinator.update_interval == timedelta(seconds=DEFAULT_BOIL_SCAN_INTERVAL)
    started_after_setup = started

    with _amazon_patches(
        login=AsyncMock(return_value=SYNTHETIC_LOGIN_DATA), get_state=get_state
    ):
        await asyncio.gather(
            coordinator.async_refresh(),
            coordinator.async_refresh(),
            coordinator.async_request_refresh(),
        )
        async_fire_time_changed(
            hass, dt_util.utcnow() + timedelta(seconds=DEFAULT_BOIL_SCAN_INTERVAL + 1)
        )
        await hass.async_block_till_done()
        for _ in range(20):
            if in_flight == 0:
                break
            await asyncio.sleep(0.05)
        assert await hass.config_entries.async_unload(entry.entry_id)

    assert started > started_after_setup
    assert max_in_flight == 1
    assert in_flight == 0
    assert coordinator.update_interval == timedelta(seconds=DEFAULT_BOIL_SCAN_INTERVAL)


async def test_boil_option_change_updates_interval_without_reload(
    hass: HomeAssistant, enable_custom_integrations: Any
) -> None:
    """Boil scan-interval option changes apply in place while boiling."""
    entry = _entry()
    get_state = AsyncMock(return_value=_state(status=STATUS_HEATING, power_on=True))
    await _setup_loaded_entry(hass, entry, get_state)
    coordinator = entry.runtime_data
    assert coordinator.update_interval == timedelta(seconds=DEFAULT_BOIL_SCAN_INTERVAL)

    with patch.object(
        hass.config_entries, "async_reload", AsyncMock(return_value=True)
    ) as reload_entry:
        hass.config_entries.async_update_entry(
            entry,
            options={
                CONF_SCAN_INTERVAL: DEFAULT_SCAN_INTERVAL,
                CONF_BOIL_SCAN_INTERVAL: 8,
            },
        )
        await hass.async_block_till_done()

    reload_entry.assert_not_called()
    assert entry.runtime_data is coordinator
    assert coordinator.update_interval == timedelta(seconds=8)
