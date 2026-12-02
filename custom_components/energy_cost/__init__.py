"""Energy Cost : consommation et coût de la maison et de chaque appareil."""
from __future__ import annotations

import copy
from dataclasses import dataclass, field
from datetime import date

from homeassistant.config_entries import ConfigEntry
from homeassistant.core import HomeAssistant

from .calcul import Appareil, Compteur, Groupe
from .document import lire
from .frontend import async_register_panel, async_unregister_panel
from .websocket import async_enregistrer


@dataclass
class EnergyCostData:
    """Configuration lue dans l'entrée et cache des jours passés."""

    compteurs: list[Compteur]
    appareils: list[Appareil]
    plafond: float
    abonnement_annuel: float | None
    groupes: list[Groupe] = field(default_factory=list)
    groupes_vides: list[Groupe] = field(default_factory=list)
    document: dict = field(default_factory=dict)
    cache: dict[date, dict] = field(default_factory=dict)

    @classmethod
    def depuis_entree(cls, entry: ConfigEntry) -> EnergyCostData:
        lu = lire(entry.options)
        return cls(
            compteurs=lu.compteurs,
            appareils=lu.appareils,
            groupes=lu.groupes,
            groupes_vides=lu.groupes_vides,
            plafond=lu.plafond,
            abonnement_annuel=lu.abonnement_annuel,
            document=copy.deepcopy(dict(entry.options)),
        )


async def async_setup_entry(hass: HomeAssistant, entry: ConfigEntry) -> bool:
    """Lit la configuration, installe les commandes WebSocket."""
    entry.runtime_data = EnergyCostData.depuis_entree(entry)
    async_enregistrer(hass)
    await async_register_panel(hass, entry)
    entry.async_on_unload(entry.add_update_listener(_async_update_listener))
    return True


async def _async_update_listener(hass: HomeAssistant, entry: ConfigEntry) -> None:
    """Configuration modifiée : recharge l'entrée, qui repart d'un cache vide."""
    await hass.config_entries.async_reload(entry.entry_id)


async def async_unload_entry(hass: HomeAssistant, entry: ConfigEntry) -> bool:
    """Arrête l'extension et retire le panneau."""
    await async_unregister_panel(hass)
    return True
