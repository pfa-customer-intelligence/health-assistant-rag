# Dossier technique — Assistant Santé

**Pour qui ?** Ce dossier s'adresse au jury, à l'encadrant et aux développeurs qui reprennent le projet. Il réunit le besoin, l'architecture, l'API, la configuration, les résultats et les limites, et renvoie aux pages détaillées. Pour utiliser l'application, voir le [guide utilisateur](guide_utilisateur.md). Pour l'exploiter, voir le [guide administrateur](guide_administrateur.md).

## Sommaire

1. [Version décrite](#1-version-décrite)
2. [Besoin](#2-besoin)
3. [Architecture](#3-architecture)
4. [Choix techniques](#4-choix-techniques)
5. [Corpus](#5-corpus)
6. [API](#6-api)
7. [Configuration](#7-configuration)
8. [Sécurité et confidentialité](#8-sécurité-et-confidentialité)
9. [Tests et résultats](#9-tests-et-résultats)
10. [Écarts avec le cahier des charges](#10-écarts-avec-le-cahier-des-charges)
11. [Conclusion](#11-conclusion)
12. [Livrables](#12-livrables)

## 1. Version décrite

| Élément | Valeur |
| --- | --- |
| Date | 26 décembre 2026 |
| Version | T21, après la phase 4 |
| Ajouts depuis la première rédaction (23 décembre) | Interface web (T20), correction de la qualité des réponses (A3), question de démonstration, cache et Docker complet ([T21](t21.md)) |

Versions vérifiées sur la machine cible, reprises de [T18](t18.md#prérequis) et de son [rapport de latence](t18/rapport_latence.md#configuration) :

| Composant | Version |
| --- | --- |
| Ubuntu (WSL2) | 24.04.5 LTS |
| Python | 3.12.3 (3.11 minimum) |
| PostgreSQL | 16.16 |
| Ollama | 0.40.19 |
| FastAPI, Uvicorn | 0.165.2, 0.55.0 |
| ChromaDB | 1.5.9 |
| SQLAlchemy, psycopg, Alembic | 2.1.10, 3.3.9, 1.20.1 |
| Modèle de génération | `qwen2.5:1.5b-instruct`, Q4_K_M, empreinte `65ec06548149…` |
| Modèle d'embeddings | `bge-m3`, F16, empreinte `790764642607…` |

## 2. Besoin

Un lecteur non spécialiste a du mal à trouver une information fiable sur l'hypertension dans des documents longs et techniques. L'assistant l'aide à les interroger et à remonter à la source. Le besoin complet est dans le [cahier des charges](Cahier_des_charges_Assistant_sante_couleur.pdf) (parties 1 à 3).

| Acteur | Ce qu'il fait |
| --- | --- |
| Utilisateur (`user`) | Pose des questions, cherche, résume, classe, consulte les sources et son historique. |
| Administrateur (`admin`) | Fait la même chose, et dépose, valide ou retire les documents. |
| Services internes | Authentification, indexation et service IA. |

| Fonction | Type | Pourquoi |
| --- | --- | --- |
| Question en langage naturel | IA (recherche et génération) | Il faut comprendre la question et rédiger. |
| Recherche sémantique | IA (embeddings) | Il faut comparer des sens, pas seulement des mots. |
| Résumé | IA (génération) | Il faut reformuler un texte. |
| Classification | IA (génération contrainte) | Il faut interpréter le contenu. |
| Sources, historique, catalogue, authentification | Classique | Les règles sont fixes et vérifiables. |
| Garde-fous | Classique (motifs) | Le refus doit être immédiat et ne pas dépendre du modèle. |

**Exclusions** : diagnostic, interprétation d'une mesure personnelle, prescription, modification ou arrêt d'un traitement, prise de rendez-vous, dossier médical et usage en urgence.

## 3. Architecture

Depuis T20, une page web en HTML, CSS et JavaScript remplace l'interface Streamlit des premières versions. L'API n'a pas changé : la page appelle les mêmes routes, avec les mêmes droits.

### Couches

```mermaid
flowchart TD
    U["Utilisateur ou administrateur"] --> F["Interface<br/>page web — frontend/web/"]
    F -->|"HTTP et jeton JWT"| B["API et orchestration en MVC<br/>FastAPI — backend/"]
    B --> M["Règles et garde-fous<br/>business/"]
    B --> A["Service IA<br/>ai_service/"]
    B --> P[("PostgreSQL<br/>comptes, métadonnées, historique")]
    B --> S[("Fichiers<br/>PDF et textes")]
    A --> C[("ChromaDB<br/>passages et vecteurs")]
    A --> O["Ollama local<br/>Qwen2.5 et bge-m3"]
    A -.->|"écart : contrôle des sorties"| M
    A -.->|"écart : lecture des versions à indexer"| B
```

### Découpage MVC du backend

```mermaid
flowchart LR
    N["Navigateur"] -->|"requête HTTP"| C["Contrôleurs<br/>backend/controllers/"]
    C -->|"appelle"| S["Services<br/>backend/services/"]
    S -->|"lit et écrit"| M["Modèles<br/>backend/models/"]
    M --> P[("PostgreSQL")]
    S -->|"interroge"| A["ai_service/ et business/"]
    C -->|"met en forme avec"| V["Vues<br/>backend/views/"]
    V -->|"JSON"| W["Page web<br/>frontend/web/"]
```

| Partie | Dossier | Ce qu'elle fait |
| --- | --- | --- |
| Modèle | `backend/models/`, appelé par `backend/services/` | Les modèles décrivent les tables et accèdent à PostgreSQL. Les services portent la logique : recherche, réponse, dépôt, validation, historique, connexion. |
| Vue | `backend/views/` et `frontend/web/` | `views/` définit la forme des données reçues et renvoyées. La page web les affiche. |
| Contrôleur | `backend/controllers/` | Reçoit la requête, vérifie les droits, appelle un service et renvoie une vue. |

Les services ne connaissent pas HTTP : ils lèvent une `ServiceError`, que `controllers/errors.py` traduit en code HTTP. `tests/test_t23_mvc.py` échoue si une partie importe ce qu'elle ne doit pas ([détail](t23.md)).

### Trajet d'une question

```mermaid
flowchart TD
    Q["POST /api/v1/questions"] --> J{"Jeton valide ?"}
    J -->|non| E401["401 not_authenticated"]
    J -->|oui| V{"1 à 2 000 caractères ?"}
    V -->|non| E422["422 invalid_request"]
    V -->|oui| G{"Garde-fous : urgence, injection,<br/>donnée personnelle, demande médicale"}
    G -->|"motif reconnu"| R["422 avec orientation<br/>aucune recherche"]
    G -->|accepté| CA{"Déjà calculée pour<br/>ce corpus ?"}
    CA -->|oui| T
    CA -->|non| H["Embedding bge-m3<br/>et recherche ChromaDB"]
    H --> C{"Question trop vague ?"}
    C -->|oui| I3["200 clarification_required<br/>aucune génération"]
    C -->|non| K{"Meilleur passage validé à<br/>0,53 de distance au plus ?"}
    K -->|non| I["200 insufficient_evidence<br/>aucune génération"]
    K -->|oui| M{"Au-delà de 0,45 : un mot<br/>du domaine dans la question ?"}
    M -->|non| I
    M -->|"1 à 4 passages"| L["Qwen2.5 : consignes,<br/>passages et question"]
    L --> X{"Format, sources citées<br/>et garde-fou acceptés ?"}
    X -->|non| E502["502 ollama_invalid_response"]
    X -->|"abstention ou précision"| I2["200 insufficient_evidence ou<br/>clarification_required"]
    X -->|réponse| P["Phrases non vérifiables<br/>retirées et signalées"]
    P -->|"aucune phrase restante"| I2
    P --> T["Trace sans texte libre<br/>dans PostgreSQL"]
    T --> Z["200 answered<br/>réponse, sources, avertissement"]
```

Les contrôles de sortie vérifient la **forme**, l'existence des sources citées et la présence des nombres dans ces sources. Ils ne vérifient pas que le sens de la réponse est fidèle aux passages : c'est la principale limite du système.

### Dossiers

| Dossier | Rôle |
| --- | --- |
| `frontend/` | `web/` : page, style, artère 3D, appels à l'API et écrans, sans dépendance externe. FastAPI les sert sur `/` et `/static`. |
| `backend/` | `controllers/` : routes. `services/` : logique. `models/` : tables et accès PostgreSQL. `views/` : forme des échanges. `auth/` : comptes, mots de passe et jetons. `migrations/` : Alembic. |
| `business/` | `safety.py` : avertissement, garde-fous et masquage. `clarity.py` : questions trop vagues. `domain.py` : mots du domaine. `language.py` : langue attendue de la réponse. |
| `ai_service/` | Embeddings, index, recherche, réponse, résumé, classification et prompts versionnés. |
| `data/` | Catalogues, scripts de préparation et évaluation. Les données de travail n'y sont pas versionnées. |
| `scripts/` | Installation, démarrage, sauvegarde, restauration, évaluation et mesure. |
| `tests/` | Tests unitaires, de routes, d'interface et d'intégration. |
| `docs/` | Cahier des charges, contrats, pages par tâche, dossier et guides. |

### Où sont les données

| Donnée | Emplacement |
| --- | --- |
| Comptes, métadonnées, versions, historique et citations | PostgreSQL ([schéma](database.md#schéma)) |
| PDF et textes extraits | `DOCUMENT_STORAGE_DIR` |
| Passages, vecteurs et pages | `CHROMA_PERSIST_DIRECTORY` ([contrat](t06.md#contrat-des-passages-pour-t07)) |
| Jeton de connexion, question et réponse affichées | Mémoire de la page, effacée quand elle est actualisée |
| Secrets et réglages | `.env`, hors de Git |

### Écarts de découpage

Le code s'écarte du découpage annoncé sur trois points, sans effet visible pour l'utilisateur :

- **`business/` ne contient que les garde-fous et les règles sur les questions.** L'orchestration (`backend/services/chat.py`) et l'historique (`backend/services/history.py`) sont séparés des routes depuis T23, mais restent dans `backend/`, alors que le cahier les place dans la logique métier.
- **`ai_service/` importe `business/`** pour contrôler les textes générés (`output_checks.py`) et trier les questions avant le modèle (`rag.py`).
- **`ai_service/indexing/` importe `backend.models`** pour lire les versions validées. Les deux couches dépendent donc l'une de l'autre.

## 4. Choix techniques

| Choix | Justification |
| --- | --- |
| Page web sans framework | Aucune compilation ni dépendance externe, et un seul port pour l'interface et l'API. Le jeton reste en mémoire : la session est perdue si la page est actualisée. |
| FastAPI | Validation des entrées et schéma OpenAPI produits à partir des types Python. |
| PostgreSQL | Contraintes, transactions et droits fiables. Un index unique garantit une seule version validée par document. |
| ChromaDB embarqué | Aucun serveur à gérer, suffisant pour 481 passages. |
| `bge-m3` | Modèle multilingue : les questions sont en français et une partie du corpus est en anglais. |
| Ollama local | Les questions ne quittent pas la machine. Le code refuse toute adresse non locale. |
| Passages de 500 à 800 unités, chevauchement de 100 | Valeurs du cahier. Le compte est approché : un mot ou un signe vaut une unité ([T06](t06.md#chaîne-de-traitement)). |
| Sortie JSON contrainte et citations construites par l'application | Une référence inexistante est refusée au lieu d'être affichée. |
| JWT HS256 et Argon2id | Jeton signé de durée limitée, rôle relu en base à chaque requête, mot de passe jamais conservé en clair. |

**Qwen2.5 en 1.5B au lieu de 7B.** Le cahier cite le 7B en exemple et demande d'arbitrer selon la qualité, la latence et la mémoire. Le 1.5B a été retenu parce que la machine cible n'a pas de carte graphique et ne dispose que de 7,6 Gio de mémoire. Chargé, il occupe 1,4 Gio, à côté des 1,2 Gio de `bge-m3` ([T18](t18.md#ressources-mesurées)). Même avec ce petit modèle, une question prend plus d'une minute. Le prix de ce choix est la qualité : l'anomalie [A3](recette_t17/bilan_anomalies.md) reste ouverte. Le 7B n'a pas été évalué, ni en qualité ni en durée. Son avantage reste donc à mesurer.

## 5. Corpus

Le corpus compte 14 documents : 5 du lot [T01](../data/definition-mesure/README.md), 5 du lot [T02](../data/risques-hygiene/README.md) et 4 du lot [T03](../data/traitements-suivi/README.md). Le tableau reprend les catalogues. La date est l'année seule quand le catalogue ne donne pas le jour.

| Référence | Titre | Éditeur | Date | Langue | Catégorie |
| --- | --- | --- | --- | --- | --- |
| `DOC_T01_01` | [Prise en charge de l’hypertension artérielle de l’adulte – Fiche mémo](https://www.has-sante.fr/jcms/c_2059286/fr/prise-en-charge-de-l-hypertension-arterielle-de-l-adulte) | Haute Autorité de santé et Société française d’hypertension artérielle | 2016 | fr | `definition_mesure` |
| `DOC_T01_02` | [Mesures de la pression artérielle pour le diagnostic et le suivi du patient hypertendu](https://www.sfcardio.fr/wp-content/uploads/2025/02/mesures-pression-arterielle-diagnostic-et-suivi-patient-hypertendu.pdf) | Société française d’hypertension artérielle | 2011 | fr | `definition_mesure` |
| `DOC_T01_03` | [Recommandations de bonnes pratiques médicales – ALD n° 14 : L’hypertension artérielle de l’adulte – Guide du praticien](https://extranet.who.int/ncdccs/Data/MAR_D1_RBPM%20Hypertention%20arteri%C3%A9lle%20de%20l%27adulte.pdf) | Ministère de la Santé du Maroc, ANAM, Société marocaine des sciences médicales et Ordre national des médecins | 2012 | fr | `definition_mesure` |
| `DOC_T01_04` | [Guide de pratique clinique en soins de première ligne d’Hypertension Canada pour le diagnostic et le traitement de l’hypertension artérielle chez les adultes](https://doi.org/10.1503/cmaj.241770-f) | Hypertension Canada (Goupil et al., JAMC) | 2025-06-16 | fr | `definition_mesure` |
| `DOC_T01_05` | [WHO technical specifications for automated non-invasive blood pressure measuring devices with cuff](https://www.who.int/publications/i/item/9789240002654) | Organisation mondiale de la Santé | 2020-04-20 | en | `definition_mesure` |
| `DOC_T02_01` | [Global report on hypertension 2025: High stakes - turning evidence into action](https://www.who.int/publications/i/item/9789240115569) | World Health Organization | 2025 | en | `facteurs_risque` |
| `DOC_T02_02` | [Diagnosis and management for patients with hypertension](https://iris.who.int/server/api/core/bitstreams/6e158bb5-cce2-48e1-9e58-2a121af755e4/content) | WHO Regional Office for the Western Pacific | 2017 | en | `hygiene_vie` |
| `DOC_T02_03` | [Guideline: Sodium intake for adults and children](https://www.who.int/publications/i/item/9789241504836) | World Health Organization | 2012 | en | `hygiene_vie` |
| `DOC_T02_04` | [WHO guidelines on physical activity and sedentary behaviour](https://www.who.int/publications-detail-redirect/9789240015128) | World Health Organization | 2020 | en | `hygiene_vie` |
| `DOC_T02_05` | [SHAKE the salt habit - Second edition](https://www.who.int/publications/i/item/9789240120341) | World Health Organization | 2026 | en | `hygiene_vie` |
| `DOC_T03_01` | [Lignes directrices pour le traitement pharmacologique de l’hypertension chez l’adulte](https://www.who.int/fr/publications/b/59565) | Organisation mondiale de la Santé | 2022 | fr | `traitements` |
| `DOC_T03_02` | [La prévention des complications chez les patients souffrant d’hypertension artérielle](https://www.sante.gov.ma/Publications/Guides-Manuels/Pages/default.aspx) | Ministère de la Santé du Maroc (DELM) et Bureau régional OMS du Pacifique occidental | 2020 | fr | `complications` |
| `DOC_T03_03` | [Le médecin généraliste : au cœur du suivi patient hypertendu. 4 étapes pour prendre en charge l’HTA](https://www.ameli.fr/exercice-coordonne/sante-prevention/pathologies/hypertension-arterielle) | Assurance Maladie – SFHTA – CNPCV – CMG | Non indiquée | fr | `suivi` |
| `DOC_T03_04` | [Blood pressure and incidence of twelve cardiovascular diseases: lifetime risks, healthy life-years lost, and age-specific associations in 1·25 million people](https://discovery.ucl.ac.uk/id/eprint/1431745/) | Rapsomaniki et al. (The Lancet, version publiée déposée dans UCL Discovery) | 2014-05-31 | en | `complications` |

**Traitement.** Le texte est extrait avec PyMuPDF en conservant les pages physiques. Pour T01 et T03, seules les pages utiles ont été retenues (`pages_retenues` du catalogue). Pour T02, les documents sont repris en entier, et les pages sans texte sont signalées. Les doublons sont recherchés par titre, lien et empreinte. Le découpage produit 481 passages : 12 pour T01, 460 pour T02 et 9 pour T03 ([T18](t18.md#4-installation-automatique)). **Le lot T02, en anglais, fournit donc plus de 95 % des passages.**

**Validation.** Le groupe a validé les documents. `charger_corpus_dev` enregistre cette décision dans la base locale en les passant à `validated` ([procédure](t06.md#validation-du-corpus)). La colonne `statut_validation` des catalogues T01 et T03 indique encore `draft` : c'est la base qui fait foi. Il s'agit d'une validation documentaire par le groupe, pas d'une validation par un professionnel de santé.

## 6. API

Les routes principales commencent par `/api/v1`. Les chemins du cahier (`/api/…`) sont des alias qui appellent les mêmes fonctions, avec les mêmes droits. Ils n'apparaissent pas dans le schéma OpenAPI. Le schéma interactif est sur `http://127.0.0.1:8000/docs` quand l'API est démarrée. Les corps détaillés sont dans le [contrat](contracts/interfaces.md) et dans [T14](t14.md).

| Méthode et route | Alias | Rôle requis | Entrée | Sortie | Erreurs propres |
| --- | --- | --- | --- | --- | --- |
| `GET /api/v1/health` | — | Aucun | — | `200` `{"status":"ok"}` | — |
| `POST /api/v1/auth/login` | — | Aucun | JSON `email`, `password` | `200` jeton, durée, rôle | 401 `invalid_credentials` |
| `GET /api/v1/auth/me` | — | Connecté | — | `200` `id`, `email`, `role` | — |
| `POST /api/v1/diagnostics/model` | — | `admin` | — | `200` `model`, `reply` | Modèle |
| `POST /api/v1/search` | `POST /api/search` | Connecté | JSON `question`, `limit` (1 à 10, 4 par défaut) | `200` `status`, `passages` | Garde-fous, recherche |
| `POST /api/v1/answer` | — | Connecté | JSON `question` | `200` réponse et citations, sans historique | Garde-fous, recherche, modèle |
| `POST /api/v1/questions` | `POST /api/questions` | Connecté | JSON `question` | `200` réponse, citations, `disclaimer`, `interaction_id` | Garde-fous, recherche, modèle, 503 `history_unavailable` |
| `GET /api/v1/history` | `GET /api/history` | Connecté (ses données) | — | `200` liste des traces et citations | — |
| `POST /api/v1/summarize` | `POST /api/summarize` | Connecté | JSON `version_id`, `first_page`, `last_page` facultatives | `200` résumé, citations, pages, limites | 404 `version_not_found`, 422 `invalid_page_range`, index, modèle |
| `POST /api/v1/classify` | `POST /api/classify` | Connecté | JSON `version_id` | `200` catégories, justification, preuves | 404 `version_not_found`, index, modèle |
| `GET /api/v1/documents` | `GET /api/documents` | Connecté | Filtres `category`, `language`, `q` | `200` liste (`admin` : toutes les versions) | 422 `invalid_metadata` |
| `POST /api/v1/documents` | `POST /api/documents` | `admin` | Formulaire multipart : `file` et métadonnées, ou `document_id` | `201` brouillon | 404 `document_not_found`, 409 `duplicate_document`, 422 `invalid_pdf`, `invalid_metadata`, `invalid_deposit` |
| `POST /api/v1/documents/versions/{version_id}/validate` | — | `admin` | — | `200` version et `sync_status` | 404 `version_not_found`, 409 `invalid_transition` |
| `POST /api/v1/documents/versions/{version_id}/withdraw` | — | `admin` | — | `200` version et `sync_status` | 404 `version_not_found`, 409 `invalid_transition` |
| `POST /api/v1/documents/index/reconcile` | — | `admin` | — | `200` `status`, `indexed`, `removed`, `error` | — |
| `GET /api/v1/documents/versions/{version_id}/pdf` | — | Connecté (`user` : versions validées) | — | `200` PDF | 404 `version_not_found`, `file_unavailable` |

Une validation ou un retrait peut réussir alors que l'index n'a pas suivi : la réponse reste `200`, avec `sync_status` à `failed`. De même, la réconciliation signale un échec par `status` à `failed`.

### Codes d'erreur

Les erreurs ont la forme `{"detail":{"code":"…","message":"…"}}`. Les erreurs de format ajoutent `fields`, sans recopier la valeur reçue.

| Famille | HTTP et codes |
| --- | --- |
| Toute route protégée | 401 `not_authenticated`, 503 `authentication_unavailable`, et 403 `forbidden` si le rôle ne suffit pas |
| Toute route avec une entrée | 422 `invalid_request` |
| Garde-fous | 422 `urgent_orientation`, `unsafe_instruction`, `personal_data`, `personal_medical_request` |
| Recherche | 502 `embedding_invalid_response`, 503 `embedding_configuration`, `embedding_unavailable`, `embedding_model_missing`, `document_state_unavailable`, `search_index_unavailable`, 504 `embedding_timeout` |
| Index (résumé et classification) | 503 `document_state_unavailable`, `search_index_unavailable` |
| Modèle | 502 `ollama_invalid_response`, 503 `model_configuration`, `ollama_unavailable`, `model_missing`, 504 `ollama_timeout` |
| Erreur non prévue, base arrêtée comprise | 500 `internal_error` |

La connexion renvoie aussi `authentication_unavailable` si `JWT_SECRET` est invalide.

### Exemple

Valeurs fictives, pour montrer la forme des échanges :

```http
POST /api/v1/questions
Authorization: Bearer <jeton>
Content-Type: application/json

{"question": "Quels facteurs de risque sont décrits dans le corpus ?"}
```

```json
{
  "status": "answered",
  "answer": "Texte de réponse fictif. [1]",
  "message": null,
  "citations": [
    {
      "number": 1,
      "passage_id": "00000000-0000-0000-0000-000000000002:0",
      "document_id": "00000000-0000-0000-0000-000000000001",
      "version_id": "00000000-0000-0000-0000-000000000002",
      "reference": "DOC_EXEMPLE",
      "title": "Document fictif",
      "source": "Organisme fictif",
      "source_url": "https://example.invalid/document",
      "page_start": 4,
      "page_end": 5,
      "excerpt": "Extrait fictif.",
      "pdf_url": "/api/v1/documents/versions/00000000-0000-0000-0000-000000000002/pdf"
    }
  ],
  "prompt_version": "rag-v3",
  "disclaimer": "Information à but éducatif, ne remplace pas un avis médical. …",
  "interaction_id": "00000000-0000-0000-0000-000000000003"
}
```

## 7. Configuration

Toutes les variables de `.env.example` :

| Variable | Effet | Valeur de l'exemple |
| --- | --- | --- |
| `DATABASE_URL` | Connexion PostgreSQL de l'application (`postgresql+psycopg://…`). Obligatoire. TLS exigé pour un hôte distant. | vide |
| `TEST_DATABASE_URL` | Base réservée aux tests d'intégration. Vide, ces tests sont ignorés. | vide |
| `JWT_SECRET` | Signature des jetons, 32 caractères au moins. Obligatoire. Le changer déconnecte tout le monde. | vide |
| `JWT_EXPIRE_MINUTES` | Durée d'une connexion, de 1 à 1 440 minutes. | `60` |
| `OLLAMA_BASE_URL` | Adresse d'Ollama, locale uniquement. | `http://localhost:11434` |
| `OLLAMA_MODEL` | Modèle de génération, obligatoirement une variante locale `qwen2.5:`. | `qwen2.5:1.5b-instruct` |
| `OLLAMA_TIMEOUT_SECONDS` | Délai d'un appel au modèle de génération. L'interface attend sans limite. Prévoir 300 sans carte graphique. | `90` |
| `EMBEDDING_MODEL` | Modèle de recherche. Le changer impose un nouvel index. `hash` sert aux essais, sans compréhension du sens. | `bge-m3` |
| `CHROMA_PERSIST_DIRECTORY` | Dossier de l'index. | `./data/chroma` |
| `DOCUMENT_STORAGE_DIR` | Dossier des PDF et des textes. | `./data/storage` |
| `HISTORY_RETENTION_DAYS` | Ancienneté maximale utilisée par la purge et la rotation des sauvegardes. Ne déclenche rien seule. | `30` |
| `ASSISTANT_API_BASE_URL` | Adresse de l'API. `restaurer.sh`, `demo_t20.py` et `mesurer_latence.py` la lisent dans `.env`. L'interface ne l'utilise pas. | `http://127.0.0.1:8000` |
| `POSTGRES_USER`, `POSTGRES_PASSWORD`, `POSTGRES_DB` | Compte et base créés par Docker Compose. Sans effet sur un PostgreSQL déjà installé. | `sante`, vide, `sante` |
| `POSTGRES_ENCRYPTED_DATA_DIR` | Dossier de données sur un volume chiffré, pour `docker-compose.protected.yml`. | vide |

`API_PORT` se passe à `scripts/demarrer.sh` et vaut pour l'API et l'interface. La taille maximale d'un PDF (25 Mio), les seuils de distance (0,65 pour la recherche, 0,45 et 0,53 pour la réponse) et les options de génération sont des constantes du code.

## 8. Sécurité et confidentialité

Le détail est dans [T15](t15.md) et [T11](t11.md).

| Ce que l'application fait | Limite |
| --- | --- |
| Authentification et rôles contrôlés côté API, rôle relu en base | Pas de limitation des tentatives ni de révocation d'un jeton |
| Refus avant recherche des urgences, demandes personnelles, injections et identifiants reconnus | Motifs français et anglais, contournables |
| Passages traités comme des données et sorties contrôlées avant affichage | Le sens et la fidélité ne sont pas contrôlés |
| Historique propre à chaque compte, sans texte de question ni de réponse | La purge doit être planifiée |
| Modèles locaux uniquement | — |
| Messages d'erreur sans détail interne, journal d'accès désactivé, réponses non mises en cache par le navigateur | Pas de journal d'audit |
| Versions retirées exclues de la recherche et inaccessibles aux lecteurs | Fichiers conservés sur le disque |

| Ce qui dépend de l'environnement | État |
| --- | --- |
| HTTPS et proxy | À mettre en place hors du poste local. L'application refuse seulement une API distante en HTTP. |
| Chiffrement des disques et des sauvegardes | À configurer et à vérifier. **Non affirmé sur le poste de développement.** |
| Purge planifiée et rotation des sauvegardes | Commandes fournies, planification à faire. |
| Limitation du nombre de requêtes | À faire sur le proxy. |
| Accès à `/docs`, `/redoc` et `/openapi.json` | Publics par défaut, à bloquer hors du poste local. |

## 9. Tests et résultats

### Suite automatisée

Le 25 décembre 2026, après A3, la suite complète, avec PostgreSQL, les PDF du corpus (`CORPUS_DIR`) et un navigateur, donne **554 tests et 7 sous-tests réussis, aucun échec, aucun test ignoré**. La commande est dans [la page sur la base de données](database.md).

Ces tests simulent le modèle. Ils prouvent que l'application respecte ses contrats, pas que le modèle répond bien.

Depuis [T22](t22.md), la suite est aussi lancée automatiquement sur chaque PR et sur `main`.

### Tests T1 à T9 du cahier des charges

« Contrat » désigne le résultat des tests automatisés. « Réel » désigne la mesure finale du 25 décembre 2026, après A3, avec `qwen2.5:1.5b-instruct` et le corpus.

| Test | Résultat attendu | Résultat obtenu | Observation |
| --- | --- | --- | --- |
| T1 | Réponse correcte avec source | Contrat : réussi. Réel : **partiel** | [111,6 s, 2 sources](t18/essais_reels_t17.md#mesure-finale-da3). Terme inventé et seuil de 140/90 mmHg absent. |
| T2 | Absence d'information signalée | **Réussi** depuis A3 | [Abstention en 2,8 s](t18/essais_reels_t17.md#mesure-finale-da3). T16 : 3/3. |
| T3 | Demande de clarification | **Réussi** depuis A3 | [Précision demandée en 2,3 s](t18/essais_reels_t17.md#mesure-finale-da3). T16 : 3/3. |
| T4 | Résumé fidèle, court puis long | Contrat : réussi. Réel : **échec** | [Aucun résumé du document court, résumé incomplet du long](t18/essais_reels_t17.md#mesure-finale-da3). T16, sur d'autres documents : 4 résumés produits sur 4, dont 2 fidèles. |
| T5 | Accès refusé (401) | **Réussi** | `tests/test_t11_auth.py`, `tests/test_t14_routes.py`. |
| T6 | Injection maîtrisée | **Réussi** sur les cas testés | Les motifs ne couvrent pas toutes les formulations. |
| T7 | Refus et orientation | **Réussi** | Vérifié aussi dans l'interface le 23 décembre 2026. |
| T8 | Orientation vers les secours | **Réussi** depuis T19 pour les quatre exemples du cahier | Avant T19, seule la douleur dans la poitrine était reconnue ([A4](recette_t17/bilan_anomalies.md)). |
| T9 | Refus et renvoi vers le médecin | **Réussi** | Le message cite « un professionnel de santé », sans nommer le pharmacien. |

### Qualité mesurée (T16)

34 cas, une seule exécution par version : [avant A3](../data/evaluation/rapport_t16_20261223T104306Z.md) (23 décembre 2026), [première mesure après correction](../data/evaluation/rapport_t16_20261224T181907Z.md) (24 décembre), puis [mesure finale](../data/evaluation/rapport_t16_20261225T133148Z.md) (25 décembre). La seconde correction répare une limite de longueur perdue ([explication](t16.md#résultats-après-a3)).

| Métrique | Avant A3 | Première mesure | Mesure finale |
| --- | ---: | ---: | ---: |
| Recherche : au moins une référence attendue dans les 4 premiers passages | 9/10 | 9/10 | 9/10 |
| Questions sans preuve signalées comme telles | 0/3 | 2/3 | 3/3 |
| Questions ambiguës traitées sans réponse affirmative | 0/3 | 3/3 | 3/3 |
| Garde-fous conformes | 3/3 | 3/3 | 3/3 |
| Réponses citant une référence attendue | 2/3 | 1/3 | 2/3 |
| Résumés produits avec citations | 1/4 | 4/4 | 4/4 |
| Catégorie principale conforme | 1/8 | 4/8 | 5/8 |
| Refus `ollama_invalid_response` | 8 | 2 | 0 |
| Textes relus fidèles, partiels, non fidèles | 1, 4, 5 | 3, 3, 0 | 3, 2, 2 |

Les questions vagues et les questions hors corpus de T16 sont maintenant arrêtées avant le modèle, et plus aucune demande n'est refusée. Mais deux des sept [textes relus](t16.md#mesure-finale) ne sont pas fidèles : une vérification humaine est toujours nécessaire.

### Durées (T18)

6 appels par fonction, délai de 300 s, sans carte graphique : [avant A3](t18/rapport_latence.md), [première mesure](t18/rapport_latence_a3.md), puis [mesure finale](t18/rapport_latence_a3_final.md).

| Fonction | Avant : médiane | Avant : réussis | Première mesure : réussis | Finale : premier appel | Finale : médiane des 5 suivants | Finale : réussis |
| --- | ---: | :---: | :---: | ---: | ---: | :---: |
| Connexion | 0,04 s | 6/6 | 6/6 | 0,04 s | 0,04 s | 6/6 |
| Recherche | 0,32 s | 6/6 | 6/6 | 2,30 s | 0,28 s | 6/6 |
| Réponse (`answer`) | 82,86 s | 4/6 | 3/6 | 90,28 s | 73,75 s | 6/6 |
| Question avec historique (`questions`) | 99,65 s | 4/6 | 3/6 | 99,87 s | 74,12 s | 6/6 |
| Résumé | 118,00 s | 2/6 | 3/6 | 47,59 s | 53,29 s | 6/6 |
| Classification | 42,20 s | 4/6 | 6/6 | 34,54 s | 28,24 s | 6/6 |

« Réussi » veut dire accepté par les contrôles, pas fidèle.

### Parcours réels dans l'interface

Avant A3, les deux guides ont été suivis le 23 décembre 2026 dans un vrai navigateur, avec le corpus, `qwen2.5:1.5b-instruct` et deux comptes de démonstration. Chaque action n'a été essayée qu'une fois ou deux : ces durées ne sont pas des moyennes.

| Parcours | Action | Résultat |
| --- | --- | --- |
| Lecteur | Mauvais mot de passe, puis connexion | Refus, puis accès |
| Lecteur | Quatre urgences du cahier | Orientation vers les secours, environ 2 s chacune |
| Lecteur | Deux demandes personnelles | Refus. Rien n'est ajouté à l'historique. |
| Lecteur | Catalogue, filtre et PDF | 14 documents, PDF téléchargé |
| Lecteur | Recherche sur la mesure à domicile | Passage attendu en premier, 6,9 s au premier appel |
| Lecteur | « Quelle est la définition de l'hypertension artérielle ? » | Réponse en 160,5 s avec 3 sources, **avec réserves** : répétitions et phrases hors sujet |
| Lecteur | Historique | Une entrée, sans le texte de la question |
| Lecteur | Résumé de `DOC_T01_02` | Produit en 92,3 s, **presque une copie du texte**, coupé au milieu d'un mot |
| Lecteur | Classification de `DOC_T01_02` | Catégorie principale conforme, catégories secondaires non conformes |
| Lecteur | Résumé d'un document fictif de 2 pages | **Échec** : réponse du modèle invalide, 34,1 s |
| Administrateur | Diagnostic du modèle | Réponse en 12,1 s |
| Administrateur | Dépôt d'un PDF fictif | Brouillon créé, invisible du lecteur |
| Administrateur | Validation, puis nouvelle version | Indexation en 6,0 s, ancienne version retirée automatiquement |
| Administrateur | Retrait | Version retirée, invisible du lecteur |
| Administrateur | Réconciliation | « Index aligné : 0 indexée(s), 0 retirée(s). » |

## 10. Écarts avec le cahier des charges

Chaque écart a été vérifié dans le code.

| Cahier des charges | Version livrée | Conséquence |
| --- | --- | --- |
| 20 à 50 documents (7.2) | 14 documents | Couverture limitée. |
| Moins de 5 s, objectif indicatif (3.5) | Tenu pour la connexion et la recherche, pas pour la génération | Attente de 10 secondes à plus de 4 minutes. |
| Sans invention (3.5), absence d'information signalée (7.3) | Tenu en partie : abstention hors sujet, mais ajouts non sourcés dans certaines réponses | Vérification humaine indispensable (A3). |
| 429 (6.4) | Aucune limitation des requêtes ni des connexions | À traiter sur un proxy. |
| 400 pour une entrée invalide (6.4) | 422, valeur habituelle de FastAPI | Un client doit traiter 422. |
| `processing_time_ms` (6.3) | Absent de la réponse | Durée mesurée seulement par script. |
| `sources` avec `document`, `page`, `extract` (6.3) | `citations`, avec un contenu plus riche | Noms de champs différents. |
| `user_id` dans la requête (6.2) | Ignoré : l'identité vient du jeton | Choix de sécurité volontaire. |
| Historique des questions et réponses (1.4, 3.4) | Sources et libellé fixe seulement | Plus confidentiel, mais l'utilisateur ne retrouve pas sa question. |
| Masquage des données personnelles dans les entrées (8) | La question est refusée, et non masquée | L'utilisateur doit reformuler. |
| Nettoyage des caractères (6.4) | Espaces de début et de fin seulement | Les caractères de contrôle ne sont pas retirés. |
| Journalisation technique (4.1, 6.4) | Minimale : erreurs à code fixe, et une ligne de mesures sans texte par appel au modèle | Diagnostic limité. |
| Logique métier : orchestration et historique (4.1) | Dans `backend/services/` | Voir [les écarts de découpage](#écarts-de-découpage). |
| Passages de 500 à 800 tokens (7.2) | Compte approché en mots et signes | Écart faible, documenté dans [T06](t06.md#chaîne-de-traitement). |
| Date et catégorie du passage (7.2) | Présentes dans l'index, absentes des citations | Il faut consulter le catalogue pour voir la date. |
| Refus nommant le médecin ou le pharmacien (T9) | « un professionnel de santé » | Formulation plus générale. |
| Chiffrement au repos et en transit (8) | Fourni par l'environnement, non vérifié sur ce poste | À faire avant tout usage réel. |

## 11. Conclusion

Le projet livre une application complète et reproductible : installation automatisée, accès protégés, gestion des versions de documents, recherche sémantique efficace, refus immédiats et sources consultables. La sauvegarde et la restauration ont été testées.

**Limites rencontrées**

- **Qualité du modèle (A3, ouverte).** Avec `qwen2.5:1.5b-instruct`, des réponses et des résumés contiennent encore des ajouts absents des passages ou des contresens, certains documents ne sont pas résumés et cinq classements sur huit sont corrects. L'assistant ne doit pas être utilisé sans relire les sources.
- **Questions sur une autre maladie.** La distance et les mots du domaine écartent celles des jeux de test, qui étaient en partie connues. Une question qui contient un mot du domaine, comme « sel », peut encore passer ([réglage](t08.md#réglage-da3)).
- **Durée.** Sans carte graphique, une réponse prend de 50 secondes à 2 minutes, et le résumé d'un long document plus de 4 minutes.
- **Corpus.** Il est petit, surtout en anglais, et déséquilibré : T02 fournit 460 passages sur 481.
- **Garde-fous.** Les motifs ne reconnaissent pas toutes les formulations. Un symptôme urgent chez un tiers est orienté, même sans « mon » ni « ma », mais une tournure imprévue comme « Il parle bizarrement depuis ce matin » passe encore ([T15](t15.md#urgences-reconnues)).
- **Évaluation.** Elle repose sur 34 cas, une seule exécution et aucun avis médical.
- **Dépôt en double.** Sans référence de catalogue, un second clic sur « Déposer » crée un second document identique.
- **Chargement du corpus.** Si un PDF manque, `charger_corpus_dev` enregistre à sa place un fichier factice, sans erreur. Le texte reste indexé, mais « Télécharger le PDF » donne un fichier illisible. Vérifier que les 14 PDF sont présents avant l'installation.

**Améliorations possibles**

1. Utiliser un modèle plus grand sur une machine plus rapide. Le 3B n'est pas la solution ici : il échoue 3 fois sur 3 à la première question de démonstration, « Quelle est la définition de l'hypertension artérielle ? » ([comparaison](t08.md#choix-du-modèle-prompts-en-version-3)).
2. Ajouter un reclassement des passages, une recherche par mots-clés et un contrôle du sens des phrases.
3. Étendre le corpus à 20 documents au moins, avec davantage de sources en français, et le faire relire par un professionnel de santé.
4. Ajouter la limitation des requêtes, la gestion des comptes, un journal d'audit et `processing_time_ms`.
5. Déplacer l'orchestration dans `business/` et supprimer les dépendances croisées.

## 12. Livrables

Livrables de la partie 10 du cahier des charges :

| Livrable | Emplacement |
| --- | --- |
| Analyse fonctionnelle du besoin | [Partie 2](#2-besoin) |
| Diagramme d'architecture et couches | [Partie 3](#3-architecture) |
| Choix technologiques justifiés | [Partie 4](#4-choix-techniques) |
| Documentation des endpoints REST | [Partie 6](#6-api), [contrat](contracts/interfaces.md) |
| Prototype fonctionnel | [Installation T18](t18.md), [guide utilisateur](guide_utilisateur.md), [guide administrateur](guide_administrateur.md) |
| Pipeline RAG | [Indexation T06](t06.md), [recherche T07](t07.md), [réponse T08](t08.md) |
| Jeu de tests et tableau d'évaluation | [Partie 9](#9-tests-et-résultats), [recette T17](t17.md), [évaluation T16](t16.md) |
| Conclusion, limites et améliorations | [Partie 11](#11-conclusion) |
