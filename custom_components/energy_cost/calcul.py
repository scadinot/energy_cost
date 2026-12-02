"""Calcul pur : séries horaires, prix de chaque heure, agrégats jour et mois.

Aucune dépendance à Home Assistant ici : les séries arrivent déjà lues par
`sources.py`, ce module ne fait que compter.
"""
from __future__ import annotations

from dataclasses import dataclass
from datetime import date, datetime, time, timedelta, timezone
from zoneinfo import ZoneInfo

# Début de l'heure (timestamp UTC) → variation de la statistique sur l'heure.
Serie = dict[float, float]

UNE_HEURE = timedelta(hours=1)
DEBUT_HP = 6  # heures pleines et nouveau jour Tempo
FIN_HP = 22  # heures creuses


@dataclass(frozen=True)
class Compteur:
    """Un index de la maison, sa statistique de coût et sa période tarifaire."""

    stat_energie: str
    stat_cout: str | None
    periode: str
    id: str = ""


@dataclass(frozen=True)
class Appareil:
    """Un appareil mesuré."""

    id: str
    nom: str
    stat_energie: str


@dataclass(frozen=True)
class Groupe:
    """Appareils réunis, avec ou sans compteur englobant (spec groupes § 4)."""

    id: str
    nom: str
    stat_energie: str | None
    membres: tuple[str, ...]
    nom_reste: str = "Autres"


def id_reste(groupe_id: str) -> str:
    """Identifiant de la ligne de reste d'un groupe."""
    return f"{groupe_id}:reste"


@dataclass(frozen=True)
class Saut:
    """Variation horaire écartée parce qu'au-delà du plafond."""

    statistic_id: str
    debut: datetime
    valeur: float


def nettoyer(statistic_id: str, serie: Serie, plafond: float) -> tuple[Serie, list[Saut]]:
    """Compte 0 une variation négative et écarte celles au-delà du plafond."""
    propre: Serie = {}
    sauts: list[Saut] = []
    for debut, valeur in serie.items():
        if valeur is None:
            continue
        if valeur > plafond:
            sauts.append(
                Saut(statistic_id, datetime.fromtimestamp(debut, timezone.utc), valeur)
            )
            continue
        propre[debut] = max(valeur, 0.0)
    return propre, sauts


def heures_du_jour(jour: date, tz: ZoneInfo) -> list[datetime]:
    """Débuts d'heure locaux du jour civil, de 0 h au lendemain 0 h exclu.

    On avance d'une heure en UTC pour traverser les changements d'heure sans
    doublon ni trou (23 ou 25 heures).
    """
    debut = datetime.combine(jour, time(0), tz).astimezone(timezone.utc)
    fin = datetime.combine(jour + timedelta(days=1), time(0), tz).astimezone(
        timezone.utc
    )
    heures = []
    courant = debut
    while courant < fin:
        heures.append(courant.astimezone(tz))
        courant += UNE_HEURE
    return heures


def jour_tempo(debut: datetime) -> date:
    """Date du jour Tempo (6 h → 6 h) auquel appartient une heure locale."""
    if debut.hour < DEBUT_HP:
        return debut.date() - timedelta(days=1)
    return debut.date()


# Période → (prix, date du jour d'où il vient).
PrixReference = dict[str, tuple[float, date]]


@dataclass(frozen=True)
class PrixHeure:
    """Période, prix et import de la maison pour une heure."""

    periode: str | None
    prix: float | None
    source: str  # "mesure", "repris" ou "inconnu"
    repris_du: date | None
    maison_kwh: float
    maison_eur: float | None


def _couleur(periode: str) -> str | None:
    """Couleur Tempo d'une période (`None` pour `base`)."""
    return None if periode == "base" else periode.split("_")[0]


def _est_hp(debut: datetime) -> bool:
    return DEBUT_HP <= debut.hour < FIN_HP


def _prix_mesures(
    compteurs: list[Compteur], energie: dict[str, Serie], couts: dict[str, Serie]
) -> dict[str, list[tuple[float, float]]]:
    """Pour chaque période, (heure, € ÷ kWh) des heures où son index a bougé."""
    cumul: dict[str, dict[float, list[float]]] = {}
    for compteur in compteurs:
        if compteur.stat_cout is None:
            continue
        cout = couts.get(compteur.stat_energie, {})
        for debut, kwh in energie.get(compteur.stat_energie, {}).items():
            eur = cout.get(debut)
            if kwh <= 0 or eur is None:
                continue
            somme = cumul.setdefault(compteur.periode, {}).setdefault(debut, [0.0, 0.0])
            somme[0] += kwh
            somme[1] += eur
    return {
        periode: sorted((debut, eur / kwh) for debut, (kwh, eur) in heures.items())
        for periode, heures in cumul.items()
    }


def _kwh_par_jour_tempo(
    compteurs: list[Compteur], energie: dict[str, Serie], tz: ZoneInfo
) -> dict[date, dict[str, float]]:
    """kWh importés par période, pour chaque jour Tempo de la fenêtre."""
    par_jour: dict[date, dict[str, float]] = {}
    for compteur in compteurs:
        for debut, kwh in energie.get(compteur.stat_energie, {}).items():
            if kwh <= 0:
                continue
            jour = jour_tempo(datetime.fromtimestamp(debut, tz))
            periodes = par_jour.setdefault(jour, {})
            periodes[compteur.periode] = periodes.get(compteur.periode, 0.0) + kwh
    return par_jour


def _couleur_du_jour(kwh_du_jour: dict[str, float]) -> str | None:
    """Couleur d'un jour Tempo : celle qui a le plus importé ; `base` à défaut."""
    par_couleur: dict[str, float] = {}
    for periode, kwh in kwh_du_jour.items():
        couleur = _couleur(periode)
        if couleur is not None:
            par_couleur[couleur] = par_couleur.get(couleur, 0.0) + kwh
    if par_couleur:
        return max(par_couleur, key=par_couleur.__getitem__)
    if "base" in kwh_du_jour:
        return "base"
    return None


def _periode_sans_import(debut: datetime, kwh_du_jour: dict[str, float]) -> str | None:
    """Période d'une heure sans import : couleur du jour Tempo et horloge."""
    couleur = _couleur_du_jour(kwh_du_jour)
    if couleur is None or couleur == "base":
        return couleur
    return f"{couleur}_{'hp' if _est_hp(debut) else 'hc'}"


def prix_des_heures(
    heures: list[datetime],
    compteurs: list[Compteur],
    energie: dict[str, Serie],
    couts: dict[str, Serie],
    references: PrixReference,
) -> dict[datetime, PrixHeure]:  # clés en UTC
    """Période et prix de chaque heure (spec § 5.2).

    `energie` et `couts` sont indexés par l'index (`stat_energie`) du compteur
    et couvrent la fenêtre veille 6 h → lendemain 6 h.

    Les clés sont les débuts d'heure en UTC : en heure locale, les deux « 2 h »
    du passage à l'heure d'hiver seraient égales et l'une écraserait l'autre.
    """
    if not heures:
        return {}
    tz = heures[0].tzinfo
    mesures = _prix_mesures(compteurs, energie, couts)
    par_jour = _kwh_par_jour_tempo(compteurs, energie, tz)
    resultat: dict[datetime, PrixHeure] = {}

    for debut in heures:
        instant = debut.timestamp()
        cle = debut.astimezone(timezone.utc)
        bouges = []
        for compteur in compteurs:
            kwh = energie.get(compteur.stat_energie, {}).get(instant, 0.0)
            if kwh > 0:
                bouges.append((compteur, kwh))
        maison_kwh = sum(kwh for _, kwh in bouges)
        # Coûts enregistrés par les index qui n'ont pas bougé dans l'heure : les
        # statistiques arrondies en portent parfois quelques centimes. On les
        # garde pour retomber, au centime près, sur le coût enregistré.
        bouges_ids = {c.stat_energie for c, _ in bouges}
        cout_seul = sum(
            couts.get(c.stat_energie, {}).get(instant) or 0.0
            for c in compteurs
            if c.stat_cout and c.stat_energie not in bouges_ids
        )

        if bouges:
            periode = max(bouges, key=lambda b: b[1])[0].periode
            kwh_prix = eur_prix = 0.0
            for compteur, kwh in bouges:
                eur = (
                    couts.get(compteur.stat_energie, {}).get(instant)
                    if compteur.stat_cout
                    else None
                )
                if eur is not None:
                    kwh_prix += kwh
                    eur_prix += eur
            if kwh_prix > 0:
                eur_prix += cout_seul
                prix = eur_prix / kwh_prix
                eur_maison = eur_prix + (maison_kwh - kwh_prix) * prix
                resultat[cle] = PrixHeure(
                    periode, prix, "mesure", None, maison_kwh, eur_maison
                )
            else:
                resultat[cle] = PrixHeure(
                    periode, None, "inconnu", None, maison_kwh, None
                )
            continue

        # Rien importé : la période vient du jour Tempo, le prix d'une autre heure.
        periode = _periode_sans_import(debut, par_jour.get(jour_tempo(debut), {}))
        prix, source, repris_du = None, "inconnu", None
        if periode is not None and mesures.get(periode):
            proche, prix = min(mesures[periode], key=lambda m: abs(m[0] - instant))
            jour_proche = datetime.fromtimestamp(proche, tz).date()
            if jour_proche == debut.date():
                source = "mesure"
            else:
                source, repris_du = "repris", jour_proche
        elif periode is not None and periode in references:
            prix, repris_du = references[periode]
            source = "repris"
        resultat[cle] = PrixHeure(periode, prix, source, repris_du, 0.0, cout_seul)

    return resultat


@dataclass(frozen=True)
class Mesure:
    """Séries brutes lues dans le recorder.

    `series` : par identifiant de statistique (index, coûts, appareils).
    `derniere` : pour un appareil sans ligne dans la fenêtre, fin de sa
    dernière statistique connue (`None` = jamais mesuré).
    """

    series: dict[str, Serie]
    derniere: dict[str, datetime | None]


def _somme(valeurs: list[tuple[float, float | None]]) -> float | None:
    """Somme des € ; inconnue dès qu'une heure qui consomme n'a pas de prix."""
    total = 0.0
    for kwh, eur in valeurs:
        if eur is None:
            if kwh > 0:
                return None
            continue
        total += eur
    return total


def jours_annee(annee: int) -> int:
    """Nombre de jours de l'année (365 ou 366)."""
    return (date(annee + 1, 1, 1) - date(annee, 1, 1)).days


def _iso(instant: datetime | None, tz: ZoneInfo) -> str | None:
    return None if instant is None else instant.astimezone(tz).isoformat()


def _nettoyer_tout(
    compteurs: list[Compteur],
    appareils: list[Appareil],
    mesure: Mesure,
    plafond: float,
    groupes: tuple[Groupe, ...] = (),
) -> tuple[dict[str, Serie], dict[str, Serie], dict[str, Serie], dict[str, Serie], list[Saut]]:
    """Nettoie index, coûts et appareils ; un saut écarte l'heure de l'index et de son coût."""
    sauts: list[Saut] = []
    energie: dict[str, Serie] = {}
    couts: dict[str, Serie] = {}
    for compteur in compteurs:
        propre, ecartes = nettoyer(
            compteur.stat_energie, mesure.series.get(compteur.stat_energie, {}), plafond
        )
        energie[compteur.stat_energie] = propre
        sauts.extend(ecartes)
        if compteur.stat_cout is not None:
            exclus = {s.debut.timestamp() for s in ecartes}
            couts[compteur.stat_energie] = {
                t: v
                for t, v in mesure.series.get(compteur.stat_cout, {}).items()
                if t not in exclus and v is not None
            }
    series_app: dict[str, Serie] = {}
    for appareil in appareils:
        propre, ecartes = nettoyer(
            appareil.stat_energie, mesure.series.get(appareil.stat_energie, {}), plafond
        )
        series_app[appareil.id] = propre
        sauts.extend(ecartes)
    series_grp: dict[str, Serie] = {}
    for groupe in groupes:
        if groupe.stat_energie is None:
            series_grp[groupe.id] = {}
            continue
        propre, ecartes = nettoyer(
            groupe.stat_energie, mesure.series.get(groupe.stat_energie, {}), plafond
        )
        series_grp[groupe.id] = propre
        sauts.extend(ecartes)
    return energie, couts, series_app, series_grp, sauts


def _ligne_heure(
    debut: datetime,
    p: PrixHeure,
    appareils: list[Appareil],
    mesures: dict[str, bool],
    series_app: dict[str, Serie],
    groupes: tuple[Groupe, ...] = (),
    compteur_grp: dict[str, bool] | None = None,
    series_grp: dict[str, Serie] | None = None,
) -> dict:
    """Une heure : maison, appareils, groupes, non mesuré et hors réseau.

    Seul le premier niveau (groupes, appareils hors groupe) entre au bilan.
    """
    instant = debut.timestamp()
    compteur_grp = compteur_grp or {}
    series_grp = series_grp or {}

    def valeur(kwh: float) -> dict:
        return {"kwh": kwh, "eur": None if p.prix is None else kwh * p.prix}

    par_appareil = {}
    for appareil in appareils:
        if mesures[appareil.id]:
            par_appareil[appareil.id] = valeur(series_app[appareil.id].get(instant, 0.0))
    dans_groupe = set()
    premier: list[dict] = []
    for groupe in groupes:
        dans_groupe.update(groupe.membres)
        membres = [par_appareil[m]["kwh"] for m in groupe.membres if m in par_appareil]
        somme = sum(membres)
        if compteur_grp.get(groupe.id):
            compteur = series_grp[groupe.id].get(instant, 0.0)
            par_appareil[groupe.id] = valeur(max(compteur, somme))
            par_appareil[id_reste(groupe.id)] = valeur(max(compteur - somme, 0.0))
        elif membres:
            par_appareil[groupe.id] = valeur(somme)
        else:
            continue
        premier.append(par_appareil[groupe.id])
    premier.extend(
        par_appareil[a.id] for a in appareils if a.id in par_appareil and a.id not in dans_groupe
    )
    app_kwh = 0.0
    app_eur: float | None = 0.0
    for v in premier:
        app_kwh += v["kwh"]
        if v["eur"] is None:
            if v["kwh"] > 0:
                app_eur = None
        elif app_eur is not None:
            app_eur += v["eur"]
    ecart_kwh = p.maison_kwh - app_kwh
    ecart_eur = None if p.maison_eur is None or app_eur is None else p.maison_eur - app_eur
    if ecart_kwh < 0:
        non_kwh, hors_kwh = 0.0, -ecart_kwh
        non_eur, hors_eur = 0.0, None if ecart_eur is None else -ecart_eur
    else:
        non_kwh, hors_kwh = ecart_kwh, 0.0
        non_eur, hors_eur = ecart_eur, 0.0
    return {
        "debut": debut.isoformat(),
        "heure": debut.hour,
        "periode": p.periode,
        "prix": p.prix,
        "prix_source": p.source,
        "prix_repris_du": None if p.repris_du is None else p.repris_du.isoformat(),
        "maison_kwh": p.maison_kwh,
        "maison_eur": p.maison_eur,
        "appareils": par_appareil,
        "non_mesure_kwh": non_kwh,
        "non_mesure_eur": non_eur,
        "hors_reseau_kwh": hors_kwh,
        "hors_reseau_eur": hors_eur,
    }


def _derniere(
    serie: Serie, debut_jour: float, stat_energie: str, mesure: Mesure
) -> datetime | None:
    """Fin de la dernière mesure d'une statistique avant le jour demandé."""
    avant = [t for t in serie if t < debut_jour]
    if avant:
        return datetime.fromtimestamp(max(avant) + 3600, timezone.utc)
    return mesure.derniere.get(stat_energie)


def _cle_tri(a: dict) -> tuple:
    return (a["sans_mesure"], a["eur"] is None, -(a["eur"] or 0.0), -(a["kwh"] or 0.0))


def trier_elements(elements: list[dict]) -> list[dict]:
    """Premier niveau par € décroissant, chaque groupe suivi de ses membres puis de son reste."""
    resultat: list[dict] = []
    for e in sorted((e for e in elements if e["groupe"] is None), key=_cle_tri):
        resultat.append(e)
        if e["type"] != "groupe":
            continue
        enfants = [x for x in elements if x["groupe"] == e["id"]]
        resultat.extend(sorted((x for x in enfants if x["type"] != "reste"), key=_cle_tri))
        resultat.extend(x for x in enfants if x["type"] == "reste")
    vus = {id(e) for e in resultat}
    resultat.extend(e for e in elements if id(e) not in vus)
    return resultat


def _ordre_periodes(compteurs: list[Compteur]) -> list[str]:
    """Périodes des compteurs, dans l'ordre Base, Bleu, Blanc, Rouge."""
    ordre = ("base", "bleu_hc", "bleu_hp", "blanc_hc", "blanc_hp", "rouge_hc", "rouge_hp")
    presentes = {c.periode for c in compteurs}
    return [p for p in ordre if p in presentes] + sorted(presentes - set(ordre))


def _totaux_periodes(
    compteurs: list[Compteur],
    energie: dict[str, Serie],
    couts: dict[str, Serie],
    instants: list[float],
) -> list[dict]:
    """kWh et € par période, compteur par compteur (6 h et 22 h ne mêlent rien)."""
    periodes = []
    for periode in _ordre_periodes(compteurs):
        kwh = 0.0
        valeurs = []
        for compteur in compteurs:
            if compteur.periode != periode:
                continue
            cout = couts.get(compteur.stat_energie) if compteur.stat_cout else None
            for t in instants:
                k = energie[compteur.stat_energie].get(t, 0.0)
                eur = None if cout is None else cout.get(t)
                # Un coût peut tomber dans une heure où l'index n'a pas bougé
                # (statistiques arrondies) : il compte, comme dans la maison.
                if k <= 0 and not eur:
                    continue
                kwh += max(k, 0.0)
                valeurs.append((max(k, 0.0), eur))
        total = _somme(valeurs)
        if kwh > 0 or total:
            periodes.append({"periode": periode, "kwh": kwh, "eur": total})
    return periodes


def calculer_jour(
    jour: date,
    tz: ZoneInfo,
    compteurs: list[Compteur],
    appareils: list[Appareil],
    mesure: Mesure,
    references: PrixReference,
    plafond: float,
    abonnement_annuel: float | None,
    limite: datetime | None,
    groupes: list[Groupe] | tuple[Groupe, ...] = (),
) -> dict:
    """Une journée heure par heure, prête pour le panneau.

    `limite` : premier début d'heure pas encore compilé (aujourd'hui), sinon `None`.
    """
    heures = heures_du_jour(jour, tz)
    debut_jour = heures[0].timestamp()
    fin_jour = heures[-1].timestamp() + 3600
    jusqu_a = None
    if limite is not None:
        if heures[0] <= limite < heures[-1] + UNE_HEURE:
            jusqu_a = limite.astimezone(tz).hour
        heures = [h for h in heures if h < limite]
    instants = [h.timestamp() for h in heures]

    ids_app = {a.id for a in appareils}
    groupes = tuple(
        Groupe(g.id, g.nom, g.stat_energie, tuple(m for m in g.membres if m in ids_app), g.nom_reste)
        for g in groupes
    )
    membre_de = {m: g.id for g in groupes for m in g.membres}
    energie, couts, series_app, series_grp, sauts = _nettoyer_tout(
        compteurs, appareils, mesure, plafond, groupes
    )
    prix = prix_des_heures(heures, compteurs, energie, couts, references)

    # Aucune ligne d'aucun index ni coût dans la journée : pas de données, pas 0 €.
    ids_maison = {c.stat_energie for c in compteurs} | {c.stat_cout for c in compteurs if c.stat_cout}
    sans_donnees = not any(
        t in mesure.series.get(sid, {}) for sid in ids_maison for t in instants
    )

    # Un appareil sans aucune ligne dans la journée n'est pas mesuré : jamais 0.
    mesures = {a.id: any(t in series_app[a.id] for t in instants) for a in appareils}
    compteur_grp = {g.id: any(t in series_grp[g.id] for t in instants) for g in groupes}
    lignes = [
        _ligne_heure(
            debut,
            prix[debut.astimezone(timezone.utc)],
            appareils,
            mesures,
            series_app,
            groupes,
            compteur_grp,
            series_grp,
        )
        for debut in heures
    ]

    def element(ident: str, nom: str, type_: str, groupe: str | None) -> dict:
        valeurs = [
            (l["appareils"][ident]["kwh"], l["appareils"][ident]["eur"])
            for l in lignes
            if ident in l["appareils"]
        ]
        return {
            "id": ident,
            "nom": nom,
            "type": type_,
            "groupe": groupe,
            "kwh": sum(k for k, _ in valeurs),
            "eur": _somme(valeurs),
            "part": None,
            "sans_mesure": False,
            "derniere_mesure": None,
        }

    def sans_mesure(ident: str, nom: str, type_: str, groupe: str | None, derniere) -> dict:
        return {
            "id": ident,
            "nom": nom,
            "type": type_,
            "groupe": groupe,
            "kwh": None,
            "eur": None,
            "part": None,
            "sans_mesure": True,
            "derniere_mesure": _iso(derniere, tz),
        }

    non_kwh = sum(l["non_mesure_kwh"] for l in lignes)
    non_eur = _somme([(l["non_mesure_kwh"], l["non_mesure_eur"]) for l in lignes])

    totaux_app = []
    derniere_app: dict[str, datetime | None] = {}
    for appareil in appareils:
        groupe = membre_de.get(appareil.id)
        if mesures[appareil.id]:
            totaux_app.append(element(appareil.id, appareil.nom, "appareil", groupe))
            continue
        derniere = _derniere(series_app[appareil.id], debut_jour, appareil.stat_energie, mesure)
        derniere_app[appareil.id] = derniere
        totaux_app.append(sans_mesure(appareil.id, appareil.nom, "appareil", groupe, derniere))
    for g in groupes:
        if compteur_grp[g.id] or any(mesures[m] for m in g.membres):
            totaux_app.append(element(g.id, g.nom, "groupe", None))
            if compteur_grp[g.id]:
                totaux_app.append(element(id_reste(g.id), g.nom_reste, "reste", g.id))
            continue
        connues = [derniere_app.get(m) for m in g.membres]
        if g.stat_energie is not None:
            connues.append(_derniere(series_grp[g.id], debut_jour, g.stat_energie, mesure))
        connues = [d for d in connues if d is not None]
        totaux_app.append(
            sans_mesure(g.id, g.nom, "groupe", None, max(connues) if connues else None)
        )

    # Parts sur premier niveau + non mesuré, si tout est chiffré et non nul ;
    # membres et restes rapportés au même dénominateur (part de la maison).
    eurs = [a["eur"] for a in totaux_app if not a["sans_mesure"] and a["groupe"] is None]
    denominateur = (
        None if non_eur is None or any(e is None for e in eurs) else sum(eurs) + non_eur
    )
    non_part = None
    if denominateur:
        non_part = non_eur / denominateur
        for a in totaux_app:
            if not a["sans_mesure"] and a["eur"] is not None:
                a["part"] = a["eur"] / denominateur
    totaux_app = trier_elements(totaux_app)

    # Couleur du jour Tempo qui commence à 6 h, si on y est arrivé.
    couleur = None
    if heures and heures[-1].hour >= DEBUT_HP:
        kwh_tempo = _kwh_par_jour_tempo(compteurs, energie, tz).get(jour, {})
        couleur = _couleur_du_jour(kwh_tempo)

    return {
        "date": jour.isoformat(),
        "jusqu_a": jusqu_a,
        "couleur": couleur,
        "prix_estime": any(l["prix_source"] == "repris" for l in lignes),
        "sauts": [
            {"statistic_id": s.statistic_id, "debut": _iso(s.debut, tz), "valeur": s.valeur}
            for s in sauts
            if debut_jour <= s.debut.timestamp() < fin_jour
        ],
        "heures": lignes,
        "appareils": totaux_app,
        "non_mesure": {"kwh": non_kwh, "eur": non_eur, "part": non_part},
        "hors_reseau": {
            "kwh": sum(l["hors_reseau_kwh"] for l in lignes),
            "eur": _somme([(l["hors_reseau_kwh"], l["hors_reseau_eur"]) for l in lignes]),
        },
        "sans_donnees": sans_donnees,
        "maison": {
            "kwh": sum(l["maison_kwh"] for l in lignes),
            "eur": None
            if sans_donnees
            else _somme([(l["maison_kwh"], l["maison_eur"]) for l in lignes]),
        },
        "periodes": _totaux_periodes(compteurs, energie, couts, instants),
        "abonnement_jour": None
        if abonnement_annuel is None
        else abonnement_annuel / jours_annee(jour.year),
    }


def _additionner(valeurs: list[float | None]) -> float | None:
    """Somme, inconnue si l'une des valeurs l'est."""
    if any(v is None for v in valeurs):
        return None
    return sum(valeurs)


def _jours_du_mois(annee: int, mois: int) -> int:
    suivant = date(annee + (mois == 12), mois % 12 + 1, 1)
    return (suivant - date(annee, mois, 1)).days


def calculer_mois(
    annee: int,
    mois: int,
    jours: list[dict],
    aujourd_hui: date,
    abonnement_annuel: float | None,
) -> dict:
    """Un mois jour par jour à partir des résultats de `calculer_jour`.

    `jours` : les journées du mois, dans l'ordre, jusqu'à aujourd'hui compris
    pour le mois en cours.
    """
    nb_jours = _jours_du_mois(annee, mois)
    # Un jour sans aucune donnée n'est pas un jour à 0 € : il est absent du mois.
    jours = [j for j in jours if not j.get("sans_donnees")]
    mois_en_cours = (aujourd_hui.year, aujourd_hui.month) == (annee, mois)

    def en_cours(jour: dict) -> bool:
        return jour["jusqu_a"] is not None or jour["date"] == aujourd_hui.isoformat()

    complets = [j for j in jours if not en_cours(j)]
    eur_complets = _additionner([j["maison"]["eur"] for j in complets])
    projection = None
    if mois_en_cours and complets and eur_complets is not None:
        projection = eur_complets / len(complets) * nb_jours

    # Totaux par période, dans l'ordre où elles apparaissent.
    periodes: dict[str, dict] = {}
    for jour in jours:
        for p in jour["periodes"]:
            cumul = periodes.setdefault(p["periode"], {"periode": p["periode"], "kwh": 0.0, "eur": 0.0})
            cumul["kwh"] += p["kwh"]
            cumul["eur"] = _additionner([cumul["eur"], p["eur"]])

    # Totaux par appareil : sans mesure seulement s'il l'est tous les jours.
    appareils: dict[str, dict] = {}
    for jour in jours:
        for a in jour["appareils"]:
            cumul = appareils.setdefault(
                a["id"],
                {
                    "id": a["id"],
                    "nom": a["nom"],
                    "type": a.get("type", "appareil"),
                    "groupe": a.get("groupe"),
                    "kwh": None,
                    "eur": None,
                    "sans_mesure": True,
                },
            )
            if a["sans_mesure"]:
                continue
            if cumul["sans_mesure"]:
                cumul.update(kwh=0.0, eur=0.0, sans_mesure=False)
            cumul["kwh"] += a["kwh"]
            cumul["eur"] = _additionner([cumul["eur"], a["eur"]])
    liste_app = trier_elements(list(appareils.values()))

    lignes = []
    for jour in reversed(jours):
        kwh, eur = jour["maison"]["kwh"], jour["maison"]["eur"]
        lignes.append(
            {
                "date": jour["date"],
                "kwh": kwh,
                "eur": eur,
                "prix_moyen": eur / kwh if eur is not None and kwh else None,
                "couleur": jour["couleur"],
                "ruban": [h["periode"] for h in jour["heures"]],
                "sauts": bool(jour["sauts"]),
                "en_cours": en_cours(jour),
                "appareils": {
                    a["id"]: {"kwh": a["kwh"], "eur": a["eur"]}
                    for a in jour["appareils"]
                    if not a["sans_mesure"]
                },
            }
        )

    return {
        "annee": annee,
        "mois": mois,
        "total": {
            "kwh": sum(j["maison"]["kwh"] for j in jours),
            "eur": _additionner([j["maison"]["eur"] for j in jours]) if jours else None,
        },
        "projection": projection,
        "jours_complets": len(complets),
        "abonnement_mois": None
        if abonnement_annuel is None
        else abonnement_annuel * nb_jours / jours_annee(annee),
        "periodes": list(periodes.values()),
        "appareils": liste_app,
        "non_mesure": {
            "kwh": sum(j["non_mesure"]["kwh"] for j in jours),
            "eur": _additionner([j["non_mesure"]["eur"] for j in jours]),
        },
        "hors_reseau": {
            "kwh": sum(j["hors_reseau"]["kwh"] for j in jours),
            "eur": _additionner([j["hors_reseau"]["eur"] for j in jours]),
        },
        "jours": lignes,
    }
