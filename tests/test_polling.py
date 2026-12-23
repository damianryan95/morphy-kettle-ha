"""Tests for adaptive polling interval selection."""

from __future__ import annotations

from custom_components.morphy_kettle.const import (
    ACTIVE_SCAN_INTERVAL,
    DEFAULT_BOIL_SCAN_INTERVAL,
    DEFAULT_SCAN_INTERVAL,
    configured_boil_scan_interval,
    configured_scan_interval,
    polling_interval_for_state,
    polling_interval_for_status,
)


def test_configured_scan_interval_clamps_and_defaults() -> None:
    assert configured_scan_interval(None) == DEFAULT_SCAN_INTERVAL
    assert configured_scan_interval({}) == DEFAULT_SCAN_INTERVAL
    assert configured_scan_interval({"scan_interval": 15}) == 15
    assert configured_scan_interval({"scan_interval": 300}) == 300
    assert configured_scan_interval({"scan_interval": 5}) == 15
    assert configured_scan_interval({"scan_interval": 900}) == 300
    assert configured_scan_interval({"scan_interval": "nope"}) == DEFAULT_SCAN_INTERVAL


def test_configured_boil_scan_interval_clamps_and_defaults() -> None:
    assert configured_boil_scan_interval(None) == DEFAULT_BOIL_SCAN_INTERVAL
    assert configured_boil_scan_interval({}) == DEFAULT_BOIL_SCAN_INTERVAL
    assert configured_boil_scan_interval({"boil_scan_interval": 3}) == 3
    assert configured_boil_scan_interval({"boil_scan_interval": 30}) == 30
    assert configured_boil_scan_interval({"boil_scan_interval": 1}) == 3
    assert configured_boil_scan_interval({"boil_scan_interval": 90}) == 30
    assert (
        configured_boil_scan_interval({"boil_scan_interval": "nope"})
        == DEFAULT_BOIL_SCAN_INTERVAL
    )


def test_polling_interval_for_state_boil_keep_warm_and_idle() -> None:
    assert polling_interval_for_state("Off", True, 60) == DEFAULT_BOIL_SCAN_INTERVAL
    assert polling_interval_for_state("Heating", True, 60) == DEFAULT_BOIL_SCAN_INTERVAL
    assert polling_interval_for_state("Heating", False, 60) == DEFAULT_BOIL_SCAN_INTERVAL
    assert polling_interval_for_state("Keeping Warm", False, 60) == ACTIVE_SCAN_INTERVAL
    assert polling_interval_for_state("Off", False, 60) == 60
    assert polling_interval_for_state("Off", False, DEFAULT_SCAN_INTERVAL) == 60
    assert polling_interval_for_state(None, None, 90) == 90
    assert polling_interval_for_state("Low on Water", False, 90) == 90
    assert polling_interval_for_state("Keeping Warm", False, 45) == ACTIVE_SCAN_INTERVAL
    assert polling_interval_for_state("Off", True, 60, 8) == 8
    assert polling_interval_for_state("Heating", False, 60, 3) == 3


def test_polling_interval_for_status_stays_backwards_compatible() -> None:
    assert polling_interval_for_status(None, 60) == 60
    assert polling_interval_for_status("Off", 60) == 60
    assert polling_interval_for_status("Heating", 60) == DEFAULT_BOIL_SCAN_INTERVAL
    assert polling_interval_for_status("Keeping Warm", 45) == ACTIVE_SCAN_INTERVAL
    assert polling_interval_for_status("Low on Water", 90) == 90
