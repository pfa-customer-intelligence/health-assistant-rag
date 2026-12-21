"""Client HTTP Streamlit vers FastAPI : Bearer T11, erreurs lisibles, 401 centralisé."""

import math
import os
import logging
from typing import Any
from urllib.parse import urlsplit

import httpx
import streamlit as st

API_URL = os.getenv("ASSISTANT_API_BASE_URL", "http://127.0.0.1:8000").rstrip("/")
_api_endpoint = urlsplit(API_URL)
if _api_endpoint.scheme != "https" and not (
    _api_endpoint.scheme == "http" and _api_endpoint.hostname in {"localhost", "127.0.0.1", "::1"}
):
    raise ValueError("L'API distante doit utiliser HTTPS.")
logging.getLogger("httpx").setLevel(logging.WARNING)
logging.getLogger("httpcore").setLevel(logging.WARNING)
SESSION_KEYS = (
    "access_token", "user_id", "email", "role",
    "chat_answer", "chat_error", "chat_history", "chat_question_input",
)


MODEL_TIMEOUT_MARGIN_SECONDS = 60.0
DEFAULT_OLLAMA_TIMEOUT_SECONDS = 90.0


def model_call_timeout(minimum: float) -> float:
    """Délai d'un appel FastAPI qui attend le modèle local.

    Vaut OLLAMA_TIMEOUT_SECONDS (90 par défaut) + 60 s, sans descendre sous ``minimum``.
    Une valeur invalide (non numérique, nulle ou négative) garde ``minimum``."""
    value = (os.getenv("OLLAMA_TIMEOUT_SECONDS") or "").strip()
    if not value:
        seconds = DEFAULT_OLLAMA_TIMEOUT_SECONDS
    else:
        try:
            seconds = float(value)
        except ValueError:
            return minimum
        if not math.isfinite(seconds) or seconds <= 0:
            return minimum
    return max(minimum, seconds + MODEL_TIMEOUT_MARGIN_SECONDS)


class ApiError(RuntimeError):
    def __init__(self, message: str, *, status_code: int | None = None, code: str = ""):
        super().__init__(message)
        self.message = message
        self.status_code = status_code
        self.code = code


def api_headers() -> dict[str, str]:
    """En-tête Bearer construit depuis le jeton stocké dans la session."""
    token = st.session_state.get("access_token")
    return {"Authorization": f"Bearer {token}"} if token else {}


def clear_session() -> None:
    """Vide l'authentification et les données privées du parcours (chat/historique)."""
    for key in SESSION_KEYS:
        st.session_state.pop(key, None)


def _error_message(response: httpx.Response) -> str:
    try:
        detail = response.json().get("detail")
    except ValueError:
        detail = None
    if isinstance(detail, dict):
        message = detail.get("message")
        if isinstance(message, str) and message:
            return message
    if response.status_code == 403:
        return "Cette action est réservée au rôle administrateur."
    if response.status_code == 409:
        return "Conflit : l'opération n'est pas compatible avec l'état actuel."
    if response.status_code == 422:
        return "Les données envoyées sont invalides."
    if response.status_code >= 500:
        return "Le service est indisponible pour le moment."
    return "La requête a échoué."


def api_request(
    method: str, path: str, *, json: Any = None, params: dict | None = None,
    data: dict | None = None, files: dict | None = None,
    timeout: float | httpx.Timeout = 30.0, auth: bool = True,
) -> Any:
    """Appelle FastAPI, gère 401 (session expirée) et erreurs lisibles."""
    headers = api_headers() if auth else {}
    try:
        response = httpx.request(
            method, f"{API_URL}{path}", headers=headers, json=json,
            params=params, data=data, files=files, timeout=timeout, trust_env=False,
        )
    except httpx.TransportError as exc:
        raise ApiError("La réponse de l’API n’a pas été reçue.", code="transport_error") from exc

    if response.status_code == 401 and auth:
        clear_session()
        raise ApiError("Session expirée. Reconnectez-vous.", status_code=401,
                       code="not_authenticated")
    if response.status_code >= 400:
        code = ""
        try:
            detail = response.json().get("detail")
            if isinstance(detail, dict):
                code = str(detail.get("code", ""))
        except ValueError:
            pass
        raise ApiError(
            _error_message(response), status_code=response.status_code, code=code,
        )
    if not response.content:
        return {}
    try:
        return response.json()
    except ValueError as exc:
        raise ApiError("Réponse invalide du serveur.") from exc


def read_source_pdf(version_id: str) -> tuple[bytes, str]:
    """Lit un PDF authentifié par UUID de version ; le jeton reste dans l'en-tête."""
    try:
        response = httpx.get(
            f"{API_URL}/api/v1/documents/versions/{version_id}/pdf",
            headers=api_headers(), timeout=30.0, trust_env=False,
        )
    except httpx.HTTPError as exc:
        raise ApiError("Le document source est indisponible.") from exc
    if response.status_code == 401:
        clear_session()
        raise ApiError("Session expirée. Reconnectez-vous.", status_code=401,
                       code="not_authenticated")
    if response.status_code >= 400:
        raise ApiError(
            _error_message(response), status_code=response.status_code,
        )
    return response.content, f"source-{version_id}.pdf"
