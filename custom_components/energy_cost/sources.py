"""Lecture des statistiques longue durée du recorder (lecture seule)."""
from __future__ import annotations

from collections.abc import Iterable
from datetime import date, datetime, time, timedelta, timezone
from typing import NamedTuple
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


class PrixDuJour(NamedTuple):
    """Prix moyen d'un compteur sur un jour où il a servi."""

    stat_energie: str
    periode: str
    debut: float  # début du jour (timestamp)
    jour: date
    prix: float


async def lire_prix_journaliers(
    hass: HomeAssistant, compteurs: list[Compteur], debut: datetime, fin: datetime
) -> list[PrixDuJour]:
    """Prix de chaque compteur avec coût, jour par jour, sur [debut, fin), en un appel.

    Ordre : compteur par compteur (ordre de la configuration), puis jour par jour.
    """
    avec_cout = [c for c in compteurs if c.stat_cout]
    ids = {c.stat_energie for c in avec_cout} | {c.stat_cout for c in avec_cout}
    lignes = await _pendant(hass, debut, fin, ids, "day")
    tz = ZoneInfo(hass.config.time_zone)
    prix = []
    for compteur in avec_cout:
        cout = _en_serie(lignes.get(compteur.stat_cout, []))
        energie = _en_serie(lignes.get(compteur.stat_energie, []))
        for t in sorted(energie):
            kwh, eur = energie[t], cout.get(t)
            if kwh <= KWH_MINIMUM_REFERENCE or eur is None:
                continue
            jour = datetime.fromtimestamp(t, tz).date()
            prix.append(PrixDuJour(compteur.stat_energie, compteur.periode, t, jour, eur / kwh))
    return prix


def debut_historique(avant: datetime) -> datetime:
    """Début du jour local tombant 60 jours avant `avant`.

    Les agrégats journaliers commencent à minuit : le jour où tombe la borne est
    gardé en entier, sans quoi son prix serait écarté pour quelques heures.
    """
    return datetime.combine(
        (avant - timedelta(days=JOURS_REFERENCE)).date(), time.min, avant.tzinfo
    )


def _plus_recents(
    historique: list[PrixDuJour], avant: datetime, cle
) -> dict[str, tuple[float, date]]:
    """Le prix le plus récent par clé, parmi les 60 jours qui précèdent `avant`."""
    t1 = avant.timestamp()
    t0 = debut_historique(avant).timestamp()
    choisis: dict[str, PrixDuJour] = {}
    for ligne in historique:
        if not t0 <= ligne.debut < t1:
            continue
        connu = choisis.get(cle(ligne))
        if connu is None or ligne.debut > connu.debut:
            choisis[cle(ligne)] = ligne
    return {k: (ligne.prix, ligne.jour) for k, ligne in choisis.items()}


def references_avant(historique: list[PrixDuJour], avant: datetime) -> PrixReference:
    """Prix de chaque période au dernier jour des 60 précédant `avant` où elle a servi."""
    return _plus_recents(historique, avant, lambda ligne: ligne.periode)


async def lire_prix_compteurs(
    hass: HomeAssistant, compteurs: list[Compteur], avant: datetime
) -> dict[str, tuple[float, date]]:
    """Prix de chaque compteur (par statistique d'énergie) au dernier jour où il a servi.

    Un compteur sans statistique de coût, ou qui n'a pas servi, est absent.
    """
    historique = await lire_prix_journaliers(hass, compteurs, debut_historique(avant), avant)
    return _plus_recents(historique, avant, lambda ligne: ligne.stat_energie)


async def lire_references(
    hass: HomeAssistant, compteurs: list[Compteur], avant: datetime
) -> PrixReference:
    """Prix de chaque période au dernier jour des 60 précédents où elle a servi."""
    historique = await lire_prix_journaliers(hass, compteurs, debut_historique(avant), avant)
    return references_avant(historique, avant)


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
