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
        catalogue_dir.mkdir(parents=True)
        pdf_dir.mkdir(parents=True)
        rows = ["id_document;nom_fichier;sha256"]
        for number in range(1, count + 1):
            filename = f"{code}_{number}.pdf"
            contents = f"faux PDF {code} {number}".encode()
            (pdf_dir / filename).write_bytes(contents)
            rows.append(f"{code}_{number};{filename};{hashlib.sha256(contents).hexdigest()}")
        (catalogue_dir / f"catalogue_{code}.csv").write_text("\n".join(rows), encoding="utf-8")

    assert demo_t20.verify_corpus(corpus_root, data_root) == 14

    changed_pdf = corpus_root / "definition-mesure" / "documents_originaux" / "T01_1.pdf"
    changed_pdf.write_bytes(b"modified")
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
