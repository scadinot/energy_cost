"""Assistant de configuration : entrée unique en version 2, document dans les options."""
from __future__ import annotations

from unittest.mock import patch

import pytest
from homeassistant import config_entries
from homeassistant.core import HomeAssistant
from homeassistant.data_entry_flow import FlowResultType
from pytest_homeassistant_custom_component.common import MockConfigEntry

from custom_components.energy_cost.config_flow import EnergyCostConfigFlow
from custom_components.energy_cost.const import (
    CONF_PERIODE,
    CONF_STAT_COUT,
    CONF_STAT_ENERGIE,
    DOC_COMPTEURS,
    DOMAIN,
)
from custom_components.energy_cost.document import document_vide

ROUGE_HP = "sensor.tele_heures_pleines_jours_rouges"
PISCINE = "sensor.shelly_em_3_channel_1_energy"
ODYSSEY = "sensor.shelly_plug_8_energy"
FILTRATION = "sensor.filtration_energy"
RYZEN = "sensor.ryzen_energy"
LSI = "custom_components.energy_cost.regles.list_statistic_ids"


def _stat(statistic_id: str, unit_class: str | None = "energy", has_sum: bool = True) -> dict:
    return {
        "statistic_id": statistic_id,
        "has_sum": has_sum,
        "unit_class": unit_class,
        "statistics_unit_of_measurement": "kWh" if unit_class == "energy" else "EUR",
        "source": "recorder",
        "name": None,
    }


GAZ = "sensor.energie_quotidienne_gazpar"

STATS = [
    _stat(ROUGE_HP),
    _stat(f"{ROUGE_HP}_cost", unit_class=None),
    _stat(GAZ),
    _stat(f"{GAZ}_cost", unit_class=None),
    _stat("sensor.ryzen_energy"),
    _stat(PISCINE),
    _stat(ODYSSEY),
    _stat(FILTRATION),
    _stat("sensor.temperature", unit_class="temperature", has_sum=False),
    # Total monétaire à somme, mais en dollars : pas un coût en euros.
    {**_stat("sensor.depense_usd", unit_class=None), "statistics_unit_of_measurement": "USD"},
]


@pytest.fixture(autouse=True)
def auto_enable_custom_integrations(recorder_mock, enable_custom_integrations):
    """Le recorder doit être prêt avant `hass` : on l'installe en premier."""
    yield


@pytest.fixture(autouse=True)
def statistiques():
    with patch(LSI, return_value=STATS):
        yield


@pytest.fixture
async def entree(hass: HomeAssistant) -> MockConfigEntry:
    entry = MockConfigEntry(
        domain=DOMAIN,
        data={},
        options=document_vide(),
        version=2,
        unique_id=DOMAIN,
    )
    entry.add_to_hass(hass)
    assert await hass.config_entries.async_setup(entry.entry_id)
    await hass.async_block_till_done()
    return entry


async def test_creation_avec_compteurs_proposes(hass: HomeAssistant) -> None:
    result = await hass.config_entries.flow.async_init(
        DOMAIN, context={"source": config_entries.SOURCE_USER}
    )
    assert result["type"] is FlowResultType.FORM
    assert result["step_id"] == "user"
    schema = result["data_schema"].schema
    cle = next(iter(schema))
    # Le gaz a aussi un coût : proposé, mais pas coché (période indevinable).
    assert cle.default() == [ROUGE_HP]
    options = schema[cle].config["options"]
    assert [o["value"] for o in options] == [ROUGE_HP, GAZ]

    result = await hass.config_entries.flow.async_configure(
        result["flow_id"], {"compteurs": [ROUGE_HP]}
    )
    assert result["type"] is FlowResultType.FORM
    assert result["step_id"] == "periodes"
    # Période devinée d'après le nom de l'index.
    cle = next(iter(result["data_schema"].schema))
    assert cle.default() == "rouge_hp"

    result = await hass.config_entries.flow.async_configure(
        result["flow_id"], {ROUGE_HP: "rouge_hp"}
    )
    assert result["type"] is FlowResultType.CREATE_ENTRY
    assert result["title"] == "Energy Cost"
    entry = result["result"]
    assert entry.version == 2
    assert entry.subentries == {}
    compteurs = entry.options[DOC_COMPTEURS]
    assert len(compteurs) == 1
    assert compteurs[0].pop("id")
    assert compteurs[0] == {
        CONF_STAT_ENERGIE: ROUGE_HP,
        CONF_STAT_COUT: f"{ROUGE_HP}_cost",
        CONF_PERIODE: "rouge_hp",
    }


async def test_creation_sans_compteur_propose(hass: HomeAssistant) -> None:
    with patch(LSI, return_value=[_stat("sensor.ryzen_energy")]):
        result = await hass.config_entries.flow.async_init(
            DOMAIN, context={"source": config_entries.SOURCE_USER}
        )
    assert result["type"] is FlowResultType.CREATE_ENTRY
    assert result["result"].subentries == {}
    assert result["result"].version == 2
    assert dict(result["result"].options) == document_vide()


async def test_une_seule_entree(hass: HomeAssistant, entree) -> None:
    result = await hass.config_entries.flow.async_init(
        DOMAIN, context={"source": config_entries.SOURCE_USER}
    )
    assert result["type"] is FlowResultType.ABORT
    assert result["reason"] == "single_instance_allowed"


async def test_pas_d_options_ni_sous_entrees(entree) -> None:
    assert EnergyCostConfigFlow.async_supports_options_flow(entree) is False
    assert EnergyCostConfigFlow.async_get_supported_subentry_types(entree) == {}
