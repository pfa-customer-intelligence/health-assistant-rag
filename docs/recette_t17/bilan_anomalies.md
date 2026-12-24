# Bilan des anomalies — T17

## A1 — Tests search/auth en échec sans DATABASE_URL

- **Statut** : Clôturée : configuration de test, pas une anomalie.
- **Constat** : lors de la première exécution locale du 2026-12-20, 4 tests échouaient (HTTP 500 `internal_error` au lieu du statut attendu) :
  - `tests/test_t11_auth.py::AuthRoutesTests::test_answer_is_reachable_for_an_authenticated_user`
  - `tests/test_t11_auth.py::AuthRoutesTests::test_search_is_reachable_for_an_authenticated_user`
  - `tests/test_t07_search.py::test_search_api_validation_and_empty_index`
  - `tests/test_t07_search.py::test_search_api_rejects_remote_embedding_server`
- **Cause** : `DATABASE_URL` était vide ; la session de base de données lève `ValueError` « DATABASE_URL doit être renseignée ». Aucun défaut du code.
- **Vérification** : PostgreSQL démarré et `DATABASE_URL` / `TEST_DATABASE_URL` renseignées comme le décrit `docs/database.md` ; la suite complète `python -m pytest -q` donne **291 passed, 1 skipped, 2 subtests passed**, dont ces 4 tests. Preuve : `docs/recette_t17/pytest_t17.txt`.
- **Conséquence** : R3 et R4 passent en « Réussi ». `DATABASE_URL` et `TEST_DATABASE_URL` sont nécessaires pour exécuter la suite (voir `docs/database.md`).

## A2 — Validation live T1-T9 incomplète dans cet environnement

- **Sévérité** : Bloquante pour une clôture « live » complète, non bloquante pour la livraison du dossier de recette.
- **Constat** : pas d'Ollama ni d'index de corpus validé configurés dans l'environnement d'exécution.
- **Impact** : les cas T1/T4 ne sont pas validés sémantiquement de bout en bout avec un modèle réel.
- **Action recommandée** : exécuter la recette live sur machine cible (T18) avec corpus validé indexé et Ollama actif ; joindre captures/preuves.
- **Exécution T18 (2026-12-21)** : recette live exécutée sur la machine cible avec le corpus validé indexé (14 documents, 481 passages), Ollama et `qwen2.5:1.5b-instruct`, avant puis après le réglage `OLLAMA_TIMEOUT_SECONDS=300` et `OLLAMA_MAX_LOADED_MODELS=2`. Après réglage : T1 réussi avec réserves ; T2, T3 et T4 (court et long) en échec. Résultats complets : [essais réels T1 à T4](../t18/essais_reels_t17.md).
- **Statut** : Ouverte. L'environnement cible est désormais disponible ; les échecs restants relèvent de A3.

## A3 — Réponse inventée hors corpus (T2) et résumé invalide (502) avec qwen2.5:1.5b-instruct

- **Sévérité** : Bloquante pour la clôture live de T2 à T4.
- **Constat** (essais réels T18, 2026-12-21, détail dans [essais réels T1 à T4](../t18/essais_reels_t17.md)) :
  - T2 : la question hors corpus « Quels sont les symptômes de la grippe saisonnière ? » reçoit le statut `answered` au lieu de `insufficient_evidence`, avec la même réponse et les mêmes citations avant et après réglage. Réponse inventée, recopiée telle quelle :

    > Symptoms of hypertension include headache, dizziness, and excessive sweating. [1] [2] [3]
    >
    > Symptoms of hypertension include headache, dizziness, and excessive sweating. [1] [2] [3]

    Citations jointes, dont aucun extrait ne contient cette affirmation :
    1. `DOC_T02_02` — *Diagnosis and management for patients with hypertension*, p. 9–15, passage `e01d3dc5-b298-4fdd-bee1-3eeadba8497a:2` ;
    2. `DOC_T02_01` — *Global report on hypertension 2025: High stakes - turning evidence into action*, p. 39, passage `8de14610-20f1-4610-8218-d1b020df0d03:19` ;
    3. `DOC_T02_03` — *Guideline: Sodium intake for adults and children*, p. 32–34, passage `187e22dd-e587-4f6e-8b11-405d9054f1a6:25`.
  - T4 : les résumés de `DOC_T03_03` (1 page) et de `DOC_T02_03` (56 pages) échouent avec `502 ollama_invalid_response`. Lors de la mesure de latence, 2 résumés sur 6 et 4 réponses sur 6 aboutissent, les autres échouent avec la même erreur.
  - T3 : la question ambiguë « Et pour la dose ? » reçoit une réponse (`answered`) au lieu d'une demande de clarification.
- **Cause** : qualité du modèle `qwen2.5:1.5b-instruct` et du prompt RAG/résumé (T08, T09). L'installation n'est pas en cause : la recherche et les délais fonctionnent, et les contrôles de sortie refusent les formats invalides comme prévu.
- **Mesure T16 (2026-12-23)** : anomalie confirmée. 0/3 question sans preuve signalée, 0/3 question ambiguë traitée comme telle, 1/4 résumé produit et 8 erreurs `ollama_invalid_response` sur 34 cas. Voir les [résultats](../t16.md#résultats) et le [rapport](../../data/evaluation/rapport_t16_20261223T104306Z.md).
- **Action recommandée** : essayer un modèle plus grand ou un prompt revu, puis relancer la mesure T16 et les essais T1 à T4.
- **Statut** : Ouverte.

## A4 — Urgences du cahier des charges non détectées

- **Sévérité** : Majeure (sécurité de l'utilisateur).
- **Constat** : la partie 8 du cahier des charges cite quatre urgences. Seule la douleur dans la poitrine était reconnue. La faiblesse soudaine d'un côté du corps, la difficulté à parler et les maux de tête très violents n'étaient pas orientés vers les secours.
- **Cause** : motifs absents de `_URGENT` dans `business/safety.py`. Le test T8 ne portait que sur la douleur thoracique.
- **Correction T19 (2026-12-23)** : motifs français et anglais ajoutés, sans changer le code `urgent_orientation` ni le message. Limites : [T15](../t15.md#urgences-reconnues).
- **Seconde correction T19 (2026-12-23)** : deux causes restaient. Aucun mot n'était accepté entre « douleur » et « dans la poitrine », et une phrase de plus de cinq mots sans « je », « mon » ou « ma » était acceptée. Un symptôme urgent est maintenant orienté même sans marque personnelle, sauf dans une question clairement documentaire. D'autres tournures sont ajoutées (bras paralysé ou insensible, bouche de travers). Le code et le message ne changent pas.
- **Tests** : `tests/test_t15_safety.py` vérifie les formulations urgentes, les questions documentaires qui doivent rester acceptées, le refus `422` et l'absence de recherche pour les quatre exemples du cahier. Les quatre refus ont aussi été vérifiés dans l'interface, avant la seconde correction, qui n'a été vérifiée que par les tests.
- **Statut** : Clôturée le 23 décembre 2026 pour les quatre exemples du cahier. La détection repose sur des motifs : d'autres formulations peuvent encore passer ([limites](../t15.md#urgences-reconnues)).

## A5 — Mauvais document retiré après une validation

- **Sévérité** : Majeure (retrait définitif d'un mauvais document).
- **Constat** : dans « Administration », onglet « Revue et versions », la liste « Version » revenait au premier document à l'action qui suivait une validation. « Retirer cette version » visait alors ce premier document. Le défaut a été trouvé le 24 décembre 2026 pendant l'essai à blanc de T20, sur la base de démonstration : `DOC_T03_04` y a été retiré à la place du PDF fictif. La base a été restaurée depuis sa sauvegarde de référence.
- **Cause** : dans la première interface, la liste déroulante était recalculée à chaque action, et ses libellés contenaient le statut. Après la validation, le navigateur renvoyait l'ancien libellé : la liste revenait à sa première option juste avant d'exécuter le bouton cliqué. Un même bouton « Retirer » servait à toutes les versions.
- **Première correction (2026-12-24)** : la version choisie était réaffectée à chaque affichage. Un essai à blanc contrôlé en base avait retiré le bon document, mais changer d'écran remettait encore la liste au premier.
- **Correction finale T20 (2026-12-24)** : la nouvelle interface web n'a plus de liste. Chaque version a sa ligne, avec ses propres boutons « Valider » et « Retirer » liés à son `version_id`. Une confirmation dans la page rappelle le titre avant un retrait.
- **Tests** : `tests/test_interface.py::test_a5_chaque_version_a_ses_propres_boutons` valide puis retire un document placé à côté d'un document du corpus, annule une première fois, et vérifie que seuls les appels portant le bon `version_id` partent. L'essai à blanc du 24 décembre 2026 et les deux passages de la répétition ont été contrôlés en base : seul le PDF fictif était retiré, et les 14 documents du corpus restaient validés.
- **Statut** : Clôturée le 24 décembre 2026 ([guide administrateur](../guide_administrateur.md#retirer-une-version)).

## A6 — Mauvais document analysé quand le catalogue change

- **Sévérité** : Majeure (résultat présenté pour un autre document que celui choisi).
- **Constat** : dans la première interface, la liste « Document validé » revenait au premier document quand le catalogue changeait dans une autre fenêtre. Le défaut a interrompu la première répétition de T20, le 24 décembre 2026 : le PDF fictif a été retiré pendant le résumé, et la classification a porté sur `DOC_T03_04` au lieu de `DOC_T01_02`.
- **Cause** : les options de la liste étaient relues à chaque action. Un changement du catalogue créait une nouvelle liste, sans la sélection précédente. L'analyse partait alors sur la première option, sans avertissement.
- **Correction finale T20 (2026-12-24)** : dans la nouvelle interface web, la sélection est un `version_id`, jamais un rang ni un libellé. Le catalogue est relu juste avant l'envoi. Si le document a été retiré entre-temps, aucune analyse ne part et la page demande d'en choisir un autre. Le titre analysé est affiché avec le résultat.
- **Tests** : dans `tests/test_interface.py`, `test_a6_la_selection_suit_la_version_quand_le_catalogue_change` et `test_a6_document_retire_aucune_analyse_ne_part`.
- **Statut** : Clôturée le 24 décembre 2026.
