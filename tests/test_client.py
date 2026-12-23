"""Tests for MorphyKettleClient login and GraphQL calls."""

from __future__ import annotations

from pathlib import Path
from typing import Any
from unittest.mock import AsyncMock, MagicMock, patch

import pytest
from aioamazondevices.exceptions import CannotAuthenticate
from custom_components.morphy_kettle.api import MorphyKettleClient, MorphyKettleError
from tests.fixtures import (
    ENDPOINT_ID,
    SYNTHETIC_LOGIN_DATA,
    discovery_response,
    features_response,
    mutation_success,
)


def _client(tmp_path: Path, login_data: dict[str, Any] | None = None) -> MorphyKettleClient:
    return MorphyKettleClient(
        session=MagicMock(),
        country="GB",
        save_path=tmp_path,
        login_data=login_data,
    )


@pytest.mark.asyncio
async def test_interactive_login_passes_login_data_none(tmp_path: Path) -> None:
    api = MagicMock()
    api.login.login_mode_interactive = AsyncMock(return_value=SYNTHETIC_LOGIN_DATA)
    api._session_state_data = MagicMock()
    api._session_state_data.login_stored_data = SYNTHETIC_LOGIN_DATA

    with patch(
        "custom_components.morphy_kettle.api.AmazonEchoApi", return_value=api
    ) as api_cls:
        client = _client(tmp_path)
        result = await client.async_login_interactive(
            "user@example.com", "secret-password", "123456"
        )

    kwargs = api_cls.call_args.kwargs
    assert kwargs["login_data"] is None
    assert kwargs["save_data"].callback is None
    api._session_state_data.country_specific_data.assert_not_called()
    api.login.login_mode_interactive.assert_awaited_once_with("123456")
    assert result["device_info"]["device_serial_number"] == "SYNTHETICSERIAL"
    assert "secret-password" not in str(result)
    assert "123456" not in str(result)


@pytest.mark.asyncio
async def test_stored_login_uses_saved_session(tmp_path: Path) -> None:
    api = MagicMock()
    api.login.login_mode_stored_data = AsyncMock(return_value=SYNTHETIC_LOGIN_DATA)
    api._session_state_data = MagicMock()
    api._session_state_data.login_stored_data = SYNTHETIC_LOGIN_DATA

    with patch(
        "custom_components.morphy_kettle.api.AmazonEchoApi", return_value=api
    ) as api_cls:
        client = _client(tmp_path, SYNTHETIC_LOGIN_DATA)
        await client.async_login_stored()

    assert client.is_authenticated
    assert api_cls.call_args.kwargs["login_data"]["device_info"]["device_serial_number"] == (
        "SYNTHETICSERIAL"
    )
    assert api_cls.call_args.kwargs["save_data"].callback is None
    api.login.login_mode_stored_data.assert_awaited_once()
    api._session_state_data.country_specific_data.assert_not_called()


@pytest.mark.asyncio
async def test_stored_login_without_session_raises(tmp_path: Path) -> None:
    client = _client(tmp_path)
    with pytest.raises(CannotAuthenticate):
        await client.async_login_stored()


def test_save_config_does_not_create_directories_or_dump_files(tmp_path: Path) -> None:
    save_path = tmp_path / "amazon-debug"
    client = MorphyKettleClient(
        session=MagicMock(),
        country="GB",
        save_path=save_path,
    )
    save_data = client._save_config()
    assert save_data.callback is None
    assert save_data.path == save_path
    assert not save_path.exists()


@pytest.mark.asyncio
async def test_discover_and_poll_use_graphql(tmp_path: Path) -> None:
    client = _client(tmp_path, SYNTHETIC_LOGIN_DATA)
    client._api = MagicMock()
    client._graphql = AsyncMock(  # type: ignore[method-assign]
        side_effect=[discovery_response(), features_response(wrapped=True)]
    )

    kettles = await client.async_discover_kettles()
    state = await client.async_get_state(ENDPOINT_ID)

    assert kettles[0].endpoint_id == ENDPOINT_ID
    assert state.status == "Off"
    assert client._graphql.await_count == 2


@pytest.mark.asyncio
async def test_set_mode_sends_verified_light_control_payload(tmp_path: Path) -> None:
    client = _client(tmp_path, SYNTHETIC_LOGIN_DATA)
    api = MagicMock()
    api._session_state_data.alexa_website_url = MagicMock()
    api._http_wrapper.session_request = AsyncMock(return_value=(None, MagicMock()))
    api._http_wrapper.response_to_json = AsyncMock(return_value=mutation_success())
    client._api = api

    await client.async_set_mode(ENDPOINT_ID, "21", "2")

    sent = api._http_wrapper.session_request.await_args.kwargs["input_data"]
    request = sent[0]["variables"]["setEndpointFeaturesInput"]["featureControlRequests"][0]
    assert request["endpointId"] == ENDPOINT_ID
    assert request["featureName"] == "mode"
    assert request["instance"] == "21"
    assert request["featureOperationName"] == "setMode"
    assert request["payload"] == {"mode": "2"}


@pytest.mark.asyncio
async def test_set_feature_raises_on_mutation_error(tmp_path: Path) -> None:
    client = _client(tmp_path, SYNTHETIC_LOGIN_DATA)
    api = MagicMock()
    api._session_state_data.alexa_website_url = MagicMock()
    api._http_wrapper.session_request = AsyncMock(return_value=(None, MagicMock()))
    api._http_wrapper.response_to_json = AsyncMock(
        return_value={
            "generatedArrayWrapper": [
                {
                    "data": {
                        "setEndpointFeatures": {
                            "featureControlResponses": [
                                {"code": "FAILED", "endpointId": ENDPOINT_ID}
                            ],
                            "errors": [],
                        }
                    }
                }
            ]
        }
    )
    client._api = api

    with pytest.raises(MorphyKettleError, match="FAILED"):
        await client.async_set_power(ENDPOINT_ID, True)
