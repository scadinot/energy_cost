"""Groupes lus dans l'entrée de configuration (spec groupes § 4)."""
from __future__ import annotations

from homeassistant.config_entries import ConfigSubentryData
from pytest_homeassistant_custom_component.common import MockConfigEntry

from custom_components.energy_cost import EnergyCostData
from custom_components.energy_cost.calcul import Groupe
from custom_components.energy_cost.const import (
    CONF_MEMBRES,
    CONF_NOM,
    CONF_NOM_RESTE,
    CONF_STAT_ENERGIE,
    DOMAIN,
    SOUS_ENTREE_APPAREIL,
    SOUS_ENTREE_GROUPE,
)


def _appareil(ident: str, nom: str, stat: str) -> ConfigSubentryData:
    return ConfigSubentryData(
        data={CONF_NOM: nom, CONF_STAT_ENERGIE: stat},
        subentry_id=ident,
        subentry_type=SOUS_ENTREE_APPAREIL,
        title=nom,
        unique_id=None,
    )


def _groupe(ident: str, nom: str, data: dict) -> ConfigSubentryData:
    return ConfigSubentryData(
        data={CONF_NOM: nom, **data},
        subentry_id=ident,
        subentry_type=SOUS_ENTREE_GROUPE,
        title=nom,
        unique_id=None,
    )


def _entree(*sous_entrees: ConfigSubentryData) -> MockConfigEntry:
    return MockConfigEntry(
        domain=DOMAIN, data={}, unique_id=DOMAIN, subentries_data=list(sous_entrees)
    )


def test_groupes_lus_depuis_l_entree():
    entree = _entree(
        _appareil("odyssey", "Odyssey", "sensor.shelly_plug_8_energy"),
        _groupe(
            "info",
            "Informatique",
            {CONF_STAT_ENERGIE: "sensor.ryzen_energy", CONF_MEMBRES: ["odyssey"], CONF_NOM_RESTE: "PC Ryzen"},
        ),
    )
    data = EnergyCostData.depuis_entree(entree)
    assert data.groupes == [
        Groupe("info", "Informatique", "sensor.ryzen_energy", ("odyssey",), "PC Ryzen")
    ]


def test_groupe_sans_compteur_ni_nom_de_reste():
    entree = _entree(
        _appareil("filtration", "Filtration", "sensor.filtration_energy"),
        _groupe("piscine", "Piscine", {CONF_MEMBRES: ["filtration"]}),
    )
    assert EnergyCostData.depuis_entree(entree).groupes == [
        Groupe("piscine", "Piscine", None, ("filtration",), "Autres")
    ]


def test_groupes_orphelins():
    entree = _entree(
        _appareil("odyssey", "Odyssey", "sensor.shelly_plug_8_energy"),
        _groupe(
            "info",
            "Informatique",
            {CONF_STAT_ENERGIE: "sensor.ryzen_energy", CONF_MEMBRES: ["odyssey", "supprime"]},
        ),
        _groupe("piscine", "Piscine", {CONF_MEMBRES: ["disparu"]}),
    )
    groupes = EnergyCostData.depuis_entree(entree).groupes
    assert [g.id for g in groupes] == ["info"]
    assert groupes[0].membres == ("odyssey",)


def test_entree_0_1_sans_groupe():
    entree = _entree(_appareil("ryzen", "Ryzen", "sensor.ryzen_energy"))
    assert EnergyCostData.depuis_entree(entree).groupes == []
