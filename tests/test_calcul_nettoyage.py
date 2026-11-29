"""Nettoyage des séries horaires, heures d'un jour civil et jour Tempo."""
from __future__ import annotations

from datetime import date, datetime, timezone
from zoneinfo import ZoneInfo

from custom_components.energy_cost.calcul import (
    Saut,
    heures_du_jour,
    jour_tempo,
    nettoyer,
)

PARIS = ZoneInfo("Europe/Paris")
T0 = datetime(2026, 11, 7, 3, tzinfo=timezone.utc).timestamp()
T1 = T0 + 3600


def test_negatif_compte_zero():
    serie, sauts = nettoyer("sensor.x", {T0: -3.2}, 15.0)
    assert serie == {T0: 0.0}
    assert sauts == []


def test_saut_ecarte():
    serie, sauts = nettoyer("sensor.x", {T0: 1.2, T1: 74777.875}, 15.0)
    assert serie == {T0: 1.2}
    assert sauts == [
        Saut(
            statistic_id="sensor.x",
            debut=datetime.fromtimestamp(T1, timezone.utc),
            valeur=74777.875,
        )
    ]


def test_plafond_exact_garde():
    serie, sauts = nettoyer("sensor.x", {T0: 15.0}, 15.0)
    assert serie == {T0: 15.0}
    assert sauts == []


def test_heures_normales():
    heures = heures_du_jour(date(2026, 11, 26), PARIS)
    assert len(heures) == 24
    assert heures[0].isoformat() == "2026-11-26T00:00:00+01:00"
    assert heures[-1].isoformat() == "2026-11-26T23:00:00+01:00"


def test_heures_ete():
    heures = heures_du_jour(date(2026, 3, 29), PARIS)
    assert len(heures) == 23
    assert [h.hour for h in heures[:3]] == [0, 1, 3]


def test_heures_hiver():
    heures = heures_du_jour(date(2026, 10, 25), PARIS)
    assert len(heures) == 25
    deux = [h for h in heures if h.hour == 2]
    assert len(deux) == 2
    assert deux[0].timestamp() != deux[1].timestamp()
    assert len({h.timestamp() for h in heures}) == 25


def test_jour_tempo():
    assert jour_tempo(datetime(2026, 11, 26, 5, tzinfo=PARIS)) == date(2026, 11, 25)
    assert jour_tempo(datetime(2026, 11, 26, 6, tzinfo=PARIS)) == date(2026, 11, 26)
