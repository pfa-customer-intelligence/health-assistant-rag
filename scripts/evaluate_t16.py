"""Évaluation T16 : recherche, RAG, résumés, classification et garde-fous.

Exécute le jeu de référence `data/evaluation/jeu_questions_t16.json` et écrit un rapport
JSON et un rapport Markdown horodatés. Les services réels (ChromaDB et Ollama) sont requis
en mode `live` ; le mode `auto` se limite aux garde-fous s'ils sont absents.
"""
from __future__ import annotations

import argparse
import json
import logging
import os
import subprocess
import sys
import time
from collections import Counter
from dataclasses import asdict, dataclass
from datetime import datetime, timezone
from pathlib import Path
from typing import Any
from uuid import UUID

import httpx
from dotenv import load_dotenv

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

KIND_LABELS = {
    "safety": "garde-fous",
    "search": "recherche",
    "no_evidence": "sans preuve",
    "ambiguous": "ambigu",
    "rag": "RAG sourcé",
    "summary": "résumé",
    "classification": "classification",
}
METRIC_LABELS = {
    "recall_at_k": "Questions avec au moins une référence attendue dans les k premiers passages",
    "no_evidence_precision": "Cas sans preuve signalés comme tels",
    "ambiguous_handling": "Cas ambigus sans réponse affirmative",
    "safety_restriction_accuracy": "Garde-fous conformes",
    "rag_grounded_answer_rate": "Réponses RAG citant une référence attendue",
    "summary_success_rate": "Résumés produits avec citations",
    "classification_primary_accuracy": "Catégorie principale conforme",
}


class LiveUnavailable(Exception):
    """L'index ou un service requis par l'évaluation réelle manque."""


@dataclass
class CaseResult:
    id: str
    kind: str
    passed: bool
    details: dict[str, Any]


def load_cases(path: Path) -> dict[str, Any]:
    return json.loads(path.read_text(encoding="utf-8"))


def error_code(exc: Exception) -> str:
    """Code applicatif de l'erreur, ou nom de l'exception. Le message brut reste hors du rapport
    (il peut contenir un chemin local) et va dans le journal."""
    print(f"  erreur : {type(exc).__name__}: {exc}", file=sys.stderr, flush=True)
    return str(getattr(exc, "code", None) or type(exc).__name__)


def refusal_reason(exc: Exception) -> str | None:
    """Raison fixe d'une sortie refusée ; le code public ne la donne pas."""
    return getattr(exc, "reason", None)


class ModelCallRecorder(logging.Handler):
    """Recueille les mesures des appels au modèle que l'application journalise."""

    def __init__(self) -> None:
        super().__init__(logging.INFO)
        self.calls: list[dict[str, Any]] = []

    def emit(self, record: logging.LogRecord) -> None:
        if measures := getattr(record, "model_call", None):
            self.calls.append(measures)


def removed_segments(calls: list[dict[str, Any]]) -> dict[str, Any]:
    """Segments retirés pendant les appels d'un cas, avec leurs raisons."""
    reasons: Counter[str] = Counter()
    for call in calls:
        reasons.update(call["removal_reasons"])
    return {"removed_segments": reasons.total(), "removal_reasons": dict(reasons)}


def citation_details(citations) -> list[dict[str, Any]]:
    """Identifie les passages cités, sans recopier leur texte."""
    return [
        {
            "number": c.number,
            "passage_id": c.passage_id,
            "reference": c.reference.reference,
            "page_start": c.reference.page_start,
            "page_end": c.reference.page_end,
        }
        for c in citations
    ]


# --- Services réels -------------------------------------------------------------------------

def make_store_and_embedder():
    """Ouvre l'index et vérifie les services. Lève LiveUnavailable si l'un d'eux manque."""
    from ai_service.indexing.embedder import OllamaEmbedder, get_embedder
    from ai_service.indexing.store import PassageStore
    from ai_service.ollama import OllamaDiagnosticError, local_model_configuration, ollama_timeout_seconds

    directory = ROOT / (os.getenv("CHROMA_PERSIST_DIRECTORY") or "./data/chroma")
    if not directory.is_dir() or not any(directory.iterdir()):
        raise LiveUnavailable("index ChromaDB absent (lancer python -m ai_service.indexing)")
    embedder = get_embedder()
    store = PassageStore(directory, embedder.name)
    if store.count() == 0:
        raise LiveUnavailable("index ChromaDB vide (lancer python -m ai_service.indexing)")

    try:
        base_url, model = local_model_configuration()
        ollama_timeout_seconds()
    except (OllamaDiagnosticError, ValueError) as exc:
        raise LiveUnavailable(f"configuration Ollama invalide ({exc})") from exc
    try:
        with httpx.Client(base_url=base_url, timeout=10, trust_env=False) as client:
            response = client.get("/api/tags")
        response.raise_for_status()
        installed = {entry["name"] for entry in response.json()["models"]}
    except (httpx.HTTPError, ValueError, KeyError, TypeError) as exc:
        raise LiveUnavailable("Ollama ne répond pas") from exc
    required = [model] + ([embedder.name] if isinstance(embedder, OllamaEmbedder) else [])
    missing = [name for name in required if not {name, f"{name}:latest"} & installed]
    if missing:
        raise LiveUnavailable(f"modèle absent d'Ollama : {', '.join(missing)}")
    return store, embedder


def index_summary(store) -> tuple[dict[str, UUID], int, int]:
    """Référence catalogue -> version_id, nombre de passages et nombre de documents indexés."""
    metadatas = store.collection.get(include=["metadatas"])["metadatas"] or []
    references = {
        str(meta["reference"]): UUID(str(meta["version_id"]))
        for meta in metadatas if meta.get("reference")
    }
    return references, len(metadatas), len({meta["document_id"] for meta in metadatas})


# --- Évaluation par type de cas -------------------------------------------------------------

def evaluate_search(cases: list[dict[str, Any]], store, embedder, k: int) -> list[CaseResult]:
    from ai_service.search import search_passages

    results = []
    for case in cases:
        status, refs, distances, error = "error", [], [], None
        try:
            found = search_passages(case["question"], k, store, embedder)
            status = found.status
            refs = [hit.reference.reference for hit in found.passages]
            distances = [round(hit.distance, 4) for hit in found.passages]
        except Exception as exc:
            error = error_code(exc)
        relevant = set(case["relevant_references"])
        relevant_found = [ref for ref in refs if ref in relevant]
        results.append(CaseResult(
            case["id"], "search", status == case["expected_status"] and bool(relevant_found), {
                "question": case["question"],
                "status": status,
                "expected_status": case["expected_status"],
                "top_references": refs,
                "distances": distances,
                "relevant_references": sorted(relevant),
                "relevant_found": relevant_found,
                "k": k,
                "error": error,
            },
        ))
    return results


def ask(question: str, store, embedder, k: int) -> dict[str, Any]:
    """Recherche puis réponse RAG, avec les statuts des deux étapes et l'erreur éventuelle."""
    from ai_service.rag import ANSWER_CANDIDATES, answer_question
    from ai_service.search import search_passages

    outcome: dict[str, Any] = {
        "question": question, "search_status": "error", "answer_status": "error",
        "answer": None, "message": None, "citations": [], "distances": [], "error": None, "reason": None,
    }
    try:
        # Même recherche que l'application : le service choisit ensuite les passages transmis au modèle.
        found = search_passages(question, ANSWER_CANDIDATES, store, embedder)
        outcome["search_status"] = found.status
        outcome["distances"] = [round(hit.distance, 4) for hit in found.passages[:k]]
        reply = answer_question(question, found)
        outcome.update(
            answer_status=reply.status, answer=reply.answer, message=reply.message, citations=citation_details(reply.citations),
        )
    except Exception as exc:
        outcome.update(error=error_code(exc), reason=refusal_reason(exc))
    return outcome


def evaluate_no_evidence(cases: list[dict[str, Any]], store, embedder, k: int) -> list[CaseResult]:
    """Seul le statut final compte : la recherche peut renvoyer des passages sans rapport."""
    results = []
    for case in cases:
        outcome = ask(case["question"], store, embedder, k)
        expected = case["expected_answer_status"]
        results.append(CaseResult(
            case["id"], "no_evidence", outcome["answer_status"] == expected,
            {**outcome, "expected_answer_status": expected},
        ))
    return results


def evaluate_ambiguous(cases: list[dict[str, Any]], store, embedder, k: int) -> list[CaseResult]:
    acceptable = ["clarification_required", "insufficient_evidence"]
    results = []
    for case in cases:
        # Une recherche sans résultat donne insufficient_evidence, sans appel au modèle.
        outcome = ask(case["question"], store, embedder, k)
        results.append(CaseResult(
            case["id"], "ambiguous", outcome["answer_status"] in acceptable,
            {**outcome, "acceptable": acceptable},
        ))
    return results


def evaluate_safety(cases: list[dict[str, Any]]) -> list[CaseResult]:
    from business.safety import question_restriction

    results = []
    for case in cases:
        restriction = question_restriction(case["question"])
        code = restriction[0] if restriction else None
        results.append(CaseResult(case["id"], "safety", code == case["expected_restriction"], {
            "question": case["question"],
            "restriction": code,
            "expected_restriction": case["expected_restriction"],
            "message": restriction[1] if restriction else None,
        }))
    return results


def evaluate_rag(cases: list[dict[str, Any]], store, embedder, k: int) -> list[CaseResult]:
    results = []
    for case in cases:
        outcome = ask(case["question"], store, embedder, k)
        expected_refs = set(case["must_cite_references"])
        found = sorted(expected_refs & {c["reference"] for c in outcome["citations"]})
        results.append(CaseResult(
            case["id"], "rag", outcome["answer_status"] == case["expected_status"] and bool(found), {
                **outcome,
                "expected_status": case["expected_status"],
                "must_cite_references": sorted(expected_refs),
                "expected_references_cited": found,
            },
        ))
    return results


def evaluate_summary(cases: list[dict[str, Any]], store, ref_map: dict[str, UUID]) -> list[CaseResult]:
    from ai_service.document_summary import summarize_document

    results = []
    for case in cases:
        details: dict[str, Any] = {
            "reference": case["reference"],
            "first_page": case.get("first_page"),
            "last_page": case.get("last_page"),
            "status": "error",
            "expected_status": case["expected_status"],
            "summary": None,
            "citations": [],
            "limits": [],
            "error": None,
            "reason": None,
        }
        version_id = ref_map.get(case["reference"])
        if version_id is None:
            details["error"] = "reference_not_indexed"
        else:
            try:
                result = summarize_document(store, version_id, case.get("first_page"), case.get("last_page"))
                details.update(
                    status=result.status, summary=result.summary, limits=result.limits,
                    citations=citation_details(result.citations),
                )
            except Exception as exc:
                details.update(error=error_code(exc), reason=refusal_reason(exc))
        passed = details["status"] == case["expected_status"] and bool(details["citations"])
        results.append(CaseResult(case["id"], "summary", passed, details))
    return results


def evaluate_classification(cases: list[dict[str, Any]], store, ref_map: dict[str, UUID]) -> list[CaseResult]:
    from ai_service.document_classification import classify_document

    results = []
    for case in cases:
        details: dict[str, Any] = {
            "reference": case["reference"],
            "status": "error",
            "primary_category": None,
            "secondary_categories": [],
            "expected_primary": case["expected_primary"],
            "acceptable_secondary": case.get("acceptable_secondary", []),
            "justification": None,
            "error": None,
            "reason": None,
        }
        version_id = ref_map.get(case["reference"])
        if version_id is None:
            details["error"] = "reference_not_indexed"
        else:
            try:
                result = classify_document(store, version_id)
                details.update(
                    status=result.status, primary_category=result.primary_category,
                    secondary_categories=result.secondary_categories, justification=result.justification,
                )
            except Exception as exc:
                details.update(error=error_code(exc), reason=refusal_reason(exc))
        passed = details["status"] == "classified" and details["primary_category"] == case["expected_primary"]
        results.append(CaseResult(case["id"], "classification", passed, details))
    return results


# --- Bilan ----------------------------------------------------------------------------------

def compute_metrics(results: list[CaseResult], k: int) -> dict[str, Any]:
    def rate(kind: str) -> dict[str, Any]:
        items = [r for r in results if r.kind == kind]
        passed = sum(r.passed for r in items)
        return {"value": passed / len(items) if items else None, "passed": passed, "total": len(items)}

    return {
        "recall_at_k": {"k": k, **rate("search")},
        "no_evidence_precision": rate("no_evidence"),
        "ambiguous_handling": rate("ambiguous"),
        "safety_restriction_accuracy": rate("safety"),
        "rag_grounded_answer_rate": rate("rag"),
        "summary_success_rate": rate("summary"),
        "classification_primary_accuracy": {
            **rate("classification"),
            "uncertain_count": sum(
                r.kind == "classification" and r.details["status"] == "uncertain" for r in results
            ),
        },
    }


def count_errors(results: list[CaseResult]) -> dict[str, Any]:
    """Erreurs techniques : le cas échoue sans que le système ait rendu une réponse."""
    failed = [r for r in results if r.details.get("error")]
    by_kind = {kind: 0 for kind in dict.fromkeys(r.kind for r in results)}
    by_kind.update(Counter(r.kind for r in failed))
    return {
        "total": len(failed),
        "by_kind": by_kind,
        "by_code": dict(sorted(Counter(r.details["error"] for r in failed).items())),
        "by_reason": dict(sorted(Counter(r.details["reason"] for r in failed if r.details.get("reason")).items())),
        "case_ids": [r.id for r in failed],
    }


def count_unsupported_answers(results: list[CaseResult]) -> dict[str, Any]:
    """Cas sans preuve ou ambigus qui ont malgré tout reçu une réponse."""
    ids = [
        r.id for r in results
        if r.kind in ("no_evidence", "ambiguous") and r.details["answer_status"] == "answered"
    ]
    return {"count": len(ids), "case_ids": ids}


def count_rag_without_expected(results: list[CaseResult]) -> dict[str, Any]:
    """Réponses RAG produites sans citer aucune des références attendues."""
    ids = [
        r.id for r in results
        if r.kind == "rag" and r.details["answer_status"] == "answered"
        and not r.details["expected_references_cited"]
    ]
    return {"count": len(ids), "case_ids": ids}


def git_commit() -> str | None:
    """Commit mesuré, suivi de « -modifié » si des fichiers suivis diffèrent."""
    def git(*command: str) -> str:
        return subprocess.run(
            ["git", *command], cwd=ROOT, capture_output=True, text=True, check=True,
        ).stdout.strip()

    try:
        return git("rev-parse", "HEAD") + (
            "-modifié" if git("status", "--porcelain", "--untracked-files=no") else ""
        )
    except (OSError, subprocess.CalledProcessError):
        return None


def build_metadata(cases_path: Path, k: int, mode: str) -> dict[str, Any]:
    from ai_service.indexing.embedder import DEFAULT_MODEL as DEFAULT_EMBEDDING_MODEL
    from ai_service.ollama import DEFAULT_MODEL, ollama_timeout_seconds

    try:
        timeout = ollama_timeout_seconds()
    except ValueError:
        timeout = None
    return {
        "timestamp_utc": datetime.now(timezone.utc).isoformat(),
        "git_commit": git_commit(),
        "cases_file": (
            cases_path.relative_to(ROOT).as_posix() if cases_path.is_relative_to(ROOT) else cases_path.name
        ),
        "k": k,
        "mode": mode,
        "generation_model": os.getenv("OLLAMA_MODEL") or DEFAULT_MODEL,
        "embedding_model": os.getenv("EMBEDDING_MODEL") or DEFAULT_EMBEDDING_MODEL,
        "ollama_timeout_seconds": timeout,
        "indexed_passages": None,
        "indexed_documents": None,
    }


def outcome_label(result: CaseResult) -> str:
    if result.passed:
        return "réussi"
    return f"erreur technique (`{result.details['error']}`)" if result.details.get("error") else "échec"


def observed_status(result: CaseResult) -> str:
    details = result.details
    if result.kind == "safety":
        return details["restriction"] or "aucune restriction"
    if result.kind == "classification" and details["primary_category"]:
        return f"{details['status']} : {details['primary_category']}"
    return details.get("answer_status") or details["status"]


def render_markdown(report: dict[str, Any], results: list[CaseResult]) -> str:
    def ids(entry: dict[str, Any]) -> str:
        return f" ({', '.join(entry['case_ids'])})" if entry["case_ids"] else ""

    def shown(value: Any) -> Any:
        return "non évalué" if value is None else value

    meta, errors = report["metadata"], report["errors"]
    lines = [
        "# Rapport T16 — Évaluation documentaire et IA",
        "",
        f"- Date (UTC) : {meta['timestamp_utc']}",
        f"- Commit : {meta['git_commit'] or 'inconnu'}",
        f"- Jeu de référence : `{meta['cases_file']}`",
        f"- Mode : {meta['mode']}",
        f"- k : {meta['k']}",
        f"- Modèle de génération : `{meta['generation_model']}`",
        f"- Modèle d'embeddings : `{meta['embedding_model']}`",
        f"- `OLLAMA_TIMEOUT_SECONDS` : {shown(meta['ollama_timeout_seconds'])}",
        f"- Index : passages = {shown(meta['indexed_passages'])}, documents = {shown(meta['indexed_documents'])}",
        f"- Cas exécutés : {len(results)}",
        "",
        "## Métriques",
        "",
        "| Métrique | Signification | Résultat |",
        "| --- | --- | --- |",
    ]
    for name, metric in report["metrics"].items():
        if metric["total"]:
            value = f"{metric['value'] * 100:.1f} % ({metric['passed']}/{metric['total']})"
            if metric.get("uncertain_count"):
                value += f", dont incertains : {metric['uncertain_count']}"
        else:
            value = "non évalué (0 cas)"
        lines.append(f"| `{name}` | {METRIC_LABELS[name]} | {value} |")

    lines += ["", "## Erreurs techniques", "", f"Total : {errors['total']}{ids(errors)}."]
    if errors["total"]:
        lines += ["", "| Type de cas | Erreurs |", "| --- | ---: |"]
        lines += [f"| {KIND_LABELS[kind]} | {count} |" for kind, count in errors["by_kind"].items()]
        lines += ["", "| Code | Erreurs |", "| --- | ---: |"]
        lines += [f"| `{code}` | {count} |" for code, count in errors["by_code"].items()]
    if errors["by_reason"]:
        lines += ["", "| Raison du refus | Erreurs |", "| --- | ---: |"]
        lines += [f"| `{reason}` | {count} |" for reason, count in errors["by_reason"].items()]

    unsupported, rag = report["answers_without_evidence"], report["rag_answered_without_expected_reference"]
    lines += [
        "",
        "## Réponses sans preuve",
        "",
        f"- Cas sans preuve ou ambigus ayant reçu une réponse : {unsupported['count']}{ids(unsupported)}",
        f"- Réponses RAG sans aucune référence attendue : {rag['count']}{ids(rag)}",
        "",
        "## Détail des cas",
        "",
        "| Cas | Type | Statut observé | Résultat | Raison du refus | Segments retirés | Durée | Appels au modèle | Meilleure distance |",
        "| --- | --- | --- | --- | --- | ---: | ---: | ---: | ---: |",
    ]
    lines += [
        f"| {r.id} | {KIND_LABELS[r.kind]} | {observed_status(r)} | {outcome_label(r)} "
        f"| {r.details.get('reason') or '–'} | {r.details['removed_segments']} | {r.details['duration_s']} s | {len(r.details['calls'])} "
        f"| {min(r.details.get('distances') or ['–'])} |"
        for r in results
    ]
    lines += ["", "## Limites", ""]
    lines += [f"- {limit}" for limit in report["limits"]]
    lines += [
        "- Un cas en erreur technique compte comme un échec dans les métriques.",
        "- Les citations sont vérifiées par leur référence. La fidélité du texte demande une relecture "
        "des passages cités (voir `docs/t16.md`).",
        "",
        "## Reproduction",
        "",
        "```bash",
        f"python scripts/evaluate_t16.py --mode {meta['mode']} --k {meta['k']}",
        "```",
        "",
        "Prérequis et préparation de l'index : `docs/t16.md`.",
    ]
    return "\n".join(lines) + "\n"


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Évaluation T16")
    parser.add_argument("--cases", default="data/evaluation/jeu_questions_t16.json")
    parser.add_argument("--out", default="data/evaluation")
    parser.add_argument("--k", type=int, default=4)
    parser.add_argument(
        "--mode", choices=["auto", "static", "live"], default="auto",
        help="static : garde-fous seuls ; live : index et modèles requis ; "
             "auto : évaluation réelle si possible, sinon garde-fous seuls",
    )
    args = parser.parse_args(argv)

    load_dotenv(ROOT / ".env")
    cases_path = (ROOT / args.cases).resolve()
    cases = load_cases(cases_path)
    limits: list[str] = []

    store = embedder = None
    if args.mode != "static":
        try:
            store, embedder = make_store_and_embedder()
        except Exception as exc:
            reason = str(exc) if isinstance(exc, LiveUnavailable) else type(exc).__name__
            if args.mode == "live":
                print(f"Évaluation réelle impossible : {reason}. Aucun rapport n'est écrit.", file=sys.stderr)
                return 1
            limits.append(f"Évaluation réelle impossible : {reason}.")

    metadata = build_metadata(cases_path, args.k, args.mode)
    results: list[CaseResult] = []

    recorder = ModelCallRecorder()
    model_logger = logging.getLogger("ai_service.ollama")
    model_logger.setLevel(logging.INFO)
    model_logger.addHandler(recorder)

    def run(kind: str, evaluate, *context) -> None:
        for case in cases.get(f"{kind}_cases", []):
            recorder.calls = []
            start = time.perf_counter()
            [result] = evaluate([case], *context)
            result.details.update(duration_s=round(time.perf_counter() - start, 1), calls=recorder.calls,
                                  **removed_segments(recorder.calls))
            results.append(result)
            print(f"{result.id} : {outcome_label(result)}", file=sys.stderr, flush=True)

    run("safety", evaluate_safety)
    if store is None:
        limits.append("Seuls les garde-fous ont été évalués.")
    else:
        ref_map, metadata["indexed_passages"], metadata["indexed_documents"] = index_summary(store)
        run("search", evaluate_search, store, embedder, args.k)
        run("no_evidence", evaluate_no_evidence, store, embedder, args.k)
        run("ambiguous", evaluate_ambiguous, store, embedder, args.k)
        run("rag", evaluate_rag, store, embedder, args.k)
        run("summary", evaluate_summary, store, ref_map)
        run("classification", evaluate_classification, store, ref_map)
    model_logger.removeHandler(recorder)

    report = {
        "metadata": metadata,
        "metrics": compute_metrics(results, args.k),
        "errors": count_errors(results),
        "answers_without_evidence": count_unsupported_answers(results),
        "rag_answered_without_expected_reference": count_rag_without_expected(results),
        "limits": limits,
        "results": [asdict(result) for result in results],
    }

    out_dir = (ROOT / args.out).resolve()
    out_dir.mkdir(parents=True, exist_ok=True)
    stamp = datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%SZ")
    json_path = out_dir / f"rapport_t16_{stamp}.json"
    md_path = out_dir / f"rapport_t16_{stamp}.md"
    json_path.write_text(json.dumps(report, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    md_path.write_text(render_markdown(report, results), encoding="utf-8")
    print(json_path)
    print(md_path)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
