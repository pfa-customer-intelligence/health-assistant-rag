// Écrans de l'Assistant Santé. Tout texte de l'API passe par textContent, jamais par innerHTML.
import * as api from './api.js';
import { creerArtere } from './artere.js';

const CATEGORIES = {
  definition_mesure: 'Définition et mesure', facteurs_risque: 'Facteurs de risque', hygiene_vie: 'Hygiène de vie',
  traitements: 'Traitements', complications: 'Complications', suivi: 'Suivi',
};
const LANGUES = { fr: 'Français', en: 'Anglais', ar: 'Arabe' };
const STATUTS = { draft: 'Brouillon', validated: 'Validé', withdrawn: 'Retiré' };
const IDEES = [
  ["Qu'est-ce que l'hypertension ?", "Quelle est la définition de l'hypertension artérielle ?"],
  ['Comment mesurer sa tension ?', 'Comment bien mesurer sa tension à la maison ?'],
  ['Combien de sel par jour ?', 'Quelle quantité de sel par jour est recommandée ?'],
  ['Quels facteurs de risque ?', 'Quels sont les principaux facteurs de risque ?'],
];
const RAPPEL = "L'assistant peut se tromper, même avec des sources. Vérifiez toujours dans le PDF.";
const MS_PAR_MOT = 55;

const $ = (selecteur, racine = document) => racine.querySelector(selecteur);
const $$ = (selecteur, racine = document) => [...racine.querySelectorAll(selecteur)];
const categorie = (code) => CATEGORIES[code] || code;
const langue = (code) => LANGUES[code] || code;
const pages = (a, b) => (a === b ? `page ${a}` : `pages ${a} à ${b}`);
const pluriel = (n, un, plusieurs) => `${n} ${n > 1 ? plusieurs : un}`;
const plat = (t) => t.toLowerCase().normalize('NFD').replace(/[\u0300-\u036f]/g, '').replace(/œ/g, 'oe').replace(/’/g, "'");

/** Crée un élément ; les enfants texte deviennent des nœuds texte. */
function el(balise, proprietes = {}, ...enfants) {
  const noeud = document.createElement(balise);
  for (const [nom, valeur] of Object.entries(proprietes)) {
    if (valeur === undefined || valeur === null || valeur === false) continue;
    if (nom === 'classe') noeud.className = valeur;
    else if (nom.startsWith('on')) noeud.addEventListener(nom.slice(2), valeur);
    else noeud.setAttribute(nom, valeur === true ? '' : valeur);
  }
  noeud.append(...enfants.flat().filter((enfant) => enfant !== null && enfant !== undefined && enfant !== false));
  return noeud;
}
const bouton = (texte, classe, onclick, autres = {}) => el('button', { type: 'button', classe, onclick, ...autres }, texte);
const message = (genre, texte) => el('p', { classe: `message ${genre}`, role: genre === 'erreur' ? 'alert' : 'status' }, texte);
const titre = (texte) => el('h2', { tabindex: '-1' }, texte);
const annoncer = (texte) => { $('#annonce').textContent = texte; };

const artere = creerArtere($('#artere'));
const etatInitial = () => ({
  session: Symbol('session'), identite: null, ecran: 'connexion', catalogue: [], generation: null,
  question: { phase: 'accueil', texte: '' }, theme: '', langue: '', filtre: '',
  recherche: { texte: '', limite: 4, resultat: null },
  analyse: { version: null, fonction: 'resume', plage: false, resultat: null, avis: null, enCours: null },
  administration: { onglet: 'versions', avis: null, mutation: null, confirmation: null, documentVise: '' },
});
let etat = etatInitial();

const valides = () => etat.catalogue.filter((doc) => doc.status === 'validated');
const estAdmin = () => etat.identite?.role === 'admin';

/* ---------- Session ---------- */

function quitter(avis = '') {
  api.fermerSession();
  etat = etatInitial();
  for (const url of adressesPdf.splice(0)) URL.revokeObjectURL(url);
  for (const contenu of $$('.volet .contenu')) contenu.replaceChildren();
  $('#champ-question').value = '';
  $('#erreur-question').hidden = true;
  $('#formulaire-connexion').reset();
  signaler($('#erreur-connexion'), avis);
  artere.generation(false);
  majGeneration();
  afficher('connexion');
}

function signaler(zone, texte) { zone.textContent = texte; zone.hidden = !texte; }

async function seConnecter(evenement) {
  evenement.preventDefault();
  const formulaire = evenement.currentTarget, envoi = $('button', formulaire), session = etat.session;
  signaler($('#erreur-connexion'), '');
  envoi.disabled = true;
  try {
    const identite = await api.connexion($('#email').value.trim(), $('#mot-de-passe').value);
    if (session !== etat.session) return;
    etat.identite = identite;
    formulaire.reset();
    $('#compte-email').textContent = identite.email;
    afficher('question');
    chargerCatalogue().catch(() => {});
  } catch (erreur) {
    signaler($('#erreur-connexion'), erreur.statut === 401 ? 'Email ou mot de passe incorrect.'
      : erreur.code === 'transport_error' ? "Connexion impossible. Vérifiez que l'API est disponible." : 'La connexion a échoué.');
    $('#mot-de-passe').focus();
  } finally { envoi.disabled = false; }
}

async function chargerCatalogue() {
  const session = etat.session, liste = await api.documents();
  if (session === etat.session) etat.catalogue = liste;
  return liste;
}

/* ---------- Navigation ---------- */

const RENDUS = {
  documents: ecranDocuments, recherche: ecranRecherche, analyse: ecranAnalyse,
  historique: ecranHistorique, administration: ecranAdministration,
};

function afficher(ecran, focus = true) {
  if (ecran === 'administration' && !estAdmin()) ecran = 'question';
  etat.ecran = ecran;
  const phase = etat.question.phase;
  const cible = ecran === 'connexion' ? 'scene-connexion' : ecran !== 'question' ? `volet-${ecran}`
    : phase === 'accueil' ? 'scene-accueil' : phase === 'attente' ? 'scene-attente' : 'volet-reponse';
  for (const section of $$('main > section')) {
    const ouvert = section.id === cible;
    section.classList.toggle('ouvert', ouvert);
    section.inert = !ouvert;
  }
  $('#navigation').hidden = $('#compte').hidden = ecran === 'connexion';
  for (const onglet of $$('.onglet')) {
    if (onglet.dataset.ecran === 'administration') onglet.hidden = !estAdmin();
    if (onglet.dataset.ecran === ecran) { onglet.setAttribute('aria-current', 'page'); marquer(ecran, false); } else onglet.removeAttribute('aria-current');
  }
  artere.mode(cible === 'scene-attente' ? 'attente' : cible.startsWith('volet') ? 'volet' : 'accueil');
  if (focus) {
    const section = document.getElementById(cible);
    section.scrollTop = 0;
    const visee = cible === 'scene-connexion' ? $('#email') : cible === 'scene-accueil' ? $('#champ-question') : $('h2', section);
    visee?.focus({ preventScroll: true });
  }
}

function marquer(ecran, pret) {
  const pastille = $(`.onglet[data-ecran="${ecran}"] .pastille`);
  if (!pastille) return;
  pastille.hidden = !pret;
  pastille.replaceChildren(pret ? el('span', { classe: 'hors-ecran' }, ' : résultat prêt') : '');
}

function ouvrirEcran(ecran) {
  if (ecran === 'question' && etat.ecran === 'question' && etat.question.phase !== 'attente') return nouvelleQuestion('');
  RENDUS[ecran]?.();
  afficher(ecran);
}

/** Remplace le contenu d'un volet sans le remonter en haut. */
function remplir(ecran, ...enfants) {
  $(`#volet-${ecran} .contenu`).replaceChildren(...enfants.flat().filter(Boolean));
  majGeneration();
}

/* ---------- Une seule génération à la fois ---------- */

async function generer(nom, appel) {
  if (etat.generation) return undefined;
  const session = etat.session;
  etat.generation = { nom, debut: performance.now() };
  artere.generation(true);
  majGeneration();
  try { return await appel(); } finally {
    if (session === etat.session) { etat.generation = null; artere.generation(false); majGeneration(); }
  }
}

function majGeneration() {
  const enCours = etat.generation;
  for (const b of $$('[data-generation]')) b.disabled = Boolean(enCours);
  for (const zone of $$('[data-explication]')) {
    zone.hidden = !enCours;
    zone.textContent = enCours ? `Une génération est déjà en cours (${enCours.nom}). Attendez sa fin pour en lancer une autre.` : '';
  }
  majChrono();
}

function majChrono() {
  const s = etat.generation ? Math.floor((performance.now() - etat.generation.debut) / 1000) : 0;
  const texte = s < 60 ? pluriel(s, 'seconde écoulée', 'secondes écoulées') : `${Math.floor(s / 60)} min ${String(s % 60).padStart(2, '0')} s écoulées`;
  for (const zone of $$('[data-chrono]')) zone.textContent = texte;
}
setInterval(majChrono, 500);

const explication = () => el('p', { classe: 'message info', 'data-explication': true, hidden: true });
const attenteLocale = (texte) => el('div', { classe: 'attente-locale' }, el('p', { role: 'status' }, el('strong', {}, texte)),
  $('#modele-courbe').content.cloneNode(true), el('p', { classe: 'chrono' }, el('span', { 'data-chrono': true }), '.'));

/* ---------- PDF ---------- */

const adressesPdf = [];

/** Lit le PDF avec le jeton, puis l'ouvre à la page voulue dans un nouvel onglet. */
async function ouvrirPdf(version, page, zone, avisEchec) {
  signaler(zone, '');
  const fenetre = window.open('', '_blank');   // ouvert pendant le clic, sinon le navigateur le bloque
  if (!fenetre) { signaler(zone, 'Le navigateur a bloqué le nouvel onglet. Autorisez-le pour ouvrir le PDF.'); return; }
  fenetre.opener = null;
  fenetre.document.title = 'Ouverture du PDF';
  try {
    const url = URL.createObjectURL(await api.pdf(version));
    adressesPdf.push(url);
    fenetre.location.replace(`${url}#page=${page}`);
  } catch (erreur) {
    fenetre.close();
    if (erreur.statut !== 401) signaler(zone, avisEchec || erreur.message);
  }
}

function boutonPdf(version, page, texte = `Ouvrir le PDF page ${page}`, classe = 'principal', avisEchec = '') {
  const zone = el('p', { classe: 'message erreur', role: 'alert', hidden: true });
  return [bouton(texte, classe, () => ouvrirPdf(version, page, zone, avisEchec)), zone];
}

function lienWeb(adresse, titreDocument) {
  if (!/^https?:\/\//i.test(adresse || '')) return null;
  return el('a', { href: adresse, target: '_blank', rel: 'noopener noreferrer', 'aria-label': `Page web de ${titreDocument}` }, 'Page web');
}

/* ---------- Question ---------- */

function nouvelleQuestion(texte) {
  etat.question = { phase: 'accueil', texte };
  $('#champ-question').value = texte;
  afficher('question');
}

async function demander(texte) {
  texte = texte.trim();
  signaler($('#erreur-question'), texte ? '' : 'Saisissez une question.');
  if (!texte || etat.generation) return;
  const session = etat.session, n = valides().length;
  $('#titre-attente').textContent = n ? `Je parcours ${n > 1 ? `les ${n}\u00a0documents` : 'le document'}` : 'Je parcours les documents';
  const demande = etat.question = { phase: 'attente', texte };
  const attente = generer('question', () => api.question(texte));
  afficher('question');
  annoncer('Question envoyée. La réponse prend en général de 1 à 3 minutes.');
  try {
    demande.resultat = await attente;
    demande.phase = 'reponse';
  } catch (erreur) { demande.erreur = erreur; demande.phase = 'probleme'; }
  if (session !== etat.session) return;
  ecranReponse(demande);
  if (etat.ecran === 'question') afficher('question'); else marquer('question', true);
  annoncer(demande.phase === 'reponse' ? 'Réponse reçue.' : 'La question n’a pas reçu de réponse.');
}

function actionsQuestion(texte, reprise) {
  return el('div', { classe: 'actions' },
    reprise && bouton('Réessayer', 'principal', () => demander(texte), { 'data-generation': true }),
    bouton('Modifier ma question', 'secondaire', () => nouvelleQuestion(texte)),
    bouton('Poser une autre question', 'secondaire', () => nouvelleQuestion('')));
}

function titreProbleme(erreur) {
  if (erreur.code === 'urgent_orientation') return 'Contactez les secours maintenant';
  if (erreur.statut === 422) return 'Je ne peux pas répondre à cette demande';
  if (erreur.code === 'transport_error') return 'La réponse n’est pas arrivée';
  return 'Le service n’a pas pu répondre';
}

function ecranReponse(demande) {
  const { texte, erreur, resultat } = demande;
  $('#volet-reponse').classList.toggle('urgence', erreur?.code === 'urgent_orientation');
  if (erreur) {
    const refus = erreur.statut === 422;
    remplir('reponse', titre(titreProbleme(erreur)),
      erreur.code === 'urgent_orientation' ? el('p', { classe: 'texte-urgence', role: 'alert' }, erreur.message) : message(refus ? 'info' : 'erreur', erreur.message),
      erreur.code !== 'urgent_orientation' && el('p', { classe: 'note' }, `Votre question : « ${texte} »`),
      explicationSi(!refus), actionsQuestion(texte, !refus));
    return;
  }
  const source = el('div', { classe: 'source attend', role: 'group', 'aria-label': 'Source citée' });
  const citations = resultat.citations || [];
  const elements = [titre(texte)];
  let mots = [];
  if (resultat.status === 'answered') {
    const paragraphes = decouper(resultat.answer || '', citations, (numero) => choisirSource(source, citations, numero));
    mots = paragraphes.flatMap((p) => [...p.children]);
    elements.push(...paragraphes);
    if (resultat.message) elements.push(message('info', resultat.message));
  } else {
    elements.push(message('info', resultat.message || 'Aucune réponse disponible.'));
    if (citations.length) elements.push(el('p', {}, citations.map((c) => boutonNumero(c.number, (n) => choisirSource(source, citations, n), true))));
  }
  if (citations.length) elements.push(source);
  elements.push(el('p', { classe: 'note' }, RAPPEL), resultat.disclaimer && el('p', { classe: 'note' }, resultat.disclaimer),
    actionsQuestion(texte, false));
  remplir('reponse', elements);
  if (citations.length) choisirSource(source, citations, citations[0].number);
  devoiler(mots, () => source.classList.remove('attend'));
}

const explicationSi = (utile) => (utile ? explication() : null);

function boutonNumero(numero, choisir, vu = false) {
  return bouton(String(numero), `numero${vu ? ' vu' : ''}`, () => choisir(numero), { 'aria-label': `Voir la source ${numero}`, 'aria-pressed': 'false', 'data-numero': numero });
}

/** Découpe la réponse en mots ; les [n] qui correspondent à une citation deviennent des boutons. */
function decouper(texte, citations, choisir) {
  const connus = new Set(citations.map((c) => c.number));
  return texte.split(/\n+/).filter((ligne) => ligne.trim()).map((ligne) => {
    const p = el('p', { classe: 'paragraphe' });
    for (const morceau of ligne.split(/(\[\d+\])/)) {
      const numero = Number(morceau.match(/^\[(\d+)\]$/)?.[1]);
      if (connus.has(numero)) { p.append(boutonNumero(numero, choisir)); continue; }
      for (const mot of morceau.split(/(?<=\s)/)) if (mot) p.append(el('span', { classe: 'mot' }, mot));
    }
    return p;
  });
}

function devoiler(mots, fin) {
  const montrer = (mot) => mot.classList.add('vu');
  if (matchMedia('(prefers-reduced-motion: reduce)').matches || !mots.length) { mots.forEach(montrer); fin(); return; }
  const debut = performance.now();
  let i = 0;
  const minuterie = setInterval(() => {
    const vise = Math.min(mots.length, Math.ceil((performance.now() - debut) / MS_PAR_MOT));
    while (i < vise) montrer(mots[i++]);
    if (i >= mots.length) { clearInterval(minuterie); fin(); }
  }, MS_PAR_MOT);
}

function choisirSource(zone, citations, numero) {
  const c = citations.find((citation) => citation.number === numero), rang = citations.indexOf(c);
  for (const b of $$('.numero', zone.parentElement)) b.setAttribute('aria-pressed', String(Number(b.dataset.numero) === numero));
  zone.replaceChildren(
    el('div', { classe: `feuille${rang % 2 ? ' paire' : ''}`, 'aria-hidden': 'true' },
      Array.from({ length: 9 }, (_, i) => el('div', { classe: `ligne${i === 3 + rang % 4 || i === 4 + rang % 4 ? ' vive' : ''}` })), el('span', {}, String(c.page_start))),
    el('div', { classe: 'source-texte' },
      el('h3', {}, c.title), el('p', {}, `${c.source}, ${pages(c.page_start, c.page_end)}`),
      el('p', {}, el('span', { classe: 'extrait' }, c.excerpt)),
      el('div', { classe: 'actions' }, boutonPdf(c.version_id, c.page_start), lienWeb(c.source_url, c.title))));
}

/* ---------- Documents ---------- */

function globule(nbPages) {
  const zone = el('span', { classe: 'globule' }, $('#modele-globule').content.cloneNode(true));
  const taille = Math.round(16 + 44 * Math.sqrt(Math.min(nbPages, 342) / 342));
  $('svg', zone).setAttribute('width', taille);
  $('svg', zone).setAttribute('height', taille);
  return zone;
}
const detail = (doc) => [doc.source, doc.publication_date?.slice(0, 4), langue(doc.language)].filter(Boolean).join(', ');
const texteDocument = (doc) => el('span', { classe: 'doc-texte' }, el('strong', {}, doc.title), el('span', {}, detail(doc)));

async function ecranDocuments() {
  dessinerDocuments();
  const session = etat.session;
  try { await chargerCatalogue(); } catch (erreur) {
    if (session === etat.session) remplir('documents', titre('Documents'), message('erreur', erreur.message), bouton('Réessayer', 'principal', ecranDocuments));
    return;
  }
  if (session === etat.session) dessinerDocuments();
}

function dessinerDocuments() {
  const entete = titre(''), liste = el('ul', { classe: 'liste' }), zone = el('p', { classe: 'message erreur', role: 'alert', hidden: true });
  const themes = el('div', { classe: 'pastilles', role: 'group', 'aria-label': 'Catégorie' });
  const langues = el('select', { id: 'filtre-langue' }, el('option', { value: '' }, 'Toutes'),
    [...new Set(valides().map((d) => d.language))].map((code) => el('option', { value: code }, langue(code))));
  const champ = el('input', { id: 'filtre-texte', type: 'search', maxlength: 200, placeholder: 'Titre ou organisme' });
  const maj = () => {
    const visibles = valides().filter((d) => (!etat.theme || d.category === etat.theme) && (!etat.langue || d.language === etat.langue)
      && plat(`${d.title} ${d.source} ${d.reference || ''}`).includes(plat(etat.filtre.trim())));
    entete.textContent = pluriel(visibles.length, 'document validé', 'documents validés');
    for (const b of themes.children) b.setAttribute('aria-pressed', String(b.dataset.theme === etat.theme));
    liste.replaceChildren(...visibles.map((d) => el('li', { classe: 'rangee' },
      el('button', { type: 'button', classe: 'doc', title: 'Ouvrir le PDF', onclick: () => ouvrirPdf(d.version_id, 1, zone) },
        globule(d.page_count), texteDocument(d), el('span', { classe: 'pages' }, `${d.page_count} p.`)),
      lienWeb(d.source_url, d.title))));
    if (!visibles.length) liste.append(el('li', {}, message('info', 'Aucun document accessible avec ces critères.')));
  };
  themes.append(...[['', 'Tous'], ...Object.entries(CATEGORIES)].map(([code, nom]) => bouton(nom, 'choix', () => { etat.theme = code; maj(); }, { 'data-theme': code })));
  langues.value = etat.langue; champ.value = etat.filtre;
  langues.addEventListener('change', () => { etat.langue = langues.value; maj(); });
  champ.addEventListener('input', () => { etat.filtre = champ.value; maj(); });
  maj();
  remplir('documents', entete, themes, el('div', { classe: 'formulaire' },
    el('div', { classe: 'champ' }, el('label', { for: 'filtre-texte' }, 'Rechercher un titre'), champ),
    el('div', { classe: 'champ' }, el('label', { for: 'filtre-langue' }, 'Langue'), langues)), zone, liste);
}

/* ---------- Recherche ---------- */

function ecranRecherche() {
  const r = etat.recherche, resultats = el('div', { classe: 'liste espacee', id: 'resultats' });
  const champ = el('input', { id: 'sujet', type: 'text', maxlength: 2000, value: r.texte });
  const limite = el('input', { id: 'limite', type: 'number', min: 1, max: 10, value: r.limite });
  const envoi = el('button', { type: 'submit', classe: 'principal' }, 'Rechercher');
  const montrer = (...enfants) => resultats.replaceChildren(...enfants.flat().filter(Boolean));
  async function chercher(evenement) {
    evenement.preventDefault();
    const session = etat.session;
    r.texte = champ.value.trim();
    r.limite = Number(limite.value);
    if (!r.texte) return montrer(message('erreur', 'Saisissez un sujet de recherche.'));
    if (!Number.isInteger(r.limite) || r.limite < 1 || r.limite > 10) return montrer(message('erreur', 'Le nombre de passages va de 1 à 10.'));
    envoi.disabled = true;
    montrer(message('info', 'Recherche dans les documents validés…'));
    try { r.resultat = await api.recherche(r.texte, r.limite); } catch (erreur) {
      r.resultat = null;
      if (session === etat.session) montrer(blocErreur(erreur));
      return;
    } finally { envoi.disabled = false; }
    if (session === etat.session) montrer(passages(r.resultat));
  }
  remplir('recherche', titre('Chercher un passage'), el('p', { classe: 'note' }, 'La recherche montre des extraits des documents, sans rédiger de réponse.'),
    el('form', { classe: 'formulaire', novalidate: true, onsubmit: chercher },
      el('div', { classe: 'champ pleine' }, el('label', { for: 'sujet' }, 'Sujet à rechercher'), champ),
      el('div', { classe: 'champ' }, el('label', { for: 'limite' }, 'Nombre de passages (1 à 10)'), limite),
      el('div', { classe: 'champ pleine actions' }, envoi)), resultats);
  if (r.resultat) montrer(passages(r.resultat));
}

function blocErreur(erreur) {
  if (erreur.code !== 'urgent_orientation') return message(erreur.statut === 422 ? 'info' : 'erreur', erreur.message);
  return el('div', { classe: 'encart-urgence', role: 'alert' }, el('h3', {}, titreProbleme(erreur)), el('p', { classe: 'texte-urgence' }, erreur.message));
}

function passages(resultat) {
  if (resultat.status === 'no_results' || !resultat.passages.length) return message('info', 'Aucun passage suffisamment pertinent dans les documents validés.');
  return resultat.passages.map(({ reference, text: brut, distance }) => {
    const text = brut.replace(/\s*\n\s*/g, '\n').trim(), long = text.length > 420;
    return el('article', { classe: 'carte' }, el('h3', {}, reference.title), el('p', {}, `${reference.source}, ${pages(reference.page_start, reference.page_end)}`),
      el('p', { classe: 'passage' }, long ? `${text.slice(0, 420).trimEnd()}…` : text),
      long && el('details', {}, el('summary', {}, 'Lire le passage entier'), el('p', { classe: 'passage' }, text)),
      el('div', { classe: 'actions' }, boutonPdf(reference.version_id, reference.page_start), lienWeb(reference.source_url, reference.title)),
      typeof distance === 'number' && el('p', { classe: 'note' }, `Distance sémantique : ${distance.toFixed(3).replace('.', ',')} (plus elle est basse, plus le passage est proche)`));
  });
}

/* ---------- Analyse : la sélection est un version_id, jamais un rang ni un libellé ---------- */

const RETIRE = "Ce document n'est plus disponible : il a été retiré du catalogue. Choisissez-en un autre.";

async function ecranAnalyse() {
  dessinerAnalyse();
  const session = etat.session;
  try { await chargerCatalogue(); } catch (erreur) { if (session === etat.session) { etat.analyse.avis = erreur.message; dessinerAnalyse(); } return; }
  if (session !== etat.session) return;
  verifierSelection();
  dessinerAnalyse();
}

/** Renvoie le document choisi s'il est toujours validé ; sinon efface la sélection. */
function verifierSelection() {
  const a = etat.analyse, doc = valides().find((d) => d.version_id === a.version);
  if (a.version && !doc) { a.version = null; a.avis = RETIRE; }
  return doc;
}

function dessinerAnalyse() {
  const a = etat.analyse, doc = valides().find((d) => d.version_id === a.version);
  const blocs = [titre('Analyser un document')];
  if (a.avis) blocs.push(message('erreur', a.avis));
  if (!doc) {
    blocs.push(el('p', {}, valides().length ? 'Choisissez un document validé.' : 'Aucun document validé disponible pour l’analyse.'),
      el('ul', { classe: 'liste' }, valides().map((d) => el('li', { classe: 'rangee' },
        el('button', { type: 'button', classe: 'doc', 'data-version': d.version_id, onclick: () => { a.version = d.version_id; a.avis = null; a.plage = false; dessinerAnalyse(); afficher('analyse'); } },
          globule(d.page_count), texteDocument(d), el('span', { classe: 'pages' }, `${d.page_count} p.`))))));
  } else blocs.push(...formulaireAnalyse(doc));
  if (a.enCours) blocs.push(el('div', { classe: 'resultat' }, attenteLocale(`${a.enCours.nom} de « ${a.enCours.titre} »`)));
  else if (a.resultat) blocs.push(resultatAnalyse(a.resultat));
  remplir('analyse', blocs);
}

function formulaireAnalyse(doc) {
  const a = etat.analyse;
  const fonction = (code, nom) => bouton(nom, 'choix', () => { a.fonction = code; dessinerAnalyse(); }, { 'aria-pressed': String(a.fonction === code) });
  const premiere = el('input', { id: 'premiere', type: 'number', min: 1, max: doc.page_count, value: 1 });
  const derniere = el('input', { id: 'derniere', type: 'number', min: 1, max: doc.page_count, value: doc.page_count });
  const erreur = el('p', { classe: 'message erreur', role: 'alert', hidden: true });
  const lancer = () => {
    let plage;
    if (a.fonction === 'resume' && a.plage) {
      plage = { first_page: Number(premiere.value), last_page: Number(derniere.value) };
      const bornes = Object.values(plage);
      if (!bornes.every((n) => Number.isInteger(n) && n >= 1 && n <= doc.page_count)) return signaler(erreur, `Les pages vont de 1 à ${doc.page_count}.`);
      if (plage.first_page > plage.last_page) return signaler(erreur, 'La première page doit précéder la dernière.');
    }
    return analyser(doc.version_id, a.fonction, plage);
  };
  return [
    el('div', { classe: 'carte', id: 'document-choisi' }, el('h3', {}, doc.title), el('p', {}, `${detail(doc)}, ${pluriel(doc.page_count, 'page', 'pages')}`),
      el('div', { classe: 'actions' }, bouton('Choisir un autre document', 'secondaire petit', () => { a.version = null; a.avis = null; dessinerAnalyse(); afficher('analyse'); }))),
    el('div', { classe: 'pastilles', role: 'group', 'aria-label': 'Fonction' }, fonction('resume', 'Résumé'), fonction('classement', 'Classement')),
    a.fonction === 'resume' && el('div', {}, bouton('Limiter à des pages', 'choix', () => { a.plage = !a.plage; dessinerAnalyse(); }, { 'aria-pressed': String(a.plage) })),
    a.fonction === 'resume' && a.plage && el('div', { classe: 'formulaire' },
      el('div', { classe: 'champ' }, el('label', { for: 'premiere' }, 'Première page'), premiere),
      el('div', { classe: 'champ' }, el('label', { for: 'derniere' }, 'Dernière page'), derniere)),
    erreur, explication(),
    el('div', { classe: 'actions' }, bouton(a.fonction === 'resume' ? 'Résumer ce document' : 'Classer ce document', 'principal', lancer, { id: 'lancer-analyse', 'data-generation': true })),
  ].filter(Boolean);
}

async function analyser(version, fonction, plage) {
  if (etat.generation) return;
  const session = etat.session, a = etat.analyse;
  a.avis = null; a.resultat = null;
  // Le catalogue a pu changer depuis le choix : on le relit avant d'envoyer quoi que ce soit.
  try { await chargerCatalogue(); } catch (erreur) { if (session === etat.session) { a.avis = erreur.message; dessinerAnalyse(); } return; }
  if (session !== etat.session || etat.generation) return;
  const doc = valides().find((d) => d.version_id === version);
  if (!doc) { verifierSelection(); a.avis = RETIRE; dessinerAnalyse(); return; }
  const nom = fonction === 'resume' ? 'Résumé' : 'Classement';
  a.enCours = { nom, titre: doc.title };
  const attente = generer(nom.toLowerCase(), () => (fonction === 'resume' ? api.resume(version, plage) : api.classement(version)));
  dessinerAnalyse();
  try { a.resultat = { nom, titre: doc.title, donnees: await attente }; } catch (erreur) {
    if (session !== etat.session) return;
    if (erreur.code === 'version_not_found') { if (a.version === version) a.version = null; a.avis = RETIRE; } else a.resultat = { nom, titre: doc.title, erreur };
  }
  if (session !== etat.session) return;
  a.enCours = null;
  dessinerAnalyse();
  if (etat.ecran === 'analyse') $('#volet-analyse .resultat')?.scrollIntoView({ block: 'nearest' }); else marquer('analyse', true);
  annoncer(a.resultat?.donnees ? `${nom} terminé.` : `${nom} : aucun résultat.`);
}

function resultatAnalyse({ nom, titre: sujet, donnees: d, erreur }) {
  const blocs = [el('h3', {}, `${nom} de « ${d?.title || sujet} »`)];
  if (erreur) return el('div', { classe: 'resultat' }, blocs, message('erreur', erreur.message), el('p', { classe: 'note' }, 'Vous pouvez relancer l’analyse ou choisir un autre document.'));
  if (d.message) blocs.push(message('info', d.message));
  if (nom === 'Résumé') {
    if (d.summary) blocs.push(...d.summary.split(/\n+/).filter(Boolean).map((p) => el('p', { classe: 'paragraphe' }, p)));
    if (d.covered_first_page) blocs.push(el('p', { classe: 'note' }, `Contenu couvert : ${pages(d.covered_first_page, d.covered_last_page)}`));
  } else {
    if (d.primary_category) blocs.push(message('succes', `Catégorie proposée : ${categorie(d.primary_category)}`));
    if (d.secondary_categories.length) blocs.push(el('p', {}, `Autres catégories : ${d.secondary_categories.map(categorie).join(', ')}`));
    if (d.justification) blocs.push(el('p', {}, d.justification));
    blocs.push(el('p', { classe: 'note' }, 'Proposition à vérifier par une personne.'));
  }
  blocs.push(el('p', { classe: 'note' }, `Passages utilisés : ${d.passages_used} sur ${d.passages_selected}`), ...d.limits.map((limite) => message('info', limite)));
  for (const { reference, number } of (nom === 'Résumé' ? d.citations : d.evidence)) {
    blocs.push(el('div', { classe: 'carte' }, el('p', {}, el('strong', {}, `${number ? `[${number}] ` : ''}${reference.title}`)),
      el('p', {}, `${reference.source}, ${pages(reference.page_start, reference.page_end)}`),
      el('div', { classe: 'actions' }, boutonPdf(reference.version_id, reference.page_start, undefined, 'secondaire petit'), lienWeb(reference.source_url, reference.title))));
  }
  blocs.push(el('p', { classe: 'note' }, RAPPEL));
  return el('div', { classe: 'resultat' }, blocs);
}

/* ---------- Historique ---------- */

const dateLisible = (iso) => new Intl.DateTimeFormat('fr-FR', { dateStyle: 'long', timeStyle: 'short' }).format(new Date(iso));

async function ecranHistorique() {
  const session = etat.session, entete = () => titre('Mon historique');
  remplir('historique', entete(), message('info', 'Lecture de l’historique…'));
  let entrees;
  try { entrees = await api.historique(); } catch (erreur) {
    if (session === etat.session) remplir('historique', entete(), message('erreur', erreur.message), bouton('Réessayer', 'principal', ecranHistorique));
    return;
  }
  if (session !== etat.session) return;
  const indisponible = 'Fichier indisponible ou retiré : la source, la page et l’extrait restent conservés.';
  remplir('historique', entete(), el('p', { classe: 'note' }, 'Les sources sont conservées. Le texte de vos questions et des réponses ne l’est pas.'),
    !entrees.length && message('info', 'Aucune question conservée pour ce compte.'),
    el('ul', { classe: 'liste espacee' }, entrees.map((entree) => el('li', { classe: 'carte' },
      el('h3', {}, dateLisible(entree.created_at)), el('p', {}, entree.question), entree.answer && el('p', { classe: 'note' }, entree.answer),
      entree.citations.length > 0 && el('details', {}, el('summary', {}, pluriel(entree.citations.length, 'source', 'sources')),
        el('ul', { classe: 'liste espacee' }, entree.citations.map((c) => el('li', { classe: 'source-texte' },
          el('p', {}, el('strong', {}, `[${c.rank}] ${c.title || 'Document retiré'}`)), el('p', {}, `${c.source ? `${c.source}, ` : ''}page ${c.page}`),
          el('p', {}, el('span', { classe: 'extrait' }, c.excerpt)),
          el('div', { classe: 'actions' }, boutonPdf(c.document_version_id, c.page, undefined, 'secondaire petit', indisponible))))))))));
  if (etat.ecran === 'historique') $('#volet-historique h2').focus({ preventScroll: true });
}

/* ---------- Administration ---------- */

async function ecranAdministration() {
  if (!estAdmin()) return;
  dessinerAdministration();
  await relireVersions();
}

async function relireVersions() {
  const session = etat.session;
  try { await chargerCatalogue(); } catch (erreur) { if (session === etat.session) etat.administration.avis = ['erreur', erreur.message]; }
  if (session === etat.session && etat.administration.onglet === 'versions') dessinerAdministration();
}

function dessinerAdministration() {
  const a = etat.administration;
  const onglet = (code, nom) => bouton(nom, 'choix', () => { a.onglet = code; a.avis = null; a.confirmation = null; dessinerAdministration(); if (code === 'versions') relireVersions(); }, { 'aria-pressed': String(a.onglet === code) });
  const corps = { depot: vueDepot, versions: vueVersions, index: vueIndex }[a.onglet]();
  remplir('administration', titre('Administration'),
    el('div', { classe: 'pastilles', role: 'group', 'aria-label': 'Partie' }, onglet('depot', 'Déposer'), onglet('versions', 'Versions'), onglet('index', 'Index et modèle')),
    a.avis && avisFixe(...a.avis), corps);
}

/** Le résultat d'une écriture reste visible, même quand la liste des versions est défilée. */
function avisFixe(genre, texte) {
  const avis = message(genre, texte);
  avis.classList.add('fixe');
  return avis;
}

/** Exécute une écriture d'administration ; les boutons de mutation restent désactivés jusqu'à la fin. */
async function muter(texte, appel, inconnu, reussite) {
  const a = etat.administration, session = etat.session;
  if (a.mutation) return false;
  a.mutation = texte; a.avis = ['info', texte]; a.confirmation = null;
  dessinerAdministration();
  let ok = false;
  try { a.avis = reussite(await appel()); ok = true; } catch (erreur) {
    a.avis = erreur.code === 'transport_error' ? ['erreur', inconnu] : ['erreur', erreur.message];
  }
  if (session !== etat.session) return false;
  a.mutation = null;
  try { await chargerCatalogue(); } catch { /* l'avis de l'opération reste affiché */ }
  if (session !== etat.session) return false;
  dessinerAdministration();
  return ok;
}

function vueVersions() {
  const a = etat.administration, ordre = { draft: 0, validated: 1, withdrawn: 2 };
  if (!etat.catalogue.length) return [message('info', 'Aucun document déposé.')];
  const versions = [...etat.catalogue].sort((x, y) => ordre[x.status] - ordre[y.status] || x.title.localeCompare(y.title, 'fr'));
  return [el('ul', { classe: 'liste espacee' }, versions.map((v) => {
    const nom = `« ${v.title} », version ${v.version_number}`;
    return el('li', { classe: 'carte', 'data-version': v.version_id },
      el('span', { classe: `etiquette ${v.status}` }, STATUTS[v.status] || v.status), el('h3', {}, v.title),
      el('p', {}, `Version ${v.version_number}, ${detail(v)}, ${categorie(v.category)}, ${pluriel(v.page_count, 'page', 'pages')}`),
      el('div', { classe: 'actions' },
        boutonPdf(v.version_id, 1, 'Ouvrir le PDF', 'secondaire petit'),
        v.status === 'draft' && bouton('Valider', 'principal petit', () => transition('validate', v), { disabled: Boolean(a.mutation), 'aria-label': `Valider ${nom}` }),
        v.status === 'validated' && bouton('Retirer', 'secondaire petit', () => { a.confirmation = v.version_id; dessinerAdministration(); $('.confirmation .secondaire')?.focus(); }, { disabled: Boolean(a.mutation), 'aria-label': `Retirer ${nom}` })),
      a.confirmation === v.version_id && el('div', { classe: 'confirmation', role: 'alertdialog', 'aria-label': 'Confirmer le retrait' },
        el('p', {}, `Retirer ${nom} ? Le retrait est définitif : les lecteurs ne verront plus ce document.`),
        el('div', { classe: 'actions' }, bouton('Retirer ce document', 'principal petit', () => transition('withdraw', v), { disabled: Boolean(a.mutation) }),
          bouton('Annuler', 'secondaire petit', () => { a.confirmation = null; dessinerAdministration(); $(`[data-version="${CSS.escape(v.version_id)}"] [aria-label^="Retirer"]`)?.focus(); }))));
  }))];
}

function transition(action, version) {
  const validation = action === 'validate';
  return muter(`${validation ? 'Validation' : 'Retrait'} de « ${version.title} » et mise à jour de l'index…`,
    () => (validation ? api.valider : api.retirer)(version.version_id),
    'Résultat inconnu. Consultez le statut de la version avant de réessayer.',
    (r) => (r.sync_status === 'synchronized'
      ? ['succes', `« ${version.title} » : ${(STATUTS[r.status] || r.status).toLowerCase()}. Index synchronisé (${pluriel(r.sync_indexed, 'version indexée', 'versions indexées')}, ${pluriel(r.sync_removed, 'retirée', 'retirées')}).`]
      : ['erreur', `« ${version.title} » : ${(STATUTS[r.status] || r.status).toLowerCase()}. La synchronisation de l'index a échoué : ${r.sync_error || 'erreur inconnue'}. Relancez-la dans « Index et modèle ».`]));
}

function champ(nom, texte, saisie, pleine = false) {
  saisie.id = `depot-${nom}`; saisie.name = nom;
  return el('div', { classe: `champ${pleine ? ' pleine' : ''}` }, el('label', { for: saisie.id }, texte), saisie);
}

function vueDepot() {
  const a = etat.administration, version = a.documentVise !== '';
  const options = (table, vide) => [vide && el('option', { value: '' }, vide), ...Object.entries(table).map(([code, nom]) => el('option', { value: code }, nom))].filter(Boolean);
  const texte = (attributs = {}) => el('input', { type: 'text', ...attributs });
  const documents = new Map();
  for (const d of [...etat.catalogue].sort((x, y) => x.version_number - y.version_number)) documents.set(d.document_id, d.title);
  const premier = documents.keys().next().value || '';
  const cible = el('select', { onchange: () => { a.documentVise = cible.value; } }, [...documents].map(([id, nom]) => el('option', { value: id }, nom)));
  cible.value = a.documentVise;
  const mode = (nouvelle, nom) => bouton(nom, 'choix', () => { a.documentVise = nouvelle ? premier : ''; a.avis = null; dessinerAdministration(); }, { 'aria-pressed': String(version === nouvelle), disabled: nouvelle && !documents.size });
  const etoile = version ? '' : ' *';
  const formulaire = el('form', { classe: 'formulaire', novalidate: true, onsubmit: envoyerDepot },
    version && champ('document_id', 'Document à remplacer', cible, true),
    version && el('p', { classe: 'note champ pleine' }, 'Les champs laissés vides reprennent la version en service. Les corrections restent dans le brouillon jusqu’à sa validation.'),
    champ('title', `Titre${etoile}`, texte(), true), champ('source', `Organisme${etoile}`, texte()),
    champ('category', `Catégorie${etoile}`, el('select', {}, options(CATEGORIES, version && 'Ne pas changer'))),
    champ('language', 'Langue', el('select', {}, options(LANGUES, version && 'Ne pas changer'))),
    champ('publication_date', 'Date de publication (facultatif)', el('input', { type: 'date', min: '1900-01-01' })),
    !version && champ('reference', 'Référence du catalogue (facultatif)', texte()),
    champ('source_url', 'Page web (facultatif)', el('input', { type: 'url' }), version),
    champ('file', 'PDF *', el('input', { type: 'file', accept: 'application/pdf,.pdf' }), true),
    el('div', { classe: 'champ pleine actions' }, el('button', { type: 'submit', classe: 'principal', disabled: Boolean(a.mutation) }, 'Déposer')));
  return [el('div', { classe: 'pastilles', role: 'group', 'aria-label': 'Type de dépôt' }, mode(false, 'Nouveau document'), mode(true, 'Nouvelle version')), formulaire];
}

async function envoyerDepot(evenement) {
  evenement.preventDefault();
  const formulaire = evenement.currentTarget, a = etat.administration, donnees = new FormData();
  const refuser = (texte) => { $('.message.saisie', formulaire)?.remove(); const avis = message('erreur saisie champ pleine', texte); avis.setAttribute('role', 'alert'); formulaire.prepend(avis); };
  for (const [nom, valeur] of new FormData(formulaire)) {
    if (nom === 'file') continue;
    if (valeur.trim()) donnees.append(nom, valeur.trim());
  }
  const fichier = formulaire.elements.file.files[0];
  if (!a.documentVise && !['title', 'source', 'category'].every((nom) => donnees.has(nom))) return refuser('Le titre, l’organisme et la catégorie sont obligatoires.');
  if (!fichier) return refuser('Sélectionnez un PDF.');
  donnees.append('file', fichier, fichier.name);
  const nom = donnees.get('title') || 'Nouvelle version';
  if (a.mutation) return undefined;
  // Le formulaire reste rempli en cas de refus : il est remplacé seulement après un dépôt réussi.
  const session = etat.session, envoi = $('button[type="submit"]', formulaire);
  envoi.disabled = true; a.mutation = 'depot';
  $('.message.saisie', formulaire)?.remove();
  envoi.textContent = 'Dépôt en cours…';
  try {
    const r = await api.deposer(donnees);
    if (session !== etat.session) return undefined;
    a.mutation = null; a.documentVise = ''; a.onglet = 'versions';
    a.avis = r.sync_status === 'failed' ? ['erreur', `« ${nom} » est déposé, mais l'index n'est pas synchronisé : ${r.sync_error || ''}`]
      : ['succes', `« ${nom} » : version ${r.version_number} déposée en brouillon (${pluriel(r.page_count, 'page', 'pages')}).`];
    await relireVersions();
    if (etat.ecran === 'administration') afficher('administration');
  } catch (erreur) {
    if (session !== etat.session) return undefined;
    a.mutation = null; envoi.disabled = false; envoi.textContent = 'Déposer';
    refuser(erreur.code === 'transport_error' ? 'Résultat inconnu. Regardez la liste des versions avant de recommencer.' : erreur.message);
  }
  return undefined;
}

function vueIndex() {
  const a = etat.administration, resultat = el('div', { id: 'resultat-modele' });
  const tester = async () => {
    const session = etat.session;
    const attente = generer('test du modèle', api.testerModele);
    resultat.replaceChildren(message('info', 'Vérification du modèle local…'));
    try {
      const r = await attente;
      if (session === etat.session) resultat.replaceChildren(message('succes', `Le modèle local a répondu. ${r.model} : ${r.reply}`));
    } catch (erreur) { if (session === etat.session) resultat.replaceChildren(message('erreur', `Le test a échoué. ${erreur.message}`)); }
  };
  return [
    el('div', { classe: 'carte' }, el('h3', {}, 'Index de recherche'), el('p', {}, 'Aligne l’index sur les documents validés. À relancer si une synchronisation a échoué ; sans risque de doublon.'),
      el('div', { classe: 'actions' }, bouton('Réconcilier l’index', 'principal', () => muter('Synchronisation de l’index…', api.reconcilier,
        'Résultat inconnu. La réconciliation peut être relancée sans doublon.',
        (r) => (r.status === 'synchronized' ? ['succes', `Index aligné : ${pluriel(r.indexed, 'version indexée', 'versions indexées')}, ${pluriel(r.removed, 'retirée', 'retirées')}.`] : ['erreur', `Échec de synchronisation : ${r.error || 'erreur inconnue'}`])),
      { disabled: Boolean(a.mutation) }))),
    el('div', { classe: 'carte' }, el('h3', {}, 'Modèle local'), el('p', {}, 'Envoie une phrase de test au modèle.'), explication(),
      el('div', { classe: 'actions' }, bouton('Tester le modèle', 'principal', tester, { 'data-generation': true })), resultat),
  ];
}

/* ---------- Démarrage ---------- */

api.quandSessionExpire(() => quitter('Session expirée. Reconnectez-vous.'));
$('#formulaire-connexion').addEventListener('submit', seConnecter);
$('#formulaire-question').addEventListener('submit', (evenement) => { evenement.preventDefault(); demander($('#champ-question').value); });
$('#deconnexion').addEventListener('click', () => quitter());
for (const onglet of $$('.onglet')) onglet.addEventListener('click', () => ouvrirEcran(onglet.dataset.ecran));
$('#idees').append(...IDEES.map(([court, texte]) => bouton(court, 'idee', () => { $('#champ-question').value = texte; demander(texte); }, { 'data-generation': true })));
afficher('connexion');
