"""Tests for mutation payload building and error handling."""

from __future__ import annotations

import pytest
from custom_components.morphy_kettle.api import (
    MorphyKettleError,
    build_mode_request,
    build_power_request,
    build_toggle_request,
    mutation_payload,
    parse_mutation_response,
)
from tests.fixtures import ENDPOINT_ID, mutation_error, mutation_success


def test_power_payload_has_no_instance_or_payload() -> None:
    request = build_power_request(ENDPOINT_ID, True)
    assert request == {
        "endpointId": ENDPOINT_ID,
        "featureName": "power",
        "featureOperationName": "turnOn",
    }
    assert build_power_request(ENDPOINT_ID, False)["featureOperationName"] == "turnOff"


def test_toggle_payloads_for_keep_warm_morphy_and_descale() -> None:
    keep_warm = build_toggle_request(ENDPOINT_ID, "14", True)
    morphy = build_toggle_request(ENDPOINT_ID, "15", False)
    descale = build_toggle_request(ENDPOINT_ID, "16", True)
    assert keep_warm["instance"] == "14"
    assert keep_warm["featureOperationName"] == "turnOn"
    assert "payload" not in keep_warm
    assert morphy["featureOperationName"] == "turnOff"
    assert descale["instance"] == "16"


def test_mode_payloads_for_preset_unit_and_light() -> None:
    preset = build_mode_request(ENDPOINT_ID, "13", "6")
    unit = build_mode_request(ENDPOINT_ID, "20", "2")
    light = build_mode_request(ENDPOINT_ID, "21", "2")
    assert preset["payload"] == {"mode": "6"}
    assert unit["instance"] == "20"
    assert light == {
        "endpointId": ENDPOINT_ID,
        "featureName": "mode",
        "featureOperationName": "setMode",
        "instance": "21",
        "payload": {"mode": "2"},
    }


def test_mutation_batch_is_one_item() -> None:
    request = build_mode_request(ENDPOINT_ID, "21", "2")
    batch = mutation_payload(request)
    assert len(batch) == 1
    assert batch[0]["operationName"] == "setEndpointFeatures"
    requests = batch[0]["variables"]["setEndpointFeaturesInput"][
        "featureControlRequests"
    ]
    assert requests == [request]


def test_parse_mutation_success_wrapper_and_plain() -> None:
    parse_mutation_response(mutation_success(wrapped=True))
    parse_mutation_response(mutation_success(wrapped=False))


def test_parse_mutation_errors_raise() -> None:
    with pytest.raises(MorphyKettleError, match="Device unavailable"):
        parse_mutation_response(mutation_error())
    with pytest.raises(MorphyKettleError, match="Device unavailable"):
        parse_mutation_response(mutation_error(wrapped=True))


def test_parse_mutation_non_success_code_raises() -> None:
    response = mutation_success(wrapped=False)
    response["data"]["setEndpointFeatures"]["featureControlResponses"][0]["code"] = (
        "FAILED"
    )
    with pytest.raises(MorphyKettleError, match="FAILED"):
        parse_mutation_response(response)


def test_parse_mutation_graphql_errors_raise() -> None:
    with pytest.raises(MorphyKettleError, match="boom"):
        parse_mutation_response({"errors": [{"message": "boom"}]})
