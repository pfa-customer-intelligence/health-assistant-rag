"""Commande T06 : aligne l'index ChromaDB sur les versions validées de PostgreSQL.

    python -m ai_service.indexing
"""

import json
from uuid import UUID

from dotenv import load_dotenv

from ai_service.indexing.embedder import get_embedder
from ai_service.indexing.pipeline import chroma_directory, reconcile
from ai_service.indexing.store import PassageStore
from backend.db.session import make_session_factory, storage_root


def load_references() -> dict[UUID, str]:
    """Correspondance UUID de document -> DOC_T0X_NN, si le fichier de développement existe."""
    path = storage_root() / "references.json"
    if not path.exists():
        return {}
    return {UUID(key): value for key, value in json.loads(path.read_text(encoding="utf-8")).items()}


def main() -> None:
    load_dotenv()
    embedder = get_embedder()
    store = PassageStore(chroma_directory(), embedder.name)
    with make_session_factory()() as session:
        report = reconcile(session, storage_root(), store, embedder, load_references())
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
