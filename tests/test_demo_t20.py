"""Focused tests for the read-only T20 preflight helpers."""

import hashlib
import importlib.util
import json
import os
import shutil
import socket
import subprocess
import sys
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


def test_preflight_uses_the_t16_report_measured_after_a3():
    data = demo_t20.read_report(demo_t20.T16_REPORT)
    assert {demo_t20.T16_REPORT, demo_t20.T16_REPORT.with_suffix(".md")} <= set(demo_t20.PHASE_FILES)
    assert data["metadata"]["generation_model"] == "qwen2.5:1.5b-instruct"
    assert {case["id"] for case in data["results"] if case["kind"] == "ambiguous" and case["passed"]} == {"A01", "A02", "A03"}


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


ROOT = SCRIPT.parents[1]
T02_CSV = ROOT / "data/risques-hygiene/catalogue_sources/catalogue_T02.csv"
CORPUS = Path(os.getenv("T20_CORPUS_DIR", ROOT.parent / "corpus"))
needs_corpus = pytest.mark.skipif(not (CORPUS / "risques-hygiene").is_dir(), reason="corpus local absent")


def run_script(*args, env=None):
    return subprocess.run([sys.executable, str(SCRIPT), *args], capture_output=True, text=True,
                          encoding="utf-8", timeout=120, cwd=ROOT, env={**os.environ, **(env or {})})


def demo_env(url, tmp_path):
    storage, chroma = tmp_path / "t20_demo_storage", tmp_path / "t20_demo_chroma"
    storage.mkdir()
    chroma.mkdir()
    (storage / "a.pdf").write_bytes(b"%PDF-")
    (chroma / "chroma.sqlite3").write_bytes(b"")
    return {
        "DATABASE_URL": url,
        "TEST_DATABASE_URL": "postgresql+psycopg://localhost:5432/sante_t20_demo_test",
        "JWT_SECRET": "x" * 40, "POSTGRES_PASSWORD": "placeholder",
        "DOCUMENT_STORAGE_DIR": str(storage), "CHROMA_PERSIST_DIRECTORY": str(chroma),
    }


def closed_port():
    with socket.socket() as probe:
        probe.bind(("127.0.0.1", 0))
        return probe.getsockname()[1]


def test_real_t02_catalogue_has_valid_hashes():
    raw = T02_CSV.read_bytes()
    assert raw.startswith(b"\xef\xbb\xbf") and b"\r" not in raw
    result = subprocess.run([sys.executable, str(ROOT / "data/risques-hygiene/scripts/verifier_catalogue.py")],
                            capture_output=True, text=True, encoding="utf-8", timeout=60)
    assert result.returncode == 0, result.stdout
    assert raw.decode("utf-8-sig").splitlines()[0].endswith(";sha256")


@needs_corpus
def test_real_command_counts_t02_pages_and_names_absent_lots(tmp_path):
    shutil.copytree(CORPUS / "risques-hygiene", tmp_path / "risques-hygiene")
    result = run_script("--corpus-only", "--corpus-dir", str(tmp_path))
    assert result.returncode == 0, result.stderr
    assert "5 PDF" in result.stdout
    assert "lots absents : T01 (definition-mesure), T03 (traitements-suivi)" in result.stdout


def test_full_mode_requires_the_three_lots(tmp_path):
    corpus = tmp_path / "corpus"
    (corpus / "traitements-suivi").mkdir(parents=True)
    env = demo_env("postgresql+psycopg://localhost:5432/sante_t20_demo", tmp_path)
    result = run_script("--corpus-dir", str(corpus), env=env)
    assert result.returncode == 1
    assert "exige les 3 lots" in result.stderr
    assert "T01 (definition-mesure), T02 (risques-hygiene)" in result.stderr


def test_audit_rejects_unreachable_database_without_leaking_settings(tmp_path, monkeypatch):
    monkeypatch.setattr(demo_t20, "split_lots", lambda _root: (demo_t20.EXPECTED_LOTS, []))
    monkeypatch.setattr(demo_t20, "verify_corpus", lambda *_args: 14)
    env = demo_env(f"postgresql+psycopg://sante:motdepasse@127.0.0.1:{closed_port()}/sante_t20_demo", tmp_path)
    with pytest.raises(ValueError, match="sante_t20_demo injoignable") as error:
        demo_t20.audit(env=env, corpus_root=tmp_path)
    assert "motdepasse" not in str(error.value)


@pytest.mark.skipif(not os.getenv("TEST_DATABASE_URL"), reason="TEST_DATABASE_URL absente")
def test_missing_database_is_rejected():
    url = os.environ["TEST_DATABASE_URL"].rsplit("/", 1)[0] + "/base_t20_demo_inexistante"
    with pytest.raises(ValueError, match="base_t20_demo_inexistante injoignable"):
        demo_t20.read_database_counts(url)


@pytest.mark.parametrize("key,value,message", [
    ("documents", 15, "15 documents au lieu de 14"),
    ("versions_validees", 13, "13 versions validées au lieu de 14"),
    ("passages_chroma", 0, "0 passages ChromaDB au lieu de 481"),
])
def test_audit_rejects_unexpected_counts(tmp_path, monkeypatch, key, value, message):
    counts = {"documents": 14, "versions_validees": 14, "passages_chroma": 481, key: value}
    monkeypatch.setattr(demo_t20, "split_lots", lambda _root: (demo_t20.EXPECTED_LOTS, []))
    monkeypatch.setattr(demo_t20, "verify_corpus", lambda *_args: 14)
    monkeypatch.setattr(demo_t20, "read_database_counts", lambda _url: dict(counts))
    monkeypatch.setattr(demo_t20, "compter_passages", lambda *_args: counts["passages_chroma"])
    env = demo_env("postgresql+psycopg://localhost:5432/sante_t20_demo", tmp_path)
    with pytest.raises(ValueError, match=message):
        demo_t20.audit(env=env, corpus_root=tmp_path)


def test_live_url_comes_from_env_file_unless_overridden(tmp_path, monkeypatch):
    (tmp_path / ".env").write_text("ASSISTANT_API_BASE_URL=http://127.0.0.1:8001\n", encoding="utf-8")
    monkeypatch.setattr(demo_t20, "ROOT", tmp_path)
    monkeypatch.delenv("ASSISTANT_API_BASE_URL", raising=False)
    assert demo_t20.local_settings()["ASSISTANT_API_BASE_URL"] == "http://127.0.0.1:8001"
    monkeypatch.setenv("ASSISTANT_API_BASE_URL", "http://127.0.0.1:9000")
    assert demo_t20.local_settings()["ASSISTANT_API_BASE_URL"] == "http://127.0.0.1:9000"
