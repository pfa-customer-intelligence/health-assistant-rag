"""T06 : indexation ChromaDB à partir de PostgreSQL (PostgreSQL requis via TEST_DATABASE_URL)."""

import os
from concurrent.futures import ThreadPoolExecutor
from datetime import date
from pathlib import Path
from threading import Event
from uuid import uuid4

import pytest
from alembic import command
from alembic.config import Config
from dotenv import load_dotenv
from sqlalchemy import create_engine, text
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from ai_service.indexing import __main__ as indexing_main
from ai_service.indexing import charger_corpus_dev
from ai_service.indexing.embedder import EmbeddingError, HashEmbedder
from ai_service.indexing.pipeline import index_version, reconcile
from ai_service.indexing.store import EmbeddingModelMismatch, PassageRecord, PassageStore
from backend.models.documents import deposit_version, validate_version, withdraw_version
from backend.models.tables import Document, User
from backend.models.session import database_url


def words(tag: str, n: int) -> str:
    return "\n\n".join(" ".join(f"{tag}{p}_{i}" for i in range(60)) + "." for p in range(n))


@pytest.fixture
def db(monkeypatch):
    load_dotenv()
    if not os.environ.get("TEST_DATABASE_URL"):
        pytest.skip("TEST_DATABASE_URL doit cibler PostgreSQL")
    url = database_url("TEST_DATABASE_URL")
    admin_engine = create_engine(url, hide_parameters=True)
    schema = f"t06_test_{uuid4().hex}"
    with admin_engine.begin() as c:
        c.execute(text(f'CREATE SCHEMA "{schema}"'))
    isolated = url.update_query_dict({"options": f"-csearch_path={schema}"})
    monkeypatch.setenv("DATABASE_URL", isolated.render_as_string(hide_password=False))
    engine = create_engine(isolated, hide_parameters=True)
    try:
        command.upgrade(Config(str(Path(__file__).resolve().parents[1] / "alembic.ini")), "head")
        yield engine
    finally:
        engine.dispose()
        with admin_engine.begin() as c:
            c.execute(text(f'DROP SCHEMA IF EXISTS "{schema}" CASCADE'))
        admin_engine.dispose()


@pytest.fixture
def world(db, tmp_path):
    with Session(db, expire_on_commit=False) as session:
        admin = User(email="admin@example.invalid", password_hash="x", role="admin")
        session.add(admin)
        docs = []
        for title, category, language in (("Mesure fictive", "definition_mesure", "fr"),
                                          ("Sodium fictif", "hygiene_vie", "en")):
            d = Document(title=title, source="Source de test", source_url="https://example.invalid",
                         publication_date=date(2020, 5, 1), category=category, language=language)
            session.add(d)
            docs.append(d)
        session.commit()
        store = PassageStore(tmp_path / "chroma", HashEmbedder().name)
        yield session, admin, docs, tmp_path / "storage", store, HashEmbedder()


def deposit(session, root, admin, doc, text_, n):
    v = deposit_version(session, root, document_id=doc.id, created_by=admin.id,
                        pdf=f"%PDF fictif {uuid4()}".encode(), clean_text=text_, page_count=n)
    return v


def test_draft_is_not_indexed_and_validated_is(world):
    session, admin, docs, root, store, emb = world
    v = deposit(session, root, admin, docs[0], words("alpha", 12) + "\f" + words("beta", 12), 2)
    assert reconcile(session, root, store, emb).indexed == []
    assert store.count() == 0
    validate_version(session, actor_id=admin.id, version_id=v.id)
    session.commit()
    report = reconcile(session, root, store, emb, references={docs[0].id: "DOC_FICTIF_01"})
    assert report.indexed == [v.id] and store.count() > 0
    meta = store.collection.get(include=["metadatas"])["metadatas"][0]
    for key in ("version_id", "document_id", "reference", "title", "source", "page_start", "page_end",
                "publication_date", "category", "language", "version_number", "sha256"):
        assert key in meta
    assert meta["reference"] == "DOC_FICTIF_01" and meta["publication_date"] == "2020-05-01"
    assert meta["category"] == "definition_mesure" and meta["version_number"] == 1


def test_reindex_is_idempotent_without_duplicates(world):
    session, admin, docs, root, store, emb = world
    v = deposit(session, root, admin, docs[0], words("gamma", 30), 1)
    validate_version(session, actor_id=admin.id, version_id=v.id)
    session.commit()
    reconcile(session, root, store, emb)
    before = store.count()
    assert reconcile(session, root, store, emb).unchanged == [v.id]
    index_version(session, root, store, emb, v.id)  # réindexation forcée
    assert store.count() == before
    ids = store.collection.get(include=[])["ids"]
    assert len(ids) == len(set(ids)) and all(i.startswith(f"{v.id}:") for i in ids)


def test_withdrawal_and_new_version_are_reflected(world):
    session, admin, docs, root, store, emb = world
    v1 = deposit(session, root, admin, docs[0], words("old", 20), 1)
    validate_version(session, actor_id=admin.id, version_id=v1.id)
    session.commit()
    reconcile(session, root, store, emb)
    v2 = deposit(session, root, admin, docs[0], words("new", 20), 1)
    validate_version(session, actor_id=admin.id, version_id=v2.id)  # retire v1
    session.commit()
    report = reconcile(session, root, store, emb)
    assert report.removed == [v1.id] and report.indexed == [v2.id]
    assert set(store.indexed_versions()) == {v2.id}
    withdraw_version(session, actor_id=admin.id, version_id=v2.id)
    session.commit()
    assert reconcile(session, root, store, emb).removed == [v2.id]
    assert store.count() == 0


def test_changed_metadata_and_late_references_are_reindexed(world):
    session, admin, docs, root, store, emb = world
    v = deposit(session, root, admin, docs[0], words("meta", 20), 1)
    validate_version(session, actor_id=admin.id, version_id=v.id)
    session.commit()
    assert reconcile(session, root, store, emb).indexed == [v.id]
    docs[0].title, docs[0].category = "Titre corrigé", "facteurs_risque"
    session.commit()
    assert reconcile(session, root, store, emb).indexed == [v.id]
    metas = store.collection.get(include=["metadatas"])["metadatas"]
    assert {(m["title"], m["category"]) for m in metas} == {("Titre corrigé", "facteurs_risque")}
    references = {docs[0].id: "DOC_FICTIF_02"}
    assert reconcile(session, root, store, emb, references=references).indexed == [v.id]
    metas = store.collection.get(include=["metadatas"])["metadatas"]
    assert {m["reference"] for m in metas} == {"DOC_FICTIF_02"}
    report = reconcile(session, root, store, emb, references=references)
    assert report.unchanged == [v.id] and report.indexed == []


def test_no_lock_is_held_while_embedding(world, db):
    session, admin, docs, root, store, emb = world
    v = deposit(session, root, admin, docs[0], words("lock", 20), 1)
    validate_version(session, actor_id=admin.id, version_id=v.id)
    session.commit()

    class WithdrawingEmbedder:
        name = emb.name

        def embed(self, texts):
            with Session(db) as other:
                other.execute(text("SET lock_timeout = '2s'"))
                withdraw_version(other, actor_id=admin.id, version_id=v.id)
                other.commit()
            return emb.embed(texts)

    assert reconcile(session, root, store, WithdrawingEmbedder()).indexed == [v.id]
    assert reconcile(session, root, store, emb).removed == [v.id]
    assert store.count() == 0


def test_failing_version_does_not_stop_reconcile(world, monkeypatch, tmp_path):
    session, admin, docs, root, store, emb = world
    versions = []
    for doc, tag in ((docs[0], "bad"), (docs[1], "good")):
        v = deposit(session, root, admin, doc, words(tag, 20), 1)
        validate_version(session, actor_id=admin.id, version_id=v.id)
        versions.append(v)
    session.commit()
    (root / versions[0].text_path).unlink()
    report = reconcile(session, root, store, emb)
    assert report.indexed == [versions[1].id]
    assert list(report.failed) == [versions[0].id]
    assert report.failed[versions[0].id].startswith("FileNotFoundError")

    monkeypatch.setenv("EMBEDDING_MODEL", "hash")
    monkeypatch.setenv("DOCUMENT_STORAGE_DIR", str(root))
    monkeypatch.setenv("CHROMA_PERSIST_DIRECTORY", str(tmp_path / "chroma_main"))
    with pytest.raises(SystemExit) as exit_info:
        indexing_main.main()
    assert exit_info.value.code == 1


def test_embedding_error_stops_reconcile(world):
    session, admin, docs, root, store, emb = world
    v = deposit(session, root, admin, docs[0], words("down", 20), 1)
    validate_version(session, actor_id=admin.id, version_id=v.id)
    session.commit()

    class UnavailableEmbedder:
        name = emb.name

        def embed(self, texts):
            raise EmbeddingError("embedding_unavailable")

    with pytest.raises(EmbeddingError):
        reconcile(session, root, store, UnavailableEmbedder())


def test_shrinking_version_leaves_no_stale_passages(world):
    session, admin, docs, root, store, emb = world
    v = deposit(session, root, admin, docs[0], "x", 1)
    rec = lambda n: [PassageRecord(f"{v.id}:{i}", f"t{i}", {"version_id": str(v.id)}) for i in range(n)]
    store.upsert_version(v.id, rec(5), emb.embed([f"t{i}" for i in range(5)]))
    store.upsert_version(v.id, rec(2), emb.embed(["t0", "t1"]))
    assert store.count() == 2


def test_semantic_query_returns_right_passage_with_source(world):
    session, admin, docs, root, store, emb = world
    a = "La pression artérielle se mesure au repos avec un brassard adapté. " * 40
    b = "Le sodium alimentaire doit être limité à moins de cinq grammes de sel par jour. " * 40
    for doc, txt in ((docs[0], a), (docs[1], b)):
        v = deposit(session, root, admin, doc, txt, 1)
        validate_version(session, actor_id=admin.id, version_id=v.id)
    session.commit()
    reconcile(session, root, store, emb)
    result = store.collection.query(query_embeddings=emb.embed(["limiter le sodium et le sel"]),
                                    n_results=1, include=["metadatas"])
    assert result["metadatas"][0][0]["title"] == "Sodium fictif"
    assert result["metadatas"][0][0]["page_start"] == 1


def test_index_persists_and_rejects_another_embedding_model(world, tmp_path):
    session, admin, docs, root, store, emb = world
    v = deposit(session, root, admin, docs[0], words("p", 20), 1)
    validate_version(session, actor_id=admin.id, version_id=v.id)
    session.commit()
    reconcile(session, root, store, emb)
    count = store.count()
    del store
    reopened = PassageStore(tmp_path / "chroma", emb.name)
    assert reopened.count() == count
    with pytest.raises(EmbeddingModelMismatch):
        PassageStore(tmp_path / "chroma", "autre-modele")


def test_chroma_telemetry_is_disabled(tmp_path):
    store = PassageStore(tmp_path / "chroma", HashEmbedder().name)
    assert store._client.get_settings().anonymized_telemetry is False


def no_connection():
    raise AssertionError("aucune connexion attendue")


def test_dev_loader_refuses_a_remote_database(monkeypatch):
    monkeypatch.setenv("DATABASE_URL", "postgresql+psycopg://u:p@db.example.com/x")
    monkeypatch.setattr(charger_corpus_dev, "make_session_factory", no_connection)
    monkeypatch.setattr("sys.argv", ["charger_corpus_dev", "--corpus-dir", "/tmp", "--base-locale-de-test"])
    with pytest.raises(SystemExit) as exit_info:
        charger_corpus_dev.main()
    assert "Refusé" in str(exit_info.value.code)


def test_dev_loader_requires_explicit_confirmation(monkeypatch):
    monkeypatch.setenv("DATABASE_URL", "postgresql+psycopg://u:p@db.example.com/x")
    monkeypatch.setattr(charger_corpus_dev, "make_session_factory", no_connection)
    monkeypatch.setattr("sys.argv", ["charger_corpus_dev", "--corpus-dir", "/tmp"])
    with pytest.raises(SystemExit) as exit_info:
        charger_corpus_dev.main()
    assert exit_info.value.code == 2  # erreur d'argparse


def test_draft_cannot_be_indexed_directly(world):
    session, admin, docs, root, store, emb = world
    v = deposit(session, root, admin, docs[0], words("d", 5), 1)
    with pytest.raises(LookupError):
        index_version(session, root, store, emb, v.id)


def test_reference_is_read_from_documents_table(world):
    session, admin, docs, root, store, emb = world
    docs[0].reference = "DOC_FICTIF_03"
    v = deposit(session, root, admin, docs[0], words("gamma", 12), 1)
    validate_version(session, actor_id=admin.id, version_id=v.id)
    session.commit()
    assert reconcile(session, root, store, emb).indexed == [v.id]
    metas = store.collection.get(include=["metadatas"])["metadatas"]
    assert metas and all(m["reference"] == "DOC_FICTIF_03" for m in metas)


def test_document_reference_is_unique(world):
    session, admin, docs, root, store, emb = world
    docs[0].reference = docs[1].reference = "DOC_FICTIF_04"
    with pytest.raises(IntegrityError):
        session.commit()
    session.rollback()


def test_overlapping_reconciliations_keep_new_validated_version(world, db, monkeypatch):
    from ai_service.indexing import pipeline

    session, admin, docs, root, store, emb = world
    first = deposit(session, root, admin, docs[0], words("old", 4), 1)
    second = deposit(session, root, admin, docs[0], words("new", 4), 1)
    validate_version(session, actor_id=admin.id, version_id=first.id)
    session.commit()

    old_snapshot = Event()
    release_old = Event()
    new_started = Event()
    new_finished = Event()
    list_versions = pipeline.list_validated_versions

    def pause_old_snapshot(worker_session):
        versions = list_versions(worker_session)
        if not old_snapshot.is_set():
            old_snapshot.set()
            assert release_old.wait(10)
        return versions

    def reconcile_old():
        with Session(db) as worker_session:
            return reconcile(worker_session, root, store, emb)

    def reconcile_new():
        new_started.set()
        with Session(db) as worker_session:
            result = reconcile(worker_session, root, store, emb)
        new_finished.set()
        return result

    monkeypatch.setattr(pipeline, "list_validated_versions", pause_old_snapshot)
    with ThreadPoolExecutor(max_workers=2) as workers:
        old = workers.submit(reconcile_old)
        try:
            assert old_snapshot.wait(10)
            validate_version(session, actor_id=admin.id, version_id=second.id)
            session.commit()
            new = workers.submit(reconcile_new)
            assert new_started.wait(10)
            assert not new_finished.wait(0.75)
        finally:
            release_old.set()
        old.result(timeout=10)
        assert new.result(timeout=10).indexed == [second.id]

    assert set(store.indexed_versions()) == {second.id}
