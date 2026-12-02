"""Constantes de l'extension Energy Cost."""
from __future__ import annotations

DOMAIN = "energy_cost"

# Périodes tarifaires d'un compteur de la maison.
PERIODES = (
    "base",
    "bleu_hc",
    "bleu_hp",
    "blanc_hc",
    "blanc_hp",
    "rouge_hc",
    "rouge_hp",
)

# Options de l'entrée.
CONF_ABONNEMENT = "abonnement_annuel"
CONF_PLAFOND = "plafond_kwh"
PLAFOND_DEFAUT = 15.0

# Sous-entrées.
SOUS_ENTREE_COMPTEUR = "compteur"
SOUS_ENTREE_APPAREIL = "appareil"
SOUS_ENTREE_GROUPE = "groupe"
CONF_STAT_ENERGIE = "stat_energie"
CONF_STAT_COUT = "stat_cout"
CONF_PERIODE = "periode"
CONF_NOM = "nom"
CONF_MEMBRES = "membres"
CONF_NOM_RESTE = "nom_reste"
NOM_RESTE_DEFAUT = "Autres"

# Document de configuration (0.4.0) : clés de premier niveau et identifiants.
DOC_COMPTEURS = "compteurs"
DOC_APPAREILS = "appareils"
DOC_GROUPES = "groupes"
DOC_MASQUEES = "masquees"
CONF_ID = "id"
CLE_AVANT = "avant_0_4"
NOM_NOUVEAU_GROUPE = "Nouveau groupe"

# Titre d'un compteur de la maison selon sa période (donnée enregistrée, en français).
LIBELLES = {
    "base": "Base",
    "bleu_hc": "Bleu HC",
    "bleu_hp": "Bleu HP",
    "blanc_hc": "Blanc HC",
    "blanc_hp": "Blanc HP",
    "rouge_hc": "Rouge HC",
    "rouge_hp": "Rouge HP",
}
