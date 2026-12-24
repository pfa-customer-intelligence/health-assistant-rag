"""Génération de texte avec Ollama en local."""

import logging
import math
import os
import time
from collections import Counter
from collections.abc import Iterable
from contextlib import contextmanager
from contextvars import ContextVar
from dataclasses import asdict, dataclass, field
from urllib.parse import urlsplit

import httpx


logger = logging.getLogger(__name__)

DEFAULT_MODEL = "qwen2.5:1.5b-instruct"
DEFAULT_TIMEOUT_SECONDS = 90.0
# Options communes des réponses, des résumés et des classements. La pénalité de répétition est
# fixée ici : sa valeur par défaut dépend de la version d'Ollama (A3).
GENERATION_OPTIONS = {"temperature": 0, "num_ctx": 8192, "repeat_penalty": 1.1, "repeat_last_n": 256}
MODEL_ERRORS = {
    "model_configuration": (503, "Configurer une URL Ollama locale et un modèle Qwen2.5 local."),
    "ollama_unavailable": (503, "Ollama est indisponible."),
    "model_missing": (503, "Le modèle configuré doit être installé dans Ollama."),
    "ollama_timeout": (504, "Le modèle local n'a pas répondu dans le délai prévu."),
    "ollama_invalid_response": (502, "Le service IA a renvoyé une réponse invalide."),
}


def validate_local_endpoint(base_url: str) -> None:
    endpoint = urlsplit(base_url)
    if (
        endpoint.scheme != "http"
        or endpoint.hostname not in {"localhost", "127.0.0.1", "::1"}
        or endpoint.path not in ("", "/")
        or endpoint.username is not None
        or endpoint.query
        or endpoint.fragment
        or endpoint.port is None
    ):
        raise ValueError("Une URL Ollama locale est requise.")


@dataclass(frozen=True)
class ModelDiagnostic:
    model: str
    reply: str


# Raisons d'un refus « ollama_invalid_response ». Elles vont dans le journal et les rapports
# d'évaluation, jamais dans la réponse de l'API.
REFUSAL_REASONS = frozenset({
    "reponse_http", "reponse_vide", "sortie_coupee", "json_invalide", "schema_invalide",
    "statut_incoherent", "source_inconnue", "marqueur_interdit", "garde_fou", "nombre_absent",
    "preuve_absente", "categorie_incoherente", "fusion_non_convergente",
    "texte_tronque", "langue_inattendue",
})


class OllamaDiagnosticError(Exception):
    def __init__(self, code: str, reason: str | None = None):
        super().__init__(code)
        self.code = code
        self.reason = reason


def refusal(reason: str) -> OllamaDiagnosticError:
    """Sortie du modèle refusée : code public inchangé, raison fixe pour le diagnostic."""
    if reason not in REFUSAL_REASONS:
        raise ValueError("Raison de refus inconnue.")
    return OllamaDiagnosticError("ollama_invalid_response", reason)


@dataclass
class ModelCall:
    """Mesures d'un appel au modèle, sans aucun texte.

    `reason` reste vide si la sortie est acceptée. `removal_reasons` compte par raison les segments
    retirés d'une sortie acceptée."""
    function: str
    model: str
    reason: str | None = None
    removed_segments: int = 0
    removal_reasons: dict[str, int] = field(default_factory=dict)
    done_reason: str | None = None
    prompt_tokens: int | None = None
    output_tokens: int | None = None
    load_s: float | None = None
    prompt_s: float | None = None
    output_s: float | None = None
    duration_s: float | None = None


_current_call: ContextVar[ModelCall | None] = ContextVar("current_model_call", default=None)


@contextmanager
def model_call(function: str, model: str):
    """Journalise une ligne pour un appel : la génération puis les contrôles de sa sortie."""
    call = ModelCall(function, model)
    token = _current_call.set(call)
    start = time.perf_counter()
    try:
        yield
    except OllamaDiagnosticError as exc:
        call.reason = exc.reason or exc.code
        raise
    finally:
        _current_call.reset(token)
        call.duration_s = round(time.perf_counter() - start, 1)
        values = asdict(call)
        logger.info(
            "appel_modele " + " ".join(f"{name}=%s" for name in values),
            *(_log_value(value) for value in values.values()),
            extra={"model_call": values},
        )


def _log_value(value):
    if isinstance(value, dict):
        value = ",".join(f"{reason}:{count}" for reason, count in value.items()) or None
    return "-" if value is None else value


def record_removed(reasons: Iterable[str]) -> None:
    """Ajoute à la mesure de l'appel en cours les raisons des segments retirés."""
    if call := _current_call.get():
        call.removal_reasons = dict(Counter(reasons))
        call.removed_segments = sum(call.removal_reasons.values())


def _record_measures(payload: dict) -> None:
    call = _current_call.get()
    if call is None:
        return

    def number(name: str) -> int | None:
        value = payload.get(name)
        return value if isinstance(value, int) and not isinstance(value, bool) else None

    def seconds(name: str) -> float | None:
        value = number(name)
        return None if value is None else round(value / 1e9, 1)

    # Valeurs connues d'Ollama seulement : le journal ne reprend aucun texte reçu.
    done_reason = payload.get("done_reason")
    call.done_reason = done_reason if done_reason in {"stop", "length", "load", "unload"} else None
    call.prompt_tokens, call.output_tokens = number("prompt_eval_count"), number("eval_count")
    call.load_s = seconds("load_duration")
    call.prompt_s, call.output_s = seconds("prompt_eval_duration"), seconds("eval_duration")


def local_model_configuration() -> tuple[str, str]:
    base_url = os.getenv("OLLAMA_BASE_URL") or "http://localhost:11434"
    model = os.getenv("OLLAMA_MODEL") or DEFAULT_MODEL
    try:
        validate_local_endpoint(base_url)
        if not model.startswith("qwen2.5:") or "cloud" in model.lower():
            raise ValueError
    except ValueError as exc:
        raise OllamaDiagnosticError("model_configuration") from exc
    return base_url, model


def ollama_timeout_seconds() -> float:
    """Délai d'un appel à Ollama, lu dans OLLAMA_TIMEOUT_SECONDS (90 s par défaut)."""
    value = os.getenv("OLLAMA_TIMEOUT_SECONDS") or ""
    if not value.strip():
        return DEFAULT_TIMEOUT_SECONDS
    try:
        seconds = float(value)
    except ValueError:
        seconds = math.nan
    if not math.isfinite(seconds) or seconds <= 0:
        raise ValueError("OLLAMA_TIMEOUT_SECONDS doit être un nombre de secondes strictement positif.")
    return seconds


def check_model(base_url: str, model: str) -> ModelDiagnostic:
    """Envoie une phrase fixe de test au modèle configuré."""
    with model_call("diagnostic", model):
        reply = generate(
            base_url, model, "Réponds uniquement par le mot Bonjour.",
            options={"temperature": 0, "num_predict": 16, "num_ctx": 2048},
        )
    return ModelDiagnostic(model=model, reply=reply)


def generate(
    base_url: str, model: str, prompt: str, *,
    options: dict[str, float], system: str | None = None, output_format: dict | None = None,
) -> str:
    try:
        timeout = ollama_timeout_seconds()
    except ValueError as exc:
        raise OllamaDiagnosticError("model_configuration") from exc
    payload = {"model": model, "prompt": prompt, "stream": False, "options": options}
    if system is not None:
        payload["system"] = system
    if output_format is not None:
        payload["format"] = output_format
    try:
        with httpx.Client(base_url=base_url, timeout=timeout, trust_env=False) as client:
            response = client.post("/api/generate", json=payload)
        response.raise_for_status()
    except httpx.TimeoutException as exc:
        raise OllamaDiagnosticError("ollama_timeout") from exc
    except httpx.HTTPStatusError as exc:
        if exc.response.status_code == 404:
            raise OllamaDiagnosticError("model_missing") from exc
        raise refusal("reponse_http") from exc
    except httpx.RequestError as exc:
        raise OllamaDiagnosticError("ollama_unavailable") from exc

    try:
        payload = response.json()
    except ValueError as exc:
        raise refusal("reponse_http") from exc
    if not isinstance(payload, dict) or payload.get("done") is not True:
        raise refusal("reponse_http")
    _record_measures(payload)
    if payload.get("done_reason") == "length":
        raise refusal("sortie_coupee")
    reply = payload.get("response")
    if not isinstance(reply, str) or not reply.strip():
        raise refusal("reponse_vide")
    return reply.strip()
