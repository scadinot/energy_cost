"""Calcul pur : séries horaires, prix de chaque heure, agrégats jour et mois.

Aucune dépendance à Home Assistant ici : les séries arrivent déjà lues par
`sources.py`, ce module ne fait que compter.
"""
from __future__ import annotations

from dataclasses import dataclass
from datetime import date, datetime, time, timedelta, timezone
from zoneinfo import ZoneInfo

# Début de l'heure (timestamp UTC) → variation de la statistique sur l'heure.
Serie = dict[float, float]

UNE_HEURE = timedelta(hours=1)
DEBUT_HP = 6  # heures pleines et nouveau jour Tempo
FIN_HP = 22  # heures creuses


@dataclass(frozen=True)
class Compteur:
    """Un index de la maison, sa statistique de coût et sa période tarifaire."""

    stat_energie: str
    stat_cout: str | None
    periode: str


@dataclass(frozen=True)
class Appareil:
    """Un appareil mesuré."""

    id: str
    nom: str
    stat_energie: str


@dataclass(frozen=True)
class Saut:
    """Variation horaire écartée parce qu'au-delà du plafond."""

    statistic_id: str
    debut: datetime
    valeur: float


def nettoyer(statistic_id: str, serie: Serie, plafond: float) -> tuple[Serie, list[Saut]]:
    """Compte 0 une variation négative et écarte celles au-delà du plafond."""
    propre: Serie = {}
    sauts: list[Saut] = []
    for debut, valeur in serie.items():
        if valeur is None:
            continue
        if valeur > plafond:
            sauts.append(
                Saut(statistic_id, datetime.fromtimestamp(debut, timezone.utc), valeur)
            )
            continue
        propre[debut] = max(valeur, 0.0)
    return propre, sauts


def heures_du_jour(jour: date, tz: ZoneInfo) -> list[datetime]:
    """Débuts d'heure locaux du jour civil, de 0 h au lendemain 0 h exclu.

    On avance d'une heure en UTC pour traverser les changements d'heure sans
    doublon ni trou (23 ou 25 heures).
    """
    debut = datetime.combine(jour, time(0), tz).astimezone(timezone.utc)
    fin = datetime.combine(jour + timedelta(days=1), time(0), tz).astimezone(
        timezone.utc
    )
    heures = []
    courant = debut
    while courant < fin:
        heures.append(courant.astimezone(tz))
        courant += UNE_HEURE
    return heures


def jour_tempo(debut: datetime) -> date:
    """Date du jour Tempo (6 h → 6 h) auquel appartient une heure locale."""
    if debut.hour < DEBUT_HP:
        return debut.date() - timedelta(days=1)
    return debut.date()
