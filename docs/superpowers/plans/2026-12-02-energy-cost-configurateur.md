# Configurateur dans le panneau — plan de mise en œuvre

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Faire de l'écran Configuration du panneau le seul endroit où l'on configure Energy Cost (maquette B, glisser-déposer), la configuration passant des sous-entrées HA à un document dans `entry.options`.

**Architecture:** Un module pur `document.py` lit et construit le document ; un module pur `regles.py` applique chaque modification avec les contrôles. `__init__.py` migre l'entrée (version 1 → 2) et charge le document ; l'assistant d'installation écrit directement la version 2 ; sous-entrées et options disparaissent de la page HA. De nouvelles commandes WebSocket (admin) appliquent `regles.py`, écrivent le document, remplacent `runtime_data` et renvoient la configuration. Le panneau réécrit son écran Configuration en colonnes avec glisser-déposer et fiches.

**Tech Stack:** Python 3.13, Home Assistant 2026.10 (config entries, recorder, websocket_api), pytest + pytest-homeassistant-custom-component ; Web Component JS sans dépendance, banc d'essai Node (`tests/panel_harness.js`).

**Spec:** `docs/superpowers/specs/2026-12-02-energy-cost-configurateur-design.md`

## Global Constraints

- Tout le texte visible, les messages d'erreur, la documentation, les commits et la PR sont en français ; les identifiants techniques restent tels quels.
- Ne jamais renommer une entité HA (l'extension n'en crée aucune ; n'en ajoutez pas).
- Les identifiants existants (`subentry_id`) deviennent les `id` du document, inchangés.
- Document dans `entry.options` : clés `abonnement_annuel` (facultative), `plafond_kwh`, `compteurs`, `appareils`, `groupes`, `masquees` (forme exacte : spec § « Document dans `entry.options` »).
- Copie de l'ancienne forme : `entry.data["avant_0_4"] = {"sous_entrees": [{"type", "id", "titre", "donnees"}], "options": {...}}`.
- Groupe vide (sans compteur ni membre) : gardé dans le document, affiché par `energy_cost/config`, ignoré par le calcul.
- Commandes d'écriture : `@websocket_api.require_admin` ; succès `send_result({"config": …, "id": …})` ; refus métier `send_result({"erreur": {"champ": str | None, "message": str}})`, rien d'écrit.
- Après une écriture : `entry.runtime_data` **remplacé** par un nouvel `EnergyCostData` (cache vide) ; jamais d'`async_reload`.
- Nom d'une mesure : `friendly_name` de l'état HA, sinon `name` de la statistique, sinon l'identifiant.
- Version 0.4.0. Commits terminés par `Co-Authored-By: Claude Opus 5.5 <noreply@anthropic.com>`.
- Tests (toute la suite) : `wsl.exe -d Ubuntu -- bash -c 'cd "/mnt/d/sources/Home Assistant/HA Integration/energy_cost" && ~/venvs/energy_management/bin/python -m pytest tests -q -p no:cacheprovider'` ; une partie : remplacer `tests` par le fichier ou `fichier::test`. Ci-dessous `PYTEST <cible>` désigne cette commande.
- Patcher les fichiers existants par ancres (script Python qui vérifie `count == 1`) plutôt que de les réécrire de tête ; contrôler au `git diff` que seules les lignes voulues bougent.

## Review Focus

1. **Deux écritures rapprochées** (deux onglets, deux glisser-déposer rapides) : aucune n'écrase l'autre. Test `test_deux_ecritures_simultanees` (tâche 6).
2. **Supprimer le dernier membre d'un groupe sans compteur** : le groupe reste affiché (colonne vide), les écrans Jour et Mois ne plantent pas. Tests `test_supprimer_dernier_membre_garde_le_groupe` (tâche 2), `test_jour_avec_groupe_vide` (tâche 3).
3. **Une statistique du document a disparu du recorder** (prise retirée) : on peut toujours modifier les autres éléments ; seule la ligne modifiée est contrôlée. Test `test_autre_element_avec_stat_disparue` (tâche 2).
4. **Noms piégés** (espaces seuls, `<script>`, guillemets) : nom vide refusé, nom espacé nettoyé, HTML échappé dans les colonnes et les fiches. Tests `test_nom_vide_ou_espaces` (tâche 2), `test_config_noms_echappes_colonnes` (tâche 7).
5. **Écran Jour ouvert juste après un ajout** : le nouvel appareil y apparaît (cache vidé). Test `test_jour_apres_ecriture` (tâche 6).

---

### Task 1: Le document (`document.py`) et son chargement

**Files:**
- Create: `custom_components/energy_cost/document.py`
- Modify: `custom_components/energy_cost/const.py`, `custom_components/energy_cost/calcul.py` (classe `Compteur`), `custom_components/energy_cost/__init__.py` (`EnergyCostData`)
- Test: `tests/test_document.py` (nouveau) ; réécrire `tests/test_groupes_chargement.py` sur le document

**Interfaces:**
- Produces (`const.py`) : `DOC_COMPTEURS = "compteurs"`, `DOC_APPAREILS = "appareils"`, `DOC_GROUPES = "groupes"`, `DOC_MASQUEES = "masquees"`, `CONF_ID = "id"`, `CLE_AVANT = "avant_0_4"`, `NOM_NOUVEAU_GROUPE = "Nouveau groupe"`.
- Produces (`calcul.py`) : `Compteur` gagne un dernier champ `id: str = ""` (les appels positionnels existants restent valides).
- Produces (`document.py`) :
  ```python
  def document_vide() -> dict                     # plafond 15.0, listes vides, pas d'abonnement
  def depuis_sous_entrees(sous_entrees: Iterable[tuple[str, str, str, Mapping]], options: Mapping) -> tuple[dict, dict]
      # (type, id, titre, donnees) → (document, copie avant_0_4) ; membres orphelins retirés
  @dataclass(frozen=True)
  class Lecture:
      compteurs: list[Compteur]; appareils: list[Appareil]
      groupes: list[Groupe]          # pour le calcul : membres connus, groupes vides exclus
      groupes_vides: list[Groupe]    # sans compteur ni membre connu, pour l'affichage
      plafond: float; abonnement_annuel: float | None
  def lire(document: Mapping) -> Lecture
  ```
- Produces (`__init__.py`) : `EnergyCostData` gagne `groupes_vides: list[Groupe]` et `document: dict` (copie profonde de `entry.options`) ; `EnergyCostData.depuis_entree(entry)` passe par `lire(entry.options)`.

- [ ] **Step 1: Écrire les tests** (`tests/test_document.py`)

```python
def test_depuis_sous_entrees():
    doc, copie = depuis_sous_entrees(
        [("compteur", "c1", "Rouge HP", {"stat_energie": ROUGE_HP, "stat_cout": f"{ROUGE_HP}_cost", "periode": "rouge_hp"}),
         ("appareil", "a1", "PC Ryzen", {"nom": "PC Ryzen", "stat_energie": "sensor.shelly_plug_9_energy"}),
         ("groupe", "g1", "Informatique", {"nom": "Informatique", "stat_energie": "sensor.ryzen_energy", "membres": ["a1", "disparu"], "nom_reste": "Autres"}),
         ("groupe", "g2", "Vide", {"nom": "Vide", "stat_energie": None, "membres": ["disparu"]})],
        {"abonnement_annuel": 245.0},
    )
    assert doc == {
        "abonnement_annuel": 245.0, "plafond_kwh": 15.0,
        "compteurs": [{"id": "c1", "periode": "rouge_hp", "stat_energie": ROUGE_HP, "stat_cout": f"{ROUGE_HP}_cost"}],
        "appareils": [{"id": "a1", "nom": "PC Ryzen", "stat_energie": "sensor.shelly_plug_9_energy"}],
        "groupes": [{"id": "g1", "nom": "Informatique", "stat_energie": "sensor.ryzen_energy", "membres": ["a1"], "nom_reste": "Autres"},
                    {"id": "g2", "nom": "Vide", "stat_energie": None, "membres": [], "nom_reste": "Autres"}],
        "masquees": [],
    }
    assert copie["options"] == {"abonnement_annuel": 245.0}
    assert copie["sous_entrees"][0] == {"type": "compteur", "id": "c1", "titre": "Rouge HP",
                                        "donnees": {"stat_energie": ROUGE_HP, "stat_cout": f"{ROUGE_HP}_cost", "periode": "rouge_hp"}}

def test_lire_groupe_vide_separe():
    lu = lire({**document_vide(), "groupes": [{"id": "g2", "nom": "Vide", "stat_energie": None, "membres": [], "nom_reste": "Autres"}]})
    assert lu.groupes == [] and [g.id for g in lu.groupes_vides] == ["g2"]

def test_lire_compteur_garde_son_id_et_cout_vide():
    lu = lire({**document_vide(), "compteurs": [{"id": "c1", "periode": "base", "stat_energie": "s.base", "stat_cout": None}]})
    assert lu.compteurs == [Compteur("s.base", None, "base", "c1")]

def test_lire_membre_orphelin_ignore():  # groupe avec compteur : gardé pour le calcul, membres connus seulement
    ...
```
`tests/test_groupes_chargement.py` : mêmes cas qu'aujourd'hui (groupes lus, groupe sans compteur ni nom de reste → « Autres », orphelins, entrée sans groupe), écrits avec `MockConfigEntry(options=<document>, version=2)` au lieu de sous-entrées ; le groupe vide va dans `groupes_vides`.

- [ ] **Step 2: `PYTEST tests/test_document.py tests/test_groupes_chargement.py`** → échec (import).
- [ ] **Step 3: Implémenter** `document.py`, les constantes, `Compteur.id`, `EnergyCostData` (le reste de `__init__.py` ne change pas dans cette tâche). `stat_cout` vide (`""`) devient `None` à la lecture.
- [ ] **Step 4: `PYTEST tests/test_document.py tests/test_groupes_chargement.py`** → tous passés. Les autres fichiers peuvent échouer tant que les tâches 3 à 5 ne sont pas faites (fixtures à sous-entrées) : noter lesquels.
- [ ] **Step 5: commit** `feat: document de configuration et sa lecture`.

### Task 2: Les règles d'écriture (`regles.py`)

**Files:**
- Create: `custom_components/energy_cost/regles.py`
- Modify: `custom_components/energy_cost/config_flow.py` (importe `est_energie`, `est_cout`, `lire_statistiques`, `SUFFIXE_COUT` depuis `regles.py` au lieu de les définir)
- Test: `tests/test_regles.py`

**Interfaces:**
- Consumes: constantes de la tâche 1.
- Produces:
  ```python
  SUFFIXE_COUT = "_cost"
  class Refus(Exception):
      def __init__(self, champ: str | None, message: str): ...
  async def lire_statistiques(hass) -> dict[str, dict]       # ex-_statistiques du config_flow
  def est_energie(ligne: dict | None) -> bool
  def est_cout(ligne: dict | None) -> bool
  # Chaque opération reçoit le document (non modifié), renvoie (nouveau_document, id_concerné) ou lève Refus.
  def enregistrer_appareil(doc, stats, *, id: str | None, nom: str, stat_energie: str, groupe: str | None) -> tuple[dict, str]
  def supprimer_appareil(doc, *, id: str) -> tuple[dict, str]
  def enregistrer_groupe(doc, stats, *, id: str | None, nom: str, stat_energie: str | None, nom_reste: str | None, premier_membre: str | None) -> tuple[dict, str]
  def supprimer_groupe(doc, *, id: str) -> tuple[dict, str]
  def deplacer(doc, *, appareil: str, groupe: str | None) -> tuple[dict, str]
  def enregistrer_compteur(doc, stats, *, id: str | None, periode: str, stat_energie: str, stat_cout: str | None) -> tuple[dict, str]
  def supprimer_compteur(doc, *, id: str) -> tuple[dict, str]
  def regler(doc, *, abonnement_annuel: float | None, plafond_kwh: float) -> tuple[dict, str]   # id renvoyé : ""
  def masquer(doc, *, statistic_id: str, masquee: bool) -> tuple[dict, str]                    # id renvoyé : statistic_id
  ```
  Nouveaux identifiants : `homeassistant.util.ulid.ulid_now()`. Noms : `strip()` ; `nom_reste` vide → « Autres ». `stat_cout` absent ou vide → jumelle `<index>_cost` si `est_cout`, sinon `None`.

Messages (texte exact, `champ` entre parenthèses) :
- (`nom`) « Le nom est obligatoire. »
- (`stat_energie`) « Cette statistique n'est pas une énergie en kWh avec somme. »
- (`stat_energie`) « Cette statistique est déjà utilisée par « {nom} ». » — `{nom}` = nom de l'appareil ou du groupe, ou « le compteur {Période} »
- (`stat_energie`) « Cette statistique est un compteur de la maison. » (appareil ou groupe qui reprend l'index ou le coût d'un compteur)
- (`stat_cout`) « Cette statistique n'est pas un total de coût en euros (EUR avec somme). » (aussi quand coût = index)
- (`plafond_kwh`) « Le plafond doit être supérieur à 0. »
- (`abonnement_annuel`) « L'abonnement ne peut pas être négatif. »
- (`None`) « Élément introuvable : la configuration a peut-être changé ailleurs. » (identifiant inconnu, y compris `groupe`, `premier_membre`, `appareil`)

- [ ] **Step 1: Écrire les tests** (`STATS` comme dans `tests/test_config_flow.py` ; un document de départ avec un compteur Rouge HP, deux appareils seuls « PC Ryzen » et « Odyssey », un groupe « Informatique » avec compteur `sensor.ryzen_energy` et sans membre, un groupe « Piscine » sans compteur avec un membre « Filtration »).

```python
def test_appareil_cree_seul(): doc, ident = enregistrer_appareil(DOC, STATS, id=None, nom=" Lave-linge ", stat_energie=LAVE, groupe=None)
    # → appareil {"id": ident, "nom": "Lave-linge", ...} ajouté ; aucun groupe ne le contient ; DOC inchangé
def test_appareil_cree_dans_un_groupe()         # groupe="g-info" → membres == [ident]
def test_appareil_change_de_groupe_par_la_fiche() # id existant, groupe autre → retiré de l'ancien, ajouté au nouveau
def test_deplacer_vers_seuls()                  # groupe=None → retiré de tous les groupes
def test_deplacer_groupe_inconnu_refuse()       # Refus(None, "Élément introuvable : …")
def test_supprimer_appareil_le_retire_du_groupe()
def test_supprimer_dernier_membre_garde_le_groupe()   # Review Focus 2 : « Piscine » reste, membres == []
def test_supprimer_groupe_libere_les_membres()  # les membres restent dans "appareils"
def test_groupe_premier_membre()                # nom="Nouveau groupe", premier_membre=odyssey → retiré d'ailleurs, membres == [odyssey]
def test_groupe_vide_accepte()                  # sans compteur, sans premier membre : accepté
def test_stat_deja_utilisee_refusee()           # message cite « PC Ryzen »
def test_stat_d_un_compteur_refusee()           # appareil sur ROUGE_HP ou f"{ROUGE_HP}_cost" → « …est un compteur de la maison. »
def test_stat_pas_energie_refusee()             # "sensor.temperature"
def test_modifier_garde_sa_propre_stat()        # réenregistrer PC Ryzen avec sa stat : accepté
def test_autre_element_avec_stat_disparue()     # Review Focus 3 : document avec un appareil dont la stat n'est plus dans STATS ; enregistrer un autre appareil → accepté
def test_nom_vide_ou_espaces()                  # Review Focus 4 : "" et "   " → Refus("nom", "Le nom est obligatoire.")
def test_compteur_cout_jumeau_par_defaut()      # stat_cout=None → f"{ROUGE_HP}_cost"
def test_compteur_cout_identique_refuse() / test_compteur_cout_usd_refuse()   # "sensor.depense_usd"
def test_compteur_index_deja_compteur_refuse()
def test_regler_plafond_nul_refuse() / test_regler_abonnement_negatif_refuse() / test_regler_abonnement_vide_retire_la_cle()
def test_masquer_puis_reafficher()              # pas de doublon dans "masquees"
```
- [ ] **Step 2: `PYTEST tests/test_regles.py`** → échec (import).
- [ ] **Step 3: Implémenter `regles.py`** (copie profonde du document en entrée ; ne contrôler que l'élément modifié) et brancher `config_flow.py` sur les fonctions déplacées.
- [ ] **Step 4: `PYTEST tests/test_regles.py tests/test_config_flow.py`** → `test_regles` passe ; `test_config_flow` ne régresse pas par rapport à la tâche 1.
- [ ] **Step 5: commit** `feat: règles d'écriture de la configuration`.

### Task 3: Migration, chargement par le document, plus de rechargement

**Files:**
- Modify: `custom_components/energy_cost/__init__.py`, `custom_components/energy_cost/config_flow.py` (`VERSION = 2` seulement ; le reste en tâche 4)
- Create: `tests/test_migration.py`, `tests/fixtures/entree_0_3.json`
- Modify: `tests/test_websocket.py` (fixture `entree` et `test_day_avec_groupe` en document version 2)

**Interfaces:**
- Consumes: `depuis_sous_entrees`, `lire`, `CLE_AVANT` (tâche 1).
- Produces: `async_migrate_entry(hass, entry) -> bool` ; `async_setup_entry` retire les sous-entrées restantes (`hass.config_entries.async_remove_subentry`) d'une entrée en version 2, sans écouteur de mise à jour ; `def remplacer_donnees(entry) -> EnergyCostData` (nouvel objet depuis `entry.options`, affecté à `entry.runtime_data` et renvoyé).

- [ ] **Step 1: Écrire les tests** (`tests/test_migration.py`)
  - `test_migration_0_3` : `MockConfigEntry(version=1, options={"abonnement_annuel": 245.0, "plafond_kwh": 15.0}, subentries_data=[…compteur, appareil, groupe…])` ; après `async_setup` : `entry.version == 2`, `entry.subentries == {}`, `entry.options` == document attendu (identifiants = anciens `subentry_id`), `entry.data["avant_0_4"]["sous_entrees"]` contient les 3 lignes, `entry.state is ConfigEntryState.LOADED`.
  - `test_migration_groupe_devenu_vide_garde` : groupe sans compteur dont le seul membre a disparu → présent dans `options["groupes"]` avec `membres == []`.
  - `test_nettoyage_sous_entrees_restantes` : entrée **version 2** avec un document et une sous-entrée « appareil » restante → après setup, plus de sous-entrée, document inchangé.
  - `test_migration_entree_reelle` : `tests/fixtures/entree_0_3.json` (déjà commité avec ce plan : `{"options": {}, "sous_entrees": [{"type", "id", "titre", "donnees"} × 30]}`, l'entrée réelle relevée le 02/12/2026) est chargé en `MockConfigEntry(version=1, subentries_data=[ConfigSubentryData(subentry_id=…, subentry_type=…, title=…, data=…, unique_id=None) …])` ; après migration : 7 compteurs, 21 appareils, groupes « Informatique » (2 membres) et « Piscine » (7 membres), mêmes identifiants, `abonnement_annuel` absent, `plafond_kwh == 15`.
  - `test_pas_de_rechargement_a_la_mise_a_jour` : après `hass.config_entries.async_update_entry(entry, options=…)`, `entry.runtime_data` est le même objet qu'avant (aucun `async_reload`) ; puis `remplacer_donnees(entry)` donne un **nouvel** objet au cache vide qui lit le nouveau document.
  - `tests/test_websocket.py` : `entree` devient `MockConfigEntry(version=2, options={**document des compteurs PERIODE_DE et de « Ryzen », "abonnement_annuel": 365.0})` ; `test_cache_vide_apres_changement` vérifie désormais le cache vidé via `remplacer_donnees`. Ajouter `test_jour_avec_groupe_vide` : un groupe vide dans le document → `energy_cost/day` répond sans erreur et sans ce groupe.
- [ ] **Step 2: `PYTEST tests/test_migration.py tests/test_websocket.py`** → échecs attendus (migration absente).
- [ ] **Step 3: Implémenter** : `async_migrate_entry` (spec § Migration, étapes 1 à 4 ; version > 2 → `False`) ; `async_setup_entry` (nettoyage, `remplacer_donnees`, plus d'`add_update_listener`) ; `_async_update_listener` supprimé.
- [ ] **Step 4: `PYTEST tests/test_migration.py tests/test_websocket.py tests/test_document.py tests/test_groupes_chargement.py`** → tous passés.
- [ ] **Step 5: commit** `feat: migration des sous-entrées vers le document (version 2)`.

### Task 4: Page HA vidée, assistant en version 2

**Files:**
- Modify: `custom_components/energy_cost/config_flow.py`, `strings.json`, `translations/en.json`, `translations/fr.json`
- Modify: `tests/test_config_flow.py`

**Interfaces:**
- Consumes: `document_vide` (tâche 1), `lire_statistiques`, `est_energie`, `est_cout`, `SUFFIXE_COUT` (tâche 2).
- Produces: l'assistant crée l'entrée avec `options = document` (compteurs choisis, ids `ulid_now()`, `stat_cout` = jumelle) et `version == 2`. Plus de `async_get_supported_subentry_types`, d'`async_get_options_flow`, ni des classes `CompteurSubentryFlow`, `AppareilSubentryFlow`, `GroupeSubentryFlow`, `EnergyCostOptionsFlow`.

- [ ] **Step 1: Réécrire `tests/test_config_flow.py`** : garder `test_creation_avec_compteurs_proposes` (asserter `result["result"].options["compteurs"]` : périodes devinées, `stat_cout` jumelle, ids non vides ; `result["result"].version == 2` ; `subentries == {}`), `test_creation_sans_compteur_propose` (document vide), `test_une_seule_entree`. Supprimer les tests de sous-entrées et d'options (leurs règles sont couvertes par `tests/test_regles.py`). Ajouter `test_pas_d_options_ni_sous_entrees` : `EnergyCostConfigFlow.async_supports_options_flow(entree) is False` et `async_get_supported_subentry_types(entree) == {}`.
- [ ] **Step 2: `PYTEST tests/test_config_flow.py`** → échec.
- [ ] **Step 3: Implémenter.** Textes : retirer les sections `config_subentries` et `options` des trois fichiers ; description de l'étape `user` :
  - fr : « Ces statistiques d'énergie ont une statistique de coût jumelle (même identifiant suivi de `_cost`). Chaque ligne cochée devient un compteur de la maison. Ensuite, tout se règle dans le panneau Energy Cost, écran Configuration. »
  - en : « These energy statistics have a matching cost statistic (same id followed by `_cost`). Each ticked line becomes a house meter. Everything else is set up afterwards in the Energy Cost panel, Configuration screen. »
- [ ] **Step 4: `PYTEST tests/test_config_flow.py tests/test_traductions.py`** → tous passés.
- [ ] **Step 5: commit** `feat: page HA réduite à l'entrée, assistant en version 2`.

### Task 5: `energy_cost/config` étendue (ids, groupes vides, mesures à suivre)

**Files:**
- Modify: `custom_components/energy_cost/configuration.py`, `custom_components/energy_cost/websocket.py` (`async_configuration`)
- Test: `tests/test_configuration.py`, `tests/test_websocket.py`

**Interfaces:**
- Consumes: `EnergyCostData.groupes_vides`, `EnergyCostData.document` (tâche 1), `lire_statistiques`, `est_energie` (tâche 2).
- Produces:
  ```python
  def mesures_a_suivre(stats: dict[str, dict], document: Mapping, noms: Mapping[str, str | None]) -> tuple[list[dict], list[dict]]
      # (a_suivre, masquees), chacune [{"statistic_id", "nom"}] triée par nom (même tri que _cle_nom)
  def decrire_configuration(..., maintenant, *, groupes_vides: list[Groupe] = (), a_suivre: list[dict] = (), masquees: list[dict] = ()) -> dict
      # compteurs gagnent "id" ; groupes vides fusionnés dans "groupes" (tri par nom, membres [], derniere None) ;
      # réponse gagne "a_suivre" et "masquees"
  ```
  Dans `async_configuration` : `noms` = `friendly_name` de `hass.states.get(sid)`, sinon `stats[sid]["name"]`, sinon `None` (alors le nom est l'identifiant).

- [ ] **Step 1: Écrire les tests**
  - `test_mesures_a_suivre` : exclut les stats d'énergie utilisées (compteurs, appareils, groupes, groupes vides compris), les coûts (non énergie), les masquées ; `nom` = `noms[sid]` ou l'identifiant ; trié sans accents ; les masquées sortent dans la seconde liste avec leur nom.
  - `test_groupe_vide_decrit` : `decrire_configuration(..., groupes_vides=[Groupe("g2", "Vide", None, (), "Autres")])` → entrée `{"id": "g2", "nom": "Vide", "stat_energie": None, "nom_reste": "Autres", "derniere": None, "membres": []}` à sa place alphabétique.
  - `test_compteur_avec_id` ; `tests/test_websocket.py::test_config` : `rep["result"]["a_suivre"]` contient `{"statistic_id": "sensor.shelly_plug_10_energy", "nom": "Shelly_Plug_10 Énergie"}` quand l'état `sensor.shelly_plug_10_energy` a ce `friendly_name` (le poser avec `hass.states.async_set`) et que `lire_statistiques` est remplacé par une liste qui la contient.
- [ ] **Step 2: `PYTEST tests/test_configuration.py tests/test_websocket.py`** → échec.
- [ ] **Step 3: Implémenter.**
- [ ] **Step 4: `PYTEST tests/test_configuration.py tests/test_websocket.py tests/test_panel_js.py`** → tous passés (le panneau ignore les nouveaux champs pour l'instant).
- [ ] **Step 5: commit** `feat: configuration décrite avec groupes vides et mesures à suivre`.

### Task 6: Commandes d'écriture

**Files:**
- Create: `custom_components/energy_cost/ecriture.py` (commandes WebSocket d'écriture)
- Modify: `custom_components/energy_cost/websocket.py` (`async_enregistrer` enregistre aussi les commandes de `ecriture.py`)
- Test: `tests/test_ecriture.py`

**Interfaces:**
- Consumes: opérations de `regles.py` (tâche 2), `remplacer_donnees` (tâche 3), `async_configuration` (tâche 5).
- Produces: commandes et schémas (tous `require_admin` + `async_response`) :

| `type` | schéma (hors `type`) | opération |
|---|---|---|
| `energy_cost/appareil/enregistrer` | `Optional id: str`, `Required nom: str`, `Required stat_energie: str`, `Required groupe: vol.Any(str, None)` | `enregistrer_appareil` |
| `energy_cost/appareil/supprimer` | `Required id: str` | `supprimer_appareil` |
| `energy_cost/groupe/enregistrer` | `Optional id: str`, `Required nom: str`, `Optional stat_energie: vol.Any(str, None)`, `Optional nom_reste: vol.Any(str, None)`, `Optional premier_membre: str` | `enregistrer_groupe` |
| `energy_cost/groupe/supprimer` | `Required id: str` | `supprimer_groupe` |
| `energy_cost/deplacer` | `Required appareil: str`, `Required groupe: vol.Any(str, None)` | `deplacer` |
| `energy_cost/compteur/enregistrer` | `Optional id: str`, `Required periode: vol.In(PERIODES)`, `Required stat_energie: str`, `Optional stat_cout: vol.Any(str, None)` | `enregistrer_compteur` |
| `energy_cost/compteur/supprimer` | `Required id: str` | `supprimer_compteur` |
| `energy_cost/reglages` | `Optional abonnement_annuel: vol.Any(None, vol.Coerce(float))`, `Required plafond_kwh: vol.Coerce(float)` | `regler` |
| `energy_cost/masquer` | `Required statistic_id: str`, `Required masquee: bool` | `masquer` |

  Déroulé commun (une fonction `_ecrire(hass, connection, msg, operation)`) : entrée chargée sinon `send_error(not_loaded)` ; **d'abord** `stats = await lire_statistiques(hass)` (sauf pour les opérations sans stats) ; **puis, sans `await`** : relire `entry.options`, appliquer l'opération, `async_update_entry(entry, options=nouveau)`, `remplacer_donnees(entry)` ; ensuite `config = await async_configuration(hass, entry.runtime_data)` et `send_result({"config": config, "id": ident})`. `Refus` → `send_result({"erreur": {"champ": r.champ, "message": r.message}})`, document inchangé.

- [ ] **Step 1: Écrire les tests** (`tests/test_ecriture.py`, fixture d'entrée version 2 comme en tâche 3, `lire_statistiques` remplacé)
  - `test_ajout_appareil` : réponse `result["id"]` non vide, `result["config"]["appareils"]` le contient, `entry.options["appareils"]` aussi.
  - `test_refus_n_ecrit_rien` : stat déjà utilisée → `result == {"erreur": {"champ": "stat_energie", "message": "Cette statistique est déjà utilisée par « Ryzen »."}}`, `entry.options` inchangé.
  - `test_non_admin_refuse` : client `hass_ws_client(hass, hass_read_only_access_token)` → `success is False`, `error.code == "unauthorized"`.
  - `test_deplacer_et_supprimer_groupe` : créer un groupe avec `premier_membre`, déplacer, supprimer → membres redevenus seuls.
  - `test_deux_ecritures_simultanees` (Review Focus 1) : `asyncio.gather` de deux `appareil/enregistrer` sur deux clients → les deux appareils sont dans `entry.options`.
  - `test_jour_apres_ecriture` (Review Focus 5) : `energy_cost/day` d'un jour passé (mis en cache), ajout d'un appareil, nouveau `energy_cost/day` → l'appareil figure dans `appareils` de la réponse (le recorder simulé renvoie sa série).
  - `test_runtime_data_remplace` : l'objet `entry.runtime_data` après écriture n'est pas celui d'avant ; le panneau n'est pas retiré (`"energy-cost" in hass.data["frontend_panels"]`).
- [ ] **Step 2: `PYTEST tests/test_ecriture.py`** → échec.
- [ ] **Step 3: Implémenter `ecriture.py`.**
- [ ] **Step 4: `PYTEST tests`** → toute la suite passe (le panneau n'est pas encore modifié).
- [ ] **Step 5: commit** `feat: commandes d'écriture de la configuration`.

### Task 7: Panneau — écran Configuration en colonnes (affichage)

**Files:**
- Modify: `custom_components/energy_cost/frontend/energy_cost_panel.js` (réécriture de `_rendreConfig` et de l'en-tête de l'écran ; même fichier, pas de nouveau module)
- Modify: `tests/panel_harness.js` (option `admin` d'`ouvrir`), `tests/test_panel_js.py`

**Interfaces:**
- Consumes: réponse de `energy_cost/config` étendue (tâche 5).
- Produces (balisage que la tâche 8 utilise) :
  - colonne : `<section class="colonne" data-depot="seuls|<id groupe>|nouveau">` ; titre de groupe : `<button data-action="fiche-groupe" data-valeur="<id>">` ;
  - carte d'appareil : `<button class="carte-app" data-action="fiche-appareil" data-valeur="<id>" data-glisser="appareil:<id>" draggable="true">` (sans `draggable` ni `data-action` hors admin ; sans `draggable` en mode étroit) ;
  - mesure à suivre : `<div class="mesure" data-glisser="mesure:<statistic_id>" draggable="true">` avec boutons `data-action="suivre"` et `data-action="masquer"` (`data-valeur` = statistic_id) ; « Voir les N autres » `data-action="tout-a-suivre"` ; « Voir les masquées » `data-action="voir-masquees"`, puis boutons `data-action="reafficher"` ;
  - carte Maison : `<button data-action="maison" aria-expanded>` ; dépliée, chaque compteur `data-action="fiche-compteur"`, `data-action="nouveau-compteur"`, ligne abonnement/plafond `data-action="fiche-reglages"` ;
  - `+ Nouveau groupe` : `data-action="nouveau-groupe"`.
  - `_estAdmin()` = `!!(hass.user && hass.user.is_admin)`.

- [ ] **Step 1: Tests** (`tests/test_panel_js.py`, données `config` construites par `decrire_configuration` avec un groupe vide, deux `a_suivre` dont un nom `<b>&"`, une masquée)
  - `test_config_colonnes` : colonnes dans l'ordre « Appareils seuls », groupes alphabétiques (groupe vide compris, sans carte), « Nouveau groupe » ; pastilles de mêmes couleurs que les écrans Jour et Mois.
  - `test_config_bandeau_a_suivre` : quatre mesures au plus, « Voir les N autres » si plus ; absent quand `a_suivre` et `masquees` sont vides.
  - `test_config_lecture_seule` : sans `user.is_admin` → aucun `draggable`, aucun `data-action="suivre|fiche-appareil|nouveau-groupe|nouveau-compteur"`, pas de bandeau.
  - `test_config_maison_repliee_puis_ouverte` : compteurs absents, puis présents après clic `maison`.
  - `test_config_noms_echappes_colonnes` (Review Focus 4) : `<b>` n'apparaît pas brut.
  - `test_config_sans_lien_parametres` : plus de `/config/integrations/integration/energy_cost`.
- [ ] **Step 2: `PYTEST tests/test_panel_js.py`** → échec.
- [ ] **Step 3: Implémenter** (style de la maquette B ; colonnes en `grid` `repeat(auto-fill, minmax(240px, 1fr))` ; en largeur étroite, une colonne).
- [ ] **Step 4: `PYTEST tests/test_panel_js.py`** → tous passés.
- [ ] **Step 5: commit** `feat: écran Configuration en colonnes`.

### Task 8: Panneau — glisser-déposer, fiches et écritures

**Files:**
- Modify: `custom_components/energy_cost/frontend/energy_cost_panel.js`, `tests/panel_harness.js`, `tests/test_panel_js.py`

**Interfaces:**
- Consumes: balisage de la tâche 7, commandes de la tâche 6.
- Produces (panneau) :
  - `async _ecrire(msg) -> {config?, id?, erreur?}` : `callWS(msg)` ; en succès `this._config = r.config` et redessine ;
  - `async _deposer(source: string, depot: string)` : `source` = `appareil:<id>` ou `mesure:<sid>` ; `depot` = `seuls`, id de groupe ou `nouveau`. Même colonne → rien. Appareil → `energy_cost/deplacer` ; vers `nouveau` → `energy_cost/groupe/enregistrer {nom: "Nouveau groupe", premier_membre}` puis fiche du groupe créé (`r.id`). Mesure → `energy_cost/appareil/enregistrer {nom: <nom de la mesure>, stat_energie, groupe}` ; vers `nouveau` → création de l'appareil puis du groupe avec `premier_membre` = id de l'appareil. Pendant l'appel : configuration déplacée localement, carte marquée `class="en-cours"` ; erreur → configuration précédente rétablie et message dans `<p class="erreur" role="alert">`.
  - écouteurs `dragstart` (`dataTransfer.setData('text/plain', data-glisser)`), `dragover` (`preventDefault` au-dessus d'un `[data-depot]`), `drop` → `_deposer` ;
  - fiche : `this._fiche = {type: 'appareil'|'groupe'|'compteur'|'reglages', id: string|null, valeurs: {}, erreur: null|{champ, message}, confirmer: false}`, dessinée en `<div role="dialog" aria-modal="true" aria-labelledby>` ; champs `data-action="champ" data-valeur="<clé>"` (événement `change`) ; boutons `fiche-enregistrer`, `fiche-supprimer` (premier clic → `confirmer: true` et texte de confirmation ; second clic `fiche-confirmer`), `fiche-fermer` (et touche Échap). Erreur affichée sous le champ `erreur.champ` (en tête si `null`).
  - choix de mesure dans une fiche : `<select>` avec la mesure actuelle, les `a_suivre` et les `masquees` ; choix de groupe : « Aucun (appareil seul) » (`""` → `null`) puis les groupes.
  - texte de confirmation de suppression d'un groupe : « Supprimer le groupe « {nom} » ? Ses appareils redeviennent des appareils seuls. »
- Produces (banc d'essai) : `ouvrir(reponse, {admin: true})` pose `hass.user = {is_admin: true}` ; `deposer(el, source, depot)` appelle les écouteurs `drop` avec `{preventDefault() {}, dataTransfer: {getData: () => source}, target: {closest: (sel) => sel === '[data-depot]' ? {dataset: {depot}} : null}}` ; `saisir(el, cle, valeur)` appelle les écouteurs `change` avec `dataset {action: 'champ', valeur: cle}` et `value: valeur`.

- [ ] **Step 1: Tests** (`callWS` simulé qui renvoie `{config, id}` ou `{erreur}` selon le scénario)
  - `test_depot_appareil_vers_groupe` : appel `{type: "energy_cost/deplacer", appareil: "nuc", groupe: "info"}` ; HTML final = réponse.
  - `test_depot_meme_colonne_sans_appel`.
  - `test_depot_mesure_vers_nouveau_groupe` : deux appels dans l'ordre (`appareil/enregistrer` avec `groupe: null`, puis `groupe/enregistrer` avec `premier_membre` = id renvoyé) et fiche du groupe ouverte.
  - `test_depot_refuse_retablit` : réponse `{erreur: {champ: null, message: "Élément introuvable : …"}}` → carte revenue dans sa colonne, message affiché en `role="alert"`.
  - `test_suivre_et_masquer` : `suivre` → `appareil/enregistrer {nom: "Shelly_Plug_10 Énergie", stat_energie, groupe: null}` ; `masquer` → `{type: "energy_cost/masquer", statistic_id, masquee: true}`.
  - `test_fiche_appareil_enregistrer` : `fiche-appareil` puis `saisir(nom)` + `saisir(groupe, "")` puis `fiche-enregistrer` → appel avec `id`, `nom`, `stat_energie`, `groupe: null` ; fiche fermée.
  - `test_fiche_erreur_sous_le_champ` : réponse `{erreur: {champ: "stat_energie", …}}` → fiche ouverte, message près du champ.
  - `test_fiche_groupe_supprimer_confirme` : deux clics, texte de confirmation exact, puis `energy_cost/groupe/supprimer`.
  - `test_fiche_compteur_et_reglages` : `nouveau-compteur` → `compteur/enregistrer` sans `id` ; `fiche-reglages` → `energy_cost/reglages {abonnement_annuel: 245, plafond_kwh: 15}` (abonnement vide → `null`).
  - `test_fiche_noms_echappes` (Review Focus 4).
- [ ] **Step 2: `PYTEST tests/test_panel_js.py`** → échec.
- [ ] **Step 3: Implémenter.**
- [ ] **Step 4: `PYTEST tests`** → toute la suite passe.
- [ ] **Step 5: commit** `feat: glisser-déposer et fiches dans l'écran Configuration`.

### Task 9: Documentation et version 0.4.0

**Files:**
- Modify: `custom_components/energy_cost/manifest.json` (`"version": "0.4.0"`), `tests/test_manifest.py`, `README.md` (section Configuration réécrite), `CHANGELOG.md`

- [ ] **Step 1:** `tests/test_manifest.py` attend `0.4.0` ; `PYTEST tests/test_manifest.py` → échec.
- [ ] **Step 2:** manifeste ; README : configuration dans le panneau (Nouvelles mesures, colonnes, glisser-déposer, fiches, téléphone, lecture seule hors administrateur), page Paramètres réduite à l'entrée, **avertissement : faire une sauvegarde HA avant de passer en 0.4.0 ; revenir en 0.3.x demande de restaurer cette sauvegarde**. CHANGELOG `## [0.4.0] - <date>` : Ajouté / Modifié / Retiré (sous-entrées, options, lien « Modifier dans Paramètres ») / Migration.
- [ ] **Step 3: `PYTEST tests`** → toute la suite passe.
- [ ] **Step 4: commit** `docs: configurateur dans le panneau, version 0.4.0`.

### Après le plan (hors tâches)

PR vers `main` (relecture Copilot en français, CI verte), fusion, `gh release create v0.4.0 --notes-file` (notes tirées du CHANGELOG), **sauvegarde HA**, mise à jour HACS, redémarrage. Contrôles dans HA : migration faite (entrée version 2, page Paramètres sans sous-entrées ni « Configurer »), écran Configuration identique en contenu à la 0.3.2, total de novembre toujours 192,12 €, un déplacement par glisser-déposer pris en compte sans que le panneau se recharge.
