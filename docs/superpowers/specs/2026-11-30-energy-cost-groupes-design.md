# Energy Cost — groupes d'appareils (0.2.0)

Conception validée le 30/11/2026. Complète la conception 0.1.0
(`2026-11-29-energy-cost-design.md`), dont le § 5.3 excluait toute hiérarchie
d'appareils.

## 1. Pourquoi

Certains compteurs en englobent d'autres. La prise « Informatique »
(`sensor.ryzen_energy`, Shelly Plug 1) mesure tout le poste du bureau, écran
Samsung Odyssey compris, et l'Odyssey a sa propre prise
(`sensor.shelly_plug_8_energy`). La voie 1 du Shelly EM 3
(`sensor.shelly_em_3_channel_1_energy`, « Piscine ») mesurait l'ensemble de la
piscine (pompe de filtration, surpresseur, PAC air, traitements…), dont chaque
appareil a aussi son compteur ; elle est muette depuis juin 2026.

En 0.1.x tous les appareils sont additionnés à plat : un appareil déjà compté
par un autre l'est deux fois, et « Non mesuré » est sous-estimé d'autant. C'est
le cas aujourd'hui de l'Odyssey, compté dans « Ryzen » et pour lui-même.

L'utilisateur veut déclarer ces imbrications pour que les totaux soient justes
et pour lire le coût d'un ensemble (« combien me coûte la piscine ? ») puis son
détail.

## 2. Objectifs, non-objectifs, anti-objectifs

**Objectifs**
- Un **groupe** réunit des appareils existants. Il a un nom, un compteur
  facultatif, des membres, et un nom facultatif pour son reste.
- Chaque énergie n'est comptée qu'une fois dans le bilan de la maison.
- Dans le panneau, un groupe s'affiche sur une ligne **dépliable** qui s'ouvre
  sur ses membres (choix de l'utilisateur).
- Tout l'historique est recalculé avec les groupes, comme le reste de
  l'extension : rien n'est stocké.

**Non-objectifs**
- Pas de groupe dans un groupe : deux niveaux seulement (groupe, appareils).
- Pas de détection automatique des imbrications.
- Pas de nouvelle entité HA (capteur de groupe) : tout reste dans le panneau.

**Anti-objectifs**
- Un total de groupe qui varie selon que ses membres sont mesurés ou non d'une
  manière que l'utilisateur ne peut pas expliquer.
- Une énergie comptée deux fois parce qu'un compteur est à la fois appareil et
  compteur de groupe.
- Perdre la configuration existante ou casser les 0.1.x installées.

## 3. Approches envisagées

1. **Nouveau type de sous-entrée « Groupe »** (retenue par l'utilisateur) :
   un formulaire nom / compteur facultatif / membres cochés / nom du reste.
   Toute la composition d'un groupe se règle au même endroit ; un groupe sans
   compteur se déclare naturellement ; le reste a un vrai nom. Coût : l'appareil
   « Ryzen » actuel est à remplacer par le groupe Informatique.
2. **Champ « Fait partie de » sur chaque appareil** : rien à recréer, mais la
   composition d'un groupe est éparpillée entre ses membres, le compteur d'un
   appareil devient facultatif pour permettre un parent sans compteur, et le
   reste n'a pas de nom.
3. Écartée : des capteurs de groupe créés dans HA (template, `group`). Ils ne
   retirent pas les membres du bilan et coupent l'historique avant leur création.

## 4. Configuration

Troisième type de sous-entrée, `groupe`, à côté de `compteur` et `appareil`
(« Ajouter un groupe », modifiable par « Reconfigurer », supprimable).

| Champ | Obligatoire | Contenu |
|---|---|---|
| `nom` | oui | « Informatique », « Piscine » |
| `stat_energie` | non | statistique en kWh avec somme, comme pour un appareil |
| `membres` | oui, au moins un | identifiants de sous-entrées `appareil`, choisis dans une liste à cases (libellé = titre de l'appareil) |
| `nom_reste` | non | nom de la ligne de reste ; par défaut « Autres » |

Règles de validation (erreurs du formulaire) :
- un appareil appartient au plus à **un** groupe : la liste n'offre pas les
  appareils déjà membres d'un autre groupe (sauf en reconfigurant ce groupe) ;
- le compteur d'un groupe ne peut pas être celui d'un appareil, ni celui d'un
  autre groupe (`deja_configure`) ; réciproquement, le formulaire d'appareil
  refuse un compteur déjà utilisé par un groupe ;
- un groupe sans compteur doit avoir au moins un membre (toujours vrai, vu la
  règle précédente sur `membres`).

Suppression d'un appareil membre : le groupe garde un identifiant orphelin,
ignoré au chargement ; il disparaît à la prochaine reconfiguration du groupe.
Un groupe dont tous les membres ont disparu et sans compteur est ignoré.

Pas de migration de version d'entrée : un nouveau type de sous-entrée ne change
pas les données existantes (`VERSION` reste 1).

## 5. Le calcul

### 5.1 Un groupe, heure par heure

Notations pour une heure `h` d'un groupe G :
- `Σm(h)` = somme des kWh des membres **mesurés ce jour-là** (même règle qu'en
  0.1.x : un appareil sans aucune ligne dans la journée n'est pas mesuré) ;
- `M(h)` = kWh du compteur du groupe, s'il en a un et qu'il est mesuré ce jour-là.

| Cas | Total du groupe `G(h)` | Reste `R(h)` |
|---|---|---|
| Compteur mesuré ce jour-là | `max(M(h), Σm(h))` | `max(M(h) − Σm(h), 0)` |
| Pas de compteur, ou compteur non mesuré ce jour-là | `Σm(h)` | pas de ligne de reste |

Le reste est borné à 0 : quand les membres dépassent le compteur du groupe
(arrondis, décalage d'horodatage entre deux appareils), le total est celui des
membres et le reste vaut 0. Choix de conception : on ne montre jamais un reste
négatif, et un groupe ne pèse jamais moins que ce qu'on a mesuré dedans.

Le compteur d'un groupe passe par le même nettoyage qu'un appareil (variation
négative comptée 0, plafond de saut).

Coût : `€ = kWh × prix(h)`, pour le groupe, chaque membre et le reste, comme
pour un appareil.

Un groupe sans compteur mesuré et dont aucun membre n'est mesuré ce jour-là est
**sans mesure** pour le jour (« aucune mesure depuis… », date de la plus récente
dernière mesure parmi son compteur et ses membres).

### 5.2 Bilan de la maison

Les **éléments de premier niveau** sont les groupes et les appareils qui ne sont
dans aucun groupe. « Non mesuré » et « Hors réseau » se calculent comme en
0.1.x, mais sur la somme des éléments de premier niveau : un membre n'entre
dans le bilan qu'à travers son groupe.

Les **parts** se calculent sur premier niveau + non mesuré. Un membre ou un
reste a aussi une part, rapportée au même dénominateur (part de la maison), pour
que les parts des membres d'un groupe additionnées donnent celle du groupe.

### 5.3 Mois

Le mois additionne les jours, groupe par groupe, membre par membre, reste par
reste, avec la règle 0.1.x : sans mesure seulement s'il l'est tous les jours.

## 6. Ce que renvoient les commandes WebSocket

Les listes `appareils` du jour et du mois gardent leur forme actuelle et
gagnent deux champs par élément :
- `type` : `"appareil"`, `"groupe"` ou `"reste"` ;
- `groupe` : identifiant du groupe parent, ou `null` au premier niveau.

Le reste d'un groupe a pour `id` `"<id du groupe>:reste"` et pour `nom` le
`nom_reste` du groupe. Les heures (`heures[].appareils`) et les jours du mois
(`jours[].appareils`) contiennent aussi groupes, membres et restes, avec les
mêmes identifiants.

Le tri reste par € décroissant, **au sein de chaque niveau** : premier niveau
d'abord, chaque groupe suivi immédiatement de ses membres puis de son reste.

## 7. Le panneau

- **Jour, graphique** : une barre par heure empilant les éléments de premier
  niveau (un groupe = un segment de sa couleur), puis « Non mesuré ». Le détail
  d'une heure suit la même règle.
- **Jour et mois, tableau** : un groupe est une ligne avec un chevron, repliée
  par défaut ; dépliée, elle montre ses membres puis son reste, décalés sous
  lui. L'état replié/déplié est gardé d'un jour à l'autre et d'un mois à l'autre
  pendant la session du panneau.
- **Mois, sélecteur « Relevé jour par jour »** : propose les groupes et, sous
  chacun, ses membres et son reste.
- Notes de bas de page : « Non mesuré » devient « la maison moins les appareils
  et groupes mesurés, chaque groupe compté une fois ».

## 8. Mise en œuvre chez l'utilisateur (après installation)

Faite par Claude via l'outil HA, sur accord de l'utilisateur :
1. supprimer l'appareil « Ryzen » (`sensor.ryzen_energy`) ;
2. créer le groupe **Informatique** : compteur `sensor.ryzen_energy`, membre
   Écran Samsung Odyssey, reste « PC Ryzen » ;
3. créer le groupe **Piscine** : compteur `sensor.shelly_em_3_channel_1_energy`,
   membres à confirmer par l'utilisateur (au moins pompe de filtration,
   surpresseur, PAC air, traitement chlore, traitement pH), reste « Autres ».

Vérifications : un jour de novembre 2026 (Informatique ≈ ancienne valeur
« Ryzen », à quelques Wh près si l'Odyssey dépasse la prise Informatique sur une
heure ; Non mesuré augmenté du coût de l'Odyssey ; total maison inchangé) et un
jour de mars 2026 (compteur Piscine vivant).

## 9. Livraison

Version 0.2.0, sur la branche `claude/groupes`, par PR vers `main` avec
relecture Copilot en français et CI verte (règle des dépôts HA Integration).
README, CHANGELOG et ROADMAP mis à jour ; le README retire l'avertissement sur
les sous-compteurs comptés deux fois.

La PR #2 (`integration_type`) et les corrections issues de la relecture Copilot
de la PR #1 touchent aussi `manifest.json`, `CHANGELOG.md` et peut-être
`calcul.py` : la 0.2.0 part de `main` sans les attendre, et la PR fusionnée en
second se remet à jour sur `main` (choix de conception).

## 10. Laissé au constructeur

- Couleur des membres dépliés (pastille dans une nuance de la couleur du
  groupe, ou couleur propre) et tout le détail visuel du chevron.
- Forme exacte du sélecteur de membres (`SelectSelector` multiple, avec les
  titres des sous-entrées comme libellés).
- Découpage du calcul entre `calcul.py` et un éventuel module dédié, tant que
  le calcul reste pur (sans dépendance à HA) et testé.
