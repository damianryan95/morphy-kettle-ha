"""Validate HACS, manifest, and translation JSON files."""

from __future__ import annotations

import json
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
COMPONENT = ROOT / "custom_components" / "morphy_kettle"


def _load(path: Path) -> dict:
    with path.open(encoding="utf-8") as handle:
        data = json.load(handle)
    assert isinstance(data, dict)
    return data


def test_hacs_json() -> None:
    data = _load(ROOT / "hacs.json")
    assert data["name"] == "Morphy Richards Alexa Kettle"


def test_manifest_json() -> None:
    data = _load(COMPONENT / "manifest.json")
    assert data["domain"] == "morphy_kettle"
    assert data["name"] == "Morphy Richards Alexa Kettle"
    assert data["version"] == "0.1.0"
    assert data["config_flow"] is True
    assert data["iot_class"] == "cloud_polling"
    assert data["requirements"] == ["aioamazondevices>=18.4.1"]
    assert data["codeowners"] == ["@damianryan95"]
    assert data["documentation"] == "https://github.com/damianryan95/morphy-kettle-ha"
    assert data["issue_tracker"] == "https://github.com/damianryan95/morphy-kettle-ha"


def test_strings_and_english_translations_match() -> None:
    strings = _load(COMPONENT / "strings.json")
    english = _load(COMPONENT / "translations" / "en.json")
    assert strings == english
    assert "config" in strings
    assert "entity" in strings
