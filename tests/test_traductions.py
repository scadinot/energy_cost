"""Textes de configuration : valides pour hassfest (pas de HTML), mêmes clés partout."""
from __future__ import annotations

import json
from pathlib import Path

import pytest
from homeassistant.helpers import config_validation as cv

DOSSIER = Path(__file__).parent.parent / "custom_components" / "energy_cost"
FICHIERS = ["strings.json", "translations/en.json", "translations/fr.json"]


def _feuilles(d: dict, chemin: str = ""):
    for cle, valeur in d.items():
        if isinstance(valeur, dict):
            yield from _feuilles(valeur, f"{chemin}{cle}.")
        else:
            yield f"{chemin}{cle}", valeur


@pytest.mark.parametrize("fichier", FICHIERS)
def test_sans_html(fichier):
    donnees = json.loads((DOSSIER / fichier).read_text(encoding="utf-8"))
    for chemin, texte in _feuilles(donnees):
        cv.string_with_no_html(texte), chemin


def test_memes_cles():
    cles = [
        {c for c, _ in _feuilles(json.loads((DOSSIER / f).read_text(encoding="utf-8")))}
        for f in FICHIERS
    ]
    assert cles[0] == cles[1] == cles[2]
