"""Alias littéraux du cahier des charges pour les parcours T12/T13.

Les routes canoniques restent `/api/v1/…`. Les chemins demandés par le cahier des
charges (`/api/documents`, `/api/questions`, `/api/history`) exposent les mêmes
handlers, donc les mêmes dépendances d'authentification et les mêmes DTO.
"""

from fastapi import FastAPI

from backend.controllers.documents import deposit_document, list_documents
from backend.controllers.questions import ask_question, read_history_route
from backend.controllers.document_analysis import classify, summarize
from backend.controllers.search import search


def register_literal_aliases(app: FastAPI) -> None:
    """Monte les chemins littéraux sans les dupliquer dans le schéma OpenAPI."""
    app.add_api_route(
        "/api/documents", list_documents, methods=["GET"], include_in_schema=False,
    )
    app.add_api_route(
        "/api/documents", deposit_document, methods=["POST"], status_code=201,
        include_in_schema=False,
    )
    app.add_api_route(
        "/api/questions", ask_question, methods=["POST"], include_in_schema=False,
    )
    app.add_api_route(
        "/api/history", read_history_route, methods=["GET"], include_in_schema=False,
    )
    app.add_api_route("/api/search", search, methods=["POST"], include_in_schema=False)
    app.add_api_route("/api/summarize", summarize, methods=["POST"], include_in_schema=False)
    app.add_api_route("/api/classify", classify, methods=["POST"], include_in_schema=False)
