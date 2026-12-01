# Écran « Configuration » — plan de mise en œuvre

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Ajouter au panneau Energy Cost un troisième écran, « Configuration », qui affiche en arborescence les compteurs, les groupes et les appareils utilisés par le calcul, avec la statistique, le prix et l'état de chaque mesure.

**Architecture:** Une fonction pure `decrire_configuration` (nouveau module `configuration.py`) construit la réponse à partir de la configuration chargée, des dernières lignes horaires et des prix de référence. Une nouvelle commande WebSocket `energy_cost/config` lit ces données dans le recorder et appelle la fonction. Le panneau ajoute un onglet qui interroge la commande et décide de l'état (à jour / muet / jamais mesuré).

**Tech Stack:** Python 3.13, Home Assistant (recorder, websocket_api), pytest + pytest-homeassistant-custom-component ; Web Component JS sans dépendance, banc d'essai Node.

**Spec:** `docs/superpowers/specs/2026-12-01-energy-cost-vue-configuration-design.md`

## Global Constraints

- Tout le texte visible et la documentation sont en français.
- Lecture seule : aucune écriture dans HA, pas d'entité nouvelle, pas de cache.
- L'écran montre ce que le calcul utilise (`EnergyCostData`) : ni membres orphelins, ni groupes ignorés.
- Seuil « à jour » : `derniere` ≥ `reference` − 3 h. `reference` = la plus récente fin de ligne horaire des compteurs de la maison (`derniere_heure_compilee`).
- Prix : celui du dernier jour, parmi les 60 précédents, où la période a servi (`lire_references`), avec sa date.
- Lien de modification : `/config/integrations/integration/energy_cost`.
- Version 0.3.0. Commits terminés par `Co-Authored-By: Claude Opus 5.5 <noreply@anthropic.com>`.
- Tests : `wsl.exe -d Ubuntu -- bash -c 'cd "/mnt/d/sources/Home Assistant/HA Integration/energy_cost" && ~/venvs/energy_management/bin/python -m pytest tests -q -p no:cacheprovider'`.

## Review Focus

1. Statistique inconnue du recorder (capteur supprimé) → « jamais mesuré », pas d'erreur. Test : `test_lire_dernieres_statistique_inconnue` (tâche 2).
2. Aucune ligne pour la maison (`reference` = `None`) → aucune pastille d'état, pas de « muet » partout. Test : `test_config_sans_reference` (tâche 4).
3. Date « muet depuis » affichée dans le fuseau de HA, pas en UTC (une ligne finie à 23 h UTC est le lendemain à Paris). Test : `test_config_muet_fuseau` (tâche 4).
4. Noms avec `<`, `&` ou guillemets → échappés. Test : `test_config_noms_echappes` (tâche 4).
5. Abonnement absent → « non renseigné » ; groupe sans compteur → phrase dédiée sans ligne de reste. Tests : `test_config_sans_abonnement`, `test_config_groupe_sans_compteur` (tâche 4).

---

### Task 1: `decrire_configuration`, fonction pure

**Files:**
- Create: `custom_components/energy_cost/configuration.py`
- Test: `tests/test_configuration.py`

**Interfaces:**
- Consumes: `Compteur`, `Appareil`, `Groupe` (`calcul.py`), `PERIODES` (`const.py`), `PrixReference` = `dict[str, tuple[float, date]]`.
- Produces:
  ```python
  def decrire_configuration(
      compteurs: list[Compteur], appareils: list[Appareil], groupes: list[Groupe],
      plafond: float, abonnement_annuel: float | None,
      dernieres: dict[str, datetime | None], reference: datetime | None,
      prix: PrixReference,
  ) -> dict
  ```
  Forme de la réponse : celle de la spec § « Commande WebSocket ». Dates en `isoformat()` ou `None` ; `prix_date` en `AAAA-MM-JJ`. Une statistique absente de `dernieres` vaut `None`.

- [ ] **Step 1: Écrire les tests**

```python
REF = datetime(2026, 12, 1, 10, tzinfo=timezone.utc)

def test_compteurs_dans_l_ordre_des_periodes():
    r = decrire_configuration(
        [Compteur("s.hp", "s.hp_cost", "bleu_hp"), Compteur("s.hc", "s.hc_cost", "bleu_hc")],
        [], [], 15.0, 245.0, {"s.hp": REF, "s.hc": REF}, REF,
        {"bleu_hp": (0.1494, date(2026, 11, 30))},
    )
    assert [c["periode"] for c in r["compteurs"]] == ["bleu_hc", "bleu_hp"]
    assert r["compteurs"][1] == {
        "periode": "bleu_hp", "stat_energie": "s.hp", "stat_cout": "s.hp_cost",
        "prix": 0.1494, "prix_date": "2026-11-30", "derniere": REF.isoformat(),
    }
    assert r["compteurs"][0]["prix"] is None and r["compteurs"][0]["prix_date"] is None
    assert (r["reference"], r["plafond_kwh"], r["abonnement_annuel"]) == (REF.isoformat(), 15.0, 245.0)

def test_groupes_et_appareils_seuls():
    odyssey = Appareil("o", "Écran Samsung Odyssey", "s.o")
    ryzen = Appareil("r", "PC Ryzen", "s.r")
    congel = Appareil("c", "Congélateur", "s.c")
    info = Groupe("g", "Informatique", "s.g", ("r", "o"), "Autres")
    r = decrire_configuration([], [odyssey, ryzen, congel], [info], 15.0, None,
                              {"s.o": REF, "s.g": None}, None, {})
    assert r["appareils"] == [{"id": "c", "nom": "Congélateur", "stat_energie": "s.c", "derniere": None}]
    g = r["groupes"][0]
    assert (g["id"], g["nom"], g["stat_energie"], g["nom_reste"], g["derniere"]) == ("g", "Informatique", "s.g", "Autres", None)
    # membres triés par nom, accents ignorés : « Écran » avant « PC »
    assert [m["id"] for m in g["membres"]] == ["o", "r"]
    assert g["membres"][0]["derniere"] == REF.isoformat()
    assert r["reference"] is None

def test_tri_par_nom_sans_accents():
    a = [Appareil("1", "Lave-linge", "s.1"), Appareil("2", "Écran", "s.2"), Appareil("3", "congélateur", "s.3")]
    r = decrire_configuration([], a, [], 15.0, None, {}, None, {})
    assert [x["nom"] for x in r["appareils"]] == ["congélateur", "Écran", "Lave-linge"]

def test_groupe_sans_compteur():
    g = Groupe("p", "Piscine", None, ("f",), "Autres")
    r = decrire_configuration([], [Appareil("f", "Filtration", "s.f")], [g], 15.0, None, {}, None, {})
    assert r["groupes"][0]["stat_energie"] is None and r["groupes"][0]["derniere"] is None
```

- [ ] **Step 2: Lancer, voir échouer** (`ModuleNotFoundError: configuration`).
- [ ] **Step 3: Écrire `configuration.py`.** Tri des noms : clé `(unicodedata.normalize("NFKD", nom) sans combinants, casefold, id)`. Groupes triés par la même clé, puis appareils seuls (ceux qu'aucun groupe ne contient).
- [ ] **Step 4: Lancer, voir passer.**
- [ ] **Step 5: Commit** `feat: description de la configuration (fonction pure)`.

### Task 2: `lire_dernieres` dans `sources.py`

**Files:**
- Modify: `custom_components/energy_cost/sources.py`
- Test: `tests/test_sources.py`

**Interfaces:**
- Produces: `async def lire_dernieres(hass: HomeAssistant, stats: Iterable[str]) -> dict[str, datetime | None]` : pour chaque statistique (sans doublon), fin de sa dernière ligne horaire (`_fin(_derniere_ligne(...))`), `None` si aucune.

- [ ] **Step 1: Tests**, dans le style de `test_derniere_mesure_appareil_muet` (statistiques importées dans le recorder de test) :
  - `test_lire_dernieres` : deux statistiques, l'une avec dernière ligne à 2026-06-12 08:00 UTC → fin 09:00 UTC.
  - `test_lire_dernieres_statistique_inconnue` : `"sensor.inexistant"` → `None`.
- [ ] **Step 2: Voir échouer** (`ImportError`).
- [ ] **Step 3: Implémenter.**
- [ ] **Step 4: Voir passer.**
- [ ] **Step 5: Commit** `feat: lecture des dernières mesures`.

### Task 3: commande WebSocket `energy_cost/config`

**Files:**
- Modify: `custom_components/energy_cost/websocket.py`
- Test: `tests/test_websocket.py`

**Interfaces:**
- Consumes: `decrire_configuration` (tâche 1), `lire_dernieres` (tâche 2), `derniere_heure_compilee`, `lire_references`.
- Produces: `async def async_configuration(hass, data: EnergyCostData) -> dict` ; commande `{"type": "energy_cost/config"}` enregistrée dans `async_enregistrer` ; erreur `not_loaded` comme les autres commandes.
  - `dernieres` porte sur les statistiques des compteurs, des appareils et des compteurs de groupe.
  - `prix = await lire_references(hass, data.compteurs, dt_util.now())`.

- [ ] **Step 1: Tests** (`lire_dernieres`, `lire_references`, `derniere_heure_compilee` remplacés par `AsyncMock` dans `W`) :
  - `test_config` : réponse par `hass_ws_client` ; `reference` = valeur du mock en ISO, `compteurs` triés par période, l'appareil Ryzen présent dans `appareils`, `prix` repris du mock de `lire_references`.
  - `test_config_non_charge` : entrée déchargée → erreur `not_loaded`.
- [ ] **Step 2: Voir échouer** (`unknown_command`).
- [ ] **Step 3: Implémenter** `async_configuration`, `ws_configuration`, enregistrement.
- [ ] **Step 4: Voir passer**, suite complète verte.
- [ ] **Step 5: Commit** `feat: commande WebSocket energy_cost/config`.

### Task 4: onglet « Configuration » du panneau

**Files:**
- Modify: `custom_components/energy_cost/frontend/energy_cost_panel.js`
- Modify: `tests/panel_harness.js`, `tests/test_panel_js.py`

**Interfaces:**
- Consumes: la réponse de `energy_cost/config` (tâche 3).
- Produces (JS) :
  - `etatMesure(derniere: string|null, reference: string|null) -> 'ok'|'muet'|'jamais'|null` : `null` si `reference` est `null` ; `'jamais'` si `derniere` est `null` ; `'ok'` si `derniere ≥ reference − 3 h` ; sinon `'muet'`.
  - `this._vue === 'config'` : `_charger` appelle `{type: 'energy_cost/config'}` et range dans `this._config` ; `_rendreOutils` n'affiche pas la navigation par date pour cette vue (titre « Configuration » et lien « Modifier dans Paramètres »).
  - `_rendreConfig(c)` : résumé, carte « Maison », carte « Groupes », carte « Appareils seuls ».
  - Pastilles : périodes = `PERIODES[periode].couleur` ; groupes et appareils seuls = même règle que `_couleursAppareils` (premier niveau trié par nom `localeCompare('fr')`), membres en `pastille claire`.
  - Textes : « ✓ à jour », « ⚠ muet depuis le <j mois aaaa> » (fuseau `hass.config.time_zone`), « ⚠ jamais mesuré » ; résumé « N compteurs · N groupes · N appareils » suivi de « · ⚠ N mesures muettes » si N > 0 (muet et jamais comptés) ; groupe avec compteur : « <nom_reste> = <nom> − membres » ; sans compteur : « Pas de compteur : total = somme des membres, pas de reste. » ; « Abonnement annuel <x €> » ou « Abonnement annuel non renseigné » ; « plafond de saut <n> kWh » ; prix « 0,1494 €/kWh au 30 novembre », sinon « — ».

- [ ] **Step 1: Banc d'essai** : `donnees.config` (fabriqué en Python par `decrire_configuration` dans `rendu`, avec Informatique muet depuis 2026-06-12T22:30:00+00:00, un appareil jamais mesuré, un appareil nommé `A&B <x>`, abonnement `None`, un groupe sans compteur) et `donnees.configSansRef` (même chose, `reference` `None`). Scénarios `config` (clic `vue` `config`) et `configSansRef`.
- [ ] **Step 2: Tests**
  - `test_onglet_config` : bouton `data-valeur="config"` présent ; après clic, appel `{"type": "energy_cost/config"}` et `aria-current="page"` sur l'onglet.
  - `test_config_arborescence` : dans le texte, « Maison » < « Bleu HC » < « Groupes » < « Informatique » < membre < « Autres = Informatique − membres » < « Appareils seuls ».
  - `test_config_muet_fuseau` : « muet depuis le 13 juin 2026 ».
  - `test_config_sans_reference` : ni « à jour », ni « muet », ni « jamais mesuré », ni « mesures muettes ».
  - `test_config_noms_echappes` : `A&amp;B &lt;x&gt;` dans le HTML.
  - `test_config_sans_abonnement`, `test_config_groupe_sans_compteur` : phrases ci-dessus.
  - `test_config_resume` : « ⚠ 2 mesures muettes » (le compte exact selon les données du banc).
  - `test_config_lien` : `href="/config/integrations/integration/energy_cost"`.
- [ ] **Step 3: Voir échouer.**
- [ ] **Step 4: Implémenter** ; CSS : grille nom / statistique (police à chasse fixe, couleur secondaire) / prix / état, la statistique passe sous le nom en `:host([narrow])`.
- [ ] **Step 5: Voir passer**, suite complète verte.
- [ ] **Step 6: Commit** `feat: écran Configuration du panneau`.

### Task 5: version 0.3.0 et documentation

**Files:**
- Modify: `custom_components/energy_cost/manifest.json`, `tests/test_manifest.py`, `CHANGELOG.md`, `README.md`

- [ ] **Step 1:** `test_manifest.py` attend `0.3.0` → voir échouer.
- [ ] **Step 2:** manifeste en 0.3.0 ; CHANGELOG `[0.3.0] - 2026-12-01`, rubrique Ajouté ; README : section « Écran Configuration ».
- [ ] **Step 3:** suite complète verte.
- [ ] **Step 4: Commit** `chore: version 0.3.0`.

### Après le plan

Relecture finale de toute la branche, PR vers `main` (relecture Copilot en français, CI verte), fusion, release v0.3.0, mise à jour HACS, redémarrage de HA, contrôle de l'écran dans le navigateur.
