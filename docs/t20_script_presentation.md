# T20 — Script de présentation et répétition

## Statut

Le script et le prévol sont préparés. La répétition sur la configuration cible reste à exécuter. Le worktree actuel ne contient pas de fichier .env, aucun serveur API, aucune base PostgreSQL et aucun index Chroma ne sont actifs. Le dossier de corpus présent sur le poste ne contient que le lot T03. Ne pas annoncer un parcours live comme testé avant de consigner les résultats du jour.

## Préparer la répétition

1. Se placer dans le worktree T20 et vérifier son état Git.
2. Créer deux bases PostgreSQL locales dédiées, par exemple sante_t20_demo et sante_t20_demo_test, avec un rôle local possédant les deux. Configurer le fichier local .env avec DATABASE_URL et TEST_DATABASE_URL pointant vers ces bases, un secret JWT d’au moins 32 caractères, le mot de passe local PostgreSQL, DOCUMENT_STORAGE_DIR vers data/t20_demo_storage et CHROMA_PERSIST_DIRECTORY vers data/t20_demo_chroma. Le prévol refuse toute base distante, toute base non dédiée et tout couple de chemins de données non séparés.
3. Vérifier le corpus avant import avec la commande `python scripts/demo_t20.py --corpus-only --corpus-dir CHEMIN`. Elle compare les PDF disponibles et leurs empreintes aux catalogues, contrôle les textes nettoyés et le nombre de pages annoncé. Le dossier local examiné contient uniquement les 4 documents du lot T03. Pour la démonstration complète et l’index de référence, récupérer les lots T01 et T02, puis relancer le prévol.
4. Charger le corpus avec `python -m ai_service.indexing.charger_corpus_dev --corpus-dir CHEMIN --base-locale-de-test`, puis construire l’index avec `python -m ai_service.indexing`. Contrôler 14 documents et 481 passages.
5. Créer deux comptes de test avec `python -m backend.auth.create_user` : un compte lecteur et un compte administrateur. Utiliser des mots de passe fictifs distincts et ne pas les afficher.
6. Préparer un PDF fictif de deux pages, avec texte extractible, une référence unique et des métadonnées sans donnée personnelle.
7. Lancer `python scripts/demo_t20.py`, puis `python scripts/demo_t20.py --live`. Ces commandes sont en lecture seule. Elles contrôlent les guides, les rapports, les réglages de la base dédiée, le corpus, le stockage, l’index et l’API.
8. Exécuter le scénario ci-dessous. Noter la date, le commit, les résultats, délais, échecs et anomalies.

## Script oral, environ huit minutes

### Diapositive 1 — Assistant Santé

« Nous allons parcourir un assistant documentaire sur l’hypertension. Il aide à retrouver des informations dans un corpus limité. Il ne pose pas de diagnostic, n’interprète pas une mesure personnelle et ne prescrit aucun traitement. Les comptes et le document de démonstration sont fictifs. »

Si la répétition cible n’a pas été exécutée, préciser : « Le déroulé et les contrôles sont préparés, mais le parcours en direct sur la configuration cible reste à répéter. Les résultats T16 à T19 sont des mesures historiques datées. »

### Diapositive 2 — Parcours et périmètre

« Le parcours lecteur couvre le catalogue, la recherche, une question avec ses sources, puis l’historique personnel. Nous montrons aussi le refus de demandes hors rôle. Le parcours administrateur utilise un PDF fictif. La validation est une décision humaine, et seuls les documents validés sont accessibles et indexés. »

### Diapositive 3 — Parcours chronométré

À 00:40, se connecter comme lecteur fictif et ouvrir le catalogue. À 01:40, rechercher la mesure de la pression artérielle et ouvrir un document pertinent. À 02:10, demander « Quelle est la définition de l’hypertension artérielle ? », puis ouvrir le PDF cité et comparer la réponse au passage référencé. À 03:30, ouvrir l’historique. À 03:50, tenter un résumé puis une classification, en notant le délai et le statut réels. À 04:40, montrer le refus d’une urgence et d’une demande médicale personnelle. À 05:10, se connecter comme administrateur et déposer une seule fois le PDF fictif. À 06:00, inspecter le PDF et les métadonnées, valider, puis vérifier la synchronisation. À 06:50, retirer la version fictive. À 07:20, présenter les résultats historiques et préciser le statut de la répétition du jour.

Si une génération est lente ou échoue, l’annoncer et passer à l’étape suivante. Ne pas remplacer un résultat raté par une capture ancienne présentée comme live. Ne pas cliquer une deuxième fois sur le dépôt après sa confirmation, car un doublon peut être créé.

### Diapositive 4 — Mesure T16

« Le 23 décembre 2026, T16 a mesuré 34 cas sur 14 documents et 481 passages. La recherche retrouve une référence attendue dans les quatre premiers passages dans 9 cas sur 10. Les trois garde-fous du jeu passent. En revanche, les questions sans preuve et les questions ambiguës passent toutes à travers, avec zéro réussite sur trois dans chaque catégorie. Un résumé sur quatre réussit et une classification principale sur huit est correcte. »

« La présence de citations ne prouve pas que la réponse est fidèle. Une relecture de dix textes en a jugé un fidèle, quatre partiels et cinq non fidèles. Cette mesure documentaire limitée n’est pas une validation clinique. »

### Diapositive 5 — Essais live T18 et T19

« Sur la machine de référence sans GPU, une réponse à une question du corpus a pris 146,7 secondes et contenait des répétitions, des digressions et une source incomplète. La question hors corpus a obtenu une réponse inventée en 76,2 secondes. Une question ambiguë a obtenu une réponse en 69,7 secondes au lieu d’une demande de précision. Deux résumés ont renvoyé une réponse invalide, en 44,8 et 85 secondes. »

« T19 rapporte séparément des parcours d’interface lecteur et administrateur, ainsi que les essais automatisés d’orientation pour quatre urgences du cahier des charges. Ces contrôles datés ne remplacent pas les essais live de la répétition T20. »

### Diapositive 6 — Remise à zéro

« La remise à zéro est restreinte aux ressources T20. Nous arrêtons l’API et l’interface, relisons le nom de la base et les deux chemins de données, sauvegardons si l’état doit être conservé, puis recréons uniquement la base de démonstration et ses répertoires. Nous réappliquons les migrations, rechargeons les 14 documents, reconstruisons l’index et recréons les comptes fictifs. Le prévol confirme ensuite les prérequis. »

« Le script T18 de restauration remplace la base configurée et n’est pas une opération anodine de nettoyage. Nous ne l’exécutons jamais sur une base utilisateur. »

## Contrôles à consigner

| Contrôle du jour | Résultat |
|---|---|
| Commit et date de répétition | À renseigner |
| Prévol et health check | À exécuter sur la cible |
| Catalogue, recherche et ouverture d’un PDF | À exécuter sur la cible |
| Réponse sourcée et fidélité à la source | À exécuter sur la cible |
| Historique lecteur | À exécuter sur la cible |
| Résumé et classification | À exécuter sur la cible, noter statuts et délais |
| Refus d’urgence et de demande personnelle | À exécuter sur la cible |
| Dépôt, validation, indexation et retrait d’un PDF fictif | À exécuter sur la cible |
| Prévol après remise à zéro T20 | À exécuter sur la cible |

## Remise à zéro sûre

Le script scripts/restaurer.sh remplace les données de la base indiquée par le fichier local de configuration. Il ne doit pas être utilisé sur une base qui contient des données d’utilisateur. Pour la remise à zéro, arrêter API et interface, puis vérifier que DATABASE_URL nomme bien sante_t20_demo et que DOCUMENT_STORAGE_DIR et CHROMA_PERSIST_DIRECTORY pointent vers des chemins exclusivement T20. Sauvegarder d’abord si l’état doit être conservé.

Supprimer et recréer uniquement la base sante_t20_demo, puis vider ou recréer uniquement les répertoires dédiés T20. Réappliquer les migrations, recharger le corpus, reconstruire l’index, recréer les comptes, puis exécuter le prévol. Si un nom de base ou un chemin ne correspond pas aux valeurs attendues, arrêter sans supprimer. Ne pas utiliser docker compose down -v, DROP SCHEMA public CASCADE, une rotation de sauvegardes ou un effacement récursif d’un chemin non vérifié. L’installation idempotente T18 n’est pas une remise à zéro.

## Références

- docs/t16.md et data/evaluation/rapport_t16_20261223T104306Z.md
- docs/t17.md, docs/recette_t17/pytest_t17.txt et docs/recette_t17/bilan_anomalies.md
- docs/t18.md, docs/t18/essais_reels_t17.md et docs/t18/rapport_latence.md
- docs/guide_utilisateur.md, docs/guide_administrateur.md et docs/dossier_technique.md
- scripts/demo_t20.py
