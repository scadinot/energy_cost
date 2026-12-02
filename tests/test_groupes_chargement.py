"""Groupes lus dans le document de l'entrée de configuration."""
from __future__ import annotations

from pytest_homeassistant_custom_component.common import MockConfigEntry

from custom_components.energy_cost import EnergyCostData
from custom_components.energy_cost.calcul import Groupe
from custom_components.energy_cost.const import DOMAIN
from custom_components.energy_cost.document import document_vide


def _appareil(ident: str, nom: str, stat: str) -> dict:
    return {"id": ident, "nom": nom, "stat_energie": stat}


def _groupe(ident: str, nom: str, **donnees) -> dict:
    return {"id": ident, "nom": nom, "stat_energie": None, "membres": [], "nom_reste": "Autres", **donnees}


def _entree(appareils=(), groupes=()) -> MockConfigEntry:
    document = {**document_vide(), "appareils": list(appareils), "groupes": list(groupes)}
    return MockConfigEntry(domain=DOMAIN, data={}, unique_id=DOMAIN, options=document, version=2)


def test_groupes_lus_depuis_l_entree():
    entree = _entree(
        [_appareil("odyssey", "Odyssey", "sensor.shelly_plug_8_energy")],
        [_groupe("info", "Informatique", stat_energie="sensor.ryzen_energy", membres=["odyssey"], nom_reste="PC Ryzen")],
    )
    data = EnergyCostData.depuis_entree(entree)
    assert data.groupes == [Groupe("info", "Informatique", "sensor.ryzen_energy", ("odyssey",), "PC Ryzen")]
    assert data.document == dict(entree.options) and data.document is not entree.options


def test_groupe_sans_compteur_ni_nom_de_reste():
    entree = _entree(
        [_appareil("filtration", "Filtration", "sensor.filtration_energy")],
        [_groupe("piscine", "Piscine", membres=["filtration"], nom_reste="")],
    )
    assert EnergyCostData.depuis_entree(entree).groupes == [
        Groupe("piscine", "Piscine", None, ("filtration",), "Autres")
    ]


def test_groupes_orphelins():
    entree = _entree(
        [_appareil("odyssey", "Odyssey", "sensor.shelly_plug_8_energy")],
        [
            _groupe("info", "Informatique", stat_energie="sensor.ryzen_energy", membres=["odyssey", "supprime"]),
            _groupe("piscine", "Piscine", membres=["disparu"]),
        ],
    )
    data = EnergyCostData.depuis_entree(entree)
    assert [g.id for g in data.groupes] == ["info"]
    assert data.groupes[0].membres == ("odyssey",)
    assert [g.id for g in data.groupes_vides] == ["piscine"]


def test_entree_sans_groupe():
    data = EnergyCostData.depuis_entree(_entree([_appareil("ryzen", "Ryzen", "sensor.ryzen_energy")]))
    assert data.groupes == [] and data.groupes_vides == []
