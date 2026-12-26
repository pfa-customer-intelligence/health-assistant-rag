"""Points d'entrée FastAPI du socle local T05 et des parcours T12/T13."""

from pathlib import Path
import logging

from dotenv import load_dotenv
from fastapi import Depends, FastAPI, HTTPException, Request
from fastapi.exceptions import RequestValidationError
from fastapi.responses import FileResponse, JSONResponse
from fastapi.staticfiles import StaticFiles

from ai_service.ollama import (
    MODEL_ERRORS, ModelDiagnostic, OllamaDiagnosticError, check_model, local_model_configuration,
)
from backend.aliases import register_literal_aliases
from backend.answer import router as answer_router
from backend.auth.dependencies import require_admin
from backend.auth.routes import router as auth_router
from backend.documents.routes import router as documents_router
from backend.document_analysis import router as document_analysis_router
from backend.questions import router as questions_router
from backend.search import router as search_router


load_dotenv(Path(__file__).resolve().parents[1] / ".env", encoding="utf-8-sig")

WEB_DIRECTORY = Path(__file__).resolve().parents[1] / "frontend" / "web"
# La page ne charge que ses propres fichiers ; blob: sert à afficher les PDF lus avec le jeton.
PAGE_SECURITY_POLICY = "; ".join((
    "default-src 'self'", "object-src 'self' blob:", "frame-src 'self' blob:",
    "base-uri 'none'", "form-action 'self'", "frame-ancestors 'none'",
))

app = FastAPI(title="Assistant Santé — Socle local", version="0.1.0")

# Les URL peuvent contenir une recherche libre. Ne jamais journaliser les URL,
# paramètres, corps, en-têtes, exceptions ou réponses de ces parcours.
logging.getLogger("uvicorn.access").disabled = True
logging.getLogger("httpx").setLevel(logging.WARNING)
logging.getLogger("httpcore").setLevel(logging.WARNING)
logger = logging.getLogger(__name__)
# Uvicorn ne règle que ses propres journaux : sans ce réglage, la ligne de mesure de chaque
# appel au modèle (code, nombres et durées, aucun texte) ne sortirait pas.
model_logger = logging.getLogger("ai_service.ollama")
model_logger.setLevel(logging.INFO)
if not model_logger.handlers:
    model_handler = logging.StreamHandler()
    model_handler.setFormatter(logging.Formatter("%(asctime)s %(levelname)s %(message)s"))
    model_logger.addHandler(model_handler)


@app.middleware("http")
async def private_response(request: Request, call_next):
    try:
        response = await call_next(request)
    except Exception:
        logger.error("request_processing_failed")
        response = JSONResponse(status_code=500, content={"detail": {
            "code": "internal_error", "message": "Le service est temporairement indisponible.",
        }})
    response.headers["Cache-Control"] = "private, no-store"
    response.headers["X-Content-Type-Options"] = "nosniff"
    return response


@app.exception_handler(RequestValidationError)
async def invalid_request(request: Request, exc: RequestValidationError) -> JSONResponse:
    # Le détail Pydantic contient par défaut les entrées rejetées.
    errors = [{"loc": error["loc"], "type": error["type"]} for error in exc.errors()]
    return JSONResponse(
        status_code=422,
        content={"detail": {
            "code": "invalid_request",
            "message": "Les données de la requête sont invalides.",
            "fields": errors,
        }},
    )


app.include_router(auth_router)
app.include_router(search_router)
app.include_router(answer_router)
app.include_router(documents_router)
app.include_router(document_analysis_router)
app.include_router(questions_router)

# Alias littéraux du cahier des charges (§6) : mêmes handlers, mêmes droits,
# mêmes DTO que les routes canoniques /api/v1/….
register_literal_aliases(app)


app.mount("/static", StaticFiles(directory=WEB_DIRECTORY), name="static")


@app.get("/", include_in_schema=False)
def web_page() -> FileResponse:
    """Sert l'interface web ; elle appelle ensuite les routes /api/v1."""
    return FileResponse(WEB_DIRECTORY / "index.html", headers={
        "Content-Security-Policy": PAGE_SECURITY_POLICY, "Referrer-Policy": "no-referrer",
    })


@app.get("/api/v1/health")
def health() -> dict[str, str]:
    """Confirme que le backend répond."""
    return {"status": "ok"}


@app.post("/api/v1/diagnostics/model", dependencies=[Depends(require_admin)])
def model_diagnostic() -> ModelDiagnostic:
    """Vérifie la génération locale avec une phrase de test prédéfinie."""
    try:
        base_url, model = local_model_configuration()
        return check_model(base_url, model)
    except OllamaDiagnosticError as exc:
        status, message = MODEL_ERRORS[exc.code]
        raise HTTPException(
            status_code=status, detail={"code": exc.code, "message": message}
        ) from exc
