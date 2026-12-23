"""Amazon Alexa GraphQL client for the Morphy Richards Halo kettle."""

from __future__ import annotations

import logging
from collections.abc import Callable, Coroutine, Mapping
from copy import deepcopy
from http import HTTPMethod
from pathlib import Path
from typing import Any

from aioamazondevices.api import AmazonEchoApi
from aioamazondevices.const.http import ARRAY_WRAPPER, REQUEST_AGENT, URI_NEXUS_GRAPHQL
from aioamazondevices.const.queries import (
    MUTATION_SET_ENDPOINT_FEATURES,
    QUERY_DEVICE_DATA,
    QUERY_DEVICE_FEATURES,
)
from aioamazondevices.exceptions import (
    CannotAuthenticate,
    CannotConnect,
    CannotRegisterDevice,
    CannotRetrieveData,
)
from aioamazondevices.structures import AmazonSaveDataConfig
from aiohttp import ClientSession
from yarl import URL

from .const import (
    CATEGORY_KETTLE,
    COUNTRY_DOMAINS,
    DEFAULT_COUNTRY,
    FEATURE_CONNECTIVITY,
    FEATURE_MODE,
    FEATURE_POWER,
    FEATURE_RANGE,
    FEATURE_TOGGLE,
    INSTANCE_DESCALE_COUNTDOWN,
    INSTANCE_DESCALE_RESET,
    INSTANCE_KEEP_WARM,
    INSTANCE_LIGHT_CONTROL,
    INSTANCE_MORPHY,
    INSTANCE_PRESET,
    INSTANCE_STATUS,
    INSTANCE_TEMPERATURE_UNIT,
    INSTANCE_WATER_LEVEL,
    INSTANCE_WATER_TEMPERATURE,
    MANUFACTURER_MORPHY,
    OP_SET_MODE,
    OP_TURN_OFF,
    OP_TURN_ON,
    POWER_ON,
    REACHABILITY_OK,
    TOGGLE_ON,
)
from .models import KettleEndpoint, KettleState, apply_mode_labels

_LOGGER = logging.getLogger(__name__)

LoginData = dict[str, Any]
SaveCallback = Callable[[Path, str, str, str], Coroutine[Any, Any, None]]


class MorphyKettleError(Exception):
    """Raised when a kettle GraphQL operation fails."""


def amazon_site_for_country(country: str) -> str:
    """Return the Amazon retail site URL for a country code."""
    domain = COUNTRY_DOMAINS.get(country.upper(), COUNTRY_DOMAINS[DEFAULT_COUNTRY])
    return f"https://www.amazon.{domain}"


def unwrap_graphql_payload(response: Any) -> Any:
    """Unwrap a plain GraphQL object or a generatedArrayWrapper envelope."""
    if isinstance(response, list):
        if not response:
            raise MorphyKettleError("Amazon returned an empty GraphQL response")
        response = response[0]
    if isinstance(response, dict) and ARRAY_WRAPPER in response:
        wrapped = response[ARRAY_WRAPPER]
        if not wrapped:
            raise MorphyKettleError("Amazon returned an empty GraphQL wrapper")
        response = wrapped[0]
    return response


def _graphql_error_messages(payload: Mapping[str, Any]) -> list[str]:
    errors = payload.get("errors")
    if not errors:
        return []
    messages: list[str] = []
    for error in errors:
        if isinstance(error, dict):
            messages.append(str(error.get("message") or error.get("code") or error))
        else:
            messages.append(str(error))
    return messages


def endpoints_from_response(response: Any) -> list[dict[str, Any]]:
    """Extract listEndpoints.endpoints from a discovery or features response."""
    payload = unwrap_graphql_payload(response)
    if not isinstance(payload, dict):
        raise MorphyKettleError("Unexpected GraphQL response shape from Amazon")
    if messages := _graphql_error_messages(payload):
        raise MorphyKettleError(f"Amazon GraphQL errors: {'; '.join(messages)}")
    try:
        endpoints = payload["data"]["listEndpoints"]["endpoints"]
    except (KeyError, TypeError) as exc:
        raise MorphyKettleError("Unexpected discovery response from Amazon") from exc
    if not isinstance(endpoints, list):
        raise MorphyKettleError("Amazon returned no endpoint list")
    return [endpoint for endpoint in endpoints if isinstance(endpoint, dict)]


def _text_value(endpoint: Mapping[str, Any], key: str) -> str:
    value = ((endpoint.get(key) or {}).get("value") or {}).get("text")
    return value if isinstance(value, str) else ""


def _category_values(endpoint: Mapping[str, Any]) -> list[str]:
    categories = endpoint.get("displayCategories") or {}
    values: list[str] = []
    for group in ("primary", "all"):
        items = categories.get(group) or []
        if isinstance(items, dict):
            items = [items]
        if not isinstance(items, list):
            continue
        for item in items:
            raw = item.get("value") if isinstance(item, dict) else item
            if isinstance(raw, str) and raw not in values:
                values.append(raw)
    return values


def is_kettle_endpoint(endpoint: Mapping[str, Any]) -> bool:
    """Return True if the endpoint looks like a Morphy / kettle device."""
    categories = _category_values(endpoint)
    if CATEGORY_KETTLE in categories:
        return True
    manufacturer = _text_value(endpoint, "manufacturer")
    return MANUFACTURER_MORPHY.lower() in manufacturer.lower()


def parse_endpoint_metadata(endpoint: Mapping[str, Any]) -> KettleEndpoint | None:
    """Parse discovery metadata for a kettle endpoint."""
    endpoint_id = endpoint.get("endpointId") or endpoint.get("id")
    if not isinstance(endpoint_id, str) or not endpoint_id:
        return None
    software_version = _text_value(endpoint, "softwareVersion") or None
    return KettleEndpoint(
        endpoint_id=endpoint_id,
        friendly_name=_text_value(endpoint, "friendlyNameObject") or "Kettle",
        manufacturer=_text_value(endpoint, "manufacturer") or MANUFACTURER_MORPHY,
        model=_text_value(endpoint, "model") or "",
        software_version=software_version,
    )


def discover_kettles(response: Any) -> list[KettleEndpoint]:
    """Return kettle endpoints from a getDevicesBaseData response."""
    kettles: list[KettleEndpoint] = []
    for endpoint in endpoints_from_response(response):
        if not is_kettle_endpoint(endpoint):
            continue
        metadata = parse_endpoint_metadata(endpoint)
        if metadata is not None:
            kettles.append(metadata)
    return kettles


def _property_map(feature: Mapping[str, Any]) -> dict[str, dict[str, Any]]:
    properties = feature.get("properties") or []
    mapped: dict[str, dict[str, Any]] = {}
    if not isinstance(properties, list):
        return mapped
    for prop in properties:
        if isinstance(prop, dict) and isinstance(prop.get("name"), str):
            mapped[prop["name"]] = prop
    return mapped


def _as_bool_on_off(value: Any, on_token: str) -> bool | None:
    if not isinstance(value, str):
        return None
    return value.upper() == on_token


def _as_float(value: Any) -> float | None:
    if isinstance(value, bool) or value is None:
        return None
    if isinstance(value, int | float):
        return float(value)
    if isinstance(value, str):
        try:
            return float(value)
        except ValueError:
            return None
    return None


def _mode_raw(prop: Mapping[str, Any] | None) -> str | None:
    if not prop:
        return None
    mode_value = prop.get("modeValue")
    if isinstance(mode_value, dict):
        raw = mode_value.get("value")
        return str(raw) if raw is not None else None
    if isinstance(mode_value, str):
        return mode_value
    return None


def parse_kettle_features(endpoint_id: str, features: Any) -> KettleState:
    """Parse the 12 verified kettle features into a KettleState."""
    state = KettleState(endpoint_id=endpoint_id)
    if not isinstance(features, list):
        apply_mode_labels(state)
        return state

    for feature in features:
        if not isinstance(feature, dict):
            continue
        name = feature.get("name")
        instance = feature.get("instance")
        instance_key = str(instance) if instance is not None else None
        props = _property_map(feature)

        if name == FEATURE_CONNECTIVITY and instance_key is None:
            reachability = (props.get("reachability") or {}).get(
                "reachabilityStatusValue"
            )
            if isinstance(reachability, str):
                state.connected = reachability.upper() == REACHABILITY_OK
        elif name == FEATURE_POWER and instance_key is None:
            state.power_on = _as_bool_on_off(
                (props.get("powerState") or {}).get("powerStateValue"), POWER_ON
            )
        elif name == FEATURE_RANGE and instance_key == INSTANCE_WATER_TEMPERATURE:
            range_value = (props.get("rangeValue") or {}).get("rangeValue") or {}
            raw = range_value.get("value") if isinstance(range_value, dict) else None
            state.water_temperature = _as_float(raw)
        elif name == FEATURE_RANGE and instance_key == INSTANCE_DESCALE_COUNTDOWN:
            range_value = (props.get("rangeValue") or {}).get("rangeValue") or {}
            raw = range_value.get("value") if isinstance(range_value, dict) else None
            state.descale_countdown = _as_float(raw)
        elif name == FEATURE_MODE and instance_key == INSTANCE_WATER_LEVEL:
            state.water_level_raw = _mode_raw(props.get("mode"))
        elif name == FEATURE_MODE and instance_key == INSTANCE_STATUS:
            state.status_raw = _mode_raw(props.get("mode"))
        elif name == FEATURE_MODE and instance_key == INSTANCE_PRESET:
            state.preset_raw = _mode_raw(props.get("mode"))
        elif name == FEATURE_MODE and instance_key == INSTANCE_LIGHT_CONTROL:
            state.light_control_raw = _mode_raw(props.get("mode"))
        elif name == FEATURE_MODE and instance_key == INSTANCE_TEMPERATURE_UNIT:
            state.temperature_unit_raw = _mode_raw(props.get("mode"))
        elif name == FEATURE_TOGGLE and instance_key == INSTANCE_KEEP_WARM:
            state.keep_warm = _as_bool_on_off(
                (props.get("toggleState") or {}).get("toggleStateValue"), TOGGLE_ON
            )
        elif name == FEATURE_TOGGLE and instance_key == INSTANCE_MORPHY:
            state.morphy = _as_bool_on_off(
                (props.get("toggleState") or {}).get("toggleStateValue"), TOGGLE_ON
            )
        elif name == FEATURE_TOGGLE and instance_key == INSTANCE_DESCALE_RESET:
            state.descale_reset = _as_bool_on_off(
                (props.get("toggleState") or {}).get("toggleStateValue"), TOGGLE_ON
            )

    apply_mode_labels(state)
    return state


def parse_features_response(response: Any, endpoint_id: str) -> KettleState:
    """Parse a getEndpointFeatures response for one kettle endpoint."""
    endpoints = endpoints_from_response(response)
    for endpoint in endpoints:
        found_id = endpoint.get("endpointId") or endpoint.get("id")
        if found_id == endpoint_id:
            return parse_kettle_features(endpoint_id, endpoint.get("features"))
    if len(endpoints) == 1:
        return parse_kettle_features(endpoint_id, endpoints[0].get("features"))
    raise MorphyKettleError(f"No feature data returned for endpoint {endpoint_id}")


def build_feature_request(
    endpoint_id: str,
    feature_name: str,
    operation_name: str,
    *,
    instance: str | None = None,
    payload: dict[str, Any] | None = None,
) -> dict[str, Any]:
    """Build one setEndpointFeatures featureControlRequests item."""
    request: dict[str, Any] = {
        "endpointId": endpoint_id,
        "featureName": feature_name,
        "featureOperationName": operation_name,
    }
    if instance is not None:
        request["instance"] = instance
    if payload is not None:
        request["payload"] = payload
    return request


def build_power_request(endpoint_id: str, turn_on: bool) -> dict[str, Any]:
    """Build a power turnOn/turnOff mutation request."""
    return build_feature_request(
        endpoint_id,
        FEATURE_POWER,
        OP_TURN_ON if turn_on else OP_TURN_OFF,
    )


def build_toggle_request(
    endpoint_id: str, instance: str, turn_on: bool
) -> dict[str, Any]:
    """Build a toggle turnOn/turnOff mutation request."""
    return build_feature_request(
        endpoint_id,
        FEATURE_TOGGLE,
        OP_TURN_ON if turn_on else OP_TURN_OFF,
        instance=instance,
    )


def build_mode_request(
    endpoint_id: str, instance: str, mode: str
) -> dict[str, Any]:
    """Build a mode setMode mutation request."""
    return build_feature_request(
        endpoint_id,
        FEATURE_MODE,
        OP_SET_MODE,
        instance=instance,
        payload={"mode": str(mode)},
    )


def parse_mutation_response(response: Any) -> None:
    """Raise MorphyKettleError unless the mutation succeeded."""
    payload = unwrap_graphql_payload(response)
    if not isinstance(payload, dict):
        raise MorphyKettleError("Unexpected mutation response shape from Amazon")
    if messages := _graphql_error_messages(payload):
        raise MorphyKettleError(f"Amazon GraphQL errors: {'; '.join(messages)}")
    try:
        result = payload["data"]["setEndpointFeatures"]
    except (KeyError, TypeError) as exc:
        raise MorphyKettleError("Unexpected mutation response from Amazon") from exc
    if not isinstance(result, dict):
        raise MorphyKettleError("Unexpected mutation result from Amazon")

    failures = result.get("errors") or []
    if failures:
        messages = []
        for failure in failures:
            if isinstance(failure, dict):
                messages.append(
                    f"{failure.get('code', 'Unknown code')}: "
                    f"{failure.get('message', 'no message')}"
                )
            else:
                messages.append(str(failure))
        raise MorphyKettleError(f"Kettle control failed: {'; '.join(messages)}")

    responses = result.get("featureControlResponses") or []
    if not responses:
        raise MorphyKettleError("Amazon returned no feature control response")
    for item in responses:
        if not isinstance(item, dict):
            raise MorphyKettleError("Malformed feature control response")
        code = item.get("code")
        if code != "SUCCESS":
            raise MorphyKettleError(f"Kettle control failed with code {code}")


def mutation_payload(request: dict[str, Any]) -> list[dict[str, Any]]:
    """Return the one-item GraphQL batch used by setEndpointFeatures."""
    return [
        {
            "operationName": "setEndpointFeatures",
            "variables": {
                "setEndpointFeaturesInput": {"featureControlRequests": [request]}
            },
            "query": MUTATION_SET_ENDPOINT_FEATURES,
        }
    ]


class MorphyKettleClient:
    """Authenticated Alexa client for kettle discovery, polling, and control."""

    def __init__(
        self,
        session: ClientSession,
        country: str,
        save_path: Path,
        login_data: LoginData | None = None,
        save_callback: SaveCallback | None = None,
    ) -> None:
        """Initialise the client. Interactive login uses login_data=None."""
        self._session = session
        self._country = country.upper()
        self._save_path = save_path
        self._save_callback = save_callback
        self._login_data = deepcopy(login_data) if login_data else None
        self._api: AmazonEchoApi | None = None

    @property
    def is_authenticated(self) -> bool:
        """Return True when a live Amazon API session is available."""
        return self._api is not None

    @property
    def login_data(self) -> LoginData | None:
        """Return the current stored Amazon session dict."""
        if self._api is not None:
            stored = self._api._session_state_data.login_stored_data
            if stored:
                self._login_data = deepcopy(stored)
        return deepcopy(self._login_data) if self._login_data else None

    def _save_config(self) -> AmazonSaveDataConfig:
        return AmazonSaveDataConfig(
            path=self._save_path,
            callback=self._save_callback,
        )

    def _apply_country(self, api: AmazonEchoApi) -> None:
        # country_specific_data() strips the "https://www.amazon." prefix, so
        # the argument must be the retail site URL, e.g. https://www.amazon.co.uk.
        api._session_state_data.country_specific_data(
            amazon_site_for_country(self._country)
        )

    def _build_api(
        self,
        email: str,
        password: str,
        login_data: LoginData | None,
    ) -> AmazonEchoApi:
        # Fresh interactive login MUST pass login_data=None. A partial dict
        # missing device_info raises KeyError in AmazonLogin._serial_number().
        # Do not call country_specific_data() before interactive login:
        # aioamazondevices starts OAuth at DEFAULT_SITE (amazon.com) and then
        # detects the account domain. Forcing amazon.co.uk first makes
        # GET /ap/signin return HTTP 404, which surfaces as
        # CannotRetrieveData("Request failed: Not Found").
        api = AmazonEchoApi(
            client_session=self._session,
            login_email=email,
            login_password=password,
            save_data=self._save_config(),
            login_data=login_data,
        )
        if login_data is not None and not login_data.get("site"):
            self._apply_country(api)
        return api

    async def async_login_interactive(
        self, email: str, password: str, otp_code: str
    ) -> LoginData:
        """Sign in with email, password, and OTP. Does not persist secrets."""
        api = self._build_api(email, password, None)
        try:
            login_data = await api.login.login_mode_interactive(otp_code)
        except (CannotAuthenticate, CannotRegisterDevice):
            raise
        except CannotConnect:
            raise
        self._api = api
        self._login_data = deepcopy(login_data)
        return deepcopy(login_data)

    async def async_login_stored(self) -> LoginData:
        """Resume a session from stored login data."""
        if not self._login_data:
            raise CannotAuthenticate("No stored Amazon session is available")
        api = self._build_api("", "", self._login_data)
        login_data = await api.login.login_mode_stored_data()
        self._api = api
        self._login_data = deepcopy(login_data)
        return deepcopy(login_data)

    def _require_api(self) -> AmazonEchoApi:
        if self._api is None:
            raise CannotAuthenticate("Amazon session is not authenticated")
        return self._api

    async def _graphql(
        self,
        operation_name: str,
        query: str,
        variables: dict[str, Any] | None = None,
        *,
        batch: bool = False,
    ) -> Any:
        api = self._require_api()
        body: dict[str, Any] = {"operationName": operation_name, "query": query}
        if variables is not None:
            body["variables"] = variables
        payload: Any = [body] if batch else body
        _, raw_resp = await api._http_wrapper.session_request(
            method=HTTPMethod.POST,
            url=URL.joinpath(
                api._session_state_data.alexa_website_url, URI_NEXUS_GRAPHQL
            ),
            input_data=payload,
            json_data=True,
            extended_headers={"User-Agent": REQUEST_AGENT["Amazon"]},
        )
        return await api._http_wrapper.response_to_json(raw_resp, operation_name)

    async def async_discover_kettles(self) -> list[KettleEndpoint]:
        """Discover Morphy / KETTLE endpoints on the signed-in account."""
        response = await self._graphql("getDevicesBaseData", QUERY_DEVICE_DATA)
        return discover_kettles(response)

    async def async_get_state(self, endpoint_id: str) -> KettleState:
        """Poll features for one kettle endpoint."""
        response = await self._graphql(
            "getEndpointFeatures",
            QUERY_DEVICE_FEATURES,
            {"endpointIds": [endpoint_id]},
            batch=True,
        )
        return parse_features_response(response, endpoint_id)

    async def async_set_feature(self, request: dict[str, Any]) -> None:
        """Send a one-item setEndpointFeatures mutation."""
        api = self._require_api()
        _, raw_resp = await api._http_wrapper.session_request(
            method=HTTPMethod.POST,
            url=URL.joinpath(
                api._session_state_data.alexa_website_url, URI_NEXUS_GRAPHQL
            ),
            input_data=mutation_payload(request),
            json_data=True,
            extended_headers={"User-Agent": REQUEST_AGENT["Amazon"]},
        )
        response = await api._http_wrapper.response_to_json(
            raw_resp, "setEndpointFeatures"
        )
        parse_mutation_response(response)

    async def async_set_power(self, endpoint_id: str, turn_on: bool) -> None:
        """Turn kettle power on or off."""
        await self.async_set_feature(build_power_request(endpoint_id, turn_on))

    async def async_set_toggle(
        self, endpoint_id: str, instance: str, turn_on: bool
    ) -> None:
        """Turn a kettle toggle on or off."""
        await self.async_set_feature(
            build_toggle_request(endpoint_id, instance, turn_on)
        )

    async def async_set_mode(
        self, endpoint_id: str, instance: str, mode: str
    ) -> None:
        """Set a kettle mode instance."""
        await self.async_set_feature(build_mode_request(endpoint_id, instance, mode))


__all__ = [
    "CannotAuthenticate",
    "CannotConnect",
    "CannotRegisterDevice",
    "CannotRetrieveData",
    "MorphyKettleClient",
    "MorphyKettleError",
    "amazon_site_for_country",
    "build_mode_request",
    "build_power_request",
    "build_toggle_request",
    "discover_kettles",
    "mutation_payload",
    "parse_features_response",
    "parse_kettle_features",
    "parse_mutation_response",
    "unwrap_graphql_payload",
]
