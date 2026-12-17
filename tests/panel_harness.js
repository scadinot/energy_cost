// Banc d'essai Node du panneau : DOM minimal, hass simulé.
// Lancé par tests/test_panel_js.py avec le chemin d'un fichier JSON de données ;
// affiche un objet JSON sur la sortie standard.
'use strict';
const fs = require('fs');
const path = require('path');
const vm = require('vm');

// --- DOM minimal ------------------------------------------------------------
class FakeRoot {
  constructor() { this._html = ''; this.listeners = {}; this.elements = {}; }
  set innerHTML(v) { this._html = v; }
  get innerHTML() { return this._html; }
  addEventListener(type, fn) { (this.listeners[type] = this.listeners[type] || []).push(fn); }
  querySelector() { return null; }
  // Élément mis à jour sur place (liste de mesures filtrée) : son contenu est relevé.
  getElementById(id) { return (this.elements[id] = this.elements[id] || { id, innerHTML: '' }); }
}
class FakeHTMLElement {
  attachShadow() { this.shadowRoot = new FakeRoot(); return this.shadowRoot; }
  // Attributs de l'hôte (narrow, occupe…) relevés pour les tests.
  toggleAttribute(nom, force) {
    this.attributs = this.attributs || {};
    this.attributs[nom] = force === undefined ? !this.attributs[nom] : !!force;
    return this.attributs[nom];
  }
}
const registry = {};
globalThis.HTMLElement = FakeHTMLElement;
// Comme un navigateur : une seconde définition du même nom est refusée
globalThis.customElements = {
  get: (name) => registry[name],
  define: (name, cls) => {
    if (registry[name]) throw new Error(`"${name}" has already been used with this registry`);
    registry[name] = cls;
  },
};
globalThis.window = globalThis;

const src = fs.readFileSync(
  path.join(__dirname, '..', 'custom_components', 'energy_cost', 'frontend', 'energy_cost_panel.js'),
  'utf8',
);
vm.runInThisContext(src);
const Panel = registry['energy-cost-panel'];

// Nouvelle version chargée dans la même page : pas d'erreur.
let reloadError = null;
try {
  vm.runInThisContext(src);
} catch (e) {
  reloadError = String(e);
}

const donnees = JSON.parse(fs.readFileSync(process.argv[2], 'utf8'));
const attendre = () => new Promise((r) => setTimeout(r, 0));

// Élément ciblé par un clic ou un changement : data-action / data-valeur.
const cible = (action, valeur, extra = {}) => ({
  dataset: { action, valeur: valeur === undefined ? undefined : String(valeur) },
  value: valeur === undefined ? undefined : String(valeur),
  ...extra,
});
function declencher(el, type, action, valeur) {
  const t = cible(action, valeur);
  const ev = { target: { closest: () => t, dataset: t.dataset, value: t.value } };
  for (const fn of el.shadowRoot.listeners[type] || []) fn(ev);
}

// Glisser-déposer : début du glisser sur l'élément `data-glisser`, renvoie les données posées.
function glisser(el, source) {
  const donne = {};
  const ev = {
    dataTransfer: { setData: (type, v) => { donne[type] = v; } },
    target: { closest: (sel) => (sel === '[data-glisser]' ? { dataset: { glisser: source } } : null) },
  };
  for (const fn of el.shadowRoot.listeners.dragstart || []) fn(ev);
  return donne;
}
// Dépôt de `source` (« appareil:<id> », « mesure:<sid> ») sur la zone `data-depot`.
function deposer(el, source, depot) {
  const ev = {
    preventDefault() {},
    dataTransfer: { getData: () => source },
    target: { closest: (sel) => (sel === '[data-depot]' ? { dataset: { depot } } : null) },
  };
  for (const fn of el.shadowRoot.listeners.drop || []) fn(ev);
}
// Saisie dans un champ de fiche (`data-action="champ"`), comme un événement `change`.
function saisir(el, cle, valeur) {
  const t = { dataset: { action: 'champ', valeur: cle }, value: valeur };
  const ev = { target: { ...t, closest: () => t } };
  for (const fn of el.shadowRoot.listeners.change || []) fn(ev);
}
// Frappe dans la recherche d'une liste de mesures (événement `input`).
function filtrer(el, cle, valeur) {
  const t = { dataset: { action: 'filtre-mesure', valeur: cle }, value: valeur };
  const ev = { target: { ...t, closest: () => t } };
  for (const fn of el.shadowRoot.listeners.input || []) fn(ev);
}
// Clic sur une mesure trouvée par la recherche `cle` (`data-action="choisir-mesure"`).
function choisir(el, cle, mesure) {
  const t = { dataset: { action: 'choisir-mesure', valeur: cle, mesure } };
  const ev = { target: { ...t, closest: () => t } };
  for (const fn of el.shadowRoot.listeners.click || []) fn(ev);
}
// Touche du clavier (Échap…), hors champ ou dans la recherche `cle` qui contient `valeur`.
function toucher(el, key, cle, valeur) {
  const t = cle === undefined ? { closest: () => null }
    : { dataset: { action: 'filtre-mesure', valeur: cle }, value: valeur, closest: () => null };
  const ev = { key, preventDefault() {}, target: t };
  for (const fn of el.shadowRoot.listeners.keydown || []) fn(ev);
}

// Rejet réel de `callWS` quand la connexion à HA est coupée (onglet en arrière-plan) :
// un message de résultat, sans `message` au premier niveau.
const PERDUE = { type: 'result', success: false, error: { code: 3, message: 'Connection lost' } };

// Connexion WebSocket simulée : écoutes relevées, `emettre` déclenche un événement.
function fausseConnexion() {
  const ecoutes = {};
  return {
    ecoutes,
    addEventListener: (type, fn) => { (ecoutes[type] = ecoutes[type] || []).push(fn); },
    removeEventListener: (type, fn) => { ecoutes[type] = (ecoutes[type] || []).filter((f) => f !== fn); },
    emettre: (type) => { for (const fn of ecoutes[type] || []) fn(); },
  };
}

// `admin` : utilisateur administrateur (hass.user.is_admin) ; `narrow` : largeur étroite ;
// `connexion` : connexion WebSocket simulée (`hass.connection`).
async function ouvrir(reponse, { admin = false, narrow = false, connexion = null } = {}) {
  const calls = [];
  const el = new Panel();
  el.panel = { config: {} };
  el.narrow = narrow;
  el.hass = {
    language: 'fr',
    ...(admin ? { user: { is_admin: true } } : {}),
    config: { time_zone: 'Europe/Paris' },
    ...(connexion ? { connection: connexion } : {}),
    callWS: (msg) => {
      calls.push(msg);
      try {
        return Promise.resolve(reponse(msg));
      } catch (e) {
        return Promise.reject(e);
      }
    },
  };
  await attendre();
  return { el, calls };
}
// Copie des appels : l'état est figé au moment de la photo.
const etat = (o) => ({ html: o.el.shadowRoot.innerHTML, calls: [...o.calls] });
const repondre = (jour, mois) => (msg) => (msg.type === 'energy_cost/month' ? mois : jour);

(async () => {
  const result = { reload: { error: reloadError, sameClass: registry['energy-cost-panel'] === Panel } };

  const jour = await ouvrir(repondre(donnees.jour, donnees.mois));
  result.jour = etat(jour);

  result.inconnu = etat(await ouvrir(repondre(donnees.inconnu, donnees.mois)));
  result.partiel = etat(await ouvrir(repondre(donnees.partiel, donnees.mois)));
  result.nombreux = etat(await ouvrir(repondre(donnees.nombreux, donnees.mois)));

  const kwh = await ouvrir(repondre(donnees.jour, donnees.mois));
  declencher(kwh.el, 'click', 'unite', 'kwh');
  result.kwh = etat(kwh);

  const heure = await ouvrir(repondre(donnees.jour, donnees.mois));
  declencher(heure.el, 'click', 'heure', 19);
  result.heure19 = etat(heure);

  const precedent = await ouvrir(repondre(donnees.jour, donnees.mois));
  declencher(precedent.el, 'click', 'precedent');
  await attendre();
  result.precedent = etat(precedent);

  const erreur = await ouvrir(() => { throw new Error('boom'); });
  await attendre();
  result.erreur = etat(erreur);

  // Connexion coupée pendant une lecture (onglet en arrière-plan), puis rétablie.
  {
    let coupee = true;
    const cx = fausseConnexion();
    const p = await ouvrir((msg) => {
      if (coupee) throw PERDUE;
      return repondre(donnees.jour, donnees.mois)(msg);
    }, { connexion: cx });
    await attendre();
    result.connexionPerdue = etat(p);
    // HA renvoie `hass` à chaque changement d'état : toujours une seule écoute.
    p.el.hass = { ...p.el.hass };
    p.el.hass = { ...p.el.hass };
    result.ecoutesReady = (cx.ecoutes.ready || []).length;
    coupee = false;
    cx.emettre('ready');
    await attendre();
    result.connexionRetablie = etat(p);
    // Connexion rétablie alors que l'écran est à jour : rien n'est relu.
    cx.emettre('ready');
    await attendre();
    result.retablieSansErreur = etat(p);
    // Panneau retiré de la page : plus d'écoute ; remis : écoute reprise.
    p.el.disconnectedCallback();
    result.ecoutesApresRetrait = (cx.ecoutes.ready || []).length;
    p.el.connectedCallback();
    result.ecoutesApresRetour = (cx.ecoutes.ready || []).length;
    p.el.disconnectedCallback();
  }

  if (donnees.mois) {
    const mois = await ouvrir(repondre(donnees.jour, donnees.mois));
    declencher(mois.el, 'click', 'vue', 'mois');
    await attendre();
    result.mois = etat(mois);

    declencher(mois.el, 'change', 'filtre', 'ryzen');
    result.moisRyzen = etat(mois);

    declencher(mois.el, 'click', 'ouvrir', '2026-11-03');
    await attendre();
    result.moisClic = etat(mois);
  }

  if (donnees.groupes) {
    const g = await ouvrir(repondre(donnees.groupes, donnees.moisGroupes));
    result.groupes = etat(g);
    declencher(g.el, 'click', 'deplier', 'info');
    result.groupesOuvert = etat(g);
    declencher(g.el, 'click', 'precedent');
    await attendre();
    result.groupesApres = etat(g);
    declencher(g.el, 'click', 'vue', 'mois');
    await attendre();
    // Repli pour lire le mois replié, puis dépli.
    declencher(g.el, 'click', 'deplier', 'info');
    result.moisGroupes = etat(g);
    declencher(g.el, 'click', 'deplier', 'info');
    result.moisGroupesOuvert = etat(g);
  }

  if (donnees.groupesMuet) {
    // Groupe déplié un jour, puis un jour où ni lui ni ses membres n'ont de mesure.
    let n = 0;
    const m = await ouvrir((msg) => (msg.type === 'energy_cost/month' ? donnees.moisGroupes
      : (n++ === 0 ? donnees.groupes : donnees.groupesMuet)));
    declencher(m.el, 'click', 'deplier', 'info');
    declencher(m.el, 'click', 'precedent');
    await attendre();
    result.groupesMuetOuvert = etat(m);
  }

  // Après minuit, aujourd'hui sans heure compilée : l'actualisation relit le jour.
  const aujourdhui = new Intl.DateTimeFormat('en-CA', {
    timeZone: 'Europe/Paris', year: 'numeric', month: '2-digit', day: '2-digit',
  }).format(new Date());
  const minuit = await ouvrir(() => ({ ...donnees.jour, date: aujourdhui, jusqu_a: null }));
  minuit.el._actualiser();
  await attendre();
  result.minuit = etat(minuit);
  // Jour passé fini : pas de relecture.
  const passe = await ouvrir(repondre(donnees.jour, donnees.mois));
  passe.el._actualiser();
  await attendre();
  result.passeSansMaj = etat(passe);

  // Détail d'une heure sans prix : « — », pas « 0,00 € ».
  const inconnuHeure = await ouvrir(repondre(donnees.inconnu, donnees.mois));
  declencher(inconnuHeure.el, 'click', 'heure', 19);
  result.inconnuHeure = etat(inconnuHeure);

  if (donnees.groupes) {
    // Filtre devenu introuvable : le relevé montre la maison, pas « aucune mesure ».
    const f = await ouvrir(repondre(donnees.groupes, donnees.moisGroupes));
    declencher(f.el, 'click', 'vue', 'mois');
    await attendre();
    declencher(f.el, 'change', 'filtre', 'inexistant');
    result.filtreDisparu = etat(f);

    // Groupe sans mesure de tout le mois : il se déplie quand même.
    const gm = await ouvrir(repondre(donnees.groupes, donnees.moisGroupesMuet));
    declencher(gm.el, 'click', 'vue', 'mois');
    await attendre();
    result.moisGroupeMuet = etat(gm);
    declencher(gm.el, 'click', 'deplier', 'info');
    result.moisGroupeMuetOuvert = etat(gm);
  }

  // Écran Configuration : un scénario = données, droits, largeur, clics après l'ouverture,
  // puis étapes (clic, saisir, deposer, glisser, touche, photo) et réponses des écritures.
  // `ecritures` : type de commande -> réponse ({config, id}, {erreur}, ou {exception} qui
  // fait échouer l'appel) ; une liste est consommée dans l'ordre. `{retenue: réponse}` :
  // l'appel reste en cours jusqu'à l'étape `liberer`. `relecture` : données renvoyées
  // aux lectures de la configuration qui suivent la première.
  for (const sc of donnees.scenariosConfig || []) {
    const conf = donnees[sc.donnees];
    const ecritures = sc.ecritures || {};
    const pendant = []; // écran au moment de chaque écriture
    const occupePendant = []; // attribut `occupe` de l'hôte au moment de chaque écriture
    const retenues = [];
    let lectures = 0;
    let courant = null;
    const c = await ouvrir((msg) => {
      if (msg.type === 'energy_cost/config') {
        lectures += 1;
        return lectures > 1 && sc.relecture ? donnees[sc.relecture] : conf;
      }
      if (!(msg.type in ecritures)) return donnees.jour;
      pendant.push(courant ? courant.el.shadowRoot.innerHTML : '');
      occupePendant.push(!!(courant && courant.el.attributs && courant.el.attributs.occupe));
      const file = ecritures[msg.type];
      const r = Array.isArray(file) ? file.shift() : file;
      if (r && r.exception) throw { code: 'unknown_error', message: r.exception };
      if (r && r.perdue) throw PERDUE;
      if (r && r.retenue) return new Promise((ok) => retenues.push(() => ok(r.retenue)));
      return r;
    }, { admin: !!sc.admin, narrow: !!sc.narrow });
    courant = c;
    declencher(c.el, 'click', 'vue', 'config');
    await attendre();
    for (const [action, valeur] of sc.clics || []) declencher(c.el, 'click', action, valeur);
    if (sc.devientEtroit) c.el.narrow = true; // largeur réduite écran ouvert
    const photos = {};
    let glisse = null;
    for (const [genre, a, b] of sc.etapes || []) {
      if (genre === 'clic') declencher(c.el, 'click', a, b === null ? undefined : b);
      else if (genre === 'saisir') saisir(c.el, a, b);
      else if (genre === 'deposer') deposer(c.el, a, b);
      else if (genre === 'glisser') glisse = glisser(c.el, a);
      else if (genre === 'touche') toucher(c.el, a);
      else if (genre === 'toucheFiltre') toucher(c.el, 'Escape', a, b);
      else if (genre === 'filtrer') filtrer(c.el, a, b);
      else if (genre === 'choisir') choisir(c.el, a, b);
      else if (genre === 'statut') {
        const zone = c.el.shadowRoot.elements[`statut-${a}`];
        photos[b] = zone ? zone.innerHTML : null;
      }
      else if (genre === 'resultats') {
        const liste = c.el.shadowRoot.elements[`resultats-${a}`];
        photos[b] = liste ? liste.innerHTML : null;
      }
      else if (genre === 'options') {
        const sel = c.el.shadowRoot.elements[`fiche-${a}`];
        photos[b] = sel ? sel.innerHTML : null;
      }
      else if (genre === 'photo') photos[a] = c.el.shadowRoot.innerHTML;
      else if (genre === 'liberer') for (const ok of retenues.splice(0)) ok();
      else throw new Error(`étape inconnue : ${genre}`);
      await attendre();
    }
    const occupe = !!(c.el.attributs && c.el.attributs.occupe);
    result[sc.nom] = { ...etat(c), pendant, occupePendant, occupe, photos, glisse };
  }

  process.stdout.write(JSON.stringify(result));
})().catch((e) => {
  process.stderr.write(String(e && e.stack || e));
  process.exit(1);
});
