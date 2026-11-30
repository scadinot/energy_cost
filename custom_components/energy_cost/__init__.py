"""Energy Cost : consommation et coût de la maison et de chaque appareil."""
from __future__ import annotations

from dataclasses import dataclass, field
from datetime import date

from homeassistant.config_entries import ConfigEntry
from homeassistant.core import HomeAssistant

from .calcul import Appareil, Compteur, Groupe
from .const import (
    CONF_ABONNEMENT,
    CONF_MEMBRES,
    CONF_NOM,
    CONF_NOM_RESTE,
    CONF_PERIODE,
    CONF_PLAFOND,
    CONF_STAT_COUT,
    CONF_STAT_ENERGIE,
    NOM_RESTE_DEFAUT,
    PLAFOND_DEFAUT,
    SOUS_ENTREE_APPAREIL,
    SOUS_ENTREE_COMPTEUR,
    SOUS_ENTREE_GROUPE,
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
    groupes: list[Groupe] = field(default_factory=list)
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
            groupes=_groupes(entry, {a.id for a in appareils}),
            plafond=float(entry.options.get(CONF_PLAFOND, PLAFOND_DEFAUT)),
            abonnement_annuel=entry.options.get(CONF_ABONNEMENT),
        )


def _groupes(entry: ConfigEntry, ids_appareils: set[str]) -> list[Groupe]:
    """Groupes de l'entrée ; membres disparus retirés, groupe vide sans compteur ignoré."""
    groupes = []
    for sous_entree in entry.subentries.values():
        if sous_entree.subentry_type != SOUS_ENTREE_GROUPE:
            continue
        d = sous_entree.data
        membres = tuple(m for m in d.get(CONF_MEMBRES, []) if m in ids_appareils)
        stat = d.get(CONF_STAT_ENERGIE) or None
        if stat is None and not membres:
            continue
        groupes.append(
            Groupe(
                sous_entree.subentry_id,
                d[CONF_NOM],
                stat,
                membres,
                d.get(CONF_NOM_RESTE) or NOM_RESTE_DEFAUT,
            )
        )
    return groupes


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
