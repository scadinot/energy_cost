"""Migration des sous-entrées (0.3) vers le document (0.4.0), nettoyage et prise en compte."""
from __future__ import annotations

import json
from datetime import date
from pathlib import Path

import pytest
from homeassistant.config_entries import ConfigEntryState, ConfigSubentryData
from homeassistant.core import HomeAssistant
from pytest_homeassistant_custom_component.common import MockConfigEntry

from custom_components.energy_cost.const import CLE_AVANT, DOMAIN
from custom_components.energy_cost.document import document_vide

FIXTURE = Path(__file__).parent / "fixtures" / "entree_0_3.json"
ROUGE_HP = "sensor.tele_heures_pleines_jours_rouges"
RYZEN = "sensor.ryzen_energy"
ODYSSEY = "sensor.shelly_plug_8_energy"


@pytest.fixture(autouse=True)
def auto_enable_custom_integrations(recorder_mock, enable_custom_integrations):
    """Le recorder doit être prêt avant `hass` : on l'installe en premier."""
    yield


def _sous_entree(ident: str, type_: str, titre: str, donnees: dict) -> ConfigSubentryData:
    return ConfigSubentryData(
        data=donnees, subentry_id=ident, subentry_type=type_, title=titre, unique_id=None
    )


async def _demarrer(hass: HomeAssistant, entry: MockConfigEntry) -> bool:
    entry.add_to_hass(hass)
    ok = await hass.config_entries.async_setup(entry.entry_id)
    await hass.async_block_till_done()
    return ok


COMPTEUR = {"stat_energie": ROUGE_HP, "stat_cout": f"{ROUGE_HP}_cost", "periode": "rouge_hp"}
ODYSSEE = {"nom": "Odyssey", "stat_energie": ODYSSEY}
INFORMATIQUE = {
    "nom": "Informatique",
    "stat_energie": RYZEN,
    "membres": ["a1", "disparu"],
    "nom_reste": "PC Ryzen",
}


async def test_migration_0_3(hass: HomeAssistant) -> None:
    entry = MockConfigEntry(
        domain=DOMAIN,
        data={},
        unique_id=DOMAIN,
        version=1,
        options={"abonnement_annuel": 245.0, "plafond_kwh": 15.0},
        subentries_data=[
            _sous_entree("c1", "compteur", "Rouge HP", COMPTEUR),
            _sous_entree("a1", "appareil", "Odyssey", ODYSSEE),
            _sous_entree("g1", "groupe", "Informatique", INFORMATIQUE),
        ],
    )
    assert await _demarrer(hass, entry)

    assert entry.state is ConfigEntryState.LOADED
    assert entry.version == 2
    assert entry.subentries == {}
    assert dict(entry.options) == {
        "abonnement_annuel": 245.0,
        "plafond_kwh": 15.0,
        "compteurs": [{"id": "c1", **COMPTEUR}],
        "appareils": [{"id": "a1", **ODYSSEE}],
        "groupes": [
            {
                "id": "g1",
                "nom": "Informatique",
                "stat_energie": RYZEN,
                "membres": ["a1"],
                "nom_reste": "PC Ryzen",
            }
        ],
        "masquees": [],
    }
    avant = entry.data[CLE_AVANT]
    assert avant["options"] == {"abonnement_annuel": 245.0, "plafond_kwh": 15.0}
    assert avant["sous_entrees"] == [
        {"type": "compteur", "id": "c1", "titre": "Rouge HP", "donnees": COMPTEUR},
        {"type": "appareil", "id": "a1", "titre": "Odyssey", "donnees": ODYSSEE},
        {"type": "groupe", "id": "g1", "titre": "Informatique", "donnees": INFORMATIQUE},
    ]
    assert entry.runtime_data.appareils[0].id == "a1"


async def test_migration_groupe_devenu_vide_garde(hass: HomeAssistant) -> None:
    entry = MockConfigEntry(
        domain=DOMAIN,
        data={},
        unique_id=DOMAIN,
        version=1,
        options={},
        subentries_data=[
            _sous_entree(
                "g1", "groupe", "Piscine", {"nom": "Piscine", "stat_energie": None, "membres": ["disparu"]}
            ),
        ],
    )
    assert await _demarrer(hass, entry)

    groupes = entry.options["groupes"]
    assert [(g["id"], g["nom"], g["membres"]) for g in groupes] == [("g1", "Piscine", [])]
    assert [g.id for g in entry.runtime_data.groupes_vides] == ["g1"]
    assert entry.runtime_data.groupes == []


async def test_migration_sous_entree_malformee_ne_modifie_rien(hass: HomeAssistant) -> None:
    """Un compteur sans période : la migration échoue sans rien écrire."""
    options = {"abonnement_annuel": 245.0}
    entry = MockConfigEntry(
        domain=DOMAIN,
        data={},
        unique_id=DOMAIN,
        version=1,
        options=options,
        subentries_data=[
            _sous_entree("c1", "compteur", "Rouge HP", {"stat_energie": ROUGE_HP}),
            _sous_entree("a1", "appareil", "Odyssey", ODYSSEE),
        ],
    )
    assert not await _demarrer(hass, entry)

    assert entry.state is ConfigEntryState.MIGRATION_ERROR
    assert entry.version == 1
    assert set(entry.subentries) == {"c1", "a1"}
    assert dict(entry.options) == options
    assert CLE_AVANT not in entry.data


@pytest.mark.parametrize(
    "sous_entree",
    [
        _sous_entree("c1", "compteur", "Rouge HP", {"stat_energie": [], "periode": "rouge_hp"}),
        _sous_entree("c1", "compteur", "Rouge HP", {"stat_energie": ROUGE_HP, "periode": "violet"}),
        _sous_entree("c1", "compteur", "Rouge HP", {**COMPTEUR, "stat_cout": 3}),
        _sous_entree("a2", "appareil", "Sans nom", {"nom": "  ", "stat_energie": ODYSSEY}),
        _sous_entree("a2", "appareil", "Liste", {"nom": "Liste", "stat_energie": [ODYSSEY]}),
        _sous_entree("g1", "groupe", "Groupe", {**INFORMATIQUE, "membres": "a1"}),
        _sous_entree("x1", "inconnu", "Inconnu", {}),
    ],
)
async def test_migration_donnees_invalides_ne_modifie_rien(
    hass: HomeAssistant, sous_entree: ConfigSubentryData
) -> None:
    """Type inconnu ou champ invalide : l'entrée reste intacte en version 1."""
    entry = MockConfigEntry(
        domain=DOMAIN,
        data={},
        unique_id=DOMAIN,
        version=1,
        options={},
        subentries_data=[_sous_entree("a1", "appareil", "Odyssey", ODYSSEE), sous_entree],
    )
    assert not await _demarrer(hass, entry)

    assert entry.state is ConfigEntryState.MIGRATION_ERROR
    assert entry.version == 1
    assert len(entry.subentries) == 2
    assert CLE_AVANT not in entry.data


async def test_version_inconnue_refusee(hass: HomeAssistant) -> None:
    entry = MockConfigEntry(domain=DOMAIN, data={}, unique_id=DOMAIN, version=3, options={})
    assert not await _demarrer(hass, entry)
    assert entry.state is ConfigEntryState.MIGRATION_ERROR


async def test_nettoyage_sous_entrees_restantes(hass: HomeAssistant) -> None:
    """Migration interrompue après l'écriture du document : la sous-entrée restante part."""
    document = {**document_vide(), "appareils": [{"id": "a1", **ODYSSEE}]}
    avant = {"options": {}, "sous_entrees": [{"type": "appareil", "id": "a1", "titre": "Odyssey", "donnees": ODYSSEE}]}
    entry = MockConfigEntry(
        domain=DOMAIN,
        data={CLE_AVANT: avant},
        unique_id=DOMAIN,
        version=2,
        options=document,
        subentries_data=[_sous_entree("a1", "appareil", "Odyssey", ODYSSEE)],
    )
    assert await _demarrer(hass, entry)

    assert entry.state is ConfigEntryState.LOADED
    assert entry.subentries == {}
    assert dict(entry.options) == document
    assert entry.data[CLE_AVANT] == avant


async def test_migration_entree_reelle(hass: HomeAssistant) -> None:
    """L'entrée réelle relevée le 02/12/2026 : 30 sous-entrées, rien ne se perd."""
    releve = json.loads(FIXTURE.read_text(encoding="utf-8"))
    entry = MockConfigEntry(
        domain=DOMAIN,
        data={},
        unique_id=DOMAIN,
        version=1,
        options=releve["options"],
        subentries_data=[
            _sous_entree(s["id"], s["type"], s["titre"], s["donnees"]) for s in releve["sous_entrees"]
        ],
    )
    assert await _demarrer(hass, entry)

    assert entry.state is ConfigEntryState.LOADED
    assert entry.version == 2
    assert entry.subentries == {}
    doc = entry.options

    def ids(type_: str) -> set[str]:
        return {s["id"] for s in releve["sous_entrees"] if s["type"] == type_}

    assert len(doc["compteurs"]) == 7
    assert len(doc["appareils"]) == 21
    assert {c["id"] for c in doc["compteurs"]} == ids("compteur")
    assert {a["id"] for a in doc["appareils"]} == ids("appareil")
    assert {g["id"] for g in doc["groupes"]} == ids("groupe")
    groupes = {g["nom"]: g for g in doc["groupes"]}
    assert set(groupes) == {"Informatique", "Piscine"}
    assert len(groupes["Informatique"]["membres"]) == 2
    assert len(groupes["Piscine"]["membres"]) == 7
    anciens = {s["id"]: s["donnees"] for s in releve["sous_entrees"]}
    for g in doc["groupes"]:
        assert g["membres"] == anciens[g["id"]]["membres"]
        assert g["stat_energie"] == anciens[g["id"]]["stat_energie"]
    for c in doc["compteurs"]:
        assert {k: c[k] for k in ("periode", "stat_energie", "stat_cout")} == anciens[c["id"]]
    for a in doc["appareils"]:
        assert {"nom": a["nom"], "stat_energie": a["stat_energie"]} == anciens[a["id"]]
    assert "abonnement_annuel" not in doc
    assert doc["plafond_kwh"] == 15
    assert doc["masquees"] == []

    # La copie garde les 30 sous-entrées telles quelles.
    assert entry.data[CLE_AVANT]["sous_entrees"] == releve["sous_entrees"]
    assert entry.data[CLE_AVANT]["options"] == releve["options"]
    # Tout s'enregistre en JSON (le stockage est simulé dans les tests).
    json.dumps(dict(entry.data))
    json.dumps(dict(entry.options))


async def test_pas_de_rechargement_a_la_mise_a_jour(hass: HomeAssistant) -> None:
    from custom_components.energy_cost import remplacer_donnees

    document = {**document_vide(), "appareils": [{"id": "a1", **ODYSSEE}]}
    entry = MockConfigEntry(domain=DOMAIN, data={}, unique_id=DOMAIN, version=2, options=document)
    assert await _demarrer(hass, entry)
    avant = entry.runtime_data
    avant.cache[date(2026, 11, 26)] = {"rangé": True}

    nouveau = {**document, "appareils": [{"id": "a1", **ODYSSEE}, {"id": "a2", "nom": "Ryzen", "stat_energie": RYZEN}]}
    hass.config_entries.async_update_entry(entry, options=nouveau)
    await hass.async_block_till_done()
    assert entry.runtime_data is avant
    assert entry.state is ConfigEntryState.LOADED

    donnees = remplacer_donnees(entry)
    assert donnees is entry.runtime_data
    assert donnees is not avant
    assert donnees.cache == {}
    assert [a.id for a in donnees.appareils] == ["a1", "a2"]
    assert avant.cache == {date(2026, 11, 26): {"rangé": True}}
