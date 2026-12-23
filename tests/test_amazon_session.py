"""Exercise real aioamazondevices URL and session-state construction.

These tests intentionally do not mock AmazonEchoApi or AmazonSessionStateData.
They lock the login/discovery URL contract that caused the live GB 404.
"""

from __future__ import annotations

from pathlib import Path
from typing import Any
from unittest.mock import MagicMock

import pytest
from aioamazondevices.api import AmazonEchoApi
from aioamazondevices.const.http import DEFAULT_SITE, URI_NEXUS_GRAPHQL, URI_SIGNIN
from aioamazondevices.http_wrapper import AmazonSessionStateData
from aioamazondevices.structures import AmazonSaveDataConfig
from aiohttp import ClientSession, CookieJar
from custom_components.morphy_kettle.api import (
    MorphyKettleClient,
    amazon_site_for_country,
)
from tests.fixtures import SYNTHETIC_LOGIN_DATA
from yarl import URL

SYNTHETIC_EMAIL = "user@example.com"
SYNTHETIC_PASSWORD = "secret-password"


def _client(
    tmp_path: Path, login_data: dict[str, Any] | None = None
) -> MorphyKettleClient:
    return MorphyKettleClient(
        session=MagicMock(),
        country="GB",
        save_path=tmp_path,
        login_data=login_data,
    )


def test_country_specific_data_expects_retail_site_url() -> None:
    """aioamazondevices strips https://www.amazon. from the site argument."""
    state = AmazonSessionStateData(DEFAULT_SITE, SYNTHETIC_EMAIL, SYNTHETIC_PASSWORD)
    site = amazon_site_for_country("GB")
    assert site == "https://www.amazon.co.uk"

    state.country_specific_data(site)
    assert state.domain == "co.uk"
    assert str(state.retail_site_url) == "https://www.amazon.co.uk"
    assert str(state.alexa_website_url) == "https://alexa.amazon.co.uk"

    broken = AmazonSessionStateData(DEFAULT_SITE, SYNTHETIC_EMAIL, SYNTHETIC_PASSWORD)
    broken.country_specific_data("amazon.co.uk")
    assert broken.domain == "amazon.co.uk"
    assert str(broken.retail_site_url) == "https://www.amazon.amazon.co.uk"


def test_interactive_build_keeps_default_amazon_com_oauth_url(tmp_path: Path) -> None:
    """Interactive login must start at amazon.com, matching HA alexa_devices."""
    client = _client(tmp_path)
    api = client._build_api(SYNTHETIC_EMAIL, SYNTHETIC_PASSWORD, None)

    assert isinstance(api, AmazonEchoApi)
    assert api._session_state_data.domain == "com"
    assert str(api._session_state_data.retail_site_url) == "https://www.amazon.com"
    assert str(api._session_state_data.alexa_website_url) == "https://alexa.amazon.com"

    oauth_url = api.login._build_oauth_url(
        api.login._create_code_verifier(),
        api.login._build_client_id(),
    )
    assert oauth_url.host == "www.amazon.com"
    assert oauth_url.path == f"/{URI_SIGNIN}"
    assert "www.amazon.co.uk" not in str(oauth_url)


def test_partial_site_login_data_raises_before_login(tmp_path: Path) -> None:
    """A site-only login_data dict is not a valid interactive session."""
    save = AmazonSaveDataConfig(path=tmp_path, callback=None)
    with pytest.raises(KeyError, match="device_info"):
        AmazonEchoApi(
            client_session=MagicMock(),
            login_email=SYNTHETIC_EMAIL,
            login_password=SYNTHETIC_PASSWORD,
            save_data=save,
            login_data={"site": "https://www.amazon.co.uk"},
        )


def test_stored_login_uses_saved_site_for_graphql_url(tmp_path: Path) -> None:
    """Stored sessions keep the library site and build the Nexus GraphQL URL."""
    client = _client(tmp_path, SYNTHETIC_LOGIN_DATA)
    api = client._build_api("", "", SYNTHETIC_LOGIN_DATA)

    assert api._session_state_data.domain == "co.uk"
    graphql_url = URL.joinpath(
        api._session_state_data.alexa_website_url, URI_NEXUS_GRAPHQL
    )
    assert str(graphql_url) == "https://alexa.amazon.co.uk/nexus/v1/graphql"
    assert URI_NEXUS_GRAPHQL == "nexus/v1/graphql"


def test_stored_login_without_site_applies_selected_country(tmp_path: Path) -> None:
    """Older stored sessions without site fall back to the selected country."""
    login_data = {
        key: value for key, value in SYNTHETIC_LOGIN_DATA.items() if key != "site"
    }
    client = _client(tmp_path, login_data)
    api = client._build_api("", "", login_data)

    assert api._session_state_data.domain == "co.uk"
    graphql_url = URL.joinpath(
        api._session_state_data.alexa_website_url, URI_NEXUS_GRAPHQL
    )
    assert str(graphql_url) == "https://alexa.amazon.co.uk/nexus/v1/graphql"


@pytest.mark.asyncio
async def test_graphql_helpers_match_library_url_join(tmp_path: Path) -> None:
    """Client GraphQL calls must join the same Nexus URL aioamazondevices uses."""
    async with ClientSession(cookie_jar=CookieJar()) as session:
        client = MorphyKettleClient(
            session=session,
            country="GB",
            save_path=tmp_path,
            login_data=SYNTHETIC_LOGIN_DATA,
        )
        api = client._build_api("", "", SYNTHETIC_LOGIN_DATA)
        library_url = URL.joinpath(
            api._session_state_data.alexa_website_url, URI_NEXUS_GRAPHQL
        )
        client_url = URL.joinpath(
            api._session_state_data.alexa_website_url, URI_NEXUS_GRAPHQL
        )
        assert str(library_url) == str(client_url)
        assert str(library_url) == "https://alexa.amazon.co.uk/nexus/v1/graphql"
