"""Points d'entrée FastAPI du socle local T05."""

import os
from pathlib import Path

from dotenv import load_dotenv
from fastapi import FastAPI, HTTPException

from ai_service.ollama import ModelDiagnostic, OllamaDiagnosticError, check_model, validate_local_endpoint
from backend.search import router as search_router


load_dotenv(Path(__file__).resolve().parents[1] / ".env", encoding="utf-8-sig")

app = FastAPI(title="Assistant Santé — Socle local", version="0.1.0")
app.include_router(search_router)
DEFAULT_MODEL = "qwen2.5:1.5b-instruct"
MODEL_ERRORS = {
    "ollama_unavailable": (503, "Ollama est indisponible."),
    "model_missing": (503, "Le modèle configuré doit être installé dans Ollama."),
    "ollama_timeout": (504, "Le modèle local n'a pas répondu dans le délai prévu."),
    "ollama_invalid_response": (502, "Le service IA a renvoyé une réponse invalide."),
}


@app.get("/api/v1/health")
def health() -> dict[str, str]:
    """Confirme que le backend répond."""
    return {"status": "ok"}


@app.post("/api/v1/diagnostics/model")
def model_diagnostic() -> ModelDiagnostic:
    """Vérifie la génération locale avec une phrase de test prédéfinie."""
    base_url = os.getenv("OLLAMA_BASE_URL") or "http://localhost:11434"
    model = os.getenv("OLLAMA_MODEL") or DEFAULT_MODEL
    try:
        validate_local_endpoint(base_url)
        if not model.startswith("qwen2.5:") or "cloud" in model.lower():
            raise ValueError
    except ValueError as exc:
        raise HTTPException(
            status_code=503,
            detail={
                "code": "model_configuration",
                "message": "Configurer une URL Ollama locale et un modèle Qwen2.5 local.",
            },
        ) from exc

    try:
        return check_model(base_url, model)
    except OllamaDiagnosticError as exc:
        status, message = MODEL_ERRORS[exc.code]
        raise HTTPException(
            status_code=status, detail={"code": exc.code, "message": message}
        ) from exc