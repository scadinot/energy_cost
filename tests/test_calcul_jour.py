"""Calcul d'une journée (spec § 5.3 à 5.5)."""
from __future__ import annotations

from datetime import date, datetime, timezone

import pytest

from custom_components.energy_cost.calcul import (
    Appareil,
    Compteur,
    Mesure,
    calculer_jour,
    heures_du_jour,
)

from .donnees import (
    APPAREILS,
    BLEU_HC,
    BLEU_HP,
    JOUR,
    KWH,
    PARIS,
    RYZEN,
    compteurs,
    debut_heure,
    mesure_26_11,
)

PLAFOND = 15.0


def _jour(mesure=None, appareils=None, abonnement=None, limite=None, jour=JOUR, cpt=None):
    return calculer_jour(
        jour,
        PARIS,
        cpt if cpt is not None else compteurs(),
        APPAREILS if appareils is None else appareils,
        mesure if mesure is not None else mesure_26_11(),
        {},
        PLAFOND,
        abonnement,
        limite,
    )


def _appareil(resultat, ident):
    return next(a for a in resultat["appareils"] if a["id"] == ident)


def test_maison_26_11():
    r = _jour()
    assert r["date"] == "2026-11-26"
    assert r["maison"]["kwh"] == pytest.approx(33.427, abs=1e-3)
    assert r["maison"]["eur"] == pytest.approx(15.36, abs=5e-3)
    assert r["couleur"] == "rouge"
    assert len(r["heures"]) == 24
    assert r["jusqu_a"] is None
    assert r["prix_estime"] is False
    assert r["sauts"] == []


def test_appareils_26_11():
    r = _jour()
    attendu = {
        "ryzen": (7.239, 3.87),
        "qnap": (3.74, 1.78),
        "irve": (0.35, 0.18),
        "lave_vaisselle": (0.305, 0.04),
    }
    for ident, (kwh, eur) in attendu.items():
        a = _appareil(r, ident)
        assert a["kwh"] == pytest.approx(kwh, abs=1e-3)
        assert a["eur"] == pytest.approx(eur, abs=5e-3)
        assert a["sans_mesure"] is False
    assert r["appareils"][0]["id"] == "ryzen"
    eurs = [a["eur"] for a in r["appareils"]]
    assert eurs == sorted(eurs, reverse=True)


def test_non_mesure_26_11():
    r = _jour()
    assert r["non_mesure"]["kwh"] == pytest.approx(20.233, abs=1e-3)
    assert r["non_mesure"]["eur"] == pytest.approx(8.74, abs=5e-3)
    assert r["non_mesure"]["part"] == pytest.approx(0.569, abs=1e-3)
    assert r["hors_reseau"]["kwh"] == 0
    parts = sum(a["part"] for a in r["appareils"]) + r["non_mesure"]["part"]
    assert parts == pytest.approx(1.0)


def test_periodes_26_11():
    r = _jour()
    periodes = {p["periode"]: p for p in r["periodes"]}
    assert set(periodes) == {"blanc_hc", "rouge_hp", "rouge_hc"}
    assert periodes["rouge_hp"]["kwh"] == pytest.approx(21.06)
    assert periodes["rouge_hp"]["eur"] == pytest.approx(13.62, abs=5e-3)


def test_heure_detail():
    r = _jour()
    h = r["heures"][19]
    assert h["heure"] == 19
    assert h["debut"] == "2026-11-26T19:00:00+01:00"
    assert h["periode"] == "rouge_hp"
    assert h["prix"] == pytest.approx(0.6468)
    assert h["prix_source"] == "mesure"
    assert h["maison_kwh"] == pytest.approx(1.483)
    assert h["appareils"]["ryzen"]["kwh"] == pytest.approx(0.323)
    assert h["appareils"]["ryzen"]["eur"] == pytest.approx(0.323 * 0.6468)


def test_hors_reseau():
    t = debut_heure(JOUR, 10)
    cpt = [Compteur(BLEU_HP, f"{BLEU_HP}_cost", "bleu_hp")]
    mesure = Mesure(
        series={BLEU_HP: {t: 1.3}, f"{BLEU_HP}_cost": {t: 1.3 * 0.1494}, RYZEN: {t: 2.0}},
        derniere={},
    )
    r = _jour(mesure, [Appareil("ryzen", "Ryzen", RYZEN)], cpt=cpt)
    h = r["heures"][10]
    assert h["non_mesure_kwh"] == 0
    assert h["hors_reseau_kwh"] == pytest.approx(0.7)
    assert r["hors_reseau"]["kwh"] == pytest.approx(0.7)
    ryzen = _appareil(r, "ryzen")
    assert ryzen["kwh"] - r["hors_reseau"]["kwh"] + r["non_mesure"]["kwh"] == pytest.approx(
        r["maison"]["kwh"]
    )
    assert ryzen["eur"] - r["hors_reseau"]["eur"] + r["non_mesure"]["eur"] == pytest.approx(
        r["maison"]["eur"]
    )


def test_appareil_sans_mesure():
    piscine = Appareil("piscine", "Piscine", "sensor.shelly_em_3_channel_1_energy")
    mesure = mesure_26_11()
    mesure = Mesure(
        series=mesure.series,
        derniere={piscine.stat_energie: datetime(2026, 6, 12, 8, tzinfo=timezone.utc)},
    )
    r = _jour(mesure, [*APPAREILS, piscine])
    p = _appareil(r, "piscine")
    assert p["sans_mesure"] is True
    assert p["kwh"] is None
    assert p["eur"] is None
    assert p["part"] is None
    assert p["derniere_mesure"].startswith("2026-06-12")
    assert r["appareils"][-1]["id"] == "piscine"
    assert "piscine" not in r["heures"][12]["appareils"]
    # Le non mesuré ne bouge pas : la piscine n'est pas comptée à 0.
    assert r["non_mesure"]["kwh"] == pytest.approx(20.233, abs=1e-3)


def test_appareil_jamais_mesure():
    piscine = Appareil("piscine", "Piscine", "sensor.jamais")
    r = _jour(appareils=[*APPAREILS, piscine])
    p = _appareil(r, "piscine")
    assert p["sans_mesure"] is True
    assert p["derniere_mesure"] is None


def test_saut_signale():
    mesure = mesure_26_11()
    t = debut_heure(JOUR, 3)
    series = dict(mesure.series)
    series[BLEU_HC] = {t: 74777.875}
    series[f"{BLEU_HC}_cost"] = {t: 74777.875 * 0.1232}
    r = _jour(Mesure(series=series, derniere={}))
    assert r["maison"]["kwh"] == pytest.approx(33.427, abs=1e-3)
    assert r["maison"]["eur"] == pytest.approx(15.36, abs=5e-3)
    assert len(r["sauts"]) == 1
    assert r["sauts"][0]["statistic_id"] == BLEU_HC
    assert r["sauts"][0]["valeur"] == 74777.875
    assert r["sauts"][0]["debut"].startswith("2026-11-26T03:00:00")


def test_saut_hors_du_jour_ignore():
    mesure = mesure_26_11()
    series = dict(mesure.series)
    series[BLEU_HC] = {debut_heure(date(2026, 11, 25), 8): 74777.875}
    r = _jour(Mesure(series=series, derniere={}))
    assert r["sauts"] == []


def test_aujourdhui_jusqu_a():
    limite = datetime(2026, 11, 26, 18, tzinfo=PARIS)
    r = _jour(limite=limite)
    assert len(r["heures"]) == 18
    assert r["jusqu_a"] == 18
    attendu = sum(sum(v[:18]) for v in KWH.values())
    assert r["maison"]["kwh"] == pytest.approx(attendu)


def test_changement_heure():
    jour = date(2026, 10, 25)
    heures = heures_du_jour(jour, PARIS)
    serie = {h.timestamp(): 1.0 for h in heures}
    cout = {h.timestamp(): 0.1232 for h in heures}
    cpt = [Compteur(BLEU_HC, f"{BLEU_HC}_cost", "bleu_hc")]
    mesure = Mesure(series={BLEU_HC: serie, f"{BLEU_HC}_cost": cout}, derniere={})
    r = _jour(mesure, [], jour=jour, cpt=cpt)
    assert len(r["heures"]) == 25
    assert r["maison"]["kwh"] == pytest.approx(25)
    assert r["maison"]["eur"] == pytest.approx(25 * 0.1232)
    assert [h["heure"] for h in r["heures"][:4]] == [0, 1, 2, 2]


def test_abonnement_jour():
    assert _jour(abonnement=365.0)["abonnement_jour"] == pytest.approx(1.0)
    assert _jour()["abonnement_jour"] is None


def test_prix_inconnu_sans_crash():
    cpt = [Compteur(stat, None, periode) for stat, periode in ((c.stat_energie, c.periode) for c in compteurs())]
    r = _jour(cpt=cpt)
    assert r["maison"]["kwh"] == pytest.approx(33.427, abs=1e-3)
    assert r["maison"]["eur"] is None
    assert all(a["eur"] is None for a in r["appareils"])
    assert all(a["part"] is None for a in r["appareils"])
    assert r["non_mesure"]["eur"] is None
    assert r["heures"][12]["prix"] is None


def test_changement_heure_valeurs_distinctes():
    """25/10 : les deux heures « 2 h » sont distinctes, aucune n'écrase l'autre."""
    jour = date(2026, 10, 25)
    heures = heures_du_jour(jour, PARIS)
    deux = [h for h in heures if h.hour == 2]
    serie = {h.timestamp(): 1.0 for h in heures}
    serie[deux[0].timestamp()] = 5.0  # 2 h heure d'été
    cout = {t: v * 0.1232 for t, v in serie.items()}
    cpt = [Compteur(BLEU_HC, f"{BLEU_HC}_cost", "bleu_hc")]
    mesure = Mesure(series={BLEU_HC: serie, f"{BLEU_HC}_cost": cout}, derniere={})
    r = _jour(mesure, [], jour=jour, cpt=cpt)
    assert r["maison"]["kwh"] == pytest.approx(29)
    assert r["maison"]["eur"] == pytest.approx(29 * 0.1232)
    assert [h["maison_kwh"] for h in r["heures"][2:4]] == [5.0, 1.0]


def test_jour_sans_donnees():
    """Aucune ligne d'aucun index ce jour-là : pas de 0 €, un jour « sans données »."""
    r = _jour(Mesure(series={}, derniere={}), [])
    assert r["sans_donnees"] is True
    assert r["maison"]["kwh"] == 0
    assert r["maison"]["eur"] is None
    assert _jour()["sans_donnees"] is False
