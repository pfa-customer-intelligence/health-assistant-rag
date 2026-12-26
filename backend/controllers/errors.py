"""Traduction HTTP des erreurs prévues : un seul endroit pour toutes les routes."""

from fastapi import FastAPI, Request
from fastapi.responses import JSONResponse

from ai_service.ollama import MODEL_ERRORS, OllamaDiagnosticError
from backend.services.errors import ErrorKind, ServiceError

HTTP_STATUS: dict[ErrorKind, int] = {
    "invalid": 422, "unauthenticated": 401, "not_found": 404, "conflict": 409,
    "unavailable": 503, "bad_response": 502, "timeout": 504,
}


async def service_error(request: Request, exc: ServiceError) -> JSONResponse:
    headers = {"WWW-Authenticate": "Bearer"} if exc.kind == "unauthenticated" else None
    return JSONResponse(
        status_code=HTTP_STATUS[exc.kind], headers=headers,
        content={"detail": {"code": exc.code, "message": exc.message}},
    )


async def model_error(request: Request, exc: OllamaDiagnosticError) -> JSONResponse:
    status, message = MODEL_ERRORS[exc.code]
    return JSONResponse(
        status_code=status, content={"detail": {"code": exc.code, "message": message}},
    )


def register_error_handlers(app: FastAPI) -> None:
    app.add_exception_handler(ServiceError, service_error)
    app.add_exception_handler(OllamaDiagnosticError, model_error)
