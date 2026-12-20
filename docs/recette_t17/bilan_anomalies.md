# Bilan des anomalies ? T17

## A1 ? Tests search/auth renvoient 500 au lieu de 422/503/200 sans DB locale

- **Severite**: Mineure (environnement de test) / a confirmer en CI.
- **Constat**: lors de l'execution locale du 2026-12-20, 4 tests echouent: 
  - `tests/test_t11_auth.py::AuthRoutesTests::test_answer_is_reachable_for_an_authenticated_user`
  - `tests/test_t11_auth.py::AuthRoutesTests::test_search_is_reachable_for_an_authenticated_user`
  - `tests/test_t07_search.py::test_search_api_validation_and_empty_index`
  - `tests/test_t07_search.py::test_search_api_rejects_remote_embedding_server`
- **Symptome**: reponse HTTP 500 `internal_error` au lieu du statut attendu.
- **Cause probable**: la dependance `get_search_session` (ou autre dependance DB) est resolue avant le chemin attendu; en environnement sans PostgreSQL configure, cela provoque une exception non mappee. Les tests T15/T14 qui surchargent `get_search_session` passent.
- **Impact**: pas de contournement securite observe; les controles metier testes ailleurs passent. Impact principal: robustesse des tests/environnements sans DB.
- **Action recommandee**: verifier dans la CI (avec env DB de test) si ces tests passent; sinon rendre la dependance DB lazy ou surcharger la session dans ces tests / mapper proprement l'erreur DB en 503.
- **Statut**: Ouverte (non bloquante pour la recette securite, a confirmer par responsable backend/CI).

## A2 ? Validation live T1-T9 incomplete dans cet environnement

- **Severite**: Bloquante pour cloture "live" complete, non bloquante pour livraison du dossier de recette.
- **Constat**: pas de PostgreSQL/Chroma/Ollama/index corpus valide configures dans l'environnement d'execution.
- **Impact**: les cas T1/T4 ne sont pas valides semantiquement en bout en bout avec modele reel.
- **Action recommandee**: executer la recette live sur machine cible (T18) avec corpus valide indexe et Ollama actif; joindre captures/preuves.
- **Statut**: Ouverte (depend T18 / environnement cible).
