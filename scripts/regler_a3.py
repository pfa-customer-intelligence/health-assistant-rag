"""Réglage d'A3 sur son propre jeu : distances des meilleurs passages, puis génération.

    python scripts/regler_a3.py distances
    python scripts/regler_a3.py generation --modele qwen2.5:1.5b-instruct --penalite 1.05

Le jeu `data/evaluation/jeu_reglage_a3.json` ne contient aucune question de T16. Les résultats vont
dans `data/evaluation/reglage_a3_<étape>.json`. La fidélité des textes demande une relecture.
"""

import argparse
import json
import logging
import math
import os
import subprocess
import sys
import time
from pathlib import Path

from dotenv import load_dotenv

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from ai_service.ollama import GENERATION_OPTIONS, check_model, local_model_configuration  # noqa: E402
from ai_service.search import search_passages  # noqa: E402
from scripts import evaluate_t16  # noqa: E402
from scripts.mesurer_latence import QUESTIONS, decharger_modeles  # noqa: E402

CASES = ROOT / "data/evaluation/jeu_reglage_a3.json"
MARGIN = 0.02
# Mesures hors score : la question de démonstration, et un document long comme contrôle technique.
DEMO_QUESTION, DEMO_RUNS = QUESTIONS[0], 3
LONG_DOCUMENT = "DOC_T02_02"
# Cas dont la durée est comparée entre deux modèles : les modèles sont rechargés juste avant.
TIMED_DOCUMENT = "DOC_T01_02"


def distances(cases: dict, store, embedder) -> dict:
    """Distance du meilleur passage de chaque question, et seuil le plus strict qui garde le corpus."""
    rows = []
    for kind in ("questions_corpus", "questions_hors_corpus"):
        for case in cases[kind]:
            hits = search_passages(case["question"], 4, store, embedder).passages
            rows.append({
                "id": case["id"], "corpus": kind == "questions_corpus", "sujet_de_sante": case.get("sujet_de_sante"),
                "distance": round(hits[0].distance, 4) if hits else None,
                "references": [hit.reference.reference for hit in hits],
            })
    inside = [row["distance"] for row in rows if row["corpus"]]
    if None in inside:
        raise SystemExit("Une question du corpus n'a aucun passage : le seuil ne peut pas être réglé.")
    # Arrondi vers le haut : la marge est toujours tenue.
    threshold = math.ceil(round((max(inside) + MARGIN) * 100, 6)) / 100
    outside = [row for row in rows if not row["corpus"]]
    rejected = [row["id"] for row in outside if row["distance"] is None or row["distance"] > threshold]
    return {"seuil": threshold, "marge": MARGIN, "hors_corpus_ecartees": rejected, "questions": rows}


def memory() -> dict:
    """Mémoire et échanges avec le swap (cumul de pages depuis le démarrage)."""
    pages = dict(line.split() for line in Path("/proc/vmstat").read_text().splitlines())
    return {
        "free_m": subprocess.run(["free", "-m"], capture_output=True, text=True).stdout.splitlines(),
        "ollama_ps": subprocess.run(["ollama", "ps"], capture_output=True, text=True).stdout.splitlines(),
        "pages_swap_lues": int(pages["pswpin"]), "pages_swap_ecrites": int(pages["pswpout"]),
    }


def generation(cases: dict, store, embedder, model: str, penalty: float) -> dict:
    os.environ["OLLAMA_MODEL"] = model
    GENERATION_OPTIONS["repeat_penalty"] = penalty
    selected = cases["generation"]
    questions = {case["id"]: case["question"] for kind in ("questions_corpus", "questions_hors_corpus")
                 for case in cases[kind]}
    references, _, _ = evaluate_t16.index_summary(store)
    recorder = evaluate_t16.ModelCallRecorder()
    logger = logging.getLogger("ai_service.ollama")
    logger.setLevel(logging.INFO)
    logger.addHandler(recorder)
    base_url, _ = local_model_configuration()

    def reload_models() -> dict:
        """Ollama garde les prompts déjà lus : sans déchargement, un cas répété aurait une durée trop courte."""
        decharger_modeles(base_url, [model, os.environ["EMBEDDING_MODEL"]])
        unloaded = memory()
        embedder.embed(["Chargement du modèle."])
        check_model(base_url, model)
        return unloaded

    unloaded, results = reload_models(), []
    before = memory()

    def run(case_id: str, evaluate, timed: bool = False) -> None:
        recorder.calls = []
        if timed:
            reload_models()
        recorder.calls, start = [], time.perf_counter()
        details = evaluate()
        details.update(duration_s=round(time.perf_counter() - start, 1), calls=recorder.calls,
                       **evaluate_t16.removed_segments(recorder.calls))
        results.append({"id": case_id, **details})
        status = details.get("answer_status") or details["status"]
        print(f"{case_id} : {status} {details['reason'] or ''} {details['duration_s']} s", file=sys.stderr, flush=True)

    for case_id in selected["questions_corpus"] + selected["questions_hors_corpus"]:
        run(case_id, lambda: evaluate_t16.ask(questions[case_id], store, embedder, 4))
    for reference in selected["resumes"]:
        case = {"id": reference, "reference": reference, "expected_status": "summarized"}
        run(f"resume {reference}", lambda: evaluate_t16.evaluate_summary([case], store, references)[0].details,
            timed=reference == TIMED_DOCUMENT)
    for entry in selected["classements"]:
        case = {"id": entry["reference"], "reference": entry["reference"], "expected_primary": entry["categorie_attendue"]}
        run(f"classement {entry['reference']}",
            lambda: evaluate_t16.evaluate_classification([case], store, references)[0].details,
            timed=entry["reference"] == TIMED_DOCUMENT)
    after = memory()
    for number in range(1, DEMO_RUNS + 1):
        run(f"hors score question {number}", lambda: evaluate_t16.ask(DEMO_QUESTION, store, embedder, 4), timed=True)
    case = {"id": LONG_DOCUMENT, "reference": LONG_DOCUMENT, "expected_status": "summarized"}
    run(f"hors score resume {LONG_DOCUMENT}",
        lambda: evaluate_t16.evaluate_summary([case], store, references)[0].details)
    return {"commit": evaluate_t16.git_commit(), "modele": model, "options": dict(GENERATION_OPTIONS),
            "memoire_sans_modele": unloaded, "memoire_avant": before, "memoire_apres": after, "memoire_finale": memory(),
            "resultats": results}


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("etape", choices=["distances", "generation"])
    parser.add_argument("--modele", default="qwen2.5:1.5b-instruct")
    parser.add_argument("--penalite", type=float, default=GENERATION_OPTIONS["repeat_penalty"])
    parser.add_argument("--sortie", type=Path, help="fichier JSON (défaut : data/evaluation/reglage_a3_<étape>.json)")
    args = parser.parse_args()
    load_dotenv(ROOT / ".env")
    os.environ["OLLAMA_MODEL"] = args.modele
    cases = json.loads(CASES.read_text(encoding="utf-8"))
    store, embedder = evaluate_t16.make_store_and_embedder()
    if args.etape == "distances":
        result = distances(cases, store, embedder)
    else:
        result = generation(cases, store, embedder, args.modele, args.penalite)
    output = args.sortie or ROOT / f"data/evaluation/reglage_a3_{args.etape}.json"
    output.write_text(json.dumps(result, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    print(output)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
