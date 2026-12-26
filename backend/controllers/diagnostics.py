"""Contrôleur de l'état du service et du modèle local."""

from fastapi import APIRouter, Depends

from ai_service.ollama import ModelDiagnostic, check_model, local_model_configuration
from backend.controllers.access import require_admin

router = APIRouter(prefix="/api/v1")


@router.get("/health")
def health() -> dict[str, str]:
    """Confirme que le backend répond."""
    return {"status": "ok"}


@router.post("/diagnostics/model", dependencies=[Depends(require_admin)])
def model_diagnostic() -> ModelDiagnostic:
    """Vérifie la génération locale avec une phrase de test prédéfinie."""
    base_url, model = local_model_configuration()
    return check_model(base_url, model)
