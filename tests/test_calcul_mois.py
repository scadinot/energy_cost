"""Calcul d'un mois à partir des journées."""
from __future__ import annotations

from datetime import date, datetime

import pytest

from custom_components.energy_cost.calcul import Appareil, calculer_jour, calculer_mois

from .donnees import APPAREILS, PARIS, compteurs, mesure_26_11

AUJOURD_HUI = date(2026, 11, 4)


def _jour(jour: date, limite=None, appareils=APPAREILS):
    return calculer_jour(
        jour, PARIS, compteurs(), appareils, mesure_26_11(jour=jour), {}, 15.0, 365.0, limite
    )


def _jours(appareils=APPAREILS):
    complets = [_jour(date(2026, 11, j), appareils=appareils) for j in (1, 2, 3)]
    en_cours = _jour(AUJOURD_HUI, datetime(2026, 11, 4, 12, tzinfo=PARIS), appareils)
    return [*complets, en_cours]


def _mois(aujourd_hui=AUJOURD_HUI, abonnement=365.0, jours=None):
    return calculer_mois(2026, 11, jours or _jours(), aujourd_hui, abonnement)


def test_total_mois():
    jours = _jours()
    r = _mois(jours=jours)
    assert r["annee"] == 2026 and r["mois"] == 11
    assert r["total"]["eur"] == pytest.approx(3 * 15.357 + jours[3]["maison"]["eur"], abs=0.02)
    assert r["total"]["kwh"] == pytest.approx(
        sum(j["maison"]["kwh"] for j in jours)
    )


def test_projection():
    r = _mois()
    assert r["jours_complets"] == 3
    assert r["projection"] == pytest.approx(15.357 * 30, abs=0.1)


def test_mois_passe_sans_projection():
    r = _mois(aujourd_hui=date(2026, 12, 2))
    assert r["projection"] is None


def test_ordre_et_ruban():
    r = _mois()
    assert [j["date"] for j in r["jours"]] == [
        "2026-11-04",
        "2026-11-03",
        "2026-11-02",
        "2026-11-01",
    ]
    assert r["jours"][0]["en_cours"] is True
    assert r["jours"][1]["en_cours"] is False
    assert len(r["jours"][-1]["ruban"]) == 24
    assert r["jours"][-1]["ruban"][0] == "blanc_hc"
    assert r["jours"][-1]["ruban"][6] == "rouge_hp"
    assert r["jours"][-1]["couleur"] == "rouge"
    assert r["jours"][-1]["prix_moyen"] == pytest.approx(15.357 / 33.427, abs=1e-3)
    assert r["jours"][-1]["sauts"] is False
    assert r["jours"][-1]["appareils"]["ryzen"]["eur"] == pytest.approx(3.87, abs=5e-3)


def test_abonnement_mois():
    assert _mois()["abonnement_mois"] == pytest.approx(30.0)
    assert _mois(abonnement=None)["abonnement_mois"] is None


def test_periodes_et_appareils_mois():
    r = _mois()
    periodes = {p["periode"]: p for p in r["periodes"]}
    assert periodes["rouge_hp"]["kwh"] > 3 * 21.06
    ryzen = next(a for a in r["appareils"] if a["id"] == "ryzen")
    assert ryzen["sans_mesure"] is False
    assert ryzen["eur"] > 3 * 3.87


def test_appareil_sans_mesure_tout_le_mois():
    piscine = Appareil("piscine", "Piscine", "sensor.jamais")
    r = _mois(jours=_jours([*APPAREILS, piscine]))
    p = next(a for a in r["appareils"] if a["id"] == "piscine")
    assert p["sans_mesure"] is True
    assert p["kwh"] is None
    assert p["eur"] is None
    assert "piscine" not in r["jours"][0]["appareils"]


def test_jours_sans_donnees_absents_du_mois():
    from custom_components.energy_cost.calcul import Mesure

    vide = calculer_jour(
        date(2026, 11, 5), PARIS, compteurs(), APPAREILS, Mesure({}, {}), {}, 15.0, None, None
    )
    jours = _jours()[:3] + [vide]
    r = calculer_mois(2026, 11, jours, date(2026, 12, 2), None)
    assert [j["date"] for j in r["jours"]] == ["2026-11-03", "2026-11-02", "2026-11-01"]
    assert r["total"]["eur"] == pytest.approx(3 * 15.357, abs=0.02)
    tout_vide = calculer_mois(2026, 11, [vide], date(2026, 12, 2), None)
    assert tout_vide["jours"] == []
    assert tout_vide["total"]["eur"] is None
