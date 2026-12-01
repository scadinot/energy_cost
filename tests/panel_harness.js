// Banc d'essai Node du panneau : DOM minimal, hass simulé.
// Lancé par tests/test_panel_js.py avec le chemin d'un fichier JSON de données ;
// affiche un objet JSON sur la sortie standard.
'use strict';
const fs = require('fs');
const path = require('path');
const vm = require('vm');

// --- DOM minimal ------------------------------------------------------------
class FakeRoot {
  constructor() { this._html = ''; this.listeners = {}; }
  set innerHTML(v) { this._html = v; }
  get innerHTML() { return this._html; }
  addEventListener(type, fn) { (this.listeners[type] = this.listeners[type] || []).push(fn); }
  querySelector() { return null; }
}
class FakeHTMLElement {
  attachShadow() { this.shadowRoot = new FakeRoot(); return this.shadowRoot; }
  toggleAttribute() {}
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

async function ouvrir(reponse) {
  const calls = [];
  const el = new Panel();
  el.panel = { config: {} };
  el.narrow = false;
  el.hass = {
    language: 'fr',
    config: { time_zone: 'Europe/Paris' },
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

  for (const [nom, conf] of [['config', donnees.config], ['configSansRef', donnees.configSansRef],
    ['configMaisonMuette', donnees.configMaisonMuette]]) {
    if (!conf) continue;
    const c = await ouvrir((msg) => (msg.type === 'energy_cost/config' ? conf : donnees.jour));
    declencher(c.el, 'click', 'vue', 'config');
    await attendre();
    result[nom] = etat(c);
  }

  process.stdout.write(JSON.stringify(result));
})().catch((e) => {
  process.stderr.write(String(e && e.stack || e));
  process.exit(1);
});
