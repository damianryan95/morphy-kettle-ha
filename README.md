# Morphy Richards Alexa Kettle

Home Assistant custom integration for the Morphy Richards Halo 1.5L Alexa Kettle (`Morphy Richards`, model `A2IYH9HSBA9KDU`). The kettle has no local API, so this integration talks to Amazon's Alexa Smart Home GraphQL API through [`aioamazondevices`](https://github.com/chemelli74/aioamazondevices).

## Installation (HACS custom repository)

1. In HACS, open **Integrations**.
2. Open the three-dot menu and choose **Custom repositories**.
3. Add `https://github.com/damianryan95/morphy-kettle-ha` with category **Integration**.
4. Install **Morphy Richards Alexa Kettle**.
5. Restart Home Assistant.

Manual install: copy `custom_components/morphy_kettle` into your Home Assistant `config/custom_components/` directory and restart.

On Home Assistant 2026.3 and newer, the integration ships local brand icons in `custom_components/morphy_kettle/brand/` (`icon.png`, `icon@2x.png`, `dark_icon.png`, and `dark_icon@2x.png`).

## Setup

1. Go to **Settings → Devices & services → Add integration**.
2. Search for **Morphy Richards Alexa Kettle**.
3. Choose your Amazon country, then enter the Amazon email, password, and authenticator app code for the account that owns the kettle.
4. If more than one kettle is found, select the Halo kettle.

The password and one-time code are used only for that sign-in. Home Assistant stores the Amazon session (`login_data`), the country code, and the selected kettle endpoint metadata.

If Amazon later rejects the stored session, Home Assistant starts a reauthentication flow.

## Entities

| Platform | Entity | Source | Notes |
| --- | --- | --- | --- |
| `switch` | Boil | `power` | Turns the kettle on or off |
| `switch` | Keep Warm | `toggle` instance `14` | |
| `switch` | Morphy | `toggle` instance `15` | Configuration |
| `switch` | Descale Reset | `toggle` instance `16` | Configuration, disabled by default |
| `select` | Target Temperature | `mode` instance `13` | Six °C presets or six °F presets, depending on the kettle unit |
| `select` | Light Control | `mode` instance `21` | Breathing, On, Off |
| `select` | Temperature Unit | `mode` instance `20` | Celsius or Fahrenheit; configuration |
| `sensor` | Water Temperature | `range` instance `11` | Unit follows Temperature Unit |
| `sensor` | Water Level | `mode` instance `19` | Max through Min |
| `sensor` | Status | `mode` instance `12` | Off, Heating, Keeping Warm, Low on Water |
| `sensor` | Descale Countdown | `range` instance `17` | Diagnostic, unit `boils` |
| `binary_sensor` | Connectivity | `connectivity` | Diagnostic |

Idle polling defaults to 60 seconds and can be changed from 15 to 300 seconds in the integration options. While Boil is on or Status is **Heating**, polling automatically switches to the boil interval, which defaults to 5 seconds and can be changed from 3 to 30 seconds. While Status is **Keeping Warm**, polling switches to 15 seconds. Every control action requests an immediate refresh.

## Security

- The Amazon password and authenticator OTP are never written to the config entry.
- Only the refreshed Amazon session dictionary, country code, and kettle endpoint metadata are stored.
- Signing in registers a virtual Alexa device on the Amazon account, the same way Home Assistant's Alexa Devices integration does. You can remove that device later from Amazon's **Manage Your Content and Devices** page.

## Requirements

- Home Assistant with Python 3.13 or newer
- `aioamazondevices>=18.4.1`
- An Amazon account with authenticator-app two-step verification
