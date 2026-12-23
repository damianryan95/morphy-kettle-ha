"""Tests for GraphQL envelope handling and kettle feature parsing."""

from __future__ import annotations

from custom_components.morphy_kettle.api import (
    MorphyKettleError,
    discover_kettles,
    parse_features_response,
    parse_kettle_features,
    unwrap_graphql_payload,
)
from tests.fixtures import (
    ENDPOINT_ID,
    OTHER_ENDPOINT_ID,
    discovery_response,
    features_response,
    kettle_endpoint,
    kettle_features,
    speaker_endpoint,
)


def test_unwrap_plain_payload() -> None:
    payload = {"data": {"ok": True}}
    assert unwrap_graphql_payload(payload) == payload


def test_unwrap_generated_array_wrapper() -> None:
    inner = {"data": {"ok": True}}
    assert unwrap_graphql_payload({"generatedArrayWrapper": [inner]}) == inner


def test_unwrap_plain_list() -> None:
    inner = {"data": {"ok": True}}
    assert unwrap_graphql_payload([inner]) == inner


def test_discover_kettles_from_plain_and_wrapped_responses() -> None:
    plain = discover_kettles(discovery_response())
    wrapped = discover_kettles(discovery_response(wrapped=True))
    assert [item.endpoint_id for item in plain] == [ENDPOINT_ID]
    assert [item.endpoint_id for item in wrapped] == [ENDPOINT_ID]
    assert plain[0].manufacturer == "Morphy Richards"
    assert plain[0].model == "A2IYH9HSBA9KDU"
    assert plain[0].friendly_name == "Kitchen Kettle"
    assert plain[0].software_version == "1.2.3"


def test_discover_matches_morphy_manufacturer_without_kettle_category() -> None:
    endpoint = kettle_endpoint(category="APPLIANCE")
    found = discover_kettles(discovery_response([endpoint, speaker_endpoint()]))
    assert len(found) == 1
    assert found[0].endpoint_id == ENDPOINT_ID


def test_discover_matches_kettle_category_without_morphy_name() -> None:
    endpoint = kettle_endpoint(manufacturer="Other Brand", category="KETTLE")
    found = discover_kettles(discovery_response([endpoint]))
    assert len(found) == 1


def test_parse_all_verified_features_plain_list() -> None:
    state = parse_features_response(features_response(), ENDPOINT_ID)
    assert state.connected is True
    assert state.power_on is False
    assert state.water_temperature == 42.0
    assert state.water_level == "4 of 6"
    assert state.status == "Off"
    assert state.preset == "100 °C"
    assert state.keep_warm is False
    assert state.light_control == "Off"
    assert state.temperature_unit == "Celsius"
    assert state.descale_countdown == 120.0
    assert state.morphy is False
    assert state.descale_reset is False
    assert state.ha_temperature_unit == "°C"
    assert state.preset_options == [
        "40 °C",
        "60 °C",
        "80 °C",
        "85 °C",
        "90 °C",
        "100 °C",
    ]


def test_parse_features_from_generated_array_wrapper() -> None:
    state = parse_features_response(
        features_response(wrapped=True, status="2", power="ON", light="2"),
        ENDPOINT_ID,
    )
    assert state.status == "Heating"
    assert state.power_on is True
    assert state.light_control == "On"


def test_parse_fahrenheit_temperature_and_presets() -> None:
    state = parse_features_response(
        features_response(unit="1", preset="12", temperature=176.0),
        ENDPOINT_ID,
    )
    assert state.temperature_unit == "Fahrenheit"
    assert state.ha_temperature_unit == "°F"
    assert state.preset == "212 °F"
    assert state.preset_options == [
        "104 °F",
        "140 °F",
        "176 °F",
        "185 °F",
        "194 °F",
        "212 °F",
    ]
    assert state.preset_value_for_option("176 °F") == "9"
    assert state.water_temperature == 176.0


def test_parse_celsius_preset_mapping() -> None:
    state = parse_kettle_features(ENDPOINT_ID, kettle_features(unit="2", preset="1"))
    assert state.preset == "40 °C"
    assert state.preset_value_for_option("85 °C") == "4"


def test_missing_and_partial_properties_do_not_crash() -> None:
    features = [
        {"name": "connectivity", "instance": None, "properties": []},
        {"name": "power", "instance": None},
        {
            "name": "range",
            "instance": "11",
            "properties": [{"name": "rangeValue"}],
        },
        {"name": "mode", "instance": "12", "properties": [{"name": "mode"}]},
        {"name": "toggle", "instance": "14", "properties": None},
        "not-a-feature",
    ]
    state = parse_kettle_features(ENDPOINT_ID, features)
    assert state.connected is None
    assert state.power_on is None
    assert state.water_temperature is None
    assert state.status is None
    assert state.keep_warm is None
    assert state.preset_options[0] == "40 °C"


def test_parse_features_missing_endpoint_raises() -> None:
    response = features_response(endpoint_id=OTHER_ENDPOINT_ID)
    # A single unmatched endpoint is still parsed as a fallback.
    state = parse_features_response(response, ENDPOINT_ID)
    assert state.endpoint_id == ENDPOINT_ID

    empty = {"data": {"listEndpoints": {"endpoints": []}}}
    try:
        parse_features_response(empty, ENDPOINT_ID)
    except MorphyKettleError as err:
        assert "No feature data" in str(err)
    else:
        raise AssertionError("expected MorphyKettleError")
