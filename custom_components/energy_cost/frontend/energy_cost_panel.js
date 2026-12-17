// Panneau Energy Cost : consommation et coût de la maison et de chaque appareil.
// Web Component sans dépendance. Il n'affiche que ce que renvoient les
// commandes WebSocket `energy_cost/day`, `energy_cost/month` et `energy_cost/config`.
(() => {
'use strict';

if (customElements.get('energy-cost-panel')) return;

// Périodes Tempo : foncé pour HP, clair pour HC ; bandes translucides
// pour rester lisibles en thème clair comme en thème sombre.
const PERIODES = {
  base: { nom: 'Base', phrase: 'en Base', couleur: '#78909c', bande: 'rgba(120,144,156,0.10)' },
  bleu_hc: { nom: 'Bleu HC', phrase: 'creuses bleues', couleur: '#9db8ee', bande: 'rgba(31,79,191,0.06)' },
  bleu_hp: { nom: 'Bleu HP', phrase: 'pleines bleues', couleur: '#1f4fbf', bande: 'rgba(31,79,191,0.12)' },
  blanc_hc: { nom: 'Blanc HC', phrase: 'creuses blanches', couleur: '#d4d8de', bande: 'rgba(123,130,141,0.06)' },
  blanc_hp: { nom: 'Blanc HP', phrase: 'pleines blanches', couleur: '#7b828d', bande: 'rgba(123,130,141,0.13)' },
  rouge_hc: { nom: 'Rouge HC', phrase: 'creuses rouges', couleur: '#f0a3a3', bande: 'rgba(210,43,43,0.06)' },
  rouge_hp: { nom: 'Rouge HP', phrase: 'pleines rouges', couleur: '#d22b2b', bande: 'rgba(210,43,43,0.12)' },
};
const COULEURS_JOUR = ['bleu', 'blanc', 'rouge'];
// Appareils : palette distincte des périodes, différenciée aussi par la clarté.
// Seize teintes : huit franches, puis huit de clarté différente.
const PALETTE = ['#3f51b5', '#26a69a', '#ef6c00', '#8e24aa', '#a1887f', '#2e7d32', '#d81b60', '#00838f',
  '#9fa8da', '#80cbc4', '#ffb74d', '#ce93d8', '#5d4037', '#81c784', '#f48fb1', '#4dd0e1'];
const HACHURES = 'repeating-linear-gradient(135deg, #90a4ae 0 2px, transparent 2px 6px)';
// Groupe vide (ni compteur ni membre) : absent des écrans Jour et Mois, donc sans couleur de la palette.
const NEUTRE = '#b0bec5';
const NOUVEAU_GROUPE = 'Nouveau groupe';
const NOM_RESTE = 'Autres';
// Avis d'une action refusée parce qu'une écriture est en cours.
const MSG_OCCUPE = 'Enregistrement en cours…';
// Début du refus « élément introuvable » du serveur (MSG_INTROUVABLE de regles.py).
const MSG_INTROUVABLE = 'Élément introuvable : la configuration a peut-être changé ailleurs.';
// Recherche d'une mesure sans résultat.
const MSG_AUCUNE_MESURE = 'Aucune mesure ne correspond';
// Actions qui ouvrent une fiche : type de fiche (l'identifiant vient de data-valeur).
const FICHES = {
  'fiche-appareil': 'appareil', 'fiche-groupe': 'groupe', 'nouveau-groupe': 'groupe',
  'fiche-compteur': 'compteur', 'nouveau-compteur': 'compteur', 'fiche-reglages': 'reglages',
};
const SUPPRESSIONS = {
  appareil: 'energy_cost/appareil/supprimer',
  groupe: 'energy_cost/groupe/supprimer',
  compteur: 'energy_cost/compteur/supprimer',
};

/* ------------------------------------------------------------- formats */

const nf = (x, d) => Number(x).toLocaleString('fr-FR', { minimumFractionDigits: d, maximumFractionDigits: d });
const euros = (x, d = 2) => (x == null ? '—' : `${nf(x, d)} €`);
const kwh1 = (x) => `${nf(x, 1)} kWh`;
const pourcent = (p) => {
  if (p == null) return '';
  if (p > 0 && p < 0.005) return '< 1 %';
  return `${Math.round(p * 100)} %`;
};
const esc = (s) => String(s).replace(/[&<>"']/g, (c) => ({ '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;', "'": '&#39;' }[c]));
// Texte comparé par la recherche : sans casse ni accents (« Énergie » = « energie »).
const normaliser = (s) => String(s).normalize('NFD').replace(/[\u0300-\u036f]/g, '').toLowerCase();
// Mesure trouvée par une recherche : chaque mot apparaît dans son nom ou son identifiant.
const correspond = (mots, m) => mots.every((x) => normaliser(`${m.nom} ${m.statistic_id}`).includes(x));
const cap = (s) => s.charAt(0).toUpperCase() + s.slice(1);

/* --------------------------------------------------------------- dates */

const parse = (s) => {
  const [y, m, d] = s.split('-').map(Number);
  return new Date(Date.UTC(y, m - 1, d));
};
const iso = (dt) => dt.toISOString().slice(0, 10);
const ajouterJours = (s, n) => {
  const d = parse(s);
  d.setUTCDate(d.getUTCDate() + n);
  return iso(d);
};
const libelleJour = (s) => cap(parse(s).toLocaleDateString('fr-FR', {
  weekday: 'long', day: 'numeric', month: 'long', timeZone: 'UTC',
}));
const libelleDate = (s, annee = true) => parse(s).toLocaleDateString('fr-FR', {
  day: 'numeric', month: 'long', ...(annee ? { year: 'numeric' } : {}), timeZone: 'UTC',
});
const MOIS = ['janvier', 'février', 'mars', 'avril', 'mai', 'juin', 'juillet', 'août',
  'septembre', 'octobre', 'novembre', 'décembre'];

/* ---------------------------------------------------------------- style */

const STYLE = `
  :host { display: block; min-height: 100%; box-sizing: border-box;
    color: var(--primary-text-color); background: var(--primary-background-color);
    font-family: var(--paper-font-body1_-_font-family, inherit); font-size: 14px; }
  * { box-sizing: border-box; }
  .barre { display: flex; align-items: center; gap: 8px; height: 56px; padding: 0 12px;
    background: var(--app-header-background-color, var(--card-background-color));
    color: var(--app-header-text-color, var(--primary-text-color));
    border-bottom: 1px solid var(--divider-color); font-size: 20px; }
  nav { display: flex; gap: 8px; padding: 0 16px; background: var(--card-background-color);
    border-bottom: 1px solid var(--divider-color); }
  nav button { min-height: 48px; padding: 0 16px; border: 0; background: none; cursor: pointer;
    color: var(--secondary-text-color); font: inherit; border-bottom: 2px solid transparent; }
  nav button[aria-current="page"] { color: var(--primary-text-color); font-weight: 500;
    border-bottom-color: var(--primary-color); }
  main { max-width: 1360px; margin: 0 auto; padding: 24px; display: flex; flex-direction: column; gap: 20px; }
  .outils { display: flex; flex-wrap: wrap; align-items: center; justify-content: space-between; gap: 12px; }
  .nav-date { display: flex; align-items: center; gap: 4px; }
  .rond { width: 44px; height: 44px; border: 1px solid var(--divider-color); border-radius: 22px; cursor: pointer;
    background: var(--card-background-color); color: var(--primary-text-color); font: inherit; font-size: 18px; }
  .pilule { min-height: 44px; padding: 0 16px; border: 1px solid var(--divider-color); border-radius: 22px;
    cursor: pointer; background: var(--card-background-color); color: var(--primary-text-color); font: inherit; }
  .titre-date { min-width: 200px; text-align: center; font-size: 16px; font-weight: 500; }
  .bascule { display: flex; border: 1px solid var(--divider-color); border-radius: 22px; overflow: hidden; }
  .bascule button { min-width: 64px; min-height: 40px; border: 0; cursor: pointer; font: inherit; font-weight: 500;
    background: var(--card-background-color); color: var(--primary-text-color); }
  .bascule button[aria-pressed="true"] { background: var(--primary-color); color: var(--text-primary-color, #fff); }
  h1 { margin: 0; font-size: 28px; font-weight: 400; line-height: 1.25; }
  h1 strong { font-weight: 700; }
  .lede { margin: 6px 0 0; font-size: 16px; color: var(--secondary-text-color); line-height: 1.5; max-width: 860px; }
  .colonnes { display: flex; flex-wrap: wrap; gap: 20px; align-items: flex-start; }
  .carte { background: var(--card-background-color); border: 1px solid var(--divider-color);
    border-radius: var(--ha-card-border-radius, 12px); padding: 20px; min-width: 0; }
  .graphique { flex: 999 1 620px; display: flex; flex-direction: column; gap: 12px; }
  .tableau { flex: 1 1 380px; }
  h2 { margin: 0; font-size: 16px; font-weight: 500; }
  .entete-carte { display: flex; justify-content: space-between; align-items: baseline; gap: 12px; flex-wrap: wrap; }
  .discret { font-size: 13px; color: var(--secondary-text-color); }
  .zone { display: flex; gap: 8px; }
  .axe { position: relative; width: 56px; height: 350px; flex: none; }
  .axe span { position: absolute; right: 0; font-size: 12px; color: var(--secondary-text-color);
    font-variant-numeric: tabular-nums; white-space: nowrap; transform: translateY(50%); }
  .trace { flex: 1; min-width: 0; }
  .plan { position: relative; height: 350px; }
  .bandes, .barres, .heures { display: grid; grid-template-columns: repeat(var(--n), minmax(0, 1fr)); }
  .bandes { position: absolute; inset: 0; }
  .bande { padding: 6px 6px; font-size: 12px; line-height: 1.3; border-top: 4px solid; overflow: hidden; }
  .bande strong { font-weight: 500; }
  .grille { position: absolute; left: 0; right: 0; border-top: 1px dashed var(--divider-color); }
  .barres { position: absolute; left: 0; right: 0; bottom: 0; height: 300px; gap: 3px;
    border-bottom: 1px solid var(--secondary-text-color); }
  .barre-h { height: 100%; padding: 0 2px; border: 0; border-radius: 4px 4px 0 0; cursor: pointer;
    display: flex; flex-direction: column-reverse; background: transparent; }
  .barre-h[aria-pressed="true"] { background: rgba(127,127,127,0.18); }
  .barre-h span { display: block; flex: none; }
  .heures { gap: 3px; margin-top: 6px; }
  .heures span { font-size: 12px; color: var(--secondary-text-color); text-align: center; font-variant-numeric: tabular-nums; }
  .legende { display: none; flex-wrap: wrap; gap: 6px 14px; font-size: 12px; color: var(--secondary-text-color); }
  .legende span { display: inline-flex; align-items: center; gap: 6px; }
  .pastille { width: 12px; height: 12px; border-radius: 3px; flex: none; display: inline-block; }
  .detail { border-top: 1px solid var(--divider-color); padding-top: 12px; display: flex; flex-direction: column; gap: 10px; }
  .detail .parts { display: flex; flex-wrap: wrap; gap: 8px 20px; }
  .detail .parts span { display: inline-flex; align-items: center; gap: 8px; font-size: 13px; }
  .detail b { font-weight: 500; font-variant-numeric: tabular-nums; }
  table { width: 100%; border-collapse: collapse; font-variant-numeric: tabular-nums; }
  thead th { color: var(--secondary-text-color); font-size: 12px; font-weight: 500; text-align: right; padding: 0 8px 8px; }
  thead th:first-child { text-align: left; padding-left: 0; }
  tbody tr, tfoot tr:first-child { border-top: 1px solid var(--divider-color); }
  tfoot tr:first-child { border-top-width: 2px; }
  th[scope="row"] { text-align: left; font-weight: 400; padding: 10px 8px 10px 0; }
  td { text-align: right; padding: 10px 8px; }
  td.eur { font-weight: 500; }
  .nom { display: inline-flex; align-items: center; gap: 8px; }
  .deplier { display: inline-flex; align-items: center; gap: 8px; min-height: 32px; padding: 0;
    border: 0; background: none; color: inherit; font: inherit; text-align: left; cursor: pointer; }
  .deplier:focus-visible { outline: 2px solid var(--primary-color); outline-offset: 2px; border-radius: 4px; }
  .chevron { width: 12px; flex: none; color: var(--secondary-text-color); }
  tr.membre th .nom { padding-left: 20px; }
  tr.membre th, tr.membre td { color: var(--secondary-text-color); }
  .pastille.claire { opacity: 0.55; }
  .part { display: inline-flex; align-items: center; gap: 6px; justify-content: flex-end; }
  .jauge { width: 48px; height: 6px; background: var(--divider-color); border-radius: 3px; overflow: hidden; display: inline-block; }
  .jauge i { display: block; height: 100%; background: #78909c; }
  .absent { color: var(--warning-color, #b26a00); font-size: 13px; }
  .muet { color: var(--secondary-text-color); }
  .notes { margin: 0; padding: 0; list-style: none; display: flex; flex-direction: column; gap: 6px;
    font-size: 13px; color: var(--secondary-text-color); line-height: 1.5; max-width: 900px; }
  .erreur { color: var(--error-color); }
  .mois-ligne { display: grid; grid-template-columns: 88px minmax(0, 1fr) 72px minmax(60px, 140px) 72px 72px;
    align-items: center; gap: 12px; min-height: 46px; padding: 0 8px; border: 0; border-top: 1px solid var(--divider-color);
    width: 100%; background: none; color: inherit; font: inherit; text-align: left; cursor: pointer;
    font-variant-numeric: tabular-nums; }
  .mois-ligne.rouge { font-weight: 700; background: rgba(210,43,43,0.06); }
  .ruban { display: grid; grid-template-columns: repeat(var(--n), minmax(0, 1fr)); gap: 1px; height: 14px; }
  .ruban i { display: block; }
  .cout-barre { height: 8px; background: var(--divider-color); border-radius: 4px; overflow: hidden; }
  .cout-barre i { display: block; height: 100%; background: var(--primary-color); }
  .droite { text-align: right; }
  select { min-height: 44px; padding: 0 8px; border: 1px solid var(--divider-color); border-radius: 8px;
    background: var(--card-background-color); color: var(--primary-text-color); font: inherit; }
  .petit { display: block; font-size: 11px; color: var(--secondary-text-color); font-weight: 400; }
  .config { display: flex; flex-direction: column; gap: 12px; }
  .conf-ligne { display: grid; grid-template-columns: minmax(160px, 1.3fr) minmax(0, 2fr) minmax(0, 1fr) minmax(150px, 1fr);
    align-items: center; gap: 4px 16px; min-height: 44px; padding: 6px 0; border-top: 1px solid var(--divider-color); }
  .stat { font-family: var(--code-font-family, monospace); font-size: 12px; color: var(--secondary-text-color);
    overflow-wrap: anywhere; }
  .prix { font-variant-numeric: tabular-nums; }
  .etat { font-size: 13px; }
  .etat.ok { color: var(--success-color, #2e7d32); }
  .etat.alerte { color: var(--warning-color, #b26a00); }
  button.conf-ligne { width: 100%; border: 0; border-top: 1px solid var(--divider-color); background: none;
    color: inherit; font: inherit; text-align: left; cursor: pointer; }
  .entete-config { display: flex; flex-wrap: wrap; align-items: baseline; justify-content: space-between; gap: 4px 16px; }
  .titre-config { font-size: 22px; font-weight: 500; }
  .carte.maison { padding: 0; }
  .tete-maison { display: flex; flex-wrap: wrap; align-items: center; gap: 8px 16px; width: 100%; min-height: 56px;
    padding: 12px 20px; border: 0; border-radius: inherit; background: none; color: inherit; font: inherit;
    text-align: left; cursor: pointer; }
  .titre-carte { font-size: 16px; font-weight: 500; }
  .pastilles { display: inline-flex; gap: 4px; }
  .ouvrir { margin-left: auto; color: var(--primary-color); font-weight: 500; }
  .liste-maison { padding: 0 20px 16px; }
  .liste-maison .reglages { display: block; padding: 12px 0; font-size: 13px; color: var(--secondary-text-color); }
  .ajout { display: inline-flex; align-items: center; gap: 6px; min-height: 40px; padding: 0 14px;
    border: 1px solid var(--divider-color); border-radius: 20px; background: var(--card-background-color);
    color: var(--primary-color); font: inherit; font-weight: 500; cursor: pointer; }
  .lien { min-height: 36px; padding: 0 4px; border: 0; background: none; color: var(--primary-color);
    font: inherit; cursor: pointer; }
  .bandeau { border-color: var(--primary-color); background: rgba(3,169,244,0.05); }
  .bandeau .entete-carte { margin-bottom: 12px; }
  .mesures { display: grid; grid-template-columns: repeat(auto-fill, minmax(240px, 1fr)); gap: 10px; }
  .mesure { display: flex; align-items: center; gap: 8px; min-width: 0; min-height: 52px; padding: 6px 8px 6px 14px;
    border: 1px dashed var(--secondary-text-color); border-radius: 8px; background: var(--card-background-color); }
  .texte-mesure { display: flex; flex-direction: column; flex: 1; min-width: 0; }
  .texte-mesure .stat { overflow: hidden; text-overflow: ellipsis; white-space: nowrap; }
  .gestes { display: flex; align-items: center; gap: 2px; flex: none; }
  .liens { display: flex; flex-wrap: wrap; align-items: center; gap: 4px 12px; margin-top: 10px; }
  .masquees { list-style: none; margin: 10px 0 0; padding: 0; }
  .masquees li { display: flex; flex-wrap: wrap; align-items: center; gap: 4px 12px; min-height: 44px;
    border-top: 1px solid var(--divider-color); }
  .colonnes-config { display: grid; grid-template-columns: repeat(auto-fill, minmax(240px, 1fr)); gap: 16px; align-items: start; }
  .colonne { display: flex; flex-direction: column; gap: 8px; padding: 16px; }
  .tete-colonne { display: flex; align-items: center; gap: 8px; min-height: 32px; padding: 0; border: 0;
    background: none; color: inherit; font: inherit; text-align: left; }
  button.tete-colonne { cursor: pointer; border-radius: 4px; }
  .titre-colonne { font-size: 16px; font-weight: 500; overflow-wrap: anywhere; }
  .compte { margin-left: auto; }
  .colonne p { margin: 0; }
  .carte-app { display: flex; flex-wrap: wrap; align-items: center; gap: 4px 10px; width: 100%; min-height: 44px;
    padding: 6px 10px; border: 1px solid var(--divider-color); border-radius: 8px;
    background: var(--card-background-color); color: inherit; font: inherit; text-align: left; }
  button.carte-app { cursor: pointer; }
  button.carte-app:hover, button.conf-ligne:hover { background: rgba(127,127,127,0.08); }
  .nom-app { flex: 1 1 8em; min-width: 0; overflow-wrap: anywhere; }
  .carte-app .etat { margin-left: auto; }
  button.carte-app[draggable="true"] { cursor: grab; }
  :host([occupe]) .carte-app, :host([occupe]) .mesure { cursor: not-allowed; }
  .colonne.nouveau { align-items: center; justify-content: center; min-height: 160px; text-align: center;
    border: 2px dashed var(--divider-color); border-radius: var(--ha-card-border-radius, 12px); }
  .tete-maison:focus-visible, .carte-app:focus-visible, .tete-colonne:focus-visible, button.conf-ligne:focus-visible,
  .ajout:focus-visible, .lien:focus-visible { outline: 2px solid var(--primary-color); outline-offset: 2px; }
  .vh { position: absolute; width: 1px; height: 1px; overflow: hidden; clip: rect(0 0 0 0); white-space: nowrap; }
  .carte-app.en-cours { opacity: 0.5; }
  .colonne.survol { outline: 2px dashed var(--primary-color); outline-offset: -2px; }
  .voile { position: fixed; inset: 0; z-index: 10; background: rgba(0,0,0,0.45); }
  .fiche { position: fixed; z-index: 11; top: 50%; left: 50%; transform: translate(-50%, -50%);
    width: min(480px, calc(100vw - 32px)); max-height: calc(100vh - 32px); overflow-y: auto;
    display: flex; flex-direction: column; gap: 16px; box-shadow: 0 12px 40px rgba(0,0,0,0.35); }
  .fiche h2 { font-size: 20px; overflow-wrap: anywhere; }
  .fiche p { margin: 0; }
  .champ { display: flex; flex-direction: column; gap: 6px; }
  .champ label { font-weight: 500; }
  .champ select, .saisie { width: 100%; }
  .saisie { min-height: 44px; padding: 0 10px; border: 1px solid var(--divider-color); border-radius: 8px;
    background: var(--card-background-color); color: var(--primary-text-color); font: inherit; }
  .champ [aria-invalid="true"] { border-color: var(--error-color); }
  .resultats { display: flex; flex-direction: column; max-height: 15.5em; overflow-y: auto;
    border: 1px solid var(--divider-color); border-radius: 8px; }
  .resultats:empty { display: none; }
  .resultats > p { padding: 10px; }
  .resultat { flex: none; display: flex; flex-direction: column; align-items: flex-start; gap: 2px;
    min-height: 44px; padding: 6px 10px; border: 0; border-top: 1px solid var(--divider-color);
    background: none; color: var(--primary-text-color); font: inherit; text-align: left; cursor: pointer; }
  .resultat:first-child { border-top: 0; }
  .resultat:hover { background: rgba(127,127,127,0.12); }
  .resultat[aria-pressed="true"] { box-shadow: inset 3px 0 var(--primary-color); }
  .resultat:focus-visible { outline: 2px solid var(--primary-color); outline-offset: -2px; }
  .champ .erreur { font-size: 13px; }
  .confirmation { padding: 12px; border-radius: 8px; background: rgba(127,127,127,0.12); line-height: 1.5; }
  .actions-fiche { display: flex; flex-wrap: wrap; align-items: center; justify-content: flex-end; gap: 8px; }
  .actions-fiche .a-gauche { margin-right: auto; }
  .bouton { min-height: 40px; padding: 0 16px; border: 1px solid var(--divider-color); border-radius: 20px;
    background: var(--card-background-color); color: var(--primary-text-color); font: inherit; font-weight: 500;
    cursor: pointer; }
  .bouton.principal { background: var(--primary-color); border-color: var(--primary-color);
    color: var(--text-primary-color, #fff); }
  .bouton.danger { color: var(--error-color); }
  .bouton.danger.plein { background: var(--error-color); border-color: var(--error-color); color: #fff; }
  .bouton:focus-visible, .saisie:focus-visible, .champ select:focus-visible {
    outline: 2px solid var(--primary-color); outline-offset: 2px; }
  :host([narrow]) .conf-ligne { grid-template-columns: minmax(0, 1fr); gap: 2px; }
  :host([narrow]) .conf-ligne .prix:empty, :host([narrow]) .conf-ligne .etat:empty { display: none; }
  :host([narrow]) .colonnes-config { grid-template-columns: minmax(0, 1fr); }
  @media (max-width: 600px) {
    main { padding: 12px 16px 24px; gap: 16px; }
    h1 { font-size: 22px; }
    .lede { font-size: 15px; }
    .graphique, .tableau { flex-basis: 100%; }
    .carte { padding: 12px 14px; }
    .axe { width: 44px; }
    .bande .texte { display: none; }
    .legende { display: flex; }
    .titre-date { min-width: 0; }
    .mois-ligne { grid-template-columns: 64px minmax(0, 1fr) 64px; }
    .mois-ligne .large { display: none; }
    .colonnes-config { grid-template-columns: minmax(0, 1fr); }
  }
  :host([narrow]) .legende { display: flex; }
  :host([narrow]) .bande .texte { display: none; }
`;

/* -------------------------------------------------------------- panneau */

class EnergyCostPanel extends HTMLElement {
  constructor() {
    super();
    this.attachShadow({ mode: 'open' });
    this._hass = null;
    this._vue = 'jour';
    this._date = null;
    this._mois = null;
    this._unite = 'eur';
    this._heure = null;
    this._jour = null;
    this._donneesMois = null;
    this._config = null;
    this._filtre = 'maison';
    this._ouverts = new Set(); // groupes dépliés, gardés d'un jour et d'un mois à l'autre
    this._maisonOuverte = false; // Configuration : liste des compteurs dépliée
    this._toutASuivre = false; // Configuration : toutes les nouvelles mesures, pas seulement quatre
    this._voirMasquees = false; // Configuration : mesures masquées affichées
    this._fiche = null; // Configuration : fiche ouverte {type, id, valeurs, erreur, confirmer}
    this._retourFiche = null; // bouton qui a ouvert la fiche, qui reprend le focus à la fermeture
    this._erreurEcriture = null; // Configuration : écriture refusée ou échouée
    this._occupe = false; // une écriture à la fois
    this._zone = null; // colonne survolée pendant un glisser
    this._erreur = null;
    this._chargement = false;
    this._jeton = 0;
    // Connexion WebSocket écoutée : à son retour (onglet revenu au premier plan…),
    // un écran resté en erreur se relit seul.
    this._connexion = null;
    this._surReconnexion = () => { if (this._erreur) this._charger(); };
    this.shadowRoot.addEventListener('click', (ev) => this._surClic(ev));
    this.shadowRoot.addEventListener('change', (ev) => this._surChangement(ev));
    this.shadowRoot.addEventListener('input', (ev) => this._surSaisie(ev));
    this.shadowRoot.addEventListener('keydown', (ev) => this._surTouche(ev));
    this.shadowRoot.addEventListener('dragstart', (ev) => this._surGlisser(ev));
    this.shadowRoot.addEventListener('dragover', (ev) => this._surSurvol(ev));
    this.shadowRoot.addEventListener('dragleave', (ev) => this._surSortie(ev));
    this.shadowRoot.addEventListener('dragend', () => this._marquerZone(null));
    this.shadowRoot.addEventListener('drop', (ev) => this._surDepot(ev));
  }

  set hass(hass) {
    const premier = !this._hass;
    this._hass = hass;
    const menu = this.shadowRoot.querySelector && this.shadowRoot.querySelector('ha-menu-button');
    if (menu) menu.hass = hass;
    this._ecouterConnexion();
    if (premier) {
      this._date = this._aujourdhui();
      this._charger();
    }
  }
  get hass() { return this._hass; }
  _estAdmin() { return !!(this._hass && this._hass.user && this._hass.user.is_admin); }
  set narrow(v) {
    const avant = this._narrow;
    this._narrow = !!v;
    this.toggleAttribute('narrow', !!v);
    const menu = this.shadowRoot.querySelector && this.shadowRoot.querySelector('ha-menu-button');
    if (menu) menu.narrow = !!v;
    if (avant !== undefined && avant !== this._narrow && this._vue === 'config' && this._config) this._rendre();
  }
  set panel(v) { this._panel = v; }
  set route(v) { this._route = v; }

  connectedCallback() {
    // La journée en cours se complète d'heure en heure : on la relit.
    this._minuterie = setInterval(() => this._actualiser(), 15 * 60 * 1000);
    this._ecouterConnexion();
  }

  // Une seule écoute, sur la connexion courante : HA renvoie `hass` à chaque
  // changement d'état, et une nouvelle connexion remplace l'ancienne.
  _ecouterConnexion() {
    const cx = (this._hass && this._hass.connection) || null;
    if (cx === this._connexion) return;
    this._oublierConnexion();
    if (!cx || typeof cx.addEventListener !== 'function') return;
    this._connexion = cx;
    cx.addEventListener('ready', this._surReconnexion);
  }

  _oublierConnexion() {
    const cx = this._connexion;
    if (cx && typeof cx.removeEventListener === 'function') cx.removeEventListener('ready', this._surReconnexion);
    this._connexion = null;
  }

  _actualiser() {
    // La journée en cours se complète d'heure en heure. Juste après minuit, elle
    // n'a encore aucune heure compilée (`jusqu_a` nul) : on la relit aussi.
    if (this._vue !== 'jour' || !this._jour) return;
    if (this._jour.jusqu_a != null || this._date === this._aujourdhui()) this._charger();
  }
  disconnectedCallback() {
    clearInterval(this._minuterie);
    this._oublierConnexion();
  }

  _aujourdhui() {
    const tz = this._hass && this._hass.config && this._hass.config.time_zone;
    try {
      return new Intl.DateTimeFormat('en-CA', {
        timeZone: tz || undefined, year: 'numeric', month: '2-digit', day: '2-digit',
      }).format(new Date());
    } catch (e) {
      return iso(new Date());
    }
  }

  /* --------------------------------------------------------- données */

  async _charger() {
    if (!this._hass) return;
    const jeton = ++this._jeton;
    this._chargement = true;
    this._erreur = null;
    this._rendre();
    try {
      if (this._vue === 'jour') {
        const r = await this._hass.callWS({ type: 'energy_cost/day', date: this._date });
        if (jeton !== this._jeton) return;
        this._jour = r;
        this._date = r.date;
        this._heure = null;
      } else if (this._vue === 'config') {
        const r = await this._hass.callWS({ type: 'energy_cost/config' });
        if (jeton !== this._jeton) return;
        this._config = r;
      } else {
        const [annee, mois] = this._mois;
        const r = await this._hass.callWS({ type: 'energy_cost/month', year: annee, month: mois });
        if (jeton !== this._jeton) return;
        this._donneesMois = r;
      }
    } catch (e) {
      if (jeton !== this._jeton) return;
      this._erreur = detailErreur(e);
    }
    this._chargement = false;
    this._rendre();
  }

  /* --------------------------------------------------------- actions */

  _surClic(ev) {
    const cible = ev.target && ev.target.closest ? ev.target.closest('[data-action]') : null;
    if (!cible) return;
    const action = cible.dataset.action;
    const valeur = cible.dataset.valeur;
    if (action === 'vue') {
      if (valeur === this._vue) return;
      this._vue = valeur;
      this._fiche = null;
      this._erreurEcriture = null;
      if (valeur === 'mois') {
        const d = parse(this._date || this._aujourdhui());
        this._mois = [d.getUTCFullYear(), d.getUTCMonth() + 1];
      }
      this._charger();
    } else if (action === 'precedent' || action === 'suivant') {
      const pas = action === 'precedent' ? -1 : 1;
      if (this._vue === 'jour') {
        this._date = ajouterJours(this._date, pas);
      } else {
        const [a, m] = this._mois;
        const n = a * 12 + (m - 1) + pas;
        this._mois = [Math.floor(n / 12), (n % 12) + 1];
      }
      this._charger();
    } else if (action === 'aujourdhui') {
      this._date = this._aujourdhui();
      const d = parse(this._date);
      this._mois = [d.getUTCFullYear(), d.getUTCMonth() + 1];
      this._charger();
    } else if (action === 'unite') {
      this._unite = valeur === 'kwh' ? 'kwh' : 'eur';
      this._rendre();
    } else if (action === 'heure') {
      this._heure = Number(valeur);
      this._rendre();
    } else if (action === 'deplier') {
      if (this._ouverts.has(valeur)) this._ouverts.delete(valeur);
      else this._ouverts.add(valeur);
      this._rendre();
    } else if (action === 'ouvrir') {
      this._vue = 'jour';
      this._date = valeur;
      this._charger();
    } else if (action === 'maison') {
      this._maisonOuverte = !this._maisonOuverte;
      this._rendre();
    } else if (action === 'tout-a-suivre') {
      this._toutASuivre = !this._toutASuivre;
      this._rendre();
    } else if (action === 'voir-masquees') {
      this._voirMasquees = !this._voirMasquees;
      this._rendre();
    } else if (FICHES[action]) {
      this._ouvrirFiche(FICHES[action], valeur === undefined ? null : valeur, { action, valeur });
    } else if (action === 'choisir-mesure') {
      this._choisirMesure(valeur, cible.dataset.mesure);
    } else if (action === 'fiche-enregistrer') {
      this._enregistrerFiche();
    } else if (action === 'fiche-supprimer' || action === 'fiche-annuler') {
      // Premier clic sur « Supprimer » : demande de confirmation dans la fiche.
      if (!this._fiche) return;
      this._fiche.confirmer = action === 'fiche-supprimer';
      this._rendre();
      // À la confirmation, le focus va sur « Annuler » : deux Entrée ne suppriment pas.
      this._focaliser(`[role="dialog"] [data-action="${this._fiche.confirmer ? 'fiche-annuler' : 'fiche-supprimer'}"]`);
    } else if (action === 'fiche-confirmer') {
      this._supprimerFiche();
    } else if (action === 'fiche-fermer') {
      this._fermerFiche();
    } else if (action === 'suivre') {
      this._deposer(`mesure:${valeur}`, 'seuls');
    } else if (action === 'masquer' || action === 'reafficher') {
      this._masquer(valeur, action === 'masquer');
    }
  }

  _surChangement(ev) {
    const t = ev.target;
    if (t && t.dataset && t.dataset.action === 'filtre') {
      this._filtre = t.value;
      this._rendre();
    } else if (t && t.dataset && t.dataset.action === 'champ' && this._fiche) {
      // Sans redessin, pour garder le focus ; la valeur sert au message et au prochain dessin.
      const cle = t.dataset.valeur;
      this._fiche.valeurs[cle] = t.value;
      // Recherche en cours : les résultats marquent la mesure qui sera enregistrée.
      if (this._fiche.filtres && this._fiche.filtres[cle]) this._actualiserRecherche(cle);
    }
  }

  _surTouche(ev) {
    const t = ev.target;
    const action = t && t.dataset && t.dataset.action;
    const recherche = action === 'filtre-mesure' || action === 'choisir-mesure';
    if (recherche && (ev.key === 'ArrowDown' || ev.key === 'ArrowUp')) {
      if (this._parcourirResultats(t, ev.key === 'ArrowDown' ? 1 : -1) && ev.preventDefault) ev.preventDefault();
      return;
    }
    if (ev.key !== 'Escape') return;
    // Échap sur un résultat revient à la recherche et la vide.
    if (action === 'choisir-mesure') {
      const champ = this._champRecherche(t.dataset.valeur);
      if (champ) {
        if (ev.preventDefault) ev.preventDefault();
        champ.value = '';
        this._surSaisie({ target: champ });
        if (champ.focus) champ.focus();
        return;
      }
    }
    // Échap dans une recherche non vide la vide, sans fermer la fiche. Le panneau le fait
    // lui-même : tous les navigateurs ne vident pas un champ `search` sur Échap.
    if (action === 'filtre-mesure' && t.value) {
      if (ev.preventDefault) ev.preventDefault();
      t.value = '';
      this._surSaisie({ target: t });
      return;
    }
    if (this._fiche) {
      if (ev.preventDefault) ev.preventDefault();
      this._fermerFiche();
    }
  }

  /* ------------------------------------------------------------ rendu */

  _rendre() {
    let contenu;
    if (this._erreur) {
      contenu = `<p class="erreur">Données indisponibles : ${esc(this._erreur)}</p>`;
    } else if (this._vue === 'jour') {
      contenu = this._jour ? this._rendreJour(this._jour) : '<p class="muet">Chargement…</p>';
    } else if (this._vue === 'config') {
      contenu = this._config ? this._rendreConfig(this._config) : '<p class="muet">Chargement…</p>';
    } else {
      this._normaliserFiltre();
      contenu = this._donneesMois ? this._rendreMois(this._donneesMois) : '<p class="muet">Chargement…</p>';
    }
    // Fiche ouverte : boîte de dialogue modale, le reste de l'écran inerte.
    const fiche = this._vue === 'config' && this._config && this._fiche && !this._erreur
      ? this._rendreFiche(this._config) : '';
    const inerte = fiche ? ' inert' : '';
    this.shadowRoot.innerHTML = `
      <style>${STYLE}</style>
      <div class="barre"${inerte}><ha-menu-button></ha-menu-button><span>Energy Cost</span></div>
      <nav aria-label="Vues"${inerte}>
        <button type="button" data-action="vue" data-valeur="jour" ${this._vue === 'jour' ? 'aria-current="page"' : ''}>Jour</button>
        <button type="button" data-action="vue" data-valeur="mois" ${this._vue === 'mois' ? 'aria-current="page"' : ''}>Mois</button>
        <button type="button" data-action="vue" data-valeur="config" ${this._vue === 'config' ? 'aria-current="page"' : ''}>Configuration</button>
      </nav>
      <main aria-busy="${this._chargement}"${inerte}>
        ${this._rendreOutils()}
        ${contenu}
      </main>${fiche}`;
    const menu = this.shadowRoot.querySelector && this.shadowRoot.querySelector('ha-menu-button');
    if (menu) { menu.hass = this._hass; menu.narrow = this._narrow; }
  }

  _rendreOutils() {
    if (this._vue === 'config') return '';
    let titre;
    if (this._vue === 'jour') {
      titre = this._date ? `${libelleJour(this._date)} ${parse(this._date).getUTCFullYear()}` : '';
    } else {
      titre = this._mois ? `${cap(MOIS[this._mois[1] - 1])} ${this._mois[0]}` : '';
    }
    const unite = this._vue === 'jour' ? `
      <div class="bascule" role="group" aria-label="Unité du graphique">
        <button type="button" data-action="unite" data-valeur="eur" aria-pressed="${this._unite === 'eur'}">€</button>
        <button type="button" data-action="unite" data-valeur="kwh" aria-pressed="${this._unite === 'kwh'}">kWh</button>
      </div>` : this._rendreFiltre();
    const quoi = this._vue === 'jour' ? 'Jour' : 'Mois';
    return `
      <div class="outils">
        <div class="nav-date">
          <button type="button" class="rond" data-action="precedent" aria-label="${quoi} précédent">‹</button>
          <div class="titre-date">${esc(titre)}</div>
          <button type="button" class="rond" data-action="suivant" aria-label="${quoi} suivant">›</button>
          <button type="button" class="pilule" data-action="aujourdhui">Aujourd'hui</button>
        </div>
        ${unite}
      </div>`;
  }

  /* ----------------------------------------------------- configuration */

  // Écran Configuration (maquette B) : carte Maison repliée, bandeau des
  // nouvelles mesures, puis une colonne par groupe. Hors admin, lecture seule ;
  // en largeur étroite, les colonnes s'empilent et rien ne se glisse.
  _rendreConfig(c) {
    const tz = this._hass && this._hass.config && this._hass.config.time_zone;
    const admin = this._estAdmin();
    const glisser = admin && !this._narrow;
    const membres = c.groupes.flatMap((g) => g.membres);
    const vide = (g) => !g.stat_energie && !g.membres.length;
    // Même couleur que dans les écrans Jour et Mois : premier niveau calculé,
    // trié par nom ; le groupe vide, ignoré par le calcul, n'en prend pas.
    const couleurs = this._couleursAppareils([
      ...c.groupes.filter((g) => !vide(g)).map((g) => ({ id: g.id, nom: g.nom, groupe: null })),
      ...c.appareils.map((a) => ({ id: a.id, nom: a.nom, groupe: null })),
      ...c.groupes.flatMap((g) => g.membres.map((m) => ({ id: m.id, nom: m.nom, groupe: g.id }))),
    ]);
    const repereMaison = c.reference == null ? null : c.maintenant;
    const etats = [
      ...c.compteurs.map((x) => etatMesure(x.derniere, repereMaison)),
      ...[
        ...c.groupes.filter((g) => g.stat_energie).map((g) => g.derniere),
        ...c.appareils.map((a) => a.derniere),
        ...membres.map((m) => m.derniere),
      ].map((d) => etatMesure(d, c.reference)),
    ];
    const muettes = etats.filter((e) => e === 'muet' || e === 'jamais').length;
    const resume = [
      pluriel(c.compteurs.length, 'compteur'),
      pluriel(c.groupes.length, 'groupe'),
      pluriel(c.appareils.length + membres.length, 'appareil'),
    ];
    if (muettes) resume.push(`<span class="etat alerte">⚠ ${muettes} ${muettes > 1 ? 'mesures muettes' : 'mesure muette'}</span>`);

    // État court sur une carte : ✓ seul quand tout va bien.
    const etatCarte = (derniere) => {
      const e = etatMesure(derniere, c.reference);
      if (e === 'ok') return '<span class="etat ok" title="à jour">✓<span class="vh"> à jour</span></span>';
      return e ? texteEtat(e, derniere, tz) : '';
    };
    const carte = (a, couleur, claire) => {
      // Pas de poignée : l'ordre dans une colonne ne se règle pas, seul le groupe change.
      const contenu = `<span class="pastille${claire ? ' claire' : ''}" style="background:${couleur}"></span>`
        + `<span class="nom-app">${esc(a.nom)}</span>${a.enCours ? '' : etatCarte(a.derniere)}`;
      // Carte déposée, en attente de la réponse : grisée, ni fiche ni glisser.
      if (a.enCours) return `<div class="carte-app en-cours" aria-busy="true">${contenu}</div>`;
      if (!admin) return `<div class="carte-app">${contenu}</div>`;
      return `<button type="button" class="carte-app" data-action="fiche-appareil" data-valeur="${esc(a.id)}" `
        + `data-glisser="appareil:${esc(a.id)}"${glisser ? ' draggable="true"' : ''}>${contenu}</button>`;
    };
    const aucun = `<p class="discret">${glisser ? 'Aucun appareil : déposez-en un ici.' : 'Aucun appareil.'}</p>`;

    const seuls = `
      <section class="carte colonne" data-depot="seuls" aria-label="Appareils seuls">
        <div class="tete-colonne"><span class="titre-colonne">Appareils seuls</span>`
      + `<span class="discret compte">${c.appareils.length}</span></div>
        ${c.appareils.map((a) => carte(a, couleurs[a.id], false)).join('') || aucun}
      </section>`;

    const groupes = c.groupes.map((g) => {
      const titre = `<span class="pastille" style="background:${vide(g) ? NEUTRE : couleurs[g.id]}"></span>`
        + `<span class="titre-colonne">${esc(g.nom)}</span><span class="discret compte">${g.membres.length}</span>`;
      const tete = admin && !g.enCours
        ? `<button type="button" class="tete-colonne" data-action="fiche-groupe" data-valeur="${esc(g.id)}">${titre}</button>`
        : `<div class="tete-colonne">${titre}</div>`;
      let regle;
      if (g.stat_energie) {
        regle = `Compteur <span class="stat">${esc(g.stat_energie)}</span> ${etatCarte(g.derniere)}`
          + ` · reste « ${esc(g.nom_reste || 'Autres')} »`;
      } else if (vide(g)) {
        regle = 'Ni compteur ni appareil : ignoré dans les calculs.';
      } else {
        regle = 'Pas de compteur : total = somme des membres, pas de reste.';
      }
      return `
      <section class="carte colonne" data-depot="${esc(g.id)}" aria-label="Groupe ${esc(g.nom)}">
        ${tete}
        <p class="discret regle-groupe">${regle}</p>
        ${g.membres.map((m) => carte(m, couleurs[m.id], true)).join('') || aucun}
      </section>`;
    }).join('');

    const nouveau = admin ? `
      <section class="colonne nouveau" data-depot="nouveau" aria-label="Nouveau groupe">
        <button type="button" class="ajout" data-action="nouveau-groupe"><span aria-hidden="true">+</span> Nouveau groupe</button>
        ${glisser ? '<span class="discret">ou déposez un appareil ici pour en créer un</span>' : ''}
      </section>` : '';

    return `
      <div class="entete-config">
        <h1 class="titre-config">Configuration</h1>
        <span class="discret">${resume.join(' · ')}</span>
      </div>
      <div class="config">
        ${this._erreurEcriture ? `<p class="erreur" role="alert">${esc(this._erreurEcriture)}</p>` : ''}
        ${this._carteMaison(c, admin, repereMaison, tz)}
        ${admin ? this._bandeauASuivre(c, glisser) : ''}
        ${glisser ? '<p class="discret">Glissez un appareil vers une autre colonne pour changer son groupe.</p>' : ''}
        <div class="colonnes-config">${seuls}${groupes}${nouveau}</div>
        ${admin ? '' : '<p class="discret">Consultation seule : seul un administrateur peut modifier la configuration.</p>'}
      </div>`;
  }

  _carteMaison(c, admin, repereMaison, tz) {
    const ouvert = this._maisonOuverte;
    const plafond = Number(c.plafond_kwh).toLocaleString('fr-FR', { maximumFractionDigits: 1 });
    const etats = c.compteurs.map((x) => etatMesure(x.derniere, repereMaison));
    const muets = etats.filter((e) => e === 'muet' || e === 'jamais').length;
    let etat = '';
    if (repereMaison != null && c.compteurs.length) {
      etat = muets
        ? `<span class="etat alerte">⚠ ${muets} ${muets > 1 ? 'compteurs muets' : 'compteur muet'}</span>`
        : '<span class="etat ok">✓ tous à jour</span>';
    }
    const resume = [
      pluriel(c.compteurs.length, 'compteur'),
      ...(etat ? [etat] : []),
      c.abonnement_annuel == null ? 'abonnement non renseigné' : `abonnement ${euros(c.abonnement_annuel)}`,
      `plafond ${plafond} kWh`,
    ].join(' · ');
    const pastilles = c.compteurs.map((x) => {
      const p = PERIODES[x.periode];
      return `<span class="pastille" style="background:${p ? p.couleur : '#78909c'}"></span>`;
    }).join('');

    let liste = '';
    if (ouvert) {
      const lignes = c.compteurs.map((x) => {
        const p = PERIODES[x.periode] || { nom: x.periode, couleur: '#78909c' };
        const prix = x.prix == null ? '—' : `${nf(x.prix, 4)} €/kWh au ${libelleDate(x.prix_date, false)}`;
        const contenu = `<span class="nom"><span class="pastille" style="background:${p.couleur}"></span>${esc(p.nom)}</span>`
          + `<span class="stat">${esc(x.stat_energie)}</span><span class="prix">${prix}</span>`
          + texteEtat(etatMesure(x.derniere, repereMaison), x.derniere, tz);
        return admin
          ? `<button type="button" class="conf-ligne" data-action="fiche-compteur" data-valeur="${esc(x.id)}">${contenu}</button>`
          : `<div class="conf-ligne">${contenu}</div>`;
      }).join('');
      const abonnement = c.abonnement_annuel == null ? 'Abonnement annuel non renseigné'
        : `Abonnement annuel ${euros(c.abonnement_annuel)}`;
      const reglages = `${abonnement} · plafond de saut ${plafond} kWh`;
      liste = `
        <div class="liste-maison">
          ${lignes || '<p class="muet">Aucun compteur.</p>'}
          ${admin ? `<button type="button" class="conf-ligne reglages" data-action="fiche-reglages">${reglages}</button>`
            : `<p class="reglages">${reglages}</p>`}
          ${admin ? '<button type="button" class="ajout" data-action="nouveau-compteur"><span aria-hidden="true">+</span> Ajouter un compteur</button>' : ''}
        </div>`;
    }
    return `
      <section class="carte maison" aria-label="Maison">
        <button type="button" class="tete-maison" data-action="maison" aria-expanded="${ouvert}">
          <span class="titre-carte">Maison</span>
          <span class="pastilles" aria-hidden="true">${pastilles}</span>
          <span class="discret">${resume}</span>
          <span class="ouvrir">${ouvert ? 'Fermer' : 'Ouvrir'}</span>
        </button>
        ${liste}
      </section>`;
  }

  _bandeauASuivre(c, glisser) {
    // Absent quand il n'y a ni mesure à suivre ni mesure masquée.
    if (!c.a_suivre.length && !c.masquees.length) return '';
    const visibles = this._toutASuivre ? c.a_suivre : c.a_suivre.slice(0, 4);
    const mesures = visibles.map((m) => {
      const sid = esc(m.statistic_id);
      const nom = esc(m.nom);
      return `<div class="mesure" data-glisser="mesure:${sid}"${glisser ? ' draggable="true"' : ''}>`
        + `<span class="texte-mesure"><span>${nom}</span><span class="stat">${sid}</span></span>`
        + '<span class="gestes">'
        + `<button type="button" class="ajout" data-action="suivre" data-valeur="${sid}" aria-label="Suivre ${nom}">Suivre</button>`
        + `<button type="button" class="lien" data-action="masquer" data-valeur="${sid}" aria-label="Masquer ${nom}">Masquer</button>`
        + '</span></div>';
    }).join('');
    const liens = [];
    if (c.a_suivre.length > 4) {
      liens.push(`<button type="button" class="lien" data-action="tout-a-suivre" aria-expanded="${this._toutASuivre}">`
        + `${this._toutASuivre ? 'Voir moins' : `Voir les ${c.a_suivre.length - 4} autres`}</button>`);
    }
    if (c.masquees.length) {
      liens.push(`<button type="button" class="lien" data-action="voir-masquees" aria-expanded="${this._voirMasquees}">`
        + `${this._voirMasquees ? 'Cacher les masquées' : `Voir les masquées (${c.masquees.length})`}</button>`);
    }
    const masquees = this._voirMasquees && c.masquees.length ? `
        <ul class="masquees" aria-label="Mesures masquées">${c.masquees.map((m) => `<li><span>${esc(m.nom)}</span>`
          + `<span class="stat">${esc(m.statistic_id)}</span>`
          + `<button type="button" class="lien" data-action="reafficher" data-valeur="${esc(m.statistic_id)}"`
          + ` aria-label="Réafficher ${esc(m.nom)}">Réafficher</button></li>`).join('')}</ul>` : '';
    const aide = glisser
      ? 'Mesures en kWh de Home Assistant que vous ne suivez pas encore. Glissez-en une dans une colonne, ou « Suivre ».'
      : 'Mesures en kWh de Home Assistant que vous ne suivez pas encore. « Suivre » en fait un appareil seul.';
    return `
      <section class="carte bandeau" aria-label="Nouvelles mesures">
        <div class="entete-carte"><h2>Nouvelles mesures</h2><span class="discret">${aide}</span></div>
        ${mesures ? `<div class="mesures">${mesures}</div>` : '<p class="discret">Aucune nouvelle mesure à suivre.</p>'}
        ${liens.length ? `<div class="liens">${liens.join('<span class="discret" aria-hidden="true">·</span>')}</div>` : ''}
        ${masquees}
      </section>`;
  }

  /* -------------------------------------------------------- écritures */

  // Une commande d'écriture. Ne lève jamais : un appel qui échoue devient
  // `{erreur: {champ: null, message}}`, comme un refus. En succès, l'écran se
  // redessine avec la configuration renvoyée. Après un appel en échec ou un élément
  // introuvable, l'écran est sans doute périmé : la configuration est relue (l'appelant
  // affiche ensuite le message).
  async _ecrire(msg) {
    let r;
    try {
      r = await this._hass.callWS(msg);
    } catch (e) {
      await this._relireConfig();
      return { erreur: { champ: null, message: messageEchec(e) } };
    }
    if (!r || (!r.config && !r.erreur)) {
      return { erreur: { champ: null, message: "L'enregistrement a échoué : réponse inattendue de Home Assistant." } };
    }
    if (r.config) {
      this._config = r.config;
      this._rendre();
    } else if (String(r.erreur.message || '').startsWith(MSG_INTROUVABLE)) {
      await this._relireConfig();
    }
    return r;
  }

  // Relecture de la configuration après une écriture ratée. En cas d'échec, l'écran
  // est gardé tel quel (pas « Données indisponibles », qui cacherait le message) ;
  // rien ne change si l'utilisateur a quitté l'écran Configuration entre-temps.
  async _relireConfig() {
    let c;
    try {
      c = await this._hass.callWS({ type: 'energy_cost/config' });
    } catch (e) {
      return;
    }
    if (c && this._vue === 'config') {
      this._config = c;
      this._rendre(); // même si la fiche a été fermée pendant l'appel
    }
  }

  // Un geste d'écriture à la fois : un second geste pendant un appel est refusé,
  // sinon le rétablissement après une erreur rendrait un état faux. L'hôte porte
  // l'attribut `occupe` pendant l'appel (curseur « interdit » sur les cartes).
  // Renvoie ce que renvoie `fn`.
  async _geste(fn) {
    if (!this._estAdmin()) return undefined;
    if (this._occupe) {
      this._signalerOccupe();
      return undefined;
    }
    this._occupe = true;
    this.toggleAttribute('occupe', true);
    try {
      return await fn();
    } finally {
      this._occupe = false;
      this.toggleAttribute('occupe', false);
      if (this._erreurEcriture === MSG_OCCUPE) {
        this._erreurEcriture = null;
        this._rendre();
      }
    }
  }

  // Action refusée pendant un enregistrement : l'avis va dans la fiche ouverte, sinon en tête de l'écran.
  _signalerOccupe() {
    if (this._fiche) this._fiche.erreur = { champ: null, message: MSG_OCCUPE };
    else this._erreurEcriture = MSG_OCCUPE;
    this._rendre();
  }

  // Dépôt d'un appareil (`appareil:<id>`) ou d'une mesure à suivre (`mesure:<sid>`)
  // dans une colonne : `seuls`, l'id d'un groupe ou `nouveau`. Pendant l'appel, la
  // carte est déjà à sa nouvelle place, grisée ; une erreur la ramène.
  async _deposer(source, depot) {
    const c = this._config;
    if (!c || typeof source !== 'string' || typeof depot !== 'string') return;
    const i = source.indexOf(':');
    if (i < 0) return;
    const genre = source.slice(0, i);
    const cle = source.slice(i + 1); // un identifiant de statistique externe contient « : »
    const groupe = depot === 'seuls' || depot === 'nouveau' ? null : depot;
    if (groupe != null && !c.groupes.some((g) => g.id === groupe)) return;
    let mesure = null;
    if (genre === 'appareil') {
      const colonne = colonneDe(c, cle);
      if (colonne == null || colonne === depot) return;
    } else if (genre === 'mesure') {
      mesure = c.a_suivre.find((m) => m.statistic_id === cle);
      if (!mesure) return;
    } else {
      return;
    }
    const cree = await this._geste(async () => {
      this._erreurEcriture = null;
      let retour = c; // état rendu si l'appel échoue
      let local = deplacerLocalement(c, genre, cle, depot, mesure);
      this._config = local;
      this._rendre();
      let r;
      if (genre === 'appareil') {
        r = await this._ecrire(depot === 'nouveau'
          ? { type: 'energy_cost/groupe/enregistrer', nom: NOUVEAU_GROUPE, premier_membre: cle }
          : { type: 'energy_cost/deplacer', appareil: cle, groupe });
      } else {
        r = await this._ecrire({ type: 'energy_cost/appareil/enregistrer', nom: mesure.nom, stat_energie: cle, groupe });
        if (r.config && depot === 'nouveau') {
          // L'appareil existe désormais, seul : c'est l'état à rendre si le groupe échoue.
          retour = r.config;
          local = deplacerLocalement(r.config, 'appareil', r.id, 'nouveau');
          this._config = local;
          this._rendre();
          r = await this._ecrire({ type: 'energy_cost/groupe/enregistrer', nom: NOUVEAU_GROUPE, premier_membre: r.id });
        }
      }
      if (r.erreur) {
        if (this._config === local) this._config = retour;
        this._erreurEcriture = r.erreur.message;
        this._rendre();
        return null;
      }
      return depot === 'nouveau' ? r.id : null;
    });
    // Après l'écriture (aucune fiche ne s'ouvre pendant un enregistrement) : la fiche
    // du groupe créé, pour le nommer.
    if (cree != null) this._ouvrirFiche('groupe', cree);
  }

  async _masquer(sid, masquee) {
    if (!sid) return;
    await this._geste(async () => {
      this._erreurEcriture = null;
      const r = await this._ecrire({ type: 'energy_cost/masquer', statistic_id: sid, masquee });
      if (r.erreur) {
        this._erreurEcriture = r.erreur.message;
        this._rendre();
      }
    });
  }

  /* ------------------------------------------------- glisser-déposer */

  // Seulement pour un administrateur, écran Configuration en largeur normale, sans fiche
  // ouverte ni enregistrement en cours.
  _peutGlisser() {
    return this._vue === 'config' && !!this._config && this._estAdmin() && !this._narrow && !this._fiche
      && !this._occupe;
  }

  _surGlisser(ev) {
    const el = ev.target && ev.target.closest ? ev.target.closest('[data-glisser]') : null;
    if (!el || !ev.dataTransfer || !this._peutGlisser()) return;
    ev.dataTransfer.setData('text/plain', el.dataset.glisser);
    ev.dataTransfer.effectAllowed = 'move';
  }

  _surSurvol(ev) {
    const zone = ev.target && ev.target.closest ? ev.target.closest('[data-depot]') : null;
    if (!zone || !this._peutGlisser()) return;
    ev.preventDefault(); // la colonne accepte le dépôt
    if (ev.dataTransfer) ev.dataTransfer.dropEffect = 'move';
    this._marquerZone(zone);
  }

  _surSortie(ev) {
    const zone = ev.target && ev.target.closest ? ev.target.closest('[data-depot]') : null;
    if (!zone || zone !== this._zone) return;
    if (ev.relatedTarget && zone.contains && zone.contains(ev.relatedTarget)) return;
    this._marquerZone(null);
  }

  _surDepot(ev) {
    const zone = ev.target && ev.target.closest ? ev.target.closest('[data-depot]') : null;
    this._marquerZone(null);
    if (!zone || !this._peutGlisser()) return;
    ev.preventDefault();
    const source = ev.dataTransfer ? ev.dataTransfer.getData('text/plain') : '';
    if (source) this._deposer(source, zone.dataset.depot);
  }

  // Colonne survolée soulignée, sans redessiner l'écran pendant le glisser.
  _marquerZone(zone) {
    if (this._zone === zone) return;
    if (this._zone && this._zone.classList) this._zone.classList.remove('survol');
    this._zone = zone;
    if (zone && zone.classList) zone.classList.add('survol');
  }

  /* ------------------------------------------------------------ fiches */

  // Valeurs de départ d'une fiche, telles que l'écran les montre (première option
  // d'une liste comprise) ; null si l'élément n'existe pas ou plus.
  _valeursFiche(type, id) {
    const c = this._config;
    if (type === 'appareil') {
      const seul = c.appareils.find((a) => a.id === id);
      if (seul) return { nom: seul.nom, stat_energie: seul.stat_energie, groupe: '' };
      for (const g of c.groupes) {
        const m = g.membres.find((a) => a.id === id);
        if (m) return { nom: m.nom, stat_energie: m.stat_energie, groupe: g.id };
      }
      return null;
    }
    if (type === 'groupe') {
      if (id == null) return { nom: '', stat_energie: '', nom_reste: NOM_RESTE };
      const g = c.groupes.find((x) => x.id === id);
      return g ? { nom: g.nom, stat_energie: g.stat_energie || '', nom_reste: g.nom_reste || NOM_RESTE } : null;
    }
    if (type === 'compteur') {
      if (id == null) return { periode: Object.keys(PERIODES)[0], stat_energie: '', stat_cout: '' };
      const x = c.compteurs.find((k) => k.id === id);
      return x ? { periode: x.periode, stat_energie: x.stat_energie, stat_cout: x.stat_cout || '' } : null;
    }
    if (type === 'reglages') {
      return { abonnement_annuel: nombreAffiche(c.abonnement_annuel), plafond_kwh: nombreAffiche(c.plafond_kwh) };
    }
    return null;
  }

  // Fiches réservées à l'administrateur, hors enregistrement en cours ; `retour` : bouton
  // qui reprend le focus.
  _ouvrirFiche(type, id, retour = null) {
    if (!this._estAdmin() || !this._config || this._vue !== 'config') return;
    if (this._occupe) {
      this._signalerOccupe();
      return;
    }
    const valeurs = this._valeursFiche(type, id);
    if (!valeurs) return;
    this._erreurEcriture = null;
    this._fiche = { type, id, valeurs, erreur: null, confirmer: false };
    this._retourFiche = retour;
    this._rendre();
    this._focaliser('[role="dialog"] [data-action="champ"]');
  }

  _fermerFiche() {
    if (!this._fiche) return;
    this._fiche = null;
    this._rendre();
    const r = this._retourFiche;
    this._retourFiche = null;
    if (!r || !this.shadowRoot.querySelectorAll) return;
    const el = [...this.shadowRoot.querySelectorAll('[data-action]')]
      .find((x) => x.dataset.action === r.action && x.dataset.valeur === r.valeur);
    if (el && el.focus) el.focus();
  }

  _focaliser(sel) {
    const el = this.shadowRoot.querySelector && this.shadowRoot.querySelector(sel);
    if (el && el.focus) el.focus();
  }

  // Message d'enregistrement, clé par clé : HA refuse les clés inconnues et une
  // clé facultative absente est omise, jamais nulle. `{erreur}` si un nombre est illisible.
  _messageFiche(f) {
    const v = f.valeurs;
    const ident = f.id != null ? { ident: f.id } : {};
    if (f.type === 'appareil') {
      return {
        type: 'energy_cost/appareil/enregistrer', ...ident,
        nom: v.nom, stat_energie: v.stat_energie, groupe: v.groupe || null,
      };
    }
    if (f.type === 'groupe') {
      return {
        type: 'energy_cost/groupe/enregistrer', ...ident,
        nom: v.nom, stat_energie: v.stat_energie || null, nom_reste: v.nom_reste || null,
      };
    }
    if (f.type === 'compteur') {
      return {
        type: 'energy_cost/compteur/enregistrer', ...ident,
        periode: v.periode, stat_energie: v.stat_energie, stat_cout: String(v.stat_cout || '').trim() || null,
      };
    }
    const abonnement = nombreSaisi(v.abonnement_annuel);
    const plafond = nombreSaisi(v.plafond_kwh);
    if (Number.isNaN(abonnement)) {
      return { erreur: { champ: 'abonnement_annuel', message: 'Indiquez un montant en euros, par exemple 245,50, ou laissez vide.' } };
    }
    if (plafond == null || Number.isNaN(plafond)) {
      return { erreur: { champ: 'plafond_kwh', message: 'Indiquez un nombre de kWh, par exemple 15.' } };
    }
    return { type: 'energy_cost/reglages', abonnement_annuel: abonnement, plafond_kwh: plafond };
  }

  async _enregistrerFiche() {
    const f = this._fiche;
    if (!f) return;
    const msg = this._messageFiche(f);
    if (msg.erreur) {
      f.erreur = msg.erreur;
      this._rendre();
      this._focaliser('[role="dialog"] [aria-invalid="true"]');
      return;
    }
    await this._geste(async () => this._apresFiche(f, await this._ecrire(msg)));
  }

  async _supprimerFiche() {
    const f = this._fiche;
    const type = f && f.id != null ? SUPPRESSIONS[f.type] : null;
    if (!type) return;
    await this._geste(async () => this._apresFiche(f, await this._ecrire({ type, ident: f.id })));
  }

  // Après l'écriture d'une fiche : fermée en succès, gardée ouverte avec l'erreur sinon.
  _apresFiche(f, r) {
    if (this._fiche !== f) return; // fermée pendant l'appel
    if (!r.erreur) {
      this._fermerFiche();
      return;
    }
    f.erreur = r.erreur;
    f.confirmer = false;
    this._rendre();
    this._focaliser('[role="dialog"] [aria-invalid="true"]');
  }

  // Options de la liste des mesures de la fiche ouverte : l'actuelle, les nouvelles, les
  // masquées, réduites par la recherche. La mesure choisie et l'option vide restent
  // toujours : l'enregistrement envoie la valeur choisie, la liste ne doit pas en montrer une autre.
  _optionsMesures(c, cle, origine) {
    const f = this._fiche;
    const v = f.valeurs;
    let vide = null;
    if (f.type === 'groupe') vide = 'Aucun compteur';
    else if (f.type === 'compteur' && f.id == null) vide = 'Choisir une mesure…';
    const mots = this._motsRecherche(cle);
    const trouve = (m) => correspond(mots, m);
    const option = (valeur, libelle, choisie) => `<option value="${esc(valeur)}"${choisie ? ' selected' : ''}>${libelle}</option>`;
    const proposees = [...c.a_suivre, ...c.masquees].map((m) => m.statistic_id);
    const autres = [...new Set([origine[cle], v[cle]])].filter((x) => x && !proposees.includes(x));
    // Toute option qui correspond compte, gardée d'office ou non : « Aucune mesure »
    // est réservé aux recherches vraiment sans résultat.
    let trouvees = autres.filter((x) => trouve({ nom: '', statistic_id: x })).length;
    const groupeOptions = (titre, lst) => {
      const gardees = lst.filter((m) => m.statistic_id === v[cle] || trouve(m));
      trouvees += gardees.filter(trouve).length;
      return gardees.length ? `<optgroup label="${titre}">`
        + gardees.map((m) => option(m.statistic_id, `${esc(m.nom)} — ${esc(m.statistic_id)}`, m.statistic_id === v[cle])).join('')
        + '</optgroup>' : '';
    };
    const groupes = groupeOptions('Nouvelles mesures', c.a_suivre) + groupeOptions('Masquées', c.masquees);
    return (vide ? option('', esc(vide), !v[cle]) : '')
      + autres.map((x) => option(x, esc(x), x === v[cle])).join('')
      + (mots.length && !trouvees ? `<option value="" disabled>${MSG_AUCUNE_MESURE}</option>` : '')
      + groupes;
  }

  _motsRecherche(cle) {
    const f = this._fiche;
    return normaliser((f.filtres && f.filtres[cle]) || '').split(/\s+/).filter(Boolean);
  }

  // Mesures trouvées, affichées sous la recherche : la liste fermée ne montre pas le
  // filtrage, ces boutons si. Un clic en choisit une.
  // Mesures trouvées par la recherche `cle` : [mesure, masquée], ou null sans recherche.
  _mesuresTrouvees(c, cle, origine) {
    const v = this._fiche.valeurs;
    const mots = this._motsRecherche(cle);
    if (!mots.length) return null;
    const trouve = (m) => correspond(mots, m);
    const proposees = [...c.a_suivre, ...c.masquees].map((m) => m.statistic_id);
    const autres = [...new Set([origine[cle], v[cle]])].filter((x) => x && !proposees.includes(x))
      .map((x) => ({ nom: '', statistic_id: x }));
    return [...autres, ...c.a_suivre].filter(trouve).map((m) => [m, false])
      .concat(c.masquees.filter(trouve).map((m) => [m, true]));
  }

  // Annonce des lecteurs d'écran : le nombre de mesures trouvées, sans lire la liste.
  _statutRecherche(c, cle, origine) {
    const lignes = this._mesuresTrouvees(c, cle, origine);
    if (!lignes) return '';
    if (!lignes.length) return MSG_AUCUNE_MESURE;
    return lignes.length === 1 ? '1 mesure trouvée' : `${lignes.length} mesures trouvées`;
  }

  _resultatsMesures(c, cle, origine) {
    const v = this._fiche.valeurs;
    const lignes = this._mesuresTrouvees(c, cle, origine);
    if (!lignes) return '';
    if (!lignes.length) return `<p class="discret">${MSG_AUCUNE_MESURE}</p>`;
    return lignes.map(([m, masquee]) => {
      const choisie = m.statistic_id === v[cle];
      return `<button type="button" class="resultat" data-action="choisir-mesure" data-valeur="${cle}"`
        + ` data-mesure="${esc(m.statistic_id)}" aria-pressed="${choisie}">`
        + (m.nom ? `<span>${esc(m.nom)}</span>` : '')
        + `<span class="stat">${esc(m.statistic_id)}</span>`
        + (choisie ? '<span class="discret">mesure choisie</span>' : '')
        + (masquee ? '<span class="discret">masquée</span>' : '')
        + '</button>';
    }).join('');
  }

  _champRecherche(cle) {
    return this.shadowRoot.querySelector
      && this.shadowRoot.querySelector(`[data-action="filtre-mesure"][data-valeur="${cle}"]`);
  }

  // Flèches : de la recherche au premier résultat, d'un résultat à l'autre, et retour.
  // Renvoie vrai si le focus a bougé (la touche ne fait alors rien d'autre).
  _parcourirResultats(t, pas) {
    const cle = t.dataset.valeur;
    const zone = this.shadowRoot.getElementById && this.shadowRoot.getElementById(`resultats-${cle}`);
    if (!zone || !zone.querySelectorAll) return false;
    const boutons = [...zone.querySelectorAll('[data-action="choisir-mesure"]')];
    const i = boutons.indexOf(t); // -1 : depuis la recherche
    const suivant = i + pas;
    if (i < 0 && pas < 0) return false;
    if (suivant < 0) {
      const champ = this._champRecherche(cle);
      if (champ && champ.focus) champ.focus();
      return true;
    }
    if (suivant >= boutons.length) return boutons.length > 0;
    boutons[suivant].focus();
    return true;
  }

  _choisirMesure(cle, mesure) {
    const f = this._fiche;
    if (!f || !mesure) return;
    f.valeurs[cle] = mesure;
    f.filtres = { ...f.filtres, [cle]: '' };
    this._rendre();
    this._focaliser(`[role="dialog"] #fiche-${cle}`);
  }

  // Frappe dans une recherche de mesure : seuls les résultats et la liste changent, le
  // champ garde le focus.
  _surSaisie(ev) {
    const t = ev.target;
    if (!(t && t.dataset && t.dataset.action === 'filtre-mesure' && this._fiche && this._config)) return;
    const cle = t.dataset.valeur;
    this._fiche.filtres = { ...this._fiche.filtres, [cle]: t.value };
    this._actualiserRecherche(cle);
  }

  // Résultats et liste de la recherche `cle`, réécrits sur place.
  _actualiserRecherche(cle) {
    if (!this._config) return;
    const f = this._fiche;
    const origine = (f.id != null && this._valeursFiche(f.type, f.id)) || {};
    const element = (id) => this.shadowRoot.getElementById && this.shadowRoot.getElementById(id);
    const resultats = element(`resultats-${cle}`);
    if (resultats) resultats.innerHTML = this._resultatsMesures(this._config, cle, origine);
    const statut = element(`statut-${cle}`);
    if (statut) statut.innerHTML = this._statutRecherche(this._config, cle, origine);
    const liste = element(`fiche-${cle}`);
    if (liste) liste.innerHTML = this._optionsMesures(this._config, cle, origine);
  }

  _rendreFiche(c) {
    const f = this._fiche;
    const v = f.valeurs;
    // Valeurs enregistrées de l'élément (absentes pour un nouveau ou un supprimé).
    const origine = (f.id != null && this._valeursFiche(f.type, f.id)) || {};
    const champs = []; // clés dessinées : une erreur sur une autre clé va en tête
    const erreurDe = (cle) => (f.erreur && f.erreur.champ === cle ? f.erreur.message : null);
    const attributs = (cle) => `id="fiche-${cle}" data-action="champ" data-valeur="${cle}"`
      + (erreurDe(cle) ? ` aria-invalid="true" aria-describedby="fiche-erreur-${cle}"` : '');
    const bloc = (cle, libelle, controle, aide = '') => {
      champs.push(cle);
      const msg = erreurDe(cle);
      return `<div class="champ"><label for="fiche-${cle}">${libelle}</label>${controle}`
        + (aide ? `<span class="discret">${aide}</span>` : '')
        + (msg ? `<p class="erreur" role="alert" id="fiche-erreur-${cle}">${esc(msg)}</p>` : '')
        + '</div>';
    };
    const texte = (cle, extra = '') => `<input type="text" class="saisie" ${attributs(cle)}`
      + ` value="${esc(v[cle] == null ? '' : v[cle])}"${extra}>`;
    const option = (valeur, libelle, choisie) => `<option value="${esc(valeur)}"${choisie ? ' selected' : ''}>${libelle}</option>`;
    const liste = (cle, options) => `<select ${attributs(cle)}>${options}</select>`;
    // Mesure : une recherche, les mesures trouvées, puis la liste (les deux mis à jour sur
    // place pendant la frappe).
    const mesures = (cle) => {
      const filtre = (f.filtres && f.filtres[cle]) || '';
      return `<input type="search" class="saisie" data-action="filtre-mesure" data-valeur="${cle}"`
        + ` value="${esc(filtre)}" placeholder="Rechercher par nom ou identifiant…"`
        + ` aria-label="Rechercher une mesure" aria-controls="resultats-${cle} fiche-${cle}"`
        + ' autocomplete="off" spellcheck="false">'
        + `<div class="resultats" id="resultats-${cle}" role="group" aria-label="Mesures trouvées">`
        + `${this._resultatsMesures(c, cle, origine)}</div>`
        + `<p class="vh" role="status" id="statut-${cle}">${this._statutRecherche(c, cle, origine)}</p>`
        + liste(cle, this._optionsMesures(c, cle, origine));
    };

    let titre;
    let corps;
    let confirmation = '';
    const nom = origine.nom != null ? origine.nom : v.nom;
    if (f.type === 'appareil') {
      titre = `Appareil « ${esc(nom)} »`;
      corps = bloc('nom', 'Nom', texte('nom'))
        + bloc('stat_energie', "Mesure d'énergie", mesures('stat_energie'))
        + bloc('groupe', 'Groupe', liste('groupe', option('', 'Aucun (appareil seul)', !v.groupe)
          + c.groupes.filter((g) => !g.enCours).map((g) => option(g.id, esc(g.nom), g.id === v.groupe)).join('')));
      confirmation = `Supprimer l'appareil « ${nom} » ? Il disparaît des écrans Jour et Mois ; `
        + 'sa mesure revient dans « Nouvelles mesures ».';
    } else if (f.type === 'groupe') {
      titre = f.id == null ? 'Nouveau groupe' : `Groupe « ${esc(nom)} »`;
      corps = bloc('nom', 'Nom', texte('nom'))
        + bloc('stat_energie', 'Compteur du groupe', mesures('stat_energie'),
          'Facultatif. Sans compteur, le total du groupe est la somme de ses membres.')
        + bloc('nom_reste', 'Nom du reste', texte('nom_reste'),
          `Part du compteur que les membres ne mesurent pas ; « ${NOM_RESTE} » si vide.`);
      confirmation = `Supprimer le groupe « ${nom} » ? Ses appareils redeviennent des appareils seuls.`;
    } else if (f.type === 'compteur') {
      const libelle = (k) => (PERIODES[k] ? PERIODES[k].nom : k);
      titre = f.id == null ? 'Nouveau compteur' : `Compteur ${esc(libelle(origine.periode))}`;
      const periodes = PERIODES[v.periode] ? Object.keys(PERIODES) : [...Object.keys(PERIODES), v.periode];
      corps = bloc('periode', 'Période', liste('periode',
        periodes.map((k) => option(k, esc(libelle(k)), k === v.periode)).join('')))
        + bloc('stat_energie', "Index d'énergie (kWh)", mesures('stat_energie'))
        + bloc('stat_cout', 'Coût total (€)', texte('stat_cout', ' spellcheck="false"'),
          'Facultatif. Vide : la statistique « index_cost » si elle existe.');
      confirmation = `Supprimer le compteur ${libelle(origine.periode)} (${origine.stat_energie}) ? `
        + 'Sa consommation ne comptera plus dans la maison.';
    } else {
      titre = 'Abonnement et plafond';
      corps = bloc('abonnement_annuel', 'Abonnement annuel (€)', texte('abonnement_annuel', ' inputmode="decimal"'),
        'Vide : non renseigné.')
        + bloc('plafond_kwh', 'Plafond de saut (kWh)', texte('plafond_kwh', ' inputmode="decimal"'),
          'Une hausse horaire plus forte est écartée comme un saut de compteur.');
    }
    const enTete = f.erreur && !champs.includes(f.erreur.champ)
      ? `<p class="erreur" role="alert">${esc(f.erreur.message)}</p>` : '';
    let actions;
    if (f.confirmer) {
      actions = '<button type="button" class="bouton" data-action="fiche-annuler">Annuler</button>'
        + '<button type="button" class="bouton danger plein" data-action="fiche-confirmer">Supprimer</button>';
    } else {
      actions = (f.id != null && SUPPRESSIONS[f.type]
        ? '<button type="button" class="bouton danger a-gauche" data-action="fiche-supprimer">Supprimer</button>' : '')
        + '<button type="button" class="bouton" data-action="fiche-fermer">Annuler</button>'
        + '<button type="button" class="bouton principal" data-action="fiche-enregistrer">Enregistrer</button>';
    }
    return `
      <div class="voile" data-action="fiche-fermer"></div>
      <div class="carte fiche" role="dialog" aria-modal="true" aria-labelledby="fiche-titre">
        <h2 id="fiche-titre">${titre}</h2>
        ${enTete}
        ${corps}
        ${f.confirmer ? `<p class="confirmation" role="alert">${esc(confirmation)}</p>` : ''}
        <div class="actions-fiche">${actions}</div>
      </div>`;
  }

  /* ------------------------------------------------------------- jour */

  _couleursAppareils(appareils) {
    // Ordre alphabétique (puis identifiant) : stable d'un jour à l'autre, et
    // deux appareils de même nom ont chacun leur couleur. Une couleur par
    // élément de premier niveau ; les membres d'un groupe prennent la sienne.
    const tries = premierNiveau(appareils).sort((a, b) => a.nom.localeCompare(b.nom, 'fr') || (a.id < b.id ? -1 : 1));
    const couleurs = {};
    tries.forEach((a, i) => { couleurs[a.id] = PALETTE[i % PALETTE.length]; });
    for (const a of appareils) if (a.groupe != null) couleurs[a.id] = couleurs[a.groupe];
    return couleurs;
  }

  _visible(a) {
    return a.groupe == null || this._ouverts.has(a.groupe);
  }

  _nomElement(a, couleurs) {
    const pastille = `<i class="pastille${a.groupe != null ? ' claire' : ''}" style="background:${couleurs[a.id]}"></i>`;
    return a.type === 'groupe' ? this._boutonGroupe(a, pastille) : `${pastille}${esc(a.nom)}`;
  }

  _boutonGroupe(a, pastille) {
    const ouvert = this._ouverts.has(a.id);
    return `<button type="button" class="deplier" data-action="deplier" data-valeur="${esc(a.id)}" aria-expanded="${ouvert}">`
      + `<span class="chevron" aria-hidden="true">${ouvert ? '▾' : '▸'}</span>${pastille}${esc(a.nom)}</button>`;
  }

  _rendreJour(d) {
    const sansDonnees = !d.heures.length || (d.maison.kwh === 0 && d.heures.every((h) => h.periode == null));
    if (sansDonnees) {
      return `<section><h1>${esc(libelleJour(d.date))} : aucune mesure ce jour-là.</h1></section>`;
    }
    const couleurs = this._couleursAppareils(d.appareils);
    return `
      <section>${this._enteteJour(d)}</section>
      <div class="colonnes">
        ${this._graphique(d, couleurs)}
        ${this._tableauJour(d, couleurs)}
      </div>
      ${this._notesJour(d)}`;
  }

  _enteteJour(d) {
    // « Aujourd'hui » seulement pour aujourd'hui : un jour passé peut aussi
    // s'arrêter avant minuit si les statistiques ne sont plus compilées.
    let debut = libelleJour(d.date);
    if (d.jusqu_a != null) {
      debut = d.date === this._aujourdhui() ? `Aujourd'hui jusqu'à ${d.jusqu_a} h` : `${debut} jusqu'à ${d.jusqu_a} h`;
    }
    const couleur = COULEURS_JOUR.includes(d.couleur) ? `, jour ${d.couleur}` : '';
    const cout = d.maison.eur == null
      ? `coût inconnu pour ${kwh1(d.maison.kwh)}`
      : `<strong>${euros(d.maison.eur)}</strong> pour ${kwh1(d.maison.kwh)}`;
    const phrases = [];
    if (d.maison.eur && d.periodes.length > 1) {
      const lourde = d.periodes.find((p) => p.eur != null && p.eur > d.maison.eur / 2);
      if (lourde && PERIODES[lourde.periode]) {
        const n = d.heures.filter((h) => h.periode === lourde.periode).length;
        phrases.push(`Les ${n} heures ${PERIODES[lourde.periode].phrase} ont coûté ${euros(lourde.eur)}, `
          + `${Math.round((lourde.eur / d.maison.eur) * 100)} % de la journée.`);
      }
    }
    const v = d.veille;
    if (v && v.kwh > 0) {
      const cv = COULEURS_JOUR.includes(v.couleur) ? `, jour ${v.couleur}` : '';
      phrases.push(v.eur == null
        ? `La veille${cv}, ${kwh1(v.kwh)}, coût inconnu.`
        : `La veille${cv}, ${kwh1(v.kwh)} avaient coûté ${euros(v.eur)}.`);
    }
    return `<h1>${esc(debut)}${couleur} : ${cout}.</h1>`
      + (phrases.length ? `<p class="lede">${phrases.join(' ')}</p>` : '');
  }

  _valeurs(h, d) {
    // Segments d'une heure : premier niveau mesuré (un groupe = un segment),
    // puis non mesuré en haut.
    const eur = this._unite === 'eur';
    const segs = premierNiveau(d.appareils).filter((a) => !a.sans_mesure && h.appareils[a.id]).map((a) => {
      const v = h.appareils[a.id];
      const brut = eur ? v.eur : v.kwh;
      return { id: a.id, nom: a.nom, v: brut || 0, brut };
    });
    // `v` sert aux hauteurs du graphique (inconnu = 0) ; `brut` garde l'inconnu.
    const brut = eur ? h.non_mesure_eur : h.non_mesure_kwh;
    segs.push({ id: null, nom: 'Non mesuré', v: brut || 0, brut });
    return segs;
  }

  _graphique(d, couleurs) {
    const eur = this._unite === 'eur';
    const n = d.jusqu_a != null ? Math.max(24, d.heures.length) : d.heures.length;
    const totaux = d.heures.map((h) => this._valeurs(h, d).reduce((s, x) => s + x.v, 0));
    const max = Math.max(...totaux, eur ? 0.1 : 0.5);
    const pas = pasRond(max / 4);
    const haut = Math.ceil(max / pas) * pas;
    const ticks = [];
    for (let v = 0; v <= haut + 1e-9; v += pas) ticks.push(v);

    let choisie = this._heure;
    if (choisie == null || choisie >= d.heures.length) {
      choisie = 0;
      d.heures.forEach((h, i) => {
        const a = eur ? (h.maison_eur || 0) : h.maison_kwh;
        const b = eur ? (d.heures[choisie].maison_eur || 0) : d.heures[choisie].maison_kwh;
        if (a > b) choisie = i;
      });
    }

    const groupesP = groupes(d.heures, prixDesPeriodes(d.periodes));
    const bandes = groupesP.map((g) => {
      const p = PERIODES[g.periode];
      if (!p) return `<div class="bande" style="grid-column:${g.debut + 1} / ${g.fin + 2};border-top-color:transparent"></div>`;
      const prix = g.prix == null ? 'prix inconnu' : (g.fin - g.debut >= 2 ? `${nf(g.prix, 3)} €/kWh` : `${nf(g.prix, 3)} €`);
      return `<div class="bande" style="grid-column:${g.debut + 1} / ${g.fin + 2};background:${p.bande};border-top-color:${p.couleur}">`
        + `<span class="texte"><strong>${p.nom}</strong><br>${prix}</span></div>`;
    }).join('');

    const barres = d.heures.map((h, i) => {
      const segs = this._valeurs(h, d).map((s) => {
        const fond = s.id == null ? HACHURES : couleurs[s.id];
        return `<span style="height:${(s.v / haut) * 100}%;background:${fond}"></span>`;
      }).join('');
      const p = PERIODES[h.periode];
      const total = eur ? euros(h.maison_eur) : `${nf(h.maison_kwh, 2)} kWh`;
      return `<button type="button" class="barre-h" data-action="heure" data-valeur="${i}" aria-pressed="${i === choisie}"`
        + ` aria-label="${h.heure} h à ${(h.heure + 1) % 24} h${p ? `, ${p.nom}` : ''} : ${total}">${segs}</button>`;
    }).join('');

    const grilles = ticks.map((t) => `<div class="grille" style="bottom:${(t / haut) * 300}px"></div>`).join('');
    const axe = ticks.map((t) => `<span style="bottom:${(t / haut) * 300}px">${eur ? `${nf(t, 2)} €` : `${nf(t, 1)} kWh`}</span>`).join('');
    const heures = d.heures.map((h, i) => `<span>${i % 3 === 0 ? h.heure : ''}</span>`).join('');
    const vues = new Set();
    const legende = groupesP.filter((g) => PERIODES[g.periode] && !vues.has(g.periode) && vues.add(g.periode))
      .map((g) => `<span><i class="pastille" style="background:${PERIODES[g.periode].couleur}"></i>${PERIODES[g.periode].nom}`
        + `${g.prix == null ? '' : ` ${nf(g.prix, 3)} €`}</span>`).join('');

    return `
      <section class="carte graphique" aria-label="Graphique heure par heure">
        <div class="entete-carte">
          <h2>${eur ? 'Coût heure par heure' : 'Consommation heure par heure'}</h2>
          <span class="discret">Touchez une heure pour son détail</span>
        </div>
        <div class="legende">${legende}</div>
        <div class="zone">
          <div class="axe" aria-hidden="true">${axe}</div>
          <div class="trace" style="--n:${n}">
            <div class="plan">
              <div class="bandes" aria-hidden="true">${bandes}</div>
              ${grilles}
              <div class="barres">${barres}</div>
            </div>
            <div class="heures" aria-hidden="true">${heures}</div>
          </div>
        </div>
        ${this._detail(d, d.heures[choisie], couleurs)}
      </section>`;
  }

  _detail(d, h, couleurs) {
    if (!h) return '';
    const eur = this._unite === 'eur';
    const p = PERIODES[h.periode];
    let prix = h.prix == null ? 'prix inconnu' : `${nf(h.prix, 3)} €/kWh`;
    if (h.prix != null && h.prix_source === 'repris' && h.prix_repris_du) prix += ` (repris du ${libelleDate(h.prix_repris_du)})`;
    const parts = this._valeurs(h, d).map((s) => {
      const fond = s.id == null ? HACHURES : couleurs[s.id];
      const v = eur ? euros(s.brut) : (s.brut == null ? '—' : `${nf(s.brut, 2)} kWh`);
      return `<span><i class="pastille" style="background:${fond}"></i>${esc(s.nom)} <b>${v}</b></span>`;
    }).join('');
    const hors = h.hors_reseau_kwh > 0
      ? `<span>Hors réseau (batterie, solaire) <b>−${eur ? euros(h.hors_reseau_eur) : `${nf(h.hors_reseau_kwh, 2)} kWh`}</b></span>` : '';
    return `
      <div class="detail" aria-live="polite">
        <div><strong>${h.heure} h – ${(h.heure + 1) % 24} h : ${euros(h.maison_eur)} pour ${nf(h.maison_kwh, 2)} kWh</strong>
          <span class="muet">${p ? `${p.nom}, ` : ''}${prix}</span></div>
        <div class="parts">${parts}${hors}</div>
      </div>`;
  }

  _tableauJour(d, couleurs) {
    const lignes = [];
    // Un groupe sans mesure ce jour-là va en bas, avec ses membres s'il est déplié.
    const muets = new Set(d.appareils.filter((x) => x.type === 'groupe' && x.sans_mesure).map((x) => x.id));
    const absent = (a) => `<tr${a.groupe != null ? ' class="membre"' : ''}><th scope="row"><span class="nom">`
      + `${a.type === 'groupe' ? this._boutonGroupe(a, '') : esc(a.nom)}</span></th>`
      + `<td colspan="3" class="absent">${this._depuis(a.derniere_mesure, d.date)}</td></tr>`;
    for (const a of d.appareils.filter((x) => this._visible(x) && !muets.has(x.groupe)
      && !(x.sans_mesure && x.groupe == null))) {
      if (a.sans_mesure) {
        lignes.push(absent(a));
        continue;
      }
      lignes.push(ligneTableau(this._nomElement(a, couleurs), a.kwh, a.eur, a.part, a.groupe != null ? 'membre' : ''));
    }
    lignes.push(ligneTableau(`<i class="pastille" style="background:${HACHURES}"></i>Non mesuré`,
      d.non_mesure.kwh, d.non_mesure.eur, d.non_mesure.part));
    if (d.hors_reseau.kwh > 0.0005) {
      lignes.push(`<tr><th scope="row"><span class="nom">Hors réseau (batterie, solaire)</span></th>`
        + `<td>−${nf(d.hors_reseau.kwh, 2)}</td><td class="eur">${d.hors_reseau.eur == null ? '—' : `−${nf(d.hors_reseau.eur, 2)}`}</td><td></td></tr>`);
    }
    for (const a of d.appareils.filter((x) => x.sans_mesure && x.groupe == null)) {
      lignes.push(absent(a));
      if (muets.has(a.id) && this._ouverts.has(a.id)) {
        for (const m of d.appareils.filter((x) => x.groupe === a.id)) lignes.push(absent(m));
      }
    }
    const abonnement = d.abonnement_jour == null ? 'à saisir' : `${euros(d.abonnement_jour)} par jour`;
    return `
      <section class="carte tableau" aria-label="Coût par appareil">
        <h2 style="margin-bottom:12px">Ce que chaque appareil a coûté</h2>
        <table>
          <thead><tr><th scope="col">Appareil</th><th scope="col">kWh</th><th scope="col">€</th><th scope="col">Part</th></tr></thead>
          <tbody>${lignes.join('')}</tbody>
          <tfoot>
            <tr><th scope="row"><strong>Maison</strong></th><td>${nf(d.maison.kwh, 2)}</td>
              <td class="eur"><strong>${d.maison.eur == null ? '—' : nf(d.maison.eur, 2)}</strong></td><td></td></tr>
            <tr class="muet"><th scope="row">Abonnement</th><td colspan="3">${abonnement}</td></tr>
          </tfoot>
        </table>
      </section>`;
  }

  _depuis(derniere, jour) {
    if (!derniere) return 'jamais mesuré';
    const tz = this._hass && this._hass.config && this._hass.config.time_zone;
    const quand = new Date(derniere);
    const mois = quand.toLocaleDateString('fr-FR', { month: 'long', timeZone: tz || undefined });
    const annee = Number(quand.toLocaleDateString('fr-FR', { year: 'numeric', timeZone: tz || undefined }));
    return `aucune mesure depuis ${mois}${annee !== parse(jour).getUTCFullYear() ? ` ${annee}` : ''}`;
  }

  _notesJour(d) {
    const notes = [];
    const repris = [...new Set(d.heures.filter((h) => h.prix_source === 'repris' && h.prix_repris_du).map((h) => h.prix_repris_du))];
    if (repris.length) notes.push(`Prix repris du ${repris.map((x) => libelleDate(x)).join(', ')} pour les heures sans relevé.`);
    for (const s of d.sauts) notes.push(`Saut de compteur écarté (${nf(s.valeur, 0)} kWh).`);
    notes.push('Chaque heure est comptée au prix de sa période. « Non mesuré », c\'est la maison moins les appareils '
      + 'et groupes mesurés, chaque groupe compté une fois.');
    return `<ul class="notes">${notes.map((x) => `<li>${esc(x)}</li>`).join('')}</ul>`;
  }

  /* ------------------------------------------------------------- mois */

  _normaliserFiltre() {
    // Élément choisi absent de ce mois (reste d'un groupe, appareil ajouté
    // depuis) : retour à la maison entière, avant de construire le relevé.
    const appareils = this._donneesMois ? this._donneesMois.appareils : [];
    if (this._filtre !== 'maison' && !appareils.some((a) => a.id === this._filtre)) this._filtre = 'maison';
  }

  _rendreFiltre() {
    const m = this._donneesMois;
    const appareils = m ? m.appareils : [];
    this._normaliserFiltre();
    const options = [{ id: 'maison', nom: 'Maison entière' }, ...appareils].map((a) =>
      `<option value="${esc(a.id)}"${a.id === this._filtre ? ' selected' : ''}>`
      + `${esc(a.groupe != null ? `— ${a.nom}` : a.nom)}</option>`).join('');
    return `<label class="discret">Afficher <select data-action="filtre" aria-label="Afficher">${options}</select></label>`;
  }

  _rendreMois(m) {
    const nomMois = cap(MOIS[m.mois - 1]);
    if (!m.jours.length) {
      return `<section><h1>${nomMois} ${m.annee} : aucune mesure.</h1></section>`;
    }
    return `
      <section>${this._enteteMois(m, nomMois)}</section>
      <div class="colonnes">
        ${this._releve(m)}
        ${this._colonneMois(m)}
      </div>
      ${this._notesMois(m)}`;
  }

  _enteteMois(m, nomMois) {
    const enCours = m.jours.some((j) => j.en_cours);
    const cout = m.total.eur == null
      ? `coût inconnu pour ${nf(m.total.kwh, 0)} kWh`
      : `<strong>${euros(m.total.eur)}</strong> pour ${nf(m.total.kwh, 0)} kWh`;
    const debut = enCours ? `${nomMois}, au ${parse(m.jours[0].date).getUTCDate()}` : `${nomMois} ${m.annee}`;
    const phrases = [];
    if (m.projection != null) phrases.push(`À ce rythme, le mois finira vers ${euros(m.projection, 0)}.`);
    const p = m.annee_precedente;
    if (p) {
      phrases.push(p.eur == null
        ? `${nomMois} ${m.annee - 1} : ${nf(p.kwh, 0)} kWh, coût inconnu.`
        : `${nomMois} ${m.annee - 1} avait coûté ${euros(p.eur)} pour ${nf(p.kwh, 0)} kWh, au tarif de l'époque.`);
    }
    return `<h1>${esc(debut)} : ${cout}.</h1>`
      + (phrases.length ? `<p class="lede">${phrases.join(' ')}</p>` : '');
  }

  _releve(m) {
    const filtre = this._filtre;
    const valeur = (j) => {
      if (filtre === 'maison') return { kwh: j.kwh, eur: j.eur };
      return j.appareils[filtre] || { kwh: null, eur: null };
    };
    const max = Math.max(...m.jours.map((j) => valeur(j).eur || 0), 0.01);
    const lignes = m.jours.map((j) => {
      const v = valeur(j);
      const d = parse(j.date);
      const jourSemaine = cap(d.toLocaleDateString('fr-FR', { weekday: 'short', timeZone: 'UTC' }));
      const rouge = j.couleur === 'rouge';
      const cases = j.ruban.map((p) => `<i class="case" style="background:${PERIODES[p] ? PERIODES[p].couleur : 'transparent'}"></i>`).join('');
      const sous = [v.kwh == null ? 'aucune mesure' : `${nf(v.kwh, 1)} kWh`];
      if (j.en_cours) sous.push('en cours');
      if (j.sauts) sous.push('saut de compteur écarté');
      const prixMoyen = filtre === 'maison' && j.prix_moyen != null ? `${nf(j.prix_moyen, 3)} €` : '';
      const nomsCouleur = j.couleur && COULEURS_JOUR.includes(j.couleur) ? `, jour ${j.couleur}` : '';
      return `<button type="button" class="mois-ligne${rouge ? ' rouge' : ''}" data-action="ouvrir" data-valeur="${j.date}"`
        + ` aria-label="Ouvrir le ${d.getUTCDate()}${nomsCouleur} : ${[sous[0], v.eur == null ? 'coût inconnu' : euros(v.eur), ...sous.slice(1)].join(', ')}">`
        + `<span>${jourSemaine} ${d.getUTCDate()}<span class="petit">${sous.join(' · ')}</span></span>`
        + `<span class="ruban" style="--n:${Math.max(24, j.ruban.length)}" role="img" aria-label="Périodes de la journée">${cases}</span>`
        + `<span class="droite large">${v.kwh == null ? '' : nf(v.kwh, 1)}</span>`
        + `<span class="cout-barre large"><i style="width:${((v.eur || 0) / max) * 100}%"></i></span>`
        + `<span class="droite"><b>${euros(v.eur)}</b></span>`
        + `<span class="droite large discret">${prixMoyen}</span>`
        + '</button>';
    }).join('');
    const legende = ['bleu', 'blanc', 'rouge'].map((c) =>
      `<span><i class="pastille" style="background:${PERIODES[`${c}_hp`].couleur}"></i>`
      + `<i class="pastille" style="background:${PERIODES[`${c}_hc`].couleur}"></i>${cap(c)}</span>`).join('');
    const titre = filtre === 'maison' ? 'Relevé jour par jour'
      : `Relevé jour par jour : ${esc((m.appareils.find((a) => a.id === filtre) || {}).nom || '')}`;
    return `
      <section class="carte graphique" aria-label="Relevé jour par jour">
        <div class="entete-carte"><h2>${titre}</h2><span class="discret">Touchez un jour pour l'ouvrir heure par heure</span></div>
        <div class="legende" style="display:flex">${legende}<span>HP foncé, HC clair</span></div>
        <div>${lignes}</div>
      </section>`;
  }

  _colonneMois(m) {
    const periodes = m.periodes.map((p) => `<tr><th scope="row"><span class="nom">`
      + `<i class="pastille" style="background:${PERIODES[p.periode] ? PERIODES[p.periode].couleur : 'transparent'}"></i>`
      + `${PERIODES[p.periode] ? PERIODES[p.periode].nom : esc(p.periode)}</span></th>`
      + `<td>${nf(p.kwh, 1)}</td><td class="eur">${euros(p.eur)}</td></tr>`).join('');
    const couleurs = this._couleursAppareils(m.appareils);
    const appareils = m.appareils.filter((a) => this._visible(a)).map((a) => {
      const tr = a.groupe != null ? '<tr class="membre">' : '<tr>';
      if (a.sans_mesure) {
        const nom = a.type === 'groupe' ? this._boutonGroupe(a, '') : esc(a.nom);
        return `${tr}<th scope="row"><span class="nom">${nom}</span></th>`
          + '<td colspan="2" class="absent">aucune mesure ce mois-ci</td></tr>';
      }
      const nom = a.type === 'groupe' ? this._nomElement(a, couleurs) : esc(a.nom);
      return `${tr}<th scope="row"><span class="nom">${nom}</span></th><td>${nf(a.kwh, 1)}</td>`
        + `<td class="eur">${euros(a.eur)}</td></tr>`;
    }).join('');
    const abonnement = m.abonnement_mois == null ? 'à saisir' : euros(m.abonnement_mois);
    const hors = m.hors_reseau.kwh > 0.0005
      ? `<tr><th scope="row">Hors réseau (batterie, solaire)</th><td>−${nf(m.hors_reseau.kwh, 1)}</td>`
        + `<td class="eur">${m.hors_reseau.eur == null ? '—' : `−${euros(m.hors_reseau.eur)}`}</td></tr>` : '';
    return `
      <section class="carte tableau" aria-label="Coût du mois par période et par appareil">
        <h2 style="margin-bottom:12px">Par période</h2>
        <table>
          <thead><tr><th scope="col">Période</th><th scope="col">kWh</th><th scope="col">€</th></tr></thead>
          <tbody>${periodes}</tbody>
        </table>
        <h2 style="margin:20px 0 12px">Par appareil</h2>
        <table>
          <thead><tr><th scope="col">Appareil</th><th scope="col">kWh</th><th scope="col">€</th></tr></thead>
          <tbody>${appareils}
            <tr><th scope="row">Non mesuré</th><td>${nf(m.non_mesure.kwh, 1)}</td><td class="eur">${euros(m.non_mesure.eur)}</td></tr>
            ${hors}
          </tbody>
          <tfoot><tr class="muet"><th scope="row">Abonnement du mois</th><td colspan="2">${abonnement}</td></tr></tfoot>
        </table>
      </section>`;
  }

  _notesMois(m) {
    const sauts = m.jours.filter((j) => j.sauts).map((j) => parse(j.date).getUTCDate());
    const notes = ['Coût des appareils calculé heure par heure, au prix de chaque heure.'];
    if (sauts.length) notes.unshift(`Saut de compteur écarté le ${sauts.join(', ')}.`);
    return `<ul class="notes">${notes.map((x) => `<li>${esc(x)}</li>`).join('')}</ul>`;
  }
}

/* -------------------------------------------------------------- outils */

function pasRond(x) {
  const p = 10 ** Math.floor(Math.log10(x));
  for (const m of [1, 2, 2.5, 5, 10]) if (m * p >= x) return m * p;
  return 10 * p;
}

// Prix de chaque période sur la journée, compteur par compteur (€ ÷ kWh).
function prixDesPeriodes(periodes) {
  const prix = {};
  for (const p of periodes || []) if (p.eur != null && p.kwh > 0) prix[p.periode] = p.eur / p.kwh;
  return prix;
}

// Heures consécutives de même période : début, fin (indices) et prix. Le prix
// est celui de la période ; à défaut, la médiane des heures du groupe (les
// heures de 6 h et 22 h mêlent deux périodes).
function groupes(heures, prixPeriode = {}) {
  const out = [];
  heures.forEach((h, i) => {
    const dernier = out[out.length - 1];
    if (dernier && dernier.periode === h.periode) {
      dernier.fin = i;
      dernier.prixHeures.push(h.prix);
    } else {
      out.push({ periode: h.periode, debut: i, fin: i, prixHeures: [h.prix] });
    }
  });
  for (const g of out) {
    const connus = g.prixHeures.filter((x) => x != null).sort((a, b) => a - b);
    g.prix = prixPeriode[g.periode] != null ? prixPeriode[g.periode]
      : (connus.length ? connus[Math.floor(connus.length / 2)] : null);
  }
  return out;
}

// État d'une mesure : à jour si sa dernière ligne a au plus 3 h de retard sur
// la maison ; aucun état quand la maison elle-même n'a jamais été mesurée.
const RETARD_MAX = 3 * 3600 * 1000;
function etatMesure(derniere, reference) {
  if (reference == null) return null;
  if (derniere == null) return 'jamais';
  return Date.parse(derniere) >= Date.parse(reference) - RETARD_MAX ? 'ok' : 'muet';
}

function texteEtat(etat, derniere, tz) {
  if (etat === 'ok') return '<span class="etat ok">✓ à jour</span>';
  if (etat === 'jamais') return '<span class="etat alerte">⚠ jamais mesuré</span>';
  if (etat === 'muet') {
    const options = { day: 'numeric', month: 'long', year: 'numeric' };
    let jour;
    try {
      jour = new Date(derniere).toLocaleDateString('fr-FR', { ...options, timeZone: tz || undefined });
    } catch (e) {
      jour = new Date(derniere).toLocaleDateString('fr-FR', options);
    }
    return `<span class="etat alerte">⚠ muet depuis le ${jour}</span>`;
  }
  return '<span class="etat"></span>';
}

const pluriel = (n, mot) => `${n} ${mot}${n > 1 ? 's' : ''}`;

// Colonne d'un appareil : `seuls`, l'id de son groupe, ou null s'il est inconnu.
function colonneDe(c, id) {
  if (c.appareils.some((a) => a.id === id)) return 'seuls';
  const g = c.groupes.find((x) => x.membres.some((m) => m.id === id));
  return g ? g.id : null;
}

// Copie de la configuration où la carte a déjà rejoint la colonne `depot`, marquée
// en cours ; une mesure y devient un appareil provisoire, « nouveau » un groupe provisoire.
function deplacerLocalement(c, genre, cle, depot, mesure) {
  const copie = JSON.parse(JSON.stringify(c));
  let carte = null;
  if (genre === 'appareil') {
    for (const liste of [copie.appareils, ...copie.groupes.map((g) => g.membres)]) {
      const k = liste.findIndex((a) => a.id === cle);
      if (k >= 0) carte = liste.splice(k, 1)[0];
    }
  } else {
    copie.a_suivre = copie.a_suivre.filter((m) => m.statistic_id !== cle);
    carte = { id: '', nom: mesure.nom, stat_energie: cle, derniere: null };
  }
  if (!carte) return copie;
  carte.enCours = true;
  if (depot === 'seuls') {
    copie.appareils.push(carte);
  } else if (depot === 'nouveau') {
    copie.groupes.push({
      id: '', nom: NOUVEAU_GROUPE, stat_energie: null, nom_reste: null, derniere: null, membres: [carte], enCours: true,
    });
  } else {
    copie.groupes.find((g) => g.id === depot).membres.push(carte);
  }
  return copie;
}

// Nombre saisi à la française (« 7,5 ») : null si vide, NaN si illisible.
function nombreSaisi(s) {
  const t = String(s == null ? '' : s).replace(/[\s\u00a0\u202f]/g, '').replace(',', '.');
  if (!t) return null;
  const n = Number(t);
  return Number.isFinite(n) ? n : NaN;
}

const nombreAffiche = (x) => (x == null ? '' : String(x).replace('.', ','));

// Code de home-assistant-js-websocket pour une connexion coupée (ERR_CONNECTION_LOST).
const ERR_CONNEXION_PERDUE = 3;

// Détail d'un appel WebSocket rejeté. HA rejette avec `{code, message}` ; une connexion
// coupée (onglet en arrière-plan) rejette avec le message de résultat entier,
// `{type: 'result', success: false, error: {code: 3, message: 'Connection lost'}}`,
// ou avec le seul code.
function detailErreur(e) {
  const err = e && typeof e === 'object' && e.error && typeof e.error === 'object' ? e.error : e;
  if (err === ERR_CONNEXION_PERDUE || (err && err.code === ERR_CONNEXION_PERDUE)) {
    return 'connexion à Home Assistant perdue';
  }
  const detail = err && (err.message || err.code);
  return typeof detail === 'string' || typeof detail === 'number' ? String(detail) : String(err);
}

// Échec d'un appel WebSocket (`{code, message}` de HA, souvent en anglais) : phrase française.
function messageEchec(e) {
  if (e && e.code === 'unauthorized') {
    return "L'enregistrement a échoué : seul un administrateur peut modifier la configuration.";
  }
  return `L'enregistrement a échoué : ${detailErreur(e)}`;
}

function premierNiveau(appareils) {
  return appareils.filter((a) => a.groupe == null);
}

function ligneTableau(nom, kwh, eur, part, classe = '') {
  const jauge = part != null && part >= 0.05
    ? `<span class="jauge"><i style="width:${Math.round(part * 100)}%"></i></span>` : '';
  return `<tr${classe ? ` class="${classe}"` : ''}><th scope="row"><span class="nom">${nom}</span></th>`
    + `<td>${kwh == null ? '—' : nf(kwh, 2)}</td>`
    + `<td class="eur">${eur == null ? '—' : nf(eur, 2)}</td>`
    + `<td><span class="part">${pourcent(part)}${jauge}</span></td></tr>`;
}

customElements.define("energy-cost-panel", EnergyCostPanel);
})();
