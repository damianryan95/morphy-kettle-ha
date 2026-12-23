"""Synthetic Alexa GraphQL fixtures. No real account data."""

from __future__ import annotations

from typing import Any

ENDPOINT_ID = "amzn1.alexa.endpoint.00000000-0000-0000-0000-000000000001"
OTHER_ENDPOINT_ID = "amzn1.alexa.endpoint.00000000-0000-0000-0000-000000000002"
SPEAKER_ENDPOINT_ID = "amzn1.alexa.endpoint.00000000-0000-0000-0000-000000000099"


def kettle_endpoint(
    endpoint_id: str = ENDPOINT_ID,
    *,
    name: str = "Kitchen Kettle",
    manufacturer: str = "Morphy Richards",
    model: str = "A2IYH9HSBA9KDU",
    category: str = "KETTLE",
) -> dict[str, Any]:
    """Return a synthetic discovery endpoint."""
    return {
        "endpointId": endpoint_id,
        "friendlyNameObject": {"value": {"text": name}},
        "manufacturer": {"value": {"text": manufacturer}},
        "model": {"value": {"text": model}},
        "softwareVersion": {"value": {"text": "1.2.3"}},
        "displayCategories": {
            "primary": {"value": category},
            "all": [{"value": category}],
        },
    }


def speaker_endpoint() -> dict[str, Any]:
    """Return a non-kettle endpoint that discovery must ignore."""
    return {
        "endpointId": SPEAKER_ENDPOINT_ID,
        "friendlyNameObject": {"value": {"text": "Lounge Echo"}},
        "manufacturer": {"value": {"text": "Amazon"}},
        "model": {"value": {"text": "Echo"}},
        "displayCategories": {
            "primary": {"value": "SPEAKER"},
            "all": [{"value": "SPEAKER"}],
        },
    }


def discovery_response(
    endpoints: list[dict[str, Any]] | None = None, *, wrapped: bool = False
) -> dict[str, Any] | list[dict[str, Any]]:
    """Return a getDevicesBaseData payload."""
    payload = {
        "data": {
            "listEndpoints": {
                "endpoints": endpoints
                if endpoints is not None
                else [kettle_endpoint(), speaker_endpoint()]
            }
        }
    }
    if wrapped:
        return {"generatedArrayWrapper": [payload]}
    return payload


def _mode(instance: str, value: str) -> dict[str, Any]:
    return {
        "name": "mode",
        "instance": instance,
        "properties": [{"name": "mode", "modeValue": {"value": value}}],
    }


def _toggle(instance: str, value: str) -> dict[str, Any]:
    return {
        "name": "toggle",
        "instance": instance,
        "properties": [{"name": "toggleState", "toggleStateValue": value}],
    }


def _range(instance: str, value: float) -> dict[str, Any]:
    return {
        "name": "range",
        "instance": instance,
        "properties": [{"name": "rangeValue", "rangeValue": {"value": value}}],
    }


def kettle_features(
    *,
    unit: str = "2",
    preset: str = "6",
    status: str = "1",
    light: str = "3",
    temperature: float = 42.0,
    power: str = "OFF",
    keep_warm: str = "OFF",
) -> list[dict[str, Any]]:
    """Return the 12 verified Morphy Halo features."""
    return [
        {
            "name": "connectivity",
            "instance": None,
            "properties": [
                {"name": "reachability", "reachabilityStatusValue": "OK"}
            ],
        },
        {
            "name": "power",
            "instance": None,
            "properties": [{"name": "powerState", "powerStateValue": power}],
        },
        _range("11", temperature),
        _mode("19", "4"),
        _mode("12", status),
        _mode("13", preset),
        _toggle("14", keep_warm),
        _mode("21", light),
        _mode("20", unit),
        _range("17", 120.0),
        _toggle("15", "OFF"),
        _toggle("16", "OFF"),
    ]


def features_response(
    *,
    wrapped: bool = False,
    endpoint_id: str = ENDPOINT_ID,
    features: list[dict[str, Any]] | None = None,
    **feature_kwargs: Any,
) -> dict[str, Any]:
    """Return a getEndpointFeatures payload."""
    payload = {
        "data": {
            "listEndpoints": {
                "endpoints": [
                    {
                        "endpointId": endpoint_id,
                        "features": features
                        if features is not None
                        else kettle_features(**feature_kwargs),
                    }
                ]
            }
        }
    }
    if wrapped:
        return {"generatedArrayWrapper": [payload]}
    return payload


def mutation_success(*, wrapped: bool = True, instance: str | None = "21") -> dict[str, Any]:
    """Return a successful setEndpointFeatures payload."""
    payload = {
        "data": {
            "setEndpointFeatures": {
                "featureControlResponses": [
                    {
                        "endpointId": ENDPOINT_ID,
                        "featureName": "mode",
                        "instance": instance,
                        "featureOperationName": "setMode",
                        "code": "SUCCESS",
                    }
                ],
                "errors": [],
            }
        }
    }
    if wrapped:
        return {"generatedArrayWrapper": [payload]}
    return payload


def mutation_error(*, wrapped: bool = False) -> dict[str, Any]:
    """Return a failed setEndpointFeatures payload."""
    payload = {
        "data": {
            "setEndpointFeatures": {
                "featureControlResponses": [],
                "errors": [
                    {
                        "endpointId": ENDPOINT_ID,
                        "featureName": "power",
                        "featureOperationName": "turnOn",
                        "code": "FAILED",
                        "message": "Device unavailable",
                    }
                ],
            }
        }
    }
    if wrapped:
        return {"generatedArrayWrapper": [payload]}
    return payload


SYNTHETIC_LOGIN_DATA = {
    "access_token": "synthetic-access-token",
    "refresh_token": "synthetic-refresh-token",
    "device_info": {"device_serial_number": "SYNTHETICSERIAL"},
    "customer_info": {"user_id": "synthetic-user"},
    "site": "https://www.amazon.co.uk",
}
