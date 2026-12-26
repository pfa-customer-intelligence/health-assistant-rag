from uuid import uuid4

import pytest

from backend.models.documents import read_file
from backend.models.history import purge_history
from backend.models.tables import DocumentVersion
from backend.models.session import database_url, storage_root


def test_database_url_preserves_sslmode(monkeypatch):
    monkeypatch.setenv("T04_UNIT_URL", "postgresql+psycopg://localhost/example?sslmode=require")
    assert database_url("T04_UNIT_URL").query["sslmode"] == "require"


def test_storage_root_reads_environment(monkeypatch, tmp_path):
    monkeypatch.setenv("DOCUMENT_STORAGE_DIR", str(tmp_path))
    assert storage_root() == tmp_path


@pytest.mark.parametrize("outside", ["../outside.pdf", "/outside.pdf"])
def test_read_rejects_paths_outside_storage(tmp_path, outside):
    version = DocumentVersion(id=uuid4(), file_path=outside)
    with pytest.raises(ValueError, match="hors du stockage"):
        read_file(tmp_path, version)


def test_read_rejects_symlink_outside_storage(tmp_path):
    root = tmp_path / "storage"
    root.mkdir()
    outside = tmp_path / "outside.pdf"
    outside.write_bytes(b"outside")
    (root / "link.pdf").symlink_to(outside)
    with pytest.raises(ValueError, match="hors du stockage"):
        read_file(root, DocumentVersion(file_path="link.pdf"))


def test_purge_requires_positive_retention():
    with pytest.raises(ValueError, match="positive"):
        purge_history(None, retention_days=0)
