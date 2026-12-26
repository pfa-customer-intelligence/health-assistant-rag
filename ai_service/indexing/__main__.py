"""Commande T06 : aligne l'index ChromaDB sur les versions validées de PostgreSQL.

    python -m ai_service.indexing
"""

from dotenv import load_dotenv

from ai_service.indexing.embedder import get_embedder
from ai_service.indexing.pipeline import chroma_directory, reconcile
from ai_service.indexing.store import PassageStore
from backend.models.session import make_session_factory, storage_root


def main() -> None:
    load_dotenv()
    embedder = get_embedder()
    store = PassageStore(chroma_directory(), embedder.name)
    with make_session_factory()() as session:
        report = reconcile(session, storage_root(), store, embedder)
    print(f"modèle : {embedder.name}")
    print(f"versions indexées : {len(report.indexed)}")
    print(f"versions retirées de l'index : {len(report.removed)}")
    print(f"versions inchangées : {len(report.unchanged)}")
    print(f"passages dans l'index : {store.count()}")
    if report.failed:
        print(f"versions en échec : {len(report.failed)}")
        for version_id, error in report.failed.items():
            print(f"  {version_id} : {error}")
        raise SystemExit(1)


if __name__ == "__main__":
    main()
