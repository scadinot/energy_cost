"""Description de la configuration pour l'écran « Configuration » (spec 0.3.0)."""
from __future__ import annotations

from datetime import date, datetime, timezone

from custom_components.energy_cost.calcul import Appareil, Compteur, Groupe
from custom_components.energy_cost.configuration import decrire_configuration

REF = datetime(2026, 12, 1, 10, tzinfo=timezone.utc)
MAINTENANT = datetime(2026, 12, 1, 10, 30, tzinfo=timezone.utc)


def test_compteurs_dans_l_ordre_des_periodes():
    r = decrire_configuration(
        [Compteur("s.hp", "s.hp_cost", "bleu_hp"), Compteur("s.hc", "s.hc_cost", "bleu_hc")],
        [],
        [],
        15.0,
        245.0,
        {"s.hp": REF, "s.hc": REF},
        REF,
        {"s.hp": (0.1494, date(2026, 11, 30))},
        MAINTENANT,
    )
    assert [c["periode"] for c in r["compteurs"]] == ["bleu_hc", "bleu_hp"]
    assert r["compteurs"][1] == {
        "periode": "bleu_hp",
        "stat_energie": "s.hp",
        "stat_cout": "s.hp_cost",
        "prix": 0.1494,
        "prix_date": "2026-11-30",
        "derniere": REF.isoformat(),
    }
    assert r["compteurs"][0]["prix"] is None and r["compteurs"][0]["prix_date"] is None
    assert (r["reference"], r["plafond_kwh"], r["abonnement_annuel"]) == (
        REF.isoformat(),
        15.0,
        245.0,
    )
    assert r["maintenant"] == MAINTENANT.isoformat()


def test_groupes_et_appareils_seuls():
    odyssey = Appareil("o", "Écran Samsung Odyssey", "s.o")
    ryzen = Appareil("r", "PC Ryzen", "s.r")
    congel = Appareil("c", "Congélateur", "s.c")
    info = Groupe("g", "Informatique", "s.g", ("r", "o"), "Autres")
    r = decrire_configuration(
        [], [odyssey, ryzen, congel], [info], 15.0, None, {"s.o": REF, "s.g": None}, None, {}, MAINTENANT
    )
    assert r["appareils"] == [
        {"id": "c", "nom": "Congélateur", "stat_energie": "s.c", "derniere": None}
    ]
    g = r["groupes"][0]
    assert (g["id"], g["nom"], g["stat_energie"], g["nom_reste"], g["derniere"]) == (
        "g",
        "Informatique",
        "s.g",
        "Autres",
        None,
    )
    # Membres triés par nom, accents ignorés : « Écran » avant « PC ».
    assert [m["id"] for m in g["membres"]] == ["o", "r"]
    assert g["membres"][0]["derniere"] == REF.isoformat()
    assert r["reference"] is None


def test_tri_par_nom_sans_accents():
    a = [
        Appareil("1", "Lave-linge", "s.1"),
        Appareil("2", "Écran", "s.2"),
        Appareil("3", "congélateur", "s.3"),
    ]
    r = decrire_configuration([], a, [], 15.0, None, {}, None, {}, MAINTENANT)
    assert [x["nom"] for x in r["appareils"]] == ["congélateur", "Écran", "Lave-linge"]


def test_groupes_tries_par_nom():
    a = [Appareil("f", "Filtration", "s.f"), Appareil("o", "Odyssey", "s.o")]
    g = [Groupe("p", "Piscine", None, ("f",)), Groupe("i", "Informatique", None, ("o",))]
    r = decrire_configuration([], a, g, 15.0, None, {}, None, {}, MAINTENANT)
    assert [x["nom"] for x in r["groupes"]] == ["Informatique", "Piscine"]
    assert r["appareils"] == []


def test_groupe_sans_compteur():
    g = Groupe("p", "Piscine", None, ("f",), "Autres")
    r = decrire_configuration(
        [], [Appareil("f", "Filtration", "s.f")], [g], 15.0, None, {}, None, {}, MAINTENANT
    )
    assert r["groupes"][0]["stat_energie"] is None and r["groupes"][0]["derniere"] is None


def test_prix_propre_a_chaque_compteur():
    """Deux compteurs de même période : chacun son prix ; sans coût, pas de prix."""
    r = decrire_configuration(
        [Compteur("s.b1", "s.b1_cost", "base"), Compteur("s.b2", None, "base")],
        [], [], 15.0, None, {}, REF, {"s.b1": (0.2276, date(2026, 11, 30))}, MAINTENANT,
    )
    prix = {c["stat_energie"]: (c["prix"], c["prix_date"]) for c in r["compteurs"]}
    assert prix == {"s.b1": (0.2276, "2026-11-30"), "s.b2": (None, None)}
