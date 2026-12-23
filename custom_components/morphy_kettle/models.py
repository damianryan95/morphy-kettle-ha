"""Dataclasses for Morphy Richards kettle endpoint metadata and state."""

from __future__ import annotations

from dataclasses import dataclass
from typing import Any

from .const import (
    DEFAULT_DEVICE_NAME,
    DEFAULT_MODEL,
    LIGHT_CONTROL_LABELS,
    MANUFACTURER_MORPHY,
    PRESET_CELSIUS_LABELS,
    PRESET_FAHRENHEIT_LABELS,
    PRESET_LABELS,
    STATUS_LABELS,
    TEMPERATURE_UNIT_LABELS,
    UNIT_CELSIUS_VALUE,
    UNIT_FAHRENHEIT_VALUE,
    WATER_LEVEL_LABELS,
)


@dataclass(frozen=True, slots=True)
class KettleEndpoint:
    """Discovered Alexa kettle endpoint metadata."""

    endpoint_id: str
    friendly_name: str
    manufacturer: str
    model: str
    software_version: str | None = None

    def as_dict(self) -> dict[str, str | None]:
        """Return a JSON-serialisable mapping for config-entry storage."""
        return {
            "endpoint_id": self.endpoint_id,
            "friendly_name": self.friendly_name,
            "manufacturer": self.manufacturer,
            "model": self.model,
            "software_version": self.software_version,
        }

    @classmethod
    def from_dict(cls, data: dict[str, Any]) -> KettleEndpoint:
        """Build endpoint metadata from stored config-entry data."""
        software_version = data.get("software_version")
        return cls(
            endpoint_id=str(data["endpoint_id"]),
            friendly_name=str(data.get("friendly_name") or DEFAULT_DEVICE_NAME),
            manufacturer=str(data.get("manufacturer") or MANUFACTURER_MORPHY),
            model=str(data.get("model") or DEFAULT_MODEL),
            software_version=str(software_version) if software_version else None,
        )


@dataclass(slots=True)
class KettleState:
    """Parsed runtime state of a Morphy Richards Halo Alexa Kettle."""

    endpoint_id: str
    connected: bool | None = None
    power_on: bool | None = None
    water_temperature: float | None = None
    water_level: str | None = None
    water_level_raw: str | None = None
    status: str | None = None
    status_raw: str | None = None
    preset: str | None = None
    preset_raw: str | None = None
    keep_warm: bool | None = None
    light_control: str | None = None
    light_control_raw: str | None = None
    temperature_unit: str | None = None
    temperature_unit_raw: str | None = None
    descale_countdown: float | None = None
    morphy: bool | None = None
    descale_reset: bool | None = None

    @property
    def is_celsius(self) -> bool:
        """Return True when the kettle is using Celsius."""
        if self.temperature_unit_raw == UNIT_FAHRENHEIT_VALUE:
            return False
        if self.temperature_unit_raw == UNIT_CELSIUS_VALUE:
            return True
        return self.temperature_unit != "Fahrenheit"

    @property
    def ha_temperature_unit(self) -> str:
        """Return the Home Assistant temperature unit string."""
        return "°C" if self.is_celsius else "°F"

    @property
    def preset_options(self) -> list[str]:
        """Return the six preset labels for the active temperature unit."""
        labels = PRESET_CELSIUS_LABELS if self.is_celsius else PRESET_FAHRENHEIT_LABELS
        return list(labels.values())

    def preset_value_for_option(self, option: str) -> str | None:
        """Map a preset label to the Alexa mode value."""
        labels = PRESET_CELSIUS_LABELS if self.is_celsius else PRESET_FAHRENHEIT_LABELS
        for value, label in labels.items():
            if label == option:
                return value
        for value, label in PRESET_LABELS.items():
            if label == option:
                return value
        return None


def label_for(mapping: dict[str, str], raw: str | None) -> str | None:
    """Return a friendly label for a raw mode value."""
    if raw is None:
        return None
    return mapping.get(raw, raw)


def apply_mode_labels(state: KettleState) -> None:
    """Fill friendly labels from raw mode values."""
    state.water_level = label_for(WATER_LEVEL_LABELS, state.water_level_raw)
    state.status = label_for(STATUS_LABELS, state.status_raw)
    state.preset = label_for(PRESET_LABELS, state.preset_raw)
    state.light_control = label_for(LIGHT_CONTROL_LABELS, state.light_control_raw)
    state.temperature_unit = label_for(
        TEMPERATURE_UNIT_LABELS, state.temperature_unit_raw
    )
