"""Document de configuration : construction depuis les sous-entrées et lecture."""
from __future__ import annotations

from custom_components.energy_cost.calcul import Compteur, Groupe
from custom_components.energy_cost.const import PLAFOND_DEFAUT
from custom_components.energy_cost.document import depuis_sous_entrees, document_vide, lire

ROUGE_HP = "sensor.linky_rouge_hp"


def test_depuis_sous_entrees():
    doc, copie = depuis_sous_entrees(
        [
            ("compteur", "c1", "Rouge HP", {"stat_energie": ROUGE_HP, "stat_cout": f"{ROUGE_HP}_cost", "periode": "rouge_hp"}),
            ("appareil", "a1", "PC Ryzen", {"nom": "PC Ryzen", "stat_energie": "sensor.shelly_plug_9_energy"}),
            ("groupe", "g1", "Informatique", {"nom": "Informatique", "stat_energie": "sensor.ryzen_energy", "membres": ["a1", "disparu"], "nom_reste": "Autres"}),
            ("groupe", "g2", "Vide", {"nom": "Vide", "stat_energie": None, "membres": ["disparu"]}),
        ],
        {"abonnement_annuel": 245.0},
    )
    assert doc == {
        "abonnement_annuel": 245.0,
        "plafond_kwh": 15.0,
        "compteurs": [{"id": "c1", "periode": "rouge_hp", "stat_energie": ROUGE_HP, "stat_cout": f"{ROUGE_HP}_cost"}],
        "appareils": [{"id": "a1", "nom": "PC Ryzen", "stat_energie": "sensor.shelly_plug_9_energy"}],
        "groupes": [
            {"id": "g1", "nom": "Informatique", "stat_energie": "sensor.ryzen_energy", "membres": ["a1"], "nom_reste": "Autres"},
            {"id": "g2", "nom": "Vide", "stat_energie": None, "membres": [], "nom_reste": "Autres"},
        ],
        "masquees": [],
    }
    assert copie["options"] == {"abonnement_annuel": 245.0}
    assert copie["sous_entrees"][0] == {
        "type": "compteur",
        "id": "c1",
        "titre": "Rouge HP",
        "donnees": {"stat_energie": ROUGE_HP, "stat_cout": f"{ROUGE_HP}_cost", "periode": "rouge_hp"},
    }


def test_depuis_sous_entrees_cout_vide_devient_none():
    doc, copie = depuis_sous_entrees(
        [
            ("compteur", "c1", "Base", {"stat_energie": "s.base", "stat_cout": "", "periode": "base"}),
            ("compteur", "c2", "Bleu HC", {"stat_energie": "s.bleu_hc", "periode": "bleu_hc"}),
        ],
        {},
    )
    assert [c["stat_cout"] for c in doc["compteurs"]] == [None, None]
    assert copie["sous_entrees"][0]["donnees"]["stat_cout"] == ""


def test_document_vide():
    doc = document_vide()
    assert doc["plafond_kwh"] == 15.0 and "abonnement_annuel" not in doc
    assert doc["compteurs"] == doc["appareils"] == doc["groupes"] == doc["masquees"] == []


def test_lire_groupe_vide_separe():
    lu = lire({**document_vide(), "groupes": [{"id": "g2", "nom": "Vide", "stat_energie": None, "membres": [], "nom_reste": "Autres"}]})
    assert lu.groupes == [] and [g.id for g in lu.groupes_vides] == ["g2"]


def test_lire_compteur_garde_son_id_et_cout_vide():
    lu = lire({**document_vide(), "compteurs": [{"id": "c1", "periode": "base", "stat_energie": "s.base", "stat_cout": None}]})
    assert lu.compteurs == [Compteur("s.base", None, "base", "c1")]
    lu = lire({**document_vide(), "compteurs": [{"id": "c2", "periode": "base", "stat_energie": "s.base", "stat_cout": ""}]})
    assert lu.compteurs[0].stat_cout is None


def test_lire_membre_orphelin_ignore():
    lu = lire(
        {
            **document_vide(),
            "appareils": [{"id": "a1", "nom": "A", "stat_energie": "s.a"}],
            "groupes": [
                {"id": "g1", "nom": "G", "stat_energie": "s.g", "membres": ["a1", "disparu"], "nom_reste": "R"},
                {"id": "g2", "nom": "H", "stat_energie": None, "membres": ["disparu"], "nom_reste": ""},
            ],
        }
    )
    assert lu.groupes == [Groupe("g1", "G", "s.g", ("a1",), "R")]
    assert lu.groupes_vides == [Groupe("g2", "H", None, (), "Autres")]


def test_lire_plafond_et_abonnement():
    lu = lire({**document_vide(), "plafond_kwh": 20, "abonnement_annuel": 245.0})
    assert lu.plafond == 20.0 and lu.abonnement_annuel == 245.0
    assert lire(document_vide()).abonnement_annuel is None


def test_lire_plafond_et_abonnement_nuls():
    """Plafond nul ou absent : valeur par défaut, sans lever ; abonnement nul : None."""
    lu = lire({**document_vide(), "plafond_kwh": None, "abonnement_annuel": None})
    assert (lu.plafond, lu.abonnement_annuel) == (PLAFOND_DEFAUT, None)
    sans = {k: v for k, v in document_vide().items() if k != "plafond_kwh"}
    assert lire(sans).plafond == PLAFOND_DEFAUT
