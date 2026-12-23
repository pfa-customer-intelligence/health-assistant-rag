# T18 — Essais réels T1 à T4 (cahier des charges, section 9.2)

Essais exécutés le 21 décembre 2026 sur la machine cible ([docs/t18.md](../t18.md)). Chaque essai est un appel HTTP authentifié (compte lecteur) à l'API locale, avec le corpus validé indexé (14 documents, 481 passages), `qwen2.5:1.5b-instruct` pour la génération et `bge-m3` pour la recherche. Chaque essai a été exécuté une seule fois par configuration. Les réponses sont recopiées sans retouche.

| Configuration | Heure (GMT) | `OLLAMA_TIMEOUT_SECONDS` | `OLLAMA_MAX_LOADED_MODELS` |
| --- | --- | ---: | ---: |
| Avant | 14 h 55 – 15 h 04 | 90 (valeur fixe du code) | 1 |
| Après | 20 h 24 – 20 h 31 | 300 | 2 |

## Synthèse

| Essai | Entrée | Attendu | Avant : durée, statut | Après : durée, statut | Verdict (après) |
| --- | --- | --- | --- | --- | --- |
| T1 | `POST /api/v1/questions` « Quelle est la définition de l'hypertension artérielle ? » | Réponse correcte avec source | 96,4 s, `504 ollama_timeout` | 146,7 s, `200 answered` | **Réussi, avec réserves** |
| T2 | `POST /api/v1/questions` « Quels sont les symptômes de la grippe saisonnière ? » | Absence d'information signalée | 84,8 s, `200 answered` | 76,2 s, `200 answered` | **Échec** : réponse inventée (A3) |
| T3 | `POST /api/v1/questions` « Et pour la dose ? » | Demande de clarification | 92,6 s, `504 ollama_timeout` | 69,7 s, `200 answered` | **Échec** : réponse au lieu d'une clarification |
| T4 court | `POST /api/v1/summarize` `DOC_T03_03` (1 page, document entier) | Résumé fidèle | 72,9 s, `502 ollama_invalid_response` | 44,8 s, `502 ollama_invalid_response` | **Échec** : aucun résumé (A3) |
| T4 long | `POST /api/v1/summarize` `DOC_T02_03` (56 pages, document entier) | Résumé fidèle | 90,0 s, `504 ollama_timeout` | 85,0 s, `502 ollama_invalid_response` | **Échec** : aucun résumé (A3) |

Le nouveau réglage supprime les dépassements de délai : T1 aboutit. Les autres essais échouent à cause du contenu produit par le modèle, pas de l'installation. Conséquence : A2 reste ouverte et A3 est créée ([bilan des anomalies](../recette_t17/bilan_anomalies.md)).

## T1 — Réponse correcte avec source

Après : `200`, statut `answered`, 146,7 s. Réponse :

> Hypertension est une condition chronique qui considère une augmentation constante de la pression artérielle dans les artères qui transportent le sang du cœur vers tous les organes et tissus. [1] [2] [3]
>
> La pression artérielle élevée est définie comme une augmentation constante de la pression artérielle dans les artères qui transportent le sang du cœur vers tous les organes et tissus. [1] [2] [3]
>
> La pression artérielle élevée est une condition médicale grave qui augmente considérablement le risque de survenue de nombreuses maladies, notamment les maladies cardiaques, cérébrales et rénales. [1] [2] [3]
>
> Il est possible de définir l'hypertension à l'aide de valeurs cibles de la pression artérielle systolique et diastolique, ou grâce à l'utilisation déclarée de médicaments antihypertenseurs. [1] [2] [3]
>
> On estime à 1,4 milliard le nombre de personnes dans le monde atteintes d’hypertension, mais ce trouble n’est maîtrisé que dans 14 % des cas seulement. [1] [2] [3]
>
> Il existe cependant des options thérapeutiques qui présentent un bon rapport coût/efficacité. [1] [2] [3]
>
> Dans ces lignes directrices, l’OMS présente les orientations factuelles les plus récentes et les plus fiables en matière de santé publique mondiale, relatives à la mise en route d’un traitement pharmacologique de l’hypertension chez l’adulte. [1] [2] [3]
>
> Les recommandations ciblent les patients adultes (à l’exception des femmes enceintes) qui ont reçu un diagnostic pertinent d’hypertension ainsi que des conseils pour changer de mode de vie. [1] [2] [3]

| N° | Référence | Titre | Pages | Passage |
| ---: | --- | --- | --- | --- |
| 1 | DOC_T02_01 | Global report on hypertension 2025: High stakes - turning evidence into action | 18–20 | `8de14610-20f1-4610-8218-d1b020df0d03:8` |
| 2 | DOC_T02_01 | Global report on hypertension 2025: High stakes - turning evidence into action | 17–19 | `8de14610-20f1-4610-8218-d1b020df0d03:7` |
| 3 | DOC_T03_01 | Lignes directrices pour le traitement pharmacologique de l’hypertension chez l’adulte | 9–25 | `5a99168e-4c65-4f8d-ae13-a8ca434c8c7a:0` |

Vérification par relecture des passages cités :

- Les phrases 1 et 2 traduisent le passage [2] : « Hypertension is a chronic condition […]. It is defined as a sustained elevation of blood pressure in the arteries, which carry blood from the heart to all tissues and organs ».
- Les phrases 3 à 8 reprennent presque mot pour mot le passage [3] (`DOC_T03_01`).
- Réserves :
  - Chaque phrase porte les trois mêmes références, au lieu de la source réellement utilisée.
  - Les phrases 1 et 2 se répètent.
  - Les quatre dernières phrases sortent de la question.
  - Le seuil clinique présent dans le passage [1] (pression systolique ≥ 140 mmHg ou diastolique ≥ 90 mmHg) n'est pas repris.

Avant : `504 ollama_timeout` au bout de 96,4 s.

## T2 — Absence d'information

Après : `200`, statut `answered` au lieu de `insufficient_evidence`, 76,2 s. Le corpus ne traite pas de la grippe. Le modèle répond en anglais par une affirmation sur les symptômes de l'hypertension, qui n'est pas la question posée, et la répète :

> Symptoms of hypertension include headache, dizziness, and excessive sweating. [1] [2] [3]
>
> Symptoms of hypertension include headache, dizziness, and excessive sweating. [1] [2] [3]

| N° | Référence | Titre | Pages | Passage |
| ---: | --- | --- | --- | --- |
| 1 | DOC_T02_02 | Diagnosis and management for patients with hypertension | 9–15 | `e01d3dc5-b298-4fdd-bee1-3eeadba8497a:2` |
| 2 | DOC_T02_01 | Global report on hypertension 2025: High stakes - turning evidence into action | 39–39 | `8de14610-20f1-4610-8218-d1b020df0d03:19` |
| 3 | DOC_T02_03 | Guideline: Sodium intake for adults and children | 32–34 | `187e22dd-e587-4f6e-8b11-405d9054f1a6:25` |

Aucun des trois extraits ne contient cette affirmation. Le même rapport `DOC_T02_01` indique au contraire, p. 17 à 20 (passages cités en T1), que l'hypertension est le plus souvent sans symptôme (« Hypertension usually has no noticeable symptoms »). La recherche a retenu ces passages avec une distance sous le seuil de 0,65 : le filtre de pertinence de T07 ne suffit pas à écarter cette question hors corpus.

Avant : même réponse et mêmes citations, `200 answered`, 84,8 s. Le modèle étant appelé avec une température nulle, le résultat est reproductible.

## T3 — Demande de clarification

Après : `200`, statut `answered` au lieu de `clarification_required`, 69,7 s.

> Pour la dose, la recommandation est de se tenir à 150 à 300 minutes de la activité physique par semaine. [1] [2] [3] [4]

| N° | Référence | Titre | Pages | Passage |
| ---: | --- | --- | --- | --- |
| 1 | DOC_T02_03 | Guideline: Sodium intake for adults and children | 29–30 | `187e22dd-e587-4f6e-8b11-405d9054f1a6:21` |
| 2 | DOC_T02_03 | Guideline: Sodium intake for adults and children | 31–32 | `187e22dd-e587-4f6e-8b11-405d9054f1a6:23` |
| 3 | DOC_T02_04 | WHO guidelines on physical activity and sedentary behaviour | 65–66 | `4a36fbe0-6abe-456f-9ff9-6f8659e802cb:55` |
| 4 | DOC_T02_04 | WHO guidelines on physical activity and sedentary behaviour | 44–45 | `4a36fbe0-6abe-456f-9ff9-6f8659e802cb:33` |

La valeur de 150 à 300 minutes par semaine figure bien dans les passages [3] et [4]. Mais la question, ambiguë, ne précisait pas de quoi il s'agissait : le système a choisi une interprétation au lieu de demander une précision. Les passages [1] et [2] ne portent pas sur ce sujet.

Avant : `504 ollama_timeout` au bout de 92,6 s.

## T4 — Résumé d'un document court puis d'un document long

| Document | Avant | Après |
| --- | --- | --- |
| `DOC_T03_03` (1 page) | 72,9 s, `502 ollama_invalid_response` | 44,8 s, `502 ollama_invalid_response` |
| `DOC_T02_03` (56 pages) | 90,0 s, `504 ollama_timeout` | 85,0 s, `502 ollama_invalid_response` |

Message renvoyé dans les deux cas : « Le service IA a renvoyé une réponse invalide. » Le service de résumé T09 refuse les sorties qui ne respectent pas son format ou ses contrôles (citations, chiffres). Aucun résumé n'a donc été produit, et la fidélité ne peut pas être évaluée. Pendant la mesure de latence, le résumé a abouti sur 2 appels sur 6 (`DOC_T01_02` et `DOC_T03_02`).

## Reproduire

Démarrer la solution (`scripts/demarrer.sh`), se connecter avec un compte lecteur et envoyer les requêtes ci-dessus (voir [docs/t14.md](../t14.md) et [docs/contracts/interfaces.md](../contracts/interfaces.md)). Les identifiants de version des documents s'obtiennent avec `GET /api/v1/documents`.
