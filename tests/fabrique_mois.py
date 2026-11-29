"""Fabrique de tests/fixtures/mois_2026_11.json (format de `energy_cost/month`).

Trois jours : 1er novembre bleu, 2 novembre rouge (données du 26/11),
3 novembre en cours jusqu'à 12 h, bleu. À relancer si le format change :
    python -m tests.fabrique_mois
"""
from __future__ import annotations

import json
from datetime import date, datetime
from pathlib import Path

from custom_components.energy_cost.calcul import calculer_jour, calculer_mois

from .donnees import (
    APPAREILS,
    BLANC_HC,
    BLEU_HC,
    BLEU_HP,
    KWH,
    PARIS,
    ROUGE_HC,
    ROUGE_HP,
    compteurs,
    mesure_26_11,
)

SORTIE = Path(__file__).parent / "fixtures" / "mois_2026_11.json"

# Même consommation qu'au 26/11, mais en jour bleu.
BLEU = {BLEU_HC: [a + c for a, c in zip(KWH[BLANC_HC], KWH[ROUGE_HC])], BLEU_HP: KWH[ROUGE_HP]}


def fabriquer() -> dict:
    jours = []
    for jour, kwh, limite in (
        (date(2026, 11, 1), BLEU, None),
        (date(2026, 11, 2), KWH, None),
        (date(2026, 11, 3), BLEU, datetime(2026, 11, 3, 12, tzinfo=PARIS)),
    ):
        jours.append(
            calculer_jour(
                jour,
                PARIS,
                compteurs(),
                APPAREILS,
                mesure_26_11(kwh, jour),
                {},
                15.0,
                250.0,
                limite,
            )
        )
    mois = calculer_mois(2026, 11, jours, date(2026, 11, 3), 250.0)
    mois["annee_precedente"] = {"kwh": 1123.442, "eur": 165.78}
    return mois


if __name__ == "__main__":
    SORTIE.parent.mkdir(exist_ok=True)
    SORTIE.write_text(json.dumps(fabriquer(), indent=1, ensure_ascii=False), encoding="utf-8")
