#!/usr/bin/env bash
# Restauration T18 d'une sauvegarde produite par scripts/sauvegarder.sh, vers la même
# configuration (.env) : base PostgreSQL, fichiers déposés et index ChromaDB.
#
#   scripts/restaurer.sh DOSSIER_DE_SAUVEGARDE --confirmer
#
# Arrêter l'API et l'interface avant. Les données actuelles de la base sont remplacées.
# Les répertoires actuels de stockage et d'index sont conservés à côté, renommés
# en *.avant-restauration-<horodatage>, à supprimer après vérification.
set -Eeuo pipefail

RACINE_DEPOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
cd "$RACINE_DEPOT"
arret() { printf 'Erreur : %s\n' "$*" >&2; exit 1; }
trap 'arret "échec à la ligne $LINENO (commande : $BASH_COMMAND)."' ERR
umask 077

DOSSIER=""
CONFIRME=0
while [[ $# -gt 0 ]]; do
  case "$1" in
    --confirmer) CONFIRME=1; shift ;;
    -h|--help) sed -n '2,9p' "$0"; exit 0 ;;
    -*) arret "option inconnue : $1" ;;
    *) DOSSIER="$1"; shift ;;
  esac
done
[[ -n "$DOSSIER" ]] || arret "indiquer le dossier de sauvegarde (voir --help)."
[[ -d "$DOSSIER" ]] || arret "$DOSSIER n'existe pas."
DOSSIER="$(cd "$DOSSIER" && pwd -P)"
[[ "$CONFIRME" == 1 ]] || arret "la restauration remplace les données actuelles : relancer avec --confirmer."

PY="$RACINE_DEPOT/.venv/bin/python"
[[ -x "$PY" ]] || arret ".venv absent : lancer d'abord scripts/installer.sh."
command -v pg_restore >/dev/null || arret "pg_restore est introuvable (paquet postgresql-client-16)."
CONFIG="$("$PY" scripts/lire_env.py --verifier)" || arret "compléter .env."
eval "$CONFIG"

API_URL="${ASSISTANT_API_BASE_URL:-http://127.0.0.1:8000}"
if curl -fsS --max-time 2 "$API_URL/api/v1/health" >/dev/null 2>&1; then
  arret "l'API répond sur $API_URL : l'arrêter avant de restaurer."
fi

echo "Vérification des empreintes…"
(cd "$DOSSIER" && sha256sum --check --quiet SHA256SUMS) || arret "sauvegarde altérée ou incomplète."

HORODATAGE="$(date +%Y%m%d-%H%M%S)"
restaurer_repertoire() {
  local archive="$1" cible="$2"
  if [[ -e "$cible" ]]; then
    mv "$cible" "$cible.avant-restauration-$HORODATAGE"
    echo "Ancien contenu conservé : $cible.avant-restauration-$HORODATAGE"
  fi
  mkdir -p "$cible"
  tar -C "$cible" -xzf "$archive"
}

echo "Base PostgreSQL $PGDATABASE…"
pg_restore --clean --if-exists --no-owner --no-privileges --exit-on-error --single-transaction \
  --dbname "$PGDATABASE" "$DOSSIER/base.dump"
echo "Fichiers déposés…"
restaurer_repertoire "$DOSSIER/stockage.tar.gz" "$(realpath -m "$DOCUMENT_STORAGE_DIR")"
echo "Index ChromaDB…"
restaurer_repertoire "$DOSSIER/chroma.tar.gz" "$(realpath -m "$CHROMA_PERSIST_DIRECTORY")"

echo "Contrôle des décomptes…"
ETAT_APRES="$(mktemp)"
"$PY" scripts/etat_donnees.py > "$ETAT_APRES"
if "$PY" - "$DOSSIER/etat.json" "$ETAT_APRES" <<'PYEOF'
import json, sys
avant, apres = (json.load(open(chemin, encoding="utf-8")) for chemin in sys.argv[1:3])
ecarts = {cle: (avant[cle], apres.get(cle)) for cle in avant if avant[cle] != apres.get(cle)}
for cle, (attendu, obtenu) in sorted(ecarts.items()):
    print(f"  {cle} : sauvegarde {attendu}, restauré {obtenu}")
for cle, valeur in sorted(apres.items()):
    print(f"  {cle} = {valeur}")
sys.exit(1 if ecarts else 0)
PYEOF
then
  rm -f "$ETAT_APRES"
  echo "Restauration vérifiée : décomptes identiques à la sauvegarde."
else
  rm -f "$ETAT_APRES"
  arret "les décomptes restaurés diffèrent de la sauvegarde (voir ci-dessus)."
fi
