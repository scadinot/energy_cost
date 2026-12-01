# Energy Cost — écran « Configuration » (0.3.0)

Conception courte, 01/12/2026.

## Pourquoi

La page de l'intégration dans Paramètres › Appareils et services est dessinée par
Home Assistant. Elle range toutes les sous-entrées (compteurs, appareils, groupes)
par ordre alphabétique, avec un titre et un sous-titre fixe par type. On n'y voit
ni qui appartient à quel groupe, ni quelle statistique est derrière une ligne, ni
si elle est encore mesurée. L'extension ne peut pas modifier cette page.

L'utilisateur a choisi d'ajouter au panneau Energy Cost un troisième écran, à
côté de Jour et Mois, qui montre la configuration en arborescence (option B).

## Approches

- **A. Titres enrichis sur la page HA** (« Odyssey — dans Informatique ») :
  écartée. L'ordre reste alphabétique, les titres longs sont coupés, et il faut
  réécrire les titres des appareils à chaque changement de groupe.
- **B. Écran « Configuration » dans le panneau** : retenue par l'utilisateur.
  Arborescence lisible, état de chaque mesure. L'écran se contente d'afficher ;
  on modifie toujours depuis la page HA.

## Objectifs, non-objectifs, anti-objectifs

**Objectifs**
- Voir d'un coup d'œil les compteurs de la maison, les groupes avec leurs
  membres et leur reste, et les appareils hors groupe.
- Pour chaque ligne : la statistique utilisée et l'état de la mesure (à jour, ou
  muette depuis telle date, ou jamais mesurée).
- Pour chaque compteur de la maison : le prix du kWh tel que HA l'a réellement
  compté (statistique `<index>_cost`).
- Rendre visibles les capteurs muets (Shelly EM 3 et EM 4 aujourd'hui).

**Non-objectifs**
- Modifier la configuration depuis le panneau : un lien renvoie vers la page HA.
- Montrer les entités de prix (`input_number.tarif_*`) : l'extension ne les
  lit pas ; elle lit les coûts que HA a enregistrés.
- Nouvelle entité HA.

**Anti-objectifs**
- Un écran qui affiche autre chose que ce que le calcul utilise vraiment.
- Ralentir les écrans Jour et Mois.

## Ce qui est affiché

L'écran montre **ce que le calcul utilise**, c'est-à-dire la configuration lue au
chargement (`EnergyCostData`). Les membres orphelins et les groupes vides sans
compteur, ignorés par le calcul, n'y figurent pas.

```
Configuration                       Modifier dans Paramètres ›
7 compteurs · 2 groupes · 19 appareils · ⚠ 2 mesures muettes

Maison
  ■ Bleu HC    sensor.…creuses_jours_bleus   0,1232 €/kWh   ✓ à jour
  ■ Bleu HP    sensor.…pleines_jours_bleus   0,1494 €/kWh   ✓ à jour
  …
  Abonnement annuel 245,00 € · plafond de saut 15 kWh

Groupes
  ● Piscine        sensor.shelly_em_3_channel_1_energy   ⚠ muet depuis le 12 juin
      ● Pompe filtration  sensor.…                          ✓ à jour
      ● DESU              sensor.…                          ✓ à jour
      …
      Autres = Piscine − membres (quand le compteur du groupe est mesuré)
  ● Informatique   sensor.ryzen_energy                    ✓ à jour
      ● Écran Samsung Odyssey …
      ● PC Ryzen …
      Autres = Informatique − membres

Appareils seuls
  ● Congélateur    sensor.…   ✓ à jour
  …
```

- Compteurs dans l'ordre des périodes (Base, Bleu HC… Rouge HP), avec la pastille
  de couleur de la période déjà utilisée par le panneau.
- Groupes et appareils seuls par ordre alphabétique, avec la même pastille que
  dans les écrans Jour et Mois (même règle de couleur) ; membres en pastille
  claire, triés par nom.
- Un groupe sans compteur affiche « pas de compteur : total = somme des
  membres, pas de reste ».
- Prix : celui du dernier jour des 60 derniers où la période a servi, avec sa
  date (« au 30 novembre »). Pas de prix connu : « — ».
- Abonnement « non renseigné » s'il manque.

### État d'une mesure

`derniere` = fin de la dernière ligne horaire de la statistique (recorder).
`reference` = la plus récente des lignes horaires des compteurs de la maison.

| Cas | Affichage |
|---|---|
| `derniere` ≥ `reference` − 3 h (compteurs de la maison : ≥ `maintenant` − 3 h) | ✓ à jour |
| `derniere` plus ancienne | ⚠ muet depuis le <date de `derniere`> |
| aucune ligne | ⚠ jamais mesuré |
| maison jamais mesurée | pas d'état pour personne |

Le compte « mesures muettes » en tête additionne les lignes en ⚠.

Ajout après relecture : les compteurs de la maison se comparent à l'heure
actuelle (`maintenant`, fournie par la commande), sinon une téléinfo arrêtée
resterait « à jour » indéfiniment, puisque `reference` gèle avec elle.

## Commande WebSocket `energy_cost/config`

Sans paramètre. Lecture seule, pas de cache (une lecture de dernière ligne par
statistique et une lecture journalière sur 60 jours pour les prix). Renvoie :

```
{
  "reference": "2026-12-01T10:00:00+00:00" | null,
  "maintenant": "2026-12-01T11:30:00+01:00",
  "abonnement_annuel": 245.0 | null,
  "plafond_kwh": 15.0,
  "compteurs": [{"periode", "stat_energie", "stat_cout", "prix", "prix_date", "derniere"}],
  "groupes":   [{"id", "nom", "stat_energie", "nom_reste", "derniere",
                 "membres": [{"id", "nom", "stat_energie", "derniere"}]}],
  "appareils": [{"id", "nom", "stat_energie", "derniere"}]
}
```

`appareils` ne contient que les appareils hors groupe. Dates en ISO 8601 ;
l'état (à jour / muet) est décidé par le panneau à partir de `derniere` et
`reference`, pour garder la commande factuelle.

## Panneau

- Troisième bouton « Configuration » dans la barre Jour / Mois.
- Chargé à chaque ouverture de l'écran (pas de minuterie).
- Lien « Modifier dans Paramètres » vers `/config/integrations/integration/energy_cost`.
- Sur mobile, la colonne statistique passe sous le nom.

## Livraison

Version 0.3.0, branche `claude/vue-configuration`, PR vers `main` avec relecture
Copilot en français et CI verte. README (section sur l'écran) et CHANGELOG.

## Laissé au constructeur

- Mise en page exacte (tableau ou liste) et icônes d'état, dans le style des
  écrans existants.
- Découpage du code Python (fonction pure qui construit la réponse à partir de
  `EnergyCostData`, des dernières lignes et des prix, testée sans HA).
