"""Commandes WebSocket d'écriture de la configuration (le document de `entry.options`)."""
from __future__ import annotations

from collections.abc import Callable
from copy import deepcopy
from typing import Any

import voluptuous as vol
from homeassistant.components import websocket_api
from homeassistant.config_entries import ConfigEntryState
from homeassistant.core import HomeAssistant

from .const import DOMAIN, PERIODES
from .regles import (
    Refus,
    deplacer,
    enregistrer_appareil,
    enregistrer_compteur,
    enregistrer_groupe,
    lire_statistiques,
    masquer,
    regler,
    supprimer_appareil,
    supprimer_compteur,
    supprimer_groupe,
)
from .websocket import async_configuration

# Le champ `id` de l'enveloppe WebSocket est le numéro du message : l'identifiant
# de l'élément visé voyage donc sous le nom `ident`.
# Une opération reçoit le document, les statistiques (vides si inutiles) et le message.
Operation = Callable[[dict, dict, dict[str, Any]], tuple[dict, str]]


async def _ecrire(
    hass: HomeAssistant,
    connection: websocket_api.ActiveConnection,
    msg: dict[str, Any],
    operation: Operation,
    avec_stats: bool,
) -> None:
    """Applique une opération au document et répond avec la configuration relue.

    Entre la relecture de `entry.options` et le remplacement des données, aucun
    `await` : deux écritures simultanées se suivent, la seconde part du document
    déjà modifié par la première. La lecture des statistiques se fait avant.
    """
    from . import remplacer_donnees

    entrees = hass.config_entries.async_loaded_entries(DOMAIN)
    if not entrees:
        connection.send_error(msg["id"], "not_loaded", "Energy Cost n'est pas chargé")
        return
    entry = entrees[0]
    stats = await lire_statistiques(hass) if avec_stats else {}
    if entry.state is not ConfigEntryState.LOADED:
        connection.send_error(msg["id"], "not_loaded", "Energy Cost n'est pas chargé")
        return
    try:
        # Aucun `await` jusqu'à `remplacer_donnees` inclus.
        nouveau, ident = operation(deepcopy(dict(entry.options)), stats, msg)
        hass.config_entries.async_update_entry(entry, options=nouveau)
        remplacer_donnees(entry)
    except Refus as refus:
        connection.send_result(
            msg["id"], {"erreur": {"champ": refus.champ, "message": refus.message}}
        )
        return
    # Commandes réservées à l'administrateur : configuration complète.
    config = await async_configuration(hass, entry.runtime_data, admin=True)
    connection.send_result(msg["id"], {"config": config, "id": ident})


def _commande(
    schema: dict, operation: Operation, avec_stats: bool = False
) -> websocket_api.const.WebSocketCommandHandler:
    """Commande d'administrateur qui applique `operation` au document."""

    @websocket_api.websocket_command(schema)
    @websocket_api.require_admin
    @websocket_api.async_response
    async def commande(
        hass: HomeAssistant, connection: websocket_api.ActiveConnection, msg: dict[str, Any]
    ) -> None:
        await _ecrire(hass, connection, msg, operation, avec_stats)

    return commande


_STAT_OU_RIEN = vol.Any(str, None)

COMMANDES = [
    _commande(
        {
            vol.Required("type"): "energy_cost/appareil/enregistrer",
            vol.Optional("ident"): str,
            vol.Required("nom"): str,
            vol.Required("stat_energie"): str,
            vol.Required("groupe"): _STAT_OU_RIEN,
        },
        lambda doc, stats, m: enregistrer_appareil(
            doc,
            stats,
            id=m.get("ident"),
            nom=m["nom"],
            stat_energie=m["stat_energie"],
            groupe=m["groupe"],
        ),
        avec_stats=True,
    ),
    _commande(
        {vol.Required("type"): "energy_cost/appareil/supprimer", vol.Required("ident"): str},
        lambda doc, stats, m: supprimer_appareil(doc, id=m["ident"]),
    ),
    _commande(
        {
            vol.Required("type"): "energy_cost/groupe/enregistrer",
            vol.Optional("ident"): str,
            vol.Required("nom"): str,
            vol.Optional("stat_energie"): _STAT_OU_RIEN,
            vol.Optional("nom_reste"): _STAT_OU_RIEN,
            vol.Optional("premier_membre"): str,
        },
        lambda doc, stats, m: enregistrer_groupe(
            doc,
            stats,
            id=m.get("ident"),
            nom=m["nom"],
            stat_energie=m.get("stat_energie"),
            nom_reste=m.get("nom_reste"),
            premier_membre=m.get("premier_membre"),
        ),
        avec_stats=True,
    ),
    _commande(
        {vol.Required("type"): "energy_cost/groupe/supprimer", vol.Required("ident"): str},
        lambda doc, stats, m: supprimer_groupe(doc, id=m["ident"]),
    ),
    _commande(
        {
            vol.Required("type"): "energy_cost/deplacer",
            vol.Required("appareil"): str,
            vol.Required("groupe"): _STAT_OU_RIEN,
        },
        lambda doc, stats, m: deplacer(doc, appareil=m["appareil"], groupe=m["groupe"]),
    ),
    _commande(
        {
            vol.Required("type"): "energy_cost/compteur/enregistrer",
            vol.Optional("ident"): str,
            vol.Required("periode"): vol.In(PERIODES),
            vol.Required("stat_energie"): str,
            vol.Optional("stat_cout"): _STAT_OU_RIEN,
        },
        lambda doc, stats, m: enregistrer_compteur(
            doc,
            stats,
            id=m.get("ident"),
            periode=m["periode"],
            stat_energie=m["stat_energie"],
            stat_cout=m.get("stat_cout"),
        ),
        avec_stats=True,
    ),
    _commande(
        {vol.Required("type"): "energy_cost/compteur/supprimer", vol.Required("ident"): str},
        lambda doc, stats, m: supprimer_compteur(doc, id=m["ident"]),
    ),
    _commande(
        {
            vol.Required("type"): "energy_cost/reglages",
            vol.Optional("abonnement_annuel"): vol.Any(None, vol.Coerce(float)),
            vol.Required("plafond_kwh"): vol.Coerce(float),
        },
        lambda doc, stats, m: regler(
            doc, abonnement_annuel=m.get("abonnement_annuel"), plafond_kwh=m["plafond_kwh"]
        ),
    ),
    _commande(
        {
            vol.Required("type"): "energy_cost/masquer",
            vol.Required("statistic_id"): str,
            vol.Required("masquee"): bool,
        },
        lambda doc, stats, m: masquer(
            doc, statistic_id=m["statistic_id"], masquee=m["masquee"]
        ),
    ),
]
