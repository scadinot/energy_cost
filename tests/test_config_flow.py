"""Assistant de configuration, sous-entrées compteur / appareil, options."""
from __future__ import annotations

from unittest.mock import patch

import pytest
from homeassistant import config_entries
from homeassistant.config_entries import ConfigSubentryData
from homeassistant.core import HomeAssistant
from homeassistant.data_entry_flow import FlowResultType
from pytest_homeassistant_custom_component.common import MockConfigEntry

from custom_components.energy_cost.const import (
    CONF_ABONNEMENT,
    CONF_NOM,
    CONF_PERIODE,
    CONF_PLAFOND,
    CONF_STAT_COUT,
    CONF_STAT_ENERGIE,
    DOMAIN,
)

ROUGE_HP = "sensor.tele_heures_pleines_jours_rouges"
PISCINE = "sensor.shelly_em_3_channel_1_energy"
ODYSSEY = "sensor.shelly_plug_8_energy"
FILTRATION = "sensor.filtration_energy"
RYZEN = "sensor.ryzen_energy"
LSI = "custom_components.energy_cost.config_flow.list_statistic_ids"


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
        options={},
        unique_id=DOMAIN,
        subentries_data=[
            ConfigSubentryData(
                data={
                    CONF_STAT_ENERGIE: ROUGE_HP,
                    CONF_STAT_COUT: f"{ROUGE_HP}_cost",
                    CONF_PERIODE: "rouge_hp",
                },
                subentry_type="compteur",
                title="Rouge HP",
                unique_id=None,
            )
        ],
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
    sous = list(entry.subentries.values())
    assert len(sous) == 1
    assert sous[0].subentry_type == "compteur"
    assert sous[0].title == "Rouge HP"
    assert dict(sous[0].data) == {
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


async def test_une_seule_entree(hass: HomeAssistant, entree) -> None:
    result = await hass.config_entries.flow.async_init(
        DOMAIN, context={"source": config_entries.SOURCE_USER}
    )
    assert result["type"] is FlowResultType.ABORT
    assert result["reason"] == "single_instance_allowed"


async def _sous_flux(hass, entree, type_, donnees):
    result = await hass.config_entries.subentries.async_init(
        (entree.entry_id, type_), context={"source": config_entries.SOURCE_USER}
    )
    assert result["type"] is FlowResultType.FORM
    return await hass.config_entries.subentries.async_configure(result["flow_id"], donnees)


async def test_ajout_appareil(hass: HomeAssistant, entree) -> None:
    result = await _sous_flux(
        hass, entree, "appareil", {CONF_NOM: "Piscine", CONF_STAT_ENERGIE: PISCINE}
    )
    assert result["type"] is FlowResultType.CREATE_ENTRY
    appareil = next(s for s in entree.subentries.values() if s.subentry_type == "appareil")
    assert appareil.title == "Piscine"
    assert dict(appareil.data) == {CONF_NOM: "Piscine", CONF_STAT_ENERGIE: PISCINE}


async def test_appareil_en_double_refuse(hass: HomeAssistant, entree) -> None:
    await _sous_flux(hass, entree, "appareil", {CONF_NOM: "Piscine", CONF_STAT_ENERGIE: PISCINE})
    await hass.async_block_till_done()
    result = await _sous_flux(
        hass, entree, "appareil", {CONF_NOM: "Piscine 2", CONF_STAT_ENERGIE: PISCINE}
    )
    assert result["type"] is FlowResultType.FORM
    assert result["errors"] == {CONF_STAT_ENERGIE: "deja_configure"}


async def test_appareil_pas_energie_refuse(hass: HomeAssistant, entree) -> None:
    result = await _sous_flux(
        hass, entree, "appareil", {CONF_NOM: "Sonde", CONF_STAT_ENERGIE: "sensor.temperature"}
    )
    assert result["type"] is FlowResultType.FORM
    assert result["errors"] == {CONF_STAT_ENERGIE: "pas_energie"}


async def test_ajout_compteur_cout_prerempli(hass: HomeAssistant, entree) -> None:
    hass.config_entries.async_remove_subentry(entree, next(iter(entree.subentries)))
    await hass.async_block_till_done()
    result = await _sous_flux(
        hass, entree, "compteur", {CONF_STAT_ENERGIE: ROUGE_HP, CONF_PERIODE: "rouge_hp"}
    )
    assert result["type"] is FlowResultType.CREATE_ENTRY
    compteur = next(iter(entree.subentries.values()))
    assert compteur.data[CONF_STAT_COUT] == f"{ROUGE_HP}_cost"
    assert compteur.title == "Rouge HP"


async def test_reconfigurer_compteur(hass: HomeAssistant, entree) -> None:
    sous_id = next(iter(entree.subentries))
    avant = entree.runtime_data
    result = await entree.start_subentry_reconfigure_flow(hass, sous_id)
    assert result["type"] is FlowResultType.FORM
    assert result["step_id"] == "reconfigure"
    result = await hass.config_entries.subentries.async_configure(
        result["flow_id"],
        {
            CONF_STAT_ENERGIE: ROUGE_HP,
            CONF_STAT_COUT: f"{ROUGE_HP}_cost",
            CONF_PERIODE: "rouge_hc",
        },
    )
    assert result["type"] is FlowResultType.ABORT
    assert result["reason"] == "reconfigure_successful"
    await hass.async_block_till_done()
    assert entree.subentries[sous_id].data[CONF_PERIODE] == "rouge_hc"
    assert entree.subentries[sous_id].title == "Rouge HC"
    # Entrée rechargée : nouvelle configuration, cache vide.
    assert entree.runtime_data is not avant
    assert entree.runtime_data.compteurs[0].periode == "rouge_hc"


async def test_options(hass: HomeAssistant, entree) -> None:
    result = await hass.config_entries.options.async_init(entree.entry_id)
    assert result["type"] is FlowResultType.FORM
    result = await hass.config_entries.options.async_configure(
        result["flow_id"], {CONF_ABONNEMENT: 250.0, CONF_PLAFOND: 12.0}
    )
    assert result["type"] is FlowResultType.CREATE_ENTRY
    await hass.async_block_till_done()
    assert entree.options == {CONF_ABONNEMENT: 250.0, CONF_PLAFOND: 12.0}
    assert entree.runtime_data.abonnement_annuel == 250.0
    assert entree.runtime_data.plafond == 12.0


async def test_options_plafond_nul_refuse(hass: HomeAssistant, entree) -> None:
    result = await hass.config_entries.options.async_init(entree.entry_id)
    result = await hass.config_entries.options.async_configure(
        result["flow_id"], {CONF_PLAFOND: 0}
    )
    assert result["type"] is FlowResultType.FORM
    assert result["errors"] == {CONF_PLAFOND: "plafond_invalide"}


async def test_compteur_en_double_refuse(hass: HomeAssistant, entree) -> None:
    """Le même index deux fois serait compté deux fois dans la maison."""
    result = await _sous_flux(
        hass, entree, "compteur", {CONF_STAT_ENERGIE: ROUGE_HP, CONF_PERIODE: "rouge_hp"}
    )
    assert result["type"] is FlowResultType.FORM
    assert result["errors"] == {CONF_STAT_ENERGIE: "deja_configure"}


async def test_reconfigurer_compteur_garde_son_index(hass: HomeAssistant, entree) -> None:
    sous_id = next(iter(entree.subentries))
    result = await entree.start_subentry_reconfigure_flow(hass, sous_id)
    result = await hass.config_entries.subentries.async_configure(
        result["flow_id"],
        {CONF_STAT_ENERGIE: ROUGE_HP, CONF_STAT_COUT: f"{ROUGE_HP}_cost", CONF_PERIODE: "rouge_hp"},
    )
    assert result["type"] is FlowResultType.ABORT


async def _appareils(hass, entree) -> dict[str, str]:
    """Ajoute Odyssey et Filtration ; renvoie leurs identifiants par nom."""
    for nom, stat in (("Odyssey", ODYSSEY), ("Filtration", FILTRATION)):
        await _sous_flux(hass, entree, "appareil", {CONF_NOM: nom, CONF_STAT_ENERGIE: stat})
        await hass.async_block_till_done()
    return {s.title: s.subentry_id for s in entree.subentries.values() if s.subentry_type == "appareil"}


def _choix_membres(result) -> list[str]:
    selecteur = next(v for k, v in result["data_schema"].schema.items() if k == "membres")
    return [o["value"] for o in selecteur.config["options"]]


async def test_ajout_groupe(hass: HomeAssistant, entree) -> None:
    ids = await _appareils(hass, entree)
    result = await _sous_flux(
        hass,
        entree,
        "groupe",
        {CONF_NOM: "Informatique", CONF_STAT_ENERGIE: RYZEN, "membres": [ids["Odyssey"]], "nom_reste": "PC Ryzen"},
    )
    assert result["type"] is FlowResultType.CREATE_ENTRY
    groupe = next(s for s in entree.subentries.values() if s.subentry_type == "groupe")
    assert groupe.title == "Informatique"
    assert dict(groupe.data) == {
        CONF_NOM: "Informatique",
        CONF_STAT_ENERGIE: RYZEN,
        "membres": [ids["Odyssey"]],
        "nom_reste": "PC Ryzen",
    }


async def test_groupe_sans_compteur_nom_reste_par_defaut(hass: HomeAssistant, entree) -> None:
    ids = await _appareils(hass, entree)
    result = await _sous_flux(
        hass, entree, "groupe", {CONF_NOM: "Piscine", "membres": [ids["Filtration"]]}
    )
    assert result["type"] is FlowResultType.CREATE_ENTRY
    groupe = next(s for s in entree.subentries.values() if s.subentry_type == "groupe")
    assert dict(groupe.data) == {
        CONF_NOM: "Piscine",
        "membres": [ids["Filtration"]],
        "nom_reste": "Autres",
    }


async def test_groupe_compteur_d_appareil_refuse(hass: HomeAssistant, entree) -> None:
    ids = await _appareils(hass, entree)
    result = await _sous_flux(
        hass,
        entree,
        "groupe",
        {CONF_NOM: "Bureau", CONF_STAT_ENERGIE: ODYSSEY, "membres": [ids["Filtration"]]},
    )
    assert result["type"] is FlowResultType.FORM
    assert result["errors"] == {CONF_STAT_ENERGIE: "deja_configure"}


async def test_groupe_sans_membre_refuse(hass: HomeAssistant, entree) -> None:
    await _appareils(hass, entree)
    result = await _sous_flux(
        hass, entree, "groupe", {CONF_NOM: "Vide", CONF_STAT_ENERGIE: RYZEN, "membres": []}
    )
    assert result["type"] is FlowResultType.FORM
    assert result["errors"] == {"membres": "aucun_membre"}


async def test_membre_d_un_autre_groupe_absent_des_choix(hass: HomeAssistant, entree) -> None:
    ids = await _appareils(hass, entree)
    await _sous_flux(
        hass, entree, "groupe", {CONF_NOM: "Informatique", CONF_STAT_ENERGIE: RYZEN, "membres": [ids["Odyssey"]]}
    )
    await hass.async_block_till_done()
    result = await hass.config_entries.subentries.async_init(
        (entree.entry_id, "groupe"), context={"source": config_entries.SOURCE_USER}
    )
    assert _choix_membres(result) == [ids["Filtration"]]


async def test_appareil_compteur_de_groupe_refuse(hass: HomeAssistant, entree) -> None:
    ids = await _appareils(hass, entree)
    await _sous_flux(
        hass, entree, "groupe", {CONF_NOM: "Informatique", CONF_STAT_ENERGIE: RYZEN, "membres": [ids["Odyssey"]]}
    )
    await hass.async_block_till_done()
    result = await _sous_flux(hass, entree, "appareil", {CONF_NOM: "Ryzen", CONF_STAT_ENERGIE: RYZEN})
    assert result["type"] is FlowResultType.FORM
    assert result["errors"] == {CONF_STAT_ENERGIE: "deja_configure"}


async def test_reconfigurer_groupe_garde_ses_membres(hass: HomeAssistant, entree) -> None:
    ids = await _appareils(hass, entree)
    await _sous_flux(
        hass, entree, "groupe", {CONF_NOM: "Informatique", CONF_STAT_ENERGIE: RYZEN, "membres": [ids["Odyssey"]]}
    )
    await hass.async_block_till_done()
    sous_id = next(s.subentry_id for s in entree.subentries.values() if s.subentry_type == "groupe")
    result = await entree.start_subentry_reconfigure_flow(hass, sous_id)
    assert result["step_id"] == "reconfigure"
    assert sorted(_choix_membres(result)) == sorted(ids.values())
    result = await hass.config_entries.subentries.async_configure(
        result["flow_id"],
        {CONF_NOM: "Informatique", CONF_STAT_ENERGIE: RYZEN, "membres": [ids["Odyssey"]], "nom_reste": "PC Ryzen"},
    )
    assert result["type"] is FlowResultType.ABORT
    assert result["reason"] == "reconfigure_successful"
    await hass.async_block_till_done()
    assert entree.subentries[sous_id].data["nom_reste"] == "PC Ryzen"
    assert entree.runtime_data.groupes[0].membres == (ids["Odyssey"],)


async def test_reconfigurer_groupe_avec_membre_supprime(hass: HomeAssistant, entree) -> None:
    ids = await _appareils(hass, entree)
    await _sous_flux(
        hass,
        entree,
        "groupe",
        {CONF_NOM: "Bureau", "membres": [ids["Odyssey"], ids["Filtration"]]},
    )
    await hass.async_block_till_done()
    hass.config_entries.async_remove_subentry(entree, ids["Odyssey"])
    await hass.async_block_till_done()
    sous_id = next(s.subentry_id for s in entree.subentries.values() if s.subentry_type == "groupe")
    result = await entree.start_subentry_reconfigure_flow(hass, sous_id)
    cle = next(k for k in result["data_schema"].schema if k == "membres")
    assert cle.description["suggested_value"] == [ids["Filtration"]]


async def _reconfigurer_cout(hass, entree, cout: str):
    sous_id = next(iter(entree.subentries))
    result = await entree.start_subentry_reconfigure_flow(hass, sous_id)
    return await hass.config_entries.subentries.async_configure(
        result["flow_id"],
        {CONF_STAT_ENERGIE: ROUGE_HP, CONF_STAT_COUT: cout, CONF_PERIODE: "rouge_hp"},
    )


async def test_cout_identique_a_l_index_refuse(hass: HomeAssistant, entree) -> None:
    """Le même index en coût ferait lire les kWh comme des euros : 1 €/kWh."""
    result = await _reconfigurer_cout(hass, entree, ROUGE_HP)
    assert result["type"] is FlowResultType.FORM
    assert result["errors"] == {CONF_STAT_COUT: "pas_cout"}


async def test_cout_non_monetaire_refuse(hass: HomeAssistant, entree) -> None:
    for cout in ("sensor.temperature", "sensor.inconnu", "sensor.depense_usd"):
        result = await _reconfigurer_cout(hass, entree, cout)
        assert result["errors"] == {CONF_STAT_COUT: "pas_cout"}, cout


async def test_cout_en_euros_accepte(hass: HomeAssistant, entree) -> None:
    result = await _reconfigurer_cout(hass, entree, f"{ROUGE_HP}_cost")
    assert result["type"] is FlowResultType.ABORT
