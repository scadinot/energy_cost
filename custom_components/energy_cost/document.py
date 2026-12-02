"""Document de configuration (0.4.0) : construction depuis les sous-entrées et lecture."""
from __future__ import annotations

from collections.abc import Iterable, Mapping
from dataclasses import dataclass

from .calcul import Appareil, Compteur, Groupe
from .const import (
    CLE_AVANT,
    CONF_ABONNEMENT,
    CONF_ID,
    CONF_MEMBRES,
    CONF_NOM,
    CONF_NOM_RESTE,
    CONF_PERIODE,
    CONF_PLAFOND,
    CONF_STAT_COUT,
    CONF_STAT_ENERGIE,
    DOC_APPAREILS,
    DOC_COMPTEURS,
    DOC_GROUPES,
    DOC_MASQUEES,
    NOM_RESTE_DEFAUT,
    PERIODES,
    PLAFOND_DEFAUT,
    SOUS_ENTREE_APPAREIL,
    SOUS_ENTREE_COMPTEUR,
    SOUS_ENTREE_GROUPE,
)


def document_vide() -> dict:
    """Document sans rien de configuré : plafond par défaut, pas d'abonnement."""
    return {
        CONF_PLAFOND: PLAFOND_DEFAUT,
        DOC_COMPTEURS: [],
        DOC_APPAREILS: [],
        DOC_GROUPES: [],
        DOC_MASQUEES: [],
    }


def _texte(valeur, *, vide: bool = False) -> bool:
    return isinstance(valeur, str) and (vide or bool(valeur.strip()))


def _verifier(type_: str, ident, _titre, d: Mapping) -> None:
    """Sous-entrée 0.3 exploitable telle quelle, sinon `ValueError` (la migration n'écrit rien)."""
    if not _texte(ident):
        raise ValueError(f"identifiant de sous-entrée invalide : {ident!r}")
    if type_ == SOUS_ENTREE_COMPTEUR:
        ok = (
            d.get(CONF_PERIODE) in PERIODES
            and _texte(d.get(CONF_STAT_ENERGIE))
            and (d.get(CONF_STAT_COUT) is None or _texte(d.get(CONF_STAT_COUT), vide=True))
        )
    elif type_ == SOUS_ENTREE_APPAREIL:
        ok = _texte(d.get(CONF_NOM)) and _texte(d.get(CONF_STAT_ENERGIE))
    elif type_ == SOUS_ENTREE_GROUPE:
        membres = d.get(CONF_MEMBRES, [])
        ok = (
            _texte(d.get(CONF_NOM))
            and (d.get(CONF_STAT_ENERGIE) is None or _texte(d.get(CONF_STAT_ENERGIE), vide=True))
            and (d.get(CONF_NOM_RESTE) is None or _texte(d.get(CONF_NOM_RESTE), vide=True))
            and isinstance(membres, list)
            and all(_texte(m) for m in membres)
        )
    else:
        raise ValueError(f"type de sous-entrée inconnu : {type_!r}")
    if not ok:
        raise ValueError(f"sous-entrée {type_} {ident} invalide")


def depuis_sous_entrees(
    sous_entrees: Iterable[tuple[str, str, str, Mapping]], options: Mapping
) -> tuple[dict, dict]:
    """Document issu des sous-entrées (type, id, titre, données) et copie « avant 0.4 ».

    Les membres de groupe qui ne désignent aucun appareil sont retirés.
    """
    sous_entrees = list(sous_entrees)
    for sous_entree in sous_entrees:
        _verifier(*sous_entree)
    doc = document_vide()
    doc[CONF_PLAFOND] = float(options.get(CONF_PLAFOND, PLAFOND_DEFAUT))
    if options.get(CONF_ABONNEMENT) is not None:
        doc[CONF_ABONNEMENT] = options[CONF_ABONNEMENT]
    ids_appareils = {i for t, i, _, _ in sous_entrees if t == SOUS_ENTREE_APPAREIL}
    for type_, ident, _titre, d in sous_entrees:
        if type_ == SOUS_ENTREE_COMPTEUR:
            doc[DOC_COMPTEURS].append(
                {
                    CONF_ID: ident,
                    CONF_PERIODE: d[CONF_PERIODE],
                    CONF_STAT_ENERGIE: d[CONF_STAT_ENERGIE],
                    CONF_STAT_COUT: d.get(CONF_STAT_COUT) or None,
                }
            )
        elif type_ == SOUS_ENTREE_APPAREIL:
            doc[DOC_APPAREILS].append(
                {CONF_ID: ident, CONF_NOM: d[CONF_NOM], CONF_STAT_ENERGIE: d[CONF_STAT_ENERGIE]}
            )
        elif type_ == SOUS_ENTREE_GROUPE:
            doc[DOC_GROUPES].append(
                {
                    CONF_ID: ident,
                    CONF_NOM: d[CONF_NOM],
                    CONF_STAT_ENERGIE: d.get(CONF_STAT_ENERGIE) or None,
                    CONF_MEMBRES: [m for m in d.get(CONF_MEMBRES, []) if m in ids_appareils],
                    CONF_NOM_RESTE: d.get(CONF_NOM_RESTE) or NOM_RESTE_DEFAUT,
                }
            )
    copie = {
        "options": dict(options),
        "sous_entrees": [
            {"type": t, "id": i, "titre": titre, "donnees": dict(d)}
            for t, i, titre, d in sous_entrees
        ],
    }
    return doc, copie


@dataclass(frozen=True)
class Lecture:
    """Document lu sous la forme que le calcul consomme."""

    compteurs: list[Compteur]
    appareils: list[Appareil]
    groupes: list[Groupe]  # pour le calcul : membres connus, groupes vides exclus
    groupes_vides: list[Groupe]  # sans compteur ni membre connu, pour l'affichage
    plafond: float
    abonnement_annuel: float | None


def lire(document: Mapping) -> Lecture:
    """Lit le document ; membres disparus retirés, groupes vides mis à part."""
    compteurs = [
        Compteur(
            c[CONF_STAT_ENERGIE],
            c.get(CONF_STAT_COUT) or None,
            c[CONF_PERIODE],
            c.get(CONF_ID, ""),
        )
        for c in document.get(DOC_COMPTEURS, [])
    ]
    appareils = [
        Appareil(a[CONF_ID], a[CONF_NOM], a[CONF_STAT_ENERGIE])
        for a in document.get(DOC_APPAREILS, [])
    ]
    ids = {a.id for a in appareils}
    groupes: list[Groupe] = []
    groupes_vides: list[Groupe] = []
    for g in document.get(DOC_GROUPES, []):
        stat = g.get(CONF_STAT_ENERGIE) or None
        membres = tuple(m for m in g.get(CONF_MEMBRES, []) if m in ids)
        groupe = Groupe(
            g[CONF_ID], g[CONF_NOM], stat, membres, g.get(CONF_NOM_RESTE) or NOM_RESTE_DEFAUT
        )
        (groupes if stat is not None or membres else groupes_vides).append(groupe)
    # Plafond absent ou nul : valeur par défaut (jamais `float(None)`).
    plafond = document.get(CONF_PLAFOND)
    return Lecture(
        compteurs=compteurs,
        appareils=appareils,
        groupes=groupes,
        groupes_vides=groupes_vides,
        plafond=PLAFOND_DEFAUT if plafond is None else float(plafond),
        abonnement_annuel=document.get(CONF_ABONNEMENT),
    )
