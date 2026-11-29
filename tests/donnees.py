"""Données réelles du 26/11/2026 (statistiques horaires relevées dans HA).

Jour rouge : nuit blanche (Blanc HC jusqu'à 6 h), Rouge HP de 6 h à 22 h,
Rouge HC ensuite. Prix enregistrés : Blanc HC 0,1391, Rouge HP 0,6468,
Rouge HC 0,146 €/kWh.
"""
from __future__ import annotations

from datetime import date, datetime, timedelta
from zoneinfo import ZoneInfo

from custom_components.energy_cost.calcul import Appareil, Compteur, Serie

JOUR = date(2026, 11, 26)
PARIS = ZoneInfo("Europe/Paris")

BASE = "sensor.tele_index_option_base"
BLEU_HC = "sensor.tele_heures_creuses_jours_bleus"
BLEU_HP = "sensor.tele_heures_pleines_jours_bleus"
BLANC_HC = "sensor.tele_heures_creuses_jours_blancs"
BLANC_HP = "sensor.tele_heures_pleines_jours_blancs"
ROUGE_HC = "sensor.tele_heures_creuses_jours_rouges"
ROUGE_HP = "sensor.tele_heures_pleines_jours_rouges"

PERIODE_DE = {
    BASE: "base",
    BLEU_HC: "bleu_hc",
    BLEU_HP: "bleu_hp",
    BLANC_HC: "blanc_hc",
    BLANC_HP: "blanc_hp",
    ROUGE_HC: "rouge_hc",
    ROUGE_HP: "rouge_hp",
}

PRIX = {
    BLEU_HC: 0.1232,
    BLEU_HP: 0.1494,
    BLANC_HC: 0.1391,
    BLANC_HP: 0.173,
    ROUGE_HC: 0.146,
    ROUGE_HP: 0.6468,
}

KWH = {
    BLANC_HC: [1.3119, 1.474, 1.77, 1.828, 1.886, 1.865, 0.043] + [0.0] * 17,
    ROUGE_HP: [0.0] * 6
    + [1.243, 1.367, 1.295, 1.253, 1.293, 1.254, 1.22, 1.293, 1.385, 1.364,
       1.314, 1.322, 1.273, 1.483, 1.332, 1.334, 0.035, 0.0],
    ROUGE_HC: [0.0] * 22 + [1.151, 1.038],
}

RYZEN = "sensor.ryzen_energy"
QNAP = "sensor.qnap_energy"
LAVE_VAISSELLE = "sensor.lave_vaisselle_energy"
IRVE = "sensor.irve_energy"
AUTRES = "sensor.freebox_nuc_congelateur_energy"

APPAREILS_KWH = {
    RYZEN: [0.165, 0.164, 0.164, 0.165, 0.164, 0.171, 0.165, 0.329, 0.365, 0.372,
            0.436, 0.410, 0.379, 0.366, 0.377, 0.371, 0.363, 0.348, 0.353, 0.323,
            0.336, 0.338, 0.330, 0.285],
    QNAP: [0.147, 0.147, 0.147, 0.172, 0.175, 0.173, 0.174, 0.175, 0.175, 0.175,
           0.169, 0.145, 0.147, 0.148, 0.147, 0.147, 0.147, 0.147, 0.147, 0.147,
           0.147, 0.147, 0.147, 0.148],
    LAVE_VAISSELLE: [0.305] + [0.0] * 23,
    IRVE: [0.022, 0.008, 0.008, 0.008, 0.008, 0.008, 0.008, 0.012, 0.009, 0.008,
           0.008, 0.012, 0.018, 0.015, 0.028, 0.014, 0.021, 0.024, 0.012, 0.028,
           0.017, 0.019, 0.027, 0.008],
    AUTRES: [0.065] * 24,
}

APPAREILS = [
    Appareil("ryzen", "Ryzen", RYZEN),
    Appareil("qnap", "QNAP", QNAP),
    Appareil("lave_vaisselle", "Lave-vaisselle", LAVE_VAISSELLE),
    Appareil("irve", "IRVE", IRVE),
    Appareil("autres", "Freebox, NUC, congélateur", AUTRES),
]


def debut_heure(jour: date, heure: int) -> float:
    """Timestamp UTC du début de l'heure locale `heure` (jour sans changement d'heure)."""
    minuit = datetime(jour.year, jour.month, jour.day, tzinfo=PARIS)
    return (minuit + timedelta(hours=heure)).timestamp()


def serie(valeurs: list[float], jour: date = JOUR) -> Serie:
    """Série horaire d'un jour à partir de 24 valeurs."""
    return {debut_heure(jour, h): v for h, v in enumerate(valeurs)}


def compteurs() -> list[Compteur]:
    """Les sept compteurs de la maison, avec leur statistique de coût."""
    return [Compteur(stat, f"{stat}_cost", periode) for stat, periode in PERIODE_DE.items()]


def series_26_11(
    kwh: dict[str, list[float]] | None = None, jour: date = JOUR
) -> tuple[list[Compteur], dict[str, Serie], dict[str, Serie]]:
    """Compteurs, énergie et coût (kWh × prix de la période), indexés par index."""
    kwh = KWH if kwh is None else kwh
    energie = {stat: serie(v, jour) for stat, v in kwh.items()}
    couts = {stat: serie([k * PRIX[stat] for k in v], jour) for stat, v in kwh.items()}
    return compteurs(), energie, couts


def mesure_26_11(kwh: dict[str, list[float]] | None = None, jour: date = JOUR):
    """Mesure complète du jour : index, coûts (sous leur propre identifiant), appareils."""
    from custom_components.energy_cost.calcul import Mesure

    _, energie, couts = series_26_11(kwh, jour)
    series: dict[str, Serie] = dict(energie)
    for stat, cout in couts.items():
        series[f"{stat}_cost"] = cout
    for stat, valeurs in APPAREILS_KWH.items():
        series[stat] = serie(valeurs, jour)
    return Mesure(series=series, derniere={})
