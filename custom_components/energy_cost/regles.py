"""Règles d'écriture du document de configuration (0.4.0).

Chaque opération reçoit le document, ne le modifie pas, et renvoie
`(nouveau_document, identifiant_concerné)` ou lève `Refus`. Seul l'élément
modifié est contrôlé : une statistique disparue ailleurs ne bloque rien.
"""
from __future__ import annotations

import math
from copy import deepcopy

from homeassistant.components.recorder import get_instance
from homeassistant.components.recorder.statistics import list_statistic_ids
from homeassistant.core import HomeAssistant
from homeassistant.util.ulid import ulid_now

from .const import (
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
    LIBELLES,
    NOM_RESTE_DEFAUT,
)

SUFFIXE_COUT = "_cost"

MSG_NOM = "Le nom est obligatoire."
MSG_MESURE = "Choisissez une mesure."
MSG_PAS_ENERGIE = "Cette statistique n'est pas une énergie en kWh avec somme."
MSG_COMPTEUR = "Cette statistique est un compteur de la maison."
MSG_PAS_COUT = "Cette statistique n'est pas un total de coût en euros (EUR avec somme)."
MSG_PLAFOND = "Le plafond doit être supérieur à 0."
MSG_ABONNEMENT = "L'abonnement ne peut pas être négatif."
MSG_INTROUVABLE = "Élément introuvable : la configuration a peut-être changé ailleurs."


class Refus(Exception):
    """Modification refusée : `champ` (ou None) et message en français."""

    def __init__(self, champ: str | None, message: str) -> None:
        super().__init__(message)
        self.champ = champ
        self.message = message


async def lire_statistiques(hass: HomeAssistant) -> dict[str, dict]:
    """Statistiques à somme connues du recorder, par identifiant."""
    lignes = await get_instance(hass).async_add_executor_job(
        list_statistic_ids, hass, None, "sum"
    )
    return {ligne["statistic_id"]: ligne for ligne in lignes}


def est_energie(ligne: dict | None) -> bool:
    return bool(ligne and ligne.get("has_sum") and ligne.get("unit_class") == "energy")


def est_cout(ligne: dict | None) -> bool:
    """Total monétaire en euros (les `<index>_cost` du tableau Énergie sont en EUR)."""
    unite = (ligne or {}).get("statistics_unit_of_measurement")
    return bool(ligne and ligne.get("has_sum") and unite in ("EUR", "€"))


def _nom(nom: str | None) -> str:
    nom = (nom or "").strip()
    if not nom:
        raise Refus(CONF_NOM, MSG_NOM)
    return nom


def _mesure(stat: str | None) -> None:
    """Mesure d'énergie obligatoire (appareil, index d'un compteur)."""
    if not stat:
        raise Refus(CONF_STAT_ENERGIE, MSG_MESURE)


def _trouver(liste: list[dict], ident: str | None) -> dict:
    for element in liste:
        if element[CONF_ID] == ident:
            return element
    raise Refus(None, MSG_INTROUVABLE)


def _retirer_des_groupes(doc: dict, appareil: str) -> None:
    for g in doc[DOC_GROUPES]:
        g[CONF_MEMBRES] = [m for m in g.get(CONF_MEMBRES, []) if m != appareil]


def _controler_stat_energie(doc: dict, stats: dict, stat: str, moi: str | None) -> None:
    """Statistique d'un appareil ou d'un groupe : ni compteur, bien une énergie, pas déjà prise."""
    for c in doc[DOC_COMPTEURS]:
        if stat in (c[CONF_STAT_ENERGIE], c.get(CONF_STAT_COUT)):
            raise Refus(CONF_STAT_ENERGIE, MSG_COMPTEUR)
    if not est_energie(stats.get(stat)):
        raise Refus(CONF_STAT_ENERGIE, MSG_PAS_ENERGIE)
    for e in doc[DOC_APPAREILS] + doc[DOC_GROUPES]:
        if e[CONF_ID] != moi and e.get(CONF_STAT_ENERGIE) == stat:
            raise Refus(
                CONF_STAT_ENERGIE,
                f"Cette statistique est déjà utilisée par « {e[CONF_NOM]} ».",
            )


def enregistrer_appareil(
    doc: dict, stats: dict, *, id: str | None, nom: str, stat_energie: str, groupe: str | None
) -> tuple[dict, str]:
    doc = deepcopy(doc)
    nom = _nom(nom)
    if id is not None:
        appareil = _trouver(doc[DOC_APPAREILS], id)
    if groupe is not None:
        cible = _trouver(doc[DOC_GROUPES], groupe)
    _mesure(stat_energie)
    # En édition, une statistique inchangée n'est pas recontrôlée (elle a pu disparaître).
    if id is None or stat_energie != appareil.get(CONF_STAT_ENERGIE):
        _controler_stat_energie(doc, stats, stat_energie, id)
    if id is None:
        id = ulid_now()
        appareil = {CONF_ID: id}
        doc[DOC_APPAREILS].append(appareil)
    appareil[CONF_NOM] = nom
    appareil[CONF_STAT_ENERGIE] = stat_energie
    _retirer_des_groupes(doc, id)
    if groupe is not None:
        cible[CONF_MEMBRES].append(id)
    return doc, id


def supprimer_appareil(doc: dict, *, id: str) -> tuple[dict, str]:
    doc = deepcopy(doc)
    _trouver(doc[DOC_APPAREILS], id)
    doc[DOC_APPAREILS] = [a for a in doc[DOC_APPAREILS] if a[CONF_ID] != id]
    _retirer_des_groupes(doc, id)
    return doc, id


def enregistrer_groupe(
    doc: dict,
    stats: dict,
    *,
    id: str | None,
    nom: str,
    stat_energie: str | None,
    nom_reste: str | None,
    premier_membre: str | None,
) -> tuple[dict, str]:
    doc = deepcopy(doc)
    nom = _nom(nom)
    stat_energie = stat_energie or None
    if id is not None:
        groupe = _trouver(doc[DOC_GROUPES], id)
    if premier_membre is not None:
        _trouver(doc[DOC_APPAREILS], premier_membre)
    if stat_energie is not None and (id is None or stat_energie != groupe.get(CONF_STAT_ENERGIE)):
        _controler_stat_energie(doc, stats, stat_energie, id)
    if id is None:
        id = ulid_now()
        groupe = {CONF_ID: id, CONF_MEMBRES: []}
        doc[DOC_GROUPES].append(groupe)
    groupe[CONF_NOM] = nom
    groupe[CONF_STAT_ENERGIE] = stat_energie
    groupe[CONF_NOM_RESTE] = (nom_reste or "").strip() or NOM_RESTE_DEFAUT
    if premier_membre is not None:
        _retirer_des_groupes(doc, premier_membre)
        groupe[CONF_MEMBRES].append(premier_membre)
    return doc, id


def supprimer_groupe(doc: dict, *, id: str) -> tuple[dict, str]:
    doc = deepcopy(doc)
    _trouver(doc[DOC_GROUPES], id)
    doc[DOC_GROUPES] = [g for g in doc[DOC_GROUPES] if g[CONF_ID] != id]
    return doc, id


def deplacer(doc: dict, *, appareil: str, groupe: str | None) -> tuple[dict, str]:
    doc = deepcopy(doc)
    _trouver(doc[DOC_APPAREILS], appareil)
    cible = _trouver(doc[DOC_GROUPES], groupe) if groupe is not None else None
    _retirer_des_groupes(doc, appareil)
    if cible is not None:
        cible[CONF_MEMBRES].append(appareil)
    return doc, appareil


def enregistrer_compteur(
    doc: dict, stats: dict, *, id: str | None, periode: str, stat_energie: str, stat_cout: str | None
) -> tuple[dict, str]:
    doc = deepcopy(doc)
    ancien: dict = {}
    if id is not None:
        compteur = _trouver(doc[DOC_COMPTEURS], id)
        ancien = dict(compteur)
    _mesure(stat_energie)
    # En édition, une statistique inchangée n'est pas recontrôlée (elle a pu disparaître).
    if stat_energie != ancien.get(CONF_STAT_ENERGIE):
        # Un index déclaré deux fois serait compté deux fois dans la maison.
        for c in doc[DOC_COMPTEURS]:
            if c[CONF_ID] != id and c[CONF_STAT_ENERGIE] == stat_energie:
                libelle = LIBELLES.get(c[CONF_PERIODE], c[CONF_PERIODE])
                raise Refus(
                    CONF_STAT_ENERGIE,
                    f"Cette statistique est déjà utilisée par « le compteur {libelle} ».",
                )
        # L'index d'un appareil ou d'un groupe ne devient pas celui de la maison,
        # quel que soit l'ordre dans lequel ils ont été enregistrés.
        for e in doc[DOC_APPAREILS] + doc[DOC_GROUPES]:
            if e.get(CONF_STAT_ENERGIE) == stat_energie:
                raise Refus(
                    CONF_STAT_ENERGIE,
                    f"Cette statistique est déjà utilisée par « {e[CONF_NOM]} ».",
                )
        if not est_energie(stats.get(stat_energie)):
            raise Refus(CONF_STAT_ENERGIE, MSG_PAS_ENERGIE)
    cout = stat_cout or None
    if cout is not None:
        # Un index d'énergie pris pour un coût ferait lire des kWh comme des euros.
        # Un coût inchangé n'est pas recontrôlé.
        if cout != ancien.get(CONF_STAT_COUT) and (
            cout == stat_energie or not est_cout(stats.get(cout))
        ):
            raise Refus(CONF_STAT_COUT, MSG_PAS_COUT)
    else:
        jumelle = f"{stat_energie}{SUFFIXE_COUT}"
        cout = jumelle if est_cout(stats.get(jumelle)) else None
    if id is None:
        id = ulid_now()
        compteur = {CONF_ID: id}
        doc[DOC_COMPTEURS].append(compteur)
    compteur[CONF_PERIODE] = periode
    compteur[CONF_STAT_ENERGIE] = stat_energie
    compteur[CONF_STAT_COUT] = cout
    return doc, id


def supprimer_compteur(doc: dict, *, id: str) -> tuple[dict, str]:
    doc = deepcopy(doc)
    _trouver(doc[DOC_COMPTEURS], id)
    doc[DOC_COMPTEURS] = [c for c in doc[DOC_COMPTEURS] if c[CONF_ID] != id]
    return doc, id


def regler(
    doc: dict, *, abonnement_annuel: float | None, plafond_kwh: float
) -> tuple[dict, str]:
    doc = deepcopy(doc)
    # `nan <= 0` est faux : un nombre non fini est refusé avant toute comparaison.
    if plafond_kwh is None or not math.isfinite(plafond_kwh) or plafond_kwh <= 0:
        raise Refus(CONF_PLAFOND, MSG_PLAFOND)
    if abonnement_annuel is not None and (
        not math.isfinite(abonnement_annuel) or abonnement_annuel < 0
    ):
        raise Refus(CONF_ABONNEMENT, MSG_ABONNEMENT)
    doc[CONF_PLAFOND] = float(plafond_kwh)
    if abonnement_annuel is None:
        doc.pop(CONF_ABONNEMENT, None)
    else:
        doc[CONF_ABONNEMENT] = float(abonnement_annuel)
    return doc, ""


def masquer(doc: dict, *, statistic_id: str, masquee: bool) -> tuple[dict, str]:
    doc = deepcopy(doc)
    liste = [s for s in doc.get(DOC_MASQUEES, []) if s != statistic_id]
    if masquee:
        liste.append(statistic_id)
    doc[DOC_MASQUEES] = liste
    return doc, statistic_id
