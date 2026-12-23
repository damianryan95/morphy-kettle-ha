#!/usr/bin/env python3
"""Read-only probe for the Morphy Richards Halo Alexa kettle.

Signs in to Amazon interactively, lists the account's Alexa smart-home
endpoints (listEndpoints) and reads the features of the selected ones
(getEndpointFeatures). Writes a sanitised kettle_dump.json.

The only GraphQL documents this script can send are the two queries below.
Anything containing a mutation is refused before it is sent.
"""

from __future__ import annotations

import argparse
import asyncio
import getpass
import json
import logging
import re
import sys
from datetime import UTC, datetime
from http import HTTPMethod
from pathlib import Path
from typing import Any

from aiohttp import ClientSession
from yarl import URL

import aioamazondevices
from aioamazondevices.api import AmazonEchoApi
from aioamazondevices.const.http import ARRAY_WRAPPER, REQUEST_AGENT, URI_NEXUS_GRAPHQL
from aioamazondevices.const.queries import QUERY_DEVICE_DATA, QUERY_DEVICE_FEATURES
from aioamazondevices.exceptions import (
    AmazonError,
    CannotAuthenticate,
    CannotConnect,
    CannotRegisterDevice,
)
from aioamazondevices.structures import AmazonSaveDataConfig

DEFAULT_DOMAIN = "co.uk"
OUTPUT_FILE = "kettle_dump.json"
REDACTED = "[REDACTED]"
FEATURE_BATCH = 10

# The complete set of GraphQL operations this script may send.
ALLOWED_OPERATIONS = {
    "getDevicesBaseData": QUERY_DEVICE_DATA,
    "getEndpointFeatures": QUERY_DEVICE_FEATURES,
}

KETTLE_WORDS = re.compile(r"kettle|morphy|halo|boil", re.IGNORECASE)
KETTLE_CATEGORIES = {"KETTLE", "APPLIANCE", "COOKING_APPLIANCE"}
# Display categories of Alexa clients (Echo, Fire TV, phones, apps), not appliances.
CLIENT_CATEGORIES = {
    "SPEAKER",
    "TV",
    "TABLET",
    "PHONE",
    "COMPUTER",
    "HEADPHONES",
    "REMOTE",
    "VEHICLE",
    "WEARABLE",
}

SENSITIVE_KEY = re.compile(
    r"customer.?id|account.?id|serial|cookie|token|password|secret|session|csrf|"
    r"authorization|credential|mac.?address|directed.?id|email",
    re.IGNORECASE,
)
EMAIL_IN_TEXT = re.compile(r"[\w.+-]+@[\w-]+\.[\w.-]+")


class ProbeError(Exception):
    """A problem the user can act on."""


# ---------------------------------------------------------------- redaction


def redact(obj: Any) -> Any:
    """Deep-copy obj with sensitive keys and email addresses replaced."""
    if isinstance(obj, dict):
        return {
            k: REDACTED if isinstance(k, str) and SENSITIVE_KEY.search(k) else redact(v)
            for k, v in obj.items()
        }
    if isinstance(obj, list):
        return [redact(v) for v in obj]
    if isinstance(obj, str):
        return EMAIL_IN_TEXT.sub(REDACTED, obj)
    return obj


# ---------------------------------------------------------------- helpers


def text_of(endpoint: dict[str, Any], key: str) -> str:
    value = ((endpoint.get(key) or {}).get("value") or {}).get("text")
    return value if isinstance(value, str) else ""


def categories_of(endpoint: dict[str, Any]) -> list[str]:
    cats = endpoint.get("displayCategories") or {}
    out: list[str] = []
    for group in ("primary", "all"):
        items = cats.get(group) or []
        if isinstance(items, dict):
            items = [items]
        for item in items:
            value = item.get("value") if isinstance(item, dict) else item
            if isinstance(value, str) and value not in out:
                out.append(value)
    return out


def is_kettle_candidate(endpoint: dict[str, Any]) -> bool:
    haystack = " ".join(
        [text_of(endpoint, "friendlyNameObject"), text_of(endpoint, "manufacturer"),
         text_of(endpoint, "model")]
    )
    if KETTLE_WORDS.search(haystack):
        return True
    return bool(KETTLE_CATEGORIES.intersection(categories_of(endpoint)))


def is_alexa_client(endpoint: dict[str, Any]) -> bool:
    meta = endpoint.get("alexaEnabledMetadata") or {}
    if meta.get("category") == "APP":
        return True
    cats = set(categories_of(endpoint))
    return bool(cats) and cats.issubset(CLIENT_CATEGORIES)


def endpoints_from(response: Any) -> list[dict[str, Any]]:
    if isinstance(response, dict) and ARRAY_WRAPPER in response:
        wrapped = response[ARRAY_WRAPPER]
        response = wrapped[0] if wrapped else {}
    errors = response.get("errors") if isinstance(response, dict) else None
    if errors:
        messages = "; ".join(str(e.get("message", e)) for e in errors)
        raise ProbeError(f"Amazon returned GraphQL errors: {messages}")
    try:
        endpoints = response["data"]["listEndpoints"]["endpoints"]
    except (KeyError, TypeError) as exc:
        raise ProbeError("Unexpected response shape from Amazon.") from exc
    return [e for e in endpoints if isinstance(e, dict)]


# ---------------------------------------------------------------- GraphQL


async def graphql(api: AmazonEchoApi, operation: str, variables: dict[str, Any] | None) -> Any:
    query = ALLOWED_OPERATIONS.get(operation)
    if query is None or re.search(r"\bmutation\b", query):
        raise ProbeError(f"Refusing to send non-read-only operation {operation!r}.")

    body: dict[str, Any] = {"operationName": operation, "query": query}
    if variables is not None:
        body["variables"] = variables
    # getEndpointFeatures is sent as a batch (a JSON array), as aioamazondevices does.
    payload: Any = [body] if operation == "getEndpointFeatures" else body

    wrapper = api._http_wrapper  # same transport the library uses for these queries
    _, raw = await wrapper.session_request(
        method=HTTPMethod.POST,
        url=URL.joinpath(api._session_state_data.alexa_website_url, URI_NEXUS_GRAPHQL),
        input_data=payload,
        json_data=True,
        extended_headers={"User-Agent": REQUEST_AGENT["Amazon"]},
    )
    return await wrapper.response_to_json(raw, operation)


async def list_endpoints(api: AmazonEchoApi) -> list[dict[str, Any]]:
    return endpoints_from(await graphql(api, "getDevicesBaseData", None))


async def get_features(api: AmazonEchoApi, endpoint_ids: list[str]) -> list[dict[str, Any]]:
    found: list[dict[str, Any]] = []
    for start in range(0, len(endpoint_ids), FEATURE_BATCH):
        batch = endpoint_ids[start : start + FEATURE_BATCH]
        found.extend(endpoints_from(await graphql(api, "getEndpointFeatures", {"endpointIds": batch})))
    return found


# ---------------------------------------------------------------- prompts


def ask(prompt: str) -> str:
    try:
        return input(prompt).strip()
    except EOFError as exc:
        raise ProbeError("No input available; run this in an interactive terminal.") from exc


def prompt_credentials() -> tuple[str, str, str, str]:
    domain = ask(f"Amazon domain [{DEFAULT_DOMAIN}]: ") or DEFAULT_DOMAIN
    domain = domain.lower().removeprefix("amazon.").removeprefix("www.amazon.")
    email = ask("Amazon email: ")
    password = getpass.getpass("Amazon password (hidden): ")
    otp = ask("Authenticator app code (6 digits): ").replace(" ", "")
    if not email or not password or not otp:
        raise ProbeError("Email, password and authenticator code are all required.")
    return domain, email, password, otp


def print_table(endpoints: list[dict[str, Any]], suggested: set[int]) -> None:
    rows = []
    for i, ep in enumerate(endpoints, start=1):
        rows.append((
            str(i),
            text_of(ep, "friendlyNameObject") or "(no name)",
            text_of(ep, "manufacturer") or "-",
            text_of(ep, "model") or "-",
            ", ".join(categories_of(ep)) or "-",
        ))
    header = ("#", "Name", "Manufacturer", "Model", "Categories")
    widths = [max(len(r[c]) for r in [header, *rows]) for c in range(5)]
    fmt = "  ".join("{:<%d}" % w for w in widths)
    print()
    print(fmt.format(*header))
    print(fmt.format(*("-" * w for w in widths)))
    for i, row in enumerate(rows, start=1):
        print(fmt.format(*row) + ("   <-- kettle candidate" if i in suggested else ""))
    print()


def choose(endpoints: list[dict[str, Any]]) -> list[int]:
    candidates = {i for i, ep in enumerate(endpoints, start=1) if is_kettle_candidate(ep)}
    if candidates:
        suggested = candidates
        why = "matched kettle / Morphy / Halo / boil or an appliance category"
    else:
        suggested = {i for i, ep in enumerate(endpoints, start=1) if not is_alexa_client(ep)}
        why = "no name match, so every endpoint that is not an Alexa client"

    print_table(endpoints, suggested)
    default = ",".join(str(i) for i in sorted(suggested))
    if not default:
        default = "all"
    print(f"Suggested ({why}): {default}")
    answer = ask("Endpoints to read features for [Enter = suggested, numbers like 3,5, 'all']: ")
    if not answer:
        answer = default
    if answer.lower() == "all":
        return list(range(1, len(endpoints) + 1))
    try:
        picks = sorted({int(p) for p in re.split(r"[,\s]+", answer) if p})
    except ValueError as exc:
        raise ProbeError(f"Could not read selection {answer!r}.") from exc
    if not picks or any(p < 1 or p > len(endpoints) for p in picks):
        raise ProbeError("Selection is empty or out of range.")
    return picks


# ---------------------------------------------------------------- main


async def run(output: Path) -> None:
    domain, email, password, otp = prompt_credentials()

    async with ClientSession() as session:
        api = AmazonEchoApi(
            client_session=session,
            login_email=email,
            login_password=password,
            login_data={"site": f"https://www.amazon.{domain}"},
            # callback=None: the library writes no raw responses or login data to disk.
            save_data=AmazonSaveDataConfig(path=Path("."), callback=None),
        )
        del password

        print(f"Signing in to amazon.{domain} ...")
        await api.login.login_mode_interactive(otp)
        del otp
        print("Signed in.")

        endpoints = await list_endpoints(api)
        print(f"Found {len(endpoints)} endpoints.")
        if not endpoints:
            raise ProbeError("Amazon returned no endpoints for this account.")

        picks = choose(endpoints)
        chosen = [endpoints[i - 1] for i in picks]
        ids = [ep["endpointId"] for ep in chosen if ep.get("endpointId")]
        print(f"Reading features for {len(ids)} endpoint(s) ...")
        features = await get_features(api, ids)

    dump = {
        "probe": {
            "generated_at": datetime.now(UTC).isoformat(timespec="seconds"),
            "read_only": True,
            "operations": sorted(ALLOWED_OPERATIONS),
            "aioamazondevices": getattr(aioamazondevices, "__version__", "unknown"),
            "amazon_domain": domain,
        },
        "endpoints": endpoints,
        "selected_endpoint_ids": ids,
        "selected_features": features,
    }
    output.write_text(json.dumps(redact(dump), indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
    print(f"Saved sanitised dump to {output.resolve()}")

    for ep in features:
        names = [f.get("name", "?") + (f" ({f['instance']})" if f.get("instance") else "")
                 for f in ep.get("features") or []]
        print(f"  {ep.get('endpointId')}: {', '.join(names) or 'no features returned'}")


def main() -> int:
    parser = argparse.ArgumentParser(description="Read-only Alexa kettle probe.")
    parser.add_argument("-o", "--output", type=Path, default=Path(OUTPUT_FILE),
                        help=f"output file (default: {OUTPUT_FILE})")
    args = parser.parse_args()
    logging.getLogger("aioamazondevices").setLevel(logging.WARNING)

    try:
        asyncio.run(run(args.output))
    except KeyboardInterrupt:
        print("\nCancelled.", file=sys.stderr)
        return 130
    except CannotAuthenticate:
        print("Sign-in failed. Check the email, password and authenticator code.", file=sys.stderr)
        return 2
    except CannotRegisterDevice:
        print("Amazon refused to register this sign-in session.", file=sys.stderr)
        return 2
    except CannotConnect as exc:
        print(f"Could not connect to Amazon: {exc}", file=sys.stderr)
        return 3
    except (ProbeError, AmazonError, ValueError) as exc:
        print(f"Probe failed: {exc}", file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())
