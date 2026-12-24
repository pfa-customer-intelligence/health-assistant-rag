#!/usr/bin/env bash
# Démarre l'API FastAPI, qui sert aussi l'interface web, sur la boucle locale (T18, T20).
#
#   scripts/demarrer.sh                 # API et interface sur http://127.0.0.1:8000
#   API_PORT=8001 scripts/demarrer.sh
#
# Ctrl+C arrête le service. Si l'API répond déjà sur le port, son adresse est affichée.
set -Eeuo pipefail

RACINE="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
cd "$RACINE"
arret() { printf 'Erreur : %s\n' "$*" >&2; exit 1; }

API_PORT="${API_PORT:-8000}"
PY="$RACINE/.venv/bin/python"
[[ -x "$PY" ]] || arret ".venv absent : lancer d'abord scripts/installer.sh."
CONFIG="$("$PY" scripts/lire_env.py --verifier)" || arret "compléter .env (voir docs/t18.md)."
eval "$CONFIG"
curl -fsS "$OLLAMA_BASE_URL/api/version" >/dev/null \
  || echo "Attention : Ollama ne répond pas sur $OLLAMA_BASE_URL ; les réponses et la recherche échoueront." >&2

API_URL="http://127.0.0.1:$API_PORT"
if curl -fsS "$API_URL/api/v1/health" >/dev/null 2>&1; then
  echo "API déjà active. Interface : $API_URL"
  exit 0
fi

API_PID=""
arreter() { [[ -n "$API_PID" ]] && kill "$API_PID" 2>/dev/null && wait "$API_PID" 2>/dev/null; true; }
trap arreter EXIT
trap 'exit 130' INT TERM

"$PY" -m uvicorn backend.main:app --host 127.0.0.1 --port "$API_PORT" --no-access-log &
API_PID=$!
for _ in $(seq 1 60); do
  curl -fsS "$API_URL/api/v1/health" >/dev/null 2>&1 && break
  kill -0 "$API_PID" 2>/dev/null || arret "l'API s'est arrêtée au démarrage (voir les messages ci-dessus)."
  sleep 1
done
curl -fsS "$API_URL/api/v1/health" >/dev/null || arret "l'API ne répond pas sur $API_URL après 60 s."
echo "API prête. Interface : $API_URL (Ctrl+C pour arrêter)"
wait "$API_PID"
