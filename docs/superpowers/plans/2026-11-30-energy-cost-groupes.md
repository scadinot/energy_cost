# Groupes d'appareils (0.2.0) — plan de mise en œuvre

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal :** déclarer des groupes d'appareils (compteur facultatif, membres, reste) pour que chaque énergie ne soit comptée qu'une fois, et les afficher en lignes dépliables.

**Architecture :** un type de sous-entrée `groupe` donne des `Groupe` au calcul pur (`calcul.py`). Le jour calcule chaque groupe heure par heure (total, reste) et ne met au bilan que le premier niveau ; le mois additionne. Les commandes WebSocket renvoient une liste plate enrichie de `type` et `groupe`, que le panneau replie.

**Tech Stack :** intégration HA (Python 3.13, sous-entrées de configuration, recorder), panneau JS sans dépendance, pytest + banc Node.

**Spec :** `docs/superpowers/specs/2026-11-30-energy-cost-groupes-design.md`

## Global Constraints

- Calcul pur : `calcul.py` n'importe rien de Home Assistant.
- Deux niveaux seulement : un groupe ne contient que des sous-entrées `appareil`.
- Un appareil appartient au plus à un groupe ; un compteur sert à un seul appareil ou groupe.
- Pas de migration : `VERSION` de l'entrée reste 1 ; les entrées 0.1.x se chargent sans changement.
- Reste : `id = "<id du groupe>:reste"`, nom par défaut « Autres », jamais négatif.
- Version 0.2.0 (`manifest.json`, `test_manifest.py`, CHANGELOG).
- Textes et docs en français ; `strings.json` et `translations/en.json` en anglais, `translations/fr.json` en français, mêmes clés, sans HTML.
- Tests : `wsl.exe -d Ubuntu -- bash -c 'cd "/mnt/d/sources/Home Assistant/HA Integration/energy_cost" && ~/venvs/energy_management/bin/python -m pytest tests -q -p no:cacheprovider'` (abrégé `PYTEST` ci-dessous ; ajouter le chemin d'un test pour n'en lancer qu'un).
- Livraison par PR vers `main` (branche `claude/groupes`), relecture Copilot en français, CI verte ; jamais de push sur `main`.

## Review Focus

1. Compteur de groupe dont une heure est un saut écarté : l'heure vaut 0 pour le compteur, le groupe vaut alors Σm, le saut figure dans `sauts` (Tâche 1, `test_saut_sur_compteur_de_groupe`).
2. Groupe à compteur mesuré dont aucun membre n'est mesuré ce jour-là : groupe = compteur, reste = compteur, membres « sans mesure » sous le groupe (Tâche 1, `test_groupe_membres_muets`).
3. Membre supprimé (identifiant orphelin) et groupe sans compteur ni membre restant : chargement sans erreur, groupe ignoré (Tâche 3, `test_groupes_orphelins`).
4. Groupes et appareils au-delà de l'import réseau : « Hors réseau » calculé sur le premier niveau seulement, sans compter un membre deux fois (Tâche 1, `test_hors_reseau_premier_niveau`).
5. État déplié gardé quand on change de jour ou de mois (Tâche 5, `test_deplie_garde_au_changement_de_jour`).

---

### Tâche 1 : groupes dans le calcul du jour

**Files :**
- Modify : `custom_components/energy_cost/calcul.py` (`Appareil`, `_nettoyer_tout`, `_ligne_heure`, `_derniere`, `calculer_jour`)
- Test : `tests/test_calcul_groupes.py` (nouveau)

**Interfaces :**
- Produces :
  - `@dataclass(frozen=True) class Groupe: id: str; nom: str; stat_energie: str | None; membres: tuple[str, ...]; nom_reste: str = "Autres"`
  - `calculer_jour(..., limite, groupes: list[Groupe] | tuple[Groupe, ...] = ())` — nouveau paramètre en dernier, tous les appels existants restent valides.
  - Chaque élément de `resultat["appareils"]` gagne `type` (`"appareil" | "groupe" | "reste"`) et `groupe` (`str | None`). Les heures (`heures[].appareils`) contiennent groupes, membres et restes sous les mêmes `id`.
  - `trier_elements(elements: list[dict]) -> list[dict]` : premier niveau trié par la clé 0.1.x `(sans_mesure, eur is None, -eur, -kwh)`, chaque groupe suivi de ses membres (même clé) puis de son reste. Réutilisé par la Tâche 2.

Règles (spec § 5.1–5.2) : membres mesurés = au moins une ligne dans la journée (règle 0.1.x) ; compteur de groupe nettoyé comme un appareil (`nettoyer`, sauts ajoutés à `sauts`). Compteur mesuré : `G = max(M, Σm)`, `R = max(M − Σm, 0)` ; sinon `G = Σm` et pas d'élément reste. Groupe sans compteur mesuré et sans membre mesuré : `sans_mesure`, `derniere_mesure` = la plus récente parmi compteur et membres. Bilan et parts sur le premier niveau ; parts des membres et restes sur le même dénominateur. `_derniere` prend désormais un `stat_energie: str` au lieu d'un `Appareil`.

Jeu d'essai : réutiliser `donnees.py` (26/11) ; groupe `INFO = Groupe("info", "Informatique", RYZEN, ("odyssey",), "PC Ryzen")` avec un membre `Appareil("odyssey", "Odyssey", "sensor.shelly_plug_8_energy")` dont la série est fabriquée dans le test (ex. 0,05 kWh/h de 8 h à 20 h, 0 sinon).

- [ ] **Étape 1 : écrire les tests qui échouent**

```python
def test_groupe_avec_compteur():
    r = _jour_groupes()  # APPAREILS sans Ryzen + Odyssey, groupes=(INFO,)
    info, odyssey, reste = _el(r, "info"), _el(r, "odyssey"), _el(r, "info:reste")
    assert info["type"] == "groupe" and info["groupe"] is None
    assert odyssey["groupe"] == "info" and reste["type"] == "reste"
    assert reste["nom"] == "PC Ryzen"
    assert info["kwh"] == pytest.approx(odyssey["kwh"] + reste["kwh"])
    assert info["kwh"] == pytest.approx(sum(APPAREILS_KWH[RYZEN]))  # Odyssey < Ryzen chaque heure

def test_reste_jamais_negatif():  # Odyssey > Ryzen sur une heure
    # à cette heure : reste 0, groupe = Odyssey ; total groupe = Σ max(M, m)

def test_groupe_sans_compteur():  # Groupe("piscine", "Piscine", None, (a, b))
    # total = a + b, aucun élément "piscine:reste"

def test_compteur_de_groupe_muet():  # stat du groupe sans aucune ligne ce jour-là
    # total = Σm, pas de reste

def test_groupe_membres_muets():  # compteur mesuré, membres sans ligne
    # total = reste = compteur ; membres sans_mesure=True, groupe="info"

def test_groupe_sans_aucune_mesure():
    # sans_mesure=True, derniere_mesure = la plus récente de mesure.derniere (compteur, membres)

def test_saut_sur_compteur_de_groupe():  # M = 40 kWh sur une heure, plafond 15
    # l'heure : groupe = Σm ; r["sauts"] contient la stat du groupe

def test_bilan_compte_chaque_energie_une_fois():
    # non_mesure.kwh == maison.kwh − Σ éléments de premier niveau (groupe=None, type != "reste")
    # et égal au non mesuré 0.1.x calculé avec Ryzen seul comme appareil (Odyssey retiré)

def test_parts_membres_additives():
    assert odyssey["part"] + reste["part"] == pytest.approx(info["part"])

def test_hors_reseau_premier_niveau():  # maison à 0 kWh, groupe et membre mesurés
    # hors_reseau.kwh == total du groupe (le membre n'est pas ajouté une 2e fois)

def test_ordre_groupe_puis_membres():
    ids = [a["id"] for a in r["appareils"]]
    assert ids.index("odyssey") == ids.index("info") + 1
    assert ids.index("info:reste") == ids.index("odyssey") + 1

def test_sans_groupe_inchange():
    # calculer_jour sans groupes : chaque élément type="appareil", groupe=None, valeurs 0.1.x
```

- [ ] **Étape 2 : lancer, constater l'échec**

Run : `PYTEST tests/test_calcul_groupes.py`
Expected : FAIL à l'import (`Groupe` n'existe pas).

- [ ] **Étape 3 : implémenter dans `calcul.py`** — `Groupe`, `trier_elements`, le paramètre `groupes`, le calcul horaire des groupes dans `_ligne_heure` (qui reçoit les groupes et les séries de leurs compteurs), les totaux du jour.

- [ ] **Étape 4 : lancer la suite**

Run : `PYTEST`
Expected : tout passe (101 anciens + nouveaux).

- [ ] **Étape 5 : commit**

```bash
git add custom_components/energy_cost/calcul.py tests/test_calcul_groupes.py
git commit -m "feat: groupes d'appareils dans le calcul du jour"
```

### Tâche 2 : groupes dans le mois

**Files :**
- Modify : `custom_components/energy_cost/calcul.py` (`calculer_mois`)
- Test : `tests/test_calcul_groupes.py`

**Interfaces :**
- Consumes : `type`, `groupe` des éléments du jour ; `trier_elements` (Tâche 1).
- Produces : `calculer_mois(...)["appareils"]` porte `type` et `groupe` ; ordre par `trier_elements`. `jours[].appareils` contient groupes, membres, restes.

- [ ] **Étape 1 : tests qui échouent**

```python
def test_mois_groupes():
    # deux jours calculés avec INFO, puis calculer_mois
    info = _el(m, "info")
    assert info["type"] == "groupe"
    assert info["kwh"] == pytest.approx(j1_info["kwh"] + j2_info["kwh"])
    assert _el(m, "info:reste")["groupe"] == "info"

def test_mois_reste_absent_un_jour():
    # jour 1 compteur mesuré (reste présent), jour 2 compteur muet (pas de reste) :
    # reste du mois = reste du jour 1, sans_mesure False ; ordre groupe → membres → reste
```

- [ ] **Étape 2 :** `PYTEST tests/test_calcul_groupes.py` → FAIL (`KeyError: 'type'` ou ordre).
- [ ] **Étape 3 :** `calculer_mois` recopie `type` et `groupe` dans le cumul et trie avec `trier_elements`.
- [ ] **Étape 4 :** `PYTEST` → tout passe.
- [ ] **Étape 5 : commit** `feat: groupes d'appareils dans le mois`

### Tâche 3 : lecture de la configuration et des statistiques

**Files :**
- Modify : `custom_components/energy_cost/const.py`, `__init__.py` (`EnergyCostData`), `sources.py` (`lire_mesure`), `websocket.py` (`_jours`)
- Test : `tests/test_groupes_chargement.py` (nouveau), `tests/test_sources.py`, `tests/test_websocket.py`

**Interfaces :**
- Produces :
  - `const.py` : `SOUS_ENTREE_GROUPE = "groupe"`, `CONF_MEMBRES = "membres"`, `CONF_NOM_RESTE = "nom_reste"`, `NOM_RESTE_DEFAUT = "Autres"`.
  - `EnergyCostData.groupes: list[Groupe]` (défaut `[]`), rempli par `depuis_entree` : membres inconnus ou non `appareil` retirés ; groupe ignoré s'il n'a ni compteur ni membre restant ; `stat_energie` vide → `None`.
  - `lire_mesure(hass, compteurs, appareils, debut, fin, groupes=())` lit aussi les compteurs de groupes, et leur `derniere` quand ils sont muets.
  - `_jours` passe `data.groupes` à `lire_mesure` et à `calculer_jour`.

- [ ] **Étape 1 : tests qui échouent**

```python
def test_groupes_lus_depuis_l_entree():  # MockConfigEntry avec appareil "odyssey" + sous-entrée groupe
    data = EnergyCostData.depuis_entree(entree)
    assert data.groupes == [Groupe(<id>, "Informatique", "sensor.ryzen_energy", (<id odyssey>,), "PC Ryzen")]

def test_groupes_orphelins():
    # membre supprimé → retiré ; groupe sans compteur dont tous les membres ont disparu → absent

def test_entree_0_1_sans_groupe():  # aucune sous-entrée groupe
    assert EnergyCostData.depuis_entree(entree).groupes == []
```

`tests/test_sources.py` : `test_derniere_mesure_compteur_de_groupe_muet` (même forme que `test_derniere_mesure_appareil_muet`). `tests/test_websocket.py` : ajouter une sous-entrée groupe à `_sous_entrees()` dans un test dédié `test_day_avec_groupe` qui vérifie un élément `type == "groupe"` dans `energy_cost/day`.

- [ ] **Étape 2 :** `PYTEST tests/test_groupes_chargement.py tests/test_sources.py tests/test_websocket.py` → FAIL.
- [ ] **Étape 3 :** implémenter les constantes, `depuis_entree`, `lire_mesure`, `_jours`.
- [ ] **Étape 4 :** `PYTEST` → tout passe.
- [ ] **Étape 5 : commit** `feat: lecture des groupes et de leurs compteurs`

### Tâche 4 : formulaire « Groupe »

**Files :**
- Modify : `custom_components/energy_cost/config_flow.py` (nouveau `GroupeSubentryFlow`, `async_get_supported_subentry_types`, `AppareilSubentryFlow._formulaire`), `strings.json`, `translations/en.json`, `translations/fr.json`
- Test : `tests/test_config_flow.py`

**Interfaces :**
- Consumes : constantes de la Tâche 3.
- Produces : sous-entrée `groupe`, données `{nom, stat_energie (absent ou str), membres: list[str], nom_reste}` ; titre = nom.

Formulaire (étapes `user` et `reconfigure`) : `nom` (TextSelector, requis), `stat_energie` (StatisticSelector, facultatif), `membres` (SelectSelector multiple, options = sous-entrées `appareil` qui ne sont membres d'aucun autre groupe, libellé = titre), `nom_reste` (TextSelector, facultatif ; vide → « Autres »). Erreurs : `deja_configure` (compteur déjà utilisé par un appareil ou un autre groupe), `pas_energie`, `aucun_membre` (liste vide), `deja_membre` (membre pris entre-temps par un autre groupe). L'appareil refuse un compteur de groupe (`deja_configure`). Description de l'étape appareil (fr) : « Un compteur qui en englobe d'autres se déclare comme groupe. » ; (en) « A meter that includes other appliances belongs in a group. »

- [ ] **Étape 1 : tests qui échouent**

```python
async def test_ajout_groupe(hass, entree):  # entree avec deux appareils
    # résultat CREATE_ENTRY ; data == {"nom": "Informatique", "stat_energie": "sensor.ryzen_energy",
    #                                  "membres": [<id>], "nom_reste": "PC Ryzen"}

async def test_groupe_sans_compteur_nom_reste_par_defaut(hass, entree):
    # pas de stat_energie dans data ; nom_reste == "Autres"

async def test_groupe_compteur_d_appareil_refuse(hass, entree):  # errors == {"stat_energie": "deja_configure"}
async def test_groupe_sans_membre_refuse(hass, entree):         # errors == {"membres": "aucun_membre"}
async def test_membre_d_un_autre_groupe_absent_des_choix(hass, entree):
async def test_appareil_compteur_de_groupe_refuse(hass, entree):
async def test_reconfigurer_groupe_garde_ses_membres(hass, entree):
```

- [ ] **Étape 2 :** `PYTEST tests/test_config_flow.py` → FAIL.
- [ ] **Étape 3 :** implémenter le flux et les trois fichiers de textes (section `config_subentries.groupe`).
- [ ] **Étape 4 :** `PYTEST` → tout passe, `test_traductions` compris.
- [ ] **Étape 5 : commit** `feat: formulaire de groupe d'appareils`

### Tâche 5 : panneau

**Files :**
- Modify : `custom_components/energy_cost/frontend/energy_cost_panel.js`, `tests/panel_harness.js` si un clic doit être simulé
- Test : `tests/test_panel_js.py`

**Interfaces :**
- Consumes : `type`, `groupe`, ids de reste (Tâches 1–2).

Comportement (spec § 7) :
- graphique et détail d'une heure : segments du premier niveau seulement (`groupe == null`), puis « Non mesuré » ;
- couleurs (`_couleursAppareils`) attribuées au premier niveau ; couleur des membres au choix du constructeur ;
- tableaux jour et mois : ligne de groupe avec un `<button aria-expanded>` ; membres et reste rendus sous lui, masqués tant que le groupe est replié ; ensemble `this._ouverts` (ids de groupes), conservé quand on change de jour, de mois ou d'écran ;
- sélecteur du mois : groupes, puis leurs membres et reste, décalés (préfixe « — » ou `optgroup`) ;
- note du jour : « Chaque heure est comptée au prix de sa période. « Non mesuré », c'est la maison moins les appareils et groupes mesurés, chaque groupe compté une fois. »

Données de rendu : ajouter dans la fixture `rendu` un jour `"groupes"` calculé avec `INFO` (comme la Tâche 1) ; régénérer `tests/fixtures/mois_2026_11.json` n'est pas nécessaire, ajouter plutôt un mois fabriqué par `calculer_mois` sur deux jours avec groupes.

- [ ] **Étape 1 : tests qui échouent**

```python
def test_groupe_replie_par_defaut(rendu):
    t = _texte(rendu["groupes"]["html"])
    assert re.search(r"Informatique \d+,\d\d \d+,\d\d \d+ %", t)
    assert 'aria-expanded="false"' in rendu["groupes"]["html"]
    assert "PC Ryzen" not in _texte_visible(rendu["groupes"]["html"])  # membres masqués

def test_groupe_deplie(rendu):          # après clic simulé sur le chevron
    # "Odyssey" et "PC Ryzen" visibles, aria-expanded="true"

def test_graphique_premier_niveau(rendu):
    # aucun segment pour "odyssey" ni "info:reste" ; un segment "info"

def test_deplie_garde_au_changement_de_jour(rendu):
    # déplié, jour suivant puis retour : toujours déplié

def test_selecteur_mois_membres(rendu):
    # options : "Informatique" puis "Odyssey" et "PC Ryzen" décalés

def test_note_non_mesure_groupes(rendu):
    assert "chaque groupe compté une fois" in _texte(rendu["groupes"]["html"])
```

`_texte_visible` : à ajouter au test, retire les éléments `hidden` avant d'extraire le texte (ou le banc renvoie le `innerText` simulé).

- [ ] **Étape 2 :** `PYTEST tests/test_panel_js.py` → FAIL.
- [ ] **Étape 3 :** implémenter dans le panneau (et le banc si besoin du clic).
- [ ] **Étape 4 :** `PYTEST` → tout passe ; contrôle visuel du panneau servi par le banc ou dans HA après installation.
- [ ] **Étape 5 : commit** `feat: groupes dépliables dans le panneau`

### Tâche 6 : version 0.2.0 et documentation

**Files :**
- Modify : `custom_components/energy_cost/manifest.json` (`"version": "0.2.0"`), `tests/test_manifest.py`, `CHANGELOG.md`, `README.md`, `ROADMAP.md`

- [ ] **Étape 1 :** `test_manifest` attend `"0.2.0"` → `PYTEST tests/test_manifest.py` FAIL.
- [ ] **Étape 2 :** passer la version à 0.2.0 ; CHANGELOG « 0.2.0 » (groupes d'appareils, plus de double comptage) ; README : retirer l'avertissement sur les sous-compteurs comptés deux fois, décrire « Ajouter un groupe » avec l'exemple Informatique ; ROADMAP : groupes faits.
- [ ] **Étape 3 :** `PYTEST` → tout passe.
- [ ] **Étape 4 : commit** `chore: version 0.2.0, groupes documentés`

Ensuite : relecture finale de la branche, push de `claude/groupes`, PR vers `main` (corps en français), relecture Copilot, CI verte ; après fusion, tag `v0.2.0` et release ; mise en œuvre chez l'utilisateur selon le § 8 de la spec, sur son accord.
