"""Lecture des statistiques longue durée du recorder (lecture seule)."""
from __future__ import annotations

from collections.abc import Iterable
from datetime import date, datetime, time, timedelta, timezone
from zoneinfo import ZoneInfo

from homeassistant.components.recorder import get_instance
from homeassistant.components.recorder.statistics import (
    get_last_statistics,
    statistics_during_period,
)
from homeassistant.core import HomeAssistant

from .calcul import DEBUT_HP, Appareil, Compteur, Groupe, Mesure, PrixReference, Serie

UNITES = {"energy": "kWh"}
JOURS_REFERENCE = 60
KWH_MINIMUM_REFERENCE = 0.01


def fenetre_jour(jour: date, tz: ZoneInfo) -> tuple[datetime, datetime]:
    """Veille 6 h → lendemain 6 h : de quoi lire la couleur des jours Tempo."""
    debut = datetime.combine(jour - timedelta(days=1), time(DEBUT_HP), tz)
    fin = datetime.combine(jour + timedelta(days=1), time(DEBUT_HP), tz)
    return debut, fin


async def _pendant(
    hass: HomeAssistant, debut: datetime, fin: datetime, ids: set[str], periode: str
) -> dict[str, list[dict]]:
    if not ids:
        return {}
    return await get_instance(hass).async_add_executor_job(
        statistics_during_period, hass, debut, fin, ids, periode, UNITES, {"change"}
    )


async def _derniere_ligne(hass: HomeAssistant, statistic_id: str) -> dict | None:
    lignes = await get_instance(hass).async_add_executor_job(
        get_last_statistics, hass, 1, statistic_id, True, {"sum"}
    )
    rangees = lignes.get(statistic_id) or []
    return rangees[0] if rangees else None


def _fin(ligne: dict) -> datetime:
    fin = ligne.get("end")
    if fin is None:
        fin = ligne["start"] + 3600
    return datetime.fromtimestamp(fin, timezone.utc)


def _en_serie(lignes: list[dict]) -> Serie:
    return {
        ligne["start"]: ligne["change"]
        for ligne in lignes
        if ligne.get("change") is not None
    }


async def lire_mesure(
    hass: HomeAssistant,
    compteurs: list[Compteur],
    appareils: list[Appareil],
    debut: datetime,
    fin: datetime,
    groupes: list[Groupe] | tuple[Groupe, ...] = (),
) -> Mesure:
    """Variations horaires des index, de leurs coûts, des appareils et des groupes, en un appel."""
    ids = {c.stat_energie for c in compteurs}
    ids |= {c.stat_cout for c in compteurs if c.stat_cout}
    stats_mesurees = [a.stat_energie for a in appareils]
    stats_mesurees += [g.stat_energie for g in groupes if g.stat_energie]
    ids |= set(stats_mesurees)
    lignes = await _pendant(hass, debut, fin, ids, "hour")
    series = {sid: _en_serie(rangees) for sid, rangees in lignes.items()}

    derniere: dict[str, datetime | None] = {}
    for stat in dict.fromkeys(stats_mesurees):
        if series.get(stat):
            continue
        ligne = await _derniere_ligne(hass, stat)
        derniere[stat] = None if ligne is None else _fin(ligne)
    return Mesure(series=series, derniere=derniere)


async def lire_dernieres(
    hass: HomeAssistant, stats: Iterable[str]
) -> dict[str, datetime | None]:
    """Fin de la dernière ligne horaire de chaque statistique (`None` = jamais mesurée)."""
    dernieres: dict[str, datetime | None] = {}
    for stat in dict.fromkeys(stats):
        ligne = await _derniere_ligne(hass, stat)
        dernieres[stat] = None if ligne is None else _fin(ligne)
    return dernieres


async def _prix_du_dernier_jour(
    hass: HomeAssistant, compteurs: list[Compteur], avant: datetime
) -> dict[str, tuple[float, date, float]]:
    """Par statistique d'énergie : prix, jour et début du dernier jour servi (60 jours)."""
    avec_cout = [c for c in compteurs if c.stat_cout]
    ids = {c.stat_energie for c in avec_cout} | {c.stat_cout for c in avec_cout}
    lignes = await _pendant(hass, avant - timedelta(days=JOURS_REFERENCE), avant, ids, "day")
    tz = ZoneInfo(hass.config.time_zone)
    prix: dict[str, tuple[float, date, float]] = {}
    for compteur in avec_cout:
        cout = _en_serie(lignes.get(compteur.stat_cout, []))
        for debut, kwh in _en_serie(lignes.get(compteur.stat_energie, [])).items():
            eur = cout.get(debut)
            if kwh <= KWH_MINIMUM_REFERENCE or eur is None:
                continue
            connu = prix.get(compteur.stat_energie)
            if connu is None or debut > connu[2]:
                jour = datetime.fromtimestamp(debut, tz).date()
                prix[compteur.stat_energie] = (eur / kwh, jour, debut)
    return prix


async def lire_prix_compteurs(
    hass: HomeAssistant, compteurs: list[Compteur], avant: datetime
) -> dict[str, tuple[float, date]]:
    """Prix de chaque compteur (par statistique d'énergie) au dernier jour où il a servi.

    Un compteur sans statistique de coût, ou qui n'a pas servi, est absent.
    """
    prix = await _prix_du_dernier_jour(hass, compteurs, avant)
    return {stat: (valeur, jour) for stat, (valeur, jour, _) in prix.items()}


async def lire_references(
    hass: HomeAssistant, compteurs: list[Compteur], avant: datetime
) -> PrixReference:
    """Prix de chaque période au dernier jour des 60 précédents où elle a servi."""
    par_compteur = await _prix_du_dernier_jour(hass, compteurs, avant)
    references: dict[str, tuple[float, date, float]] = {}
    for compteur in compteurs:
        connu = par_compteur.get(compteur.stat_energie)
        if connu is None:
            continue
        actuel = references.get(compteur.periode)
        if actuel is None or connu[2] > actuel[2]:
            references[compteur.periode] = connu
    return {periode: (prix, jour) for periode, (prix, jour, _) in references.items()}


async def derniere_heure_compilee(
    hass: HomeAssistant, compteurs: list[Compteur]
) -> datetime | None:
    """Fin de la plus récente ligne horaire des index de la maison."""
    fins = []
    for compteur in compteurs:
        ligne = await _derniere_ligne(hass, compteur.stat_energie)
        if ligne is not None:
            fins.append(_fin(ligne))
    return max(fins, default=None)
