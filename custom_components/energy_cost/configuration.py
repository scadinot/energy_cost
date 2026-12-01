"""Description de la configuration utilisée par le calcul (écran « Configuration »).

Fonction pure : elle met en forme ce que l'extension a chargé, les dernières
mesures lues dans le recorder et les prix de référence. L'état d'une mesure
(à jour, muette) est décidé par le panneau.
"""
from __future__ import annotations

import unicodedata
from datetime import date, datetime

from .calcul import Appareil, Compteur, Groupe
from .const import PERIODES


def _cle_nom(nom: str, ident: str) -> tuple[str, str]:
    """Tri par nom sans tenir compte des accents ni de la casse."""
    sans_accents = "".join(
        c for c in unicodedata.normalize("NFKD", nom) if not unicodedata.combining(c)
    )
    return sans_accents.casefold(), ident


def _iso(moment: datetime | None) -> str | None:
    return None if moment is None else moment.isoformat()


def _appareil(appareil: Appareil, dernieres: dict[str, datetime | None]) -> dict:
    return {
        "id": appareil.id,
        "nom": appareil.nom,
        "stat_energie": appareil.stat_energie,
        "derniere": _iso(dernieres.get(appareil.stat_energie)),
    }


def decrire_configuration(
    compteurs: list[Compteur],
    appareils: list[Appareil],
    groupes: list[Groupe],
    plafond: float,
    abonnement_annuel: float | None,
    dernieres: dict[str, datetime | None],
    reference: datetime | None,
    prix: dict[str, tuple[float, date]],
    maintenant: datetime,
) -> dict:
    """Compteurs, groupes et appareils seuls, avec statistique, prix et dernière mesure.

    `prix` est indexé par statistique d'énergie : chaque compteur affiche le sien.
    """
    rang = {periode: i for i, periode in enumerate(PERIODES)}
    lignes_compteurs = []
    for compteur in sorted(
        compteurs, key=lambda c: (rang.get(c.periode, len(rang)), c.stat_energie)
    ):
        connu = prix.get(compteur.stat_energie)
        lignes_compteurs.append(
            {
                "periode": compteur.periode,
                "stat_energie": compteur.stat_energie,
                "stat_cout": compteur.stat_cout,
                "prix": None if connu is None else connu[0],
                "prix_date": None if connu is None else connu[1].isoformat(),
                "derniere": _iso(dernieres.get(compteur.stat_energie)),
            }
        )

    par_id = {a.id: a for a in appareils}
    membres_ids = {m for g in groupes for m in g.membres}
    lignes_groupes = []
    for groupe in sorted(groupes, key=lambda g: _cle_nom(g.nom, g.id)):
        membres = sorted(
            (par_id[m] for m in groupe.membres if m in par_id),
            key=lambda a: _cle_nom(a.nom, a.id),
        )
        lignes_groupes.append(
            {
                "id": groupe.id,
                "nom": groupe.nom,
                "stat_energie": groupe.stat_energie,
                "nom_reste": groupe.nom_reste,
                "derniere": _iso(dernieres.get(groupe.stat_energie))
                if groupe.stat_energie
                else None,
                "membres": [_appareil(a, dernieres) for a in membres],
            }
        )

    seuls = sorted(
        (a for a in appareils if a.id not in membres_ids),
        key=lambda a: _cle_nom(a.nom, a.id),
    )
    return {
        "reference": _iso(reference),
        "maintenant": maintenant.isoformat(),
        "abonnement_annuel": abonnement_annuel,
        "plafond_kwh": plafond,
        "compteurs": lignes_compteurs,
        "groupes": lignes_groupes,
        "appareils": [_appareil(a, dernieres) for a in seuls],
    }
