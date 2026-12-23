"""Config flow for the Morphy Richards Alexa Kettle."""

from __future__ import annotations

import logging
from collections.abc import Mapping
from pathlib import Path
from typing import Any

import voluptuous as vol
from homeassistant.config_entries import (
    ConfigFlow,
    ConfigFlowResult,
    OptionsFlow,
)
from homeassistant.const import CONF_PASSWORD, CONF_USERNAME
from homeassistant.core import callback
from homeassistant.helpers.aiohttp_client import async_create_clientsession
from homeassistant.helpers.selector import (
    NumberSelector,
    NumberSelectorConfig,
    NumberSelectorMode,
    SelectSelector,
    SelectSelectorConfig,
    SelectSelectorMode,
    TextSelector,
    TextSelectorConfig,
    TextSelectorType,
)
from homeassistant.helpers.storage import STORAGE_DIR

from .api import (
    CannotAuthenticate,
    CannotConnect,
    CannotRegisterDevice,
    CannotRetrieveData,
    MorphyKettleClient,
    MorphyKettleError,
)
from .const import (
    CONF_BOIL_SCAN_INTERVAL,
    CONF_COUNTRY,
    CONF_ENDPOINT,
    CONF_LOGIN_DATA,
    CONF_OTP,
    CONF_SCAN_INTERVAL,
    COUNTRY_DOMAINS,
    DEFAULT_COUNTRY,
    DOMAIN,
    MAX_BOIL_SCAN_INTERVAL,
    MAX_SCAN_INTERVAL,
    MIN_BOIL_SCAN_INTERVAL,
    MIN_SCAN_INTERVAL,
    configured_boil_scan_interval,
    configured_scan_interval,
)
from .coordinator import MorphyKettleConfigEntry
from .models import KettleEndpoint

_LOGGER = logging.getLogger(__name__)

COUNTRY_OPTIONS = [
    {"value": code, "label": f"{code} (amazon.{domain})"}
    for code, domain in sorted(COUNTRY_DOMAINS.items())
]


def _user_schema(defaults: Mapping[str, Any] | None = None) -> vol.Schema:
    defaults = defaults or {}
    return vol.Schema(
        {
            vol.Required(
                CONF_COUNTRY, default=defaults.get(CONF_COUNTRY, DEFAULT_COUNTRY)
            ): SelectSelector(
                SelectSelectorConfig(
                    options=COUNTRY_OPTIONS,
                    mode=SelectSelectorMode.DROPDOWN,
                )
            ),
            vol.Required(
                CONF_USERNAME, default=defaults.get(CONF_USERNAME, "")
            ): TextSelector(
                TextSelectorConfig(
                    type=TextSelectorType.EMAIL, autocomplete="username"
                )
            ),
            vol.Required(CONF_PASSWORD): TextSelector(
                TextSelectorConfig(
                    type=TextSelectorType.PASSWORD, autocomplete="current-password"
                )
            ),
            vol.Required(CONF_OTP): TextSelector(
                TextSelectorConfig(autocomplete="one-time-code")
            ),
        }
    )


def _reauth_schema() -> vol.Schema:
    return vol.Schema(
        {
            vol.Required(CONF_USERNAME): TextSelector(
                TextSelectorConfig(
                    type=TextSelectorType.EMAIL, autocomplete="username"
                )
            ),
            vol.Required(CONF_PASSWORD): TextSelector(
                TextSelectorConfig(
                    type=TextSelectorType.PASSWORD, autocomplete="current-password"
                )
            ),
            vol.Required(CONF_OTP): TextSelector(
                TextSelectorConfig(autocomplete="one-time-code")
            ),
        }
    )


class MorphyKettleConfigFlow(ConfigFlow, domain=DOMAIN):
    """Handle a config flow for Morphy Richards Alexa Kettle."""

    VERSION = 1

    def __init__(self) -> None:
        """Initialise flow state."""
        self._country = DEFAULT_COUNTRY
        self._login_data: dict[str, Any] = {}
        self._kettles: list[KettleEndpoint] = []
        self._setup_phase = "login"

    async def _async_login_and_discover(
        self, country: str, email: str, password: str, otp: str
    ) -> tuple[dict[str, Any], list[KettleEndpoint]]:
        # Amazon login stores session cookies on this dedicated CookieJar.
        session = async_create_clientsession(self.hass, auto_cleanup=False)
        try:
            client = MorphyKettleClient(
                session=session,
                country=country,
                save_path=Path(self.hass.config.path(STORAGE_DIR, DOMAIN)),
                login_data=None,
            )
            self._setup_phase = "login"
            login_data = await client.async_login_interactive(email, password, otp)
            self._setup_phase = "discovery"
            kettles = await client.async_discover_kettles()
            return login_data, kettles
        finally:
            session.detach()

    def _entry_data(
        self, country: str, login_data: dict[str, Any], kettle: KettleEndpoint
    ) -> dict[str, Any]:
        return {
            CONF_COUNTRY: country,
            CONF_LOGIN_DATA: login_data,
            CONF_ENDPOINT: kettle.as_dict(),
        }

    async def async_step_user(
        self, user_input: dict[str, Any] | None = None
    ) -> ConfigFlowResult:
        """Collect Amazon credentials and discover kettles."""
        errors: dict[str, str] = {}
        if user_input is not None:
            self._country = str(user_input[CONF_COUNTRY]).upper()
            try:
                self._login_data, self._kettles = await self._async_login_and_discover(
                    self._country,
                    user_input[CONF_USERNAME],
                    user_input[CONF_PASSWORD],
                    user_input[CONF_OTP],
                )
            except (CannotAuthenticate, CannotRegisterDevice) as err:
                _LOGGER.warning("Amazon sign-in failed during kettle setup: %s", err)
                errors["base"] = "invalid_auth"
            except CannotConnect as err:
                _LOGGER.warning(
                    "Could not connect to Amazon during kettle setup: %s", err
                )
                errors["base"] = "cannot_connect"
            except (CannotRetrieveData, MorphyKettleError) as err:
                _LOGGER.warning(
                    "Unable to retrieve kettle data from Amazon during %s: %s",
                    self._setup_phase,
                    err,
                )
                errors["base"] = "cannot_retrieve_data"
            else:
                if not self._kettles:
                    errors["base"] = "no_kettles"
                elif len(self._kettles) == 1:
                    return await self._async_create_kettle_entry(self._kettles[0])
                else:
                    return await self.async_step_select_kettle()

        return self.async_show_form(
            step_id="user",
            data_schema=_user_schema(user_input),
            errors=errors,
        )

    async def async_step_select_kettle(
        self, user_input: dict[str, Any] | None = None
    ) -> ConfigFlowResult:
        """Let the user pick which discovered kettle to add."""
        if user_input is not None:
            endpoint_id = user_input[CONF_ENDPOINT]
            kettle = next(
                item for item in self._kettles if item.endpoint_id == endpoint_id
            )
            return await self._async_create_kettle_entry(kettle)

        options = [
            {
                "value": kettle.endpoint_id,
                "label": f"{kettle.friendly_name} ({kettle.model or kettle.manufacturer})",
            }
            for kettle in self._kettles
        ]
        return self.async_show_form(
            step_id="select_kettle",
            data_schema=vol.Schema(
                {
                    vol.Required(CONF_ENDPOINT): SelectSelector(
                        SelectSelectorConfig(
                            options=options,
                            mode=SelectSelectorMode.DROPDOWN,
                        )
                    )
                }
            ),
        )

    async def _async_create_kettle_entry(
        self, kettle: KettleEndpoint
    ) -> ConfigFlowResult:
        await self.async_set_unique_id(kettle.endpoint_id)
        self._abort_if_unique_id_configured()
        return self.async_create_entry(
            title=kettle.friendly_name,
            data=self._entry_data(self._country, self._login_data, kettle),
        )

    async def async_step_reauth(
        self, entry_data: Mapping[str, Any]
    ) -> ConfigFlowResult:
        """Start reauthentication."""
        self._country = str(entry_data.get(CONF_COUNTRY) or DEFAULT_COUNTRY)
        return await self.async_step_reauth_confirm()

    async def async_step_reauth_confirm(
        self, user_input: dict[str, Any] | None = None
    ) -> ConfigFlowResult:
        """Collect fresh credentials and replace stored session data."""
        errors: dict[str, str] = {}
        reauth_entry = self._get_reauth_entry()

        if user_input is not None:
            try:
                login_data, kettles = await self._async_login_and_discover(
                    str(reauth_entry.data.get(CONF_COUNTRY) or DEFAULT_COUNTRY),
                    user_input[CONF_USERNAME],
                    user_input[CONF_PASSWORD],
                    user_input[CONF_OTP],
                )
            except (CannotAuthenticate, CannotRegisterDevice) as err:
                _LOGGER.warning(
                    "Amazon sign-in failed during kettle reauthentication: %s", err
                )
                errors["base"] = "invalid_auth"
            except CannotConnect as err:
                _LOGGER.warning(
                    "Could not connect to Amazon during kettle reauthentication: %s",
                    err,
                )
                errors["base"] = "cannot_connect"
            except (CannotRetrieveData, MorphyKettleError) as err:
                _LOGGER.warning(
                    "Unable to retrieve kettle data from Amazon during reauthentication %s: %s",
                    self._setup_phase,
                    err,
                )
                errors["base"] = "cannot_retrieve_data"
            else:
                stored_endpoint = KettleEndpoint.from_dict(
                    reauth_entry.data[CONF_ENDPOINT]
                )
                if kettles and not any(
                    item.endpoint_id == stored_endpoint.endpoint_id for item in kettles
                ):
                    errors["base"] = "kettle_missing"
                else:
                    return self.async_update_reload_and_abort(
                        reauth_entry,
                        data={
                            **reauth_entry.data,
                            CONF_LOGIN_DATA: login_data,
                        },
                    )

        return self.async_show_form(
            step_id="reauth_confirm",
            data_schema=_reauth_schema(),
            errors=errors,
        )

    @staticmethod
    @callback
    def async_get_options_flow(
        config_entry: MorphyKettleConfigEntry,
    ) -> MorphyKettleOptionsFlow:
        """Return the options flow."""
        return MorphyKettleOptionsFlow()


class MorphyKettleOptionsFlow(OptionsFlow):
    """Handle Morphy kettle options."""

    async def async_step_init(
        self, user_input: dict[str, Any] | None = None
    ) -> ConfigFlowResult:
        """Configure the idle and boil polling intervals."""
        if user_input is not None:
            interval = configured_scan_interval(user_input)
            boil_interval = configured_boil_scan_interval(user_input)
            return self.async_create_entry(
                title="",
                data={
                    CONF_SCAN_INTERVAL: interval,
                    CONF_BOIL_SCAN_INTERVAL: boil_interval,
                },
            )

        options = dict(self.config_entry.options)
        current = configured_scan_interval(options)
        current_boil = configured_boil_scan_interval(options)
        return self.async_show_form(
            step_id="init",
            data_schema=vol.Schema(
                {
                    vol.Required(CONF_SCAN_INTERVAL, default=current): NumberSelector(
                        NumberSelectorConfig(
                            min=MIN_SCAN_INTERVAL,
                            max=MAX_SCAN_INTERVAL,
                            step=1,
                            mode=NumberSelectorMode.BOX,
                            unit_of_measurement="s",
                        )
                    ),
                    vol.Required(
                        CONF_BOIL_SCAN_INTERVAL, default=current_boil
                    ): NumberSelector(
                        NumberSelectorConfig(
                            min=MIN_BOIL_SCAN_INTERVAL,
                            max=MAX_BOIL_SCAN_INTERVAL,
                            step=1,
                            mode=NumberSelectorMode.BOX,
                            unit_of_measurement="s",
                        )
                    ),
                }
            ),
        )
