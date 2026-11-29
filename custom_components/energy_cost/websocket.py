"""Commandes WebSocket `energy_cost/day` et `energy_cost/month`."""
from __future__ import annotations

from datetime import date, datetime, time, timedelta
from typing import TYPE_CHECKING, Any
from zoneinfo import ZoneInfo

import voluptuous as vol
from homeassistant.components import websocket_api
from homeassistant.core import HomeAssistant, callback
from homeassistant.util import dt as dt_util

from .calcul import calculer_jour, calculer_mois
from .const import DOMAIN
from .sources import derniere_heure_compilee, fenetre_jour, lire_mesure, lire_references

if TYPE_CHECKING:
    from . import EnergyCostData

# Un jour passé ne change plus deux heures après minuit (statistiques compilées).
DELAI_CACHE = timedelta(hours=2)
CLE_ENREGISTRE = "websocket_enregistre"


def _fin_du_jour(jour: date, tz: ZoneInfo) -> datetime:
    return datetime.combine(jour + timedelta(days=1), time(0), tz)


async def _limite(hass: HomeAssistant, data: EnergyCostData) -> datetime:
    """Premier début d'heure pas encore compilé."""
    derniere = await derniere_heure_compilee(hass, data.compteurs)
    if derniere is not None:
        return derniere
    return dt_util.now().replace(minute=0, second=0, microsecond=0)


async def _jours(
    hass: HomeAssistant, data: EnergyCostData, dates: list[date]
) -> dict[date, dict]:
    """Calcule les jours demandés ; les jours finis vont au cache.

    Les jours absents du cache sont lus en un seul appel au recorder.
    """
    tz = ZoneInfo(hass.config.time_zone)
    resultats = {j: data.cache[j] for j in dates if j in data.cache}
    manquants = sorted(j for j in dates if j not in data.cache)
    if not manquants:
        return resultats

    limite_globale = await _limite(hass, data)
    debut, _ = fenetre_jour(manquants[0], tz)
    _, fin = fenetre_jour(manquants[-1], tz)
    mesure = await lire_mesure(hass, data.compteurs, data.appareils, debut, fin)
    maintenant = dt_util.now()

    for jour in manquants:
        fin_jour = _fin_du_jour(jour, tz)
        limite = limite_globale if limite_globale < fin_jour else None

        def calculer(references: dict) -> dict:
            return calculer_jour(
                jour,
                tz,
                data.compteurs,
                data.appareils,
                mesure,
                references,
                data.plafond,
                data.abonnement_annuel,
                limite,
            )

        resultat = calculer({})
        # Les prix de référence ne sont lus que si une heure en a besoin.
        if any(h["prix"] is None and h["periode"] for h in resultat["heures"]):
            references = await lire_references(
                hass, data.compteurs, fenetre_jour(jour, tz)[0]
            )
            if references:
                resultat = calculer(references)
        if limite is None and fin_jour + DELAI_CACHE <= maintenant:
            data.cache[jour] = resultat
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


@callback
def async_enregistrer(hass: HomeAssistant) -> None:
    """Enregistre les commandes une fois par démarrage de HA."""
    domaine = hass.data.setdefault(DOMAIN, {})
    if domaine.get(CLE_ENREGISTRE):
        return
    websocket_api.async_register_command(hass, ws_jour)
    websocket_api.async_register_command(hass, ws_mois)
    domaine[CLE_ENREGISTRE] = True
