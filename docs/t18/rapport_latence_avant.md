# T18 — Rapport de latence (avant réglage : délai de 90 s, un seul modèle chargé)

Mesure du 2026-12-21T14:49:11+00:00 sur la machine cible, par appels HTTP authentifiés à `http://127.0.0.1:8000` (`scripts/mesurer_latence.py`). Premier appel mesuré après déchargement des modèles d'Ollama, puis 5 appels suivants sur d'autres questions ou documents.

L'objectif de **moins de 5 secondes** du cahier des charges est **indicatif** : ces mesures l'évaluent sur cette machine et ne constituent pas une garantie de performance.

## Configuration

| Élément | Valeur |
| --- | --- |
| Processeur | 13th Gen Intel(R) Core(TM) i7-13620H (16 cœurs logiques) |
| Mémoire | 7.6 Gio |
| GPU | aucun (inférence sur CPU) |
| Système | Ubuntu 24.04.5 LTS (noyau 6.6.87.2-microsoft-standard-WSL2) |
| Python | 3.12.3 |
| Ollama | 0.40.19 |
| PostgreSQL (client) | psql (PostgreSQL) 16.16 (Ubuntu 16.16-0ubuntu0.24.04.1) |
| Modèle `qwen2.5:1.5b-instruct` | 1.5B, Q4_K_M, empreinte `65ec06548149b04c096a120e4a6da9d4017ea809c91734ea5631e89f96ddc57b` |
| Modèle `bge-m3` | 566.70M, F16, empreinte `7907646426070047a77226ac3e684fbbe8410524f7b4a74d02837e43f2146bab` |
| Délai d'un appel au modèle (`OLLAMA_TIMEOUT_SECONDS`) | 90 s |
| Modèles chargés ensemble (`OLLAMA_MAX_LOADED_MODELS`) | 1 |
| Paquets | fastapi 0.165.2, uvicorn 0.55.0, chromadb 1.5.9, SQLAlchemy 2.1.10, psycopg 3.3.9, httpx 0.29.0, streamlit 1.68.0, alembic 1.20.1 |

## Durées par fonction

Durées en secondes. Médiane, minimum et maximum portent sur les 5 appels suivants, réussis ou non. « Réussis » compte les réponses HTTP 200 sur l'ensemble des appels, premier compris. Un appel en échec `ollama_timeout` est interrompu par le délai de 90 s du service IA : sa durée est une borne basse de la durée qu'aurait prise la génération.

| Fonction | Route | Premier appel | Médiane | Min | Max | Réussis | Suivants ≤ 5 s | Médiane ≤ 5 s | Statuts |
| --- | --- | ---: | ---: | ---: | ---: | :---: | :---: | :---: | --- |
| login | `POST /api/v1/auth/login` | 0.14 | 0.06 | 0.05 | 0.07 | 6/6 | 5/5 | oui | 200 |
| search | `POST /api/v1/search` | 44.83 | 0.41 | 0.39 | 0.51 | 6/6 | 5/5 | oui | 200 ok |
| answer | `POST /api/v1/answer` | 96.75 | 98.68 | 81.72 | 110.94 | 1/6 | 0/5 | non | 200 answered, 504 ollama_timeout |
| questions | `POST /api/v1/questions` | 92.67 | 96.51 | 92.72 | 100.89 | 1/6 | 0/5 | non | 200 answered, 504 ollama_timeout |
| summarize | `POST /api/v1/summarize` | 90.58 | 62.26 | 33.63 | 90.28 | 2/6 | 0/5 | non | 200 summarized, 502 ollama_invalid_response, 504 ollama_timeout |
| classify | `POST /api/v1/classify` | 52.53 | 46.48 | 13.97 | 70.26 | 4/6 | 0/5 | non | 200 classified, 502 ollama_invalid_response |

## Entrées

Questions : « Quelle est la définition de l'hypertension artérielle ? » ; « Comment bien mesurer la pression artérielle à domicile ? » ; « Quels sont les principaux facteurs de risque de l'hypertension ? » ; « Quelle quantité de sel par jour est recommandée pour limiter l'hypertension ? » ; « Quels sont les effets de l'activité physique sur la pression artérielle ? » ; « Quelles complications peut entraîner une hypertension non contrôlée ? ».

Documents (résumé et classification du document entier) : `DOC_T01_01`, `DOC_T01_02`, `DOC_T01_03`, `DOC_T03_01`, `DOC_T03_02`, `DOC_T03_03`.

Les durées détaillées de chaque appel figurent dans `rapport_latence_avant.json`.
