#!/usr/bin/env bash
# Lance toute l'application avec Docker, en une commande (T21).
#
#   scripts/lancer_docker.sh --sauvegarde DOSSIER   # premier lancement, données prêtes
#   scripts/lancer_docker.sh --corpus DOSSIER       # premier lancement, indexation longue
#   scripts/lancer_docker.sh                        # lancements suivants
#   scripts/lancer_docker.sh --arreter              # arrête tout, garde les données
#
# Options : --gpu (carte NVIDIA), --port 8010 (8000 par défaut),
#           --image-publiee (télécharge l'image de main au lieu de la construire).
set -Eeuo pipefail
cd "$(dirname "${BASH_SOURCE[0]}")/.."
arret() { printf 'Erreur : %s\n' "$*" >&2; exit 1; }

FICHIERS=(-f docker-compose.app.yml)
PORT="" SAUVEGARDE="" CORPUS="" ARRETER=0 PUBLIEE=0
while [[ $# -gt 0 ]]; do
  case "$1" in
    --sauvegarde) SAUVEGARDE="${2:?--sauvegarde attend un dossier}"; shift 2 ;;
    --corpus) CORPUS="${2:?--corpus attend un dossier}"; shift 2 ;;
    --port) PORT="${2:?--port attend un nombre}"; shift 2 ;;
    --gpu) FICHIERS+=(-f docker-compose.gpu.yml); shift ;;
    --image-publiee) PUBLIEE=1; shift ;;
    --arreter) ARRETER=1; shift ;;
    -h|--help) sed -n '2,10p' "$0"; exit 0 ;;
    *) arret "option inconnue : $1" ;;
  esac
done
docker compose version >/dev/null 2>&1 || arret "Docker Compose est absent : installer Docker, puis relancer."
docker info >/dev/null 2>&1 || arret "Docker ne répond pas : le démarrer, puis relancer."

secret() { od -An -tx1 -N "$1" /dev/urandom | tr -d ' \n'; }
if [[ ! -f .env.docker ]]; then
  (umask 077; cat > .env.docker <<FIN
POSTGRES_PASSWORD=$(secret 16)
JWT_SECRET=$(secret 32)
DEMO_LECTEUR_EMAIL=lecteur@sante.test
DEMO_ADMIN_EMAIL=admin@sante.test
DEMO_MOT_DE_PASSE=sante-$((1000 + RANDOM % 9000))
FIN
  )
fi
COMPOSE=(docker compose --env-file .env.docker "${FICHIERS[@]}")
if [[ "$ARRETER" == 1 ]]; then exec "${COMPOSE[@]}" down; fi

[[ -z "$SAUVEGARDE" || -f "$SAUVEGARDE/SHA256SUMS" ]] || arret "$SAUVEGARDE n'est pas une sauvegarde complète."
[[ -z "$CORPUS" || -d "$CORPUS/definition-mesure" ]] || arret "$CORPUS n'est pas le dépôt du corpus."
[[ -z "$SAUVEGARDE" ]] || export SAUVEGARDE_DIR="$(cd "$SAUVEGARDE" && pwd)"
[[ -z "$CORPUS" ]] || export CORPUS_DIR="$(cd "$CORPUS" && pwd)"
export APP_PORT="${PORT:-8000}"

echo "Premier lancement : environ 6 Go à télécharger (images et modèles). Ensuite, quelques secondes."
if [[ "$PUBLIEE" == 1 ]]; then
  export APP_IMAGE=ghcr.io/pfa-customer-intelligence/health-assistant-rag:latest
  "${COMPOSE[@]}" pull application
  "${COMPOSE[@]}" up -d --no-build
else
  "${COMPOSE[@]}" up -d --build
fi
echo "Préparation de l'application…"
ADRESSE="http://127.0.0.1:$APP_PORT"
"${COMPOSE[@]}" logs -f --no-log-prefix application & SUIVI=$!
trap 'kill "$SUIVI" 2>/dev/null || true' EXIT
until curl -fsS "$ADRESSE/api/v1/health" >/dev/null 2>&1; do
  [[ "$("${COMPOSE[@]}" ps -a --format '{{.State}}' application)" != "exited" ]] \
    || arret "l'application s'est arrêtée (voir les messages ci-dessus)."
  sleep 3
done
printf '\nApplication prête : %s\n' "$ADRESSE"
printf 'Comptes : %s et %s\n' "$(sed -n 's/^DEMO_LECTEUR_EMAIL=//p' .env.docker)" "$(sed -n 's/^DEMO_ADMIN_EMAIL=//p' .env.docker)"
echo "Mot de passe : ligne DEMO_MOT_DE_PASSE du fichier .env.docker"
echo "Arrêter : scripts/lancer_docker.sh --arreter"
