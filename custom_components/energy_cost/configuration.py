"""Description de la configuration utilisée par le calcul (écran « Configuration »).

Fonction pure : elle met en forme ce que l'extension a chargé, les dernières
mesures lues dans le recorder et les prix de référence. L'état d'une mesure
(à jour, muette) est décidé par le panneau.
"""
from __future__ import annotations

import unicodedata
from collections.abc import Mapping
from datetime import date, datetime

from .calcul import Appareil, Compteur, Groupe
from .const import DOC_APPAREILS, DOC_COMPTEURS, DOC_GROUPES, DOC_MASQUEES, PERIODES
from .regles import est_energie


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


def mesures_a_suivre(
    stats: dict[str, dict], document: Mapping, noms: Mapping[str, str | None]
) -> tuple[list[dict], list[dict]]:
    """Mesures d'énergie du recorder à suivre, puis celles que l'utilisateur a masquées.

    Sont écartées les statistiques déjà utilisées (compteurs, appareils, groupes,
    groupes vides compris) et celles qui ne sont pas de l'énergie.
    """
    utilisees = {
        element.get("stat_energie")
        for cle in (DOC_COMPTEURS, DOC_APPAREILS, DOC_GROUPES)
        for element in document.get(cle, [])
    }
    masquees = set(document.get(DOC_MASQUEES, []))

    def ligne(sid: str) -> dict:
        return {"statistic_id": sid, "nom": noms.get(sid) or sid}

    candidates = [sid for sid, meta in stats.items() if est_energie(meta) and sid not in utilisees]
    a_suivre = [ligne(s) for s in candidates if s not in masquees]
    cachees = [ligne(s) for s in candidates if s in masquees]
    cle = lambda ligne: _cle_nom(ligne["nom"], ligne["statistic_id"])  # noqa: E731
    return sorted(a_suivre, key=cle), sorted(cachees, key=cle)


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
    *,
    groupes_vides: list[Groupe] = (),
    a_suivre: list[dict] = (),
    masquees: list[dict] = (),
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
                "id": compteur.id,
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
    for groupe in sorted([*groupes, *groupes_vides], key=lambda g: _cle_nom(g.nom, g.id)):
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
        "a_suivre": list(a_suivre),
        "masquees": list(masquees),
    }
