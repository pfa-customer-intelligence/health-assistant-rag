"""Charge le corpus local dans une base de TEST et valide les versions (développement seulement).

    python -m ai_service.indexing.charger_corpus_dev --corpus-dir ~/code/sante/corpus --base-locale-de-test

Cette commande dépose les documents des trois catalogues, les passe à ``validated`` avec un
compte administrateur de développement et écrit ``references.json`` dans DOCUMENT_STORAGE_DIR
(correspondance UUID de document -> référence ``DOC_T0X_NN``, lue ensuite par
``python -m ai_service.indexing``).

Elle remplace la validation du référent santé : à n'utiliser que sur une base locale, jamais
sur une base partagée ou de production. Elle refuse une base qui n'est pas sur localhost.
"""

import argparse
import csv
import json
from datetime import date
from pathlib import Path

from dotenv import load_dotenv
from sqlalchemy import select

from ai_service.indexing.pages import split_pages
from backend.db.documents import deposit_version, validate_version
from backend.db.models import Document, User
from backend.db.session import database_url, make_session_factory, storage_root

LOTS = ("definition-mesure", "risques-hygiene", "traitements-suivi")
# Le catalogue T02 n'a qu'un thème libre : correspondance proposée, à valider par le groupe.
CATEGORIES_T02 = {"DOC_T02_01": "facteurs_risque"}
CATEGORIE_T02_PAR_DEFAUT = "hygiene_vie"
DEV_ADMIN_EMAIL = "admin-dev@example.invalid"


def read_catalogue(path: Path) -> list[dict[str, str]]:
    with path.open(encoding="utf-8-sig", newline="") as handle:
        return list(csv.DictReader(handle, delimiter=";"))


def category_of(row: dict[str, str]) -> str:
    return row.get("categorie") or CATEGORIES_T02.get(row["id_document"], CATEGORIE_T02_PAR_DEFAUT)


def publication_date(row: dict[str, str]) -> date | None:
    value = (row.get("date_publication") or "").strip()
    return date.fromisoformat(value) if len(value) == 10 else None  # année seule : date inconnue


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--corpus-dir", required=True, type=Path, help="clone de health-assistant-corpus")
    parser.add_argument("--catalogues-dir", type=Path, default=Path("data"), help="data/ de health-assistant-rag")
    parser.add_argument("--base-locale-de-test", action="store_true", required=True,
                        help="confirme que DATABASE_URL est une base locale de test")
    args = parser.parse_args()

    load_dotenv()
    host = database_url().host
    if host not in ("localhost", "127.0.0.1", "::1"):
        raise SystemExit(f"Refusé : DATABASE_URL vise {host}, pas une base locale.")

    root, references = storage_root(), {}
    with make_session_factory()() as session:
        admin = session.scalar(select(User).where(User.email == DEV_ADMIN_EMAIL))
        if admin is None:
            admin = User(email=DEV_ADMIN_EMAIL, password_hash="!compte-de-developpement", role="admin")
            session.add(admin)
            session.commit()
        for lot in LOTS:
            catalogue = next((args.catalogues_dir / lot / "catalogue_sources").glob("catalogue_T*.csv"))
            for row in read_catalogue(catalogue):
                reference = row["id_document"]
                texte = next((args.corpus_dir / lot / "textes_nettoyes").glob(f"{reference}*.txt"))
                pdf_path = args.corpus_dir / lot / "documents_originaux" / row["nom_fichier"]
                pdf = pdf_path.read_bytes() if pdf_path.exists() else reference.encode()
                document = session.scalar(select(Document).where(
                    Document.title == row["titre"], Document.source == row["organisme"]))
                if document is None:
                    document = Document(
                        title=row["titre"], source=row["organisme"], source_url=row.get("source_url") or None,
                        publication_date=publication_date(row), category=category_of(row), language=row["langue"],
                    )
                    session.add(document)
                    session.flush()
                    content = texte.read_text(encoding="utf-8")
                    version = deposit_version(
                        session, root, document_id=document.id, created_by=admin.id,
                        pdf=pdf, clean_text=content, page_count=len(split_pages(content)),
                    )
                    validate_version(session, actor_id=admin.id, version_id=version.id)
                    session.commit()
                    print(f"{reference} : déposé et validé (développement)")
                else:
                    print(f"{reference} : déjà présent")
                references[str(document.id)] = reference
    root.mkdir(parents=True, exist_ok=True)
    (root / "references.json").write_text(json.dumps(references, indent=2), encoding="utf-8")
    print(f"{len(references)} documents ; correspondance écrite dans {root / 'references.json'}")


if __name__ == "__main__":
    main()
