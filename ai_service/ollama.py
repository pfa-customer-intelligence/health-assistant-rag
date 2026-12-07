"""Client local pour la vérification de démarrage du modèle."""

from dataclasses import dataclass

import httpx


@dataclass(frozen=True)
class ModelDiagnostic:
    model: str
    reply: str


class OllamaDiagnosticError(Exception):
    def __init__(self, code: str):
        super().__init__(code)
        self.code = code


def check_model(base_url: str, model: str) -> ModelDiagnostic:
    """Envoie une phrase fixe de test au modèle configuré."""
    try:
        with httpx.Client(base_url=base_url, timeout=90.0, trust_env=False) as client:
            response = client.post(
                "/api/generate",
                json={
                    "model": model,
                    "prompt": "Réponds uniquement par le mot Bonjour.",
                    "stream": False,
                    "options": {"temperature": 0, "num_predict": 16, "num_ctx": 2048},
                },
            )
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
    return ModelDiagnostic(model=model, reply=reply.strip())