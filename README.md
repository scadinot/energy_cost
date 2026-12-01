# Energy Cost

Extension Home Assistant qui montre, jour par jour et heure par heure, **combien consomme et combien coûte la maison**, et **combien coûte chaque appareil** : borne de recharge, piscine, lave-linge, PC, NAS…

Le tableau Énergie de Home Assistant donne le coût de la maison, mais pas le coût de chaque appareil, ni une lecture jour par jour en euros. Energy Cost ajoute un panneau dans la barre latérale avec deux écrans, Jour et Mois. Il calcule sur tout l'historique des statistiques longue durée, sans rien enregistrer de nouveau.

## Table des matières

- [Ce que fait l'extension](#ce-que-fait-lextension)
- [Installation](#installation)
- [Configuration](#configuration)
- [Le calcul](#le-calcul)
- [Limites](#limites)
- [Tests](#tests)
- [Roadmap et changelog](#roadmap-et-changelog)

## Ce que fait l'extension

Le panneau **Energy Cost** s'ouvre sur la journée en cours, jusqu'à la dernière heure compilée par le recorder (« Aujourd'hui jusqu'à 17 h »).

**L'écran Jour** montre une journée heure par heure :

- une phrase d'en-tête, par exemple « Jeudi 26 novembre, jour rouge : 15,36 € pour 33,4 kWh. », suivie du poids de la période la plus chère et d'une comparaison avec la veille ;
- un graphique avec une barre par heure. Chaque barre est découpée par appareil, avec « Non mesuré » hachuré en haut. Les bandes de fond donnent les périodes Tempo et leur prix. Une bascule affiche le graphique en € ou en kWh ;
- un clic sur une heure affiche son détail : coût, kWh, période, prix, part de chaque appareil ;
- un tableau « Ce que chaque appareil a coûté », trié par coût, avec les kWh, les € et la part de chaque appareil. Viennent ensuite « Non mesuré », le total de la maison et l'abonnement ramené au jour.

**L'écran Mois** montre un mois jour par jour :

- une ligne par jour, du plus récent au plus ancien. Chaque ligne donne un ruban des 24 heures aux couleurs Tempo, les kWh, une barre de coût, les € et le prix moyen. Un clic ouvre le jour ;
- les totaux par période et par appareil, et l'abonnement du mois ;
- pour le mois en cours, une projection de fin de mois. Pour tout mois, une comparaison avec le même mois de l'année précédente, au tarif de l'époque ;
- un filtre « Maison entière » ou un appareil : le relevé montre alors cet appareil.

**L'écran Configuration** montre ce que le calcul utilise, en arborescence :

- un résumé, par exemple « 7 compteurs · 2 groupes · 19 appareils · ⚠ 2 mesures muettes » ;
- les compteurs de la maison, dans l'ordre des périodes, avec leur statistique et le prix du kWh tel que HA l'a compté (dernier jour où la période a servi), puis l'abonnement et le plafond de saut ;
- les groupes, chacun suivi de ses membres et de la règle de son reste ;
- les appareils qui ne sont dans aucun groupe.

Chaque ligne indique l'état de sa mesure : « à jour », « muet depuis le… » quand sa dernière mesure a plus de 3 h de retard sur la maison (sur l'heure actuelle pour les compteurs de la maison), ou « jamais mesuré ». L'écran ne sert qu'à lire : le lien « Modifier dans Paramètres » ouvre la page de l'intégration.

Sur téléphone, le contenu s'empile et la légende des périodes passe au-dessus du graphique.

L'extension **ne fait que lire** : elle n'écrit ni statistique, ni entité, ni réglage.

## Installation

Version minimale de Home Assistant : **2026.3.0** (voir `hacs.json`).

### Via HACS (recommandé)

1. Dans HACS, menu ⋮ → **Dépôts personnalisés**, ajouter le dépôt de l'intégration avec la catégorie **Intégration**.
2. Rechercher **Energy Cost** dans HACS et l'installer.
3. Redémarrer Home Assistant.
4. **Paramètres → Appareils et services → Ajouter une intégration → Energy Cost**.

### Installation manuelle

1. Copier le dossier `custom_components/energy_cost` dans le dossier `custom_components` de votre configuration Home Assistant.
2. Redémarrer Home Assistant, puis ajouter l'intégration comme ci-dessus.

Une seule instance est possible (`single_config_entry`).

## Configuration

Toute la configuration se fait dans l'extension. Elle ne lit pas la configuration du tableau Énergie.

### Compteurs de la maison

L'assistant propose, cochées, les statistiques d'énergie qui ont une statistique de coût jumelle (`<index>_cost`). Ce sont les coûts que le tableau Énergie enregistre pour chaque index déclaré avec un prix. Pour chaque ligne gardée, indiquez la **période tarifaire** : Base, Bleu HC, Bleu HP, Blanc HC, Blanc HP, Rouge HC ou Rouge HP. Pour les index de la téléinfo, la période est devinée d'après leur nom.

Chez un abonné Tempo qui était en Base avant, on garde les sept index : celui de Base et les six de Tempo. Ils se succèdent sans se chevaucher, et l'extension les additionne.

Un compteur s'ajoute, se modifie ou se supprime ensuite sur la carte de l'intégration (**Ajouter un compteur de la maison**). Sa statistique de coût est facultative. Laissée vide, elle prend `<index>_cost` si cette statistique existe. Sans statistique de coût, les heures de ce compteur ont un prix inconnu, affiché « — ».

### Appareils

Les appareils s'ajoutent un par un (**Ajouter un appareil**). Chacun a un nom et une statistique d'énergie, par exemple celle d'une prise ou d'une pince Shelly. Une même statistique ne peut servir qu'à un seul appareil.

### Groupes

Quand un compteur en englobe d'autres, déclarez-le comme groupe (**Ajouter un groupe**) plutôt que comme appareil, sinon les appareils qu'il contient sont comptés deux fois. Un groupe a :

- un nom ;
- un compteur, facultatif : celui qui mesure tout le groupe ;
- ses membres, choisis parmi les appareils déjà ajoutés. Un appareil n'appartient qu'à un seul groupe ;
- un nom pour son reste, facultatif (« Autres » par défaut) : ce que le compteur mesure en plus des membres.

Exemple : la prise « Informatique » alimente le PC et l'écran, et l'écran a sa propre prise. Le groupe Informatique a pour compteur la prise Informatique, pour membre l'écran, et pour reste « PC Ryzen ».

Avec un compteur, le groupe vaut à chaque heure le plus grand du compteur et de la somme de ses membres, et le reste la différence, jamais négative. Sans compteur, ou quand son compteur ne mesure rien ce jour-là, le groupe vaut la somme de ses membres. Dans le panneau, un groupe s'affiche sur une ligne qui se déplie sur ses membres et son reste.

### Options

- **Abonnement** : montant en € par an. Il est affiché ramené au jour sous le total de la maison, et au mois dans l'écran Mois. Laissé vide, la ligne affiche « à saisir ».
- **Plafond de saut de compteur** : 15 kWh en une heure par défaut, au-delà de ce qu'un abonnement de 12 kVA peut tirer. Une variation horaire plus grande est écartée comme saut de compteur, avec une mention sur le jour.

Toute modification recharge l'extension et vide son cache de jours calculés.

## Le calcul

- **Prix d'une heure** : coût enregistré ÷ kWh importés, sur les index de la maison. Tempo ne change de prix qu'à l'heure pile. Ce rapport est donc le prix de la période tel qu'il était saisi dans Home Assistant à ce moment-là. **Le tarif d'aujourd'hui n'est jamais appliqué au passé.**
- **Coût d'un appareil** : kWh de l'appareil × prix de l'heure, additionné heure par heure. Un appareil alimenté par des onduleurs est compté au prix du réseau de l'heure : c'est ce qu'il coûterait.
- **Non mesuré** : maison moins la somme des groupes et des appareils hors groupe, heure par heure. Quand les appareils dépassent l'import du réseau, parce que la batterie ou le solaire les alimente, « Non mesuré » vaut 0. L'excédent apparaît sur la ligne **« Hors réseau (batterie, solaire) »**, en négatif, pour que le tableau retombe sur le total de la maison.
- **Heure sans import** : sa période vient de l'horloge et de la couleur du jour Tempo, son prix de l'heure la plus proche où l'index de cette période a bougé. Ce prix est repris des 60 jours précédents, avec la mention « prix repris du … », si la fenêtre n'en contient pas.
- **Données douteuses** :
  - une variation négative, par exemple après une remise à zéro, compte 0 ;
  - un saut au-delà du plafond est écarté, pour l'index comme pour son coût ;
  - un appareil sans aucune statistique sur la journée est signalé « aucune mesure depuis juin », **jamais compté 0**.
- **Jour** : jour civil de 0 h à 24 h dans le fuseau de Home Assistant. Il compte 23 ou 25 heures aux changements d'heure. Le jour Tempo, lui, va de 6 h à 6 h.

Les jours passés sont gardés en mémoire une fois finis. La journée en cours est toujours recalculée, et le panneau la relit tous les quarts d'heure.

## Limites

- **Les coûts ne s'enregistrent que si les index restent déclarés avec leur prix dans le tableau Énergie.** C'est le tableau Énergie qui crée les statistiques `<index>_cost`. Si un index en est retiré, les heures suivantes passent à prix inconnu.
- **Deux niveaux seulement** : un groupe contient des appareils, pas d'autres groupes. Un compteur qui englobe d'autres appareils et n'est pas déclaré comme groupe les compte deux fois. N'ajoutez pas de compteur de type « Reste » qui couvre presque toute la maison.
- **Coût brut du réseau.** La revente solaire n'est pas déduite.
- Les statistiques anciennes peuvent être arrondies (kWh par pas de 1/8, € par pas de 1/64). Le total en € d'un jour ou d'un mois reste exact, mais le prix d'une heure isolée, et donc le coût d'un appareil sur cette heure, est alors approché.

## Tests

Les tests ne tournent pas sous Windows natif, car Home Assistant importe `fcntl`. Lancez-les sous Linux ou WSL, dans un environnement Python 3.14 :

```bash
python -m venv .venv && . .venv/bin/activate
pip install -r requirements_test.txt
python -m pytest --cov=custom_components.energy_cost --cov-report=term-missing
```

Les tests du panneau exécutent `tests/panel_harness.js` avec Node. Sous WSL, le `node.exe` de Windows convient. Sans Node, ces tests sont sautés.

Le fichier `tests/fixtures/mois_2026_11.json` se régénère avec `python -m tests.fabrique_mois`.

La CI GitHub Actions (tests, validation HACS, Hassfest) tourne sous Linux avec Python 3.14.

## Roadmap et changelog

- [ROADMAP.md](ROADMAP.md)
- [CHANGELOG.md](CHANGELOG.md)

Dépôt GitHub : <https://github.com/scadinot/energy_cost> (documentation et suivi des anomalies).

## Licence

Voir le fichier [LICENSE](LICENSE).
