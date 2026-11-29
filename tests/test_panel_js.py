"""Panneau : rendu des écrans avec Node (DOM minimal, hass simulé).

Le JSON affiché est produit ici par `calculer_jour` sur les données réelles du
26/11, puis passé au banc d'essai `tests/panel_harness.js`.
Sauté si Node n'est pas installé.
"""
from __future__ import annotations

import json
import re
import shutil
import subprocess
from datetime import datetime, timezone
from pathlib import Path

import pytest

from custom_components.energy_cost.calcul import Appareil, Compteur, Mesure, calculer_jour

from .donnees import APPAREILS, JOUR, PARIS, compteurs, mesure_26_11

HARNESS = Path(__file__).parent / "panel_harness.js"
FIXTURES = Path(__file__).parent / "fixtures"
# Linux (CI) : node ; WSL : le node.exe de Windows, par l'interopérabilité
NODE = shutil.which("node") or shutil.which("node.exe")

pytestmark = pytest.mark.skipif(NODE is None, reason="Node absent")

PISCINE = Appareil("piscine", "Piscine", "sensor.shelly_em_3_channel_1_energy")
VEILLE = {"date": "2026-11-25", "couleur": "blanc", "kwh": 35.0, "eur": 5.67}


def _chemin_pour_node(chemin: Path) -> str:
    """Chemin lisible par Node : converti pour node.exe lancé depuis WSL."""
    if NODE.endswith(".exe") and shutil.which("wslpath"):
        return subprocess.run(
            ["wslpath", "-w", str(chemin)], check=True, capture_output=True, text=True
        ).stdout.strip()
    return str(chemin)


def _jour(cpt, appareils) -> dict:
    mesure = mesure_26_11()
    mesure = Mesure(
        series=mesure.series,
        derniere={PISCINE.stat_energie: datetime(2026, 6, 12, 8, tzinfo=timezone.utc)},
    )
    r = calculer_jour(JOUR, PARIS, cpt, appareils, mesure, {}, 15.0, None, None)
    r["veille"] = VEILLE
    return r


def _texte(html: str) -> str:
    """Texte visible : balises retirées, espaces insécables normalisés."""
    texte = re.sub(r"<[^>]+>", " ", html)
    texte = texte.replace(" ", " ").replace(" ", " ")
    return re.sub(r"\s+", " ", texte)


@pytest.fixture(scope="module")
def rendu(tmp_path_factory) -> dict:
    sans_cout = [Compteur(c.stat_energie, None, c.periode) for c in compteurs()]
    donnees = {
        "jour": _jour(compteurs(), [*APPAREILS, PISCINE]),
        "inconnu": _jour(sans_cout, APPAREILS),
        "mois": json.loads((FIXTURES / "mois_2026_11.json").read_text(encoding="utf-8"))
        if (FIXTURES / "mois_2026_11.json").is_file()
        else None,
    }
    fichier = tmp_path_factory.mktemp("panneau") / "donnees.json"
    fichier.write_text(json.dumps(donnees), encoding="utf-8")
    sortie = subprocess.run(
        [NODE, _chemin_pour_node(HARNESS), _chemin_pour_node(fichier)],
        check=True,
        capture_output=True,
        timeout=60,
    )
    return json.loads(sortie.stdout.decode("utf-8"))


def test_double_definition(rendu):
    assert rendu["reload"]["error"] is None
    assert rendu["reload"]["sameClass"] is True


def test_premier_appel_jour(rendu):
    appel = rendu["jour"]["calls"][0]
    assert appel["type"] == "energy_cost/day"
    assert re.fullmatch(r"\d{4}-\d{2}-\d{2}", appel["date"])


def test_entete_jour(rendu):
    t = _texte(rendu["jour"]["html"])
    assert "Jeudi 26 novembre, jour rouge : 15,36 € pour 33,4 kWh." in t
    assert "Les 16 heures pleines rouges ont coûté 13,62 €, 89 % de la journée." in t
    assert "La veille, jour blanc, 35,0 kWh avaient coûté 5,67 €." in t


def test_tableau(rendu):
    t = _texte(rendu["jour"]["html"])
    assert re.search(r"Ryzen 7,24 3,87 25 %", t)
    assert re.search(r"Non mesuré 20,23 8,74 57 %", t)
    assert re.search(r"Maison 33,43 15,36", t)
    assert "Abonnement à saisir" in t


def test_sans_mesure(rendu):
    t = _texte(rendu["jour"]["html"])
    assert "Piscine aucune mesure depuis juin" in t


def test_prix_inconnu(rendu):
    t = _texte(rendu["inconnu"]["html"])
    assert re.search(r"Ryzen 7,24 — ", t)
    assert "coût inconnu" in t


def test_bandes_periodes(rendu):
    t = _texte(rendu["jour"]["html"])
    assert "Blanc HC" in t and "Rouge HP" in t and "Rouge HC" in t
    assert "0,647 €/kWh" in t


def test_bascule_kwh(rendu):
    assert "Coût heure par heure" in _texte(rendu["jour"]["html"])
    kwh = _texte(rendu["kwh"]["html"])
    assert "Consommation heure par heure" in kwh
    assert "Coût heure par heure" not in kwh


def test_detail_heure(rendu):
    t = _texte(rendu["heure19"]["html"])
    assert "19 h – 20 h : 0,96 € pour 1,48 kWh" in t
    assert "Rouge HP, 0,647 €/kWh" in t
    assert "Ryzen 0,21 €" in t


def test_navigation_jour_precedent(rendu):
    appels = rendu["precedent"]["calls"]
    assert appels[-1] == {"type": "energy_cost/day", "date": "2026-11-25"}


def test_erreur_lisible(rendu):
    assert "Données indisponibles" in _texte(rendu["erreur"]["html"])
