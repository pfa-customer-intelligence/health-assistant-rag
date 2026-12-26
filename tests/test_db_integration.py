import os
from datetime import UTC, date, datetime, timedelta
from hashlib import sha256
from io import BytesIO
from pathlib import Path
from uuid import uuid4

import pytest
from alembic import command
from alembic.config import Config
from dotenv import load_dotenv
from reportlab.pdfgen import canvas
from sqlalchemy import create_engine, inspect, select, text
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from backend.models.documents import (
    DuplicateDocumentVersion, deposit_version, list_validated_versions,
    read_file, read_for_index, validate_version, withdraw_version,
)
from backend.models.history import CitationInput, list_citations, list_history, purge_history, save_interaction
from backend.models.tables import Citation, Document, DocumentVersion, Interaction, User
from backend.models.session import database_url


@pytest.fixture
def isolated_database(monkeypatch):
    load_dotenv()
    if not os.environ.get("TEST_DATABASE_URL"):
        pytest.skip("TEST_DATABASE_URL doit cibler PostgreSQL pour les tests d’intégration")
    url = database_url("TEST_DATABASE_URL")
    engine = create_engine(url, hide_parameters=True)
    schema = f"t04_test_{uuid4().hex}"
    try:
        with engine.begin() as connection:
            connection.execute(text(f'CREATE SCHEMA "{schema}"'))
        isolated_url = url.update_query_dict({"options": f"-csearch_path={schema}"})
        monkeypatch.setenv("DATABASE_URL", isolated_url.render_as_string(hide_password=False))
        isolated = create_engine(isolated_url, hide_parameters=True)
        try:
            config = Config(str(Path(__file__).resolve().parents[1] / "alembic.ini"))
            yield isolated, config
        finally:
            isolated.dispose()
    finally:
        with engine.begin() as connection:
            connection.execute(text(f'DROP SCHEMA IF EXISTS "{schema}" CASCADE'))
        engine.dispose()


@pytest.fixture
def prepared_database(isolated_database):
    engine, config = isolated_database
    command.upgrade(config, "head")
    with Session(engine, expire_on_commit=False) as session:
        user = User(email="lecteur@example.invalid", password_hash="fake-user-hash", role="user")
        admin = User(email="admin@example.invalid", password_hash="fake-admin-hash", role="admin")
        document = Document(
            title="Document fictif", source="Équipe de test",
            source_url="https://example.invalid/corpus", publication_date=date(2026, 1, 1),
            category="definition_mesure", language="fr",
        )
        session.add_all([user, admin, document])
        session.commit()
        yield session, user, admin, document


def fake_pdf(label):
    buffer = BytesIO()
    pdf = canvas.Canvas(buffer, invariant=True)
    for page in (1, 2):
        pdf.drawString(72, 720, f"Document fictif {label}, page {page}")
        pdf.showPage()
    pdf.save()
    return buffer.getvalue()


def deposit(session, root, document, author, label):
    return deposit_version(
        session, root, document_id=document.id, created_by=author.id,
        pdf=fake_pdf(label), clean_text=f"Texte fictif {label}", page_count=2,
    )


def test_upgrade_and_rollback_on_empty_schema(isolated_database):
    engine, config = isolated_database
    assert inspect(engine).get_table_names() == []
    command.upgrade(config, "head")
    command.check(config)
    assert set(inspect(engine).get_table_names()) == {
        "alembic_version", "users", "documents", "document_versions", "interactions", "citations",
    }
    command.downgrade(config, "base")
    assert inspect(engine).get_table_names() == ["alembic_version"]


def test_document_category_constraint(prepared_database):
    session, _, _, _ = prepared_database
    categories = (
        "definition_mesure", "facteurs_risque", "hygiene_vie",
        "traitements", "complications", "suivi",
    )
    session.add_all([
        Document(title=category, source="Équipe de test", category=category, language="fr")
        for category in categories
    ])
    session.flush()

    for category in ("risques_hygiene", "traitements_suivi"):
        with pytest.raises(IntegrityError, match="ck_documents_category"), session.begin_nested():
            session.add(Document(
                title=category, source="Équipe de test", category=category, language="fr",
            ))
            session.flush()


def test_deposit_read_and_duplicate(prepared_database, tmp_path):
    session, user, _, document = prepared_database
    first = deposit(session, tmp_path, document, user, "V1")
    session.expire_all()
    assert session.get(Document, first.document_id).source_url == "https://example.invalid/corpus"
    assert (first.status, first.version_number, first.page_count) == ("draft", 1, 2)
    assert first.file_path == f"documents/{document.id}/v1/original.pdf"
    assert first.text_path == f"documents/{document.id}/v1/clean.txt"
    assert first.sha256 == sha256(fake_pdf("V1")).hexdigest()
    assert first.size_bytes == len(fake_pdf("V1"))
    assert first.mime_type == "application/pdf"
    assert read_file(tmp_path, first) == fake_pdf("V1")
    assert read_file(tmp_path, first, clean=True).decode() == "Texte fictif V1"
    with pytest.raises(DuplicateDocumentVersion):
        deposit(session, tmp_path, document, user, "V1")
    assert list(session.scalars(select(DocumentVersion.id))) == [first.id]


def test_validation_withdrawal_and_index_access(prepared_database, tmp_path):
    session, user, admin, document = prepared_database
    first = deposit(session, tmp_path, document, user, "V1")
    second = deposit(session, tmp_path, document, user, "V2")
    assert second.version_number == 2
    assert list_validated_versions(session) == []
    with pytest.raises(LookupError):
        read_for_index(session, tmp_path, version_id=first.id)
    with pytest.raises(PermissionError):
        validate_version(session, actor_id=user.id, version_id=first.id)
    with pytest.raises(ValueError):
        withdraw_version(session, actor_id=admin.id, version_id=first.id)
    validate_version(session, actor_id=admin.id, version_id=first.id)
    with pytest.raises(PermissionError):
        withdraw_version(session, actor_id=user.id, version_id=first.id)
    assert read_for_index(session, tmp_path, version_id=first.id) == "Texte fictif V1"

    with pytest.raises(IntegrityError), session.begin_nested():
        second.status = "validated"
        session.flush()

    validate_version(session, actor_id=admin.id, version_id=second.id)
    assert first.status == "withdrawn"
    assert first.withdrawn_at is not None
    assert second.validated_by == admin.id
    assert second.validated_at is not None
    assert [v.id for v in list_validated_versions(session)] == [second.id]
    with pytest.raises(LookupError):
        read_for_index(session, tmp_path, version_id=first.id)
    with pytest.raises(ValueError):
        validate_version(session, actor_id=admin.id, version_id=first.id)

    withdraw_version(session, actor_id=admin.id, version_id=second.id)
    assert list_validated_versions(session) == []
    with pytest.raises(LookupError):
        read_for_index(session, tmp_path, version_id=second.id)


def test_history_citations_and_purge(prepared_database, tmp_path):
    session, user, admin, document = prepared_database
    version = deposit(session, tmp_path, document, user, "V1")
    validate_version(session, actor_id=admin.id, version_id=version.id)
    citation = CitationInput(version.id, page=2, excerpt="Extrait fictif", rank=1)
    with pytest.raises(ValueError, match="Page absente"):
        save_interaction(
            session, user_id=user.id, question="Question masquée", answer="Réponse fictive",
            citations=(CitationInput(version.id, page=3, excerpt="Page absente", rank=1),),
        )
    old = save_interaction(
        session, user_id=user.id, question="Question masquée", answer="Réponse fictive",
        citations=(citation,),
    )
    recent = save_interaction(
        session, user_id=admin.id, question="Autre question", answer="Autre réponse",
        citations=(citation,),
    )
    now = datetime.now(UTC)
    old.created_at = now - timedelta(days=31)
    recent.created_at = now - timedelta(days=30)
    assert [i.id for i in list_history(session, user_id=user.id)] == [old.id]
    assert [i.id for i in list_history(session, user_id=admin.id)] == [recent.id]
    assert list_citations(session, user_id=admin.id, interaction_id=old.id) == []
    saved, = list_citations(session, user_id=user.id, interaction_id=old.id)
    assert (saved.document_version_id, saved.page, saved.excerpt, saved.rank) == (
        version.id, 2, "Extrait fictif", 1,
    )
    assert purge_history(session, retention_days=30, now=now) == 1
    assert list(session.scalars(select(Interaction.id))) == [recent.id]
    assert list(session.scalars(select(Citation.interaction_id))) == [recent.id]
