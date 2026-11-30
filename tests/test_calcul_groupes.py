"""Groupes d'appareils : calcul du jour et du mois (spec groupes § 5)."""
from __future__ import annotations

from datetime import date, datetime, timezone

import pytest

from custom_components.energy_cost.calcul import (
    Appareil,
    Groupe,
    Mesure,
    calculer_jour,
    calculer_mois,
)

from .donnees import (
    APPAREILS,
    APPAREILS_KWH,
    IRVE,
    JOUR,
    KWH,
    PARIS,
    QNAP,
    RYZEN,
    compteurs,
    debut_heure,
    mesure_26_11,
    serie,
)

PLAFOND = 15.0
ODYSSEY_STAT = "sensor.shelly_plug_8_energy"
ODYSSEY = Appareil("odyssey", "Odyssey", ODYSSEY_STAT)
ODYSSEY_KWH = [0.0] * 8 + [0.05] * 12 + [0.0] * 4  # 8 h → 20 h
INFO = Groupe("info", "Informatique", RYZEN, ("odyssey",), "PC Ryzen")
SANS_RYZEN = [a for a in APPAREILS if a.stat_energie != RYZEN]
MUET = "sensor.compteur_muet"


def _mesure(extra=None, retirer=(), derniere=None, jour=JOUR, kwh=None) -> Mesure:
    m = mesure_26_11(kwh, jour)
    series = dict(m.series)
    series[ODYSSEY_STAT] = serie(ODYSSEY_KWH, jour)
    for stat, valeurs in (extra or {}).items():
        series[stat] = serie(valeurs, jour)
    for stat in retirer:
        series.pop(stat, None)
    return Mesure(series=series, derniere=derniere or {})


def _jour(mesure=None, appareils=None, groupes=(INFO,), jour=JOUR):
    return calculer_jour(
        jour,
        PARIS,
        compteurs(),
        [*SANS_RYZEN, ODYSSEY] if appareils is None else appareils,
        mesure if mesure is not None else _mesure(jour=jour),
        {},
        PLAFOND,
        None,
        None,
        groupes,
    )


def _el(resultat, ident):
    return next(a for a in resultat["appareils"] if a["id"] == ident)


def _ids(resultat):
    return [a["id"] for a in resultat["appareils"]]


def test_groupe_avec_compteur():
    r = _jour()
    info, odyssey, reste = _el(r, "info"), _el(r, "odyssey"), _el(r, "info:reste")
    assert info["type"] == "groupe" and info["groupe"] is None
    assert info["nom"] == "Informatique"
    assert odyssey["type"] == "appareil" and odyssey["groupe"] == "info"
    assert reste["type"] == "reste" and reste["groupe"] == "info"
    assert reste["nom"] == "PC Ryzen"
    assert info["kwh"] == pytest.approx(odyssey["kwh"] + reste["kwh"])
    assert info["kwh"] == pytest.approx(sum(APPAREILS_KWH[RYZEN]))
    assert info["eur"] == pytest.approx(odyssey["eur"] + reste["eur"])
    heure = r["heures"][10]["appareils"]
    assert heure["info"]["kwh"] == pytest.approx(APPAREILS_KWH[RYZEN][10])
    assert heure["odyssey"]["kwh"] == pytest.approx(0.05)
    assert heure["info:reste"]["kwh"] == pytest.approx(APPAREILS_KWH[RYZEN][10] - 0.05)


def test_reste_jamais_negatif():
    odyssey = list(ODYSSEY_KWH)
    odyssey[10] = 1.0  # plus que la prise Informatique (0,436) sur cette heure
    r = _jour(_mesure({ODYSSEY_STAT: odyssey}))
    heure = r["heures"][10]["appareils"]
    assert heure["info"]["kwh"] == pytest.approx(1.0)
    assert heure["info:reste"]["kwh"] == 0.0
    attendu = sum(max(m, o) for m, o in zip(APPAREILS_KWH[RYZEN], odyssey))
    assert _el(r, "info")["kwh"] == pytest.approx(attendu)
    assert all(a["kwh"] is None or a["kwh"] >= 0 for a in r["appareils"])


def test_groupe_sans_compteur():
    piscine = Groupe("piscine", "Piscine", None, ("qnap", "irve"))
    r = _jour(groupes=(piscine,), appareils=SANS_RYZEN)
    assert _el(r, "piscine")["kwh"] == pytest.approx(
        sum(APPAREILS_KWH[QNAP]) + sum(APPAREILS_KWH[IRVE])
    )
    assert "piscine:reste" not in _ids(r)
    assert _el(r, "qnap")["groupe"] == "piscine"


def test_compteur_de_groupe_muet():
    groupe = Groupe("info", "Informatique", MUET, ("odyssey",), "PC Ryzen")
    r = _jour(groupes=(groupe,))
    assert _el(r, "info")["kwh"] == pytest.approx(sum(ODYSSEY_KWH))
    assert _el(r, "info")["sans_mesure"] is False
    assert "info:reste" not in _ids(r)


def test_groupe_membres_muets():
    r = _jour(_mesure(retirer=[ODYSSEY_STAT]))
    info, reste, odyssey = _el(r, "info"), _el(r, "info:reste"), _el(r, "odyssey")
    assert info["kwh"] == pytest.approx(sum(APPAREILS_KWH[RYZEN]))
    assert reste["kwh"] == pytest.approx(info["kwh"])
    assert odyssey["sans_mesure"] is True and odyssey["groupe"] == "info"


def test_groupe_sans_aucune_mesure():
    ancien = datetime(2026, 6, 12, 8, tzinfo=timezone.utc)
    recent = datetime(2026, 8, 3, 9, tzinfo=timezone.utc)
    groupe = Groupe("info", "Informatique", MUET, ("odyssey",), "PC Ryzen")
    mesure = _mesure(retirer=[ODYSSEY_STAT], derniere={MUET: ancien, ODYSSEY_STAT: recent})
    r = _jour(mesure, groupes=(groupe,))
    info = _el(r, "info")
    assert info["sans_mesure"] is True
    assert info["kwh"] is None and info["eur"] is None
    assert info["derniere_mesure"] == recent.astimezone(PARIS).isoformat()


def test_saut_sur_compteur_de_groupe():
    ryzen = list(APPAREILS_KWH[RYZEN])
    ryzen[10] = 40.0
    r = _jour(_mesure({RYZEN: ryzen}))
    heure = r["heures"][10]["appareils"]
    assert heure["info"]["kwh"] == pytest.approx(0.05)
    assert heure["info:reste"]["kwh"] == 0.0
    assert any(s["statistic_id"] == RYZEN and s["valeur"] == 40.0 for s in r["sauts"])


def test_bilan_compte_chaque_energie_une_fois():
    r = _jour()
    premier = [a for a in r["appareils"] if a["groupe"] is None and not a["sans_mesure"]]
    assert r["non_mesure"]["kwh"] == pytest.approx(
        r["maison"]["kwh"] - sum(a["kwh"] for a in premier)
    )
    sans_groupe = calculer_jour(
        JOUR, PARIS, compteurs(), APPAREILS, mesure_26_11(), {}, PLAFOND, None, None
    )
    assert r["non_mesure"]["kwh"] == pytest.approx(sans_groupe["non_mesure"]["kwh"])
    assert r["non_mesure"]["eur"] == pytest.approx(sans_groupe["non_mesure"]["eur"])


def test_parts_membres_additives():
    r = _jour()
    info, odyssey, reste = _el(r, "info"), _el(r, "odyssey"), _el(r, "info:reste")
    assert odyssey["part"] + reste["part"] == pytest.approx(info["part"])
    premier = [a for a in r["appareils"] if a["groupe"] is None]
    assert sum(a["part"] for a in premier) + r["non_mesure"]["part"] == pytest.approx(1.0)


def test_hors_reseau_premier_niveau():
    zero = {stat: [0.0] * 24 for stat in KWH}
    r = _jour(_mesure(kwh=zero), appareils=[ODYSSEY])
    assert r["hors_reseau"]["kwh"] == pytest.approx(sum(APPAREILS_KWH[RYZEN]))
    assert r["non_mesure"]["kwh"] == 0.0


def test_ordre_groupe_puis_membres():
    ids = _ids(_jour())
    assert ids.index("odyssey") == ids.index("info") + 1
    assert ids.index("info:reste") == ids.index("odyssey") + 1
    # Informatique (3,87 €) passe devant QNAP au premier niveau.
    assert ids.index("info") < ids.index("qnap")


def test_sans_groupe_inchange():
    r = calculer_jour(JOUR, PARIS, compteurs(), APPAREILS, mesure_26_11(), {}, PLAFOND, None, None)
    assert all(a["type"] == "appareil" and a["groupe"] is None for a in r["appareils"])
    assert _el(r, "ryzen")["kwh"] == pytest.approx(sum(APPAREILS_KWH[RYZEN]))


JOUR_2 = date(2026, 11, 27)


def _mois(jours):
    return calculer_mois(2026, 11, jours, date(2026, 12, 15), None)


def test_mois_groupes():
    j1, j2 = _jour(), _jour(_mesure(jour=JOUR_2), jour=JOUR_2)
    m = _mois([j1, j2])
    info = _el(m, "info")
    assert info["type"] == "groupe" and info["groupe"] is None
    assert info["kwh"] == pytest.approx(_el(j1, "info")["kwh"] + _el(j2, "info")["kwh"])
    reste = _el(m, "info:reste")
    assert reste["type"] == "reste" and reste["groupe"] == "info"
    assert reste["nom"] == "PC Ryzen"
    assert _el(m, "odyssey")["groupe"] == "info"
    assert "info:reste" in m["jours"][0]["appareils"]


def test_mois_reste_absent_un_jour():
    muet = Groupe("info", "Informatique", RYZEN, ("odyssey",), "PC Ryzen")
    j1 = _jour()
    j2 = _jour(_mesure(retirer=[RYZEN], jour=JOUR_2), groupes=(muet,), jour=JOUR_2)
    assert "info:reste" not in _ids(j2)
    m = _mois([j1, j2])
    reste = _el(m, "info:reste")
    assert reste["sans_mesure"] is False
    assert reste["kwh"] == pytest.approx(_el(j1, "info:reste")["kwh"])
    ids = _ids(m)
    assert ids.index("odyssey") == ids.index("info") + 1
    assert ids.index("info:reste") == ids.index("odyssey") + 1
