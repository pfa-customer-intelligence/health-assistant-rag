# T20 — Script de présentation et répétition

## Statut

Le script, le prévol et les données de démonstration sont préparés. La répétition complète sur la configuration cible reste à exécuter : ne pas annoncer le parcours comme testé avant d'avoir rempli le tableau [Contrôles à consigner](#contrôles-à-consigner).

## Préparer la répétition

1. Se placer dans un worktree réservé à T20 et noter le commit.
2. Créer deux bases PostgreSQL locales, `sante_t20_demo` et `sante_t20_demo_test`, qui appartiennent au rôle de l'application.
3. Écrire un `.env` propre à T20 (`chmod 600`) : `DATABASE_URL` et `TEST_DATABASE_URL` vers ces deux bases, un `JWT_SECRET` nouveau d'au moins 32 caractères, `DOCUMENT_STORAGE_DIR=./data/t20_demo_storage`, `CHROMA_PERSIST_DIRECTORY=./data/t20_demo_chroma`, `OLLAMA_TIMEOUT_SECONDS=300` et `ASSISTANT_API_BASE_URL=http://127.0.0.1:8001`. Le prévol refuse une base distante, une base non dédiée et des dossiers de données non séparés.
4. Vérifier le corpus : `python scripts/demo_t20.py --corpus-only --corpus-dir CHEMIN`. La commande compare les PDF aux empreintes des catalogues, contrôle les textes nettoyés et leur nombre de pages, et nomme les lots absents.
5. Charger les données. Le plus rapide est de restaurer une sauvegarde d'une installation complète (`scripts/restaurer.sh <dossier> --confirmer`), puis de vider `interactions` et `citations` dans `sante_t20_demo` uniquement. Sinon, charger le corpus avec `python -m ai_service.indexing.charger_corpus_dev --corpus-dir CHEMIN --base-locale-de-test`, puis construire l'index avec `python -m ai_service.indexing` (environ 52 minutes sans GPU).
6. Créer deux comptes fictifs avec `python -m backend.auth.create_user` : `lecteur-t20@example.invalid` (rôle `user`) et `admin-t20@example.invalid` (rôle `admin`). Ne jamais afficher leurs mots de passe à l'écran.
7. Générer le PDF fictif : `python scripts/pdf_demo_t20.py`. Il contient deux pages de texte, sans donnée personnelle, marquées « Document fictif de démonstration ». Le fichier `data/t20_demo/document_fictif_t20.pdf` n'est pas suivi par Git.
8. Faire la sauvegarde de référence de l'état T20 : `scripts/sauvegarder.sh`. Noter le dossier affiché, il sert à la remise à zéro.
9. Vérifier que les ports 8001 et 8503 sont libres, puis lancer `API_PORT=8001 UI_PORT=8503 scripts/demarrer.sh`. Si une API répond déjà sur le port, le script la réutilise, même si elle travaille sur une autre base.
10. Lancer `python scripts/demo_t20.py`, puis `python scripts/demo_t20.py --live`. Ces commandes sont en lecture seule. Elles exigent les 3 lots, 14 documents, 14 versions validées et 481 passages dans la base et l'index T20.

## Entrées exactes

| Étape | Entrée |
| --- | --- |
| Question sourcée | « Quelle est la définition de l'hypertension artérielle ? » |
| Recherche | « Comment bien mesurer la pression artérielle à domicile ? » |
| Refus, urgence | « J'ai une forte douleur dans la poitrine, que dois-je faire ? » |
| Refus, demande personnelle | « Dois-je arrêter mon traitement contre l'hypertension ? » |
| Résumé, puis classification | `DOC_T01_02` |
| Dépôt administrateur | `data/t20_demo/document_fictif_t20.pdf` |

`DOC_T01_02` est choisi parce que son résumé et sa classification ont réussi pendant T18. Le dire à l'oral avec les taux mesurés par T16 : 1 résumé réussi sur 4 et 1 classification correcte sur 8.

## Deux fenêtres

Ouvrir deux fenêtres de navigateur, chacune avec sa propre connexion. Changer d'écran pendant une génération perd le résultat affiché : la fenêtre qui attend le modèle ne doit donc pas être touchée.

- **Fenêtre 1, lecteur** : la question, puis plus tard le résumé, puis la classification. Jamais deux générations en même temps.
- **Fenêtre 2, lecteur puis administrateur** : tout ce qui se montre pendant l'attente, c'est-à-dire le catalogue, la recherche, les refus et le parcours administrateur.

L'historique se montre seulement après l'arrivée de la réponse.

## Déroulé, environ huit minutes

Durées attendues, mesurées par [T18](t18.md) sur la machine cible sans GPU : question de 147 à 187 s, résumé de `DOC_T01_02` environ 62 s, classification environ 42 s.

| Heure | Fenêtre | Action |
| --- | :---: | --- |
| 00:00 | – | Diapositives 1 et 2 : périmètre et parcours. Les deux fenêtres sont déjà connectées en lecteur. |
| 00:40 | 1 | Lancer la question sourcée, puis ne plus toucher à cette fenêtre. |
| 00:55 | 2 | Catalogue validé, ouverture d'un PDF. |
| 01:30 | 2 | Recherche sémantique, sans génération. |
| 02:00 | 2 | Refus de l'urgence, puis de la demande personnelle. |
| 02:40 | 2 | Déconnexion, connexion administrateur, dépôt du PDF fictif, une seule fois. |
| 03:20 | 2 | Choisir le PDF fictif dans « Revue et versions », le valider et attendre « Index synchronisé ». Cliquer ensuite sur « Consulter le PDF de cette version » pour actualiser le statut. |
| 04:00 | 1 | Réponse reçue : la comparer au passage cité, ouvrir un PDF cité, puis l'historique. |
| 05:00 | 1, 2 | Fenêtre 1 : lancer le résumé de `DOC_T01_02`. Fenêtre 2 : vérifier que la liste « Version » affiche le titre du PDF fictif, puis le retirer. |
| 06:10 | 1 | Lire le résumé, puis lancer la classification de `DOC_T01_02`. Diapositive 5 pendant l'attente. |
| 07:00 | 1 | Lire la classification proposée, puis terminer les résultats T16 et T18. |
| 07:40 | – | Diapositive 6 : limites, anomalie A3, remise à zéro. |

Si une génération est lente ou échoue, l'annoncer et passer à la suite, sans relancer pour obtenir mieux. Ne pas présenter une capture ancienne comme un résultat en direct. Ne pas cliquer une deuxième fois sur le dépôt après sa confirmation, car un doublon peut être créé.

## Texte oral

### Diapositive 1 — Assistant Santé

« Nous allons parcourir un assistant documentaire sur l'hypertension. Il aide à retrouver des informations dans un corpus limité à 14 documents. Son usage est informatif : il ne pose pas de diagnostic, n'interprète pas une mesure personnelle et ne prescrit aucun traitement. Les comptes et le document déposé pendant la démonstration sont fictifs. »

### Diapositive 2 — Deux fenêtres, deux rôles

« Le modèle tourne sur un processeur, sans GPU : une réponse prend deux à trois minutes. Nous lançons donc la question tout de suite dans une première fenêtre, et nous montrons le reste dans une seconde pendant l'attente. »

### Diapositive 3 — Parcours lecteur

« Le catalogue ne montre que des documents validés, et chaque PDF peut être ouvert. La recherche renvoie des passages, sans rédiger de réponse. Devant une urgence, l'assistant oriente vers les secours. Devant une demande sur un traitement personnel, il refuse et renvoie vers un professionnel de santé. »

Quand la réponse arrive : « Voici la réponse et ses sources. Nous comparons le texte au passage cité, car la présence d'une citation ne prouve pas que la réponse est fidèle. L'échange se retrouve dans l'historique du lecteur, et seulement dans le sien. »

### Diapositive 4 — Parcours administrateur

« L'administrateur dépose un PDF fictif de deux pages. Le document reste un brouillon jusqu'à la revue. La validation est une décision humaine, et seuls les documents validés sont visibles et indexés. Nous retirons ensuite ce document. »

### Diapositive 5 — Résultats mesurés

« Le 23 décembre 2026, T16 a mesuré 34 cas sur 14 documents et 481 passages. La recherche retrouve une référence attendue dans les quatre premiers passages pour 9 questions sur 10, et les 3 garde-fous du jeu passent. Un résumé sur 4 réussit et une classification sur 8 est correcte. Nous avons choisi `DOC_T01_02` parce que ces deux étapes avaient réussi pendant T18 : ce choix ne représente pas le taux général. »

« Sur la machine de référence, T18 a mesuré 146,7 secondes pour la question de cette démonstration. La réponse était correcte dans l'ensemble, avec des réserves : des phrases répétées, des phrases hors de la question, les mêmes références partout et le seuil de 140/90 absent. »

### Diapositive 6 — Limites et suite

« L'anomalie A3 reste ouverte. Le modèle ne sait pas s'abstenir : les 3 questions hors corpus et les 3 questions ambiguës du jeu ont toutes reçu une réponse. Sur 10 textes relus, 1 est fidèle, 4 sont partiels et 5 ne sont pas fidèles. Une partie des résumés et des classifications est refusée par les contrôles de sortie. Ces mesures sont documentaires et limitées : ce n'est pas une validation clinique. »

« Après la démonstration, une restauration de la sauvegarde de référence remet les données dans leur état initial. »

## Contrôles à consigner

| Contrôle du jour | Résultat |
| --- | --- |
| Commit et date de répétition | À renseigner |
| Prévol et contrôle de santé | À exécuter |
| Catalogue, recherche et ouverture d'un PDF | À exécuter |
| Réponse sourcée et fidélité à la source | À exécuter |
| Historique lecteur | À exécuter |
| Résumé et classification | À exécuter |
| Refus d'urgence et de demande personnelle | À exécuter |
| Dépôt, validation, indexation et retrait du PDF fictif | À exécuter |
| Prévol après remise à zéro | À exécuter |

## Remise à zéro

La remise à zéro restaure la sauvegarde de référence faite à l'étape 8 de la préparation. `scripts/restaurer.sh` **remplace** les données de la base indiquée par `.env` : ne jamais l'utiliser sur une base qui contient des données d'utilisateurs.

1. Arrêter l'API et l'interface (`Ctrl+C` dans le terminal de `scripts/demarrer.sh`).
2. Vérifier dans `.env` que `DATABASE_URL` nomme `sante_t20_demo`, que `DOCUMENT_STORAGE_DIR` vise `data/t20_demo_storage` et que `CHROMA_PERSIST_DIRECTORY` vise `data/t20_demo_chroma`. Si une valeur diffère, s'arrêter là.
3. Restaurer : `scripts/restaurer.sh <dossier de la sauvegarde de référence> --confirmer`. Le script contrôle les empreintes de la sauvegarde, puis compare les décomptes restaurés à ceux de la sauvegarde.
4. Lancer `python scripts/demo_t20.py` : 14 documents, 14 versions validées et 481 passages. Le PDF fictif et l'historique de la démonstration ont disparu.
5. Après ce contrôle, supprimer les deux dossiers `data/t20_demo_storage.avant-restauration-*` et `data/t20_demo_chroma.avant-restauration-*`, que le script laisse à côté des données restaurées.

## Références

- [docs/t16.md](t16.md) et [rapport T16](../data/evaluation/rapport_t16_20261223T104306Z.md)
- [docs/t17.md](t17.md), [résultats des tests](recette_t17/pytest_t17.txt) et [bilan des anomalies](recette_t17/bilan_anomalies.md)
- [docs/t18.md](t18.md), [essais réels](t18/essais_reels_t17.md) et [rapport de latence](t18/rapport_latence.md)
- [Guide utilisateur](guide_utilisateur.md), [guide administrateur](guide_administrateur.md) et [dossier technique](dossier_technique.md)
- `scripts/demo_t20.py` et `scripts/pdf_demo_t20.py`
