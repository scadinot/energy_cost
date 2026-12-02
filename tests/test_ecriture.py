"""Commandes WebSocket d'écriture de la configuration."""
from __future__ import annotations

import asyncio
from copy import deepcopy
from datetime import datetime
from unittest.mock import AsyncMock, patch

import pytest
from homeassistant.core import HomeAssistant
from pytest_homeassistant_custom_component.common import MockConfigEntry

from custom_components.energy_cost.calcul import Mesure
from custom_components.energy_cost.const import CONF_ID, CONF_MEMBRES, CONF_NOM
from custom_components.energy_cost.document import document_vide
from custom_components.energy_cost.regles import MSG_INTROUVABLE

from .donnees import AUTRES, IRVE, LAVE_VAISSELLE, PARIS, QNAP, RYZEN
from .test_websocket import (  # noqa: F401  (fixtures partagées)
    RYZEN_APPAREIL,
    W,
    _appel,
    _compteurs,
    _installer,
    sources,
)

E = "custom_components.energy_cost.ecriture"


def _stats() -> dict:
    return {
        s: {"statistic_id": s, "has_sum": True, "unit_class": "energy", "name": None}
        for s in (RYZEN, QNAP, LAVE_VAISSELLE, IRVE, AUTRES)
    }


async def _lire_stats(*args, **kwargs) -> dict:
    # Cède la main : deux écritures se croisent pendant la lecture.
    await asyncio.sleep(0)
    return _stats()


@pytest.fixture(autouse=True)
def auto_enable_custom_integrations(recorder_mock, enable_custom_integrations):
    yield


@pytest.fixture
async def entree(hass: HomeAssistant, freezer, sources) -> MockConfigEntry:
    await hass.config.async_set_time_zone("Europe/Paris")
    freezer.move_to(datetime(2026, 11, 28, 12, 30, tzinfo=PARIS))
    document = {
        **document_vide(),
        "compteurs": _compteurs(),
        "appareils": [RYZEN_APPAREIL],
    }
    stats = AsyncMock(side_effect=_lire_stats)
    with (
        patch(f"{E}.lire_statistiques", stats),
        patch(f"{W}.lire_statistiques", stats),
    ):
        entry = await _installer(hass, document)
        yield entry


def _ajout(nom: str, stat: str) -> dict:
    return {
        "type": "energy_cost/appareil/enregistrer",
        "nom": nom,
        "stat_energie": stat,
        "groupe": None,
    }


async def test_ajout_appareil(hass, entree, hass_ws_client) -> None:
    rep = await _appel(hass_ws_client, hass, _ajout("QNAP", QNAP))
    assert rep["success"], rep
    r = rep["result"]
    assert r["id"]
    assert r["id"] in {a["id"] for a in r["config"]["appareils"]}
    assert r["id"] in {a[CONF_ID] for a in entree.options["appareils"]}


async def test_refus_n_ecrit_rien(hass, entree, hass_ws_client) -> None:
    avant = deepcopy(dict(entree.options))
    rep = await _appel(hass_ws_client, hass, _ajout("Doublon", RYZEN))
    assert rep["success"], rep
    assert rep["result"] == {
        "erreur": {
            "champ": "stat_energie",
            "message": "Cette statistique est déjà utilisée par « Ryzen ».",
        }
    }
    assert dict(entree.options) == avant


async def test_refus_introuvable(hass, entree, hass_ws_client) -> None:
    rep = await _appel(
        hass_ws_client, hass, {"type": "energy_cost/appareil/supprimer", "ident": "absent"}
    )
    assert rep["result"] == {"erreur": {"champ": None, "message": MSG_INTROUVABLE}}


async def test_non_admin_refuse(hass, entree, hass_ws_client, hass_read_only_access_token) -> None:
    client = await hass_ws_client(hass, hass_read_only_access_token)
    await client.send_json_auto_id(_ajout("QNAP", QNAP))
    rep = await client.receive_json()
    assert rep["success"] is False
    assert rep["error"]["code"] == "unauthorized"
    assert len(entree.options["appareils"]) == 1


async def test_deplacer_et_supprimer_groupe(hass, entree, hass_ws_client) -> None:
    rep = await _appel(
        hass_ws_client,
        hass,
        {"type": "energy_cost/groupe/enregistrer", "nom": "Bureau", "premier_membre": "ryzen"},
    )
    assert rep["success"], rep
    gid = rep["result"]["id"]
    assert entree.options["groupes"][0][CONF_MEMBRES] == ["ryzen"]

    rep = await _appel(
        hass_ws_client, hass, {"type": "energy_cost/deplacer", "appareil": "ryzen", "groupe": None}
    )
    assert rep["result"]["id"] == "ryzen"
    assert entree.options["groupes"][0][CONF_MEMBRES] == []

    await _appel(
        hass_ws_client, hass, {"type": "energy_cost/deplacer", "appareil": "ryzen", "groupe": gid}
    )
    assert entree.options["groupes"][0][CONF_MEMBRES] == ["ryzen"]

    rep = await _appel(hass_ws_client, hass, {"type": "energy_cost/groupe/supprimer", "ident": gid})
    assert rep["success"], rep
    assert entree.options["groupes"] == []
    assert [a[CONF_ID] for a in entree.options["appareils"]] == ["ryzen"]
    assert rep["result"]["config"]["groupes"] == []
    assert [a["id"] for a in rep["result"]["config"]["appareils"]] == ["ryzen"]


async def test_reglages_et_masquer(hass, entree, hass_ws_client) -> None:
    rep = await _appel(
        hass_ws_client,
        hass,
        {"type": "energy_cost/reglages", "abonnement_annuel": 400, "plafond_kwh": 12},
    )
    assert rep["success"], rep
    assert entree.options["abonnement_annuel"] == 400.0
    assert entree.options["plafond_kwh"] == 12.0
    rep = await _appel(
        hass_ws_client,
        hass,
        {"type": "energy_cost/masquer", "statistic_id": QNAP, "masquee": True},
    )
    assert rep["result"]["id"] == QNAP
    assert entree.options["masquees"] == [QNAP]


async def test_compteur_supprimer(hass, entree, hass_ws_client) -> None:
    n = len(entree.options["compteurs"])
    rep = await _appel(
        hass_ws_client, hass, {"type": "energy_cost/compteur/supprimer", "ident": "absent"}
    )
    assert "erreur" in rep["result"]
    cid = entree.options["compteurs"][0][CONF_ID]
    rep = await _appel(hass_ws_client, hass, {"type": "energy_cost/compteur/supprimer", "ident": cid})
    assert rep["result"]["id"] == cid
    assert len(entree.options["compteurs"]) == n - 1


async def test_deux_ecritures_simultanees(hass, entree, hass_ws_client) -> None:
    c1 = await hass_ws_client(hass)
    c2 = await hass_ws_client(hass)
    await c1.send_json_auto_id(_ajout("QNAP", QNAP))
    await c2.send_json_auto_id(_ajout("Lave-vaisselle", LAVE_VAISSELLE))
    r1, r2 = await asyncio.gather(c1.receive_json(), c2.receive_json())
    assert r1["success"] and r2["success"]
    assert "erreur" not in r1["result"] and "erreur" not in r2["result"]
    assert {a[CONF_NOM] for a in entree.options["appareils"]} == {
        "Ryzen",
        "QNAP",
        "Lave-vaisselle",
    }


async def test_jour_apres_ecriture(hass, entree, hass_ws_client, sources) -> None:
    jour = {"type": "energy_cost/day", "date": "2026-11-26"}
    rep = await _appel(hass_ws_client, hass, jour)
    assert [a["nom"] for a in rep["result"]["appareils"]] == ["Ryzen"]
    # Le recorder simulé ne connaît que Ryzen : on lui donne aussi la série de QNAP.
    base = sources.side_effect

    def avec_qnap(*args, **kwargs) -> Mesure:
        m = base(*args, **kwargs)
        series = dict(m.series)
        series[QNAP] = dict(series[RYZEN])
        return Mesure(series=series, derniere=m.derniere)

    sources.side_effect = avec_qnap
    rep = await _appel(hass_ws_client, hass, _ajout("QNAP", QNAP))
    assert rep["success"], rep
    rep = await _appel(hass_ws_client, hass, jour)
    assert {a["nom"] for a in rep["result"]["appareils"]} == {"Ryzen", "QNAP"}


async def test_runtime_data_remplace(hass, entree, hass_ws_client) -> None:
    avant = entree.runtime_data
    rep = await _appel(hass_ws_client, hass, _ajout("QNAP", QNAP))
    assert rep["success"], rep
    assert entree.runtime_data is not avant
    assert "energy-cost" in hass.data["frontend_panels"]
