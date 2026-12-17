# Changelog

Toutes les évolutions notables de cette intégration sont consignées dans ce fichier.

Le format suit [Keep a Changelog](https://keepachangelog.com/fr/1.1.0/) et le projet adhère au [Semantic Versioning](https://semver.org/lang/fr/).

## [Non publié]

## [0.5.3] - 2026-12-17

### Corrigé

- En revenant sur un onglet du navigateur resté en arrière-plan, le panneau affichait « Données indisponibles : [object Object] » jusqu'à un F5 ou un clic sur « Aujourd'hui ». Home Assistant coupe sa connexion quand l'onglet est caché, et l'actualisation automatique du jour tombait pendant la coupure. Le message dit maintenant « connexion à Home Assistant perdue », et l'écran se relit seul dès que la connexion revient. Une écriture coupée de la même façon affiche aussi ce message.

## [0.5.2] - 2026-12-04

### Corrigé

- Configuration : la poignée « ⋮⋮ » devant chaque carte d'appareil laissait croire qu'on pouvait changer l'ordre des cartes dans une colonne. Cet ordre ne compte pas, puisque Jour et Mois trient par valeur. La poignée disparaît ; la main « attraper » au survol reste, et une ligne au-dessus des colonnes dit ce que fait le glisser : « Glissez un appareil vers une autre colonne pour changer son groupe. »

## [0.5.1] - 2026-12-04

### Corrigé

- Fiches : la recherche de mesure ne montrait pas ce qu'elle trouvait. Elle réduisait bien la liste, mais la liste restait fermée sur la mesure choisie et rien ne changeait à l'écran. Les mesures trouvées s'affichent maintenant sous le champ pendant la frappe ; un clic ou un toucher en choisit une. Au clavier, les flèches passent de la recherche aux résultats, Entrée choisit et Échap revient à la recherche. Les lecteurs d'écran annoncent le nombre de mesures trouvées.

## [0.5.0] - 2026-12-02

### Ajouté

- Fiches d'appareil, de groupe et de compteur : une recherche au-dessus de la liste des mesures la réduit pendant la frappe. Elle porte sur le nom et l'identifiant, sans casse ni accents, et chaque mot tapé doit apparaître. La mesure choisie reste toujours dans la liste. Échap vide la recherche avant de fermer la fiche.

## [0.4.1] - 2026-12-02

### Corrigé

- Écran Configuration : le nom d'un appareil accompagné d'une alerte longue (« ⚠ muet depuis le … ») s'affichait lettre par lettre, à la verticale. Le nom garde maintenant sa ligne et l'alerte passe en dessous.

## [0.4.0] - 2026-12-02

**Faites une sauvegarde de Home Assistant avant de mettre à jour.** La configuration change de forme et ne se défait pas : revenir en 0.3.x demande de restaurer cette sauvegarde.

### Ajouté

- Écran **Configuration** du panneau : c'est désormais le seul configurateur de l'extension.
  - Les groupes sont des colonnes : « Appareils seuls », un groupe par colonne, puis une zone « Nouveau groupe ». Glisser un appareil vers une colonne le change de groupe ; la carte reste à sa place, grisée, pendant l'enregistrement et revient en cas d'erreur.
  - Bandeau **Nouvelles mesures** (administrateur) : les mesures en kWh de HA pas encore suivies. « Suivre » crée un appareil, « Masquer » retire la mesure de la liste, « Voir les masquées » la réaffiche. Une mesure peut aussi être glissée dans un groupe.
  - Fiches de compteur, d'appareil, de groupe et de réglages (abonnement, plafond), avec suppression confirmée. Une erreur s'affiche sous le champ concerné.
  - Un groupe vide (sans compteur ni membre) est gardé et affiché, avec une pastille neutre. Le calcul l'ignore.
  - Sur téléphone, pas de glisser : on passe par les fiches et par les boutons « Suivre » et « Masquer ».
  - Hors administrateur, l'écran est en lecture seule : aucune fiche ne s'ouvre.
- Une modification est prise en compte tout de suite, sans recharger l'extension ni le panneau.

### Modifié

- La configuration est un seul document dans les options de l'entrée (compteurs, appareils, groupes, abonnement, plafond, mesures masquées). Les identifiants existants sont gardés.
- La page de l'intégration, dans Paramètres, ne montre plus que l'entrée. L'assistant d'installation écrit le document et renvoie au panneau pour la suite.
- Un appareil ou un groupe ne peut plus reprendre l'index ou la statistique de coût d'un compteur de la maison.

### Retiré

- Les sous-entrées « compteur », « appareil » et « groupe » de la page Paramètres.
- Le bouton « Configurer » (options) : abonnement et plafond se règlent dans l'écran Configuration.
- Le lien « Modifier dans Paramètres » de l'écran Configuration.
- Le refus d'un groupe sans membre : un groupe vide est maintenant permis.

### Migration

- À la mise à jour, l'entrée passe en version 2 : les sous-entrées et les options sont remplacées par le document, puis les sous-entrées sont retirées. Les membres disparus d'un groupe sont écartés ; les groupes devenus vides sont gardés.
- L'ancienne forme est gardée en copie dans les données de l'entrée (`avant_0_4`).
- Il n'y a pas de retour en arrière par l'interface : une 0.3.x refuse une entrée en version 2. Pour revenir en 0.3.x, restaurez la sauvegarde faite avant la mise à jour.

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
