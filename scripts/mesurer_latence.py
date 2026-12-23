"""Mesure T18 des durées par fonction, par appels HTTP authentifiés à l'API locale.

    LATENCE_EMAIL=... LATENCE_MOT_DE_PASSE=... python scripts/mesurer_latence.py

Fonctions mesurées : login, search, answer, questions, summarize et classify. Pour chacune,
un premier appel est mesuré à part, après déchargement des modèles d'Ollama (chargement à
froid), puis REPETITIONS appels suivants sur d'autres questions ou documents du corpus.
Le rapport donne médiane, minimum et maximum des appels suivants et les compare à
l'objectif indicatif de 5 secondes du cahier des charges, qui n'est pas une garantie.

Sorties : docs/t18/rapport_latence.md et docs/t18/rapport_latence.json (--sortie).
Le mot de passe est lu dans LATENCE_MOT_DE_PASSE ou saisi masqué ; il n'est jamais écrit.
"""

from __future__ import annotations

import argparse
import getpass
import json
import os
import platform
import statistics
import subprocess
import sys
import time
from datetime import datetime
from importlib import metadata
from pathlib import Path

import httpx
from dotenv import load_dotenv

OBJECTIF_S = 5.0
QUESTIONS = (
    "Quelle est la définition de l'hypertension artérielle ?",
    "Comment bien mesurer la pression artérielle à domicile ?",
    "Quels sont les principaux facteurs de risque de l'hypertension ?",
    "Quelle quantité de sel par jour est recommandée pour limiter l'hypertension ?",
    "Quels sont les effets de l'activité physique sur la pression artérielle ?",
    "Quelles complications peut entraîner une hypertension non contrôlée ?",
)
# Documents des lots T01 et T03 (peu de passages indexés) : résumé et classification du document entier.
DOCUMENTS = ("DOC_T01_01", "DOC_T01_02", "DOC_T01_03", "DOC_T03_01", "DOC_T03_02", "DOC_T03_03")
PAQUETS = ("fastapi", "uvicorn", "chromadb", "SQLAlchemy", "psycopg", "httpx", "streamlit", "alembic")


def decharger_modeles(ollama: str, modeles: list[str]) -> None:
    """Décharge les modèles de la mémoire d'Ollama pour mesurer un chargement à froid."""
    for modele in modeles:
        subprocess.run(["ollama", "stop", modele], check=False, capture_output=True)
    with httpx.Client(base_url=ollama, timeout=10, trust_env=False) as client:
        for _ in range(30):
            if not client.get("/api/ps").json().get("models"):
                return
            time.sleep(1)


def mesurer(client: httpx.Client, methode: str, chemin: str, **kwargs) -> dict:
    """Effectue un appel et renvoie sa durée en secondes, son statut HTTP et son statut métier."""
    debut = time.perf_counter()
    reponse = client.request(methode, chemin, **kwargs)
    duree = time.perf_counter() - debut
    statut = None
    if reponse.headers.get("content-type", "").startswith("application/json"):
        corps = reponse.json()
        statut = corps.get("status") if isinstance(corps, dict) else None
        if reponse.status_code >= 400 and isinstance(corps, dict):
            detail = corps.get("detail")
            statut = detail.get("code") if isinstance(detail, dict) else str(detail)
    return {"duree_s": round(duree, 3), "http": reponse.status_code, "statut": statut}


def connecter(client: httpx.Client, identifiants: dict) -> bool:
    """Obtient un nouveau jeton et l'ajoute aux en-têtes du client ; False si la connexion est refusée."""
    reponse = client.post("/api/v1/auth/login", json=identifiants)
    if reponse.status_code != 200:
        return False
    client.headers["Authorization"] = f"Bearer {reponse.json()['access_token']}"
    return True


def reglages_ollama() -> dict:
    """Délai configuré pour l'API et OLLAMA_MAX_LOADED_MODELS du service ollama (systemd), si lisible."""
    maximum = None
    try:
        sortie = subprocess.run(["systemctl", "show", "ollama", "--property=Environment"],
                                capture_output=True, text=True, check=False).stdout
    except OSError:
        sortie = ""
    for element in sortie.replace("Environment=", " ").split():
        if element.startswith("OLLAMA_MAX_LOADED_MODELS="):
            maximum = element.split("=", 1)[1]
    return {"OLLAMA_TIMEOUT_SECONDS": float(os.getenv("OLLAMA_TIMEOUT_SECONDS") or 90),
            "OLLAMA_MAX_LOADED_MODELS": maximum}


def machine(ollama: str, modeles: list[str]) -> dict:
    """Configuration de la machine cible : CPU, RAM, système, versions et empreintes des modèles."""
    cpuinfo = Path("/proc/cpuinfo").read_text(encoding="utf-8") if Path("/proc/cpuinfo").exists() else ""
    cpu = next((ligne.split(":", 1)[1].strip() for ligne in cpuinfo.splitlines() if ligne.startswith("model name")),
               platform.processor())
    meminfo = Path("/proc/meminfo").read_text(encoding="utf-8") if Path("/proc/meminfo").exists() else ""
    ram_ko = next((int(ligne.split()[1]) for ligne in meminfo.splitlines() if ligne.startswith("MemTotal")), 0)
    systeme = platform.platform()
    if Path("/etc/os-release").exists():
        valeurs = dict(ligne.split("=", 1) for ligne in Path("/etc/os-release").read_text().splitlines() if "=" in ligne)
        systeme = f"{valeurs.get('PRETTY_NAME', '').strip(chr(34))} (noyau {platform.release()})"
    with httpx.Client(base_url=ollama, timeout=10, trust_env=False) as client:
        version_ollama = client.get("/api/version").json().get("version")
        tags = {m["name"]: m for m in client.get("/api/tags").json().get("models", [])}
    infos_modeles = {}
    for nom in modeles:
        tag = tags.get(nom) or tags.get(f"{nom}:latest") or {}
        details = tag.get("details", {})
        infos_modeles[nom] = {
            "empreinte": tag.get("digest"), "taille_octets": tag.get("size"),
            "parametres": details.get("parameter_size"), "quantification": details.get("quantization_level"),
        }
    try:
        postgresql = subprocess.run(["psql", "--version"], capture_output=True, text=True, check=False).stdout.strip()
    except OSError:
        postgresql = None
    paquets = {}
    for paquet in PAQUETS:
        try:
            paquets[paquet] = metadata.version(paquet)
        except metadata.PackageNotFoundError:
            paquets[paquet] = None
    return {
        "cpu": cpu, "coeurs_logiques": os.cpu_count(), "ram_gio": round(ram_ko / 1024 / 1024, 1),
        "gpu": "aucun (inférence sur CPU)", "systeme": systeme, "python": platform.python_version(),
        "ollama": version_ollama, "client_postgresql": postgresql, "modeles": infos_modeles, "paquets": paquets,
    }


def synthese(appels: list[dict]) -> dict:
    """Médiane, minimum et maximum des appels suivants ; nombre d'appels sous l'objectif."""
    durees = [appel["duree_s"] for appel in appels]
    return {
        "mediane_s": round(statistics.median(durees), 3), "min_s": min(durees), "max_s": max(durees),
        "sous_objectif": sum(duree <= OBJECTIF_S for duree in durees), "n": len(durees),
    }


def ecrire_markdown(chemin: Path, resultat: dict) -> None:
    """Écrit le rapport lisible à partir du résultat JSON."""
    m = resultat["machine"]
    reglages = resultat.get("configuration_ollama", {})
    delai = float(reglages.get("OLLAMA_TIMEOUT_SECONDS") or 90)
    lignes = [
        "# T18 — Rapport de latence" + (f" ({resultat['libelle']})" if resultat.get("libelle") else ""), "",
        f"Mesure du {resultat['date']} sur la machine cible, par appels HTTP authentifiés à "
        f"`{resultat['api']}` (`scripts/mesurer_latence.py`). Premier appel mesuré après déchargement "
        f"des modèles d'Ollama, puis {resultat['repetitions']} appels suivants sur d'autres questions ou documents.", "",
        f"L'objectif de **moins de {OBJECTIF_S:g} secondes** du cahier des charges est **indicatif** : "
        "ces mesures l'évaluent sur cette machine et ne constituent pas une garantie de performance.", "",
        "## Configuration", "",
        "| Élément | Valeur |", "| --- | --- |",
        f"| Processeur | {m['cpu']} ({m['coeurs_logiques']} cœurs logiques) |",
        f"| Mémoire | {m['ram_gio']} Gio |", f"| GPU | {m['gpu']} |", f"| Système | {m['systeme']} |",
        f"| Python | {m['python']} |", f"| Ollama | {m['ollama']} |", f"| PostgreSQL (client) | {m['client_postgresql']} |",
    ]
    for nom, info in m["modeles"].items():
        lignes.append(f"| Modèle `{nom}` | {info['parametres']}, {info['quantification']}, "
                      f"empreinte `{info['empreinte']}` |")
    lignes.append(f"| Délai d'un appel au modèle (`OLLAMA_TIMEOUT_SECONDS`) | {delai:g} s |")
    lignes.append(f"| Modèles chargés ensemble (`OLLAMA_MAX_LOADED_MODELS`) | {reglages.get('OLLAMA_MAX_LOADED_MODELS') or 'inconnu'} |")
    lignes.append("| Paquets | " + ", ".join(f"{k} {v}" for k, v in m["paquets"].items()) + " |")
    lignes += [
        "", "## Durées par fonction", "",
        f"Durées en secondes. Médiane, minimum et maximum portent sur les {resultat['repetitions']} appels suivants, "
        "réussis ou non. « Réussis » compte les réponses HTTP 200 sur l'ensemble des appels, premier compris. "
        f"Un appel en échec `ollama_timeout` est interrompu par le délai de {delai:g} s du service IA : "
        "sa durée est une borne basse de la durée qu'aurait prise la génération.", "",
        "| Fonction | Route | Premier appel | Médiane | Min | Max | Réussis | Suivants ≤ 5 s | Médiane ≤ 5 s | Statuts |",
        "| --- | --- | ---: | ---: | ---: | ---: | :---: | :---: | :---: | --- |",
    ]
    for nom, fonction in resultat["fonctions"].items():
        s = fonction["synthese"]
        tous = [fonction["premier"], *fonction["suivants"]]
        statuts = sorted({f"{a['http']} {a['statut'] or ''}".strip() for a in tous})
        reussis = sum(a["http"] == 200 for a in tous)
        lignes.append(
            f"| {nom} | `{fonction['route']}` | {fonction['premier']['duree_s']:.2f} | {s['mediane_s']:.2f} | "
            f"{s['min_s']:.2f} | {s['max_s']:.2f} | {reussis}/{len(tous)} | {s['sous_objectif']}/{s['n']} | "
            f"{'oui' if s['mediane_s'] <= OBJECTIF_S else 'non'} | {', '.join(statuts)} |")
    lignes += ["", "## Entrées", "", "Questions : " + " ; ".join(f"« {q} »" for q in QUESTIONS) + ".", "",
               "Documents (résumé et classification du document entier) : "
               + ", ".join(f"`{d}`" for d in DOCUMENTS) + ".", "",
               f"Les durées détaillées de chaque appel figurent dans `{chemin.with_suffix('.json').name}`.", ""]
    chemin.write_text("\n".join(lignes), encoding="utf-8")


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--api", default=None, help="URL de l'API (défaut : ASSISTANT_API_BASE_URL)")
    parser.add_argument("--repetitions", type=int, default=5)
    parser.add_argument("--sortie", type=Path, default=Path("docs/t18/rapport_latence"))
    parser.add_argument("--email", default=os.getenv("LATENCE_EMAIL"))
    parser.add_argument("--rapport-seul", action="store_true", help="réécrit le .md depuis le .json existant, sans mesurer")
    args = parser.parse_args()
    if args.rapport_seul:
        resultat = json.loads(args.sortie.with_suffix(".json").read_text(encoding="utf-8"))
        ecrire_markdown(args.sortie.with_suffix(".md"), resultat)
        return 0
    load_dotenv(".env")
    api = args.api or os.getenv("ASSISTANT_API_BASE_URL") or "http://127.0.0.1:8000"
    ollama = os.getenv("OLLAMA_BASE_URL") or "http://localhost:11434"
    modeles = [os.getenv("OLLAMA_MODEL") or "qwen2.5:1.5b-instruct", os.getenv("EMBEDDING_MODEL") or "bge-m3"]
    if not args.email:
        print("Erreur : indiquer --email ou LATENCE_EMAIL.", file=sys.stderr)
        return 1
    mot_de_passe = os.getenv("LATENCE_MOT_DE_PASSE") or getpass.getpass("Mot de passe : ")
    total = args.repetitions + 1
    identifiants = {"email": args.email, "password": mot_de_passe}

    with httpx.Client(base_url=api, timeout=600, trust_env=False) as client:
        if not connecter(client, identifiants):
            print("Erreur : connexion refusée.", file=sys.stderr)
            return 1
        documents = {d["reference"]: d["version_id"] for d in client.get("/api/v1/documents").json()}
        manquants = [reference for reference in DOCUMENTS if reference not in documents]
        if manquants:
            print(f"Erreur : documents validés absents : {', '.join(manquants)}.", file=sys.stderr)
            return 1
        versions = [documents[reference] for reference in DOCUMENTS]
        if len(QUESTIONS) < total or len(versions) < total:
            print(f"Erreur : {total} questions et documents distincts sont nécessaires.", file=sys.stderr)
            return 1

        plan = {
            "login": ("POST /api/v1/auth/login", lambda i: ("POST", "/api/v1/auth/login", {"json": identifiants})),
            "search": ("POST /api/v1/search", lambda i: ("POST", "/api/v1/search", {"json": {"question": QUESTIONS[i]}})),
            "answer": ("POST /api/v1/answer", lambda i: ("POST", "/api/v1/answer", {"json": {"question": QUESTIONS[i]}})),
            "questions": ("POST /api/v1/questions",
                          lambda i: ("POST", "/api/v1/questions", {"json": {"question": QUESTIONS[i]}})),
            "summarize": ("POST /api/v1/summarize",
                          lambda i: ("POST", "/api/v1/summarize", {"json": {"version_id": versions[i]}})),
            "classify": ("POST /api/v1/classify",
                         lambda i: ("POST", "/api/v1/classify", {"json": {"version_id": versions[i]}})),
        }
        fonctions = {}
        for nom, (route, requete) in plan.items():
            connecter(client, identifiants)
            decharger_modeles(ollama, modeles)
            appels = []
            for i in range(total):
                methode, chemin, options = requete(i)
                appel = mesurer(client, methode, chemin, **options)
                if appel["http"] == 401 and connecter(client, identifiants):
                    appel = mesurer(client, methode, chemin, **options)  # jeton expiré pendant la série
                if appel["http"] == 401:
                    print("Erreur : authentification perdue pendant la mesure.", file=sys.stderr)
                    return 1
                appels.append({"entree": i, **appel})
                print(f"{nom:<10} appel {i + 1}/{total} : {appel['duree_s']:.2f} s ({appel['http']} {appel['statut']})")
            fonctions[nom] = {"route": route, "premier": appels[0], "suivants": appels[1:],
                              "synthese": synthese(appels[1:])}

    resultat = {
        "date": datetime.now().astimezone().isoformat(timespec="seconds"), "api": api,
        "repetitions": args.repetitions, "objectif_indicatif_s": OBJECTIF_S, "garanti": False,
        "machine": machine(ollama, modeles), "configuration_ollama": reglages_ollama(), "questions": list(QUESTIONS), "documents": list(DOCUMENTS),
        "fonctions": fonctions,
    }
    args.sortie.parent.mkdir(parents=True, exist_ok=True)
    args.sortie.with_suffix(".json").write_text(json.dumps(resultat, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    ecrire_markdown(args.sortie.with_suffix(".md"), resultat)
    print(f"Rapport : {args.sortie.with_suffix('.md')} et {args.sortie.with_suffix('.json')}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
