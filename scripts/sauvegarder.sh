#!/usr/bin/env bash
# Sauvegarde T18 : base PostgreSQL (pg_dump, format custom), fichiers déposés
# (DOCUMENT_STORAGE_DIR) et index ChromaDB (CHROMA_PERSIST_DIRECTORY), dans un dossier
# horodaté hors du dépôt Git, avec empreintes SHA-256 et décomptes de contrôle.
#
#   scripts/sauvegarder.sh [--destination RACINE] [--rotation]
#
# RACINE par défaut : $SAUVEGARDE_DIR, sinon ~/sauvegardes/health-assistant-rag.
# Placer RACINE sur un volume chiffré (LUKS, BitLocker) : voir docs/t15.md et docs/t18.md.
# --rotation supprime ensuite les sauvegardes de RACINE plus anciennes que
# HISTORY_RETENTION_DAYS jours, pour aligner leur rétention sur celle de l'historique.
set -Eeuo pipefail

RACINE_DEPOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
cd "$RACINE_DEPOT"
arret() { printf 'Erreur : %s\n' "$*" >&2; exit 1; }
trap 'arret "échec à la ligne $LINENO (commande : $BASH_COMMAND)."' ERR
umask 077

DESTINATION="${SAUVEGARDE_DIR:-$HOME/sauvegardes/health-assistant-rag}"
ROTATION=0
while [[ $# -gt 0 ]]; do
  case "$1" in
    --destination) DESTINATION="${2:?--destination attend un chemin}"; shift 2 ;;
    --rotation) ROTATION=1; shift ;;
    -h|--help) sed -n '2,11p' "$0"; exit 0 ;;
    *) arret "option inconnue : $1" ;;
  esac
done

PY="$RACINE_DEPOT/.venv/bin/python"
[[ -x "$PY" ]] || arret ".venv absent : lancer d'abord scripts/installer.sh."
command -v pg_dump >/dev/null || arret "pg_dump est introuvable (paquet postgresql-client-16)."
CONFIG="$("$PY" scripts/lire_env.py --verifier)" || arret "compléter .env."
eval "$CONFIG"

DESTINATION="$(realpath -m "$DESTINATION")"
case "$DESTINATION/" in
  "$(pwd -P)/"*) arret "la destination $DESTINATION est dans le dépôt Git : choisir un dossier hors du dépôt." ;;
esac
mkdir -p "$DESTINATION"

STOCKAGE="$(realpath -m "$DOCUMENT_STORAGE_DIR")"
CHROMA="$(realpath -m "$CHROMA_PERSIST_DIRECTORY")"
[[ -d "$STOCKAGE" ]] || arret "DOCUMENT_STORAGE_DIR ($STOCKAGE) n'existe pas."
[[ -d "$CHROMA" ]] || arret "CHROMA_PERSIST_DIRECTORY ($CHROMA) n'existe pas."

HORODATAGE="$(date +%Y%m%d-%H%M%S)"
DOSSIER="$DESTINATION/$HORODATAGE"
[[ ! -e "$DOSSIER" ]] || arret "$DOSSIER existe déjà."
mkdir "$DOSSIER.partiel"
trap 'rm -rf "$DOSSIER.partiel"; arret "échec à la ligne $LINENO (commande : $BASH_COMMAND) ; sauvegarde incomplète supprimée."' ERR

echo "Décomptes de contrôle…"
"$PY" scripts/etat_donnees.py > "$DOSSIER.partiel/etat.json"
echo "Base PostgreSQL $PGDATABASE…"
pg_dump --format=custom --no-owner --no-privileges --file "$DOSSIER.partiel/base.dump"
echo "Fichiers déposés…"
tar -C "$STOCKAGE" -czf "$DOSSIER.partiel/stockage.tar.gz" .
echo "Index ChromaDB…"
tar -C "$CHROMA" -czf "$DOSSIER.partiel/chroma.tar.gz" .
{
  echo "date=$(date --iso-8601=seconds)"
  echo "commit=$(git rev-parse --short HEAD 2>/dev/null || echo inconnu)"
  echo "base=$PGDATABASE"
  echo "pg_dump=$(pg_dump --version)"
  echo "embedding_model=$EMBEDDING_MODEL"
} > "$DOSSIER.partiel/manifeste.txt"
(cd "$DOSSIER.partiel" && sha256sum base.dump stockage.tar.gz chroma.tar.gz etat.json manifeste.txt > SHA256SUMS)
mv "$DOSSIER.partiel" "$DOSSIER"
trap 'arret "échec à la ligne $LINENO (commande : $BASH_COMMAND)."' ERR

echo "Sauvegarde écrite : $DOSSIER ($(du -sh "$DOSSIER" | cut -f1))"

if [[ "$ROTATION" == 1 ]]; then
  echo "Rotation : suppression des sauvegardes de plus de $HISTORY_RETENTION_DAYS jours dans $DESTINATION"
  find "$DESTINATION" -mindepth 1 -maxdepth 1 -type d -regextype posix-extended \
    -regex '.*/[0-9]{8}-[0-9]{6}' -mtime "+$HISTORY_RETENTION_DAYS" -print -exec rm -rf {} +
fi
