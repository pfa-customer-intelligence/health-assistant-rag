"""Lit .env et imprime des affectations shell pour les scripts d'exploitation T18.

    eval "$(python scripts/lire_env.py --verifier)"

Les valeurs sont échappées avec shlex. DATABASE_URL est aussi décomposée en variables
libpq (PGHOST, PGPORT, PGUSER, PGPASSWORD, PGDATABASE) pour pg_dump et pg_restore :
le mot de passe n'apparaît ainsi jamais sur une ligne de commande.
"""

import argparse
import math
import shlex
import sys
from pathlib import Path

from dotenv import dotenv_values
from sqlalchemy.engine import make_url

DEFAUTS = {
    "OLLAMA_BASE_URL": "http://localhost:11434",
    "OLLAMA_MODEL": "qwen2.5:1.5b-instruct",
    "EMBEDDING_MODEL": "bge-m3",
    "CHROMA_PERSIST_DIRECTORY": "./data/chroma",
    "DOCUMENT_STORAGE_DIR": "./data/storage",
    "HISTORY_RETENTION_DAYS": "30",
    "OLLAMA_TIMEOUT_SECONDS": "90",
}
OBLIGATOIRES = ("DATABASE_URL", "JWT_SECRET")


def erreurs(valeurs: dict[str, str]) -> list[str]:
    """Renvoie les problèmes bloquants de configuration, sans jamais citer un secret."""
    problemes = [f"{cle} est vide" for cle in OBLIGATOIRES if not valeurs.get(cle)]
    if valeurs.get("JWT_SECRET") and len(valeurs["JWT_SECRET"]) < 32:
        problemes.append("JWT_SECRET doit compter au moins 32 caractères")
    if valeurs.get("DATABASE_URL"):
        try:
            url = make_url(valeurs["DATABASE_URL"])
        except Exception:
            problemes.append("DATABASE_URL est illisible")
        else:
            if url.drivername != "postgresql+psycopg":
                problemes.append("DATABASE_URL doit utiliser postgresql+psycopg")
            if not url.database:
                problemes.append("DATABASE_URL doit nommer une base")
    try:
        delai = float(valeurs.get("OLLAMA_TIMEOUT_SECONDS", ""))
    except ValueError:
        delai = math.nan
    if not math.isfinite(delai) or delai <= 0:
        problemes.append("OLLAMA_TIMEOUT_SECONDS doit être un nombre de secondes strictement positif")
    jours = valeurs.get("HISTORY_RETENTION_DAYS", "")
    if not jours.isdigit() or int(jours) < 1:
        problemes.append("HISTORY_RETENTION_DAYS doit être un entier positif")
    return problemes


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--fichier", type=Path, default=Path(".env"))
    parser.add_argument("--verifier", action="store_true", help="échoue si une valeur obligatoire manque")
    args = parser.parse_args()
    if not args.fichier.is_file():
        print(f"Erreur : {args.fichier} est absent. Copier .env.example puis le renseigner.", file=sys.stderr)
        return 1
    lues = {cle: (valeur or "") for cle, valeur in dotenv_values(args.fichier).items()}
    valeurs = {**DEFAUTS, **{cle: valeur for cle, valeur in lues.items() if valeur}}
    for cle in OBLIGATOIRES:
        valeurs.setdefault(cle, "")
    problemes = erreurs(valeurs)
    if problemes and args.verifier:
        for probleme in problemes:
            print(f"Erreur : {probleme} dans {args.fichier}.", file=sys.stderr)
        return 1
    for cle, valeur in valeurs.items():
        if cle.isidentifier():
            print(f"{cle}={shlex.quote(valeur)}")
    if valeurs.get("DATABASE_URL") and not problemes:
        url = make_url(valeurs["DATABASE_URL"])
        libpq = {"PGHOST": url.host or "localhost", "PGPORT": str(url.port or 5432),
                 "PGUSER": url.username or "", "PGPASSWORD": url.password or "", "PGDATABASE": url.database or ""}
        sslmode = url.query.get("sslmode")
        if isinstance(sslmode, str):
            libpq["PGSSLMODE"] = sslmode
        for cle, valeur in libpq.items():
            print(f"export {cle}={shlex.quote(valeur)}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
