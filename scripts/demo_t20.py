"""Read-only preflight for the T20 healthcare demo.

    python scripts/demo_t20.py
    python scripts/demo_t20.py --live

The default mode checks committed evidence and local prerequisites. It never
starts services or changes application data. Live mode adds only a health GET.
"""

import argparse
import csv
import hashlib
import json
import os
import re
import sys
from collections.abc import Mapping
from pathlib import Path
from urllib.parse import urlsplit
from urllib.error import HTTPError, URLError
from urllib.request import Request, urlopen

ROOT = Path(__file__).resolve().parents[1]
PHASE_FILES = (
    ROOT / "docs/guide_utilisateur.md",
    ROOT / "docs/guide_administrateur.md",
    ROOT / "docs/dossier_technique.md",
    ROOT / "docs/t16.md",
    ROOT / "docs/t17.md",
    ROOT / "docs/recette_t17/pytest_t17.txt",
    ROOT / "docs/recette_t17/bilan_anomalies.md",
    ROOT / "docs/t18.md",
    ROOT / "data/evaluation/rapport_t16_20261223T104306Z.json",
    ROOT / "data/evaluation/rapport_t16_20261223T104306Z.md",
)
STEPS = (
    "00:00  Périmètre informatif et statut de répétition",
    "00:40  Connexion avec un compte lecteur fictif",
    "01:00  Catalogue validé et ouverture d'une source",
    "01:40  Recherche sémantique, sans génération",
    "02:10  Question documentaire, réponse et PDF cités",
    "03:30  Historique personnel et libellé conservé",
    "03:50  Résumé et classification, si le modèle répond",
    "04:40  Refus d'une demande de diagnostic ou d'urgence",
    "05:10  Connexion administrateur et dépôt d'un PDF fictif",
    "06:00  Revue, validation et synchronisation de l'index",
    "06:50  Retrait du document de démonstration",
    "07:20  Résultats mesurés, limites et statut de la répétition",
)


def read_env(path: Path) -> dict[str, str]:
    """Read simple .env assignments without evaluating shell syntax."""
    values: dict[str, str] = {}
    if not path.is_file():
        return values
    for line in path.read_text(encoding="utf-8").splitlines():
        line = line.strip()
        if not line or line.startswith("#") or "=" not in line:
            continue
        name, _, value = line.partition("=")
        values[name.strip()] = value.strip().strip(chr(39) + chr(34))
    return values


def read_report(path: Path) -> dict:
    try:
        value = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, UnicodeError, json.JSONDecodeError) as exc:
        raise ValueError(f"Rapport T16 illisible : {path.relative_to(ROOT)}") from exc
    if not isinstance(value, dict):
        raise ValueError("Le rapport T16 doit contenir un objet JSON.")
    return value


def verify_corpus(corpus_root: Path, catalogue_root: Path) -> int:
    expected_lots = {"definition-mesure": 5, "risques-hygiene": 5, "traitements-suivi": 4}
    checked_files = 0
    for lot, expected_count in expected_lots.items():
        catalogue_dir = catalogue_root / lot / "catalogue_sources"
        matches = list(catalogue_dir.glob("catalogue_T*.csv"))
        if len(matches) != 1:
            raise ValueError(f"Catalogue {lot} absent ou ambigu dans {catalogue_dir}")
        with matches[0].open(encoding="utf-8-sig", newline="") as source:
            rows = list(csv.DictReader(source, delimiter=";"))
        if len(rows) != expected_count:
            raise ValueError(f"{lot} : {len(rows)} documents au catalogue, {expected_count} attendus.")
        for row in rows:
            filename = row.get("nom_fichier", "")
            expected_hash = row.get("sha256", "").strip().lower()
            if not filename or Path(filename).name != filename:
                raise ValueError(f"Nom de PDF invalide dans le catalogue {lot}.")
            pdf_path = corpus_root / lot / "documents_originaux" / filename
            if not pdf_path.is_file():
                raise ValueError(f"PDF manquant dans le corpus {lot} : {filename}")
            if not re.fullmatch(r"[0-9a-f]{64}", expected_hash):
                raise ValueError(f"Empreinte SHA-256 absente ou invalide au catalogue : {filename}")
            if hashlib.sha256(pdf_path.read_bytes()).hexdigest() != expected_hash:
                raise ValueError(f"Empreinte différente de celle du catalogue : {filename}")
            checked_files += 1
    return checked_files


def audit(env: Mapping[str, str] | None = None, corpus_root: Path | None = None) -> list[str]:
    missing = [str(path.relative_to(ROOT)) for path in PHASE_FILES if not path.is_file()]
    if missing:
        raise ValueError("Livrables absents : " + ", ".join(missing))

    report_path = ROOT / "data/evaluation/rapport_t16_20261223T104306Z.json"
    data = read_report(report_path)
    metadata = data.get("metadata", {})
    required_metadata = {"git_commit", "generation_model", "embedding_model", "indexed_passages", "indexed_documents"}
    if not isinstance(metadata, dict) or not required_metadata <= metadata.keys():
        raise ValueError("Le rapport T16 ne contient pas toutes ses métadonnées.")
    if metadata["indexed_documents"] != 14 or metadata["indexed_passages"] != 481:
        raise ValueError("Les volumes du rapport T16 ne correspondent pas au jeu de démonstration attendu (14 documents, 481 passages).")
    if not isinstance(data.get("metrics"), dict) or not isinstance(data.get("results"), list):
        raise ValueError("Le rapport T16 ne contient pas les résultats détaillés attendus.")

    if env is None:
        env = {**read_env(ROOT / ".env"), **os.environ}
    required_settings = ("DATABASE_URL", "TEST_DATABASE_URL", "JWT_SECRET", "POSTGRES_PASSWORD")
    missing_settings = [name for name in required_settings if not (env.get(name) or os.getenv(name))]
    if missing_settings:
        raise ValueError("Configuration démo incomplète : " + ", ".join(missing_settings))
    database_name = urlsplit(env["DATABASE_URL"]).path.strip("/").lower()
    test_database_name = urlsplit(env.get("TEST_DATABASE_URL", "")).path.strip("/").lower()
    if "t20_demo" not in database_name or "t20_demo" not in test_database_name or database_name == test_database_name:
        raise ValueError("DATABASE_URL et TEST_DATABASE_URL doivent viser deux bases dédiées contenant t20_demo dans leur nom.")

    if corpus_root is None:
        corpus_root = Path(os.getenv("T20_CORPUS_DIR", ROOT.parent / "corpus"))
    if not corpus_root.is_dir():
        raise ValueError(f"Corpus hors Git absent : {corpus_root}")
    pdf_count = verify_corpus(corpus_root, ROOT / "data")

    lines = [
        "Guides utilisateur, administrateur, technique et rapports T16–T18 présents.",
        f"Corpus local vérifié : {pdf_count} PDF dont les empreintes correspondent aux catalogues.",
        f"Référence mesurée T16 : {metadata['indexed_documents']} documents, {metadata['indexed_passages']} passages.",
        f"Référence T16 : commit {metadata['git_commit']}, génération {metadata['generation_model']}, embeddings {metadata['embedding_model']}.",
        *STEPS,
    ]
    storage_setting = env.get("DOCUMENT_STORAGE_DIR", "")
    chroma_setting = env.get("CHROMA_PERSIST_DIRECTORY", "")
    if not storage_setting or not chroma_setting:
        raise ValueError("DOCUMENT_STORAGE_DIR et CHROMA_PERSIST_DIRECTORY doivent être définis pour T20.")
    storage_path = Path(storage_setting)
    chroma_path = Path(chroma_setting)
    if not storage_path.is_absolute():
        storage_path = ROOT / storage_path
    if not chroma_path.is_absolute():
        chroma_path = ROOT / chroma_path
    storage_path = storage_path.resolve()
    chroma_path = chroma_path.resolve()
    storage_parts = {part.lower() for part in storage_path.parts}
    chroma_parts = {part.lower() for part in chroma_path.parts}
    if "t20_demo_storage" not in storage_parts or "t20_demo_chroma" not in chroma_parts:
        raise ValueError("DOCUMENT_STORAGE_DIR doit contenir le dossier dédié t20_demo_storage et CHROMA_PERSIST_DIRECTORY le dossier t20_demo_chroma.")
    if storage_path == chroma_path or storage_path in chroma_path.parents or chroma_path in storage_path.parents:
        raise ValueError("Les chemins de stockage documentaire et ChromaDB doivent rester séparés.")
    if not any(storage_path.rglob("*.pdf")):
        raise ValueError("Aucun PDF indexé détecté dans DOCUMENT_STORAGE_DIR.")
    if not chroma_path.is_dir() or not any(chroma_path.iterdir()):
        raise ValueError("Index ChromaDB absent ou vide.")
    return lines


def check_live(base_url: str) -> str:
    try:
        request = Request(base_url.rstrip("/") + "/api/v1/health")
        with urlopen(request, timeout=3.0) as response:
            body = json.loads(response.read().decode("utf-8"))
    except HTTPError as exc:
        raise ValueError(f"Le contrôle de santé a échoué (HTTP {exc.code}).") from exc
    except (URLError, TimeoutError, OSError, UnicodeError, json.JSONDecodeError) as exc:
        raise ValueError("API injoignable pour le contrôle de santé.") from exc
    if body != {"status": "ok"}:
        raise ValueError("La réponse de /api/v1/health ne correspond pas au contrat attendu.")
    return f"API disponible : {base_url.rstrip('/')} — /api/v1/health HTTP 200."


def scrub(text: str) -> str:
    """Hide connection strings and secret assignments in printed output."""
    masked = []
    for line in text.splitlines():
        if "=" not in line:
            masked.append(line)
            continue
        key, _, value = line.partition("=")
        lowered_key = key.lower()
        sensitive = any(marker in lowered_key for marker in ("password", "secret", "token", "api_key", "apikey"))
        connection = "postgresql://" in value.lower() or "postgresql+psycopg://" in value.lower() or "postgres://" in value.lower()
        masked.append(key + "=[masque]" if sensitive or connection else line)
    return "\n".join(masked)


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--live", action="store_true", help="Effectuer également un GET /api/v1/health.")
    args = parser.parse_args()
    try:
        lines = audit()
        if args.live:
            lines.append(check_live(os.getenv("ASSISTANT_API_BASE_URL", "http://127.0.0.1:8000")))
    except (OSError, ValueError) as exc:
        print(f"T20 : ÉCHEC : {scrub(str(exc))}", file=sys.stderr)
        return 1

    print("T20 : PRÉVOL RÉUSSI")
    for line in lines:
        print(f"- {scrub(line)}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
