"""Constants for the Morphy Richards Alexa Kettle integration."""

from __future__ import annotations

from typing import Final

DOMAIN: Final = "morphy_kettle"

CONF_LOGIN_DATA: Final = "login_data"
CONF_COUNTRY: Final = "country"
CONF_ENDPOINT: Final = "endpoint"
CONF_OTP: Final = "otp"
CONF_SCAN_INTERVAL: Final = "scan_interval"

DEFAULT_COUNTRY: Final = "GB"
DEFAULT_SCAN_INTERVAL: Final = 60
MIN_SCAN_INTERVAL: Final = 15
MAX_SCAN_INTERVAL: Final = 300
ACTIVE_SCAN_INTERVAL: Final = 10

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

ACTIVE_STATUSES: Final[frozenset[str]] = frozenset(
    {STATUS_HEATING, STATUS_KEEPING_WARM}
)


def configured_scan_interval(options: dict[str, object] | None) -> int:
    """Return the configured idle polling interval in seconds."""
    raw = (options or {}).get(CONF_SCAN_INTERVAL, DEFAULT_SCAN_INTERVAL)
    if isinstance(raw, bool) or not isinstance(raw, int | float | str):
        return DEFAULT_SCAN_INTERVAL
    try:
        interval = int(raw)
    except (TypeError, ValueError):
        interval = DEFAULT_SCAN_INTERVAL
    return max(MIN_SCAN_INTERVAL, min(MAX_SCAN_INTERVAL, interval))


def polling_interval_for_status(status: str | None, idle_interval: int) -> int:
    """Return 10 s while heating or keeping warm, otherwise the idle interval."""
    if status in ACTIVE_STATUSES:
        return ACTIVE_SCAN_INTERVAL
    return idle_interval
