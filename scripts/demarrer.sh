#!/usr/bin/env bash
# Démarre l'API FastAPI puis l'interface Streamlit sur la boucle locale (T18).
#
#   scripts/demarrer.sh            # API sur 127.0.0.1:8000, interface sur 127.0.0.1:8501
#   API_PORT=8001 UI_PORT=8502 scripts/demarrer.sh
#
# Ctrl+C arrête les deux services. Si une API répond déjà sur le port, elle est réutilisée.
set -Eeuo pipefail

RACINE="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
cd "$RACINE"
arret() { printf 'Erreur : %s\n' "$*" >&2; exit 1; }

API_PORT="${API_PORT:-8000}"
UI_PORT="${UI_PORT:-8501}"
PY="$RACINE/.venv/bin/python"
[[ -x "$PY" ]] || arret ".venv absent : lancer d'abord scripts/installer.sh."
CONFIG="$("$PY" scripts/lire_env.py --verifier)" || arret "compléter .env (voir docs/t18.md)."
eval "$CONFIG"
curl -fsS "$OLLAMA_BASE_URL/api/version" >/dev/null \
  || echo "Attention : Ollama ne répond pas sur $OLLAMA_BASE_URL ; les réponses et la recherche échoueront." >&2

port_occupe() { (exec 3<>"/dev/tcp/127.0.0.1/$1") 2>/dev/null; }
port_occupe "$UI_PORT" && arret "le port $UI_PORT de l'interface est déjà utilisé : arrêter ce service ou choisir UI_PORT=<port>."

API_URL="http://127.0.0.1:$API_PORT"
API_PID=""
arreter() { [[ -n "$API_PID" ]] && kill "$API_PID" 2>/dev/null && wait "$API_PID" 2>/dev/null; true; }
trap arreter EXIT
trap 'exit 130' INT TERM

if curl -fsS "$API_URL/api/v1/health" >/dev/null 2>&1; then
  echo "API déjà active sur $API_URL : réutilisée."
else
  "$PY" -m uvicorn backend.main:app --host 127.0.0.1 --port "$API_PORT" --no-access-log &
  API_PID=$!
  for _ in $(seq 1 60); do
    curl -fsS "$API_URL/api/v1/health" >/dev/null 2>&1 && break
    kill -0 "$API_PID" 2>/dev/null || arret "l'API s'est arrêtée au démarrage (voir les messages ci-dessus)."
    sleep 1
  done
  curl -fsS "$API_URL/api/v1/health" >/dev/null || arret "l'API ne répond pas sur $API_URL après 60 s."
  echo "API prête sur $API_URL"
fi

export ASSISTANT_API_BASE_URL="$API_URL"
# L'interface attend le modèle aussi longtemps que l'API : même réglage, lu dans .env.
export OLLAMA_TIMEOUT_SECONDS
echo "Interface : http://127.0.0.1:$UI_PORT (Ctrl+C pour tout arrêter)"
"$PY" -m streamlit run frontend/app.py --server.address 127.0.0.1 --server.port "$UI_PORT" \
  --server.headless true --browser.gatherUsageStats false
