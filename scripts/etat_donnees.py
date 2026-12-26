"""Compte les données persistantes (PostgreSQL, fichiers, index) et l'imprime en JSON.

    python scripts/etat_donnees.py [--recherche "question"]

Sert à comparer l'état avant et après une sauvegarde/restauration ou un redémarrage.
Avec --recherche, ajoute les identifiants des passages renvoyés par la recherche
sémantique T07 pour cette question (même modèle d'embeddings que l'API).
"""

import argparse
import json
import os
import sys
from pathlib import Path

from dotenv import load_dotenv
from sqlalchemy import text

TABLES = ("users", "documents", "document_versions", "interactions", "citations")


def compter_fichiers(racine: Path) -> int:
    """Nombre de fichiers sous la racine, 0 si elle n'existe pas."""
    return sum(1 for chemin in racine.rglob("*") if chemin.is_file()) if racine.is_dir() else 0


def compter_base(session) -> dict:
    """Décomptes PostgreSQL : tables, versions validées et révision Alembic."""
    etat = {table: session.execute(text(f"SELECT count(*) FROM {table}")).scalar_one() for table in TABLES}
    etat["versions_validees"] = session.execute(
        text("SELECT count(*) FROM document_versions WHERE status = 'validated'")).scalar_one()
    etat["revision_alembic"] = session.execute(text("SELECT version_num FROM alembic_version")).scalar_one()
    return etat


def compter_passages(chroma: Path, modele: str) -> int:
    """Nombre de passages de l'index ChromaDB, 0 si le répertoire n'existe pas."""
    from ai_service.indexing.store import PassageStore

    return PassageStore(chroma, modele).count() if chroma.is_dir() else 0


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--recherche", help="question de contrôle pour la recherche sémantique")
    args = parser.parse_args()
    sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
    load_dotenv(".env")
    from ai_service.indexing.embedder import get_embedder
    from backend.models.session import make_session_factory, storage_root

    with make_session_factory()() as session:
        etat = compter_base(session)
    etat["fichiers_stockage"] = compter_fichiers(storage_root())
    chroma = Path(os.getenv("CHROMA_PERSIST_DIRECTORY") or "./data/chroma")
    etat["passages_chroma"] = compter_passages(chroma, get_embedder().name)
    if args.recherche:
        from backend.services.retrieval import retrieve_eligible

        with make_session_factory()() as session:
            resultat = retrieve_eligible(args.recherche, session=session)
        etat["recherche"] = {
            "question": args.recherche, "statut": resultat.status,
            "passages": [[hit.passage_id, round(hit.distance, 4)] for hit in resultat.passages],
        }
    print(json.dumps(etat, ensure_ascii=False, indent=2, default=str))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
