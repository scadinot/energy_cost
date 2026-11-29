"""Panneau latéral Energy Cost.

Sert le fichier JS du panneau via l'URL statique `/energy_cost_static` et
déclare une entrée dans la barre latérale. Le panneau ne reçoit aucun
identifiant d'entité : il interroge les commandes WebSocket de l'extension.
"""
from __future__ import annotations

from pathlib import Path

from homeassistant.components import frontend, panel_custom
from homeassistant.components.http import StaticPathConfig
from homeassistant.config_entries import ConfigEntry
from homeassistant.core import HomeAssistant
from homeassistant.loader import async_get_integration

from .const import DOMAIN

PANEL_URL_PATH = "energy-cost"
PANEL_TITLE = "Energy Cost"
PANEL_ICON = "mdi:currency-eur"
PANEL_NAME = "energy-cost-panel"  # nom du Web Component

STATIC_PATH = "/energy_cost_static"
JS_FILENAME = "energy_cost_panel.js"

_STATIC_KEY = f"{DOMAIN}_static_registered"


async def async_register_panel(hass: HomeAssistant, entry: ConfigEntry) -> None:
    """Enregistre le panneau (idempotent)."""
    if not hass.data.get(_STATIC_KEY):
        dossier = Path(__file__).parent / "frontend"
        await hass.http.async_register_static_paths(
            [StaticPathConfig(STATIC_PATH, str(dossier), cache_headers=False)]
        )
        hass.data[_STATIC_KEY] = True

    if PANEL_URL_PATH in hass.data.get(frontend.DATA_PANELS, {}):
        return

    # Version dans l'adresse : chaque mise à jour a sa propre adresse, le
    # navigateur ne peut pas ressortir l'ancien fichier de son cache.
    integration = await async_get_integration(hass, DOMAIN)
    await panel_custom.async_register_panel(
        hass=hass,
        webcomponent_name=PANEL_NAME,
        frontend_url_path=PANEL_URL_PATH,
        module_url=f"{STATIC_PATH}/{JS_FILENAME}?v={integration.version}",
        sidebar_title=PANEL_TITLE,
        sidebar_icon=PANEL_ICON,
        config={},
        require_admin=False,
        embed_iframe=False,
    )


async def async_unregister_panel(hass: HomeAssistant) -> None:
    """Retire le panneau s'il est enregistré."""
    if PANEL_URL_PATH in hass.data.get(frontend.DATA_PANELS, {}):
        frontend.async_remove_panel(hass, PANEL_URL_PATH)
