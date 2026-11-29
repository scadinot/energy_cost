# Energy Cost — conception de la version 0.1.0

*Date : 29/11/2026. Statut : conception relue par un constructeur et validée par
l'utilisateur le 29/11/2026.*

## 1. Objectif et raison d'être

Extension Home Assistant `energy_cost` (« Energy Cost ») qui répond à deux
questions de l'utilisateur, jour après jour :

- **combien consomme et combien coûte la maison**, en kWh et en € ;
- **combien coûte chaque appareil** (borne IRVE, piscine, lave-linge,
  lave-vaisselle, PC, NAS…).

Le tableau Énergie de Home Assistant donne déjà le coût de la maison, mais pas le
coût par appareil ni une lecture jour par jour en euros. C'est ce manque que
l'extension comble, dans un **panneau de la barre latérale**, comme
`energy_management`.

Contrat de référence : EDF **Tempo**, 12 kVA, relevé par la téléinfo (six index
cumulés : heures creuses / pleines × jours bleus / blancs / rouges). Les appareils
sont mesurés par des prises et pinces Shelly et quelques capteurs d'énergie.

L'extension ne connaît **aucun identifiant d'entité en dur** et **toute sa
configuration se fait dans l'extension** (décision de l'utilisateur) : compteurs de
la maison et appareils y sont ajoutés un par un. Elle ne lit pas la configuration
du tableau Énergie.

## 2. Objectifs, non-objectifs, anti-objectifs

**Objectifs de la version 0.1.0**

- Écran **Jour** : une journée heure par heure, coût par heure découpé par
  appareil, sur fond des périodes Tempo ; tableau du coût de chaque appareil.
- Écran **Mois** : relevé jour par jour (kWh, €, prix moyen, ruban des périodes
  Tempo), totaux par période et par appareil, projection de fin de mois.
- **Historique** : n'importe quel jour ou mois passé, aussi loin que remontent
  les statistiques longue durée. Chez l'utilisateur, la maison est connue depuis
  **avril 2022** avec son coût : contrat Base jusqu'en janvier 2024
  (`sensor.tele_index_option_base` et son coût), Tempo ensuite.
- Utilisable sur ordinateur et dans l'application HA sur téléphone.

**Non-objectifs (pistes pour `ROADMAP.md`)**

- Écran **Comparer** (deux mois côte à côte, écart volume / prix / appareil) :
  version suivante.
- Entités HA (« coût du jour » par appareil) utilisables dans des tableaux de bord
  ou des automatisations.
- Déduction de la revente solaire (0,70 €/kWh) : le coût affiché est le coût brut
  du réseau.
- Pilotage de quoi que ce soit : l'extension ne fait que lire.

**Anti-objectifs (ce qui serait un échec même si « ça marche »)**

- Afficher **0 €** pour un appareil qui n'a simplement pas de mesure (piscine sans
  données depuis juin 2026) : l'absence de mesure se dit, elle ne se maquille pas.
- Laisser un **saut de compteur** gonfler un jour ou un mois (le 07/11/2026, un
  index a sauté de 74 778 kWh en une heure).
- Recalculer le passé **aux tarifs d'aujourd'hui** : le Rouge HP valait 0,756 € en
  2025 et vaut 0,647 € aujourd'hui (voir § 5.2).
- Écrire quoi que ce soit dans Home Assistant (statistiques, entités, réglages).

## 3. Contraintes

- Home Assistant 2026.3.0 minimum (comme `energy_management`), installation par
  HACS, dépôt `D:\sources\Home Assistant\HA Integration\energy_cost`.
- Structure calquée sur `energy_management` : `custom_components/energy_cost`,
  panneau JS servi en statique et déclaré par `panel_custom`, tests `pytest` avec
  `pytest-homeassistant-custom-component` sous WSL, `hacs.json`, README,
  CHANGELOG et ROADMAP en français.
- Une seule entrée de configuration (`single_config_entry`).
- Lecture seule : statistiques longue durée du recorder et préférences du tableau
  Énergie. Aucune écriture.
- Le panneau n'utilise que les variables du thème HA (clair et sombre).

## 4. Approches envisagées

1. **Script ou paquet YAML** (capteurs modèles + `utility_meter` par appareil et
   par période). Rapide pour la maison, mais aucun historique (les capteurs
   partent de zéro), un capteur par appareil × période, et pas de vue jour par
   jour en euros sans carte personnalisée. Écarté.
2. **Extension HACS existante** (`dynamic_energy_cost`) : crée des capteurs de coût
   à partir d'un prix et d'une énergie. Pas d'historique, pas de panneau, un jeu
   de capteurs par appareil. Écarté.
3. **Extension maison avec panneau, calcul à partir des statistiques longue
   durée** : retenue par l'utilisateur. Elle donne l'historique complet sans rien
   enregistrer de neuf et un écran fait pour la question posée.

Au sein de l'approche 3, deux façons de calculer ont été pesées :

- **calcul dans le panneau (JS)** à partir de l'API statistiques du frontend :
  aucun code serveur, mais difficile à tester et refait à chaque ouverture ;
- **calcul côté serveur (Python)** exposé par une commande WebSocket, le panneau
  ne faisant qu'afficher : testable comme `energy_management`, mutualise le
  filtrage des sauts et le cache. **Retenu** (choix de conception, pas une
  décision de l'utilisateur).

## 5. Le calcul

### 5.1 Sources

- **Maison** : les **compteurs** configurés dans l'extension (§ 6). Chacun associe
  une statistique d'énergie (un index), une statistique de coût et une période
  tarifaire. Chez l'utilisateur, sept compteurs : l'index Base
  `sensor.tele_index_option_base` (avril 2022 → janvier 2024, ancien contrat) et
  les six index Tempo `sensor.tele_heures_{creuses,pleines}_jours_{bleus,blancs,rouges}`
  (depuis janvier 2024), avec leurs coûts `sensor.<index>_cost`. Ils se succèdent
  sans se chevaucher : on les additionne, un compteur sans données dans la période
  n'apporte rien. Pas de revente : le coût est celui de l'import.
- **Appareils** : les appareils configurés dans l'extension (§ 6), chacun un nom et
  une statistique d'énergie.
- **Abonnement** : un montant saisi dans les options (€ par an), affiché ramené
  au jour sous le total maison. Vide = la ligne affiche « à saisir ».

Unité : tout est demandé au recorder en kWh et en € (conversion d'unité par le
recorder si un capteur est en Wh).

### 5.2 Prix d'une heure

Les statistiques horaires donnent, pour chaque heure *h* :

- `kWh_maison(h)` = somme des variations des index de la maison ;
- `€_maison(h)` = somme des variations des statistiques de coût associées.

Les statistiques de coût sont celles que Home Assistant enregistre depuis
l'origine pour ces index (créées par le tableau Énergie, qui les a calculées au
tarif saisi à chaque instant). L'extension les **lit** ; c'est l'utilisateur qui
les désigne dans la configuration (décision de l'utilisateur, préférée à une grille
de tarifs datée qu'il aurait fallu ressaisir depuis 2022). Limite à écrire dans le
README : ces coûts ne continuent de s'enregistrer que tant que les index restent
déclarés avec leur prix dans le tableau Énergie ; si on les en retire, les heures
suivantes passent à prix inconnu.

Le **prix de l'heure** est `€_maison(h) / kWh_maison(h)`. Comme Tempo ne change de
prix qu'à l'heure pile (couleur et heures pleines à 6 h, heures creuses à 22 h),
une heure tient dans une seule période : ce rapport est le prix de la période **tel
qu'il était saisi à ce moment-là** dans HA. Vérifié : le coût enregistré donne
0,1552 €/kWh en Bleu HP en 2025 et 0,1493 en novembre 2026 (tarif actuel 0,1494),
0,756 puis 0,708 puis 0,647 en Rouge HP.

La **période** de l'heure est celle du compteur qui a augmenté (période déclarée
dans sa configuration). Elle sert à l'affichage (bandes, ruban), pas au calcul.

Les statistiques de coût couvrent toute l'histoire de la maison (Base depuis
avril 2022, Tempo depuis janvier 2024) : le tarif d'aujourd'hui n'est **jamais**
appliqué au passé.

**Heure sans import réseau** (rare aujourd'hui, la maison tire toujours au moins
~1 kWh/h ; fréquent le jour où la maison passera sur batterie en SBU) :

1. période : horloge (HP de 6 h à 22 h, HC sinon) et couleur du jour Tempo
   (6 h → 6 h), lue sur les autres heures du même jour Tempo dont un index a
   bougé — la nuit de recharge de la batterie suffit à la donner ;
2. prix : celui de cette période à l'heure la plus proche où son index a bougé,
   avec la mention « prix repris du <date> » si ce n'est pas le même jour ;
3. si rien de tout cela n'existe (avant avril 2022, statistique de coût absente) :
   **prix inconnu**, les appareils de l'heure sont affichés en kWh avec « — » en €.

### 5.3 Coût d'un appareil

`€_appareil(h) = kWh_appareil(h) × prix(h)`, sommé sur les heures du jour ou du
mois. Un appareil alimenté derrière les onduleurs est compté au prix du réseau de
l'heure (choix discuté : on veut savoir ce que l'appareil coûterait, pas d'où vient
son énergie).

**Non mesuré** = maison − somme des appareils, par heure, en kWh et en €.

S'il est négatif (appareils alimentés par la batterie ou le solaire au-delà de
l'import réseau), « Non mesuré » vaut 0 pour l'heure et l'excédent apparaît sur une
ligne **« Hors réseau (batterie, solaire) »**, en négatif, pour que le tableau
retombe sur le total maison, qui reste ce que l'on paie au réseau. Les parts sont
calculées sur la somme appareils + non mesuré. (Choix de conception.)

**Sous-compteurs** : pas de hiérarchie d'appareils en 0.1.0. Un appareil déjà
compté par un autre (un compteur de tableau qui englobe des prises) serait compté
deux fois ; le README le dit. C'est pourquoi « Reste » (`sensor.tbl_reste_energy`,
300 à 1 600 kWh par mois de janvier 2024 à juillet 2025, presque toute la maison)
ne sera pas ajouté (décision de l'utilisateur).

### 5.4 Données douteuses

- **Variation horaire négative** (compteur remplacé, remis à zéro) : comptée 0.
- **Variation horaire aberrante** : au-delà d'un plafond (15 kWh en une heure pour
  la maison, au-delà de ce qu'un 12 kVA peut tirer ; même plafond par défaut pour
  un appareil), l'heure est écartée pour cette statistique et pour son coût. Le jour
  porte la mention « saut de compteur écarté » avec la valeur écartée.
- **Pas de statistique du tout** sur la période demandée (appareil sans mesure) :
  « aucune mesure depuis <date de la dernière statistique> », jamais 0. Une
  statistique présente mais qui ne varie pas vaut bien 0.

### 5.5 Jour, mois, aujourd'hui

- Un jour est le **jour civil** de 0 h à 24 h, heure de Paris (23 ou 25 heures aux
  changements d'heure). Il mêle deux couleurs Tempo (bascule à 6 h) : c'est ce
  que montrent les bandes et le ruban.
- **Aujourd'hui** s'affiche jusqu'à la dernière heure compilée par le recorder
  (« jusqu'à 17 h »).
- **Projection de fin de mois** : coût du mois à date ÷ jours écoulés × jours du
  mois (jours complets seulement).
- **Comparaison** dans la phrase d'en-tête : la veille pour un jour, le même mois de
  l'année précédente pour un mois, au tarif de l'époque.

## 6. Configuration

Toute la configuration est dans l'extension (décision de l'utilisateur). Deux sortes
d'éléments s'y ajoutent, se modifient et se suppriment depuis l'interface, comme
des sous-entrées de l'entrée unique :

- **Compteur de la maison** : statistique d'énergie (sélecteur limité aux
  statistiques en kWh avec somme), statistique de coût (préremplie avec
  `<index>_cost` quand elle existe, modifiable, facultative), période tarifaire
  (Base, Bleu HC, Bleu HP, Blanc HC, Blanc HP, Rouge HC, Rouge HP). Sans
  statistique de coût, les heures de ce compteur sont à prix inconnu.
- **Appareil** : nom et statistique d'énergie. Chez l'utilisateur : congélateur,
  piscine, IRVE, lave-vaisselle, lave-linge (`sensor.shelly_plug_12_energy`, la
  mesure vivante), sèche-linge, Ryzen, Freebox, NUC, QNAP, pompe de relevage, PAC
  eau, DESU, PAC air… Pas « Reste ».

**Assistant de configuration** : crée l'entrée unique et, pour éviter sept saisies,
propose en une étape les statistiques d'énergie qui ont une statistique de coût
jumelle (`<id>_cost`), cochées ; l'utilisateur indique la période de chacune, et un
compteur est créé par ligne cochée (choix de conception). Les appareils s'ajoutent
ensuite un par un.

**Options** : montant de l'abonnement (€ par an) et plafond de saut de compteur
(15 kWh/h par défaut).

## 7. Le panneau

Référence visuelle : canevas Claude Design
<https://claude.ai/artifact/HpVTZeEayuwtrFXUkqRpJF> (écrans Jour et Mois,
ordinateur et téléphone, chiffres réels de novembre 2026). Les maquettes HTML
Impeccable de `D:\sources\Home Assistant\mcp\.impeccable\mocks\decision\energy-cost\`
sont l'étape précédente.

Commun : barre d'onglets **Jour / Mois**, navigation précédent / suivant et
« Aujourd'hui », en-tête en une phrase (« Jeudi 26 novembre, jour rouge : 15,36 €
pour 33,4 kWh. ») suivie d'une ligne d'explication. Le panneau s'ouvre sur
**aujourd'hui**, journée en cours.

**Jour**

- Graphique en barres empilées, une barre par heure, un segment par appareil plus
  « Non mesuré » (hachuré) en haut ; bandes de fond par période Tempo avec leur
  prix. Bascule € / kWh.
- Un clic sur une heure affiche son détail : coût, kWh, période, prix, et la part
  de chaque appareil.
- Tableau « Ce que chaque appareil a coûté », trié par coût : kWh, €, part ;
  « Non mesuré » en ligne à part ; total maison et abonnement en pied ; appareils
  sans mesure signalés.

**Mois**

- Une ligne par jour, du plus récent au plus ancien : jour, ruban de 24 cases aux
  couleurs Tempo, kWh, barre de coût, €, prix moyen. Un clic ouvre le jour.
- Colonne : coût par période Tempo ; coût par appareil (calculé heure par heure,
  pas au prix moyen comme dans la maquette).
- Filtre « Maison entière » ou un appareil : le relevé montre alors cet appareil.

**Téléphone** : même contenu empilé ; légende des périodes au-dessus du graphique
(la bande Rouge HC, deux heures, est trop étroite pour son libellé).

Couleurs : périodes Tempo bleu / blanc / rouge, foncé pour HP et clair pour HC ;
appareils dans une palette distincte, différenciée aussi par la clarté.

## 8. Architecture

- `__init__.py` : installe la commande WebSocket et le panneau.
- `calcul.py` (nom au choix du constructeur) : fonctions pures — variations
  horaires, filtrage, prix de l'heure, coûts par appareil, agrégats jour et mois.
  L'essentiel des tests est ici.
- `sources.py` : lecture des statistiques des compteurs et appareils configurés
  (`statistics_during_period`, période `hour`, types `change`, dans l'exécuteur du
  recorder).
- `websocket.py` : `energy_cost/day` (date) et `energy_cost/month` (année, mois)
  renvoient le JSON prêt à afficher.
- `frontend.py` + `frontend/energy_cost_panel.js` : panneau `energy-cost`, même
  mécanique que `energy_management` (version dans l'adresse du module).
- `config_flow.py`, `strings.json`, `translations/{fr,en}.json`.
- Cache en mémoire des jours passés complets (ils ne changent plus) ; aujourd'hui
  est toujours recalculé.

## 9. Tests et vérification

- Tests unitaires du calcul sur des séries réelles : le 26/11/2026 (15,36 € pour
  33,43 kWh, Rouge HP 13,62 €), le saut du 07/11/2026, une remise à zéro, une heure
  sans consommation, un appareil sans statistique, un changement d'heure.
- Tests de la commande WebSocket et du parcours de configuration.
- Vérification en vrai : le coût maison d'un jour et d'un mois doit égaler celui
  du tableau Énergie au centime près.

## 10. Laissé au constructeur

- Noms des modules et du format JSON échangé avec le panneau.
- Choix de la bibliothèque de graphique (aucune, SVG ou HTML à la main, comme
  `energy_management`, est préférable).
- Stratégie de cache au-delà du principe du § 8.
- Textes anglais de l'interface.
