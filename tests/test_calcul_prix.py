"""Période et prix de chaque heure (spec § 5.2)."""
from __future__ import annotations

from datetime import date

import pytest

from custom_components.energy_cost.calcul import Compteur, heures_du_jour, prix_des_heures

from .donnees import JOUR, KWH, PARIS, ROUGE_HP, series_26_11


def _prix(kwh=None, references=None):
    compteurs, energie, couts = series_26_11(kwh)
    heures = heures_du_jour(JOUR, PARIS)
    return heures, prix_des_heures(heures, compteurs, energie, couts, references or {})


def _copie():
    return {stat: list(v) for stat, v in KWH.items()}


def test_prix_mesure_26_11():
    heures, prix = _prix()
    assert prix[heures[19]].periode == "rouge_hp"
    assert prix[heures[19]].prix == pytest.approx(0.6468)
    assert prix[heures[19]].source == "mesure"
    assert prix[heures[6]].periode == "rouge_hp"
    assert prix[heures[6]].prix == pytest.approx(0.6298, abs=1e-4)
    assert prix[heures[22]].periode == "rouge_hc"
    assert prix[heures[22]].prix == pytest.approx(0.1608, abs=1e-4)
    assert prix[heures[0]].periode == "blanc_hc"


def test_total_maison_26_11():
    _, prix = _prix()
    assert sum(p.maison_kwh for p in prix.values()) == pytest.approx(33.427, abs=1e-3)
    assert sum(p.maison_eur for p in prix.values()) == pytest.approx(15.36, abs=5e-3)


def test_heure_sans_import_couleur_du_jour():
    kwh = _copie()
    for v in kwh.values():
        v[19] = 0.0
    heures, prix = _prix(kwh)
    p = prix[heures[19]]
    assert p.maison_kwh == 0
    assert p.maison_eur == 0
    assert p.periode == "rouge_hp"
    assert p.prix == pytest.approx(0.6468)
    assert p.source == "mesure"
    assert p.repris_du is None


def test_prix_repris_reference():
    kwh = _copie()
    kwh[ROUGE_HP] = [0.0] * 24
    heures, prix = _prix(kwh, {"rouge_hp": (0.708, date(2026, 1, 15))})
    p = prix[heures[12]]
    assert p.periode == "rouge_hp"
    assert p.prix == pytest.approx(0.708)
    assert p.source == "repris"
    assert p.repris_du == date(2026, 1, 15)


def test_prix_repris_autre_jour():
    """Le prix vient d'une heure de la fenêtre qui n'est pas du même jour civil."""
    compteurs, energie, couts = series_26_11()
    heures = heures_du_jour(date(2026, 11, 27), PARIS)
    prix = prix_des_heures(heures, compteurs, energie, couts, {})
    p = prix[heures[3]]  # 27/11 3 h : jour Tempo du 26, rouge, aucune donnée
    assert p.periode == "rouge_hc"
    assert p.prix == pytest.approx(0.146)
    assert p.source == "repris"
    assert p.repris_du == date(2026, 11, 26)


def test_prix_inconnu():
    heures, prix = _prix({stat: [0.0] * 24 for stat in KWH})
    p = prix[heures[12]]
    assert p.periode is None
    assert p.prix is None
    assert p.source == "inconnu"


def test_compteur_sans_cout():
    heures = heures_du_jour(JOUR, PARIS)
    seul = Compteur("sensor.index", None, "base")
    energie = {"sensor.index": {heures[3].timestamp(): 1.5}}
    p = prix_des_heures(heures, [seul], energie, {}, {})[heures[3]]
    assert p.maison_kwh == 1.5
    assert p.maison_eur is None
    assert p.prix is None
    assert p.periode == "base"


def test_cout_sans_kwh_garde():
    """Statistiques arrondies (2025-2026) : un coût peut tomber dans une heure
    où son index n'a pas bougé. Le total en € doit rester celui enregistré."""
    heures = heures_du_jour(JOUR, PARIS)
    a = Compteur("sensor.a", "sensor.a_cost", "bleu_hp")
    b = Compteur("sensor.b", "sensor.b_cost", "bleu_hc")
    t, u = heures[10].timestamp(), heures[11].timestamp()
    energie = {"sensor.a": {t: 2.0, u: 0.0}, "sensor.b": {t: 0.0, u: 0.0}}
    couts = {"sensor.a": {t: 0.30, u: 0.0}, "sensor.b": {t: 0.02, u: 0.015625}}
    prix = prix_des_heures(heures, [a, b], energie, couts, {})
    assert prix[heures[10]].maison_eur == pytest.approx(0.32)
    assert prix[heures[10]].prix == pytest.approx(0.16)
    assert prix[heures[11]].maison_kwh == 0
    assert prix[heures[11]].maison_eur == pytest.approx(0.015625)


def test_compteur_sans_cout_parmi_d_autres():
    heures = heures_du_jour(JOUR, PARIS)
    a = Compteur("sensor.a", "sensor.a_cost", "bleu_hp")
    b = Compteur("sensor.b", None, "bleu_hc")
    t = heures[10].timestamp()
    energie = {"sensor.a": {t: 2.0}, "sensor.b": {t: 1.0}}
    couts = {"sensor.a": {t: 0.3}}
    p = prix_des_heures(heures, [a, b], energie, couts, {})[heures[10]]
    assert p.maison_kwh == 3.0
    assert p.prix == pytest.approx(0.15)
    assert p.maison_eur == pytest.approx(0.45)


def test_periodes_gardent_le_cout_sans_kwh():
    """Les périodes additionnées donnent le total de la maison (remarque Copilot PR #1)."""
    from custom_components.energy_cost.calcul import Mesure, calculer_jour

    heures = heures_du_jour(JOUR, PARIS)
    a = Compteur("sensor.a", "sensor.a_cost", "bleu_hp")
    b = Compteur("sensor.b", "sensor.b_cost", "bleu_hc")
    t, u = heures[10].timestamp(), heures[11].timestamp()
    mesure = Mesure(
        series={
            "sensor.a": {t: 2.0, u: 0.0},
            "sensor.a_cost": {t: 0.30, u: 0.0},
            "sensor.b": {t: 0.0, u: 0.0},
            "sensor.b_cost": {t: 0.02, u: 0.015625},
        },
        derniere={},
    )
    r = calculer_jour(JOUR, PARIS, [a, b], [], mesure, {}, 15.0, None, None)
    assert r["maison"]["eur"] == pytest.approx(0.335625)
    assert sum(p["eur"] for p in r["periodes"]) == pytest.approx(0.335625)
    hc = next(p for p in r["periodes"] if p["periode"] == "bleu_hc")
    assert (hc["kwh"], hc["eur"]) == (0.0, pytest.approx(0.035625))
