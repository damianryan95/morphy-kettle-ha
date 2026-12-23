# Morphy Kettle HA

Home Assistant integration for the Morphy Richards Halo 1.5L Alexa Kettle, giving control and temperature data.

The kettle has no local API: on the LAN it announces nothing and refuses local connections, and it talks only to Amazon's cloud. Home Assistant's Alexa Devices integration also leaves it out of its device list. So this project talks to Amazon's private Alexa smart-home GraphQL API, the same one `aioamazondevices` uses.

## Step 1: read-only probe

`scripts/probe_kettle.py` signs in to Amazon and saves the kettle's endpoint and feature data to `kettle_dump.json`. That file shows which capabilities the kettle exposes (temperature, modes, ranges, power and so on), which the integration will be built on.

It is read-only:

- It only sends two GraphQL queries, `getDevicesBaseData` (`listEndpoints`) and `getEndpointFeatures`. It refuses any other operation, and it never sends `setEndpointFeatures` or any other mutation.
- It writes nothing to disk except `kettle_dump.json`. The library's debug output is turned off.
- `kettle_dump.json` has serial numbers, customer and account IDs, cookies, tokens and email addresses replaced with `[REDACTED]`. Your password and authenticator code are typed into the terminal (the password is hidden) and are never printed or saved.

One side effect to know about: signing in uses the same method as Home Assistant's Alexa Devices integration. Amazon registers a virtual Alexa app on your account for the session, and it shows up under Manage Your Content and Devices. You can deregister it there afterwards.

### Requirements

- Python 3.13 or newer (`aioamazondevices` 18.x needs it)
- An Amazon account with an authenticator app for two-step verification

### Run it

```bash
git clone --branch feat/kettle-probe https://github.com/damianryan95/morphy-kettle-ha.git
cd morphy-kettle-ha
python3.13 -m venv .venv
source .venv/bin/activate
pip install "aioamazondevices==18.4.1"
python scripts/probe_kettle.py
```

The script asks for:

1. Amazon domain (press Enter for `co.uk`)
2. Amazon email
3. Amazon password (hidden as you type)
4. The 6-digit code from your authenticator app

It then lists every endpoint on the account and marks likely kettles. Press Enter to read the marked ones, or type numbers such as `2,5`, or `all`.

### Output

`kettle_dump.json` in the folder you ran it from. It contains:

- `endpoints`: every endpoint, with its ID, name, manufacturer, model, display categories and Alexa metadata
- `selected_endpoint_ids`: the endpoints whose features were read
- `selected_features`: for each of those, its `features`, each with its properties and current values, supported operations, and configuration (mode options, supported ranges, presets, units)

Check the file before sharing it, even though it is sanitised.
