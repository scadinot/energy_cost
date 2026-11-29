"""Energy Cost : consommation et coût de la maison et de chaque appareil."""
from __future__ import annotations

from dataclasses import dataclass, field
from datetime import date

from homeassistant.config_entries import ConfigEntry
from homeassistant.core import HomeAssistant

from .calcul import Appareil, Compteur
from .const import (
    CONF_ABONNEMENT,
    CONF_NOM,
    CONF_PERIODE,
    CONF_PLAFOND,
    CONF_STAT_COUT,
    CONF_STAT_ENERGIE,
    PLAFOND_DEFAUT,
    SOUS_ENTREE_APPAREIL,
    SOUS_ENTREE_COMPTEUR,
)
from .frontend import async_register_panel, async_unregister_panel
from .websocket import async_enregistrer


@dataclass
class EnergyCostData:
    """Configuration lue dans l'entrée et cache des jours passés."""

    compteurs: list[Compteur]
    appareils: list[Appareil]
    plafond: float
    abonnement_annuel: float | None
    cache: dict[date, dict] = field(default_factory=dict)

    @classmethod
    def depuis_entree(cls, entry: ConfigEntry) -> EnergyCostData:
        compteurs = []
        appareils = []
        for sous_entree in entry.subentries.values():
            d = sous_entree.data
            if sous_entree.subentry_type == SOUS_ENTREE_COMPTEUR:
                compteurs.append(
                    Compteur(d[CONF_STAT_ENERGIE], d.get(CONF_STAT_COUT) or None, d[CONF_PERIODE])
                )
            elif sous_entree.subentry_type == SOUS_ENTREE_APPAREIL:
                appareils.append(
                    Appareil(sous_entree.subentry_id, d[CONF_NOM], d[CONF_STAT_ENERGIE])
                )
        return cls(
            compteurs=compteurs,
            appareils=appareils,
            plafond=float(entry.options.get(CONF_PLAFOND, PLAFOND_DEFAUT)),
            abonnement_annuel=entry.options.get(CONF_ABONNEMENT),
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
