#!/usr/bin/env bash
# Installation reproductible T18 : environnement Python, configuration, PostgreSQL,
# migrations, modèles Ollama, chargement du corpus validé et index ChromaDB.
#
#   scripts/installer.sh [--corpus-dir CHEMIN] [--postgres local|compose] [--sans-corpus]
#
# Idempotent : une seconde exécution ne réinstalle, ne redépose et ne réindexe rien.
set -Eeuo pipefail

RACINE="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
cd "$RACINE"

etape() { printf '\n==> %s\n' "$*"; }
arret() { printf 'Erreur : %s\n' "$*" >&2; exit 1; }
trap 'arret "échec à la ligne $LINENO (commande : $BASH_COMMAND)."' ERR

CORPUS_DIR="${CORPUS_DIR:-$RACINE/../corpus}"
MODE_POSTGRES="auto"
AVEC_CORPUS=1
while [[ $# -gt 0 ]]; do
  case "$1" in
    --corpus-dir) CORPUS_DIR="${2:?--corpus-dir attend un chemin}"; shift 2 ;;
    --postgres) MODE_POSTGRES="${2:?--postgres attend local ou compose}"; shift 2 ;;
    --sans-corpus) AVEC_CORPUS=0; shift ;;
    -h|--help) sed -n '2,7p' "$0"; exit 0 ;;
    *) arret "option inconnue : $1" ;;
  esac
done
[[ "$MODE_POSTGRES" =~ ^(auto|local|compose)$ ]] || arret "--postgres accepte local ou compose."

etape "Python"
command -v python3 >/dev/null || arret "python3 est introuvable (Python 3.11 ou ultérieur requis)."
python3 -c 'import sys; sys.exit(sys.version_info < (3, 11))' \
  || arret "Python 3.11 ou ultérieur requis ($(python3 --version) trouvé)."
if [[ ! -x .venv/bin/python ]]; then
  python3 -m venv .venv || arret "création de .venv impossible (installer python3-venv)."
fi
PY="$RACINE/.venv/bin/python"
"$PY" -m pip install --quiet --upgrade pip
"$PY" -m pip install --quiet -r requirements.txt -r backend/requirements.txt
"$PY" --version

etape "Configuration .env"
if [[ ! -f .env ]]; then
  cp .env.example .env
  chmod 600 .env
  arret ".env créé depuis .env.example : renseigner DATABASE_URL, JWT_SECRET et POSTGRES_PASSWORD, puis relancer."
fi
CONFIG="$("$PY" scripts/lire_env.py --verifier)" || arret "compléter .env (voir docs/t18.md)."
eval "$CONFIG"
echo "Configuration complète (secrets non affichés)."

base_joignable() {
  "$PY" - <<'PYEOF' >/dev/null 2>&1
from sqlalchemy import create_engine, text
from backend.models.session import database_url
with create_engine(database_url()).connect() as connexion:
    connexion.execute(text("SELECT 1"))
PYEOF
}

etape "PostgreSQL"
if [[ "$MODE_POSTGRES" == "auto" ]]; then
  if base_joignable; then MODE_POSTGRES="local"; else MODE_POSTGRES="compose"; fi
fi
if [[ "$MODE_POSTGRES" == "compose" ]]; then
  command -v docker >/dev/null || arret "PostgreSQL injoignable et Docker absent : installer PostgreSQL 16 (docs/database.md)."
  [[ -n "${POSTGRES_PASSWORD:-}" ]] || arret "POSTGRES_PASSWORD est vide dans .env (requis par Compose)."
  docker compose up -d postgres
  for _ in $(seq 1 30); do base_joignable && break; sleep 2; done
fi
base_joignable || arret "PostgreSQL ne répond pas pour DATABASE_URL (service démarré ? rôle et base créés ? voir docs/database.md)."
echo "PostgreSQL joignable ($MODE_POSTGRES)."

etape "Migrations Alembic"
"$PY" -m alembic upgrade head
"$PY" -m alembic current

etape "Ollama"
command -v ollama >/dev/null || arret "Ollama est absent : l'installer depuis https://ollama.com/download puis relancer."
curl -fsS "$OLLAMA_BASE_URL/api/version" >/dev/null \
  || arret "Ollama ne répond pas sur $OLLAMA_BASE_URL (lancer « ollama serve » ou le service ollama)."
MODELES="$(curl -fsS "$OLLAMA_BASE_URL/api/tags")"
for modele in "$OLLAMA_MODEL" "$EMBEDDING_MODEL"; do
  [[ "$modele" == "hash" ]] && continue
  if "$PY" -c 'import json, sys; noms = {m["name"] for m in json.loads(sys.argv[1])["models"]}; m = sys.argv[2]; sys.exit(not (m in noms or m + ":latest" in noms))' "$MODELES" "$modele"; then
    echo "$modele : déjà présent."
  else
    ollama pull "$modele"
  fi
done

if [[ "$AVEC_CORPUS" == 1 ]]; then
  etape "Corpus validé"
  [[ -d "$CORPUS_DIR" ]] || arret "corpus introuvable dans $CORPUS_DIR : git clone https://github.com/pfa-customer-intelligence/health-assistant-corpus.git $CORPUS_DIR, ou --corpus-dir CHEMIN."
  "$PY" -m ai_service.indexing.charger_corpus_dev --corpus-dir "$CORPUS_DIR" --base-locale-de-test

  etape "Indexation ChromaDB"
  "$PY" -m ai_service.indexing
fi

etape "Installation terminée"
echo "Créer un compte si besoin : .venv/bin/python -m backend.auth.create_user --email <email> --role admin"
echo "Démarrer : scripts/demarrer.sh"
