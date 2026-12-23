"""Tests for adaptive polling interval selection."""

from __future__ import annotations

from custom_components.morphy_kettle.const import (
    ACTIVE_SCAN_INTERVAL,
    DEFAULT_SCAN_INTERVAL,
    configured_scan_interval,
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


def test_adaptive_polling_switches_while_heating_or_keeping_warm() -> None:
    assert polling_interval_for_status(None, 60) == 60
    assert polling_interval_for_status("Off", 60) == 60
    assert polling_interval_for_status("Heating", 60) == ACTIVE_SCAN_INTERVAL
    assert polling_interval_for_status("Keeping Warm", 45) == ACTIVE_SCAN_INTERVAL
    assert polling_interval_for_status("Low on Water", 90) == 90
