"""Lecture des statistiques du recorder (appels remplacés par des faux)."""
from __future__ import annotations

from datetime import date, datetime, timedelta, timezone
from unittest.mock import patch

import pytest
from homeassistant.core import HomeAssistant

from custom_components.energy_cost.calcul import Appareil, Compteur, Groupe
from custom_components.energy_cost.sources import (
    derniere_heure_compilee,
    fenetre_jour,
    lire_dernieres,
    lire_mesure,
    lire_prix_compteurs,
    lire_references,
)

from .donnees import PARIS

ROUGE_HP = "sensor.tele_heures_pleines_jours_rouges"
CPT = [Compteur(ROUGE_HP, f"{ROUGE_HP}_cost", "rouge_hp")]
RYZEN = Appareil("ryzen", "Ryzen", "sensor.ryzen_energy")
PISCINE = Appareil("piscine", "Piscine", "sensor.piscine_energy")
JAMAIS = Appareil("jamais", "Jamais", "sensor.jamais_energy")
DEBUT = datetime(2026, 11, 25, 5, tzinfo=timezone.utc)
FIN = datetime(2026, 11, 27, 5, tzinfo=timezone.utc)
T = 1795647600.0
FIN_PISCINE = datetime(2026, 6, 12, 8, tzinfo=timezone.utc)


@pytest.fixture(autouse=True)
def auto_enable_custom_integrations(recorder_mock, enable_custom_integrations):
    """Le recorder doit être prêt avant `hass` : on l'installe en premier."""
    yield


SDP = "custom_components.energy_cost.sources.statistics_during_period"
GLS = "custom_components.energy_cost.sources.get_last_statistics"


def _faux_derniere(hass, nombre, statistic_id, convertir, types):
    if statistic_id == PISCINE.stat_energie:
        fin = FIN_PISCINE.timestamp()
        return {statistic_id: [{"start": fin - 3600, "end": fin, "sum": 12.0}]}
    if statistic_id == ROUGE_HP:
        return {statistic_id: [{"start": T, "end": T + 3600, "sum": 1.0}]}
    return {}


async def test_un_seul_appel_en_kwh(hass: HomeAssistant, recorder_mock) -> None:
    appels = []

    def faux(hass, debut, fin, ids, period, units, types):
        appels.append((debut, fin, ids, period, units, types))
        return {}

    with patch(SDP, side_effect=faux), patch(GLS, side_effect=_faux_derniere):
        await lire_mesure(hass, CPT, [RYZEN], DEBUT, FIN)
    assert len(appels) == 1
    debut, fin, ids, period, units, types = appels[0]
    assert (debut, fin) == (DEBUT, FIN)
    assert set(ids) == {ROUGE_HP, f"{ROUGE_HP}_cost", RYZEN.stat_energie}
    assert period == "hour"
    assert units == {"energy": "kWh"}
    assert types == {"change"}


async def test_series_par_timestamp(hass: HomeAssistant, recorder_mock) -> None:
    lignes = {
        ROUGE_HP: [{"start": T, "change": 1.2}],
        f"{ROUGE_HP}_cost": [{"start": T, "change": 0.776}],
        RYZEN.stat_energie: [{"start": T, "change": 0.3}],
    }
    with patch(SDP, return_value=lignes), patch(GLS, side_effect=_faux_derniere):
        mesure = await lire_mesure(hass, CPT, [RYZEN], DEBUT, FIN)
    assert mesure.series[ROUGE_HP][T] == 1.2
    assert mesure.series[f"{ROUGE_HP}_cost"][T] == 0.776
    assert mesure.series[RYZEN.stat_energie][T] == 0.3
    assert mesure.derniere == {}


async def test_derniere_mesure_appareil_muet(hass: HomeAssistant, recorder_mock) -> None:
    with patch(SDP, return_value={}), patch(GLS, side_effect=_faux_derniere):
        mesure = await lire_mesure(hass, CPT, [PISCINE, JAMAIS], DEBUT, FIN)
    assert mesure.derniere[PISCINE.stat_energie] == FIN_PISCINE
    assert mesure.derniere[JAMAIS.stat_energie] is None


async def test_derniere_mesure_compteur_de_groupe_muet(
    hass: HomeAssistant, recorder_mock
) -> None:
    groupe = Groupe("g", "Piscine", PISCINE.stat_energie, (), "Autres")
    appels = []

    def faux(hass, debut, fin, ids, period, units, types):
        appels.append(set(ids))
        return {}

    with patch(SDP, side_effect=faux), patch(GLS, side_effect=_faux_derniere):
        mesure = await lire_mesure(hass, CPT, [], DEBUT, FIN, [groupe])
    assert PISCINE.stat_energie in appels[0]
    assert mesure.derniere[PISCINE.stat_energie] == FIN_PISCINE


async def test_references(hass: HomeAssistant, recorder_mock) -> None:
    await hass.config.async_set_time_zone("Europe/Paris")
    jours = [datetime(2026, 11, j, tzinfo=PARIS).timestamp() for j in (20, 21, 22)]
    lignes = {
        ROUGE_HP: [
            {"start": jours[0], "change": 0.0},
            {"start": jours[1], "change": 2.0},
            {"start": jours[2], "change": 0.0},
        ],
        f"{ROUGE_HP}_cost": [
            {"start": jours[0], "change": 0.0},
            {"start": jours[1], "change": 1.416},
            {"start": jours[2], "change": 0.0},
        ],
    }
    appels = []

    def faux(hass, debut, fin, ids, period, units, types):
        appels.append((debut, fin, period))
        return lignes

    avant = datetime(2026, 11, 25, 6, tzinfo=PARIS)
    with patch(SDP, side_effect=faux):
        refs = await lire_references(hass, CPT, avant)
    assert refs["rouge_hp"][0] == pytest.approx(0.708)
    assert refs["rouge_hp"][1] == date(2026, 11, 21)
    # Lecture depuis le début du jour tombant 60 jours avant : agrégat entier.
    assert appels[0] == (datetime(2026, 9, 26, tzinfo=PARIS), avant, "day")


async def test_derniere_heure_compilee(hass: HomeAssistant, recorder_mock) -> None:
    with patch(GLS, side_effect=_faux_derniere):
        fin = await derniere_heure_compilee(hass, CPT)
    assert fin == datetime.fromtimestamp(T + 3600, timezone.utc)
    with patch(GLS, return_value={}):
        assert await derniere_heure_compilee(hass, CPT) is None


def test_fenetre_jour():
    debut, fin = fenetre_jour(date(2026, 11, 26), PARIS)
    assert debut == datetime(2026, 11, 25, 6, tzinfo=PARIS)
    assert fin == datetime(2026, 11, 27, 6, tzinfo=PARIS)


async def test_lire_dernieres(hass: HomeAssistant, recorder_mock) -> None:
    appels = []

    def faux(hass, nombre, statistic_id, convertir, types):
        appels.append(statistic_id)
        return _faux_derniere(hass, nombre, statistic_id, convertir, types)

    with patch(GLS, side_effect=faux):
        dernieres = await lire_dernieres(
            hass, [PISCINE.stat_energie, ROUGE_HP, PISCINE.stat_energie]
        )
    assert dernieres == {
        PISCINE.stat_energie: FIN_PISCINE,
        ROUGE_HP: datetime.fromtimestamp(T + 3600, timezone.utc),
    }
    assert appels == [PISCINE.stat_energie, ROUGE_HP]


async def test_lire_dernieres_statistique_inconnue(hass: HomeAssistant, recorder_mock) -> None:
    with patch(GLS, side_effect=_faux_derniere):
        dernieres = await lire_dernieres(hass, ["sensor.inexistant"])
    assert dernieres == {"sensor.inexistant": None}


async def test_prix_par_compteur(hass: HomeAssistant, recorder_mock) -> None:
    await hass.config.async_set_time_zone("Europe/Paris")
    autre = "sensor.autre_rouge_hp"
    sans_cout = "sensor.sans_cout"
    j20, j21 = (datetime(2026, 11, j, tzinfo=PARIS).timestamp() for j in (20, 21))
    lignes = {
        ROUGE_HP: [{"start": j20, "change": 2.0}],
        f"{ROUGE_HP}_cost": [{"start": j20, "change": 1.0}],
        autre: [{"start": j21, "change": 1.0}],
        f"{autre}_cost": [{"start": j21, "change": 0.6468}],
        sans_cout: [{"start": j21, "change": 3.0}],
    }
    cpt = [*CPT, Compteur(autre, f"{autre}_cost", "rouge_hp"), Compteur(sans_cout, None, "rouge_hp")]
    appels = []

    def faux(hass, debut, fin, ids, period, units, types):
        appels.append(set(ids))
        return lignes

    avant = datetime(2026, 11, 25, 6, tzinfo=PARIS)
    with patch(SDP, side_effect=faux):
        prix = await lire_prix_compteurs(hass, cpt, avant)
    assert prix[ROUGE_HP] == (pytest.approx(0.5), date(2026, 11, 20))
    assert prix[autre] == (pytest.approx(0.6468), date(2026, 11, 21))
    assert sans_cout not in prix
    assert sans_cout not in appels[0]


def test_references_avant():
    from custom_components.energy_cost.sources import PrixDuJour, references_avant

    def ligne(j, prix, periode="rouge_hp", stat=ROUGE_HP):
        debut = datetime(2026, 11, j, tzinfo=PARIS)
        return PrixDuJour(stat, periode, debut.timestamp(), debut.date(), prix)

    historique = [ligne(20, 0.60), ligne(24, 0.65), ligne(26, 0.70), ligne(22, 0.17, "blanc_hp")]
    avant = datetime(2026, 11, 25, 6, tzinfo=PARIS)
    assert references_avant(historique, avant) == {
        "rouge_hp": (0.65, date(2026, 11, 24)),
        "blanc_hp": (0.17, date(2026, 11, 22)),
    }
    # Au-delà de 60 jours, un prix n'est plus repris.
    assert references_avant(historique, datetime(2027, 1, 30, tzinfo=PARIS)) == {}


def test_references_avant_garde_le_premier_jour_partiel():
    """60 jours avant le 25/11 à 6 h tombent le 26/09 à 6 h : l'agrégat du 26/09
    (début à minuit) reste candidat (remarque Copilot PR #7)."""
    from custom_components.energy_cost.sources import PrixDuJour, references_avant

    debut = datetime(2026, 9, 26, tzinfo=PARIS)
    historique = [PrixDuJour(ROUGE_HP, "rouge_hp", debut.timestamp(), debut.date(), 0.65)]
    avant = datetime(2026, 11, 25, 6, tzinfo=PARIS)
    assert references_avant(historique, avant) == {"rouge_hp": (0.65, date(2026, 9, 26))}
