"""Contrôles communs des sorties du modèle (T08, T09 et T10). Chaque refus porte une raison fixe."""

import re
from collections.abc import Iterable
from typing import Any, TypeVar

from pydantic import BaseModel, ValidationError

from ai_service.ollama import refusal
from business.safety import unsafe_generated_text

Output = TypeVar("Output", bound=BaseModel)

_SOURCE_MARKER = re.compile(r"\[\s*\d+\s*\]|https?://", re.IGNORECASE)
_NUMBER = re.compile(r"\d+(?:[.,]\d+)?")
# Ponctuation et écritures chinoises, japonaises et coréennes.
_CJK = re.compile(
    "[\u1100-\u11ff\u2e80-\u303f\u3040-\u30ff\u3100-\u318f\u31a0-\u31ff\u3400-\u4dbf\u4e00-\u9fff"
    "\ua960-\ua97f\uac00-\ud7ff\uf900-\ufaff\uff66-\uffdc\U00020000-\U0003ffff]"
)

# Une ou deux phrases, sur une seule ligne. Un point suivi d'un chiffre est une décimale.
# Sans ce motif, le modèle écrit un long paragraphe, coupé à la limite de caractères (A3).
_SENTENCE = r'([^.!?"\\\x00-\x1f]|[.][0-9])+[.!?]'
_TEXT_PATTERN = f"^{_SENTENCE}( {_SENTENCE})?$"


def output_schema(
    schema: type[BaseModel], id_field: str, ids: Iterable[int], forms: Iterable[dict[str, dict[str, Any]]],
) -> dict[str, Any]:
    """Schéma JSON d'un appel. `id_field` n'accepte que les numéros `ids` transmis au modèle.

    `forms` donne une forme par statut, avec les contraintes de ses champs : la génération ne peut
    pas, par exemple, annoncer une réponse sans segment. Un texte libre fait une ou deux phrases."""
    result = schema.model_json_schema()
    definitions = result.pop("$defs", {})
    for part in (result, *definitions.values()):
        if id_field in part["properties"]:
            part["properties"][id_field]["items"] = {"type": "integer", "enum": list(ids)}
        for field in part["properties"].values():
            if "maxLength" in field:
                field["pattern"] = _TEXT_PATTERN
    return {"$defs": definitions, "anyOf": [
        {**result, "properties": {
            name: {**field, **form.get(name, {})} for name, field in result["properties"].items()
        }}
        for form in forms
    ]}


def parse_output(schema: type[Output], reply: str) -> Output:
    try:
        return schema.model_validate_json(reply)
    except ValidationError as exc:
        invalid_json = any(error["type"] == "json_invalid" for error in exc.errors(include_input=False))
        raise refusal("json_invalide" if invalid_json else "schema_invalide") from None


def checked_text(raw: str, limit: int) -> str:
    """Texte libre du modèle, ou refus.

    La grammaire d'Ollama coupe un texte à `limit` caractères sans rendre le JSON invalide :
    un texte qui atteint sa limite est donc considéré comme tronqué.
    """
    if len(raw) >= limit:
        raise refusal("texte_tronque")
    text = raw.strip()
    if not text:
        raise refusal("reponse_vide")
    if _CJK.search(text):
        raise refusal("langue_inattendue")
    if _SOURCE_MARKER.search(text):
        raise refusal("marqueur_interdit")
    if unsafe_generated_text(text):
        raise refusal("garde_fou")
    return text


def _numbers(text: str) -> set[str]:
    return {number.replace(",", ".") for number in _NUMBER.findall(text)}


def check_numbers(text: str, sources: Iterable[str]) -> None:
    """Fidélité des chiffres : tout nombre de `text` doit figurer dans l'une des `sources`."""
    if not _numbers(text) <= set().union(*map(_numbers, sources)):
        raise refusal("nombre_absent")


def merge_identical(segments: Iterable[tuple[str, Iterable[int]]]) -> list[tuple[str, list[int]]]:
    """Retire les textes strictement identiques, en gardant l'ordre et l'union de leurs sources."""
    merged: dict[str, dict[int, None]] = {}
    for text, sources in segments:
        merged.setdefault(text, {}).update(dict.fromkeys(sources))
    return [(text, list(sources)) for text, sources in merged.items()]
