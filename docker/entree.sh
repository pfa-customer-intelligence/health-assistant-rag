#!/usr/bin/env bash
# Démarrage du conteneur (T21) : base, modèles, données, comptes, puis API et interface.
# Au premier lancement, les données viennent de /sauvegarde (rapide) ou de /corpus (indexation longue).
set -Eeuo pipefail
cd /app
umask 077
etape() { printf '\n==> %s\n' "$*"; }
arret() { printf 'Erreur : %s\n' "$*" >&2; exit 1; }

PY=.venv/bin/python
# Les scripts existants lisent .env : il est recréé à chaque démarrage, dans le conteneur seulement.
{
  for nom in DATABASE_URL JWT_SECRET JWT_EXPIRE_MINUTES OLLAMA_BASE_URL OLLAMA_MODEL OLLAMA_TIMEOUT_SECONDS \
    EMBEDDING_MODEL CHROMA_PERSIST_DIRECTORY DOCUMENT_STORAGE_DIR HISTORY_RETENTION_DAYS ASSISTANT_API_BASE_URL; do
    printf '%s=%s\n' "$nom" "${!nom:-}"
  done
} > .env

etape "Modèles"
for _ in $(seq 1 60); do curl -fsS "$OLLAMA_BASE_URL/api/version" >/dev/null 2>&1 && break; sleep 1; done
curl -fsS "$OLLAMA_BASE_URL/api/version" >/dev/null || arret "Ollama ne répond pas."
for modele in "$OLLAMA_MODEL" "$EMBEDDING_MODEL"; do
  if curl -fsS "$OLLAMA_BASE_URL/api/show" -d "{\"model\":\"$modele\"}" >/dev/null 2>&1; then
    echo "$modele : déjà présent."
  else
    echo "$modele : téléchargement, une seule fois (environ 1 Go)…"
    curl -fsS "$OLLAMA_BASE_URL/api/pull" -d "{\"model\":\"$modele\",\"stream\":false}" | grep -q '"status":"success"' \
      || arret "téléchargement de $modele impossible : vérifier la connexion, puis relancer."
  fi
done

etape "Base de données"
"$PY" -m alembic upgrade head
documents="$("$PY" - <<'PYEOF'
from sqlalchemy import text
from backend.models.session import make_session_factory
with make_session_factory()() as session:
    print(session.execute(text("SELECT count(*) FROM documents")).scalar_one())
PYEOF
)"

etape "Documents"
if [[ "$documents" != 0 ]]; then
  echo "$documents documents déjà présents."
elif [[ -f /sauvegarde/SHA256SUMS ]]; then
  scripts/restaurer.sh /sauvegarde --confirmer
  "$PY" -m alembic upgrade head
elif [[ -d /corpus/definition-mesure ]]; then
  echo "Indexation du corpus : près d'une heure sans carte graphique, une seule fois."
  "$PY" -m ai_service.indexing.charger_corpus_dev --corpus-dir /corpus --base-locale-de-test
fi
# Reprend aussi une indexation interrompue ; ne fait rien si l'index est à jour.
"$PY" -m ai_service.indexing

etape "Comptes"
"$PY" scripts/comptes_demo.py

etape "Application"
exec "$PY" -m uvicorn backend.main:app --host 0.0.0.0 --port 8000 --no-access-log
