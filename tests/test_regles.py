"""Règles d'écriture du document de configuration."""
from __future__ import annotations

from copy import deepcopy

import pytest

from custom_components.energy_cost.regles import (
    Refus,
    deplacer,
    enregistrer_appareil,
    enregistrer_compteur,
    enregistrer_groupe,
    masquer,
    regler,
    supprimer_appareil,
    supprimer_compteur,
    supprimer_groupe,
)

ROUGE_HP = "sensor.tele_heures_pleines_jours_rouges"
RYZEN = "sensor.ryzen_energy"
ODYSSEY = "sensor.shelly_plug_8_energy"
FILTRATION = "sensor.filtration_energy"
LAVE = "sensor.lave_linge_energy"


def _stat(statistic_id, unit_class="energy", has_sum=True, unite=None):
    return {
        "statistic_id": statistic_id,
        "has_sum": has_sum,
        "unit_class": unit_class,
        "statistics_unit_of_measurement": unite or ("kWh" if unit_class == "energy" else "EUR"),
    }


STATS = {
    s["statistic_id"]: s
    for s in [
        _stat(ROUGE_HP),
        _stat(f"{ROUGE_HP}_cost", unit_class=None),
        _stat(RYZEN),
        _stat(ODYSSEY),
        _stat(FILTRATION),
        _stat(LAVE),
        _stat("sensor.autre_energy"),
        _stat("sensor.temperature", unit_class="temperature", has_sum=False),
        _stat("sensor.depense_usd", unit_class=None, unite="USD"),
    ]
}

DOC = {
    "plafond_kwh": 15.0,
    "compteurs": [
        {"id": "c-rhp", "periode": "rouge_hp", "stat_energie": ROUGE_HP, "stat_cout": f"{ROUGE_HP}_cost"}
    ],
    "appareils": [
        {"id": "a-ryzen", "nom": "PC Ryzen", "stat_energie": "sensor.pc_ryzen_energy"},
        {"id": "a-odyssey", "nom": "Odyssey", "stat_energie": ODYSSEY},
        {"id": "a-filtration", "nom": "Filtration", "stat_energie": FILTRATION},
    ],
    "groupes": [
        {"id": "g-info", "nom": "Informatique", "stat_energie": RYZEN, "membres": [], "nom_reste": "Autres"},
        {"id": "g-piscine", "nom": "Piscine", "stat_energie": None, "membres": ["a-filtration"], "nom_reste": "Autres"},
    ],
    "masquees": [],
}
STATS["sensor.pc_ryzen_energy"] = _stat("sensor.pc_ryzen_energy")


def _refus(fonction, *args, **kw) -> Refus:
    with pytest.raises(Refus) as exc:
        fonction(*args, **kw)
    return exc.value


def _appareil(doc, ident):
    return next(a for a in doc["appareils"] if a["id"] == ident)


def _groupe(doc, ident):
    return next(g for g in doc["groupes"] if g["id"] == ident)


def test_appareil_cree_seul():
    avant = deepcopy(DOC)
    doc, ident = enregistrer_appareil(DOC, STATS, id=None, nom=" Lave-linge ", stat_energie=LAVE, groupe=None)
    assert _appareil(doc, ident) == {"id": ident, "nom": "Lave-linge", "stat_energie": LAVE}
    assert all(ident not in g["membres"] for g in doc["groupes"])
    assert DOC == avant


def test_appareil_cree_dans_un_groupe():
    doc, ident = enregistrer_appareil(DOC, STATS, id=None, nom="Lave-linge", stat_energie=LAVE, groupe="g-info")
    assert _groupe(doc, "g-info")["membres"] == [ident]


def test_appareil_change_de_groupe_par_la_fiche():
    doc, _ = enregistrer_appareil(
        DOC, STATS, id="a-filtration", nom="Filtration", stat_energie=FILTRATION, groupe="g-info"
    )
    assert _groupe(doc, "g-piscine")["membres"] == []
    assert _groupe(doc, "g-info")["membres"] == ["a-filtration"]


def test_deplacer_vers_seuls():
    doc, ident = deplacer(DOC, appareil="a-filtration", groupe=None)
    assert ident == "a-filtration"
    assert all("a-filtration" not in g["membres"] for g in doc["groupes"])
    assert _appareil(doc, "a-filtration")


def test_deplacer_groupe_inconnu_refuse():
    refus = _refus(deplacer, DOC, appareil="a-odyssey", groupe="g-nulle-part")
    assert (refus.champ, refus.message) == (
        None,
        "Élément introuvable : la configuration a peut-être changé ailleurs.",
    )


def test_identifiants_inconnus_refuses():
    assert _refus(deplacer, DOC, appareil="x", groupe=None).champ is None
    assert _refus(supprimer_appareil, DOC, id="x").champ is None
    assert _refus(supprimer_groupe, DOC, id="x").champ is None
    assert _refus(supprimer_compteur, DOC, id="x").champ is None
    assert _refus(
        enregistrer_appareil, DOC, STATS, id="x", nom="A", stat_energie=LAVE, groupe=None
    ).champ is None
    assert _refus(
        enregistrer_appareil, DOC, STATS, id=None, nom="A", stat_energie=LAVE, groupe="x"
    ).champ is None
    assert _refus(
        enregistrer_groupe, DOC, STATS, id=None, nom="G", stat_energie=None, nom_reste=None, premier_membre="x"
    ).champ is None


def test_supprimer_appareil_le_retire_du_groupe():
    doc, ident = supprimer_appareil(DOC, id="a-filtration")
    assert ident == "a-filtration"
    assert all(a["id"] != "a-filtration" for a in doc["appareils"])
    assert "a-filtration" not in _groupe(doc, "g-piscine")["membres"]


def test_supprimer_dernier_membre_garde_le_groupe():
    doc, _ = supprimer_appareil(DOC, id="a-filtration")
    assert _groupe(doc, "g-piscine")["membres"] == []


def test_supprimer_groupe_libere_les_membres():
    doc, _ = supprimer_groupe(DOC, id="g-piscine")
    assert all(g["id"] != "g-piscine" for g in doc["groupes"])
    assert _appareil(doc, "a-filtration")


def test_groupe_premier_membre():
    doc, ident = enregistrer_groupe(
        DOC, STATS, id=None, nom="Nouveau groupe", stat_energie=None, nom_reste="", premier_membre="a-filtration"
    )
    assert _groupe(doc, ident)["membres"] == ["a-filtration"]
    assert _groupe(doc, ident)["nom_reste"] == "Autres"
    assert _groupe(doc, "g-piscine")["membres"] == []


def test_groupe_vide_accepte():
    doc, ident = enregistrer_groupe(
        DOC, STATS, id=None, nom="Vide", stat_energie=None, nom_reste=None, premier_membre=None
    )
    assert _groupe(doc, ident) == {
        "id": ident, "nom": "Vide", "stat_energie": None, "membres": [], "nom_reste": "Autres"
    }


def test_groupe_modifie_garde_ses_membres():
    doc, _ = enregistrer_groupe(
        DOC, STATS, id="g-piscine", nom="Bassin", stat_energie=None, nom_reste=" Reste ", premier_membre=None
    )
    assert _groupe(doc, "g-piscine")["membres"] == ["a-filtration"]
    assert _groupe(doc, "g-piscine")["nom"] == "Bassin"
    assert _groupe(doc, "g-piscine")["nom_reste"] == "Reste"


def test_stat_deja_utilisee_refusee():
    refus = _refus(
        enregistrer_appareil, DOC, STATS, id=None, nom="Autre", stat_energie="sensor.pc_ryzen_energy", groupe=None
    )
    assert refus.champ == "stat_energie"
    assert refus.message == "Cette statistique est déjà utilisée par « PC Ryzen »."


def test_stat_de_groupe_deja_utilisee_refusee():
    refus = _refus(
        enregistrer_appareil, DOC, STATS, id=None, nom="Autre", stat_energie=RYZEN, groupe=None
    )
    assert refus.message == "Cette statistique est déjà utilisée par « Informatique »."


@pytest.mark.parametrize("stat", [ROUGE_HP, f"{ROUGE_HP}_cost"])
def test_stat_d_un_compteur_refusee(stat):
    refus = _refus(enregistrer_appareil, DOC, STATS, id=None, nom="A", stat_energie=stat, groupe=None)
    assert (refus.champ, refus.message) == ("stat_energie", "Cette statistique est un compteur de la maison.")
    refus = _refus(
        enregistrer_groupe, DOC, STATS, id=None, nom="G", stat_energie=stat, nom_reste=None, premier_membre=None
    )
    assert refus.message == "Cette statistique est un compteur de la maison."


def test_stat_pas_energie_refusee():
    refus = _refus(
        enregistrer_appareil, DOC, STATS, id=None, nom="A", stat_energie="sensor.temperature", groupe=None
    )
    assert (refus.champ, refus.message) == (
        "stat_energie",
        "Cette statistique n'est pas une énergie en kWh avec somme.",
    )


def test_modifier_garde_sa_propre_stat():
    doc, ident = enregistrer_appareil(
        DOC, STATS, id="a-ryzen", nom="PC", stat_energie="sensor.pc_ryzen_energy", groupe=None
    )
    assert ident == "a-ryzen"
    assert _appareil(doc, "a-ryzen")["nom"] == "PC"


def test_autre_element_avec_stat_disparue():
    doc = deepcopy(DOC)
    doc["appareils"].append({"id": "a-fantome", "nom": "Fantôme", "stat_energie": "sensor.disparue"})
    nouveau, _ = enregistrer_appareil(doc, STATS, id=None, nom="Lave", stat_energie=LAVE, groupe=None)
    assert len(nouveau["appareils"]) == 5


def _sans(*disparues):
    """Statistiques du recorder privées de `disparues`."""
    return {sid: s for sid, s in STATS.items() if sid not in disparues}


@pytest.mark.parametrize(
    ("chemin", "disparue"),
    [
        ("appareil", "sensor.pc_ryzen_energy"),
        ("groupe", RYZEN),
        ("index", ROUGE_HP),
        ("cout", f"{ROUGE_HP}_cost"),
    ],
)
def test_statistique_inchangee_disparue_ne_bloque_pas(chemin, disparue):
    """Édition : la statistique déjà enregistrée n'est pas recontrôlée."""
    stats = _sans(disparue)
    if chemin == "appareil":
        doc, _ = enregistrer_appareil(
            DOC, stats, id="a-ryzen", nom="PC", stat_energie="sensor.pc_ryzen_energy", groupe=None
        )
        assert _appareil(doc, "a-ryzen")["nom"] == "PC"
    elif chemin == "groupe":
        doc, _ = enregistrer_groupe(
            DOC, stats, id="g-info", nom="Bureau", stat_energie=RYZEN, nom_reste=None, premier_membre=None
        )
        assert _groupe(doc, "g-info")["nom"] == "Bureau"
    else:
        doc, _ = enregistrer_compteur(
            DOC, stats, id="c-rhp", periode="rouge_hc", stat_energie=ROUGE_HP, stat_cout=f"{ROUGE_HP}_cost"
        )
        assert doc["compteurs"] == [
            {"id": "c-rhp", "periode": "rouge_hc", "stat_energie": ROUGE_HP, "stat_cout": f"{ROUGE_HP}_cost"}
        ]


def test_statistique_disparue_controlee_a_la_creation_et_au_changement():
    stats = _sans(LAVE)
    for ident in (None, "a-ryzen"):
        refus = _refus(enregistrer_appareil, DOC, stats, id=ident, nom="A", stat_energie=LAVE, groupe=None)
        assert (refus.champ, refus.message) == (
            "stat_energie",
            "Cette statistique n'est pas une énergie en kWh avec somme.",
        )
    refus = _refus(
        enregistrer_compteur, DOC, STATS, id="c-rhp",
        periode="rouge_hp", stat_energie=ROUGE_HP, stat_cout="sensor.cout_disparu",
    )
    assert refus.champ == "stat_cout"


def test_mesure_vide_refusee():
    """Nouveau compteur ou appareil sans mesure choisie."""
    attendu = ("stat_energie", "Choisissez une mesure.")
    refus = _refus(
        enregistrer_compteur, DOC, STATS, id=None, periode="base", stat_energie="", stat_cout=None
    )
    assert (refus.champ, refus.message) == attendu
    refus = _refus(enregistrer_appareil, DOC, STATS, id=None, nom="A", stat_energie="", groupe=None)
    assert (refus.champ, refus.message) == attendu


@pytest.mark.parametrize("nom", ["", "   "])
def test_nom_vide_ou_espaces(nom):
    refus = _refus(enregistrer_appareil, DOC, STATS, id=None, nom=nom, stat_energie=LAVE, groupe=None)
    assert (refus.champ, refus.message) == ("nom", "Le nom est obligatoire.")
    assert _refus(
        enregistrer_groupe, DOC, STATS, id=None, nom=nom, stat_energie=None, nom_reste=None, premier_membre=None
    ).champ == "nom"


def test_compteur_cree_avec_cout_jumeau_par_defaut():
    doc = {**deepcopy(DOC), "compteurs": []}
    doc, ident = enregistrer_compteur(
        doc, STATS, id=None, periode="rouge_hp", stat_energie=ROUGE_HP, stat_cout=None
    )
    assert doc["compteurs"] == [
        {"id": ident, "periode": "rouge_hp", "stat_energie": ROUGE_HP, "stat_cout": f"{ROUGE_HP}_cost"}
    ]


def test_compteur_sans_jumelle_n_a_pas_de_cout():
    doc, ident = enregistrer_compteur(
        DOC, STATS, id=None, periode="base", stat_energie="sensor.autre_energy", stat_cout=""
    )
    assert doc["compteurs"][-1]["stat_cout"] is None


def test_compteur_modifie_garde_son_index():
    doc, ident = enregistrer_compteur(
        DOC, STATS, id="c-rhp", periode="rouge_hc", stat_energie=ROUGE_HP, stat_cout=None
    )
    assert ident == "c-rhp"
    assert doc["compteurs"][0]["periode"] == "rouge_hc"


def test_compteur_cout_identique_refuse():
    refus = _refus(
        enregistrer_compteur, DOC, STATS, id=None, periode="base", stat_energie="sensor.autre_energy",
        stat_cout="sensor.autre_energy",
    )
    assert (refus.champ, refus.message) == (
        "stat_cout",
        "Cette statistique n'est pas un total de coût en euros (EUR avec somme).",
    )


def test_compteur_cout_usd_refuse():
    refus = _refus(
        enregistrer_compteur, DOC, STATS, id=None, periode="base", stat_energie="sensor.autre_energy",
        stat_cout="sensor.depense_usd",
    )
    assert refus.champ == "stat_cout"


def test_compteur_index_deja_compteur_refuse():
    refus = _refus(
        enregistrer_compteur, DOC, STATS, id=None, periode="base", stat_energie=ROUGE_HP, stat_cout=None
    )
    assert (refus.champ, refus.message) == (
        "stat_energie",
        "Cette statistique est déjà utilisée par « le compteur Rouge HP ».",
    )


@pytest.mark.parametrize(
    ("stat", "nom"), [(ODYSSEY, "Odyssey"), (RYZEN, "Informatique")]
)
def test_compteur_index_deja_appareil_ou_groupe_refuse(stat, nom):
    """La règle « pas d'index partagé » ne dépend pas de l'ordre des écritures."""
    refus = _refus(
        enregistrer_compteur, DOC, STATS, id=None, periode="base", stat_energie=stat, stat_cout=None
    )
    assert (refus.champ, refus.message) == (
        "stat_energie",
        f"Cette statistique est déjà utilisée par « {nom} ».",
    )
    refus = _refus(
        enregistrer_compteur, DOC, STATS, id="c-rhp", periode="rouge_hp", stat_energie=stat, stat_cout=None
    )
    assert refus.champ == "stat_energie"


def test_compteur_index_pas_energie_refuse():
    refus = _refus(
        enregistrer_compteur, DOC, STATS, id=None, periode="base", stat_energie="sensor.temperature", stat_cout=None
    )
    assert refus.message == "Cette statistique n'est pas une énergie en kWh avec somme."


def test_supprimer_compteur():
    doc, ident = supprimer_compteur(DOC, id="c-rhp")
    assert (doc["compteurs"], ident) == ([], "c-rhp")


def test_regler_plafond_nul_refuse():
    refus = _refus(regler, DOC, abonnement_annuel=None, plafond_kwh=0)
    assert (refus.champ, refus.message) == ("plafond_kwh", "Le plafond doit être supérieur à 0.")


def test_regler_abonnement_negatif_refuse():
    refus = _refus(regler, DOC, abonnement_annuel=-1, plafond_kwh=15)
    assert (refus.champ, refus.message) == ("abonnement_annuel", "L'abonnement ne peut pas être négatif.")


@pytest.mark.parametrize("valeur", [float("nan"), float("inf"), float("-inf")])
def test_regler_valeurs_non_finies_refusees(valeur):
    refus = _refus(regler, DOC, abonnement_annuel=None, plafond_kwh=valeur)
    assert (refus.champ, refus.message) == ("plafond_kwh", "Le plafond doit être supérieur à 0.")
    refus = _refus(regler, DOC, abonnement_annuel=valeur, plafond_kwh=15)
    assert (refus.champ, refus.message) == ("abonnement_annuel", "L'abonnement ne peut pas être négatif.")


def test_regler_abonnement_vide_retire_la_cle():
    avec, ident = regler(DOC, abonnement_annuel=120.5, plafond_kwh=20)
    assert (avec["abonnement_annuel"], avec["plafond_kwh"], ident) == (120.5, 20.0, "")
    sans, _ = regler(avec, abonnement_annuel=None, plafond_kwh=20)
    assert "abonnement_annuel" not in sans


def test_masquer_puis_reafficher():
    doc, ident = masquer(DOC, statistic_id="sensor.x", masquee=True)
    assert ident == "sensor.x"
    doc, _ = masquer(doc, statistic_id="sensor.x", masquee=True)
    assert doc["masquees"] == ["sensor.x"]
    doc, _ = masquer(doc, statistic_id="sensor.x", masquee=False)
    assert doc["masquees"] == []
