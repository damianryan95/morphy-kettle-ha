"""Constants for the Morphy Richards Alexa Kettle integration."""

from __future__ import annotations

from typing import Final

DOMAIN: Final = "morphy_kettle"

CONF_LOGIN_DATA: Final = "login_data"
CONF_COUNTRY: Final = "country"
CONF_ENDPOINT: Final = "endpoint"
CONF_OTP: Final = "otp"
CONF_SCAN_INTERVAL: Final = "scan_interval"
CONF_BOIL_SCAN_INTERVAL: Final = "boil_scan_interval"

DEFAULT_COUNTRY: Final = "GB"
DEFAULT_SCAN_INTERVAL: Final = 60
MIN_SCAN_INTERVAL: Final = 15
MAX_SCAN_INTERVAL: Final = 300
ACTIVE_SCAN_INTERVAL: Final = 15
DEFAULT_BOIL_SCAN_INTERVAL: Final = 5
MIN_BOIL_SCAN_INTERVAL: Final = 3
MAX_BOIL_SCAN_INTERVAL: Final = 30

MANUFACTURER_MORPHY: Final = "Morphy Richards"
CATEGORY_KETTLE: Final = "KETTLE"
DEFAULT_MODEL: Final = "A2IYH9HSBA9KDU"
DEFAULT_DEVICE_NAME: Final = "Morphy Richards Kettle"

# Amazon marketplace country code -> retail domain suffix.
COUNTRY_DOMAINS: Final[dict[str, str]] = {
    "AE": "ae",
    "AU": "com.au",
    "BR": "com.br",
    "CA": "ca",
    "DE": "de",
    "EG": "eg",
    "ES": "es",
    "FR": "fr",
    "GB": "co.uk",
    "IE": "co.uk",
    "IN": "in",
    "IT": "it",
    "JP": "co.jp",
    "MX": "com.mx",
    "NL": "nl",
    "PL": "pl",
    "SA": "sa",
    "SE": "se",
    "SG": "sg",
    "TR": "com.tr",
    "US": "com",
}

FEATURE_CONNECTIVITY: Final = "connectivity"
FEATURE_POWER: Final = "power"
FEATURE_RANGE: Final = "range"
FEATURE_MODE: Final = "mode"
FEATURE_TOGGLE: Final = "toggle"

INSTANCE_WATER_TEMPERATURE: Final = "11"
INSTANCE_STATUS: Final = "12"
INSTANCE_PRESET: Final = "13"
INSTANCE_KEEP_WARM: Final = "14"
INSTANCE_MORPHY: Final = "15"
INSTANCE_DESCALE_RESET: Final = "16"
INSTANCE_DESCALE_COUNTDOWN: Final = "17"
INSTANCE_WATER_LEVEL: Final = "19"
INSTANCE_TEMPERATURE_UNIT: Final = "20"
INSTANCE_LIGHT_CONTROL: Final = "21"

OP_TURN_ON: Final = "turnOn"
OP_TURN_OFF: Final = "turnOff"
OP_SET_MODE: Final = "setMode"

POWER_ON: Final = "ON"
POWER_OFF: Final = "OFF"
TOGGLE_ON: Final = "ON"
TOGGLE_OFF: Final = "OFF"
REACHABILITY_OK: Final = "OK"

UNIT_FAHRENHEIT_VALUE: Final = "1"
UNIT_CELSIUS_VALUE: Final = "2"

STATUS_OFF: Final = "Off"
STATUS_HEATING: Final = "Heating"
STATUS_KEEPING_WARM: Final = "Keeping Warm"
STATUS_LOW_ON_WATER: Final = "Low on Water"

WATER_LEVEL_LABELS: Final[dict[str, str]] = {
    "1": "Max",
    "2": "6 of 6",
    "3": "5 of 6",
    "4": "4 of 6",
    "5": "3 of 6",
    "6": "2 of 6",
    "7": "1 of 6",
    "8": "Min",
}

STATUS_LABELS: Final[dict[str, str]] = {
    "1": STATUS_OFF,
    "2": STATUS_HEATING,
    "3": STATUS_KEEPING_WARM,
    "4": STATUS_LOW_ON_WATER,
}

PRESET_CELSIUS_LABELS: Final[dict[str, str]] = {
    "1": "40 °C",
    "2": "60 °C",
    "3": "80 °C",
    "4": "85 °C",
    "5": "90 °C",
    "6": "100 °C",
}

PRESET_FAHRENHEIT_LABELS: Final[dict[str, str]] = {
    "7": "104 °F",
    "8": "140 °F",
    "9": "176 °F",
    "10": "185 °F",
    "11": "194 °F",
    "12": "212 °F",
}

PRESET_LABELS: Final[dict[str, str]] = {
    **PRESET_CELSIUS_LABELS,
    **PRESET_FAHRENHEIT_LABELS,
}

LIGHT_CONTROL_LABELS: Final[dict[str, str]] = {
    "1": "Breathing",
    "2": "On",
    "3": "Off",
}

TEMPERATURE_UNIT_LABELS: Final[dict[str, str]] = {
    UNIT_FAHRENHEIT_VALUE: "Fahrenheit",
    UNIT_CELSIUS_VALUE: "Celsius",
}


def _configured_interval(
    options: dict[str, object] | None,
    key: str,
    default: int,
    minimum: int,
    maximum: int,
) -> int:
    """Return a clamped polling interval from config-entry options."""
    raw = (options or {}).get(key, default)
    if isinstance(raw, bool) or not isinstance(raw, int | float | str):
        return default
    try:
        interval = int(raw)
    except (TypeError, ValueError):
        interval = default
    return max(minimum, min(maximum, interval))


def configured_scan_interval(options: dict[str, object] | None) -> int:
    """Return the configured idle polling interval in seconds."""
    return _configured_interval(
        options,
        CONF_SCAN_INTERVAL,
        DEFAULT_SCAN_INTERVAL,
        MIN_SCAN_INTERVAL,
        MAX_SCAN_INTERVAL,
    )


def configured_boil_scan_interval(options: dict[str, object] | None) -> int:
    """Return the configured boil polling interval in seconds."""
    return _configured_interval(
        options,
        CONF_BOIL_SCAN_INTERVAL,
        DEFAULT_BOIL_SCAN_INTERVAL,
        MIN_BOIL_SCAN_INTERVAL,
        MAX_BOIL_SCAN_INTERVAL,
    )


def polling_interval_for_state(
    status: str | None,
    power_on: bool | None,
    idle_interval: int,
    boil_interval: int = DEFAULT_BOIL_SCAN_INTERVAL,
) -> int:
    """Return the boil interval while boiling, 15 s while keeping warm, otherwise idle."""
    if power_on is True or status == STATUS_HEATING:
        return boil_interval
    if status == STATUS_KEEPING_WARM:
        return ACTIVE_SCAN_INTERVAL
    return idle_interval


def polling_interval_for_status(status: str | None, idle_interval: int) -> int:
    """Return the polling interval for a kettle status."""
    return polling_interval_for_state(status, None, idle_interval)
