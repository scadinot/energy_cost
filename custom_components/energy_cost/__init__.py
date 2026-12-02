"""Energy Cost : consommation et coût de la maison et de chaque appareil."""
from __future__ import annotations

import copy
import logging
from dataclasses import dataclass, field
from datetime import date

from homeassistant.config_entries import ConfigEntry
from homeassistant.core import HomeAssistant

from .calcul import Appareil, Compteur, Groupe
from .const import CLE_AVANT
from .document import depuis_sous_entrees, lire
from .frontend import async_register_panel, async_unregister_panel
from .websocket import async_enregistrer

_LOGGER = logging.getLogger(__name__)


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


def remplacer_donnees(entry: ConfigEntry) -> EnergyCostData:
    """Nouvel objet lu dans le document (cache vide), mis à la place de l'ancien.

    Un nouvel objet, et non l'ancien modifié : un calcul en cours garde l'ancien
    pendant ses `await` et ne range pas son résultat dans le nouveau cache.
    """
    donnees = EnergyCostData.depuis_entree(entry)
    entry.runtime_data = donnees
    return donnees


def _retirer_sous_entrees(hass: HomeAssistant, entry: ConfigEntry) -> None:
    """Retire les sous-entrées 0.3 qui restent : le document fait foi."""
    for ident in list(entry.subentries):
        hass.config_entries.async_remove_subentry(entry, ident)


async def async_migrate_entry(hass: HomeAssistant, entry: ConfigEntry) -> bool:
    """Version 1 → 2 : les sous-entrées deviennent le document de `entry.options`.

    Rien n'est modifié tant que le document n'est pas écrit (un seul
    `async_update_entry`) ; les sous-entrées sont retirées ensuite.
    """
    if entry.version > 2:
        return False
    if entry.version == 1:
        try:
            document, copie = depuis_sous_entrees(
                (
                    (s.subentry_type, s.subentry_id, s.title, s.data)
                    for s in entry.subentries.values()
                ),
                entry.options,
            )
        except Exception:
            _LOGGER.exception(
                "Migration de la configuration Energy Cost impossible ; rien n'est modifié"
            )
            return False
        hass.config_entries.async_update_entry(
            entry,
            data={**entry.data, CLE_AVANT: copie},
            options=document,
            version=2,
        )
        _retirer_sous_entrees(hass, entry)
    return True


async def async_setup_entry(hass: HomeAssistant, entry: ConfigEntry) -> bool:
    """Lit le document, installe les commandes WebSocket et le panneau.

    Aucun écouteur de mise à jour : les commandes d'écriture remplacent elles-mêmes
    `entry.runtime_data` (`remplacer_donnees`), sans rechargement.
    """
    _retirer_sous_entrees(hass, entry)
    remplacer_donnees(entry)
    async_enregistrer(hass)
    await async_register_panel(hass, entry)
    return True


async def async_unload_entry(hass: HomeAssistant, entry: ConfigEntry) -> bool:
    """Arrête l'extension et retire le panneau."""
    await async_unregister_panel(hass)
    return True
