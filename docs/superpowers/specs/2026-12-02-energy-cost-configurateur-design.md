# Energy Cost — configurateur dans le panneau (0.4.0)

Conception, 02/12/2026.

## Pourquoi

Depuis la 0.3.0, l'écran Configuration du panneau montre la configuration en
arborescence, mais en lecture seule : on modifie toujours dans Paramètres ›
Appareils et services, sur une page dessinée par Home Assistant (sous-entrées
« compteur », « appareil », « groupe » rangées par ordre alphabétique, plus le
bouton « Configurer » des options). L'utilisateur s'attendait à ce que l'écran
devienne le configurateur, et que la page HA soit vidée pour éviter d'avoir deux
endroits pour la même chose.

À l'usage, il modifiera surtout deux choses : **ajouter un appareil** quand il
branche une nouvelle prise, et **réorganiser les groupes**. Les retouches des
compteurs de la maison sont rares.

## Objectifs, non-objectifs, anti-objectifs

**Objectifs**
- Un seul endroit pour configurer : l'écran Configuration du panneau. Compteurs
  de la maison, appareils, groupes, abonnement, plafond de saut.
- Ajouter un appareil en un geste à partir des mesures en kWh de HA pas encore
  suivies.
- Déplacer un appareil d'un groupe à l'autre par glisser-déposer.
- La page Paramètres de HA ne garde que l'entrée Energy Cost : plus de
  sous-entrées, plus de bouton « Configurer ».
- La configuration actuelle (7 compteurs, 2 groupes, 21 appareils, options) est
  reprise automatiquement, avec ses identifiants.

**Non-objectifs**
- Changer le calcul, les écrans Jour et Mois, ou les couleurs.
- Créer des entités HA.
- Gérer plusieurs maisons (l'entrée reste unique).
- Revenir en arrière par l'interface après la migration (voir « Retour
  arrière »).

**Anti-objectifs**
- Perdre ou altérer la configuration existante à la mise à jour.
- Une modification depuis le panneau qui contourne un contrôle que les
  formulaires HA faisaient (statistique en kWh avec somme, coût en euros, un
  appareil dans un seul groupe, compteur déjà utilisé…).
- Un panneau qui se ferme, clignote ou perd sa position à chaque modification.
- Un utilisateur non administrateur qui peut modifier la configuration.

## Approches

1. **Toute la configuration dans les options de l'entrée** : un seul document
   (compteurs, appareils, groupes, abonnement, plafond, mesures masquées),
   écrit par de nouvelles commandes WebSocket. Une migration copie les
   sous-entrées dedans puis les retire. La page HA ne montre plus que l'entrée.
   **Retenue par l'utilisateur.** Seule option qui vide vraiment la page HA ;
   un document, une migration, des commandes.
2. **Garder les sous-entrées comme rangement, écrites depuis le panneau** :
   pas de migration, retour arrière facile, mais la page HA continue d'afficher
   les 30 lignes (le doublon que l'utilisateur veut éviter), et retirer les
   boutons d'ajout sans effet de bord n'est pas garanti. Écartée.
3. **Un fichier à part dans `.storage`** : comme la 1, mais il faut gérer soi-même
   le rechargement et le fichier peut rester orphelin si l'intégration est
   supprimée. Rien de mieux que la 1. Écartée.

Maquettes : canevas <https://claude.ai/artifact/GiBPHWg1XUU6ZhQgU6Yqeq>.
A (formulaire sur le côté), **B (glisser-déposer, retenue par l'utilisateur)**,
C (sélection et édition sur place).

## Rangement de la configuration

### Document dans `entry.options`

```
{
  "abonnement_annuel": 245.0,          # facultatif
  "plafond_kwh": 15.0,
  "compteurs": [{"id", "periode", "stat_energie", "stat_cout"}],   # stat_cout peut être null
  "appareils": [{"id", "nom", "stat_energie"}],
  "groupes":   [{"id", "nom", "stat_energie", "membres": [id…], "nom_reste"}],
  "masquees":  ["sensor.volet_salon_energy", …]
}
```

- Les identifiants sont ceux des sous-entrées actuelles (ULID) ; les nouveaux
  éléments reçoivent un ULID (`homeassistant.util.ulid.ulid_now`). (Mon choix :
  garder les identifiants évite tout effet sur le panneau ouvert et sur les
  groupes, qui référencent leurs membres par identifiant.)
- Un appareil appartient au plus à un groupe : c'est désormais une règle du
  document, vérifiée à chaque écriture, et non plus une règle de formulaire.
- `EnergyCostData.depuis_entree` lit ce document au lieu des sous-entrées. Les
  règles de chargement actuelles restent : un membre disparu est ignoré, un
  groupe sans compteur et sans membre est ignoré.

### Migration (`VERSION` 1 → 2)

`async_migrate_entry` :
1. construit le document à partir des sous-entrées (`subentry_id` → `id`) et des
   options actuelles (`abonnement_annuel`, `plafond_kwh`) ; `masquees` vide ;
2. garde une copie de l'ancienne forme dans `entry.data["avant_0_4"]`
   (sous-entrées : type, titre, données, identifiant ; options) ;
3. écrit le document dans `entry.options`, passe l'entrée en version 2 ;
4. retire les sous-entrées une par une (`async_remove_subentry`).

Les membres orphelins d'un groupe (déjà ignorés au chargement) sont retirés au
passage. Si une étape échoue, la migration renvoie `False` sans avoir retiré de
sous-entrée (HA laisse alors l'entrée en erreur de migration ; rien n'est
perdu).

### Retour arrière

Une 0.3.x refuse une entrée en version 2 (HA ne sait pas « dé-migrer »). Le
retour arrière passe par une sauvegarde HA prise avant la mise à jour ; le
CHANGELOG et le README le disent. La copie `avant_0_4` permet en dernier recours
de reconstruire à la main.

## Page Paramètres de HA

- `async_get_supported_subentry_types` et le flux d'options disparaissent ; les
  classes `CompteurSubentryFlow`, `AppareilSubentryFlow`, `GroupeSubentryFlow`
  et `EnergyCostOptionsFlow` sont supprimées.
- L'assistant d'installation reste (HA l'impose pour créer l'entrée). Il garde
  son étape qui propose d'un coup les index Tempo ayant un coût, puis leur
  période ; il écrit maintenant le document (version 2) au lieu de
  sous-entrées. Son texte d'accueil dit que la suite se fait dans le panneau
  Energy Cost.

## Commandes WebSocket

### Lecture : `energy_cost/config` (étendue)

La réponse actuelle (0.3.0) garde ses champs et gagne :
- `id` et `stat_cout` sur chaque compteur ;
- `a_suivre` : statistiques à somme de classe énergie (`unit_class` "energy",
  `has_sum`), qui ne sont utilisées par aucun compteur, appareil ou groupe, ne
  sont pas une statistique de coût d'un compteur, et ne sont pas masquées ;
  chacune `{"statistic_id", "nom"}` où `nom` est le nom donné par
  `list_statistic_ids` (à défaut l'identifiant), triées par nom ;
- `masquees` : `[{"statistic_id", "nom"}]`.

Les éléments retirés au chargement (membres orphelins, groupes vides) n'y
figurent toujours pas.

### Écriture

Toutes réservées aux administrateurs (`@websocket_api.require_admin`). Chacune
valide, écrit le document, et renvoie la réponse complète de
`energy_cost/config`, que le panneau affiche telle quelle. Une erreur renvoie
`{"code": "invalid", "champ": <clé>, "message": <texte français>}` et n'écrit
rien.

| Commande | Paramètres | Effet |
|---|---|---|
| `energy_cost/appareil/enregistrer` | `id?`, `nom`, `stat_energie`, `groupe` (id ou null) | crée (sans `id`) ou modifie ; `groupe` place l'appareil dans ce groupe et le retire de l'ancien |
| `energy_cost/appareil/supprimer` | `id` | retire l'appareil et sa place dans un groupe |
| `energy_cost/groupe/enregistrer` | `id?`, `nom`, `stat_energie?`, `nom_reste?` | crée ou modifie (les membres se gèrent par `deplacer`) |
| `energy_cost/groupe/supprimer` | `id` | supprime le groupe ; ses membres redeviennent des appareils seuls |
| `energy_cost/deplacer` | `appareil`, `groupe` (id ou null) | change le groupe d'un appareil |
| `energy_cost/compteur/enregistrer` | `id?`, `periode`, `stat_energie`, `stat_cout?` | crée ou modifie ; `stat_cout` vide → jumelle `<index>_cost` si c'est un coût en euros |
| `energy_cost/compteur/supprimer` | `id` | retire le compteur |
| `energy_cost/reglages` | `abonnement_annuel?`, `plafond_kwh` | abonnement et plafond |
| `energy_cost/masquer` | `statistic_id`, `masquee` (bool) | masque ou réaffiche une mesure dans « Nouvelles mesures » |

(Mon choix : des commandes fines plutôt qu'un « enregistrer tout » ; deux onglets
ouverts ne s'écrasent pas l'un l'autre, chaque geste est une écriture.)

### Contrôles

Les règles actuelles des formulaires passent dans un module pur
(`configuration_regles.py` ou équivalent, testé sans HA) appelé par les
commandes. Rien ne change sur le fond :

- statistique d'énergie : en kWh avec somme (`_est_energie`) ;
- statistique de coût : total en euros avec somme (`_est_cout`), différente de
  l'index ;
- une statistique d'énergie sert au plus une fois parmi les appareils et les
  groupes ; un compteur de la maison n'en réutilise pas un autre
  (`deja_configure`) ;
- un appareil dans un seul groupe (garanti par construction : `deplacer`
  remplace l'appartenance) ;
- plafond > 0 ; abonnement ≥ 0 ou vide ; nom non vide ;
- identifiant inconnu → erreur.

Lecture des statistiques puis écriture : la liste des statistiques est lue
**avant** de relire le document ; relecture, contrôle et écriture se font
ensuite sans `await` entre eux, pour que deux commandes rapprochées ne
s'écrasent pas.

### Prise en compte sans rechargement

Aujourd'hui, toute mise à jour de l'entrée la recharge (`async_reload`), ce qui
retire puis remet le panneau : inacceptable à chaque glisser-déposer. Désormais,
l'écouteur de mise à jour **reconstruit `entry.runtime_data` sur place** à partir
du document et vide le cache des jours, sans recharger l'entrée ni toucher au
panneau.

## Panneau : écran Configuration (maquette B)

```
Configuration                         7 compteurs · 2 groupes · 21 appareils · ⚠ 5 mesures muettes
┌ Maison  ●●●●●●●  7 compteurs Tempo · Base ⚠ muet · abonnement non renseigné · plafond 15 kWh   [Ouvrir] ┐
┌ Nouvelles mesures  (mesures en kWh pas encore suivies)                                              ┐
│ [Shelly_Plug_10 Énergie  Suivre] [Shelly_Plug_11 Énergie  Suivre] [TBL_1  Suivre] …  Voir les 18 autres · Voir les masquées │
┌ Appareils seuls ┐ ┌ ● Informatique ┐ ┌ ● Piscine ┐ ┌ + Nouveau groupe ┐
│ ⋮⋮ Congélateur ✓│ │ compteur ✓      │ │ compteur ⚠│ │ ou déposez un    │
│ ⋮⋮ Freebox ✓    │ │ ⋮⋮ Écran… ✓     │ │ ⋮⋮ DESU ⚠ │ │ appareil ici     │
│ …               │ │ ⋮⋮ PC Ryzen ✓   │ │ …         │ └──────────────────┘
```

- **Nouvelles mesures** : les `a_suivre`, quatre visibles, « Voir les N
  autres » déplie la liste. Sur chaque mesure : « Suivre » (crée un appareil
  seul nommé d'après la mesure) et « Masquer ». « Voir les masquées » liste les
  mesures masquées avec « Réafficher ». Une mesure peut aussi être glissée
  dans une colonne de groupe (appareil créé directement dans le groupe) ou dans
  « Nouveau groupe ». Bandeau absent quand il n'y a rien à suivre.
- **Colonnes** : « Appareils seuls », puis un groupe par colonne (ordre
  alphabétique, pastille du groupe, compteur et état en tête, membres triés par
  nom), puis la zone « Nouveau groupe ». Elles passent à la ligne quand il y a
  plus de groupes que de place.
- **Glisser-déposer** : un appareil glissé vers une colonne appelle
  `deplacer`. Déposé sur « Nouveau groupe » : création d'un groupe « Nouveau
  groupe » contenant l'appareil, puis ouverture de sa fiche pour le nommer.
  Pendant l'appel, la carte reste à sa nouvelle place, grisée ; en cas d'erreur
  elle revient et le message s'affiche.
- **Fiche d'un appareil** (clic ou Entrée sur la carte) : nom, mesure
  d'énergie (liste des statistiques en kWh, celles déjà utilisées exclues),
  groupe (liste), « Supprimer » avec confirmation, « Enregistrer ». C'est aussi
  le chemin au clavier et au téléphone pour changer de groupe.
- **Fiche d'un groupe** (clic sur le titre de la colonne) : nom, compteur
  facultatif, nom du reste (« Autres » par défaut), « Supprimer » (confirmation
  qui précise que les membres redeviennent des appareils seuls).
- **Carte Maison** : repliée ; « Ouvrir » déplie la liste des compteurs (comme
  en 0.3.0, prix et état compris), chacun ouvrant sa fiche (période, mesure
  d'énergie, mesure de coût), plus « Ajouter un compteur » et la ligne
  abonnement / plafond qui ouvre sa propre fiche.
- **Fiches** : une boîte de dialogue (`<dialog>` natif ou équivalent) ; l'erreur
  renvoyée par la commande s'affiche sous le champ concerné.
- **Après chaque écriture** : l'écran se redessine avec la réponse renvoyée ;
  les écrans Jour et Mois rechargent leurs données à leur prochain affichage.
- **Utilisateur non administrateur** : même écran, sans poignées, sans boutons
  d'ajout ni fiches modifiables (`hass.user.is_admin`).
- **Téléphone** (largeur étroite) : les colonnes s'empilent, pas de glisser ;
  toucher une carte ouvre sa fiche.
- Le lien « Modifier dans Paramètres » disparaît.

## Livraison

Version **0.4.0**, branche `claude/configurateur`, PR vers `main` avec relecture
Copilot en français et CI verte. README (section Configuration réécrite,
avertissement sur la sauvegarde avant mise à jour) et CHANGELOG.

Tests attendus :
- migration : les 3 types de sous-entrées et les options deviennent le
  document, identifiants conservés, orphelins retirés, copie `avant_0_4`,
  sous-entrées retirées, entrée en version 2 ;
- module de contrôles : chaque règle ci-dessus, en cas accepté et refusé ;
- commandes d'écriture : réussite, refus (rien d'écrit), non-administrateur
  refusé, `deplacer` qui retire de l'ancien groupe, `groupe/supprimer` qui libère
  les membres ;
- reconstruction sans rechargement : cache vidé, `runtime_data` à jour, panneau
  non retiré ;
- `a_suivre` : exclut les statistiques utilisées, les coûts, les masquées ;
- assistant d'installation : écrit le document version 2 ;
- panneau (harnais Node) : rendu des colonnes, appel `deplacer` au dépôt,
  retour de la carte en cas d'erreur, mode lecture seule.

Avant de publier : tester la migration sur une copie de l'entrée réelle
(30 sous-entrées), puis vérifier dans HA que la page Paramètres ne montre plus
que l'entrée et que le total de novembre reste 192,12 €.

## Laissé au constructeur

- Mise en page exacte des colonnes, des fiches et du bandeau, dans le style des
  écrans existants (maquette B comme référence).
- Implémentation du glisser-déposer (événements HTML natifs `dragstart` /
  `drop` suffisent ; pas de bibliothèque).
- Découpage des fichiers Python et JavaScript.
- Libellés exacts des messages d'erreur, en français.
