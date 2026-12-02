"""Commandes WebSocket jour et mois, cache et rechargement."""
from __future__ import annotations

from datetime import date, datetime, timedelta, timezone
from unittest.mock import AsyncMock, patch

import pytest
from homeassistant.config_entries import ConfigSubentry, ConfigSubentryData
from homeassistant.core import HomeAssistant
from pytest_homeassistant_custom_component.common import MockConfigEntry

from custom_components.energy_cost.calcul import Mesure
from custom_components.energy_cost.const import (
    CONF_ABONNEMENT,
    CONF_NOM,
    CONF_PERIODE,
    CONF_STAT_COUT,
    CONF_STAT_ENERGIE,
    DOMAIN,
    PERIODES,
)

from custom_components.energy_cost import EnergyCostData
from custom_components.energy_cost.websocket import (
    CACHE_MAX,
    _jours,
    async_jour,
    lire_cache,
    ranger,
)

from .donnees import APPAREILS_KWH, KWH, PARIS, PERIODE_DE, ROUGE_HP, RYZEN, mesure_26_11

W = "custom_components.energy_cost.websocket"


def _sous_entrees() -> list[ConfigSubentryData]:
    compteurs = [
        ConfigSubentryData(
            data={CONF_STAT_ENERGIE: stat, CONF_STAT_COUT: f"{stat}_cost", CONF_PERIODE: periode},
            subentry_type="compteur",
            title=periode,
            unique_id=None,
        )
        for stat, periode in PERIODE_DE.items()
    ]
    appareils = [
        ConfigSubentryData(
            data={CONF_NOM: "Ryzen", CONF_STAT_ENERGIE: RYZEN},
            subentry_type="appareil",
            title="Ryzen",
            unique_id=None,
        )
    ]
    return compteurs + appareils


@pytest.fixture(autouse=True)
def auto_enable_custom_integrations(recorder_mock, enable_custom_integrations):
    """Le recorder doit être prêt avant `hass` : on l'installe en premier."""
    yield


@pytest.fixture
def sources():
    """Statistiques remplacées par les données du 26/11, en 2026 et un an plus tôt."""

    def deux_ans(*args, **kwargs) -> Mesure:
        series = dict(mesure_26_11().series)
        for stat, serie in mesure_26_11(jour=date(2025, 11, 26)).series.items():
            series[stat] = {**series.get(stat, {}), **serie}
        return Mesure(series=series, derniere={})

    lire = AsyncMock(side_effect=deux_ans)
    with (
        patch(f"{W}.lire_mesure", lire),
        patch(f"{W}.lire_prix_journaliers", AsyncMock(return_value=[])),
        patch(
            f"{W}.derniere_heure_compilee",
            AsyncMock(return_value=datetime(2026, 11, 28, 11, tzinfo=PARIS)),
        ),
    ):
        yield lire


@pytest.fixture
async def entree(hass: HomeAssistant, freezer, sources) -> MockConfigEntry:
    await hass.config.async_set_time_zone("Europe/Paris")
    freezer.move_to(datetime(2026, 11, 28, 12, 30, tzinfo=PARIS))
    entry = MockConfigEntry(
        domain=DOMAIN,
        data={},
        options={CONF_ABONNEMENT: 365.0},
        unique_id=DOMAIN,
        subentries_data=_sous_entrees(),
    )
    entry.add_to_hass(hass)
    assert await hass.config_entries.async_setup(entry.entry_id)
    await hass.async_block_till_done()
    return entry


async def _appel(hass_ws_client, hass, message: dict) -> dict:
    client = await hass_ws_client(hass)
    await client.send_json_auto_id(message)
    return await client.receive_json()


async def test_day_26_11(hass, entree, hass_ws_client) -> None:
    rep = await _appel(hass_ws_client, hass, {"type": "energy_cost/day", "date": "2026-11-26"})
    assert rep["success"], rep
    r = rep["result"]
    assert r["maison"]["eur"] == pytest.approx(15.36, abs=5e-3)
    assert r["veille"]["date"] == "2026-11-25"
    assert set(r["veille"]) == {"date", "couleur", "kwh", "eur"}
    assert r["appareils"][0]["nom"] == "Ryzen"
    assert r["abonnement_jour"] == pytest.approx(1.0)


async def test_day_avec_groupe(hass, freezer, sources) -> None:
    await hass.config.async_set_time_zone("Europe/Paris")
    freezer.move_to(datetime(2026, 11, 28, 12, 30, tzinfo=PARIS))
    groupe = [
        ConfigSubentryData(
            data={CONF_NOM: "Odyssey", CONF_STAT_ENERGIE: "sensor.shelly_plug_8_energy"},
            subentry_id="odyssey",
            subentry_type="appareil",
            title="Odyssey",
            unique_id=None,
        ),
        ConfigSubentryData(
            data={CONF_NOM: "Informatique", CONF_STAT_ENERGIE: RYZEN, "membres": ["odyssey"]},
            subentry_id="info",
            subentry_type="groupe",
            title="Informatique",
            unique_id=None,
        ),
    ]
    compteurs = [s for s in _sous_entrees() if s["subentry_type"] == "compteur"]
    entry = MockConfigEntry(
        domain=DOMAIN, data={}, unique_id=DOMAIN, subentries_data=compteurs + groupe
    )
    entry.add_to_hass(hass)
    assert await hass.config_entries.async_setup(entry.entry_id)
    await hass.async_block_till_done()

    r = await async_jour(hass, entry.runtime_data, date(2026, 11, 26))
    info = next(a for a in r["appareils"] if a["id"] == "info")
    assert info["type"] == "groupe"
    assert info["kwh"] == pytest.approx(sum(APPAREILS_KWH[RYZEN]))
    assert sources.call_args.args[5] == entry.runtime_data.groupes


async def test_month(hass, entree, hass_ws_client) -> None:
    rep = await _appel(
        hass_ws_client, hass, {"type": "energy_cost/month", "year": 2026, "month": 11}
    )
    assert rep["success"], rep
    r = rep["result"]
    # Seul le 26 a des données dans le faux recorder : les autres jours sont absents.
    assert [j["date"] for j in r["jours"]] == ["2026-11-26"]
    assert r["total"]["eur"] == pytest.approx(15.36, abs=5e-3)
    assert r["annee_precedente"]["kwh"] == pytest.approx(33.427, abs=1e-3)
    assert r["annee_precedente"]["eur"] == pytest.approx(15.36, abs=5e-3)


async def test_month_sans_annee_precedente(hass, entree, hass_ws_client) -> None:
    rep = await _appel(
        hass_ws_client, hass, {"type": "energy_cost/month", "year": 2026, "month": 10}
    )
    assert rep["success"], rep
    assert rep["result"]["annee_precedente"] is None
    assert rep["result"]["projection"] is None
    assert rep["result"]["jours"] == []
    assert rep["result"]["total"]["eur"] is None


async def test_cache_jour_passe(hass, entree, hass_ws_client, sources) -> None:
    for _ in range(2):
        rep = await _appel(
            hass_ws_client, hass, {"type": "energy_cost/day", "date": "2026-11-26"}
        )
        assert rep["success"]
    assert sources.await_count == 1


async def test_aujourdhui_jamais_en_cache(hass, entree, hass_ws_client, sources) -> None:
    for _ in range(2):
        rep = await _appel(
            hass_ws_client, hass, {"type": "energy_cost/day", "date": "2026-11-28"}
        )
        assert rep["success"]
        assert rep["result"]["jusqu_a"] == 11
    assert sources.await_count == 2


async def test_cache_vide_apres_changement(hass, entree, hass_ws_client, sources) -> None:
    await _appel(hass_ws_client, hass, {"type": "energy_cost/day", "date": "2026-11-26"})
    hass.config_entries.async_add_subentry(
        entree,
        ConfigSubentry(
            data={CONF_NOM: "QNAP", CONF_STAT_ENERGIE: next(iter(APPAREILS_KWH.keys() - {RYZEN}))},
            subentry_type="appareil",
            title="QNAP",
            unique_id=None,
        ),
    )
    await hass.async_block_till_done()
    rep = await _appel(hass_ws_client, hass, {"type": "energy_cost/day", "date": "2026-11-26"})
    assert rep["success"]
    assert sources.await_count == 2
    assert {a["nom"] for a in rep["result"]["appareils"]} == {"Ryzen", "QNAP"}


async def test_date_sans_donnees(hass, entree, hass_ws_client) -> None:
    rep = await _appel(hass_ws_client, hass, {"type": "energy_cost/day", "date": "2021-01-01"})
    assert rep["success"], rep
    r = rep["result"]
    assert r["maison"]["kwh"] == 0
    assert len(r["heures"]) == 24
    assert all(h["maison_kwh"] == 0 and h["prix"] is None for h in r["heures"])
    rep = await _appel(hass_ws_client, hass, {"type": "energy_cost/day", "date": "2030-01-01"})
    assert rep["success"], rep
    assert rep["result"]["heures"] == []
    rep = await _appel(
        hass_ws_client, hass, {"type": "energy_cost/month", "year": 2030, "month": 1}
    )
    assert rep["success"], rep
    assert rep["result"]["jours"] == []


async def test_date_invalide(hass, entree, hass_ws_client) -> None:
    rep = await _appel(hass_ws_client, hass, {"type": "energy_cost/day", "date": "2026-13-40"})
    assert not rep["success"]
    assert rep["error"]["code"] == "invalid_format"
    rep = await _appel(
        hass_ws_client, hass, {"type": "energy_cost/month", "year": 2026, "month": 13}
    )
    assert not rep["success"]
    assert rep["error"]["code"] == "invalid_format"


async def test_non_charge(hass, entree, hass_ws_client) -> None:
    client = await hass_ws_client(hass)
    await hass.config_entries.async_unload(entree.entry_id)
    await client.send_json_auto_id({"type": "energy_cost/day", "date": "2026-11-26"})
    rep = await client.receive_json()
    assert not rep["success"]
    assert rep["error"]["code"] == "not_loaded"


async def test_config(hass, entree, hass_ws_client) -> None:
    muet = datetime(2026, 6, 12, 8, tzinfo=PARIS)
    with (
        patch(f"{W}.lire_dernieres", AsyncMock(return_value={RYZEN: muet})) as dernieres,
        patch(
            f"{W}.lire_prix_compteurs",
            AsyncMock(return_value={ROUGE_HP: (0.6468, date(2026, 11, 27))}),
        ),
    ):
        rep = await _appel(hass_ws_client, hass, {"type": "energy_cost/config"})
    assert rep["success"], rep
    r = rep["result"]
    assert r["reference"] == datetime(2026, 11, 28, 11, tzinfo=PARIS).isoformat()
    assert r["abonnement_annuel"] == 365.0
    periodes = [c["periode"] for c in r["compteurs"]]
    assert periodes == [p for p in PERIODES if p in set(PERIODE_DE.values())]
    rouge = next(c for c in r["compteurs"] if c["periode"] == "rouge_hp")
    assert (rouge["prix"], rouge["prix_date"]) == (0.6468, "2026-11-27")
    assert r["appareils"][0]["nom"] == "Ryzen"
    assert r["appareils"][0]["derniere"] == muet.isoformat()
    assert r["groupes"] == []
    assert set(dernieres.call_args.args[1]) == {*PERIODE_DE, RYZEN}
    assert r["maintenant"] == datetime(2026, 11, 28, 12, 30, tzinfo=PARIS).isoformat()


async def test_config_non_charge(hass, entree, hass_ws_client) -> None:
    client = await hass_ws_client(hass)
    await hass.config_entries.async_unload(entree.entry_id)
    await client.send_json_auto_id({"type": "energy_cost/config"})
    rep = await client.receive_json()
    assert not rep["success"]
    assert rep["error"]["code"] == "not_loaded"


async def test_references_lues_une_fois(hass, entree, hass_ws_client, sources) -> None:
    """Deux jours rouges sans heure pleine relevée : un seul appel aux références."""
    sans_hp = {stat: list(v) for stat, v in KWH.items()}
    sans_hp[ROUGE_HP] = [0.0] * 24

    def deux_jours(*args, **kwargs) -> Mesure:
        series = dict(mesure_26_11(sans_hp).series)
        for stat, serie in mesure_26_11(sans_hp, date(2026, 11, 25)).series.items():
            series[stat] = {**series.get(stat, {}), **serie}
        return Mesure(series=series, derniere={})

    sources.side_effect = deux_jours
    with patch(f"{W}.lire_prix_journaliers", AsyncMock(return_value=[])) as refs:
        rep = await _appel(hass_ws_client, hass, {"type": "energy_cost/day", "date": "2026-11-26"})
    assert rep["success"]
    assert refs.await_count == 1


async def test_pas_de_references_pour_un_compteur_sans_cout(hass, freezer, sources) -> None:
    await hass.config.async_set_time_zone("Europe/Paris")
    freezer.move_to(datetime(2026, 11, 28, 12, 30, tzinfo=PARIS))
    entry = MockConfigEntry(
        domain=DOMAIN,
        data={},
        unique_id=DOMAIN,
        subentries_data=[
            ConfigSubentryData(
                data={CONF_STAT_ENERGIE: stat, CONF_PERIODE: periode},
                subentry_type="compteur",
                title=periode,
                unique_id=None,
            )
            for stat, periode in PERIODE_DE.items()
        ],
    )
    entry.add_to_hass(hass)
    assert await hass.config_entries.async_setup(entry.entry_id)
    with patch(f"{W}.lire_prix_journaliers", AsyncMock(return_value=[])) as refs:
        r = await async_jour(hass, entry.runtime_data, date(2026, 11, 26))
    assert r["maison"]["eur"] is None
    assert refs.await_count == 0


def test_cache_borne() -> None:
    data = EnergyCostData(compteurs=[], appareils=[], plafond=15.0, abonnement_annuel=None)
    debut = date(2026, 1, 1)
    for i in range(CACHE_MAX + 5):
        ranger(data, debut + timedelta(days=i), {"i": i})
    assert len(data.cache) == CACHE_MAX
    assert debut not in data.cache
    # Un jour relu redevient récent et survit aux ajouts suivants.
    garde = debut + timedelta(days=5)
    assert lire_cache(data, garde) == {"i": 5}
    ranger(data, debut + timedelta(days=500), {"i": 500})
    assert garde in data.cache
    assert debut + timedelta(days=6) not in data.cache


def test_tranche_garde_la_derniere_mesure() -> None:
    """Appareil muet après le 3 : le 10, lu dans un mois, sa dernière mesure reste le 3."""
    from custom_components.energy_cost.websocket import _tranche

    t3 = datetime(2026, 11, 3, 8, tzinfo=PARIS).timestamp()
    mesure = Mesure(series={"sensor.muet": {t3: 0.5}, "sensor.vivant": {t3: 1.0}}, derniere={})
    debut = datetime(2026, 11, 9, 6, tzinfo=PARIS)
    fin = datetime(2026, 11, 11, 6, tzinfo=PARIS)
    tranche = _tranche(mesure, debut, fin, 15.0)
    assert tranche.series["sensor.muet"] == {}
    assert tranche.derniere["sensor.muet"] == datetime.fromtimestamp(t3 + 3600, timezone.utc)


def test_tranche_garde_la_derniere_mesure_connue() -> None:
    """Sans ligne avant la tranche, la dernière mesure lue dans le recorder reste."""
    from custom_components.energy_cost.websocket import _tranche

    connue = datetime(2026, 6, 12, 8, tzinfo=timezone.utc)
    mesure = Mesure(series={}, derniere={"sensor.piscine": connue})
    debut = datetime(2026, 11, 9, 6, tzinfo=PARIS)
    tranche = _tranche(mesure, debut, debut + timedelta(days=2), 15.0)
    assert tranche.derniere == {"sensor.piscine": connue}


async def test_references_relatives_a_chaque_jour(hass, entree, sources) -> None:
    """Deux jours sans heure pleine rouge : l'historique est lu une fois, mais chaque
    jour cherche son prix avant sa propre fenêtre (remarque Copilot PR #1)."""
    from custom_components.energy_cost.sources import PrixDuJour, fenetre_jour

    sans_hp = {stat: list(v) for stat, v in KWH.items()}
    sans_hp[ROUGE_HP] = [0.0] * 24

    def deux_jours(*args, **kwargs) -> Mesure:
        series = dict(mesure_26_11(sans_hp).series)
        for stat, serie in mesure_26_11(sans_hp, date(2026, 11, 25)).series.items():
            series[stat] = {**series.get(stat, {}), **serie}
        return Mesure(series=series, derniere={})

    sources.side_effect = deux_jours
    # Prix rouge HP relevé le 25 : trouvé pour le 26, pas pour le 25 lui-même.
    j25 = datetime(2026, 11, 25, tzinfo=PARIS)
    historique = [PrixDuJour(ROUGE_HP, "rouge_hp", j25.timestamp(), date(2026, 11, 25), 0.70)]
    with patch(f"{W}.lire_prix_journaliers", AsyncMock(return_value=historique)) as lus:
        jours = await _jours(hass, entree.runtime_data, [date(2026, 11, 25), date(2026, 11, 26)])
    assert lus.await_count == 1
    debut = lus.call_args.args[2]
    assert debut == datetime(2026, 9, 25, tzinfo=PARIS)
    repris = [h["prix_repris_du"] for h in jours[date(2026, 11, 26)]["heures"] if h.get("prix_source") == "repris"]
    assert repris and set(repris) == {"2026-11-25"}
    assert not any(h.get("prix_source") == "repris" for h in jours[date(2026, 11, 25)]["heures"])


def test_tranche_ignore_un_saut_ecarte() -> None:
    """Saut de 40 kWh le 8 (plafond 15), écarté du calcul : la dernière mesure
    reste le 3, comme pour un jour lu seul (remarque Copilot PR #7)."""
    from custom_components.energy_cost.websocket import _tranche

    t3 = datetime(2026, 11, 3, 8, tzinfo=PARIS).timestamp()
    t8 = datetime(2026, 11, 8, 8, tzinfo=PARIS).timestamp()
    mesure = Mesure(series={"sensor.muet": {t3: 0.5, t8: 40.0}}, derniere={})
    debut = datetime(2026, 11, 9, 6, tzinfo=PARIS)
    tranche = _tranche(mesure, debut, debut + timedelta(days=2), 15.0)
    assert tranche.derniere["sensor.muet"] == datetime.fromtimestamp(t3 + 3600, timezone.utc)
