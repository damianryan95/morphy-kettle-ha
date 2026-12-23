"""Verify Amazon login uses a dedicated aiohttp session with a CookieJar."""

from __future__ import annotations

from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
COMPONENT = ROOT / "custom_components" / "morphy_kettle"


def _source(name: str) -> str:
    return (COMPONENT / name).read_text(encoding="utf-8")


def test_config_flow_creates_dedicated_clientsession() -> None:
    source = _source("config_flow.py")
    assert "async_create_clientsession" in source
    assert "async_get_clientsession" not in source
    assert "auto_cleanup=False" in source
    assert "session.detach()" in source


def test_setup_entry_creates_dedicated_clientsession() -> None:
    source = _source("__init__.py")
    assert "async_create_clientsession" in source
    assert "async_get_clientsession" not in source
    assert "async_reload" not in source


def test_control_platforms_send_one_feature_via_coordinator() -> None:
    switch_source = _source("switch.py")
    select_source = _source("select.py")
    assert "async_set_power" in switch_source
    assert "async_set_toggle" in switch_source
    assert "featureControlRequests" not in switch_source
    assert "async_set_mode" in select_source
    assert "featureControlRequests" not in select_source


def test_integration_never_uses_shared_clientsession() -> None:
    for path in COMPONENT.glob("*.py"):
        source = path.read_text(encoding="utf-8")
        assert "async_get_clientsession" not in source, path.name
