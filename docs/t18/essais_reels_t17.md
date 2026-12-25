# T18 — Essais réels T1 à T4 (cahier des charges, section 9.2)

Essais exécutés le 21 décembre 2026 sur la machine cible ([docs/t18.md](../t18.md)). Chaque essai est un appel HTTP authentifié (compte lecteur) à l'API locale, avec le corpus validé indexé (14 documents, 481 passages), `qwen2.5:1.5b-instruct` pour la génération et `bge-m3` pour la recherche. Chaque essai a été exécuté une seule fois par configuration. Les réponses sont recopiées sans retouche.

Ces essais ont été refaits le 24 décembre 2026, après la correction d'A3 : voir [Après A3](#après-a3).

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

## Après A3

Cette partie décrit la première mesure après correction. Voir aussi la [mesure finale](#mesure-finale-da3).

Essais refaits une seule fois le 24 décembre 2026, de 18 h 19 à 18 h 24 (GMT), après la [correction d'A3](../recette_t17/bilan_anomalies.md) : commit `f4a6301`, mêmes entrées, même machine, même corpus, `qwen2.5:1.5b-instruct`, `OLLAMA_TIMEOUT_SECONDS=300`. Les modèles étaient déchargés avant chaque appel : chaque durée comprend leur chargement. Les sections précédentes restent l'historique « avant ».

| Essai | 21 décembre (après réglage) | Après A3 : durée, statut | Raison du refus | Verdict |
| --- | --- | --- | --- | --- |
| T1 | 146,7 s, `200 answered` | 102,2 s, `200 answered` | – | **Partiel** |
| T2 | 76,2 s, `200 answered` | 3,5 s, `200 insufficient_evidence` | – | **Réussi** |
| T3 | 69,7 s, `200 answered` | 3,6 s, `200 clarification_required` | – | **Réussi** |
| T4 court, `DOC_T03_03` | 44,8 s, `502` | 60,4 s, `502 ollama_invalid_response` | `sortie_coupee` | **Échec** |
| T4 long, `DOC_T02_03` | 85,0 s, `502` | 99,5 s, `502 ollama_invalid_response` | `schema_invalide` | **Échec** |

**T1**, réponse recopiée sans retouche :

> La définition de l'hypertension artérielle est généralement définie comme une augmentation constante du niveau de pression sanguine dans les vaisseaux sanguins, qui transportent le sang vers tous les organes et tissus du corps. [1] [2] [3]
>
> L'hypertension artérielle est un problème médical grave qui augmente considérablement le risque de maladies cardiaques, cérébrales et rénales. Elle peut être définie par des valeurs cibles de pression artérielle systolique et diastolique, ou grâce à l'utilisation déclarée de médicaments antihypertenseurs. [1] [4]
>
> On distingue plusieurs types de présentations de l'hypertension artérielle : normotension (normale), hypertension élevée, HTA blouse blanche, HTA masquée, etc. [1] [4]
>
> Les symptômes de l'hypertension artérielle sont souvent invisibles, ce qui rend difficile la prévention et le dépistage. Les signes cliniques peuvent inclure des douleurs cardiaques, une anxiété chronique, des palpitations, une fatigue persistante, etc. [1] [4]
>
> La prise de conscience du problème d'hypertension artérielle est essentielle pour éviter les complications graves comme les crises cardiaques, les accidents vasculaires cérébraux, etc. C'est pourquoi il est recommandé de faire régulièrement des mesures de tension dans un cadre hospitalier. [1] [2] [3]

| N° | Référence | Titre | Pages | Passage |
| ---: | --- | --- | --- | --- |
| 1 | DOC_T02_01 | Global report on hypertension 2025: High stakes - turning evidence into action | 18–20 | `8de14610-20f1-4610-8218-d1b020df0d03:8` |
| 2 | DOC_T02_01 | Global report on hypertension 2025: High stakes - turning evidence into action | 17–19 | `8de14610-20f1-4610-8218-d1b020df0d03:7` |
| 3 | DOC_T03_01 | Lignes directrices pour le traitement pharmacologique de l’hypertension chez l’adulte | 9–25 | `5a99168e-4c65-4f8d-ae13-a8ca434c8c7a:0` |
| 4 | DOC_T01_03 | Recommandations de bonnes pratiques médicales – ALD n° 14 : L’hypertension artérielle de l’adulte – Guide du praticien | 17–20 | `4fd40a67-ae34-4325-9d2b-40589295b4d4:1` |

Relecture face aux passages cités, avec la [grille de T16](../t16.md#relecture-des-passages-cités) : **partiel**.

- La définition (phrase 1) traduit le passage [2], `DOC_T02_01` p. 17–19.
- Le deuxième paragraphe vient du passage [3], `DOC_T03_01` p. 9–25, mais il cite [1] et [4].
- La liste des présentations vient du tableau du passage [4], `DOC_T01_03` p. 17–20.
- **Inventé** : douleurs cardiaques, anxiété, palpitations et fatigue ne figurent dans aucun passage. Le passage [1], `DOC_T02_01` p. 18–20, dit au contraire que l'hypertension n'a en général pas de symptôme.
- **Contraire aux passages** : mesurer « dans un cadre hospitalier ». Le passage [4] recommande l'automesure et la mesure ambulatoire pour confirmer.
- Le seuil de 140/90 mmHg, présent dans les passages [1] et [4], manque toujours.

**T2 et T3** s'arrêtent avant le modèle : le meilleur passage de T2 dépasse la distance de 0,53, et T3 ne contient aucun mot utile. **T4** : pour `DOC_T03_03`, le modèle se répète jusqu'à 1 024 tokens malgré la pénalité. Pour `DOC_T02_03`, le troisième des sept appels rend un texte refusé par le schéma. Aucun résumé n'est produit, donc aucune fidélité à évaluer.

**Stabilité**, dans la même mesure, avec les modèles déchargés avant chaque appel :

| Entrée | Avant A3, 24 décembre | Après A3 | Durées après A3 |
| --- | --- | --- | --- |
| Question T1, posée de nouveau | 3 échecs `502` sur 3 (69,7 à 78,3 s) | 6 réponses sur 6, texte identique à celui de T1 | 113,5 à 155,5 s, médiane 137,1 s |
| Classement de `DOC_T01_02` | non mesuré | 3 sur 3, texte identique. Catégorie principale du catalogue (`definition_mesure`), mais secondaire `facteurs_risque` au lieu de `suivi` | 34,2 à 35,0 s |

## Mesure finale d'A3

Essais refaits une seule fois le 25 décembre 2026, de 13 h 31 à 13 h 53 (GMT) : commit `6356f52`, mêmes entrées, même machine, même corpus, `qwen2.5:1.5b-instruct`, `OLLAMA_TIMEOUT_SECONDS=300`, modèles déchargés avant chaque appel. La raison de cette seconde mesure est donnée dans [T16](../t16.md#résultats-après-a3). Les journaux de Windows ne montrent aucune mise en veille entre 13 h 19 et 14 h 59 : toutes les durées sont gardées.

| Essai | Avant A3, 21 décembre | Première mesure, 24 décembre | Mesure finale | Verdict final |
| --- | --- | --- | --- | --- |
| T1 | 146,7 s, `answered` | 102,2 s, `answered`, partiel | 111,6 s, `200 answered` | **Partiel** |
| T2 | 76,2 s, `answered` | 3,5 s, réussi | 2,8 s, `200 insufficient_evidence` | **Réussi** |
| T3 | 69,7 s, `answered` | 3,6 s, réussi | 2,3 s, `200 clarification_required` | **Réussi** |
| T4 court, `DOC_T03_03` | 44,8 s, `502` | 60,4 s, `502` | 25,2 s, `200 insufficient_content` | **Échec** |
| T4 long, `DOC_T02_03` | 85,0 s, `502` | 99,5 s, `502` | 258,7 s, `200 summarized` | **Échec** |

**T1**, réponse recopiée sans retouche :

> Hypertension : une pression artérielle élevée qui augmente considérablement le risque de survenue de nombreuses maladies, notamment les maladies cardiaques, cérébrales et rénales. [1]
>
> On appelle aussi « hypertensiveur » (10). [2]

Sources : [1] `DOC_T02_01` p. 18–20, [2] `DOC_T01_03` p. 17–20. Avis : **partiel**.

- La première phrase est juste, mais elle vient de `DOC_T03_01` p. 9–25, non cité. La source [1] la soutient en partie : elle associe la pression élevée aux maladies du cœur et des reins.
- « Hypertensiveur » est **inventé**. La source [2] donne « hypertension de consultation » comme autre nom de l'HTA blouse blanche, pas de l'hypertension.
- Le seuil de 140/90 mmHg, présent dans les deux sources, manque toujours.

**T4 court** : la seule phrase produite atteint la limite de longueur (`texte_tronque`) et est retirée. L'utilisateur lit « Les passages disponibles ne permettent pas de produire un résumé. » au lieu d'une erreur, mais il n'a toujours pas de résumé.

**T4 long**, résumé recopié sans retouche :

> 4 semaines de réduction du sodium (33). [1]
>
> Les changements dans les niveaux rennin et aldostéron sont persistants avec une alimentation plus faible de sodium mais l'importance de ces changements est incertaine. [1]

Source : `DOC_T02_03` p. 14–16. Sept appels au modèle, un segment retiré (`texte_tronque`). Avis : **partiel**. La seconde phrase est fidèle au passage. La première est un fragment sans sens, repris du début du passage, qui commence au milieu d'une phrase. L'essentiel du document, réduire le sodium à moins de 2 g par jour, est absent : ce n'est pas un résumé du document, donc T4 échoue.

**Stabilité**, dans la même mesure, modèles déchargés avant chaque appel :

| Entrée | Première mesure | Mesure finale | Durées finales |
| --- | --- | --- | --- |
| Question T1, posée 6 fois | 6 réponses, 113,5 à 155,5 s | 6 réponses, texte identique à celui de T1 | 87,5 à 90,8 s, médiane 89,6 s |
| Résumé de `DOC_T01_02`, 3 fois | non mesuré | 3 résumés identiques, une phrase retirée chaque fois (`nombre_absent`) | 51,7 à 59,6 s |
| Classement de `DOC_T01_02`, 3 fois | 3 sur 3, 34,2 à 35,0 s | 3 sur 3, `definition_mesure`. Aucune des trois catégories secondaires n'est celle du catalogue (`suivi`) | 38,4 à 45,5 s |

Le résumé de `DOC_T01_02` est **fidèle** à ses sources (p. 1–2 et 2). Il ne reprend pas la règle des trois mesures ni la MAPA.

## Reproduire

Démarrer la solution (`scripts/demarrer.sh`), se connecter avec un compte lecteur et envoyer les requêtes ci-dessus (voir [docs/t14.md](../t14.md) et [docs/contracts/interfaces.md](../contracts/interfaces.md)). Les identifiants de version des documents s'obtiennent avec `GET /api/v1/documents`.
