# Assistant intelligent de santé et d'information médicale — Hypertension artérielle

[![CI/CD](https://github.com/pfa-customer-intelligence/health-assistant-rag/actions/workflows/ci-cd.yml/badge.svg?branch=main)](https://github.com/pfa-customer-intelligence/health-assistant-rag/actions/workflows/ci-cd.yml)

Projet 12 — Développement des applications intelligentes. Encadrant : Prof. BAKKALI YEDRI OTHMAN.

**usage informatif, pas de diagnostic ni de prescription**. L'assistant ne remplace pas un avis médical.

## Documentation

| Document | Pour qui |
| --- | --- |
| [Guide utilisateur](docs/guide_utilisateur.md) | Lecteurs : poser une question, vérifier une source, comprendre un refus. |
| [Guide administrateur](docs/guide_administrateur.md) | Installation, comptes, documents, sauvegarde et dépannage. |
| [Dossier technique](docs/dossier_technique.md) | Jury et développeurs : architecture, API, résultats, écarts et limites. |
| [Scénario de démonstration](docs/t20_script_presentation.md) | Présentateurs : préparation, déroulé, répétition et remise à zéro. |
| [Diapositives](docs/t20_presentation.pptx) | Présentation de la démonstration, avec le texte oral dans les notes. |

Essai rapide : [tester l'application avec Docker](docs/guide_test_docker.md)

Résultats : [évaluation de l'IA T16](docs/t16.md) · [recette et sécurité T17](docs/t17.md) · [installation, sauvegarde et durées T18](docs/t18.md) · [cache et Docker T21](docs/t21.md) · [CI/CD T22](docs/t22.md) · [architecture MVC T23](docs/t23.md)

> Avec le modèle actuel, l'assistant peut ajouter des affirmations fausses même quand des sources sont affichées, et certaines demandes échouent encore ([anomalie A3](docs/recette_t17/bilan_anomalies.md)). Vérifier toujours le PDF cité.

## Lancer avec Docker

```bash
scripts/lancer_docker.sh --sauvegarde CHEMIN_DE_LA_SAUVEGARDE
```

L'interface est ensuite sur `http://127.0.0.1:8000`. Autres options : [T21](docs/t21.md#docker).

## Objectif et périmètre

Comprendre une documentation médicale validée sur l'hypertension : questions avec références vérifiables, recherche sémantique, résumé, classification, historique personnel et administration documentaire. Le corpus livré compte 14 documents sans doublons, alors que le cahier des charges vise 20 à 50 documents ; seuls les documents validés par le groupe alimentent l'index, selon la [procédure de validation du corpus](docs/t06.md#validation-du-corpus).

Projet pédagogique non commercial : les documents sont utilisés pour un usage scolaire, avec leur source citée.

Sont exclus : diagnostic, interprétation d'une mesure personnelle, modification ou arrêt de traitement, recommandation personnalisée, prise de rendez-vous, dossier médical patient et usage en situation d'urgence. Les demandes hors périmètre sont refusées avec orientation adaptée.

## Architecture en couches

Page web (HTML, CSS, JavaScript) → FastAPI → logique métier / AI Service → PostgreSQL, ChromaDB, Qwen2.5 local via Ollama.

[Guide de démarrage du socle T05](docs/t05.md)

[Parcours documentaires T14](docs/t14.md) · [Garde-fous, conservation et protection T15](docs/t15.md) · [Installation, sauvegarde et mesure des durées T18](docs/t18.md)

| Dossier | Responsabilité |
| --- | --- |
| frontend/ | Interface web servie par FastAPI (`frontend/web/`), sans logique métier ni code IA |
| backend/ | API FastAPI en MVC : contrôleurs (`controllers/`), services (`services/`), modèles et accès PostgreSQL (`models/`), vues (`views/`), plus l'authentification (`auth/`) ([détail](docs/t23.md)) |
| business/ | Règles et garde-fous communs |
| ai_service/ | Embeddings, recherche, RAG, résumés, classification, appel local Qwen2.5 |
| data/ | Stockage documentaire et ChromaDB |
| tests/ | Vérifications logicielles, sécurité et évaluation IA |
| docs/ | Documents de cadrage, dossier technique, guides, contrats, pages par tâche, recette et captures |
| scripts/ | Installation, démarrage, sauvegarde, restauration, évaluation et mesures |

PostgreSQL conserve utilisateurs, métadonnées et historique ; ChromaDB conserve passages et embeddings. Les questions restent dans l'environnement local ; les journaux ne contiennent pas de données sensibles en clair.

## Phases

- Phase 1 — Corpus et préparation (T01 à T05).
- Phase 2 — Recherche et services IA (T06 à T10).
- Phase 3 — Application et protection des accès (T11 à T15).
- Phase 4 — Évaluation et livraison (T16 à T20).

Les conditions de passage sont suivies dans les issues dédiées (#21 à #24). La phase 1 a été contrôlée le 12 décembre 2026 ; les phases 2 à 4 l'ont été ensemble le 26 décembre, avant la soutenance. La phase 4 (#24) est close avec une réserve : T1 est partiel et T4 échoue avec le modèle réel. Ces limites restent ouvertes dans le [bilan des anomalies (A2 et A3)](docs/recette_t17/bilan_anomalies.md). T01 à T05 peuvent démarrer en parallèle après accord sur les formats.

## Tableau et livraison

États : À faire, Prête, En cours, À valider, Bloquée, Terminée.

Une tâche = une issue = un responsable unique, choisi lors de la prise en charge. De préférence une seule tâche principale en cours par membre. Estimations et dates fixées par le groupe ; chaque membre choisit au total quatre tâches, avec équilibrage de la charge réelle.

Une branche `tXX-description`, une PR avec `Closes #N`, une validation par le responsable du dépôt (@AdnaneEDr) avant fusion. Chaque livraison comprend code/configuration, résultat exploitable, vérifications et courte procédure de reproduction. Une tâche refusée revient à son responsable ; une tâche bloquée précise sa cause. Tests et documentation accompagnent chaque réalisation. Aucun secret ni fichier de données de travail dans Git ; les deux documents de cadrage sont conservés dans `docs/`.

Voir [CONTRIBUTING.md](CONTRIBUTING.md) et les documents sources de `docs/`.

Pour configurer PostgreSQL et lancer les migrations et les tests, voir le [guide de la base de données](docs/database.md).

## Équipe

Insaf Saouiki ; Hanjaf Yassmine ; Maaroufi Rabie ; Mohamed Amine Belguerouani ; Adnane Edrissi (@AdnaneEDr).
