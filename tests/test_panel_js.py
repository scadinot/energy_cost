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


def _config(reference: datetime | None, maintenant: datetime | None = None) -> dict:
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
    )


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


def test_config_arborescence(rendu):
    t = _texte(rendu["config"]["html"])
    reperes = [
        "Maison", "Bleu HC", "Groupes", "Informatique", "Écran Samsung Odyssey",
        "PC Ryzen", "Autres = Informatique − membres", "Piscine", "Pompe filtration",
        "Appareils seuls", "A&B <x>", "Congélateur",
    ]
    positions = [t.index(r) for r in reperes]
    assert positions == sorted(positions)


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
    assert "Abonnement annuel non renseigné" in _texte(rendu["config"]["html"])


def test_config_groupe_sans_compteur(rendu):
    t = _texte(rendu["config"]["html"])
    assert "Pas de compteur : total = somme des membres, pas de reste." in t


def test_config_resume(rendu):
    t = _texte(rendu["config"]["html"])
    assert "7 compteurs · 2 groupes · 5 appareils · ⚠ 2 mesures muettes" in t


def test_config_prix(rendu):
    t = _texte(rendu["config"]["html"])
    assert "0,1494 €/kWh au 30 novembre" in t
    assert "plafond de saut 7,5 kWh" in t


def test_config_lien(rendu):
    assert 'href="/config/integrations/integration/energy_cost"' in rendu["config"]["html"]


def test_config_maison_muette(rendu):
    t = _texte(rendu["configMaisonMuette"]["html"])
    # 7 compteurs muets + Informatique muet + un appareil jamais mesuré.
    assert "⚠ 9 mesures muettes" in t
    assert t.index("Maison") < t.index("⚠ muet depuis le 1 décembre 2026") < t.index("Groupes")


def test_config_compteurs_a_jour(rendu):
    t = _texte(rendu["config"]["html"])
    assert t[t.index("Maison"):t.index("Groupes")].count("✓ à jour") == 7


def test_config_membres_decales_en_etroit(rendu):
    """En mode étroit, toute la ligne d'un membre est décalée, pas seulement son nom."""
    html = rendu["config"]["html"]
    assert ":host([narrow]) .conf-ligne.membre { padding-left: 20px; }" in html
    assert ":host([narrow]) .conf-ligne.membre .nom { padding-left: 0; }" in html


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
