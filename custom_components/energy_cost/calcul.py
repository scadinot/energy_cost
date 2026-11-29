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


# Période → (prix, date du jour d'où il vient).
PrixReference = dict[str, tuple[float, date]]


@dataclass(frozen=True)
class PrixHeure:
    """Période, prix et import de la maison pour une heure."""

    periode: str | None
    prix: float | None
    source: str  # "mesure", "repris" ou "inconnu"
    repris_du: date | None
    maison_kwh: float
    maison_eur: float | None


def _couleur(periode: str) -> str | None:
    """Couleur Tempo d'une période (`None` pour `base`)."""
    return None if periode == "base" else periode.split("_")[0]


def _est_hp(debut: datetime) -> bool:
    return DEBUT_HP <= debut.hour < FIN_HP


def _prix_mesures(
    compteurs: list[Compteur], energie: dict[str, Serie], couts: dict[str, Serie]
) -> dict[str, list[tuple[float, float]]]:
    """Pour chaque période, (heure, € ÷ kWh) des heures où son index a bougé."""
    cumul: dict[str, dict[float, list[float]]] = {}
    for compteur in compteurs:
        if compteur.stat_cout is None:
            continue
        cout = couts.get(compteur.stat_energie, {})
        for debut, kwh in energie.get(compteur.stat_energie, {}).items():
            eur = cout.get(debut)
            if kwh <= 0 or eur is None:
                continue
            somme = cumul.setdefault(compteur.periode, {}).setdefault(debut, [0.0, 0.0])
            somme[0] += kwh
            somme[1] += eur
    return {
        periode: sorted((debut, eur / kwh) for debut, (kwh, eur) in heures.items())
        for periode, heures in cumul.items()
    }


def _kwh_par_jour_tempo(
    compteurs: list[Compteur], energie: dict[str, Serie], tz: ZoneInfo
) -> dict[date, dict[str, float]]:
    """kWh importés par période, pour chaque jour Tempo de la fenêtre."""
    par_jour: dict[date, dict[str, float]] = {}
    for compteur in compteurs:
        for debut, kwh in energie.get(compteur.stat_energie, {}).items():
            if kwh <= 0:
                continue
            jour = jour_tempo(datetime.fromtimestamp(debut, tz))
            periodes = par_jour.setdefault(jour, {})
            periodes[compteur.periode] = periodes.get(compteur.periode, 0.0) + kwh
    return par_jour


def _periode_sans_import(debut: datetime, kwh_du_jour: dict[str, float]) -> str | None:
    """Période d'une heure sans import : couleur du jour Tempo et horloge."""
    par_couleur: dict[str, float] = {}
    for periode, kwh in kwh_du_jour.items():
        couleur = _couleur(periode)
        if couleur is not None:
            par_couleur[couleur] = par_couleur.get(couleur, 0.0) + kwh
    if par_couleur:
        couleur = max(par_couleur, key=par_couleur.__getitem__)
        return f"{couleur}_{'hp' if _est_hp(debut) else 'hc'}"
    if "base" in kwh_du_jour:
        return "base"
    return None


def prix_des_heures(
    heures: list[datetime],
    compteurs: list[Compteur],
    energie: dict[str, Serie],
    couts: dict[str, Serie],
    references: PrixReference,
) -> dict[datetime, PrixHeure]:
    """Période et prix de chaque heure (spec § 5.2).

    `energie` et `couts` sont indexés par l'index (`stat_energie`) du compteur
    et couvrent la fenêtre veille 6 h → lendemain 6 h.
    """
    if not heures:
        return {}
    tz = heures[0].tzinfo
    mesures = _prix_mesures(compteurs, energie, couts)
    par_jour = _kwh_par_jour_tempo(compteurs, energie, tz)
    resultat: dict[datetime, PrixHeure] = {}

    for debut in heures:
        instant = debut.timestamp()
        bouges = []
        for compteur in compteurs:
            kwh = energie.get(compteur.stat_energie, {}).get(instant, 0.0)
            if kwh > 0:
                bouges.append((compteur, kwh))
        maison_kwh = sum(kwh for _, kwh in bouges)

        if bouges:
            periode = max(bouges, key=lambda b: b[1])[0].periode
            kwh_prix = eur_prix = 0.0
            for compteur, kwh in bouges:
                eur = (
                    couts.get(compteur.stat_energie, {}).get(instant)
                    if compteur.stat_cout
                    else None
                )
                if eur is not None:
                    kwh_prix += kwh
                    eur_prix += eur
            if kwh_prix > 0:
                prix = eur_prix / kwh_prix
                eur_maison = eur_prix + (maison_kwh - kwh_prix) * prix
                resultat[debut] = PrixHeure(
                    periode, prix, "mesure", None, maison_kwh, eur_maison
                )
            else:
                resultat[debut] = PrixHeure(
                    periode, None, "inconnu", None, maison_kwh, None
                )
            continue

        # Rien importé : la période vient du jour Tempo, le prix d'une autre heure.
        periode = _periode_sans_import(debut, par_jour.get(jour_tempo(debut), {}))
        prix, source, repris_du = None, "inconnu", None
        if periode is not None and mesures.get(periode):
            proche, prix = min(mesures[periode], key=lambda m: abs(m[0] - instant))
            jour_proche = datetime.fromtimestamp(proche, tz).date()
            if jour_proche == debut.date():
                source = "mesure"
            else:
                source, repris_du = "repris", jour_proche
        elif periode is not None and periode in references:
            prix, repris_du = references[periode]
            source = "repris"
        resultat[debut] = PrixHeure(periode, prix, source, repris_du, 0.0, 0.0)

    return resultat
