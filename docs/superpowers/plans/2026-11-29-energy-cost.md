# Energy Cost 0.1.0 — plan de construction

> **Pour les agents :** sous-compétence REQUISE : superpowers:subagent-driven-development
> (recommandé) ou superpowers:executing-plans, tâche par tâche. Les étapes se cochent
> (`- [ ]`).

**But :** une extension HA `energy_cost` qui affiche, dans un panneau latéral Jour / Mois,
la consommation et le coût de la maison et de chaque appareil, heure par heure, sur tout
l'historique des statistiques.

**Architecture :** le calcul est en Python pur (`calcul.py`), nourri par `sources.py` qui
lit les statistiques longue durée du recorder ; `websocket.py` expose deux commandes qui
renvoient un JSON prêt à afficher, avec un cache des jours passés ; le panneau JS
(`frontend/energy_cost_panel.js`) ne fait qu'afficher. La configuration (compteurs de la
maison, appareils) est faite de sous-entrées de l'entrée unique.

**Pile :** Home Assistant ≥ 2026.3.0, Python 3.14, `pytest-homeassistant-custom-component`
0.13.375, Web Component JS sans build ni dépendance, Node pour le banc d'essai du panneau.

**Spec :** `docs/superpowers/specs/2026-11-29-energy-cost-design.md` (à lire avant toute
tâche). Modèle de code : `D:\sources\Home Assistant\HA Integration\energy_management`.

## Contraintes globales

- Domaine `energy_cost`, nom « Energy Cost », version `0.1.0`, `single_config_entry: true`,
  `iot_class: calculated`, `homeassistant` minimum `2026.3.0` (manifest et `hacs.json`).
- **Aucun identifiant d'entité en dur** dans le code ; tout vient des sous-entrées.
- **Lecture seule** : aucune écriture de statistique, d'entité ou de réglage.
- **Jamais le tarif d'aujourd'hui sur le passé** : le prix d'une heure vient des
  statistiques de coût (spec § 5.2).
- **Jamais 0 pour une absence de mesure** : `null` dans le JSON, « aucune mesure » à l'écran.
- Plafond de saut de compteur par défaut : **15 kWh en une heure** (maison et appareils).
- Abonnement saisi en **€ par an**, ramené au jour (÷ jours de l'année) ou au mois.
- Jour = jour civil 0 h → 24 h dans le fuseau de HA (23 ou 25 heures aux changements
  d'heure). Jour Tempo = 6 h → 6 h. HP de 6 h à 22 h.
- Clés de période : `base`, `bleu_hc`, `bleu_hp`, `blanc_hc`, `blanc_hp`, `rouge_hc`,
  `rouge_hp`.
- Panneau : URL `energy-cost`, titre « Energy Cost », icône `mdi:currency-eur`, composant
  `energy-cost-panel`, onglets **Jour / Mois**, s'ouvre sur aujourd'hui. Couleurs : variables
  du thème HA, sauf les couleurs Tempo et appareils (référence : canevas
  <https://claude.ai/artifact/HpVTZeEayuwtrFXUkqRpJF>).
- Textes du panneau, README, CHANGELOG, ROADMAP et commentaires en français ;
  `strings.json` et `translations/en.json` en anglais, `translations/fr.json` en français.
- Tests sous WSL (HA importe `fcntl`), avec le venv déjà prêt de `energy_management`, même
  `requirements_test.txt` :
  `wsl.exe -d Ubuntu -- bash -c 'cd "/mnt/d/sources/Home Assistant/HA Integration/energy_cost" && ~/venvs/energy_management/bin/python -m pytest <cible> -v'`
  (noté `PYTEST <cible>` dans les étapes).
- Commits : messages en français, terminés par
  `Co-Authored-By: Claude Opus 5 <noreply@anthropic.com>`. Pas de dépôt GitHub sans
  demande de l'utilisateur.

## Points de vigilance

Les cinq cas que la spec implique sans les nommer et qui mordraient en premier ; chacun a
son test dans la tâche indiquée.

1. **Changement d'heure** (29/03/2026 : 23 heures ; 25/10/2026 : 25 heures) : le jour garde
   toutes ses heures réelles, rien de dédoublé ni de perdu → Tâche 2 et Tâche 4.
2. **Aujourd'hui en cours** : les heures pas encore compilées n'existent pas (ni 0 kWh, ni
   0 €) et l'en-tête dit « jusqu'à 17 h » → Tâche 4.
3. **Compteur sans statistique de coût** : ses heures ont un prix `null`, les totaux en €
   restent calculés sur le reste ou valent `null`, rien ne plante → Tâche 3 et Tâche 4.
4. **Configuration modifiée** (appareil ajouté, abonnement changé) : le cache des jours est
   vidé, le jour suivant affiché tient compte du changement → Tâche 7.
5. **Date sans aucune donnée** (avant avril 2022, ou dans le futur) : réponse vide et
   lisible, pas d'erreur WebSocket → Tâche 7.

---

### Tâche 1 : squelette du dépôt et chargement de l'extension

**Fichiers :**
- Créer : `custom_components/energy_cost/{__init__.py,const.py,manifest.json}`, `hacs.json`,
  `pytest.ini`, `requirements_test.txt`, `.gitignore`, `.gitattributes`, `LICENSE`,
  `.github/workflows/{tests.yaml,Validate HACS.yaml,Validate Hassfest.yaml}`,
  `tests/{__init__.py,conftest.py,test_manifest.py}`
- Copier de `energy_management` en adaptant le domaine : `pytest.ini`,
  `requirements_test.txt`, `.gitignore`, `.gitattributes`, `LICENSE`, les trois workflows.

**Interfaces :**
- Produit : `const.py` → `DOMAIN = "energy_cost"`, `PERIODES = ("base", "bleu_hc",
  "bleu_hp", "blanc_hc", "blanc_hp", "rouge_hc", "rouge_hp")`, `CONF_ABONNEMENT =
  "abonnement_annuel"`, `CONF_PLAFOND = "plafond_kwh"`, `PLAFOND_DEFAUT = 15.0`,
  `SOUS_ENTREE_COMPTEUR = "compteur"`, `SOUS_ENTREE_APPAREIL = "appareil"`,
  `CONF_STAT_ENERGIE = "stat_energie"`, `CONF_STAT_COUT = "stat_cout"`, `CONF_PERIODE =
  "periode"`, `CONF_NOM = "nom"`.
- Produit : `tests/conftest.py` → fixture autouse `auto_enable_custom_integrations`, fixture
  `mock_entry` (`MockConfigEntry(domain=DOMAIN, data={}, options={}, unique_id=DOMAIN)`).

- [ ] **Étape 1 : écrire `tests/test_manifest.py`** : `test_manifest` vérifie
  `domain == "energy_cost"`, `version == "0.1.0"`, `single_config_entry is True`,
  `config_flow is True`, `"recorder"`, `"websocket_api"`, `"panel_custom"`, `"frontend"`,
  `"http"` dans `dependencies` ; `test_hacs` vérifie `homeassistant == "2026.3.0"` dans
  `hacs.json`.
- [ ] **Étape 2 : `PYTEST tests/test_manifest.py`** → échec (fichiers absents).
- [ ] **Étape 3 : créer les fichiers** ; `__init__.py` : `async_setup_entry` renvoie
  `True` (le reste viendra en Tâche 7), `async_unload_entry` renvoie `True`.
- [ ] **Étape 4 : `PYTEST tests/test_manifest.py`** → 2 passés.
- [ ] **Étape 5 : commit** `feat: squelette de l'extension energy_cost`.

### Tâche 2 : modèle de données et nettoyage des séries

**Fichiers :**
- Créer : `custom_components/energy_cost/calcul.py`, `tests/test_calcul_nettoyage.py`

**Interfaces :**
- Produit (dans `calcul.py`) :
  - `@dataclass(frozen=True) class Compteur: stat_energie: str; stat_cout: str | None; periode: str`
  - `@dataclass(frozen=True) class Appareil: id: str; nom: str; stat_energie: str`
  - `@dataclass(frozen=True) class Saut: statistic_id: str; debut: datetime; valeur: float`
  - `Serie = dict[float, float]` (début de l'heure en timestamp UTC → variation `change`)
  - `def nettoyer(statistic_id: str, serie: Serie, plafond: float) -> tuple[Serie, list[Saut]]`
    — variation négative → 0 ; variation > `plafond` → retirée de la série et rapportée en
    `Saut`.
  - `def heures_du_jour(jour: date, tz: ZoneInfo) -> list[datetime]` — débuts d'heure
    locaux (aware) de 0 h au lendemain 0 h exclu.
  - `def jour_tempo(debut: datetime) -> date` — date du jour Tempo (6 h → 6 h) d'une heure.

- [ ] **Étape 1 : écrire les tests**
  - `test_negatif_compte_zero` : `{t0: -3.2}` → `{t0: 0.0}`, aucun saut.
  - `test_saut_ecarte` : `{t0: 1.2, t1: 74777.875}` avec plafond 15 → `{t0: 1.2}`, un
    `Saut(valeur=74777.875, debut=t1)`.
  - `test_heures_normales` : `heures_du_jour(date(2026,11,26), Paris)` → 24 heures, la
    première 00:00+01:00.
  - `test_heures_ete` : `date(2026,3,29)` → 23 heures ; `test_heures_hiver` :
    `date(2026,10,25)` → 25 heures, deux débuts locaux à 2 h distincts en UTC.
  - `test_jour_tempo` : 26/11 05:00 → 25/11 ; 26/11 06:00 → 26/11.
- [ ] **Étape 2 : `PYTEST tests/test_calcul_nettoyage.py`** → échec (import).
- [ ] **Étape 3 : implémenter.** `heures_du_jour` : de minuit local au minuit suivant en
  avançant d'une heure en UTC, pour traverser les changements d'heure sans doublon.
- [ ] **Étape 4 : `PYTEST tests/test_calcul_nettoyage.py`** → tous passés.
- [ ] **Étape 5 : commit** `feat: séries horaires nettoyées et heures du jour`.

### Tâche 3 : période et prix de chaque heure

**Fichiers :**
- Modifier : `custom_components/energy_cost/calcul.py`
- Créer : `tests/donnees.py`, `tests/test_calcul_prix.py`

**Interfaces :**
- Consomme : `Compteur`, `Serie`, `heures_du_jour`, `jour_tempo` (Tâche 2).
- Produit :
  - `@dataclass(frozen=True) class PrixHeure: periode: str | None; prix: float | None; source: str; repris_du: date | None; maison_kwh: float; maison_eur: float | None`
    (`source` ∈ `"mesure"`, `"repris"`, `"inconnu"`).
  - `PrixReference = dict[str, tuple[float, date]]` (période → prix, date du jour d'où il vient).
  - `def prix_des_heures(heures: list[datetime], compteurs: list[Compteur], energie: dict[str, Serie], couts: dict[str, Serie], references: PrixReference) -> dict[datetime, PrixHeure]`
    — `energie` et `couts` sont indexés par `stat_energie` du compteur et couvrent la
    fenêtre veille 6 h → lendemain 6 h, pour lire la couleur des jours Tempo.
- Produit (`tests/donnees.py`) : `JOUR = date(2026, 11, 26)`, `PARIS`, les séries horaires
  réelles du 26/11 reprises de la spec (Blanc HC, Rouge HP, Rouge HC ; Ryzen, QNAP,
  Lave-vaisselle, IRVE, « Freebox, NUC, congélateur » à 0,065 kWh/h), les prix 0,1391 /
  0,6468 / 0,146, et une fabrique `series_26_11() -> tuple[list[Compteur], dict[str, Serie], dict[str, Serie]]`
  qui produit les coûts = kWh × prix de leur période.

Règles (spec § 5.2) :
- Maison importe dans l'heure : `prix = Σ€ / ΣkWh` des compteurs ; `periode` = celle du
  compteur dont le kWh a le plus augmenté ; `source = "mesure"`. Un compteur sans
  `stat_cout`, ou sans ligne de coût pour l'heure, rend `maison_eur` et `prix` `None` pour
  l'heure s'il est le seul à avoir bougé ; sinon son kWh est ignoré dans le rapport et
  compté dans `maison_kwh`.
- Rien importé : période = couleur du jour Tempo de l'heure (périodes non `base` ayant
  bougé dans ce jour Tempo, la plus forte en kWh) + `hp` si 6 h ≤ heure < 22 h, sinon `hc` ;
  `base` si seul le compteur `base` a bougé dans ce jour Tempo. Prix = rapport de l'heure la
  plus proche de la fenêtre où le compteur de cette période a bougé (`source = "mesure"` si
  c'est le même jour civil, `"repris"` avec sa date sinon), à défaut `references[periode]`
  (`"repris"`), à défaut `None` (`"inconnu"`). Aucune couleur trouvable → période `None`,
  `"inconnu"`.

- [ ] **Étape 1 : écrire les tests**
  - `test_prix_mesure_26_11` : heure 19 → `periode == "rouge_hp"`, `prix == approx(0.6468)` ;
    heure 6 → `prix == approx(0.6298, abs=1e-4)`, `periode == "rouge_hp"` ;
    heure 22 → `approx(0.1608, abs=1e-4)`, `"rouge_hc"`.
  - `test_total_maison_26_11` : Σ`maison_kwh` = `approx(33.427, abs=1e-3)`,
    Σ`maison_eur` = `approx(15.36, abs=5e-3)`.
  - `test_heure_sans_import_couleur_du_jour` : heure 19 du 26/11 vidée (0 sur tous les
    compteurs) → `periode == "rouge_hp"`, `prix == approx(0.6468)` (repris de l'heure 18),
    `source == "mesure"`.
  - `test_prix_repris_reference` : journée rouge entière à 0 en HP, `references =
    {"rouge_hp": (0.708, date(2026,1,15))}` → `source == "repris"`, `repris_du ==
    date(2026,1,15)`.
  - `test_prix_inconnu` : aucun compteur n'a bougé dans le jour Tempo, références vides →
    `periode is None`, `prix is None`, `source == "inconnu"`.
  - `test_compteur_sans_cout` : seul compteur sans `stat_cout` → `maison_kwh` compté,
    `maison_eur is None`, `prix is None`.
- [ ] **Étape 2 : `PYTEST tests/test_calcul_prix.py`** → échec.
- [ ] **Étape 3 : implémenter `prix_des_heures`.**
- [ ] **Étape 4 : `PYTEST tests/test_calcul_prix.py`** → tous passés.
- [ ] **Étape 5 : commit** `feat: période et prix de chaque heure`.

### Tâche 4 : calcul d'une journée

**Fichiers :**
- Modifier : `custom_components/energy_cost/calcul.py`
- Créer : `tests/test_calcul_jour.py`

**Interfaces :**
- Consomme : Tâches 2 et 3.
- Produit :
  - `@dataclass(frozen=True) class Mesure: series: dict[str, Serie]; derniere: dict[str, datetime | None]`
    — séries brutes par statistique (compteurs, coûts, appareils) et, pour chaque appareil
    sans ligne dans la fenêtre, la fin de sa dernière statistique connue (`None` = jamais).
  - `def calculer_jour(jour: date, tz: ZoneInfo, compteurs: list[Compteur], appareils: list[Appareil], mesure: Mesure, references: PrixReference, plafond: float, abonnement_annuel: float | None, limite: datetime | None) -> dict`
    — `limite` : premier début d'heure non compilé (aujourd'hui), `None` sinon.

JSON rendu (les noms sont le contrat avec le panneau ; nombres en kWh et € non arrondis) :

```text
{date, jusqu_a (heure locale entière ou null), couleur ("bleu"|"blanc"|"rouge"|"base"|null :
 jour Tempo qui commence à 6 h), prix_estime (bool), sauts: [{statistic_id, debut, valeur}],
 heures: [{debut, heure, periode, prix, prix_source, prix_repris_du,
           maison_kwh, maison_eur, appareils: {id: {kwh, eur}},
           non_mesure_kwh, non_mesure_eur, hors_reseau_kwh, hors_reseau_eur}],
 appareils: [{id, nom, kwh, eur, part, sans_mesure, derniere_mesure}]  (tri € décroissant,
           sans mesure en dernier),
 non_mesure: {kwh, eur, part}, hors_reseau: {kwh, eur},
 maison: {kwh, eur}, periodes: [{periode, kwh, eur}], abonnement_jour}
```

Règles : `€_appareil(h) = kWh × prix(h)` (`None` si prix `None`) ; non mesuré par heure =
maison − Σ appareils, et s'il est négatif : `non_mesure = 0`, `hors_reseau = −écart` ;
`part` = € / (Σ€ appareils + € non mesuré), `None` si ce total vaut 0 ou est inconnu ;
appareil sans aucune ligne dans la fenêtre : `kwh`, `eur`, `part` `None`, `sans_mesure:
true`, `derniere_mesure` ISO ou `None` ; heure d'un appareil sans ligne : 0 ;
`abonnement_jour = abonnement_annuel / jours de l'année` ou `None`.

- [ ] **Étape 1 : écrire les tests** (données du 26/11 de `tests/donnees.py`)
  - `test_maison_26_11` : `maison.kwh ≈ 33.427`, `maison.eur ≈ 15.36` (abs 5e-3) ;
    `couleur == "rouge"` ; 24 heures.
  - `test_appareils_26_11` : Ryzen `kwh ≈ 7.239`, `eur ≈ 3.87` ; QNAP `3.74 / 1.78` ;
    IRVE `0.35 / 0.18` ; Lave-vaisselle `0.305 / 0.04` ; premier de la liste = Ryzen.
  - `test_non_mesure_26_11` : `kwh ≈ 20.233`, `eur ≈ 8.74`, `part ≈ 0.569 (abs 1e-3)`,
    `hors_reseau.kwh == 0`.
  - `test_periodes_26_11` : `rouge_hp.eur ≈ 13.62`.
  - `test_hors_reseau` : une heure où Ryzen vaut 2,0 kWh et la maison 1,3 →
    `non_mesure_kwh == 0`, `hors_reseau_kwh ≈ 0.7`, et Σ appareils − hors réseau +
    non mesuré = maison en kWh et en €.
  - `test_appareil_sans_mesure` : piscine sans ligne, `derniere = 2026-06-12T08:00` →
    `sans_mesure is True`, `eur is None`, `derniere_mesure` commence par `"2026-06-12"`.
  - `test_saut_signale` : +74 777,875 kWh sur une heure de Bleu HC → `maison.kwh` sans ce
    saut, une entrée dans `sauts`.
  - `test_aujourdhui_jusqu_a` : `limite` = 26/11 18:00 → 18 heures dans `heures`,
    `jusqu_a == 18`, `maison.kwh` = somme des 18 premières heures.
  - `test_changement_heure` : jour 25/10/2026, 1 kWh par heure sur un compteur Bleu HC à
    0,1232 → 25 heures, `maison.kwh == approx(25)`.
  - `test_abonnement_jour` : 365,0 € par an en 2026 → `abonnement_jour == approx(1.0)` ;
    `None` → `None`.
  - `test_prix_inconnu_sans_crash` : compteur sans `stat_cout` → `maison.eur is None`,
    appareils `eur is None`, `part is None`.
- [ ] **Étape 2 : `PYTEST tests/test_calcul_jour.py`** → échec.
- [ ] **Étape 3 : implémenter `calculer_jour`** (nettoyage de chaque série par `nettoyer`,
  puis `prix_des_heures`, puis agrégats).
- [ ] **Étape 4 : `PYTEST tests/test_calcul_jour.py`** → tous passés.
- [ ] **Étape 5 : commit** `feat: calcul d'une journée`.

### Tâche 5 : calcul d'un mois

**Fichiers :**
- Modifier : `custom_components/energy_cost/calcul.py`
- Créer : `tests/test_calcul_mois.py`

**Interfaces :**
- Consomme : `calculer_jour` (Tâche 4).
- Produit : `def calculer_mois(annee: int, mois: int, jours: list[dict], aujourd_hui: date, abonnement_annuel: float | None) -> dict`
  — `jours` : résultats de `calculer_jour` du mois, dans l'ordre, jusqu'à aujourd'hui
  compris pour le mois en cours.

JSON rendu :

```text
{annee, mois, total: {kwh, eur}, projection (null hors mois en cours),
 jours_complets, abonnement_mois, periodes: [{periode, kwh, eur}],
 appareils: [{id, nom, kwh, eur, sans_mesure}], non_mesure: {kwh, eur}, hors_reseau: {kwh, eur},
 jours: [{date, kwh, eur, prix_moyen, couleur, ruban: [periode|null par heure], sauts (bool),
          en_cours (bool), appareils: {id: {kwh, eur}}}]  (du plus récent au plus ancien)}
```

Règles : `projection = Σ€ des jours complets ÷ jours_complets × jours du mois`, `None` si
aucun jour complet ou mois passé ; `prix_moyen = eur / kwh` (`None` si l'un manque) ;
appareil `sans_mesure` s'il l'est sur tous les jours ; `abonnement_mois = annuel × jours du
mois ÷ jours de l'année`.

- [ ] **Étape 1 : écrire les tests** sur trois jours fabriqués avec `calculer_jour`
  (données du 26/11 répétées les 1er, 2 et 3 novembre, aujourd'hui = 4/11 en cours sur
  12 heures) :
  - `test_total_mois` : `total.eur ≈ 3 × 15.36 + €(12 h)`.
  - `test_projection` : `jours_complets == 3`, `projection ≈ 15.36 × 30`.
  - `test_mois_passe_sans_projection` : aujourd'hui = 2/12 → `projection is None`.
  - `test_ordre_et_ruban` : `jours[0].date == "2026-11-04"`, `jours[0].en_cours is True`,
    `len(jours[-1].ruban) == 24`, `jours[-1].ruban[0] == "blanc_hc"`,
    `jours[-1].ruban[6] == "rouge_hp"`.
  - `test_abonnement_mois` : 365,0 €/an → `abonnement_mois == approx(30.0)`.
- [ ] **Étape 2 : `PYTEST tests/test_calcul_mois.py`** → échec.
- [ ] **Étape 3 : implémenter `calculer_mois`.**
- [ ] **Étape 4 : `PYTEST tests/test_calcul_mois.py`** → tous passés.
- [ ] **Étape 5 : commit** `feat: calcul d'un mois`.

### Tâche 6 : lecture des statistiques

**Fichiers :**
- Créer : `custom_components/energy_cost/sources.py`, `tests/test_sources.py`

**Interfaces :**
- Consomme : `Compteur`, `Appareil`, `Mesure`, `PrixReference`, `jour_tempo` (Tâches 2–4).
- Produit :
  - `async def lire_mesure(hass: HomeAssistant, compteurs: list[Compteur], appareils: list[Appareil], debut: datetime, fin: datetime) -> Mesure`
    — un seul appel `statistics_during_period(hass, debut, fin, ids, "hour", {"energy": "kWh"}, {"change"})`
    dans `get_instance(hass).async_add_executor_job` ; pour chaque appareil sans ligne,
    `get_last_statistics(hass, 1, id, True, {"change"})` donne `derniere`.
  - `async def lire_references(hass: HomeAssistant, compteurs: list[Compteur], avant: datetime) -> PrixReference`
    — statistiques `"day"` des 60 jours précédant `avant` ; pour chaque période, dernier
    jour où le kWh du compteur > 0,01 et son coût présent : `(coût ÷ kWh, date)`.
  - `def fenetre_jour(jour: date, tz: ZoneInfo) -> tuple[datetime, datetime]` — veille 6 h
    → lendemain 6 h (pour lire la couleur des jours Tempo).
  - `async def derniere_heure_compilee(hass: HomeAssistant, compteurs: list[Compteur]) -> datetime | None`
    — fin de la plus récente ligne horaire des compteurs.

- [ ] **Étape 1 : écrire les tests** (en remplaçant `statistics_during_period` et
  `get_last_statistics` par des faux avec `patch("custom_components.energy_cost.sources.…")` ;
  fixture `recorder_mock` pour que `get_instance` existe)
  - `test_un_seul_appel_en_kwh` : ids des compteurs, de leurs coûts et des appareils
    demandés en un appel, avec `units == {"energy": "kWh"}`, `period == "hour"`,
    `types == {"change"}`.
  - `test_series_par_timestamp` : lignes `{"start": 1795647600.0, "change": 1.2}` →
    `mesure.series[id][1795647600.0] == 1.2`.
  - `test_derniere_mesure_appareil_muet` : appareil sans ligne, dernière statistique se
    terminant le 12/06/2026 → `mesure.derniere[id]` = cette date ; jamais mesuré → `None`.
  - `test_references` : 3 jours de Rouge HP (0 ; 2,0 kWh / 1,416 € ; 0) →
    `references["rouge_hp"] == (approx(0.708), <date du 2e jour>)`.
  - `test_fenetre_jour` : 26/11 → (25/11 06:00, 27/11 06:00) en heure de Paris.
- [ ] **Étape 2 : `PYTEST tests/test_sources.py`** → échec.
- [ ] **Étape 3 : implémenter.**
- [ ] **Étape 4 : `PYTEST tests/test_sources.py`** → tous passés.
- [ ] **Étape 5 : commit** `feat: lecture des statistiques horaires`.

### Tâche 7 : commandes WebSocket, cache et mise en route

**Fichiers :**
- Créer : `custom_components/energy_cost/websocket.py`, `tests/test_websocket.py`
- Modifier : `custom_components/energy_cost/__init__.py`

**Interfaces :**
- Consomme : `calculer_jour`, `calculer_mois` (Tâches 4–5), `sources.*` (Tâche 6).
- Produit :
  - `class EnergyCostData` (dans `__init__.py`, rangé dans `entry.runtime_data`) :
    `compteurs: list[Compteur]`, `appareils: list[Appareil]`, `plafond: float`,
    `abonnement_annuel: float | None`, `cache: dict[date, dict]`. Construit depuis
    `entry.subentries` (types `compteur` et `appareil`) et `entry.options`.
  - `async def async_jour(hass, data: EnergyCostData, jour: date) -> dict` — `calculer_jour`
    + clé `veille: {date, couleur, kwh, eur}` ; met en cache un jour fini depuis plus de
    2 h ; aujourd'hui est toujours recalculé avec `limite`.
  - `async def async_mois(hass, data, annee: int, mois: int) -> dict` — `calculer_mois`
    sur les jours du mois (via le cache) + `annee_precedente: {kwh, eur}` (même mois un
    an plus tôt, maison seule) ou `None`.
  - Commandes : `energy_cost/day` (`date` : `YYYY-MM-DD`) et `energy_cost/month`
    (`year`, `month`), enregistrées une fois par démarrage de HA ; erreur
    `not_loaded` si l'entrée n'est pas chargée, `invalid_format` si la date est invalide.
- Modifier `__init__.py` : `async_setup_entry` construit `EnergyCostData`, enregistre les
  commandes, ajoute l'écouteur de mise à jour qui recharge l'entrée (comme
  `energy_management`) ; le rechargement repart d'un cache vide.

- [ ] **Étape 1 : écrire les tests** (`hass_ws_client`, `recorder_mock`, sources remplacées
  par des faux renvoyant les données du 26/11)
  - `test_day_26_11` : `{"type": "energy_cost/day", "date": "2026-11-26"}` →
    `result.maison.eur ≈ 15.36`, `result.veille.date == "2026-11-25"`.
  - `test_month` : `{"type": "energy_cost/month", "year": 2026, "month": 11}` → `success`,
    `len(result.jours) > 0`.
  - `test_cache_jour_passe` : deux appels du 26/11 → `lire_mesure` appelé une fois pour ce
    jour.
  - `test_cache_vide_apres_changement` : ajout d'une sous-entrée appareil puis
    `async_block_till_done` → l'appel suivant relit les statistiques et le nouvel appareil
    figure dans `result.appareils`.
  - `test_date_sans_donnees` : `"2021-01-01"` → `success`, `maison.kwh == 0`,
    `heures` toutes à 0 kWh et prix `None`, pas d'erreur ; date future
    `"2030-01-01"` → `success`, `heures == []`.
  - `test_date_invalide` : `"2026-13-40"` → erreur `invalid_format`.
- [ ] **Étape 2 : `PYTEST tests/test_websocket.py`** → échec.
- [ ] **Étape 3 : implémenter `websocket.py` et `__init__.py`.**
- [ ] **Étape 4 : `PYTEST tests`** → tous passés.
- [ ] **Étape 5 : commit** `feat: commandes WebSocket jour et mois`.

### Tâche 8 : configuration (entrée, compteurs, appareils, options)

**Fichiers :**
- Créer : `custom_components/energy_cost/config_flow.py`, `strings.json`,
  `translations/en.json`, `translations/fr.json`, `tests/test_config_flow.py`

**Interfaces :**
- Consomme : constantes de la Tâche 1, `EnergyCostData` (Tâche 7).
- Produit :
  - `class EnergyCostConfigFlow(ConfigFlow, domain=DOMAIN)` : étape `user` qui liste, par
    `list_statistic_ids` (exécuteur du recorder), les statistiques d'énergie en kWh avec
    somme qui ont une jumelle `<id>_cost`, cochées par défaut, puis étape `periodes` avec un
    sélecteur de période (`PERIODES`) par statistique cochée ; crée l'entrée « Energy Cost »
    avec une sous-entrée `compteur` par ligne (`subentries=[…]`). Aucune proposée : l'entrée
    est créée sans compteur. `async_get_supported_subentry_types` → `{"compteur": …,
    "appareil": …}` ; `async_get_options_flow` → options.
  - `CompteurSubentryFlow` (`user` et `reconfigure`) : `stat_energie` (`StatisticSelector`),
    `stat_cout` (`StatisticSelector`, facultatif, prérempli `<stat_energie>_cost` s'il
    existe), `periode` (liste `PERIODES`) ; titre = libellé de la période.
  - `AppareilSubentryFlow` (`user` et `reconfigure`) : `nom` (texte, obligatoire),
    `stat_energie` ; titre = nom ; refus `deja_configure` si la statistique est déjà un
    appareil.
  - `OptionsFlow` : `abonnement_annuel` (nombre ≥ 0, € par an, facultatif), `plafond_kwh`
    (nombre > 0, défaut 15).
  - Libellés FR des périodes : Base, Bleu HC, Bleu HP, Blanc HC, Blanc HP, Rouge HC,
    Rouge HP.

- [ ] **Étape 1 : écrire les tests**
  - `test_creation_avec_compteurs_proposes` : statistiques fictives
    `sensor.tele_heures_pleines_jours_rouges` + `_cost` et `sensor.ryzen_energy` (sans coût)
    → seule la première est proposée ; après choix `rouge_hp`, l'entrée a une sous-entrée
    `compteur` `{stat_energie, stat_cout: "…_cost", periode: "rouge_hp"}`.
  - `test_une_seule_entree` : second flux → abandon `single_instance_allowed`.
  - `test_ajout_appareil` : sous-flux `appareil` → sous-entrée `{nom: "Piscine",
    stat_energie: "sensor.shelly_em_3_channel_1_energy"}`.
  - `test_appareil_en_double_refuse` : même statistique deux fois → erreur
    `deja_configure`.
  - `test_reconfigurer_compteur` : changer la période → données mises à jour, entrée
    rechargée.
  - `test_options` : `abonnement_annuel = 250.0`, `plafond_kwh = 12.0` enregistrés ;
    `plafond_kwh = 0` refusé.
- [ ] **Étape 2 : `PYTEST tests/test_config_flow.py`** → échec.
- [ ] **Étape 3 : implémenter le flux et les traductions.**
- [ ] **Étape 4 : `PYTEST tests`** → tous passés.
- [ ] **Étape 5 : commit** `feat: configuration des compteurs, appareils et options`.

### Tâche 9 : panneau, écran Jour

**Fichiers :**
- Créer : `custom_components/energy_cost/frontend.py`,
  `custom_components/energy_cost/frontend/energy_cost_panel.js`,
  `tests/panel_harness.js`, `tests/test_frontend.py`, `tests/test_panel_js.py`
- Modifier : `custom_components/energy_cost/__init__.py` (enregistrer / retirer le panneau)

**Interfaces :**
- Consomme : contrat JSON de `energy_cost/day` (Tâches 4 et 7).
- Produit : `frontend.py` → `async_register_panel(hass, entry)`,
  `async_unregister_panel(hass)`, `PANEL_URL_PATH = "energy-cost"`,
  `JS_FILENAME = "energy_cost_panel.js"` — même mécanique que
  `energy_management/frontend.py` (chemin statique `/energy_cost_static`, version dans
  l'adresse du module, pas d'identifiant d'entité dans `config`).
- Produit : élément `energy-cost-panel`, propriétés `hass`, `narrow`, `panel` ; méthode
  `async _charger()` qui appelle `hass.callWS`.

Ce que l'écran affiche (maquette : artboard « Jour — ordinateur » du canevas) :
- onglets Jour / Mois ; précédent / suivant / « Aujourd'hui » ; bascule € / kWh ;
- en-tête : `« <Jeudi 26 novembre>, jour <couleur> : <15,36 €> pour <33,4 kWh>. »`,
  aujourd'hui `« Aujourd'hui jusqu'à <17> h, jour <couleur> : … »` ; ligne 2 : si une
  période pèse plus de la moitié des € : `« Les <16> heures <pleines rouges> ont coûté
  <13,62 €>, <89> % de la journée. »` ; puis `« La veille, jour <blanc>, <35,0> kWh avaient
  coûté <5,67 €>. »` ;
- graphique : une barre par heure, segments par appareil (couleurs de la maquette, au-delà
  de six appareils, palette qui tourne) puis « Non mesuré » hachuré en haut ; bandes de fond
  par période avec leur prix ; clic sur une heure → détail (`« 19 h – 20 h : 0,96 € pour
  1,48 kWh »`, période, prix, part de chaque appareil) ;
- tableau « Ce que chaque appareil a coûté » trié par € : kWh, €, part ; « Non mesuré » ;
  « Hors réseau (batterie, solaire) » si non nul, en négatif ; pied : Maison, Abonnement
  (« à saisir » si `null`) ; appareil `sans_mesure` : « aucune mesure depuis <juin> »
  (« jamais mesuré » si pas de date) ; € `null` → « — » ; prix repris : note « prix repris
  du <date> » ; sauts : note « saut de compteur écarté (<74 778> kWh) » ;
- nombres au format `fr-FR` ; sous 600 px de large : tout empilé, légende des périodes
  au-dessus du graphique (maquette « Jour — téléphone »).

- [ ] **Étape 1 : écrire les tests**
  - `tests/test_frontend.py` (calqué sur celui d'`energy_management`) :
    `test_panneau_enregistre` (`frontend_url_path == "energy-cost"`,
    `webcomponent_name == "energy-cost-panel"`, `sidebar_icon == "mdi:currency-eur"`,
    `require_admin is False`, `?v=0.1.0` dans `module_url`) ; `test_panneau_retire` au
    déchargement.
  - `tests/test_panel_js.py` + `panel_harness.js` (DOM minimal comme celui
    d'`energy_management` ; `hass.callWS` renvoie le JSON que le test Python produit avec
    `calculer_jour` sur `tests/donnees.py` et écrit dans un fichier temporaire passé en
    argument) : `test_entete_jour` (« jour rouge : 15,36 € pour 33,4 kWh ») ;
    `test_tableau` (« Ryzen » et « 3,87 », « Non mesuré » et « 8,74 », « Maison » et
    « 15,36 ») ; `test_sans_mesure` (« aucune mesure depuis ») ; `test_prix_inconnu`
    (« — ») ; `test_bascule_kwh` (titre du graphique change après clic sur kWh) ;
    `test_detail_heure` (clic heure 19 → « 19 h – 20 h ») ;
    `test_double_definition` (seconde évaluation du script sans erreur).
- [ ] **Étape 2 : `PYTEST tests/test_frontend.py tests/test_panel_js.py`** → échec.
- [ ] **Étape 3 : implémenter `frontend.py` et l'écran Jour du panneau.**
- [ ] **Étape 4 : `PYTEST tests`** → tous passés (le test Node est sauté si Node manque :
  vérifier qu'il a bien tourné).
- [ ] **Étape 5 : commit** `feat: panneau, écran Jour`.

### Tâche 10 : panneau, écran Mois

**Fichiers :**
- Modifier : `custom_components/energy_cost/frontend/energy_cost_panel.js`,
  `tests/panel_harness.js`, `tests/test_panel_js.py`
- Créer : `tests/fixtures/mois_2026_11.json` (trois jours au format de la Tâche 5, dont un
  rouge et un en cours)

**Interfaces :**
- Consomme : contrat JSON de `energy_cost/month` (Tâches 5 et 7).

Ce que l'écran affiche (maquettes « Mois — ordinateur » et « Mois — téléphone ») :
- en-tête mois en cours : `« Novembre, au <28> : <174,50 €> pour <1 153> kWh. »` puis
  `« À ce rythme, le mois finira vers <187> €. Novembre 2025 avait coûté <165,78 €> pour
  <1 123> kWh, au tarif de l'époque. »` ; mois passé : `« Octobre 2026 : <187,45 €> pour
  <1 351> kWh. »` ;
- filtre « Maison entière » ou un appareil (le relevé montre alors ses kWh et € par jour) ;
- une ligne par jour : jour, ruban de 24 (23/25) cases aux couleurs Tempo, kWh, barre de
  coût, €, prix moyen ; jour rouge en gras ; « saut de compteur écarté » sous la date ;
  clic → écran Jour à cette date ;
- colonne : par période (kWh, €) ; par appareil (kWh, €), sans mesure signalée ;
  abonnement du mois.

- [ ] **Étape 1 : écrire les tests** : `test_entete_mois` (« au 3 » et projection) ;
  `test_lignes_jours` (3 lignes, la plus récente en premier) ; `test_ruban` (24 cases, une
  de la couleur Rouge HP) ; `test_filtre_appareil` (choix « Ryzen » → la colonne € de la
  première ligne affiche le € de Ryzen) ; `test_clic_jour` (clic ligne → `callWS` appelé
  avec `energy_cost/day` et cette date).
- [ ] **Étape 2 : `PYTEST tests/test_panel_js.py`** → échec des nouveaux tests.
- [ ] **Étape 3 : implémenter l'écran Mois.**
- [ ] **Étape 4 : `PYTEST tests`** → tous passés.
- [ ] **Étape 5 : commit** `feat: panneau, écran Mois`.

### Tâche 11 : documentation et vérification sur les vraies données

**Fichiers :**
- Créer : `README.md`, `CHANGELOG.md`, `ROADMAP.md`

- [ ] **Étape 1 : écrire le README** (français, sur le modèle de celui
  d'`energy_management`) : ce que fait l'extension ; installation ; configuration
  (compteurs proposés, périodes, appareils un par un, options) ; **limites** : les coûts ne
  s'enregistrent que si les index restent déclarés avec leur prix dans le tableau Énergie ;
  pas de hiérarchie d'appareils (un sous-compteur est compté deux fois, ne pas ajouter
  « Reste ») ; coût brut, sans la revente ; tests sous WSL. CHANGELOG : 0.1.0. ROADMAP :
  écran Comparer, entités « coût du jour », hiérarchie d'appareils, revente solaire.
- [ ] **Étape 2 : vérifier sur les vraies données**, sans installer : relever par le MCP
  Home Assistant (`ha_get_history`, `source="statistics"`, `period="hour"`, types
  `change`) les sept compteurs, leurs coûts et Ryzen du 26/11/2026, les passer à
  `calculer_jour` dans un script du scratchpad, et contrôler : maison **15,36 €** pour
  **33,43 kWh**, Rouge HP **13,62 €**, Ryzen **3,87 €**. Puis le mois d'octobre 2026
  (relevé jour par jour) contre le coût du tableau Énergie : **187,45 €** au centime près.
  Noter tout écart et sa cause.
- [ ] **Étape 3 : `PYTEST tests`** (suite complète, avec couverture
  `--cov=custom_components.energy_cost --cov-report=term-missing`) → tout passe.
- [ ] **Étape 4 : commit** `docs: README, CHANGELOG et ROADMAP de la 0.1.0`.
- [ ] **Étape 5 : demander à l'utilisateur comment installer** (dépôt GitHub + HACS comme
  `energy_management`, ou copie dans `/config/custom_components`), puis, une fois installé,
  ajouter les appareils et comparer le panneau au canevas, sur ordinateur et téléphone.
