# Contrats de démarrage T05

Ce document fixe les échanges déjà exercés par le socle. La convention documentaire est proposée à la revue de T01 à T04 avant l'intégration des lots.

## Interfaces locales

FastAPI sert l'interface web sur `/` et ses fichiers sur `/static`. La page appelle les routes `/api/v1` du même serveur. FastAPI interroge le service IA Python, qui utilise Ollama en HTTP local. Les routes de diagnostic ne requièrent ni corpus, ni PostgreSQL, ni ChromaDB. Le lancement recommandé lie les services à la boucle locale.

| Route FastAPI | Entrée | Sortie |
| --- | --- | --- |
| `GET /api/v1/health` | Aucune | `200`, `{"status":"ok"}`. Vérifie que FastAPI répond. |
| `POST /api/v1/diagnostics/model` | Aucun corps requis. Le serveur envoie une phrase de vérification fixe. | `200`, par exemple `{"model":"qwen2.5:1.5b-instruct","reply":"Bonjour"}`. |

## Authentification T11

| Route FastAPI | Entrée | Sortie |
| --- | --- | --- |
| `POST /api/v1/auth/login` | `{"email","password"}` | `200`, `{"access_token","token_type":"bearer","expires_in","role"}`. |
| `GET /api/v1/auth/me` | En-tête `Authorization: Bearer <jeton>` | `200`, `{"id","email","role"}`. |

Les routes protégées attendent un jeton JWT HS256 signé par `JWT_SECRET`. Le rôle est rechargé en
base à chaque requête : le claim `role` du jeton n'est pas autoritaire. L'email de connexion est
nettoyé et passé en minuscules.

Les comptes sont créés hors ligne par `python -m backend.auth.create_user --email <email>
[--role user|admin]` ; le mot de passe est saisi masqué et stocké uniquement sous forme de hash
Argon2id.

| HTTP | Code | Cas |
| --- | --- | --- |
| 401 | `invalid_credentials` | Email inconnu ou mot de passe faux. |
| 401 | `not_authenticated` | Jeton absent, invalide, expiré ou compte supprimé. |
| 403 | `forbidden` | Rôle insuffisant pour l'action demandée. |
| 503 | `authentication_unavailable` | `JWT_SECRET` absent ou invalide. |

Accès : `/api/v1/health` et `/api/v1/auth/login` sont publics. Toutes les autres routes `/api/v1`
exigent un jeton valide. Le diagnostic du modèle, le dépôt, la validation, le retrait et la
réconciliation exigent le rôle administrateur. Le tableau complet des routes et des erreurs est dans
le [dossier technique](../dossier_technique.md#6-api).

Pour l'historique, le propriétaire est toujours le compte porté par le jeton. Aucune route ne
lit un identifiant utilisateur fourni par le client ; les fonctions de `backend/services/history.py`
prennent le compte authentifié et filtrent par son identifiant.

L'interface web garde le jeton en mémoire seulement et ajoute `Authorization: Bearer <jeton>` aux
appels protégés ; sur `401`, elle efface les données affichées et revient au formulaire de connexion.
Actualiser la page déconnecte. La page porte une `Content-Security-Policy` limitée à `'self'`, plus
`blob:` pour les PDF : ils sont lus avec le jeton, puis ouverts dans un nouvel onglet.

Le service IA appelle `POST /api/generate` avec le modèle configuré et `stream: false`. Un succès nécessite une réponse terminée contenant du texte. La réponse au diagnostic confirme l'exécution d'une génération locale.

Les erreurs de diagnostic renvoient un corps de la forme `{"detail":{"code":"ollama_unavailable","message":"Ollama est indisponible."}}`.

| HTTP | Code | Cas |
| --- | --- | --- |
| 503 | `model_configuration` | URL ou modèle hors configuration prise en charge. |
| 503 | `ollama_unavailable` | Le serveur Ollama ne répond pas à la connexion. |
| 503 | `model_missing` | Le modèle demandé est absent d'Ollama. |
| 504 | `ollama_timeout` | Délai d'attente dépassé. |
| 502 | `ollama_invalid_response` | Échec amont ou réponse inexploitable. |

## Documents, questions et historique T12/T13

Les routes canoniques restent sous `/api/v1`. Les chemins littéraux du cahier des charges
(`/api/documents`, `/api/questions`, `/api/history`, `/api/search`, `/api/summarize`,
`/api/classify`) sont des alias des mêmes handlers,
avec les mêmes dépendances d'authentification et les mêmes DTO ; ils ne sont pas dupliqués
dans le schéma OpenAPI.

| Route | Entrée | Sortie |
| --- | --- | --- |
| `GET /api/v1/documents` | Filtres `category`, `language`, `q`. | `200`, liste de `DocumentDTO`. |
| `POST /api/v1/documents` | Multipart : `file` (PDF), métadonnées et `document_id` facultatif. Sur une nouvelle version, les corrections fournies restent dans le brouillon. | `201`, `MutationDTO` en brouillon. |
| `POST /api/v1/documents/versions/{id}/validate` | Aucune. | `200`, `MutationDTO`. |
| `POST /api/v1/documents/versions/{id}/withdraw` | Aucune. | `200`, `MutationDTO`. |
| `POST /api/v1/documents/index/reconcile` | Aucune. Rôle `admin`. | `200`, `{"status","indexed","removed","error"}`. `status` vaut `synchronized` ou `failed`. Peut être relancée sans doublon. |
| `GET /api/v1/documents/versions/{id}/pdf` | Jeton Bearer. | `200`, PDF binaire. |
| `POST /api/v1/questions` | `{"question": "..."}`. | `200`, `QuestionDTO` avec citations et `interaction_id` si une trace est enregistrée. |
| `GET /api/v1/history` | Jeton Bearer. | `200`, traces du propriétaire avec citations. Les nouvelles traces excluent les textes libres de la question et du modèle. |

Une validation ou un retrait réussi dont l'indexation échoue renvoie `200` avec `sync_status` à
`failed` : relancer alors la réconciliation.

Les questions refusées par les garde-fous reçoivent `422` avec `urgent_orientation`,
`unsafe_instruction`, `personal_data` ou `personal_medical_request`, avant toute recherche.

| HTTP | Code | Cas |
| --- | --- | --- |
| 404 | `document_not_found`, `version_not_found`, `file_unavailable` | Document, version ou fichier introuvable. |
| 409 | `duplicate_document`, `invalid_transition` | Dépôt en double ou transition interdite. |
| 422 | `invalid_request` | Champ absent ou hors limites. |
| 422 | `invalid_pdf`, `invalid_metadata`, `invalid_deposit` | Fichier ou métadonnées refusés. |
| 503 | `history_unavailable` | Trace non enregistrée. |
| 500 | `internal_error` | Erreur non prévue, base arrêtée comprise. |

Les lecteurs ne voient que les versions `validated` ; les mutations exigent le rôle `admin`.
Les réponses de `/answer` et `/questions` recoupent les passages ChromaDB avec l'état
PostgreSQL `validated` avant toute génération. Une citation référence `version_id`,
`passage_id`, les pages et l'extrait.

Depuis A3, une question trop vague (`clarification_required`) ou trop éloignée des passages
(`insufficient_evidence`) reçoit une réponse `200` sans appel au modèle ([T08](../t08.md#avant-lappel-au-modèle)).
Aucun champ ni code d'erreur n'est ajouté. Depuis [T21](../t21.md), `insufficient_evidence` peut porter des `citations` : les passages les plus proches, pour une question du domaine. Le champ `message` peut maintenant accompagner une réponse
`answered` : il indique le nombre de phrases non vérifiables retirées ([T08](../t08.md#phrases-retirées)).
Pour un résumé, cette information va dans `limits`. La raison d'un refus ou d'un retrait va dans le
journal, jamais dans la réponse.

## Recherche, résumé et classification T14

Voir [le contrat détaillé des parcours T14](../t14.md), avec les corps JSON, les résultats,
les alias littéraux, les droits, les états et les erreurs.

## Proposition de convention documentaire

- Chaque document du catalogue porte une référence source stable, un titre, un organisme source, une URL si disponible, une date de publication au format ISO `YYYY-MM-DD` si connue, une langue et une catégorie. Une réédition garde la référence source du document et produit une nouvelle version.
- Codes de catégorie repris du schéma T04 : `definition_mesure`, `facteurs_risque`, `hygiene_vie`, `traitements`, `complications`, `suivi`.
- Conserver l'original local et le texte UTF-8. Pour le transfert du texte paginé, proposer le séparateur de saut de page Unicode U+000C entre les pages du PDF. Conserver la place des pages vides. Les numéros de page commencent à 1 dans l'ordre physique du PDF.
- T04 attribue les UUID du document et de chaque version. Le lot conserve le lien de sa référence source vers ces identifiants après dépôt. Seules les versions `validated` alimentent l'index. Une citation référence l'UUID de version et la page.
- Conserver les PDF et textes locaux hors Git. Utiliser des fixtures fictives pour les essais du socle.

### Compatibilité avec le lot T02

Le [lot T02 proposé](https://github.com/pfa-customer-intelligence/health-assistant-rag/pull/26) utilise `id_document` comme référence source (`documents.reference`), `organisme` comme source et la colonne `categorie` pour le code T04 (`DOC_T02_01` : `facteurs_risque`, les autres : `hygiene_vie`). La colonne `theme` reste descriptive. Conserver `annee` dans le catalogue et laisser la date complète absente lorsqu’elle est inconnue.

L’extraction T02 balise les pages par `========== PAGE n ==========`. Lors de l’intégration, utiliser ces repères pour produire le texte paginé d’échange en conservant le numéro de page et la place des pages vides. Les lignes de signalement d’extraction restent des notes de qualité.
