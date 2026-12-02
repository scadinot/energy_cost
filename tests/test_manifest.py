"""Tests du manifeste et de hacs.json."""
from __future__ import annotations

import json
from pathlib import Path

RACINE = Path(__file__).parent.parent
MANIFEST = RACINE / "custom_components" / "energy_cost" / "manifest.json"


def test_manifest():
    data = json.loads(MANIFEST.read_text(encoding="utf-8"))
    assert data["domain"] == "energy_cost"
    assert data["name"] == "Energy Cost"
    assert data["version"] == "0.4.1"
    assert data["single_config_entry"] is True
    assert data["config_flow"] is True
    assert data["iot_class"] == "calculated"
    assert data["integration_type"] == "service"
    assert {"recorder", "websocket_api", "panel_custom", "frontend", "http"} <= set(
        data["dependencies"]
    )


def test_hacs():
    data = json.loads((RACINE / "hacs.json").read_text(encoding="utf-8"))
    assert data["name"] == "Energy Cost"
    assert data["homeassistant"] == "2026.3.0"
