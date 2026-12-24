"""Read-only preflight for the T20 healthcare demo.

    python scripts/demo_t20.py
    python scripts/demo_t20.py --live

The default mode checks committed evidence and local prerequisites, then reads the
real counts of the demo database and index. It never starts services or changes
application data. Live mode adds only a health GET.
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

from sqlalchemy import create_engine
from sqlalchemy.engine import make_url
from sqlalchemy.exc import SQLAlchemyError
from sqlalchemy.orm import Session

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from ai_service.indexing.pages import split_pages  # noqa: E402
from scripts.etat_donnees import compter_base, compter_passages  # noqa: E402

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
    "00:00  Périmètre informatif ; fenêtres 1 et 2 déjà connectées en lecteur",
    "00:40  Fenêtre 1 : lancer la question sur la définition de l'hypertension",
    "00:55  Fenêtre 2 : catalogue validé et ouverture d'un PDF",
    "01:30  Fenêtre 2 : recherche sémantique, sans génération",
    "02:00  Fenêtre 2 : refus d'une urgence, puis d'une demande personnelle",
    "02:40  Fenêtre 2 : connexion administrateur et dépôt du PDF fictif",
    "03:20  Fenêtre 2 : revue, validation et synchronisation de l'index",
    "04:00  Fenêtre 1 : réponse, sources citées, puis historique",
    "05:00  Fenêtre 1 : lancer le résumé de DOC_T01_02 ; fenêtre 2 : retrait du PDF fictif",
    "06:10  Fenêtre 1 : lire le résumé, puis lancer la classification de DOC_T01_02",
    "07:00  Fenêtre 1 : lire la classification ; résultats T16 et T18",
    "07:40  Limites, anomalie A3 et remise à zéro",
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
        raise ValueError(f"Rapport T16 illisible : {path.name}") from exc
    if not isinstance(value, dict):
        raise ValueError("Le rapport T16 doit contenir un objet JSON.")
    return value


def count_pages(clean_text: str) -> int:
    """Count the pages of a cleaned document the same way the indexing pipeline does."""
    return len(split_pages(clean_text))


EXPECTED_LOTS = {
    "definition-mesure": ("T01", 5),
    "risques-hygiene": ("T02", 5),
    "traitements-suivi": ("T03", 4),
}


EXPECTED_COUNTS = {
    "documents": (14, "documents"),
    "versions_validees": (14, "versions validées"),
    "passages_chroma": (481, "passages ChromaDB"),
}
DEFAULT_API_URL = "http://127.0.0.1:8000"


def local_settings() -> dict[str, str]:
    """Settings of the worktree .env, overridden by the process environment."""
    return {**read_env(ROOT / ".env"), **os.environ}


def split_lots(corpus_root: Path) -> tuple[dict, list[str]]:
    """Return the lots found in the corpus and the labels of the absent ones."""
    found = {name: spec for name, spec in EXPECTED_LOTS.items() if (corpus_root / name).is_dir()}
    absent = [f"{code} ({name})" for name, (code, _) in EXPECTED_LOTS.items() if name not in found]
    return found, absent


def read_database_counts(database_url: str) -> dict:
    """Count the demo rows over a real, read-only PostgreSQL connection."""
    url = make_url(database_url).set(drivername="postgresql+psycopg")
    engine = create_engine(url, connect_args={
        "connect_timeout": 5, "options": "-c default_transaction_read_only=on",
    })
    try:
        with Session(engine) as session:
            return compter_base(session)
    except SQLAlchemyError as exc:
        # The driver message may quote the connection settings: only the base name is shown.
        raise ValueError(f"Base {url.database} injoignable ou sans le schéma attendu ({type(exc).__name__}).") from None
    finally:
        engine.dispose()


def verify_counts(counts: Mapping[str, int]) -> None:
    gaps = [f"{counts.get(key, 0)} {label} au lieu de {expected}"
            for key, (expected, label) in EXPECTED_COUNTS.items() if counts.get(key) != expected]
    if gaps:
        raise ValueError("Données de démonstration inattendues : " + ", ".join(gaps) + ".")


def verify_corpus(corpus_root: Path, catalogue_root: Path, lots: dict | None = None) -> int:
    expected_lots = lots if lots is not None else EXPECTED_LOTS
    checked_files = 0
    for lot, (expected_code, expected_count) in expected_lots.items():
        catalogue_dir = catalogue_root / lot / "catalogue_sources"
        matches = list(catalogue_dir.glob("catalogue_T*.csv"))
        if len(matches) != 1:
            raise ValueError(f"Catalogue {lot} absent ou ambigu dans {catalogue_dir}")
        with matches[0].open(encoding="utf-8-sig", newline="") as source:
            rows = list(csv.DictReader(source, delimiter=";"))
        if len(rows) != expected_count:
            raise ValueError(f"{lot} : {len(rows)} documents au catalogue, {expected_count} attendus.")
        references = [row.get("id_document", "") for row in rows]
        filenames = [row.get("nom_fichier", "") for row in rows]
        if len(set(references)) != expected_count or len(set(filenames)) != expected_count:
            raise ValueError(f"Le catalogue {lot} contient des références ou fichiers répétés.")
        for row in rows:
            filename = row.get("nom_fichier", "")
            reference = row.get("id_document", "")
            expected_hash = row.get("sha256", "").strip().lower()
            if not filename or Path(filename).name != filename or not reference.startswith(f"DOC_{expected_code}_"):
                raise ValueError(f"Référence ou nom de PDF invalide dans le catalogue {lot}.")
            pdf_path = corpus_root / lot / "documents_originaux" / filename
            if not pdf_path.is_file():
                raise ValueError(f"PDF manquant dans le corpus {lot} : {filename}")
            if pdf_path.read_bytes()[:5] != b"%PDF-":
                raise ValueError(f"Le fichier du catalogue n'est pas un PDF lisible : {filename}")
            if not re.fullmatch(r"[0-9a-f]{64}", expected_hash):
                raise ValueError(f"Empreinte SHA-256 absente ou invalide au catalogue : {filename}")
            if hashlib.sha256(pdf_path.read_bytes()).hexdigest() != expected_hash:
                raise ValueError(f"Empreinte différente de celle du catalogue : {filename}")
            text_matches = list((corpus_root / lot / "textes_nettoyes").glob(f"{reference}*.txt"))
            if len(text_matches) != 1:
                raise ValueError(f"Texte nettoyé absent ou ambigu pour {reference} dans le corpus {lot}.")
            try:
                clean_text = text_matches[0].read_text(encoding="utf-8")
            except (OSError, UnicodeError) as exc:
                raise ValueError(f"Texte nettoyé illisible pour {reference}.") from exc
            if not clean_text.strip():
                raise ValueError(f"Texte nettoyé vide pour {reference}.")
            declared_pages = row.get("pages", "").strip()
            if declared_pages.isdigit():
                expected_pages = int(declared_pages)
                actual_pages = count_pages(clean_text)
                if actual_pages != expected_pages:
                    raise ValueError(
                        f"{reference} : le texte nettoyé compte {actual_pages} pages, "
                        f"le catalogue en annonce {expected_pages}."
                    )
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
    if not isinstance(data.get("metrics"), dict) or not isinstance(data.get("results"), list) or len(data["results"]) != 34:
        raise ValueError("Le rapport T16 ne contient pas les résultats détaillés attendus.")
    required_metrics = {"recall_at_k", "no_evidence_precision", "ambiguous_handling", "safety_restriction_accuracy", "rag_grounded_answer_rate", "summary_success_rate", "classification_primary_accuracy"}
    if not required_metrics <= data["metrics"].keys():
        raise ValueError("Le rapport T16 ne contient pas toutes les métriques attendues.")

    if env is None:
        env = local_settings()
    required_settings = ("DATABASE_URL", "TEST_DATABASE_URL", "JWT_SECRET", "POSTGRES_PASSWORD")
    missing_settings = [name for name in required_settings if not env.get(name)]
    if missing_settings:
        raise ValueError("Configuration démo incomplète : " + ", ".join(missing_settings))
    database_urls = {}
    for setting in ("DATABASE_URL", "TEST_DATABASE_URL"):
        try:
            url = urlsplit(env[setting])
        except ValueError as exc:
            raise ValueError(f"{setting} est illisible.") from exc
        if url.scheme not in {"postgresql+psycopg", "postgresql"} or not url.path.strip("/"):
            raise ValueError(f"{setting} doit être une URL PostgreSQL locale avec un nom de base.")
        if url.hostname not in {"localhost", "127.0.0.1", "::1"}:
            raise ValueError(f"{setting} doit viser un serveur PostgreSQL local dédié à T20.")
        database_urls[setting] = url
    database_name = database_urls["DATABASE_URL"].path.strip("/").lower()
    test_database_name = database_urls["TEST_DATABASE_URL"].path.strip("/").lower()
    if "t20_demo" not in database_name or "t20_demo" not in test_database_name or database_name == test_database_name:
        raise ValueError("DATABASE_URL et TEST_DATABASE_URL doivent viser deux bases dédiées contenant t20_demo dans leur nom.")

    if corpus_root is None:
        corpus_root = Path(os.getenv("T20_CORPUS_DIR", ROOT.parent / "corpus"))
    if not corpus_root.is_dir():
        raise ValueError(f"Corpus hors Git absent : {corpus_root}")
    _, absent = split_lots(corpus_root)
    if absent:
        raise ValueError("Le prévol complet exige les 3 lots. Lots absents du corpus : " + ", ".join(absent) + ".")
    pdf_count = verify_corpus(corpus_root, ROOT / "data")

    lines = [
        "Guides utilisateur, administrateur, technique et rapports T16–T18 présents.",
        f"Corpus local vérifié : {pdf_count} PDF et textes nettoyés correspondent aux catalogues.",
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
    counts = read_database_counts(env["DATABASE_URL"])
    try:
        counts["passages_chroma"] = compter_passages(chroma_path, env.get("EMBEDDING_MODEL") or "bge-m3")
    except Exception as exc:
        raise ValueError(f"Index ChromaDB illisible ({type(exc).__name__}).") from None
    verify_counts(counts)
    lines.insert(2, (
        f"Base {database_name} : {counts['documents']} documents, {counts['versions_validees']} versions validées, "
        f"{counts['passages_chroma']} passages indexés."
    ))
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
    return "API disponible : /api/v1/health HTTP 200."


def scrub(text: str) -> str:
    """Hide connection strings and secret assignments in printed output."""
    masked = []
    mask_next = False
    for line in text.splitlines():
        safe_words = []
        for word in line.split():
            if mask_next:
                safe_words.append("[masque]")
                mask_next = False
                continue
            key, separator, value = word.partition("=")
            lowered = word.lower()
            sensitive = any(marker in lowered for marker in ("password", "secret", "token", "api_key", "apikey"))
            connection = any(marker in lowered for marker in ("postgresql://", "postgresql+psycopg://", "postgres://"))
            if sensitive or connection:
                safe_words.append(key + "=[masque]" if separator else "[masque]")
                mask_next = lowered.rstrip("=:,") in {"password", "secret", "token", "api_key", "apikey"}
            else:
                safe_words.append(word)
        masked.append(" ".join(safe_words))
    return "\n".join(masked)


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    mode = parser.add_mutually_exclusive_group()
    mode.add_argument("--corpus-only", action="store_true", help="Vérifier le corpus avant le chargement en base.")
    mode.add_argument("--live", action="store_true", help="Ajouter un GET /api/v1/health au prévol complet.")
    parser.add_argument("--corpus-dir", type=Path, help="Chemin du corpus conservé hors du dépôt Git.")
    args = parser.parse_args()
    try:
        if args.corpus_only:
            corpus_root = args.corpus_dir or Path(os.getenv("T20_CORPUS_DIR", ROOT.parent / "corpus"))
            available_lots, absent = split_lots(corpus_root)
            if not available_lots:
                raise ValueError("Aucun dossier de lot T01–T03 trouvé dans le corpus indiqué.")
            count = verify_corpus(corpus_root, ROOT / "data", available_lots)
            lines = [f"Corpus source vérifié avant import : {count} PDF et textes nettoyés correspondent aux catalogues."]
            lines.append(f"Lots trouvés : {', '.join(sorted(available_lots))}.")
            if absent:
                lines.append(f"Corpus partiel, lots absents : {', '.join(absent)}.")
        else:
            lines = audit(corpus_root=args.corpus_dir)
        if args.live:
            lines.append(check_live(local_settings().get("ASSISTANT_API_BASE_URL") or DEFAULT_API_URL))
    except (OSError, ValueError) as exc:
        print(f"T20 : ÉCHEC : {scrub(str(exc))}", file=sys.stderr)
        return 1

    print("T20 : PRÉVOL RÉUSSI")
    for line in lines:
        print(f"- {scrub(line)}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
