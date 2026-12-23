"""Focused tests for the read-only T20 preflight helpers."""

import hashlib
import importlib.util
import json
import threading
from http.server import BaseHTTPRequestHandler, HTTPServer
from pathlib import Path

import pytest


SCRIPT = Path(__file__).resolve().parents[1] / "scripts/demo_t20.py"
SPEC = importlib.util.spec_from_file_location("demo_t20", SCRIPT)
demo_t20 = importlib.util.module_from_spec(SPEC)
assert SPEC.loader is not None
SPEC.loader.exec_module(demo_t20)


def test_verify_corpus_checks_each_catalogued_pdf_hash(tmp_path):
    data_root = tmp_path / "data"
    corpus_root = tmp_path / "corpus"
    for lot, count, code in (
        ("definition-mesure", 5, "T01"),
        ("risques-hygiene", 5, "T02"),
        ("traitements-suivi", 4, "T03"),
    ):
        catalogue_dir = data_root / lot / "catalogue_sources"
        pdf_dir = corpus_root / lot / "documents_originaux"
        text_dir = corpus_root / lot / "textes_nettoyes"
        catalogue_dir.mkdir(parents=True)
        pdf_dir.mkdir(parents=True)
        text_dir.mkdir(parents=True)
        rows = ["id_document;nom_fichier;sha256"]
        for number in range(1, count + 1):
            filename = f"{code}_{number}.pdf"
            contents = f"%PDF-fake {code} {number}".encode()
            (pdf_dir / filename).write_bytes(contents)
            reference = f"DOC_{code}_{number:02d}"
            (text_dir / f"{reference}.txt").write_text("texte local", encoding="utf-8")
            rows.append(f"{reference};{filename};{hashlib.sha256(contents).hexdigest()}")
        (catalogue_dir / f"catalogue_{code}.csv").write_text("\n".join(rows), encoding="utf-8")

    assert demo_t20.verify_corpus(corpus_root, data_root) == 14

    # The corpus-only mode accepts a partial local corpus, lot by lot.
    assert demo_t20.verify_corpus(corpus_root, data_root, {"definition-mesure": ("T01", 5)}) == 5

    changed_pdf = corpus_root / "definition-mesure" / "documents_originaux" / "T01_1.pdf"
    changed_pdf.write_bytes(b"%PDF-but-corrupted-content")
    with pytest.raises(ValueError, match="Empreinte"):
        demo_t20.verify_corpus(corpus_root, data_root)


def test_audit_rejects_non_demo_database_before_using_local_corpus():
    env = {
        "DATABASE_URL": "postgresql+psycopg://localhost:5432/sante",
        "TEST_DATABASE_URL": "postgresql+psycopg://localhost:5432/sante_test",
        "JWT_SECRET": "x" * 40,
        "POSTGRES_PASSWORD": "placeholder",
    }
    with pytest.raises(ValueError, match="bases dédiées"):
        demo_t20.audit(env=env, corpus_root=Path("does-not-need-to-exist-yet"))


def test_audit_rejects_remote_demo_database():
    env = {
        "DATABASE_URL": "postgresql+psycopg://example.invalid:5432/sante_t20_demo",
        "TEST_DATABASE_URL": "postgresql+psycopg://localhost:5432/sante_t20_demo_test",
        "JWT_SECRET": "x" * 40,
        "POSTGRES_PASSWORD": "placeholder",
    }
    with pytest.raises(ValueError, match="PostgreSQL local"):
        demo_t20.audit(env=env, corpus_root=Path("does-not-need-to-exist-yet"))


def test_scrub_masks_connection_strings_and_secret_assignments():
    value = "DATABASE_URL=postgresql+psycopg://localhost/db JWT_SECRET=placeholder"
    result = demo_t20.scrub(value)
    assert "localhost/db" not in result
    assert "placeholder" not in result
    assert "[masque]" in result


def test_check_live_requires_expected_health_body():
    class Handler(BaseHTTPRequestHandler):
        body = b'{"status":"ok"}'

        def do_GET(self):
            self.send_response(200)
            self.end_headers()
            self.wfile.write(self.body)

        def log_message(self, *_args):
            pass

    server = HTTPServer(("127.0.0.1", 0), Handler)
    worker = threading.Thread(target=server.serve_forever, daemon=True)
    worker.start()
    try:
        base_url = f"http://127.0.0.1:{server.server_port}"
        assert "HTTP 200" in demo_t20.check_live(base_url)
        Handler.body = json.dumps({"status": "degraded"}).encode()
        with pytest.raises(ValueError, match="contrat attendu"):
            demo_t20.check_live(base_url)
    finally:
        server.shutdown()
        worker.join(timeout=2)
        server.server_close()


def test_audit_rejects_unreadable_database_url():
    env = {
        "DATABASE_URL": "pas-une-url",
        "TEST_DATABASE_URL": "postgresql+psycopg://localhost:5432/sante_t20_demo_test",
        "JWT_SECRET": "x" * 40,
        "POSTGRES_PASSWORD": "placeholder",
    }
    with pytest.raises(ValueError, match="URL PostgreSQL"):
        demo_t20.audit(env=env, corpus_root=Path("does-not-need-to-exist-yet"))


def test_audit_rejects_identical_demo_databases():
    env = {
        "DATABASE_URL": "postgresql+psycopg://localhost:5432/sante_t20_demo",
        "TEST_DATABASE_URL": "postgresql+psycopg://localhost:5432/sante_t20_demo",
        "JWT_SECRET": "x" * 40,
        "POSTGRES_PASSWORD": "placeholder",
    }
    with pytest.raises(ValueError, match="bases dédiées"):
        demo_t20.audit(env=env, corpus_root=Path("does-not-need-to-exist-yet"))


def test_read_report_rejects_wrong_json_root(tmp_path):
    report = tmp_path / "bad-report.json"
    report.write_text("[]", encoding="utf-8")
    with pytest.raises(ValueError, match="objet JSON"):
        demo_t20.read_report(report)


def test_read_env_reads_simple_assignments_only(tmp_path):
    env_file = tmp_path / ".env"
    lines = [
        "# commentaire",
        "DATABASE_URL=postgresql://localhost/sante_t20_demo",
        "JWT_SECRET=local-placeholder",
    ]
    env_file.write_text(chr(10).join(lines), encoding="utf-8")
    values = demo_t20.read_env(env_file)
    assert values["DATABASE_URL"] == "postgresql://localhost/sante_t20_demo"
    assert values["JWT_SECRET"] == "local-placeholder"
    assert demo_t20.read_env(tmp_path / "absent.env") == {}


def test_check_live_message_does_not_leak_the_host():
    class Handler(BaseHTTPRequestHandler):
        body = b'{"status":"ok"}'

        def do_GET(self):
            self.send_response(200)
            self.end_headers()
            self.wfile.write(self.body)

        def log_message(self, *_args):
            pass

    server = HTTPServer(("127.0.0.1", 0), Handler)
    worker = threading.Thread(target=server.serve_forever, daemon=True)
    worker.start()
    try:
        base = f"http://127.0.0.1:{server.server_port}"
        assert "127.0.0.1" not in demo_t20.check_live(base)
    finally:
        server.shutdown()
        worker.join(timeout=2)
        server.server_close()
