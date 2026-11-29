# Changelog

Toutes les évolutions notables de cette intégration sont consignées dans ce fichier.

Le format suit [Keep a Changelog](https://keepachangelog.com/fr/1.1.0/) et le projet adhère au [Semantic Versioning](https://semver.org/lang/fr/).

## [Non publié]

### Modifié

- Manifeste : `integration_type` déclaré à `service` (l'extension calcule à partir des statistiques, elle ne pilote aucun appareil).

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
