"""Génération de texte avec Ollama en local."""

import math
import os

from dataclasses import dataclass
from urllib.parse import urlsplit

import httpx


DEFAULT_MODEL = "qwen2.5:1.5b-instruct"
DEFAULT_TIMEOUT_SECONDS = 90.0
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


class OllamaDiagnosticError(Exception):
    def __init__(self, code: str):
        super().__init__(code)
        self.code = code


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
    reply = generate(
        base_url, model, "Réponds uniquement par le mot Bonjour.",
        options={"temperature": 0, "num_predict": 16, "num_ctx": 2048},
    )
    return ModelDiagnostic(model=model, reply=reply)


def generate(
    base_url: str, model: str, prompt: str, *,
    options: dict[str, int], system: str | None = None, output_format: dict | None = None,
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
        raise OllamaDiagnosticError("ollama_invalid_response") from exc
    except httpx.RequestError as exc:
        raise OllamaDiagnosticError("ollama_unavailable") from exc

    try:
        payload = response.json()
    except ValueError as exc:
        raise OllamaDiagnosticError("ollama_invalid_response") from exc
    if not isinstance(payload, dict) or payload.get("done") is not True:
        raise OllamaDiagnosticError("ollama_invalid_response")
    reply = payload.get("response")
    if not isinstance(reply, str) or not reply.strip():
        raise OllamaDiagnosticError("ollama_invalid_response")
    return reply.strip()