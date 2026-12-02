"""Commandes WebSocket `energy_cost/day`, `energy_cost/month` et `energy_cost/config`."""
from __future__ import annotations

from datetime import date, datetime, time, timedelta, timezone
from typing import TYPE_CHECKING, Any
from zoneinfo import ZoneInfo

import voluptuous as vol
from homeassistant.components import websocket_api
from homeassistant.core import HomeAssistant, callback
from homeassistant.util import dt as dt_util

from .calcul import Mesure, calculer_jour, calculer_mois
from .configuration import decrire_configuration, mesures_a_suivre
from .const import DOMAIN
from .regles import lire_statistiques
from .sources import (
    debut_historique,
    derniere_heure_compilee,
    fenetre_jour,
    lire_dernieres,
    lire_mesure,
    lire_prix_compteurs,
    lire_prix_journaliers,
    references_avant,
)

if TYPE_CHECKING:
    from . import EnergyCostData

# Un jour passé ne change plus deux heures après minuit (statistiques compilées).
DELAI_CACHE = timedelta(hours=2)
CLE_ENREGISTRE = "websocket_enregistre"
# Jours gardés en mémoire (~100 Ko chacun avec une quinzaine d'appareils).
CACHE_MAX = 120


def lire_cache(data: EnergyCostData, jour: date) -> dict | None:
    """Jour en cache, remis en tête des plus récemment lus."""
    resultat = data.cache.pop(jour, None)
    if resultat is not None:
        data.cache[jour] = resultat
    return resultat


def ranger(data: EnergyCostData, jour: date, resultat: dict) -> None:
    """Met un jour en cache ; au-delà de CACHE_MAX, le moins récemment lu part."""
    data.cache.pop(jour, None)
    data.cache[jour] = resultat
    while len(data.cache) > CACHE_MAX:
        del data.cache[next(iter(data.cache))]


def _fin_du_jour(jour: date, tz: ZoneInfo) -> datetime:
    return datetime.combine(jour + timedelta(days=1), time(0), tz)


async def _limite(hass: HomeAssistant, data: EnergyCostData) -> datetime:
    """Premier début d'heure pas encore compilé."""
    derniere = await derniere_heure_compilee(hass, data.compteurs)
    if derniere is not None:
        return derniere
    return dt_util.now().replace(minute=0, second=0, microsecond=0)


def _tranche(mesure: Mesure, debut: datetime, fin: datetime, plafond: float) -> Mesure:
    """Séries réduites à [debut, fin).

    Une statistique dont les lignes précèdent la tranche garde la fin de la
    dernière d'entre elles comme dernière mesure : lu dans un mois, un appareil
    muet depuis le 3 l'est toujours « depuis le 3 » le 10, comme lu seul. Une
    ligne vide ou un saut au-delà du plafond n'est pas une mesure, comme dans
    le calcul d'un jour (`nettoyer`).
    """
    t0, t1 = debut.timestamp(), fin.timestamp()
    derniere = dict(mesure.derniere)
    for sid, serie in mesure.series.items():
        avant = [t for t, v in serie.items() if t < t0 and v is not None and v <= plafond]
        if avant:
            derniere[sid] = datetime.fromtimestamp(max(avant) + 3600, timezone.utc)
    return Mesure(
        series={
            sid: {t: v for t, v in serie.items() if t0 <= t < t1}
            for sid, serie in mesure.series.items()
        },
        derniere=derniere,
    )


async def _jours(
    hass: HomeAssistant, data: EnergyCostData, dates: list[date]
) -> dict[date, dict]:
    """Calcule les jours demandés ; les jours finis vont au cache.

    Les jours absents du cache sont lus en un seul appel au recorder.
    """
    tz = ZoneInfo(hass.config.time_zone)
    resultats = {}
    for jour in dates:
        en_cache = lire_cache(data, jour)
        if en_cache is not None:
            resultats[jour] = en_cache
    manquants = sorted(j for j in dates if j not in resultats)
    if not manquants:
        return resultats

    limite_globale = await _limite(hass, data)
    debut, _ = fenetre_jour(manquants[0], tz)
    _, fin = fenetre_jour(manquants[-1], tz)
    mesure = await lire_mesure(hass, data.compteurs, data.appareils, debut, fin, data.groupes)
    maintenant = dt_util.now()
    # Historique des prix journaliers, lu au plus une fois par requête ; chaque
    # jour y cherche ses prix de référence avant sa propre fenêtre.
    historique: list | None = None

    for jour in manquants:
        fin_jour = _fin_du_jour(jour, tz)
        limite = limite_globale if limite_globale < fin_jour else None
        # Chaque jour ne voit que sa fenêtre (veille 6 h → lendemain 6 h) : calcul
        # linéaire sur un mois, et résultat identique seul ou dans un mois.
        tranche = _tranche(mesure, *fenetre_jour(jour, tz), data.plafond)

        async def calculer(refs: dict) -> dict:
            return await hass.async_add_executor_job(
                calculer_jour,
                jour,
                tz,
                data.compteurs,
                data.appareils,
                tranche,
                refs,
                data.plafond,
                data.abonnement_annuel,
                limite,
                data.groupes,
            )

        resultat = await calculer({})
        # Les prix de référence ne servent qu'aux heures sans import dont la
        # période n'a pas de prix dans la fenêtre.
        if any(c.stat_cout for c in data.compteurs) and any(
            h["maison_kwh"] == 0 and h["prix"] is None and h["periode"]
            for h in resultat["heures"]
        ):
            if historique is None:
                historique = await lire_prix_journaliers(
                    hass, data.compteurs, debut_historique(debut), fin
                )
            references = references_avant(historique, fenetre_jour(jour, tz)[0])
            if references:
                resultat = await calculer(references)
        if limite is None and fin_jour + DELAI_CACHE <= maintenant:
            ranger(data, jour, resultat)
        resultats[jour] = resultat
    return resultats


async def async_jour(hass: HomeAssistant, data: EnergyCostData, jour: date) -> dict:
    """Une journée et le résumé de la veille."""
    veille = jour - timedelta(days=1)
    jours = await _jours(hass, data, [veille, jour])
    resultat = dict(jours[jour])
    v = jours[veille]
    resultat["veille"] = {
        "date": v["date"],
        "couleur": v["couleur"],
        "kwh": v["maison"]["kwh"],
        "eur": v["maison"]["eur"],
    }
    return resultat


def _dates_du_mois(annee: int, mois: int, jusqu_a: date | None = None) -> list[date]:
    jour = date(annee, mois, 1)
    dates = []
    while jour.month == mois and (jusqu_a is None or jour <= jusqu_a):
        dates.append(jour)
        jour += timedelta(days=1)
    return dates


async def async_mois(hass: HomeAssistant, data: EnergyCostData, annee: int, mois: int) -> dict:
    """Un mois jour par jour, et le même mois un an plus tôt (maison seule)."""
    aujourd_hui = dt_util.now().date()
    dates = _dates_du_mois(annee, mois, aujourd_hui)
    jours = await _jours(hass, data, dates)
    resultat = calculer_mois(
        annee, mois, [jours[j] for j in dates], aujourd_hui, data.abonnement_annuel
    )

    precedente = None
    dates_prec = _dates_du_mois(annee - 1, mois, aujourd_hui)
    if dates_prec:
        jours_prec = await _jours(hass, data, dates_prec)
        avec_donnees = [j for j in jours_prec.values() if not j.get("sans_donnees")]
        kwh = sum(j["maison"]["kwh"] for j in avec_donnees)
        eurs = [j["maison"]["eur"] for j in avec_donnees]
        if kwh > 0:
            precedente = {
                "kwh": kwh,
                "eur": None if any(e is None for e in eurs) else sum(eurs),
            }
    resultat["annee_precedente"] = precedente
    return resultat


async def async_configuration(hass: HomeAssistant, data: EnergyCostData, admin: bool) -> dict:
    """Ce que le calcul utilise, avec la dernière mesure et le prix de chaque ligne.

    Hors administrateur, les listes `a_suivre` et `masquees` sont vides.
    """
    stats = [c.stat_energie for c in data.compteurs]
    stats += [a.stat_energie for a in data.appareils]
    stats += [g.stat_energie for g in data.groupes if g.stat_energie]
    reference = await derniere_heure_compilee(hass, data.compteurs)
    dernieres = await lire_dernieres(hass, stats)
    maintenant = dt_util.now()
    prix = await lire_prix_compteurs(hass, data.compteurs, maintenant)
    # Les mesures à suivre et masquées ne servent qu'à l'administrateur.
    a_suivre: list[dict] = []
    masquees: list[dict] = []
    if admin:
        statistiques = await lire_statistiques(hass)
        noms: dict[str, str | None] = {}
        for sid, meta in statistiques.items():
            etat = hass.states.get(sid)
            noms[sid] = (etat.attributes.get("friendly_name") if etat else None) or meta.get("name")
        a_suivre, masquees = mesures_a_suivre(statistiques, data.document, noms)
    return decrire_configuration(
        data.compteurs,
        data.appareils,
        data.groupes,
        data.plafond,
        data.abonnement_annuel,
        dernieres,
        reference,
        prix,
        maintenant,
        groupes_vides=data.groupes_vides,
        a_suivre=a_suivre,
        masquees=masquees,
    )


def _donnees(hass: HomeAssistant) -> EnergyCostData | None:
    entrees = hass.config_entries.async_loaded_entries(DOMAIN)
    return entrees[0].runtime_data if entrees else None


@websocket_api.websocket_command(
    {vol.Required("type"): "energy_cost/day", vol.Required("date"): str}
)
@websocket_api.async_response
async def ws_jour(
    hass: HomeAssistant, connection: websocket_api.ActiveConnection, msg: dict[str, Any]
) -> None:
    """Renvoie une journée."""
    data = _donnees(hass)
    if data is None:
        connection.send_error(msg["id"], "not_loaded", "Energy Cost n'est pas chargé")
        return
    try:
        jour = date.fromisoformat(msg["date"])
    except ValueError:
        connection.send_error(msg["id"], "invalid_format", "Date attendue : AAAA-MM-JJ")
        return
    connection.send_result(msg["id"], await async_jour(hass, data, jour))


@websocket_api.websocket_command(
    {
        vol.Required("type"): "energy_cost/month",
        vol.Required("year"): int,
        vol.Required("month"): int,
    }
)
@websocket_api.async_response
async def ws_mois(
    hass: HomeAssistant, connection: websocket_api.ActiveConnection, msg: dict[str, Any]
) -> None:
    """Renvoie un mois."""
    data = _donnees(hass)
    if data is None:
        connection.send_error(msg["id"], "not_loaded", "Energy Cost n'est pas chargé")
        return
    try:
        date(msg["year"], msg["month"], 1)
    except ValueError:
        connection.send_error(msg["id"], "invalid_format", "Mois attendu : 1 à 12")
        return
    connection.send_result(msg["id"], await async_mois(hass, data, msg["year"], msg["month"]))


@websocket_api.websocket_command({vol.Required("type"): "energy_cost/config"})
@websocket_api.async_response
async def ws_configuration(
    hass: HomeAssistant, connection: websocket_api.ActiveConnection, msg: dict[str, Any]
) -> None:
    """Renvoie la configuration utilisée par le calcul."""
    data = _donnees(hass)
    if data is None:
        connection.send_error(msg["id"], "not_loaded", "Energy Cost n'est pas chargé")
        return
    connection.send_result(
        msg["id"], await async_configuration(hass, data, connection.user.is_admin)
    )


@callback
def async_enregistrer(hass: HomeAssistant) -> None:
    """Enregistre les commandes une fois par démarrage de HA."""
    domaine = hass.data.setdefault(DOMAIN, {})
    if domaine.get(CLE_ENREGISTRE):
        return
    websocket_api.async_register_command(hass, ws_jour)
    websocket_api.async_register_command(hass, ws_mois)
    websocket_api.async_register_command(hass, ws_configuration)
    from .ecriture import COMMANDES

    for commande in COMMANDES:
        websocket_api.async_register_command(hass, commande)
    domaine[CLE_ENREGISTRE] = True
