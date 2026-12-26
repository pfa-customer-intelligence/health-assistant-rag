"""Frontières du découpage MVC, lues dans les imports, et traduction HTTP des erreurs."""

import ast
from pathlib import Path

import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient

from backend.controllers.errors import HTTP_STATUS, register_error_handlers
from backend.services.errors import ServiceError

BACKEND = Path(__file__).resolve().parents[1] / "backend"
FORBIDDEN = {
    "models": ("fastapi", "backend.services", "backend.views", "backend.controllers"),
    "services": ("fastapi", "backend.views", "backend.controllers"),
    "views": ("fastapi", "sqlalchemy", "backend.models", "backend.controllers"),
    "controllers": ("backend.models",),
}
# Seul contrôleur autorisé à toucher aux données : il ouvre la session de la requête.
ALLOWED = {("controllers/sessions.py", "backend.models.session")}


def _imports(path: Path) -> set[str]:
    names = set()
    for node in ast.walk(ast.parse(path.read_text(encoding="utf-8"))):
        if isinstance(node, ast.Import):
            names.update(alias.name for alias in node.names)
        elif isinstance(node, ast.ImportFrom):
            names.add(node.module)
            names.update(f"{node.module}.{alias.name}" for alias in node.names)
    return names


@pytest.mark.parametrize("layer", FORBIDDEN)
def test_layer_imports_only_what_it_may(layer):
    files = sorted((BACKEND / layer).glob("*.py"))
    assert len(files) > 1
    for path in files:
        relative = f"{layer}/{path.name}"
        for name in _imports(path):
            if any(name == allowed or name.startswith(allowed + ".")
                   for file, allowed in ALLOWED if file == relative):
                continue
            assert not any(name == root or name.startswith(root + ".")
                           for root in FORBIDDEN[layer]), f"{relative} importe {name}"


@pytest.mark.parametrize("kind,status", HTTP_STATUS.items())
def test_service_error_becomes_http_response(kind, status):
    app = FastAPI()
    register_error_handlers(app)

    @app.get("/")
    def fail():
        raise ServiceError(kind, "code_stable", "Message affiché.")

    response = TestClient(app).get("/")
    assert response.status_code == status
    assert response.json() == {"detail": {"code": "code_stable", "message": "Message affiché."}}
    assert ("WWW-Authenticate" in response.headers) == (kind == "unauthenticated")
