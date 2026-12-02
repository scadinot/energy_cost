# Changelog

Toutes les évolutions notables de cette intégration sont consignées dans ce fichier.

Le format suit [Keep a Changelog](https://keepachangelog.com/fr/1.1.0/) et le projet adhère au [Semantic Versioning](https://semver.org/lang/fr/).

## [Non publié]

## [0.3.2] - 2026-12-02

Corrections issues de la relecture complète du code (PR #1).

### Corrigé

- Prix repris : chaque jour cherche son prix de référence dans les 60 jours qui précèdent **sa** fenêtre, et non plus celle du premier jour demandé. Sur un mois, un prix relevé en cours de mois sert donc aux jours suivants. La borne des 60 jours tombe au début du jour.
- Relevé du mois : un appareil muet garde la date de sa dernière mesure, comme lorsqu'il est lu seul. Un saut au-delà du plafond ne compte pas comme une mesure.
- Totaux par période : un coût enregistré dans une heure sans kWh est compté. La somme des périodes égale le total de la maison.
- Panneau : la journée en cours est relue même juste après minuit, avant sa première heure compilée.
- Panneau : un filtre du mois devenu introuvable ramène à la maison entière au lieu d'afficher « aucune mesure ».
- Panneau : dans le détail d'une heure, un coût inconnu s'affiche « — » et non « 0,00 € ».
- Panneau : un groupe sans mesure de tout le mois se déplie quand même.
- Panneau : pour les lecteurs d'écran, une ligne du mois annonce aussi kWh et coût.
- Configuration : la statistique de coût d'un compteur doit être un total en euros avec somme. Choisir l'index d'énergie à sa place, ce qui donnait un prix fictif de 1 €/kWh, est refusé avec un message sur ce champ.

## [0.3.1] - 2026-12-01

### Corrigé

- Écran Configuration sur téléphone : la ligne entière d'un membre de groupe (nom, statistique, prix, état) est décalée sous son groupe, et plus seulement son nom.

## [0.3.0] - 2026-12-01

### Ajouté

- Panneau : écran **Configuration**, à côté de Jour et Mois. Il montre ce que le calcul utilise, en arborescence : les compteurs de la maison avec le prix du kWh tel que HA l'a compté, les groupes avec leurs membres et la règle de leur reste, puis les appareils hors groupe.
  - Chaque ligne donne sa statistique et l'état de sa mesure : « à jour », « muet depuis le… » (plus de 3 h de retard sur la maison, ou sur l'heure actuelle pour les compteurs de la maison) ou « jamais mesuré ». Le résumé en tête compte les mesures muettes.
  - Un lien ouvre la page de l'intégration dans les Paramètres pour modifier la configuration.
- Commande WebSocket `energy_cost/config`, en lecture seule.

## [0.2.1] - 2026-11-30

### Modifié

- Manifeste : `integration_type` déclaré à `service` (l'extension calcule à partir des statistiques, elle ne pilote aucun appareil).

## [0.2.0] - 2026-11-30

### Ajouté

- **Groupes d'appareils** (« Ajouter un groupe ») : un groupe réunit des appareils déjà ajoutés, avec un compteur englobant facultatif et un nom pour son reste. Exemple : Informatique, compteur de la prise du bureau, avec l'écran pour membre et « PC Ryzen » pour reste.
  - Avec un compteur, le groupe vaut à chaque heure le plus grand du compteur et de la somme de ses membres ; le reste est la différence, jamais négative.
  - Sans compteur, ou quand son compteur ne mesure rien ce jour-là, le groupe vaut la somme de ses membres.
- Panneau : un groupe est une ligne dépliable dans les tableaux du jour et du mois ; le graphique du jour empile un segment par groupe ; le relevé du mois peut afficher un groupe, un membre ou un reste.

### Corrigé

- Un appareil déjà mesuré par un compteur englobant n'est plus compté deux fois, à condition de déclarer ce compteur comme groupe : « Non mesuré » ne compte que les groupes et les appareils hors groupe.

## [0.1.1] - 2026-11-29

### Corrigé

- Assistant de configuration : seules les statistiques dont la période se devine (index de la téléinfo) sont cochées d'office. Les autres statistiques qui ont un coût, comme un compteur de gaz, restent proposées mais décochées : cochées par mégarde, elles s'ajoutaient à l'électricité de la maison.

## [0.1.0] - 2026-11-29

### Ajouté

- Panneau latéral **Energy Cost**, avec deux écrans :
  - **Jour** : coût et consommation heure par heure, découpés par appareil, sur fond des périodes Tempo, avec une bascule € / kWh et le détail d'une heure ;
  - **Mois** : relevé jour par jour avec un ruban des périodes, les totaux par période et par appareil, une projection de fin de mois et une comparaison avec l'année précédente.
- Calcul sur l'historique complet des statistiques longue durée. Le prix de chaque heure vient des coûts enregistrés : le tarif d'aujourd'hui n'est jamais appliqué au passé.
- « Non mesuré » (maison moins appareils) et « Hors réseau (batterie, solaire) » quand des appareils dépassent l'import.
- Sauts de compteur écartés au-delà d'un plafond (15 kWh en une heure par défaut). Variations négatives comptées 0. Appareil sans mesure signalé, jamais compté 0.
- Configuration dans l'extension :
  - compteurs de la maison proposés d'après leur statistique de coût jumelle ;
  - appareils ajoutés un par un ;
  - options : abonnement annuel et plafond.
- Commandes WebSocket `energy_cost/day` et `energy_cost/month`, avec un cache des jours finis.
