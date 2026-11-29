"""De bout en bout : statistiques importées dans un vrai recorder, aucune lecture simulée.

Vérifie la tuyauterie que les autres tests remplacent : ordre des arguments,
identifiants, clés `start` / `end`, type `change` et conversion d'unité.
"""
from __future__ import annotations

from datetime import date, datetime, timedelta, timezone

import pytest
from homeassistant.components.recorder.models import StatisticMeanType
from homeassistant.components.recorder.statistics import async_import_statistics
from homeassistant.config_entries import ConfigSubentryData
from pytest_homeassistant_custom_component.common import MockConfigEntry
from pytest_homeassistant_custom_component.components.recorder.common import (
    async_wait_recording_done,
)

from custom_components.energy_cost.const import (
    CONF_NOM,
    CONF_PERIODE,
    CONF_STAT_COUT,
    CONF_STAT_ENERGIE,
    DOMAIN,
)

from custom_components.energy_cost.websocket import async_jour

from .donnees import APPAREILS_KWH, KWH, PARIS, PERIODE_DE, PRIX, RYZEN

DEBUT = datetime(2026, 11, 26, tzinfo=PARIS)


@pytest.fixture(autouse=True)
def auto_enable_custom_integrations(recorder_mock, enable_custom_integrations):
    """Le recorder doit être prêt avant `hass` : on l'installe en premier."""
    yield


def _importer(hass, statistic_id: str, unite: str, valeurs: list[float], unit_class) -> None:
    """24 heures du 26/11, précédées d'une ligne à 0 pour que la 1re variation soit juste."""
    lignes = []
    somme = 0.0
    avant = DEBUT.astimezone(timezone.utc) - timedelta(hours=1)
    lignes.append({"start": avant, "state": 0.0, "sum": 0.0})
    for h, v in enumerate(valeurs):
        somme += v
        debut = DEBUT.astimezone(timezone.utc) + timedelta(hours=h)
        lignes.append({"start": debut, "state": somme, "sum": somme})
    async_import_statistics(
        hass,
        {
            "mean_type": StatisticMeanType.NONE,
            "has_sum": True,
            "name": None,
            "source": "recorder",
            "statistic_id": statistic_id,
            "unit_class": unit_class,
            "unit_of_measurement": unite,
        },
        lignes,
    )


async def test_jour_26_11_depuis_le_recorder(hass, freezer) -> None:
    await hass.config.async_set_time_zone("Europe/Paris")
    freezer.move_to(datetime(2026, 11, 28, 12, 30, tzinfo=PARIS))
    for stat, valeurs in KWH.items():
        # Index en Wh : le recorder doit convertir en kWh.
        _importer(hass, stat, "Wh", [v * 1000 for v in valeurs], "energy")
        _importer(hass, f"{stat}_cost", "EUR", [v * PRIX[stat] for v in valeurs], None)
    _importer(hass, RYZEN, "kWh", APPAREILS_KWH[RYZEN], "energy")
    await async_wait_recording_done(hass)

    entry = MockConfigEntry(
        domain=DOMAIN,
        data={},
        unique_id=DOMAIN,
        subentries_data=[
            *[
                ConfigSubentryData(
                    data={
                        CONF_STAT_ENERGIE: stat,
                        CONF_STAT_COUT: f"{stat}_cost",
                        CONF_PERIODE: periode,
                    },
                    subentry_type="compteur",
                    title=periode,
                    unique_id=None,
                )
                for stat, periode in PERIODE_DE.items()
            ],
            ConfigSubentryData(
                data={CONF_NOM: "Ryzen", CONF_STAT_ENERGIE: RYZEN},
                subentry_type="appareil",
                title="Ryzen",
                unique_id=None,
            ),
        ],
    )
    entry.add_to_hass(hass)
    assert await hass.config_entries.async_setup(entry.entry_id)
    await hass.async_block_till_done()

    # Appel direct (le jeton WebSocket ne survit pas au retour dans le passé de freezer).
    r = await async_jour(hass, entry.runtime_data, date(2026, 11, 26))
    assert r["maison"]["kwh"] == pytest.approx(33.427, abs=1e-3)
    assert r["maison"]["eur"] == pytest.approx(15.36, abs=5e-3)
    assert r["couleur"] == "rouge"
    ryzen = r["appareils"][0]
    assert ryzen["nom"] == "Ryzen"
    assert ryzen["eur"] == pytest.approx(3.87, abs=5e-3)
    assert r["heures"][19]["prix"] == pytest.approx(0.6468)
