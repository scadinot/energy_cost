"""Panneau : rendu des écrans avec Node (DOM minimal, hass simulé).

Le JSON affiché est produit ici par `calculer_jour` sur les données réelles du
26/11, puis passé au banc d'essai `tests/panel_harness.js`.
Sauté si Node n'est pas installé.
"""
from __future__ import annotations

import json
from html import unescape
import re
import shutil
import subprocess
from datetime import date, datetime, timezone
from pathlib import Path

import pytest

from custom_components.energy_cost.calcul import Appareil, Compteur, Groupe, Mesure, calculer_jour
from custom_components.energy_cost.configuration import decrire_configuration
from custom_components.energy_cost.regles import MSG_COMPTEUR, MSG_INTROUVABLE

from .donnees import APPAREILS, JOUR, PARIS, compteurs, mesure_26_11
from .test_calcul_groupes import JOUR_2, _jour as _jour_groupes, _mesure, _mois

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


def _jour_partiel() -> dict:
    """Jour passé arrêté à 18 h (statistiques plus compilées) : pas « Aujourd'hui »."""
    r = calculer_jour(
        JOUR, PARIS, compteurs(), APPAREILS, mesure_26_11(), {}, 15.0, None,
        datetime(2026, 11, 26, 18, tzinfo=PARIS),
    )
    r["veille"] = VEILLE
    return r


def _quatorze() -> list[Appareil]:
    """Quatorze appareils mesurés (comme chez l'utilisateur)."""
    return [Appareil(f"a{i:02d}", f"Appareil {i:02d}", APPAREILS[i % 5].stat_energie) for i in range(14)]


REF = datetime(2026, 12, 1, 10, tzinfo=timezone.utc)


def _config(
    reference: datetime | None,
    maintenant: datetime | None = None,
    *,
    groupes_vides: tuple = (),
    a_suivre: tuple = (),
    masquees: tuple = (),
) -> dict:
    """Informatique muet depuis juin, un appareil jamais mesuré, Piscine sans compteur."""
    appareils = [
        Appareil("o", "Écran Samsung Odyssey", "s.o"),
        Appareil("r", "PC Ryzen", "s.r"),
        Appareil("c", "Congélateur", "s.c"),
        Appareil("x", "A&B <x>", "s.x"),
        Appareil("f", "Pompe filtration", "s.f"),
    ]
    groupes = [
        Groupe("g", "Informatique", "s.g", ("o", "r"), "Autres"),
        Groupe("p", "Piscine", None, ("f",), "Autres"),
    ]
    cpt = compteurs()
    dernieres = {c.stat_energie: REF for c in cpt}
    dernieres.update({"s.o": REF, "s.r": REF, "s.c": REF, "s.f": REF})
    dernieres["s.g"] = datetime(2026, 6, 12, 22, 30, tzinfo=timezone.utc)
    return decrire_configuration(
        cpt, appareils, groupes, 7.5, None, dernieres, reference,
        {next(c.stat_energie for c in cpt if c.periode == "bleu_hp"): (0.1494, date(2026, 11, 30))},
        maintenant or datetime(2026, 12, 1, 10, 30, tzinfo=timezone.utc),
        groupes_vides=groupes_vides,
        a_suivre=a_suivre,
        masquees=masquees,
    )


def _mesure_a_suivre(sid: str, nom: str) -> dict:
    return {"statistic_id": sid, "nom": nom}


# Groupe vide classé entre « A&B <x> » et « Congélateur » : il ne doit pas décaler la palette.
BUANDERIE = Groupe("b", "Buanderie", None, ())
A_SUIVRE = (
    _mesure_a_suivre("sensor.prise_a_energy", '<b>&"'),
    _mesure_a_suivre("sensor.prise_b_energy", "Prise B"),
)
MASQUEES = (_mesure_a_suivre("sensor.vieux_energy", "Vieux compteur"),)
NOMBREUSES = tuple(_mesure_a_suivre(f"sensor.m{i}_energy", f"Mesure {i}") for i in range(1, 7))

# Écran Configuration : nom du résultat, données, droits, largeur, clics après l'ouverture.
SCENARIOS_CONFIG = [
    {"nom": "config", "donnees": "config", "admin": True},
    {"nom": "configMaison", "donnees": "config", "admin": True, "clics": [["maison", None]]},
    {"nom": "configSansRef", "donnees": "configSansRef", "admin": True, "clics": [["maison", None]]},
    {"nom": "configMaisonMuette", "donnees": "configMaisonMuette", "admin": True,
     "clics": [["maison", None]]},
    {"nom": "configRiche", "donnees": "configRiche", "admin": True},
    {"nom": "configRicheMaison", "donnees": "configRiche", "admin": True, "clics": [["maison", None]]},
    {"nom": "configRicheMasquees", "donnees": "configRiche", "admin": True,
     "clics": [["voir-masquees", None]]},
    {"nom": "configRicheLecture", "donnees": "configRiche"},
    {"nom": "configRicheLectureMaison", "donnees": "configRiche", "clics": [["maison", None]]},
    {"nom": "configRicheEtroit", "donnees": "configRiche", "admin": True, "narrow": True},
    {"nom": "configRicheDevenuEtroit", "donnees": "configRiche", "admin": True, "devientEtroit": True},
    {"nom": "configNombreuses", "donnees": "configNombreuses", "admin": True},
    {"nom": "configNombreusesTout", "donnees": "configNombreuses", "admin": True,
     "clics": [["tout-a-suivre", None]]},
    {"nom": "configMasqueesSeules", "donnees": "configMasqueesSeules", "admin": True},
]

# --- Écritures : glisser-déposer et fiches ---------------------------------------

NUC = Appareil("nuc", "NUC", "sensor.nuc_energy")
ODYSSEY_SEUL = Appareil("odyssey", "Odyssey", "sensor.odyssey_energy")
INFO = Groupe("info", "Informatique", None, ("odyssey",))
SHELLY_10 = _mesure_a_suivre("sensor.shelly_plug_10_energy", "Shelly_Plug_10 Énergie")
SHELLY_10_APPAREIL = Appareil("a1", "Shelly_Plug_10 Énergie", "sensor.shelly_plug_10_energy")


def _config_ecriture(
    appareils=(NUC, ODYSSEY_SEUL), groupes=(INFO,), *, a_suivre=(SHELLY_10,), abonnement=None
) -> dict:
    """Configuration de départ des écritures : NUC seul, Odyssey dans Informatique."""
    return decrire_configuration(
        compteurs(), list(appareils), list(groupes), 15.0, abonnement, {}, REF, {},
        datetime(2026, 12, 1, 10, 30, tzinfo=timezone.utc),
        a_suivre=a_suivre, masquees=MASQUEES,
    )


ECR = _config_ecriture()
# Réponse au déplacement de NUC dans Informatique, renommé entre-temps ailleurs :
# l'écran final doit être celui de la réponse, pas le déplacement local.
ECR_DEPLACE = _config_ecriture(
    (Appareil("nuc", "NUC serveur", "sensor.nuc_energy"), ODYSSEY_SEUL),
    (Groupe("info", "Informatique", None, ("odyssey", "nuc")),),
)
ECR_SUIVI = _config_ecriture((NUC, ODYSSEY_SEUL, SHELLY_10_APPAREIL), a_suivre=())
ECR_NOUVEAU = _config_ecriture(
    (NUC, ODYSSEY_SEUL, SHELLY_10_APPAREIL),
    (INFO, Groupe("n1", "Nouveau groupe", None, ("a1",))),
    a_suivre=(),
)
ECR_ECHAPPE = _config_ecriture(
    (Appareil("x", "A&B <x>", "s.x"),),
    (Groupe("z", 'Z<i>&"', None, ()),),
    a_suivre=(_mesure_a_suivre("sensor.prise_a_energy", '<b>&"'),),
)
DEPOSER_NUC_INFO = [["deposer", "appareil:nuc", "info"]]
ENREGISTRER = ["clic", "fiche-enregistrer", None]
SUIVRE_SHELLY = ["clic", "suivre", "sensor.shelly_plug_10_energy"]
SUIVRE_RETENU = {"energy_cost/appareil/enregistrer": {"retenue": {"config": ECR_SUIVI, "id": "a1"}}}
MSG_OCCUPE = "Enregistrement en cours…"

SCENARIOS_ECRITURE = [
    {"nom": "ecrDeplacer", "donnees": "ecr", "admin": True, "etapes": DEPOSER_NUC_INFO,
     "ecritures": {"energy_cost/deplacer": {"config": ECR_DEPLACE, "id": "nuc"}}},
    {"nom": "ecrReponse", "donnees": "ecrDeplace", "admin": True},
    {"nom": "ecrGlisser", "donnees": "ecr", "admin": True, "etapes": [["glisser", "appareil:nuc"]]},
    {"nom": "ecrMemeColonne", "donnees": "ecr", "admin": True, "etapes": [
        ["deposer", "appareil:nuc", "seuls"], ["deposer", "appareil:odyssey", "info"],
        ["deposer", "mesure:sensor.inconnue", "info"], ["deposer", "texte quelconque", "info"],
        ["deposer", "appareil:nuc", "groupe-inconnu"]]},
    {"nom": "ecrHorsAdmin", "donnees": "ecr", "etapes": DEPOSER_NUC_INFO},
    {"nom": "ecrEtroit", "donnees": "ecr", "admin": True, "narrow": True, "etapes": DEPOSER_NUC_INFO},
    {"nom": "ecrMesureNouveau", "donnees": "ecr", "admin": True,
     "etapes": [["deposer", "mesure:sensor.shelly_plug_10_energy", "nouveau"]],
     "ecritures": {
         "energy_cost/appareil/enregistrer": {"config": ECR_SUIVI, "id": "a1"},
         "energy_cost/groupe/enregistrer": {"config": ECR_NOUVEAU, "id": "n1"},
     }},
    {"nom": "ecrAppareilNouveau", "donnees": "ecr", "admin": True,
     "etapes": [["deposer", "appareil:nuc", "nouveau"]],
     "ecritures": {"energy_cost/groupe/enregistrer": {"config": ECR_NOUVEAU, "id": "n1"}}},
    {"nom": "ecrRefus", "donnees": "ecr", "admin": True, "etapes": DEPOSER_NUC_INFO,
     "ecritures": {"energy_cost/deplacer": {"erreur": {"champ": None, "message": MSG_INTROUVABLE}}}},
    {"nom": "ecrException", "donnees": "ecr", "admin": True, "etapes": DEPOSER_NUC_INFO,
     "ecritures": {"energy_cost/deplacer": {"exception": "Connection lost"}}},
    {"nom": "ecrConnexionPerdue", "donnees": "ecr", "admin": True, "etapes": DEPOSER_NUC_INFO,
     "ecritures": {"energy_cost/deplacer": {"perdue": True}}},
    {"nom": "ecrSuivreMasquer", "donnees": "ecr", "admin": True, "etapes": [
        ["clic", "suivre", "sensor.shelly_plug_10_energy"],
        ["clic", "masquer", "sensor.shelly_plug_10_energy"],
        ["clic", "reafficher", "sensor.vieux_energy"]],
     "ecritures": {
         "energy_cost/appareil/enregistrer": {"config": ECR_SUIVI, "id": "a1"},
         "energy_cost/masquer": {"config": ECR, "id": "sensor.shelly_plug_10_energy"},
     }},
    {"nom": "ecrSuivreEtroit", "donnees": "ecr", "admin": True, "narrow": True,
     "etapes": [["clic", "suivre", "sensor.shelly_plug_10_energy"]],
     "ecritures": {"energy_cost/appareil/enregistrer": {"config": ECR_SUIVI, "id": "a1"}}},
    {"nom": "ecrFicheAppareil", "donnees": "ecr", "admin": True, "etapes": [
        ["clic", "fiche-appareil", "odyssey"], ["photo", "ouverte"],
        ["saisir", "nom", "Écran Odyssey"], ["saisir", "groupe", ""], ENREGISTRER],
     "ecritures": {"energy_cost/appareil/enregistrer": {"config": ECR, "id": "odyssey"}}},
    {"nom": "ecrFicheErreur", "donnees": "ecr", "admin": True,
     "etapes": [["clic", "fiche-appareil", "nuc"], ENREGISTRER],
     "ecritures": {"energy_cost/appareil/enregistrer": {
         "erreur": {"champ": "stat_energie", "message": MSG_COMPTEUR}}}},
    {"nom": "ecrFicheGroupeSupprimer", "donnees": "ecr", "admin": True, "etapes": [
        ["clic", "fiche-groupe", "info"], ["clic", "fiche-supprimer", None], ["photo", "confirmer"],
        ["clic", "fiche-confirmer", None]],
     "ecritures": {"energy_cost/groupe/supprimer": {"config": ECR, "id": "info"}}},
    {"nom": "ecrNouveauCompteur", "donnees": "ecr", "admin": True, "clics": [["maison", None]],
     "etapes": [["clic", "nouveau-compteur", None], ["photo", "ouverte"],
                ["saisir", "periode", "rouge_hp"],
                ["saisir", "stat_energie", "sensor.shelly_plug_10_energy"], ENREGISTRER],
     "ecritures": {"energy_cost/compteur/enregistrer": {"config": ECR, "id": "k1"}}},
    {"nom": "ecrReglages", "donnees": "ecr", "admin": True, "clics": [["maison", None]],
     "etapes": [["clic", "fiche-reglages", None], ["saisir", "abonnement_annuel", "245"],
                ["saisir", "plafond_kwh", "15"], ENREGISTRER],
     "ecritures": {"energy_cost/reglages": {"config": ECR, "id": ""}}},
    {"nom": "ecrReglagesVide", "donnees": "ecrAbonne", "admin": True, "clics": [["maison", None]],
     "etapes": [["clic", "fiche-reglages", None], ["photo", "ouverte"],
                ["saisir", "abonnement_annuel", ""], ["saisir", "plafond_kwh", "7,5"], ENREGISTRER],
     "ecritures": {"energy_cost/reglages": {"config": ECR, "id": ""}}},
    {"nom": "ecrReglagesIllisible", "donnees": "ecr", "admin": True, "clics": [["maison", None]],
     "etapes": [["clic", "fiche-reglages", None], ["saisir", "plafond_kwh", "beaucoup"], ENREGISTRER],
     "ecritures": {"energy_cost/reglages": {"config": ECR, "id": ""}}},
    {"nom": "ecrNouveauGroupe", "donnees": "ecr", "admin": True, "etapes": [
        ["clic", "nouveau-groupe", None], ["saisir", "nom", "Cuisine"], ENREGISTRER],
     "ecritures": {"energy_cost/groupe/enregistrer": {"config": ECR, "id": "n2"}}},
    {"nom": "ecrEchap", "donnees": "ecr", "admin": True,
     "etapes": [["clic", "fiche-appareil", "nuc"], ["photo", "ouverte"], ["touche", "Escape"]]},
    {"nom": "ecrFermer", "donnees": "ecr", "admin": True,
     "etapes": [["clic", "fiche-groupe", "info"], ["photo", "ouverte"], ["clic", "fiche-fermer", None]]},
    {"nom": "ecrFicheHorsAdmin", "donnees": "ecr",
     "etapes": [["clic", "fiche-appareil", "nuc"], ["clic", "fiche-groupe", "info"]]},
    {"nom": "ecrEchappe", "donnees": "ecrEchappe", "admin": True, "etapes": [
        ["clic", "fiche-groupe", "z"], ["photo", "groupe"], ["clic", "fiche-fermer", None],
        ["clic", "fiche-appareil", "x"]]},
    {"nom": "ecrFicheException", "donnees": "ecr", "admin": True,
     "etapes": [["clic", "fiche-appareil", "nuc"], ENREGISTRER],
     "ecritures": {"energy_cost/appareil/enregistrer": {"exception": "Connection lost"}}},
    # La relecture qui suit le refus montre l'appareil créé par le premier appel.
    {"nom": "ecrMesureNouveauRefus", "donnees": "ecr", "admin": True, "relecture": "ecrSuivi",
     "etapes": [["deposer", "mesure:sensor.shelly_plug_10_energy", "nouveau"]],
     "ecritures": {
         "energy_cost/appareil/enregistrer": {"config": ECR_SUIVI, "id": "a1"},
         "energy_cost/groupe/enregistrer": {"erreur": {"champ": None, "message": MSG_INTROUVABLE}},
     }},
    {"nom": "ecrHorsAdminEcritures", "donnees": "ecr", "etapes": [
        ["clic", "suivre", "sensor.shelly_plug_10_energy"],
        ["clic", "masquer", "sensor.shelly_plug_10_energy"],
        ["clic", "reafficher", "sensor.vieux_energy"],
        ENREGISTRER, ["clic", "fiche-confirmer", None]],
     "ecritures": {
         "energy_cost/appareil/enregistrer": {"config": ECR_SUIVI, "id": "a1"},
         "energy_cost/masquer": {"config": ECR, "id": "sensor.vieux_energy"},
     }},
    # Écriture en cours (réponse retenue jusqu'à « liberer ») : les autres gestes sont refusés.
    {"nom": "ecrOccupeGlisser", "donnees": "ecr", "admin": True, "etapes": [
        SUIVRE_SHELLY, ["glisser", "appareil:nuc"], ["deposer", "appareil:nuc", "info"],
        ["clic", "fiche-appareil", "nuc"], ["photo", "fiche"], ["liberer"]],
     "ecritures": SUIVRE_RETENU},
    {"nom": "ecrOccupeGeste", "donnees": "ecr", "admin": True, "etapes": [
        SUIVRE_SHELLY, ["clic", "reafficher", "sensor.vieux_energy"], ["photo", "geste"], ["liberer"]],
     "ecritures": {**SUIVRE_RETENU, "energy_cost/masquer": {"config": ECR, "id": "sensor.vieux_energy"}}},
    {"nom": "ecrOccupeFiche", "donnees": "ecr", "admin": True, "etapes": [
        ["clic", "fiche-appareil", "nuc"], ENREGISTRER, ENREGISTRER, ["photo", "fiche"], ["liberer"]],
     "ecritures": {"energy_cost/appareil/enregistrer": {"retenue": {"config": ECR, "id": "nuc"}}}},
    # Élément introuvable ou appel en échec : la configuration est relue (NUC renommé et
    # déplacé ailleurs entre-temps), le message reste affiché.
    {"nom": "ecrRefusRelu", "donnees": "ecr", "admin": True, "relecture": "ecrDeplace",
     "etapes": DEPOSER_NUC_INFO,
     "ecritures": {"energy_cost/deplacer": {"erreur": {"champ": None, "message": MSG_INTROUVABLE}}}},
    {"nom": "ecrExceptionRelu", "donnees": "ecr", "admin": True, "relecture": "ecrDeplace",
     "etapes": DEPOSER_NUC_INFO,
     "ecritures": {"energy_cost/deplacer": {"exception": "Connection lost"}}},
    {"nom": "ecrFicheIntrouvable", "donnees": "ecr", "admin": True, "relecture": "ecrDeplace",
     "etapes": [["clic", "fiche-appareil", "nuc"], ENREGISTRER],
     "ecritures": {"energy_cost/appareil/enregistrer": {
         "erreur": {"champ": None, "message": MSG_INTROUVABLE}}}},
    # NUC supprimé ailleurs : la relecture ne le contient plus, sa fiche reste ouverte.
    {"nom": "ecrFicheDisparue", "donnees": "ecr", "admin": True, "relecture": "ecrSansNuc",
     "etapes": [["clic", "fiche-appareil", "nuc"], ENREGISTRER],
     "ecritures": {"energy_cost/appareil/enregistrer": {
         "erreur": {"champ": None, "message": MSG_INTROUVABLE}}}},
    # Fiche fermée pendant l'appel : l'écran est quand même redessiné avec la relecture.
    {"nom": "ecrFicheFermeeRelue", "donnees": "ecr", "admin": True, "relecture": "ecrDeplace",
     "etapes": [["clic", "fiche-appareil", "nuc"], ENREGISTRER, ["clic", "fiche-fermer", None],
                ["liberer"]],
     "ecritures": {"energy_cost/appareil/enregistrer": {
         "retenue": {"erreur": {"champ": None, "message": MSG_INTROUVABLE}}}}},
]

# Fiches : recherche dans la liste des mesures.
PAC_EAU = _mesure_a_suivre("sensor.pac_eau_energy", "PAC Énergie eau")
FOUR = _mesure_a_suivre("sensor.four_energy", "Four cuisine")
ECR_FILTRE = _config_ecriture(a_suivre=(SHELLY_10, PAC_EAU, FOUR))
MSG_AUCUNE = "Aucune mesure ne correspond"
REFUS_MESURE = {"energy_cost/appareil/enregistrer": {
    "erreur": {"champ": "stat_energie", "message": MSG_COMPTEUR}}}
SCENARIOS_FILTRE = [
    {"nom": "filtre", "donnees": "ecrFiltre", "admin": True, "etapes": [
        ["clic", "fiche-appareil", "nuc"], ["photo", "ouverte"],
        ["filtrer", "stat_energie", "ENERGIE  eau"], ["options", "stat_energie", "accents"],
        ["saisir", "stat_energie", "sensor.pac_eau_energy"],
        ["filtrer", "stat_energie", "pac eau"], ["options", "stat_energie", "choisieTrouvee"],
        ["filtrer", "stat_energie", "nuc"], ["options", "stat_energie", "autreTrouvee"],
        ["filtrer", "stat_energie", "four"], ["options", "stat_energie", "epinglee"],
        ["filtrer", "stat_energie", "zz"], ["options", "stat_energie", "aucune"],
        ["filtrer", "stat_energie", "four"], ENREGISTRER],
     "ecritures": REFUS_MESURE},
    {"nom": "filtreEchappe", "donnees": "ecrFiltre", "admin": True, "etapes": [
        ["clic", "fiche-appareil", "nuc"], ["filtrer", "stat_energie", '<b>"'], ENREGISTRER],
     "ecritures": REFUS_MESURE},
    # Résultats visibles sous la recherche, choisis d'un clic.
    {"nom": "filtreListe", "donnees": "ecrFiltre", "admin": True, "etapes": [
        ["clic", "fiche-appareil", "nuc"], ["photo", "ouverte"],
        ["filtrer", "stat_energie", "ENERGIE  eau"], ["resultats", "stat_energie", "accents"],
        ["statut", "stat_energie", "statutUne"],
        ["filtrer", "stat_energie", "vieux"], ["resultats", "stat_energie", "masquee"],
        ["filtrer", "stat_energie", "nuc"], ["resultats", "stat_energie", "actuelle"],
        ["filtrer", "stat_energie", "zz"], ["resultats", "stat_energie", "aucune"],
        ["statut", "stat_energie", "statutAucune"],
        ["filtrer", "stat_energie", ""], ["resultats", "stat_energie", "videe"],
        ["statut", "stat_energie", "statutVide"],
        ["filtrer", "stat_energie", "four"], ["choisir", "stat_energie", "sensor.four_energy"],
        ["photo", "choisie"], ENREGISTRER],
     "ecritures": REFUS_MESURE},
    # Choix dans la liste déroulante pendant une recherche : les résultats suivent.
    {"nom": "filtreChangement", "donnees": "ecrFiltre", "admin": True, "etapes": [
        ["clic", "fiche-appareil", "nuc"], ["filtrer", "stat_energie", "energy"],
        ["statut", "stat_energie", "statutPlusieurs"],
        ["saisir", "stat_energie", "sensor.four_energy"], ["resultats", "stat_energie", "apres"]]},
    {"nom": "filtreEchap", "donnees": "ecrFiltre", "admin": True, "etapes": [
        ["clic", "fiche-appareil", "nuc"], ["filtrer", "stat_energie", "four"],
        ["toucheFiltre", "stat_energie", "four"], ["photo", "garde"],
        ["options", "stat_energie", "apresEchap"],
        ["filtrer", "stat_energie", ""], ["toucheFiltre", "stat_energie", ""]]},
]


def _balisage(html: str) -> str:
    """Balisage de l'écran sans la feuille de style, dont les sélecteurs citent des attributs."""
    return re.sub(r"<style>.*?</style>", "", html, flags=re.S)


def _texte(html: str) -> str:
    """Texte visible : balises retirées, espaces insécables normalisés."""
    texte = unescape(re.sub(r"<[^>]+>", " ", html))
    texte = texte.replace(" ", " ").replace(" ", " ")
    return re.sub(r"\s+", " ", texte)


@pytest.fixture(scope="module")
def rendu(tmp_path_factory) -> dict:
    sans_cout = [Compteur(c.stat_energie, None, c.periode) for c in compteurs()]
    donnees = {
        "jour": _jour(compteurs(), [*APPAREILS, PISCINE]),
        "inconnu": _jour(sans_cout, APPAREILS),
        "partiel": _jour_partiel(),
        "nombreux": _jour(compteurs(), _quatorze()),
        "groupes": {**_jour_groupes(), "veille": VEILLE},
        "groupesMuet": {
            **_jour_groupes(_mesure(retirer=["sensor.ryzen_energy", "sensor.shelly_plug_8_energy"])),
            "veille": VEILLE,
        },
        "config": _config(REF),
        "configSansRef": _config(None),
        # Téléinfo arrêtée depuis 5 h : les compteurs de la maison sont muets.
        "configMaisonMuette": _config(REF, datetime(2026, 12, 1, 15, tzinfo=timezone.utc)),
        "configRiche": _config(REF, groupes_vides=(BUANDERIE,), a_suivre=A_SUIVRE, masquees=MASQUEES),
        "configNombreuses": _config(REF, a_suivre=NOMBREUSES),
        "configMasqueesSeules": _config(REF, masquees=MASQUEES),
        "ecr": ECR,
        "ecrDeplace": ECR_DEPLACE,
        "ecrSuivi": ECR_SUIVI,
        "ecrSansNuc": _config_ecriture((ODYSSEY_SEUL,)),
        "ecrAbonne": _config_ecriture(abonnement=245.0),
        "ecrEchappe": ECR_ECHAPPE,
        "ecrFiltre": ECR_FILTRE,
        "scenariosConfig": SCENARIOS_CONFIG + SCENARIOS_ECRITURE + SCENARIOS_FILTRE,
        "moisGroupesMuet": _mois([
            _jour_groupes(_mesure(retirer=["sensor.ryzen_energy", "sensor.shelly_plug_8_energy"]))
        ]),
        "moisGroupes": _mois([_jour_groupes(), _jour_groupes(_mesure(jour=JOUR_2), jour=JOUR_2)]),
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
    # Prix de la période (compteur par compteur), pas celui de 6 h qui mêle deux périodes.
    assert "Rouge HP 0,647 €/kWh" in t
    assert "Rouge HC 0,146 €" in t
    assert "0,630" not in t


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


MSG_CONNEXION = "connexion à Home Assistant perdue"


def test_connexion_perdue_lisible(rendu):
    """Lecture rejetée par une connexion coupée : phrase française, pas « [object Object] »."""
    texte = _texte(rendu["connexionPerdue"]["html"])
    assert f"Données indisponibles : {MSG_CONNEXION}" in texte
    assert "[object Object]" not in texte


def test_connexion_retablie_relit_l_ecran(rendu):
    """Au retour de la connexion, l'écran en erreur se relit seul."""
    r = rendu["connexionRetablie"]
    assert "Données indisponibles" not in _texte(r["html"])
    assert "Ryzen" in _texte(r["html"])
    jours = [c for c in r["calls"] if c["type"] == "energy_cost/day"]
    assert len(jours) == 2


def test_connexion_retablie_sans_erreur_ne_relit_pas(rendu):
    avant = len(rendu["connexionRetablie"]["calls"])
    assert len(rendu["retablieSansErreur"]["calls"]) == avant


def test_une_seule_ecoute_de_la_connexion(rendu):
    """`hass` renvoyé à chaque changement d'état : une seule écoute ; retirée avec le panneau."""
    assert rendu["ecoutesReady"] == 1
    assert rendu["ecoutesApresRetrait"] == 0
    assert rendu["ecoutesApresRetour"] == 1


def test_ecriture_connexion_perdue_lisible(rendu):
    assert _alerte(rendu["ecrConnexionPerdue"]["html"]) == f"L'enregistrement a échoué : {MSG_CONNEXION}"


# --- Écran Mois ----------------------------------------------------------------

MOIS = json.loads((FIXTURES / "mois_2026_11.json").read_text(encoding="utf-8"))


def _lignes(html: str) -> list[str]:
    return html.split('class="mois-ligne')[1:]


def _fr(x: float, d: int = 2) -> str:
    return f"{x:,.{d}f}".replace(",", " ").replace(".", ",")


def test_entete_mois(rendu):
    t = _texte(rendu["mois"]["html"])
    total = MOIS["total"]
    assert f"Novembre, au 3 : {_fr(total['eur'])} € pour {_fr(total['kwh'], 0)} kWh." in t
    assert f"À ce rythme, le mois finira vers {_fr(MOIS['projection'], 0)} €." in t
    assert "Novembre 2025 avait coûté 165,78 € pour 1 123 kWh, au tarif de l'époque." in t


def test_premier_appel_mois(rendu):
    appel = rendu["mois"]["calls"][-1]
    assert appel["type"] == "energy_cost/month"
    assert isinstance(appel["year"], int) and isinstance(appel["month"], int)


def test_lignes_jours(rendu):
    lignes = _lignes(rendu["mois"]["html"])
    assert len(lignes) == 3
    dates = [re.search(r'data-valeur="([\d-]+)"', ligne).group(1) for ligne in lignes]
    assert dates == ["2026-11-03", "2026-11-02", "2026-11-01"]
    assert "en cours" in _texte(lignes[0])
    assert "rouge" in lignes[1].split('"')[0]


def test_ruban(rendu):
    lignes = _lignes(rendu["mois"]["html"])
    cases = re.findall(r'<i class="case"', lignes[1])
    assert len(cases) == 24
    assert lignes[1].count("#d22b2b") == 16
    assert len(re.findall(r'<i class="case"', lignes[0])) == 12


def test_colonne_periodes_appareils(rendu):
    t = _texte(rendu["mois"]["html"])
    assert "Rouge HP" in t and "Bleu HP" in t
    assert "Ryzen" in t
    assert "Abonnement du mois" in t


def test_filtre_appareil(rendu):
    premiere = _texte(_lignes(rendu["moisRyzen"]["html"])[0])
    ryzen = MOIS["jours"][0]["appareils"]["ryzen"]
    assert f"{_fr(ryzen['eur'])} €" in premiere
    assert f"{_fr(MOIS['jours'][0]['eur'])} €" not in premiere


def test_clic_jour(rendu):
    assert rendu["moisClic"]["calls"][-1] == {"type": "energy_cost/day", "date": "2026-11-03"}


def test_jour_passe_partiel_pas_aujourdhui(rendu):
    entete = re.search(r"<h1>(.*?)</h1>", rendu["partiel"]["html"]).group(1)
    assert "Aujourd'hui" not in _texte(entete)
    assert "Jeudi 26 novembre jusqu'à 18" in _texte(entete)


def test_quatorze_couleurs_distinctes(rendu):
    tableau = rendu["nombreux"]["html"].split('aria-label="Coût par appareil"')[1]
    couleurs = re.findall(r'class="pastille" style="background:(#[0-9a-fA-F]{6})"', tableau)
    assert len(couleurs) == 14
    assert len(set(couleurs)) == 14


def _parts(html: str) -> str:
    """Détail de l'heure choisie (segments du graphique)."""
    return re.search(r'<div class="parts">(.*?)</div>', html, re.S).group(1)


def test_groupe_replie_par_defaut(rendu):
    html = rendu["groupes"]["html"]
    t = _texte(html)
    assert re.search(r"Informatique 7,24 3,87 \d+ %", t)
    assert 'data-action="deplier"' in html and 'aria-expanded="false"' in html
    assert "PC Ryzen" not in t and "Odyssey" not in t


def test_groupe_deplie(rendu):
    html = rendu["groupesOuvert"]["html"]
    t = _texte(html)
    assert 'aria-expanded="true"' in html
    assert re.search(r"Odyssey 0,60 \d+,\d\d", t)
    assert "PC Ryzen" in t
    assert t.index("Informatique") < t.index("Odyssey") < t.index("PC Ryzen")


def test_graphique_premier_niveau(rendu):
    parts = _texte(_parts(rendu["groupesOuvert"]["html"]))
    assert "Informatique" in parts
    assert "Odyssey" not in parts and "PC Ryzen" not in parts


def test_deplie_garde_au_changement_de_jour(rendu):
    assert rendu["groupesApres"]["calls"][-1]["type"] == "energy_cost/day"
    assert 'aria-expanded="true"' in rendu["groupesApres"]["html"]


def test_selecteur_mois_membres(rendu):
    html = rendu["moisGroupes"]["html"]
    options = re.findall(r"<option[^>]*>([^<]*)</option>", html)
    i = options.index("Informatique")
    assert options[i + 1 : i + 3] == ["— Odyssey", "— PC Ryzen"]


def test_mois_groupe_deplie(rendu):
    replie = rendu["moisGroupes"]["html"]
    ouvert = rendu["moisGroupesOuvert"]["html"]
    assert 'aria-expanded="false"' in replie and 'aria-expanded="true"' in ouvert
    assert ouvert.count("PC Ryzen") > replie.count("PC Ryzen")


def test_note_non_mesure_groupes(rendu):
    assert "chaque groupe compté une fois" in _texte(rendu["groupes"]["html"])


def test_groupe_sans_mesure_deplie(rendu):
    t = _texte(rendu["groupesMuetOuvert"]["html"])
    assert t.index("Non mesuré") < t.index("Informatique") < t.index("Odyssey")
    assert 'aria-expanded="true"' in rendu["groupesMuetOuvert"]["html"]


def test_onglet_config(rendu):
    assert 'data-valeur="config"' in rendu["jour"]["html"]
    assert rendu["config"]["calls"][-1] == {"type": "energy_cost/config"}
    assert re.search(r'data-valeur="config"\s+aria-current="page"', rendu["config"]["html"])


def _colonnes(html: str) -> dict[str, str]:
    """Colonnes de l'écran Configuration, dans l'ordre : `data-depot` -> balisage."""
    morceaux = re.split(r'<section class="[^"]*\bcolonne\b[^"]*" data-depot="', html)[1:]
    return {m[: m.index('"')]: m for m in morceaux}


def _cartes(html: str) -> dict[str, str]:
    """Cartes d'appareil : nom affiché -> couleur de la pastille."""
    cartes = {}
    for m in re.split(r'class="carte-app\b', html)[1:]:
        nom = unescape(re.search(r'<span class="nom-app">([^<]*)</span>', m).group(1))
        cartes[nom] = re.search(r"background:(#[0-9a-f]{6})", m).group(1)
    return cartes


def test_config_colonnes(rendu):
    """Appareils seuls, groupes par nom (le vide compris), Nouveau groupe ; couleurs de Jour et Mois."""
    html = rendu["configRiche"]["html"]
    colonnes = _colonnes(html)
    assert list(colonnes) == ["seuls", "b", "g", "p", "nouveau"]
    t = _texte(html)
    assert t.index("Maison") < t.index("Nouvelles mesures") < t.index("Appareils seuls")
    assert t.index("Appareils seuls") < t.index("Buanderie") < t.index("Informatique") < t.index("Piscine")
    assert t.index("Piscine") < t.index("Nouveau groupe")
    # Groupe vide : colonne sans carte, pastille neutre.
    assert "carte-app" not in colonnes["b"]
    assert "undefined" not in html
    # Palette des écrans Jour et Mois : premier niveau calculé trié par nom, groupe vide exclu.
    assert _cartes(colonnes["seuls"]) == {"A&B <x>": "#3f51b5", "Congélateur": "#26a69a"}
    assert _cartes(colonnes["g"]) == {"Écran Samsung Odyssey": "#ef6c00", "PC Ryzen": "#ef6c00"}
    assert _cartes(colonnes["p"]) == {"Pompe filtration": "#8e24aa"}
    assert re.search(r"background:(#[0-9a-f]{6})", colonnes["g"]).group(1) == "#ef6c00"
    assert "pastille claire" in colonnes["g"]
    assert 'data-action="fiche-groupe" data-valeur="g"' in colonnes["g"]
    assert "reste « Autres »" in _texte(colonnes["g"])
    # Carte d'appareil : fiche et glisser.
    assert re.search(
        r'<button type="button" class="carte-app" data-action="fiche-appareil" data-valeur="c" '
        r'data-glisser="appareil:c" draggable="true"', colonnes["seuls"])
    assert 'data-action="nouveau-groupe"' in colonnes["nouveau"]


def test_config_bandeau_a_suivre(rendu):
    riche = rendu["configRiche"]["html"]
    assert riche.count('class="mesure"') == 2
    assert 'data-glisser="mesure:sensor.prise_b_energy" draggable="true"' in riche
    assert 'data-action="suivre" data-valeur="sensor.prise_b_energy"' in riche
    assert 'data-action="masquer" data-valeur="sensor.prise_b_energy"' in riche
    assert 'data-action="voir-masquees"' in riche
    assert "Voir les masquées" in _texte(riche)
    assert 'data-action="tout-a-suivre"' not in riche
    assert "Vieux compteur" not in _texte(riche)
    # Plus de quatre : quatre visibles et « Voir les N autres ».
    nombreuses = rendu["configNombreuses"]["html"]
    assert nombreuses.count('class="mesure"') == 4
    assert "Voir les 2 autres" in _texte(nombreuses)
    assert 'data-action="tout-a-suivre"' in nombreuses
    assert 'data-action="voir-masquees"' not in nombreuses
    assert rendu["configNombreusesTout"]["html"].count('class="mesure"') == 6
    # Masquées dépliées : « Réafficher ».
    masquees = rendu["configRicheMasquees"]["html"]
    assert 'data-action="reafficher" data-valeur="sensor.vieux_energy"' in masquees
    assert "Vieux compteur" in _texte(masquees)
    # Rien à suivre mais des masquées : le bandeau reste, pour les réafficher.
    seules = rendu["configMasqueesSeules"]["html"]
    assert "Nouvelles mesures" in _texte(seules)
    assert 'class="mesure"' not in seules
    assert 'data-action="voir-masquees"' in seules
    # Ni à suivre ni masquées : pas de bandeau.
    assert "Nouvelles mesures" not in _texte(rendu["config"]["html"])
    assert 'class="mesure"' not in rendu["config"]["html"]


def test_config_lecture_seule(rendu):
    """Sans user.is_admin : ni glisser, ni ajout, ni fiche, ni bandeau."""
    for nom in ("configRicheLecture", "configRicheLectureMaison"):
        html = rendu[nom]["html"]
        assert "draggable" not in _balisage(html)
        assert "data-glisser" not in _balisage(html)
        assert not re.search(
            r'data-action="(suivre|masquer|fiche-appareil|fiche-groupe|fiche-compteur|fiche-reglages'
            r'|nouveau-groupe|nouveau-compteur)"', html)
        assert "Nouvelles mesures" not in _texte(html)
        assert "Congélateur" in _texte(html)
    assert list(_colonnes(rendu["configRicheLecture"]["html"])) == ["seuls", "b", "g", "p"]
    # La maison se consulte quand même.
    assert "0,1494 €/kWh au 30 novembre" in _texte(rendu["configRicheLectureMaison"]["html"])


def test_config_etroit_sans_glisser(rendu):
    html = rendu["configRicheEtroit"]["html"]
    assert "draggable" not in _balisage(html)
    assert 'data-action="fiche-appareil" data-valeur="c"' in html
    assert 'data-action="suivre"' in html


def test_config_devenu_etroit_redessine(rendu):
    """La largeur se réduit, écran ouvert : plus rien ne se glisse."""
    html = rendu["configRicheDevenuEtroit"]["html"]
    assert "draggable" not in _balisage(html)
    assert 'data-action="fiche-appareil" data-valeur="c"' in html


AIDE_GLISSER = "Glissez un appareil vers une autre colonne pour changer son groupe."


def test_cartes_sans_poignee(rendu):
    """L'ordre dans une colonne ne se règle pas : aucune poignée « ⋮⋮ » ne le suggère."""
    for nom in ("config", "configRiche", "configRicheEtroit", "configRicheLecture"):
        html = rendu[nom]["html"]
        assert "⋮⋮" not in html, nom
        assert "poignee" not in html, nom


def test_carte_glissable_au_curseur_main(rendu):
    """Sans poignée, la carte glissable elle-même montre la main « attraper »."""
    style = re.search(r"<style>(.*?)</style>", rendu["config"]["html"], re.S).group(1)
    assert re.search(r'button\.carte-app\[draggable="true"\]\s*\{\s*cursor: grab;\s*\}', style)


def test_aide_glisser_entre_colonnes(rendu):
    """Administrateur en largeur normale : une ligne dit ce que fait le glisser."""
    assert AIDE_GLISSER in _texte(rendu["config"]["html"])
    assert AIDE_GLISSER in _texte(rendu["configRiche"]["html"])
    for nom in ("configRicheEtroit", "configRicheDevenuEtroit", "configRicheLecture"):
        assert AIDE_GLISSER not in _texte(rendu[nom]["html"]), nom


def test_config_maison_repliee_puis_ouverte(rendu):
    replie = rendu["configRiche"]["html"]
    assert re.search(r'data-action="maison" aria-expanded="false"', replie)
    assert 'data-action="fiche-compteur"' not in replie
    assert "€/kWh" not in _texte(replie)
    ouvert = rendu["configRicheMaison"]["html"]
    assert re.search(r'data-action="maison" aria-expanded="true"', ouvert)
    assert ouvert.count('data-action="fiche-compteur"') == 7
    assert 'data-action="nouveau-compteur"' in ouvert
    assert 'data-action="fiche-reglages"' in ouvert
    assert "0,1494 €/kWh au 30 novembre" in _texte(ouvert)


def test_config_noms_echappes_colonnes(rendu):
    html = rendu["configRiche"]["html"]
    assert "<b>" not in html
    assert "&lt;b&gt;&amp;&quot;" in html
    assert "A&amp;B &lt;x&gt;" in html


def test_config_sans_lien_parametres(rendu):
    for nom in ("config", "configRiche", "configRicheLecture"):
        assert "/config/integrations/integration/energy_cost" not in rendu[nom]["html"]


def test_config_etats(rendu):
    t = _texte(rendu["config"]["html"])
    assert "✓ à jour" in t
    assert "⚠ jamais mesuré" in t


def test_config_muet_fuseau(rendu):
    assert "⚠ muet depuis le 13 juin 2026" in _texte(rendu["config"]["html"])


def test_config_sans_reference(rendu):
    t = _texte(rendu["configSansRef"]["html"])
    for absent in ("à jour", "muet depuis", "jamais mesuré", "mesures muettes", "⚠"):
        assert absent not in t


def test_config_noms_echappes(rendu):
    assert "A&amp;B &lt;x&gt;" in rendu["config"]["html"]


def test_config_sans_abonnement(rendu):
    assert "Abonnement annuel non renseigné" in _texte(rendu["configMaison"]["html"])


def test_config_groupe_sans_compteur(rendu):
    t = _texte(rendu["config"]["html"])
    assert "Pas de compteur : total = somme des membres, pas de reste." in t


def test_config_resume(rendu):
    assert "7 compteurs · 2 groupes · 5 appareils · ⚠ 2 mesures muettes" in _texte(rendu["config"]["html"])
    assert "7 compteurs · 3 groupes · 5 appareils" in _texte(rendu["configRiche"]["html"])


def test_config_prix(rendu):
    t = _texte(rendu["configMaison"]["html"])
    assert "0,1494 €/kWh au 30 novembre" in t
    assert "plafond de saut 7,5 kWh" in t


def test_config_maison_muette(rendu):
    t = _texte(rendu["configMaisonMuette"]["html"])
    # 7 compteurs muets + Informatique muet + un appareil jamais mesuré.
    assert "⚠ 9 mesures muettes" in t
    assert t.index("Maison") < t.index("⚠ muet depuis le 1 décembre 2026") < t.index("Appareils seuls")


def test_config_compteurs_a_jour(rendu):
    t = _texte(rendu["configMaison"]["html"])
    assert t[t.index("Maison"):t.index("Appareils seuls")].count("✓ à jour") == 7


def test_actualise_aujourdhui_apres_minuit(rendu):
    """Ouvert après minuit avant la première heure compilée : relu à l'actualisation."""
    appels = [c for c in rendu["minuit"]["calls"] if c["type"] == "energy_cost/day"]
    assert len(appels) == 2


def test_pas_d_actualisation_d_un_jour_passe(rendu):
    assert len(rendu["passeSansMaj"]["calls"]) == 1


def test_detail_cout_inconnu(rendu):
    html = rendu["inconnuHeure"]["html"]
    parts = html[html.index('<div class="parts">'):]
    parts = parts[:parts.index("</div>")]
    assert "0,00" not in parts
    assert "—" in parts


def test_filtre_disparu_montre_la_maison(rendu):
    html = rendu["filtreDisparu"]["html"]
    assert '<span class="petit">aucune mesure' not in html
    assert '<option value="maison" selected>' in html


def test_groupe_muet_du_mois_depliable(rendu):
    assert 'data-action="deplier" data-valeur="info"' in rendu["moisGroupeMuet"]["html"]
    assert "Odyssey" in _texte(rendu["moisGroupeMuetOuvert"]["html"])


def test_ligne_du_mois_annonce_kwh_et_cout(rendu):
    labels = re.findall(r'aria-label="(Ouvrir le [^"]*)"', rendu["moisGroupes"]["html"])
    assert labels
    assert all("kWh" in l and "€" in l for l in labels)


# --- Écran Configuration : glisser-déposer, fiches et écritures ------------------


def _ecritures(resultat: dict) -> list[dict]:
    """Appels d'écriture : tout sauf la lecture du jour et celle de la configuration."""
    return [c for c in resultat["calls"] if c["type"] not in ("energy_cost/day", "energy_cost/config")]


def _fiche(html: str) -> str:
    """Boîte de dialogue de la fiche ouverte (vide s'il n'y en a pas)."""
    m = re.search(r'<div [^>]*role="dialog".*', html, re.S)
    return m.group(0) if m else ""


def _alerte(html: str) -> str:
    return unescape(re.search(r'<p class="erreur" role="alert"[^>]*>(.*?)</p>', html, re.S).group(1))


def _carte_en_cours(html: str) -> str:
    """Texte de la carte grisée pendant une écriture."""
    return _texte(re.search(r'<div class="carte-app en-cours"[^>]*>(.*?)</div>', html, re.S).group(1))


def test_depot_appareil_vers_groupe(rendu):
    r = rendu["ecrDeplacer"]
    assert _ecritures(r) == [{"type": "energy_cost/deplacer", "appareil": "nuc", "groupe": "info"}]
    # Pendant l'appel : la carte est déjà dans le groupe, grisée.
    pendant = _colonnes(r["pendant"][0])
    assert "NUC" in _cartes(pendant["info"]) and "NUC" not in _cartes(pendant["seuls"])
    assert "NUC" in _carte_en_cours(pendant["info"])
    # Après : l'écran est exactement celui de la réponse.
    assert r["html"] == rendu["ecrReponse"]["html"]
    assert "NUC serveur" in _cartes(_colonnes(r["html"])["info"])


def test_glisser_porte_la_source(rendu):
    assert rendu["ecrGlisser"]["glisse"] == {"text/plain": "appareil:nuc"}


def test_depot_meme_colonne_sans_appel(rendu):
    """Même colonne, source ou zone inconnue, hors admin, largeur étroite : aucun appel."""
    for nom in ("ecrMemeColonne", "ecrHorsAdmin", "ecrEtroit"):
        assert _ecritures(rendu[nom]) == [], nom
        assert 'class="carte-app en-cours"' not in rendu[nom]["html"], nom
        assert 'role="alert"' not in rendu[nom]["html"], nom
    assert "NUC" in _cartes(_colonnes(rendu["ecrMemeColonne"]["html"])["seuls"])


def test_depot_mesure_vers_nouveau_groupe(rendu):
    r = rendu["ecrMesureNouveau"]
    assert _ecritures(r) == [
        {"type": "energy_cost/appareil/enregistrer", "nom": "Shelly_Plug_10 Énergie",
         "stat_energie": "sensor.shelly_plug_10_energy", "groupe": None},
        {"type": "energy_cost/groupe/enregistrer", "nom": "Nouveau groupe", "premier_membre": "a1"},
    ]
    # Pendant les deux appels, la mesure est une carte grisée dans une colonne nouvelle.
    for pendant in r["pendant"]:
        assert "Shelly_Plug_10 Énergie" in _carte_en_cours(pendant)
        assert 'data-glisser="mesure:sensor.shelly_plug_10_energy"' not in pendant
    # Puis la fiche du groupe créé, pour le nommer.
    fiche = _fiche(r["html"])
    assert 'value="Nouveau groupe"' in fiche
    assert 'data-action="fiche-supprimer"' in fiche
    # Appareil déposé sur « Nouveau groupe » : un seul appel, puis la fiche.
    a = rendu["ecrAppareilNouveau"]
    assert _ecritures(a) == [
        {"type": "energy_cost/groupe/enregistrer", "nom": "Nouveau groupe", "premier_membre": "nuc"},
    ]
    assert "NUC" in _carte_en_cours(a["pendant"][0])
    assert 'value="Nouveau groupe"' in _fiche(a["html"])


def test_depot_refuse_retablit(rendu):
    for nom in ("ecrRefus", "ecrException"):
        r = rendu[nom]
        assert "NUC" in _cartes(_colonnes(r["pendant"][0])["info"]), nom
        colonnes = _colonnes(r["html"])
        assert "NUC" in _cartes(colonnes["seuls"]) and "NUC" not in _cartes(colonnes["info"]), nom
        assert 'class="carte-app en-cours"' not in r["html"], nom
    assert _alerte(rendu["ecrRefus"]["html"]) == MSG_INTROUVABLE
    assert _alerte(rendu["ecrException"]["html"]).startswith("L'enregistrement a échoué")


def test_suivre_et_masquer(rendu):
    suivre = {"type": "energy_cost/appareil/enregistrer", "nom": "Shelly_Plug_10 Énergie",
              "stat_energie": "sensor.shelly_plug_10_energy", "groupe": None}
    assert _ecritures(rendu["ecrSuivreMasquer"]) == [
        suivre,
        {"type": "energy_cost/masquer", "statistic_id": "sensor.shelly_plug_10_energy", "masquee": True},
        {"type": "energy_cost/masquer", "statistic_id": "sensor.vieux_energy", "masquee": False},
    ]
    # En largeur étroite, « Suivre » reste l'accès.
    assert _ecritures(rendu["ecrSuivreEtroit"]) == [suivre]
    assert "Shelly_Plug_10 Énergie" in _cartes(_colonnes(rendu["ecrSuivreEtroit"]["html"])["seuls"])


def test_fiche_appareil_enregistrer(rendu):
    r = rendu["ecrFicheAppareil"]
    ouverte = r["photos"]["ouverte"]
    titre = re.search(r'role="dialog" aria-modal="true" aria-labelledby="([^"]+)"', ouverte).group(1)
    assert f'id="{titre}"' in ouverte
    assert 'value="Odyssey"' in ouverte
    # Groupe : « Aucun (appareil seul) » puis les groupes, l'actuel choisi.
    assert re.search(r'<option value="">Aucun \(appareil seul\)</option>\s*'
                     r'<option value="info" selected>Informatique</option>', ouverte)
    # Mesure : l'actuelle, les nouvelles, les masquées.
    for sid in ("sensor.odyssey_energy", "sensor.shelly_plug_10_energy", "sensor.vieux_energy"):
        assert f'<option value="{sid}"' in ouverte
    assert re.search(r'<option value="sensor.odyssey_energy" selected', ouverte)
    # Arrière-plan inerte tant que la fiche est ouverte.
    assert re.search(r"<main [^>]*inert", ouverte)
    assert _ecritures(r) == [{
        "type": "energy_cost/appareil/enregistrer", "ident": "odyssey", "nom": "Écran Odyssey",
        "stat_energie": "sensor.odyssey_energy", "groupe": None,
    }]
    assert 'role="dialog"' not in r["html"]
    assert "inert" not in r["html"]


def test_fiche_erreur_sous_le_champ(rendu):
    html = rendu["ecrFicheErreur"]["html"]
    fiche = _fiche(html)
    assert fiche
    i = fiche.index(MSG_COMPTEUR)
    assert fiche.index('data-valeur="stat_energie"') < i < fiche.index('data-valeur="groupe"')
    assert re.search(r'<p class="erreur" role="alert" id="([^"]+)">' + re.escape(MSG_COMPTEUR), fiche)
    assert re.search(r'data-valeur="stat_energie"[^>]*aria-invalid="true"', fiche)


def test_fiche_groupe_supprimer_confirme(rendu):
    r = rendu["ecrFicheGroupeSupprimer"]
    confirmer = _fiche(r["photos"]["confirmer"])
    assert ("Supprimer le groupe « Informatique » ? Ses appareils redeviennent des appareils seuls."
            in _texte(confirmer))
    assert 'data-action="fiche-confirmer"' in confirmer
    assert _ecritures(r) == [{"type": "energy_cost/groupe/supprimer", "ident": "info"}]
    assert 'role="dialog"' not in r["html"]


def test_fiche_compteur_et_reglages(rendu):
    nouveau = rendu["ecrNouveauCompteur"]
    ouverte = _fiche(nouveau["photos"]["ouverte"])
    assert 'data-valeur="periode"' in ouverte and 'data-valeur="stat_cout"' in ouverte
    assert 'data-action="fiche-supprimer"' not in ouverte
    assert _ecritures(nouveau) == [{
        "type": "energy_cost/compteur/enregistrer", "periode": "rouge_hp",
        "stat_energie": "sensor.shelly_plug_10_energy", "stat_cout": None,
    }]
    assert _ecritures(rendu["ecrReglages"]) == [
        {"type": "energy_cost/reglages", "abonnement_annuel": 245, "plafond_kwh": 15},
    ]
    vide = rendu["ecrReglagesVide"]
    assert 'value="245"' in _fiche(vide["photos"]["ouverte"])
    assert _ecritures(vide) == [
        {"type": "energy_cost/reglages", "abonnement_annuel": None, "plafond_kwh": 7.5},
    ]
    # Nombre illisible : erreur sous le champ, rien d'envoyé.
    illisible = rendu["ecrReglagesIllisible"]
    assert _ecritures(illisible) == []
    fiche = _fiche(illisible["html"])
    assert fiche.index('data-valeur="plafond_kwh"') < fiche.index('role="alert"')


def test_nouveau_groupe_par_le_bouton(rendu):
    assert _ecritures(rendu["ecrNouveauGroupe"]) == [{
        "type": "energy_cost/groupe/enregistrer", "nom": "Cuisine",
        "stat_energie": None, "nom_reste": "Autres",
    }]


def test_fiche_fermer_et_echap(rendu):
    for nom in ("ecrEchap", "ecrFermer"):
        assert 'role="dialog"' in rendu[nom]["photos"]["ouverte"], nom
        assert 'role="dialog"' not in rendu[nom]["html"], nom
    # Hors admin, aucune fiche ne s'ouvre.
    assert 'role="dialog"' not in rendu["ecrFicheHorsAdmin"]["html"]


def test_fiche_noms_echappes(rendu):
    r = rendu["ecrEchappe"]
    groupe = _fiche(r["photos"]["groupe"])
    appareil = _fiche(r["html"])
    for fiche in (groupe, appareil):
        assert fiche
        assert "<i>" not in fiche and "<b>" not in fiche and "<x>" not in fiche
    assert 'value="Z&lt;i&gt;&amp;&quot;"' in groupe
    assert 'value="A&amp;B &lt;x&gt;"' in appareil
    assert ">Z&lt;i&gt;&amp;&quot;</option>" in appareil
    assert "&lt;b&gt;&amp;&quot;" in appareil


def test_fiche_erreur_sans_champ_en_tete(rendu):
    """Appel qui échoue (champ null) : fiche gardée ouverte, message en tête."""
    fiche = _fiche(rendu["ecrFicheException"]["html"])
    assert fiche
    alerte = fiche.index('role="alert"')
    assert alerte < fiche.index('data-valeur="nom"')
    assert _alerte(fiche).startswith("L'enregistrement a échoué")


def test_depot_mesure_nouveau_groupe_refuse(rendu):
    """Second appel refusé : l'appareil créé reste, seul ; la mesure a quitté le bandeau."""
    r = rendu["ecrMesureNouveauRefus"]
    assert len(_ecritures(r)) == 2
    colonnes = _colonnes(r["html"])
    assert "Shelly_Plug_10 Énergie" in _cartes(colonnes["seuls"])
    assert list(colonnes) == ["seuls", "info", "nouveau"]
    assert 'class="carte-app en-cours"' not in r["html"]
    assert 'data-glisser="mesure:sensor.shelly_plug_10_energy"' not in r["html"]
    assert _alerte(r["html"]) == MSG_INTROUVABLE
    assert 'role="dialog"' not in r["html"]


def test_hors_admin_aucune_ecriture(rendu):
    assert _ecritures(rendu["ecrHorsAdminEcritures"]) == []


def test_ecritures_conformes_aux_schemas(rendu):
    """Chaque écriture du panneau passe le schéma de sa commande dans HA (id d'enveloppe compris)."""
    from custom_components.energy_cost.ecriture import COMMANDES

    schemas = {c._ws_command: c._ws_schema for c in COMMANDES}
    envoyees = [a for nom, r in rendu.items() if nom.startswith("ecr") for a in _ecritures(r)]
    assert len(envoyees) >= 15
    for appel in envoyees:
        schemas[appel["type"]]({"id": 1, **appel})
    # HA refuse une clé inconnue : le panneau n'envoie que les clés du schéma.
    with pytest.raises(Exception, match="en_trop"):
        schemas["energy_cost/deplacer"](
            {"id": 1, "type": "energy_cost/deplacer", "appareil": "nuc", "groupe": None, "en_trop": 1}
        )


SUIVRE = {"type": "energy_cost/appareil/enregistrer", "nom": "Shelly_Plug_10 Énergie",
          "stat_energie": "sensor.shelly_plug_10_energy", "groupe": None}


def test_occupe_glisser_et_fiche_refuses_avec_message(rendu):
    """Pendant un enregistrement : ni glisser, ni dépôt, ni fiche ; l'avis le dit."""
    r = rendu["ecrOccupeGlisser"]
    assert _ecritures(r) == [SUIVRE]
    assert r["glisse"] == {}
    assert r["occupePendant"] == [True]
    pendant = r["photos"]["fiche"]
    assert 'role="dialog"' not in pendant
    assert _alerte(pendant) == MSG_OCCUPE
    # Après la réponse : ni avis ni marqueur, la mesure suivie est un appareil seul.
    assert MSG_OCCUPE not in r["html"] and r["occupe"] is False
    assert "Shelly_Plug_10 Énergie" in _cartes(_colonnes(r["html"])["seuls"])


def test_occupe_geste_refuse_avec_message(rendu):
    r = rendu["ecrOccupeGeste"]
    assert _ecritures(r) == [SUIVRE]
    assert _alerte(r["photos"]["geste"]) == MSG_OCCUPE
    assert MSG_OCCUPE not in r["html"] and r["occupe"] is False


def test_occupe_second_enregistrement_de_fiche(rendu):
    """Second « Enregistrer » pendant l'appel : refusé, avis en tête de la fiche."""
    r = rendu["ecrOccupeFiche"]
    assert len(_ecritures(r)) == 1
    assert r["occupePendant"] == [True]
    assert _alerte(_fiche(r["photos"]["fiche"])) == MSG_OCCUPE
    assert 'role="dialog"' not in r["html"] and r["occupe"] is False


def test_curseur_interdit_pendant_l_enregistrement(rendu):
    """Hôte marqué `occupe` : curseur « interdit » sur les cartes et les mesures."""
    style = re.search(r"<style>(.*?)</style>", rendu["config"]["html"], re.S).group(1)
    regle = re.search(r"([^{}]*)\{\s*cursor: not-allowed;\s*\}", style)
    assert regle
    selecteurs = [s.strip() for s in regle.group(1).split(",")]
    for cible in (".carte-app", ".mesure"):
        assert f":host([occupe]) {cible}" in selecteurs


def _lectures(resultat: dict) -> int:
    """Lectures de `energy_cost/config` (l'ouverture de l'écran en fait une)."""
    return sum(1 for c in resultat["calls"] if c["type"] == "energy_cost/config")


def test_relecture_apres_introuvable_ou_echec(rendu):
    """Refus « introuvable » ou appel en échec : écran relu, message gardé."""
    for nom in ("ecrRefusRelu", "ecrExceptionRelu"):
        r = rendu[nom]
        assert _lectures(r) == 2, nom
        colonnes = _colonnes(r["html"])
        assert "NUC serveur" in _cartes(colonnes["info"]), nom
        assert "NUC" not in _cartes(colonnes["seuls"]), nom
    assert _alerte(rendu["ecrRefusRelu"]["html"]) == MSG_INTROUVABLE
    assert _alerte(rendu["ecrExceptionRelu"]["html"]).startswith("L'enregistrement a échoué")
    # Fiche : gardée ouverte avec le message, l'arrière-plan relu.
    fiche = rendu["ecrFicheIntrouvable"]
    assert _lectures(fiche) == 2
    assert _alerte(_fiche(fiche["html"])) == MSG_INTROUVABLE
    assert "NUC serveur" in _cartes(_colonnes(fiche["html"])["info"])


def test_refus_ordinaire_sans_relecture(rendu):
    assert _lectures(rendu["ecrFicheErreur"]) == 1


def test_texte_introuvable_partage_avec_le_panneau():
    source = (Path(__file__).parent.parent / "custom_components" / "energy_cost" / "frontend"
              / "energy_cost_panel.js").read_text(encoding="utf-8")
    assert f"const MSG_INTROUVABLE = '{MSG_INTROUVABLE}';" in source


def test_fiche_d_un_element_disparu_apres_relecture(rendu):
    """Élément supprimé ailleurs : fiche gardée, avec son nom saisi et le message."""
    r = rendu["ecrFicheDisparue"]
    assert _lectures(r) == 2
    fiche = _fiche(r["html"])
    assert _alerte(fiche) == MSG_INTROUVABLE
    assert "Appareil « NUC »" in _texte(fiche) and "undefined" not in fiche
    assert "NUC" not in _cartes(_colonnes(r["html"])["seuls"])


def test_relecture_redessine_meme_fiche_fermee(rendu):
    r = rendu["ecrFicheFermeeRelue"]
    assert _lectures(r) == 2
    assert 'role="dialog"' not in r["html"]
    assert "NUC serveur" in _cartes(_colonnes(r["html"])["info"])


# --- Fiches : recherche dans la liste des mesures ---------------------------------


def _options(html: str) -> list[dict]:
    """Options d'une liste : valeur, texte, choisie, désactivée."""
    return [
        {"valeur": unescape(m.group(2)) if m.group(2) is not None else None,
         "texte": _texte(m.group(4)).strip(),
         "choisie": " selected" in m.group(3), "inactive": " disabled" in m.group(3)}
        for m in re.finditer(r'<option( value="([^"]*)")?([^>]*)>(.*?)</option>', html, re.S)
    ]


def _valeurs(html: str) -> set:
    return {o["valeur"] for o in _options(html) if o["valeur"]}


def _select_mesure(fiche: str) -> str:
    return re.search(r'<select [^>]*data-valeur="stat_energie"[^>]*>(.*?)</select>', fiche, re.S).group(1)


def test_filtre_dans_les_fiches_de_mesure(rendu):
    """Appareil, groupe et compteur ont la recherche ; les réglages n'ont pas de mesure."""
    for fiche in (rendu["filtre"]["photos"]["ouverte"], rendu["ecrFermer"]["photos"]["ouverte"],
                  rendu["ecrNouveauCompteur"]["photos"]["ouverte"]):
        champ = re.search(r'<input [^>]*data-action="filtre-mesure"[^>]*>', _fiche(fiche)).group(0)
        assert 'type="search"' in champ and 'data-valeur="stat_energie"' in champ
        assert 'aria-controls="resultats-stat_energie fiche-stat_energie"' in champ
        assert 'value=""' in champ
    assert "filtre-mesure" not in _fiche(rendu["ecrReglagesVide"]["photos"]["ouverte"])


def test_filtre_sans_casse_ni_accents(rendu):
    """« ENERGIE  eau » trouve « PAC Énergie eau » : chaque mot, sans casse ni accents."""
    accents = rendu["filtre"]["photos"]["accents"]
    assert _valeurs(accents) == {"sensor.nuc_energy", "sensor.pac_eau_energy"}
    assert [o["valeur"] for o in _options(accents) if o["choisie"]] == ["sensor.nuc_energy"]


def test_filtre_garde_la_mesure_choisie(rendu):
    """La mesure choisie reste dans la liste, même hors filtre : rien ne change en silence."""
    epinglee = rendu["filtre"]["photos"]["epinglee"]
    assert _valeurs(epinglee) == {"sensor.nuc_energy", "sensor.pac_eau_energy", "sensor.four_energy"}
    assert [o["valeur"] for o in _options(epinglee) if o["choisie"]] == ["sensor.pac_eau_energy"]


def test_filtre_sans_resultat(rendu):
    aucune = rendu["filtre"]["photos"]["aucune"]
    assert _valeurs(aucune) == {"sensor.nuc_energy", "sensor.pac_eau_energy"}
    inactives = [o for o in _options(aucune) if o["inactive"]]
    assert [o["texte"] for o in inactives] == [MSG_AUCUNE]
    assert not inactives[0]["choisie"]


def test_filtre_enregistre_la_mesure_choisie(rendu):
    assert _ecritures(rendu["filtre"]) == [{
        "type": "energy_cost/appareil/enregistrer", "ident": "nuc", "nom": "NUC",
        "stat_energie": "sensor.pac_eau_energy", "groupe": None,
    }]


def test_filtre_garde_apres_redessin(rendu):
    """Après un refus, la fiche redessinée garde la recherche et la liste filtrée."""
    fiche = _fiche(rendu["filtre"]["html"])
    assert re.search(r'<input [^>]*data-action="filtre-mesure"[^>]*value="four"', fiche)
    assert _valeurs(_select_mesure(fiche)) == {
        "sensor.nuc_energy", "sensor.pac_eau_energy", "sensor.four_energy"}


def test_filtre_echappe(rendu):
    fiche = _fiche(rendu["filtreEchappe"]["html"])
    assert 'value="&lt;b&gt;&quot;"' in fiche
    assert '<b>"' not in fiche


def test_echap_dans_la_recherche(rendu):
    """Échap vide d'abord la recherche ; la fiche ne se ferme qu'avec une recherche vide."""
    r = rendu["filtreEchap"]
    assert 'role="dialog"' in r["photos"]["garde"]
    # Le panneau vide lui-même la recherche (tous les navigateurs ne le font pas) : liste entière.
    assert _valeurs(r["photos"]["apresEchap"]) == {
        "sensor.nuc_energy", "sensor.shelly_plug_10_energy", "sensor.pac_eau_energy",
        "sensor.four_energy", "sensor.vieux_energy"}
    assert 'role="dialog"' not in r["html"]


def test_filtre_aucune_reservee_aux_recherches_vides(rendu):
    """La mesure choisie ou enregistrée qui correspond compte : pas de « Aucune mesure »."""
    photos = rendu["filtre"]["photos"]
    assert _valeurs(photos["choisieTrouvee"]) == {"sensor.nuc_energy", "sensor.pac_eau_energy"}
    assert _valeurs(photos["autreTrouvee"]) == {"sensor.nuc_energy", "sensor.pac_eau_energy"}
    for nom in ("choisieTrouvee", "autreTrouvee"):
        assert not [o for o in _options(photos[nom]) if o["inactive"]], nom


def _resultats(html: str) -> list[dict]:
    """Mesures trouvées sous la recherche : identifiant, texte, actuellement choisie."""
    return [
        {"mesure": unescape(m.group(1)), "texte": _texte(m.group(3)).strip(), "choisie": 'aria-pressed="true"' in m.group(2)}
        for m in re.finditer(r'<button [^>]*data-action="choisir-mesure"[^>]*data-mesure="([^"]*)"([^>]*)>(.*?)</button>', html, re.S)
    ]


def _bloc_resultats(fiche: str) -> str:
    return re.search(r'<div [^>]*id="resultats-stat_energie"[^>]*>(.*?)</div>', fiche, re.S).group(1)


def test_resultats_vides_sans_recherche(rendu):
    """Sans recherche, la zone des résultats existe (mise à jour sur place) mais reste vide."""
    assert _bloc_resultats(_fiche(rendu["filtreListe"]["photos"]["ouverte"])) == ""
    assert rendu["filtreListe"]["photos"]["videe"] == ""


def test_resultats_visibles_pendant_la_frappe(rendu):
    """Les mesures trouvées s'affichent sous le champ, avec leur nom et leur identifiant."""
    accents = _resultats(rendu["filtreListe"]["photos"]["accents"])
    assert [r["mesure"] for r in accents] == ["sensor.pac_eau_energy"]
    assert "PAC Énergie eau" in accents[0]["texte"] and "sensor.pac_eau_energy" in accents[0]["texte"]
    assert not accents[0]["choisie"]


def test_resultats_signalent_les_masquees(rendu):
    masquee = _resultats(rendu["filtreListe"]["photos"]["masquee"])
    assert [r["mesure"] for r in masquee] == ["sensor.vieux_energy"]
    assert "masquée" in masquee[0]["texte"]


def test_resultats_marquent_la_mesure_actuelle(rendu):
    actuelle = _resultats(rendu["filtreListe"]["photos"]["actuelle"])
    assert [(r["mesure"], r["choisie"]) for r in actuelle] == [("sensor.nuc_energy", True)]


def test_resultats_sans_correspondance(rendu):
    aucune = rendu["filtreListe"]["photos"]["aucune"]
    assert _resultats(aucune) == []
    assert MSG_AUCUNE in _texte(aucune)


def test_choisir_un_resultat(rendu):
    """Un clic sur un résultat le choisit, vide la recherche et referme les résultats."""
    r = rendu["filtreListe"]
    fiche = _fiche(r["photos"]["choisie"])
    assert [o["valeur"] for o in _options(_select_mesure(fiche)) if o["choisie"]] == ["sensor.four_energy"]
    assert re.search(r'<input [^>]*data-action="filtre-mesure"[^>]*value=""', fiche)
    assert _bloc_resultats(fiche) == ""
    assert _ecritures(r) == [{
        "type": "energy_cost/appareil/enregistrer", "ident": "nuc", "nom": "NUC",
        "stat_energie": "sensor.four_energy", "groupe": None,
    }]


def test_resultats_suivent_la_liste(rendu):
    """Une mesure choisie dans la liste pendant la recherche est celle marquée dans les résultats."""
    apres = _resultats(rendu["filtreChangement"]["photos"]["apres"])
    assert [r["mesure"] for r in apres if r["choisie"]] == ["sensor.four_energy"]
    assert "sensor.nuc_energy" in [r["mesure"] for r in apres]


def test_resultats_annonces_aux_lecteurs_d_ecran(rendu):
    """Une zone de statut, toujours présente, annonce le nombre de mesures trouvées."""
    fiche = _fiche(rendu["filtreListe"]["photos"]["ouverte"])
    assert re.search(r'<p class="vh" role="status" id="statut-stat_energie"></p>', fiche)
    photos = rendu["filtreListe"]["photos"]
    assert photos["statutUne"] == "1 mesure trouvée"
    assert photos["statutAucune"] == MSG_AUCUNE
    assert photos["statutVide"] == ""
    assert rendu["filtreChangement"]["photos"]["statutPlusieurs"] == "5 mesures trouvées"
