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
- **Statut** : Ouverte (dépend de T18 / environnement cible, conformément à la dépendance du ticket #17).
