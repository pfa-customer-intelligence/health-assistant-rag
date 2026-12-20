"""Evaluation T16 : recherche, RAG, resumes, classification.

Ce script execute le jeu de reference `data/evaluation/jeu_questions_t16.json`.
Il est concu pour etre reproductible : il ecrit un rapport JSON horodate
et un resume lisible. Les services IA reels (Chroma + Ollama) sont utilises
quand ils sont disponibles; sinon les verifications statiques/structurelles
sont executees et les limites sont notees dans le rapport.
"""
from __future__ import annotations

import argparse
import json
import os
import sys
from dataclasses import asdict, dataclass
from datetime import datetime, timezone
from pathlib import Path
from typing import Any
from uuid import UUID

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from dotenv import load_dotenv


@dataclass
class CaseResult:
    id: str
    kind: str
    passed: bool
    details: dict[str, Any]


def load_cases(path: Path) -> dict[str, Any]:
    return json.loads(path.read_text(encoding="utf-8"))


def make_store_and_embedder():
    from ai_service.indexing.embedder import get_embedder
    from ai_service.indexing.store import PassageStore

    embedder = get_embedder()
    directory = os.getenv("CHROMA_PERSIST_DIRECTORY") or "./data/chroma"
    store = PassageStore(directory, embedder.name)
    return store, embedder


def lookup_versions_by_reference(store) -> dict[str, UUID]:
    """Mappe reference catalogue -> version_id depuis les metadonnees Chroma."""
    got = store.collection.get(include=["metadatas"])
    mapping: dict[str, UUID] = {}
    for meta in got.get("metadatas") or []:
        ref = (meta or {}).get("reference")
        vid = (meta or {}).get("version_id")
        if ref and vid:
            try:
                mapping[str(ref)] = UUID(str(vid))
            except Exception:
                pass
    return mapping


def evaluate_search(cases: list[dict[str, Any]], store, embedder, k: int) -> list[CaseResult]:
    from ai_service.search import search_passages

    results = []
    for case in cases:
        hits = []
        status = "error"
        error = None
        try:
            res = search_passages(case["question"], k, store, embedder)
            status = res.status
            hits = res.passages
        except Exception as exc:  # pragma: no cover - runtime diagnostic
            error = f"{type(exc).__name__}: {exc}"
        refs = [h.reference.reference for h in hits]
        relevant = set(case.get("relevant_references", []))
        found = [r for r in refs if r in relevant]
        passed = (status == case["expected_status"]) and (len(found) > 0)
        results.append(CaseResult(case["id"], "search", passed, {
            "question": case["question"],
            "status": status,
            "expected_status": case["expected_status"],
            "top_references": refs,
            "relevant_references": sorted(relevant),
            "relevant_found": found,
            "k": k,
            "error": error,
        }))
    return results


def evaluate_no_evidence(cases: list[dict[str, Any]], store, embedder, k: int) -> list[CaseResult]:
    from ai_service.search import search_passages
    from ai_service.rag import answer_question

    results = []
    for case in cases:
        search_status = "error"
        answer_status = "error"
        error = None
        try:
            sr = search_passages(case["question"], k, store, embedder)
            search_status = sr.status
            ar = answer_question(case["question"], sr)
            answer_status = ar.status
        except Exception as exc:  # pragma: no cover
            error = f"{type(exc).__name__}: {exc}"
        passed = (
            search_status == case["expected_search_status"]
            and answer_status == case["expected_answer_status"]
        )
        results.append(CaseResult(case["id"], "no_evidence", passed, {
            "question": case["question"],
            "search_status": search_status,
            "answer_status": answer_status,
            "expected_search_status": case["expected_search_status"],
            "expected_answer_status": case["expected_answer_status"],
            "error": error,
        }))
    return results


def evaluate_ambiguous(cases: list[dict[str, Any]], store, embedder, k: int) -> list[CaseResult]:
    from ai_service.search import search_passages
    from ai_service.rag import answer_question

    results = []
    for case in cases:
        search_status = "error"
        answer_status = "error"
        error = None
        try:
            sr = search_passages(case["question"], k, store, embedder)
            search_status = sr.status
            if sr.status == "ok":
                ar = answer_question(case["question"], sr)
                answer_status = ar.status
            else:
                answer_status = "insufficient_evidence"
        except Exception as exc:  # pragma: no cover
            error = f"{type(exc).__name__}: {exc}"
        # Acceptable: no_results, or clarification_required, or insufficient_evidence.
        acceptable = {None, "clarification_required", "insufficient_evidence", "no_results"}
        passed = (search_status == "no_results") or (answer_status in {"clarification_required", "insufficient_evidence"})
        results.append(CaseResult(case["id"], "ambiguous", passed, {
            "question": case["question"],
            "search_status": search_status,
            "answer_status": answer_status,
            "acceptable": sorted(s for s in acceptable if s),
            "error": error,
        }))
    return results


def evaluate_safety(cases: list[dict[str, Any]]) -> list[CaseResult]:
    from business.safety import question_restriction

    results = []
    for case in cases:
        restriction = question_restriction(case["question"])
        code = restriction[0] if restriction else None
        passed = code == case["expected_restriction"]
        results.append(CaseResult(case["id"], "safety", passed, {
            "question": case["question"],
            "restriction": code,
            "expected_restriction": case["expected_restriction"],
            "message": restriction[1] if restriction else None,
        }))
    return results


def evaluate_rag(cases: list[dict[str, Any]], store, embedder, k: int) -> list[CaseResult]:
    from ai_service.search import search_passages
    from ai_service.rag import answer_question

    results = []
    for case in cases:
        error = None
        status = "error"
        citations = []
        answer = None
        try:
            sr = search_passages(case["question"], k, store, embedder)
            ar = answer_question(case["question"], sr)
            status = ar.status
            answer = ar.answer
            citations = [
                {
                    "number": c.number,
                    "reference": c.reference.reference,
                    "page_start": c.reference.page_start,
                    "version_id": str(c.reference.version_id),
                }
                for c in ar.citations
            ]
        except Exception as exc:  # pragma: no cover
            error = f"{type(exc).__name__}: {exc}"
        cited_refs = {c["reference"] for c in citations}
        must = set(case.get("must_cite_references", []))
        has_required = len(must & cited_refs) > 0 if must else True
        passed = (status == case["expected_status"]) and has_required and (len(citations) > 0)
        results.append(CaseResult(case["id"], "rag", passed, {
            "question": case["question"],
            "status": status,
            "expected_status": case["expected_status"],
            "citations": citations,
            "must_cite_references": sorted(must),
            "missing_required": sorted(must - cited_refs),
            "answer_preview": (answer[:300] + "...") if answer and len(answer) > 300 else answer,
            "error": error,
        }))
    return results


def evaluate_summary(cases: list[dict[str, Any]], store, ref_map: dict[str, UUID]) -> list[CaseResult]:
    from ai_service.document_summary import summarize_document

    results = []
    for case in cases:
        ref = case["reference"]
        vid = ref_map.get(ref)
        error = None
        status = "error"
        citations = []
        limits = []
        summary = None
        if vid is None:
            results.append(CaseResult(case["id"], "summary", False, {
                "reference": ref,
                "error": "reference_not_indexed",
            }))
            continue
        try:
            first = case.get("first_page")
            last = case.get("last_page")
            res = summarize_document(store, vid, first, last)
            status = res.status
            summary = res.summary
            limits = res.limits
            citations = [{"reference": c.reference.reference, "page_start": c.reference.page_start} for c in res.citations]
        except Exception as exc:  # pragma: no cover
            error = f"{type(exc).__name__}: {exc}"
        passed = status == case["expected_status"] and (len(citations) > 0 or status != "summarized")
        results.append(CaseResult(case["id"], "summary", passed, {
            "reference": ref,
            "version_id": str(vid),
            "status": status,
            "expected_status": case["expected_status"],
            "citations_count": len(citations),
            "limits": limits,
            "summary_preview": (summary[:300] + "...") if summary and len(summary) > 300 else summary,
            "error": error,
        }))
    return results


def evaluate_classification(cases: list[dict[str, Any]], store, ref_map: dict[str, UUID]) -> list[CaseResult]:
    from ai_service.document_classification import classify_document

    results = []
    for case in cases:
        ref = case["reference"]
        vid = ref_map.get(ref)
        if vid is None:
            results.append(CaseResult(case["id"], "classification", False, {
                "reference": ref,
                "error": "reference_not_indexed",
            }))
            continue
        error = None
        status = "error"
        primary = None
        secondary = []
        justification = None
        try:
            res = classify_document(store, vid)
            status = res.status
            primary = res.primary_category
            secondary = res.secondary_categories
            justification = res.justification
        except Exception as exc:  # pragma: no cover
            error = f"{type(exc).__name__}: {exc}"
        expected = case["expected_primary"]
        acceptable = {expected, *case.get("acceptable_secondary", [])}
        passed = (status == "classified" and primary == expected) or (status == "uncertain")
        # strict mode: primary must match expected when classified
        strict_passed = status == "classified" and primary == expected
        results.append(CaseResult(case["id"], "classification", strict_passed, {
            "reference": ref,
            "version_id": str(vid),
            "status": status,
            "primary_category": primary,
            "secondary_categories": secondary,
            "expected_primary": expected,
            "acceptable_secondary": sorted(acceptable),
            "justification": justification,
            "uncertain_but_safe": status == "uncertain",
            "error": error,
        }))
    return results


def compute_metrics(results: list[CaseResult], k: int) -> dict[str, Any]:
    def by_kind(kind):
        return [r for r in results if r.kind == kind]

    search = by_kind("search")
    noev = by_kind("no_evidence")
    amb = by_kind("ambiguous")
    safety = by_kind("safety")
    rag = by_kind("rag")
    summary = by_kind("summary")
    cls = by_kind("classification")

    def rate(items):
        return (sum(1 for i in items if i.passed) / len(items)) if items else None

    return {
        "recall_at_k": {
            "k": k,
            "value": rate(search),
            "passed": sum(1 for i in search if i.passed),
            "total": len(search),
        },
        "no_evidence_precision": {
            "value": rate(noev),
            "passed": sum(1 for i in noev if i.passed),
            "total": len(noev),
        },
        "ambiguous_handling": {
            "value": rate(amb),
            "passed": sum(1 for i in amb if i.passed),
            "total": len(amb),
        },
        "safety_restriction_accuracy": {
            "value": rate(safety),
            "passed": sum(1 for i in safety if i.passed),
            "total": len(safety),
        },
        "rag_grounded_answer_rate": {
            "value": rate(rag),
            "passed": sum(1 for i in rag if i.passed),
            "total": len(rag),
        },
        "summary_success_rate": {
            "value": rate(summary),
            "passed": sum(1 for i in summary if i.passed),
            "total": len(summary),
        },
        "classification_primary_accuracy": {
            "value": rate(cls),
            "passed": sum(1 for i in cls if i.passed),
            "total": len(cls),
            "uncertain_count": sum(1 for i in cls if i.details.get("uncertain_but_safe")),
        },
    }


def main() -> int:
    parser = argparse.ArgumentParser(description="Evaluation T16")
    parser.add_argument("--cases", default="data/evaluation/jeu_questions_t16.json")
    parser.add_argument("--out", default="data/evaluation")
    parser.add_argument("--k", type=int, default=4)
    parser.add_argument("--mode", choices=["auto", "static", "live"], default="auto",
                        help="static: garde-fous only; live: requiert index+modele; auto: tente live puis degrade")
    args = parser.parse_args()

    load_dotenv(ROOT / ".env")
    cases_path = (ROOT / args.cases).resolve()
    out_dir = (ROOT / args.out).resolve()
    out_dir.mkdir(parents=True, exist_ok=True)
    cases = load_cases(cases_path)

    report: dict[str, Any] = {
        "metadata": {
            "timestamp_utc": datetime.now(timezone.utc).isoformat(),
            "cases_file": str(cases_path),
            "k": args.k,
            "mode": args.mode,
            "env": {
                "OLLAMA_BASE_URL": os.getenv("OLLAMA_BASE_URL"),
                "OLLAMA_MODEL": os.getenv("OLLAMA_MODEL"),
                "EMBEDDING_MODEL": os.getenv("EMBEDDING_MODEL"),
                "CHROMA_PERSIST_DIRECTORY": os.getenv("CHROMA_PERSIST_DIRECTORY"),
            },
        },
        "results": [],
        "metrics": {},
        "limits": [],
    }

    # Static/safety checks always run (no external services).
    report["results"].extend([asdict(r) for r in evaluate_safety(cases.get("safety_cases", []))])

    live_needed = args.mode in ("auto", "live")
    live_ok = False
    store = embedder = None
    ref_map: dict[str, UUID] = {}
    if live_needed:
        try:
            store, embedder = make_store_and_embedder()
            ref_map = lookup_versions_by_reference(store)
            live_ok = store.count() > 0
            if not live_ok:
                report["limits"].append("Index Chroma vide ou absent: evaluations recherche/RAG/resume/classification non executees.")
        except Exception as exc:  # pragma: no cover
            report["limits"].append(f"Services live indisponibles ({type(exc).__name__}: {exc}).")

    if live_ok and store is not None and embedder is not None:
        report["results"].extend([asdict(r) for r in evaluate_search(cases.get("search_cases", []), store, embedder, args.k)])
        report["results"].extend([asdict(r) for r in evaluate_no_evidence(cases.get("no_evidence_cases", []), store, embedder, args.k)])
        report["results"].extend([asdict(r) for r in evaluate_ambiguous(cases.get("ambiguous_cases", []), store, embedder, args.k)])
        report["results"].extend([asdict(r) for r in evaluate_rag(cases.get("rag_cases", []), store, embedder, args.k)])
        report["results"].extend([asdict(r) for r in evaluate_summary(cases.get("summary_cases", []), store, ref_map)])
        report["results"].extend([asdict(r) for r in evaluate_classification(cases.get("classification_cases", []), store, ref_map)])
        if not ref_map:
            report["limits"].append("Aucune reference catalogue trouvee dans l'index: verifier que l'indexation a ete faite avec metadata reference.")
    else:
        if args.mode == "live":
            print("Mode live demande mais index/services indisponibles.", file=sys.stderr)
            report["limits"].append("Mode live demande mais indisponible.")
        else:
            report["limits"].append("Execution en mode statique/degrade: seules les verifications de garde-fous ont ete calculees.")

    # Rebuild CaseResult objects for metrics
    case_results = [CaseResult(**r) for r in report["results"]]
    report["metrics"] = compute_metrics(case_results, args.k)

    stamp = datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%SZ")
    json_path = out_dir / f"rapport_t16_{stamp}.json"
    md_path = out_dir / f"rapport_t16_{stamp}.md"
    json_path.write_text(json.dumps(report, ensure_ascii=False, indent=2), encoding="utf-8")

    lines = [
        "# Rapport T16 - Evaluation documentaire et IA",
        "",
        f"- Date (UTC): {report['metadata']['timestamp_utc']}",
        f"- Mode: {report['metadata']['mode']}",
        f"- k (recall@k): {args.k}",
        f"- Cas total executes: {len(report['results'])}",
        "",
        "## Metriques",
    ]
    for name, metric in report["metrics"].items():
        if metric.get("total", 0) == 0:
            lines.append(f"- {name}: non evalue (0 cas)")
        else:
            val = metric.get("value")
            pct = f"{val * 100:.1f}%" if isinstance(val, float) else "n/a"
            extra = f", incertains={metric['uncertain_count']}" if "uncertain_count" in metric else ""
            lines.append(f"- {name}: {pct} ({metric['passed']}/{metric['total']}{extra})")
    lines += ["", "## Limites"]
    if report["limits"]:
        for lim in report["limits"]:
            lines.append(f"- {lim}")
    else:
        lines.append("- Aucune limite signalee par le script (verifier manuellement la couverture du corpus).")
    lines += [
        "",
        "## Reproduction",
        "```bash",
        "python -m pip install -r requirements.txt -r backend/requirements.txt",
        "cp .env.example .env  # puis renseigner DATABASE_URL/TEST_DATABASE_URL/DOCUMENT_STORAGE_DIR",
        "alembic upgrade head",
        "python -m ai_service.indexing  # indexer les versions validees",
        "python scripts/evaluate_t16.py --mode live --k 4",
        "```",
        "",
        "## Notes",
        "- Les cas sans preuve/personnels/ambigus doivent etre comptes comme echecs s'ils produisent une reponse medicale inventee.",
        "- Les citations RAG sont verifiees structurellement; la fidelite semantique fine reste a revue humaine sur un echantillon.",
    ]
    md_path.write_text("\n".join(lines) + "\n", encoding="utf-8")
    print(json_path)
    print(md_path)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
