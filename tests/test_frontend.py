"""Enregistrement du panneau latéral."""
from __future__ import annotations

import json
from pathlib import Path
from unittest.mock import AsyncMock, patch

import pytest
from homeassistant.components import frontend

from custom_components.energy_cost.frontend import JS_FILENAME, PANEL_URL_PATH

JS = Path(__file__).parent.parent / "custom_components" / "energy_cost" / "frontend" / JS_FILENAME
REGISTER = "custom_components.energy_cost.frontend.panel_custom.async_register_panel"


@pytest.fixture(autouse=True)
def auto_enable_custom_integrations(recorder_mock, enable_custom_integrations):
    """Le recorder doit être prêt avant `hass` : on l'installe en premier."""
    yield


async def _setup(hass, entry) -> None:
    entry.add_to_hass(hass)
    assert await hass.config_entries.async_setup(entry.entry_id)
    await hass.async_block_till_done()


async def test_panneau_enregistre(hass, mock_entry):
    with patch(REGISTER, new=AsyncMock()) as register:
        await _setup(hass, mock_entry)
    register.assert_called_once()
    kwargs = register.call_args.kwargs
    assert kwargs["frontend_url_path"] == "energy-cost"
    assert kwargs["webcomponent_name"] == "energy-cost-panel"
    assert kwargs["sidebar_title"] == "Energy Cost"
    assert kwargs["sidebar_icon"] == "mdi:currency-eur"
    assert kwargs["require_admin"] is False
    manifest = json.loads((JS.parent.parent / "manifest.json").read_text(encoding="utf-8"))
    assert kwargs["module_url"] == f"/energy_cost_static/{JS_FILENAME}?v={manifest['version']}"
    assert "?v=0.1.0" in kwargs["module_url"]
    # Aucun identifiant d'entité dans la configuration du panneau.
    assert "sensor." not in json.dumps(kwargs.get("config") or {})


async def test_panneau_retire(hass, mock_entry):
    await _setup(hass, mock_entry)
    assert PANEL_URL_PATH in hass.data[frontend.DATA_PANELS]
    assert await hass.config_entries.async_unload(mock_entry.entry_id)
    await hass.async_block_till_done()
    assert PANEL_URL_PATH not in hass.data[frontend.DATA_PANELS]


async def test_panneau_conserve_au_rechargement(hass, mock_entry):
    await _setup(hass, mock_entry)
    assert await hass.config_entries.async_reload(mock_entry.entry_id)
    await hass.async_block_till_done()
    assert PANEL_URL_PATH in hass.data[frontend.DATA_PANELS]


def test_fichier_js_present():
    assert JS.is_file()
    assert 'customElements.define("energy-cost-panel"' in JS.read_text(encoding="utf-8")
