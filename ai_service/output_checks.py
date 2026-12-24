"""Contrôles communs des sorties du modèle (T08, T09 et T10). Chaque refus porte une raison fixe."""

import re
from typing import TypeVar

from pydantic import BaseModel, ValidationError

from ai_service.ollama import refusal
from business.safety import unsafe_generated_text

Output = TypeVar("Output", bound=BaseModel)

_SOURCE_MARKER = re.compile(r"\[\s*\d+\s*\]|https?://", re.IGNORECASE)


def parse_output(schema: type[Output], reply: str) -> Output:
    try:
        return schema.model_validate_json(reply)
    except ValidationError as exc:
        invalid_json = any(error["type"] == "json_invalid" for error in exc.errors(include_input=False))
        raise refusal("json_invalide" if invalid_json else "schema_invalide") from None


def checked_text(raw: str) -> str:
    """Texte libre du modèle, refusé s'il est vide, s'il écrit une source ou s'il enfreint un garde-fou."""
    text = raw.strip()
    if not text:
        raise refusal("reponse_vide")
    if _SOURCE_MARKER.search(text):
        raise refusal("marqueur_interdit")
    if unsafe_generated_text(text):
        raise refusal("garde_fou")
    return text
