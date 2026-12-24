// Appels à l'API FastAPI. Le jeton reste en mémoire : actualiser la page déconnecte.

let jeton = null;
let coupure = new AbortController();
let surExpiration = () => {};

export class ErreurApi extends Error {
  constructor(message, statut = 0, code = '') { super(message); this.statut = statut; this.code = code; }
}

export function quandSessionExpire(fonction) { surExpiration = fonction; }

export function fermerSession() {
  jeton = null;
  coupure.abort();
  coupure = new AbortController();
}

function messageParDefaut(statut) {
  if (statut === 403) return 'Cette action est réservée au rôle administrateur.';
  if (statut === 409) return "Conflit : l'opération n'est pas compatible avec l'état actuel.";
  if (statut === 422) return 'Les données envoyées sont invalides.';
  if (statut >= 500) return 'Le service est indisponible pour le moment.';
  return 'La requête a échoué.';
}

async function appeler(methode, chemin, { json, formulaire, binaire = false } = {}) {
  const entetes = {};
  if (jeton) entetes.Authorization = `Bearer ${jeton}`;
  if (json !== undefined) entetes['Content-Type'] = 'application/json';
  let reponse, corps;
  try {
    reponse = await fetch(chemin, {
      method: methode, headers: entetes, signal: coupure.signal, cache: 'no-store',
      body: json !== undefined ? JSON.stringify(json) : formulaire,
    });
    corps = binaire && reponse.ok ? await reponse.blob() : await reponse.text();
  } catch {
    throw new ErreurApi('La réponse de l’API n’a pas été reçue.', 0, 'transport_error');
  }
  if (reponse.ok && binaire) return corps;
  let donnees = null;
  try { donnees = corps ? JSON.parse(corps) : {}; } catch { /* traité juste après */ }
  if (reponse.status === 401 && jeton) {
    fermerSession();
    surExpiration();
    throw new ErreurApi('Session expirée. Reconnectez-vous.', 401, 'not_authenticated');
  }
  if (!reponse.ok) {
    const detail = donnees?.detail;
    throw new ErreurApi(detail?.message || messageParDefaut(reponse.status), reponse.status, detail?.code || '');
  }
  if (donnees === null) throw new ErreurApi('Réponse invalide du serveur.', reponse.status);
  return donnees;
}

const lire = (chemin) => appeler('GET', chemin);
const envoyer = (chemin, json) => appeler('POST', chemin, { json });

export async function connexion(email, password) {
  const { access_token: recu } = await envoyer('/api/v1/auth/login', { email, password });
  if (!recu) throw new ErreurApi('La connexion a échoué.');
  jeton = recu;
  try { return await lire('/api/v1/auth/me'); } catch (erreur) { jeton = null; throw erreur; }
}

export const documents = () => lire('/api/v1/documents');
export const historique = () => lire('/api/v1/history');
export const question = (texte) => envoyer('/api/v1/questions', { question: texte });
export const recherche = (texte, limit) => envoyer('/api/v1/search', { question: texte, limit });
export const resume = (version_id, pages) => envoyer('/api/v1/summarize', { version_id, ...pages });
export const classement = (version_id) => envoyer('/api/v1/classify', { version_id });
export const deposer = (formulaire) => appeler('POST', '/api/v1/documents', { formulaire });
export const valider = (id) => appeler('POST', `/api/v1/documents/versions/${encodeURIComponent(id)}/validate`);
export const retirer = (id) => appeler('POST', `/api/v1/documents/versions/${encodeURIComponent(id)}/withdraw`);
export const reconcilier = () => appeler('POST', '/api/v1/documents/index/reconcile');
export const testerModele = () => appeler('POST', '/api/v1/diagnostics/model');
export const pdf = (id) => appeler('GET', `/api/v1/documents/versions/${encodeURIComponent(id)}/pdf`, { binaire: true });
