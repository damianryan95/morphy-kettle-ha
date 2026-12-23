"""Shared pytest fixtures."""

from __future__ import annotations

import sys
import types
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

# Allow parser/API unit tests to import integration modules without executing
# custom_components.morphy_kettle.__init__, which depends on Home Assistant.
PACKAGE = "custom_components.morphy_kettle"
if PACKAGE not in sys.modules:
    try:
        import homeassistant  # noqa: F401
    except ModuleNotFoundError:
        package = types.ModuleType(PACKAGE)
        package.__path__ = [str(ROOT / "custom_components" / "morphy_kettle")]
        package.__package__ = PACKAGE
        sys.modules.setdefault("custom_components", types.ModuleType("custom_components"))
        sys.modules[PACKAGE] = package
