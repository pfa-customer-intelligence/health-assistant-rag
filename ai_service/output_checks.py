"""Contrôles communs des sorties du modèle (T08, T09 et T10). Chaque refus porte une raison fixe."""

import re
from collections.abc import Iterable, Mapping
from contextlib import contextmanager
from typing import Any, TypeVar

from pydantic import BaseModel, ValidationError

from ai_service.ollama import OllamaDiagnosticError, record_removed, refusal
from business.safety import unsafe_generated_text

Output = TypeVar("Output", bound=BaseModel)

_SOURCE_MARKER = re.compile(r"\[\s*\d+\s*\]|https?://", re.IGNORECASE)
_NUMBER = re.compile(r"\d+(?:[.,]\d+)?")
# Puce ou numéro d'étape ajouté par le modèle (« 1.2 Placez… », « 3) Notez… »), au début du texte ou après un
# deux-points. La majuscule qui suit le distingue d'une donnée (« 5 minutes », « 2 mesures »).
_STEP_NUMBER = re.compile(r"^[•*–-]\s+|(?:^|(?<=:\s))\d{1,2}(?:\.\d{1,2})*[.)]?\s+(?=[A-ZÀ-ÖØ-Þ])")
# Liste annoncée puis coupée au premier numéro : « … classes suivantes : 1.1. ».
_EMPTY_LIST = re.compile(r"\s*:\s*\d{1,2}(?:\.\d{1,2})*[.)]?\s*$")
# Ponctuation et écritures chinoises, japonaises et coréennes.
_CJK = re.compile(
    "[\u1100-\u11ff\u2e80-\u303f\u3040-\u30ff\u3100-\u318f\u31a0-\u31ff\u3400-\u4dbf\u4e00-\u9fff"
    "\ua960-\ua97f\uac00-\ud7ff\uf900-\ufaff\uff66-\uffdc\U00020000-\U0003ffff]"
)

# Limite unique des textes libres : réponses, résumés et justifications.
MAX_TEXT_CHARS = 300
# Une seule phrase, sur une seule ligne. Un point entre deux chiffres est une décimale. S'il suffisait
# d'un chiffre après le point, le modèle enchaînerait les phrases avec de faux numéros de note (A3).
# La borne est dans le motif : llama.cpp ignore maxLength dès qu'un motif est présent (A3).
_TEXT_PATTERN = r'^([^.!?"\\\x00-\x1f]|[0-9][.][0-9]){1,%d}[.!?]$' % MAX_TEXT_CHARS

# Une phrase refusée pour l'une de ces raisons est retirée ; les autres refus portent sur toute la sortie.
REMOVABLE_REASONS = frozenset({"nombre_absent", "texte_tronque", "langue_inattendue", "marqueur_interdit"})


def output_schema(
    schema: type[BaseModel], id_field: str, ids: Iterable[int], forms: Iterable[dict[str, dict[str, Any]]],
) -> dict[str, Any]:
    """Schéma JSON d'un appel. `id_field` n'accepte que les numéros `ids` transmis au modèle.

    `forms` donne une forme par statut, avec les contraintes de ses champs : la génération ne peut
    pas, par exemple, annoncer une réponse sans segment. Un texte libre fait une seule phrase bornée."""
    result = schema.model_json_schema()
    definitions = result.pop("$defs", {})
    for part in (result, *definitions.values()):
        if id_field in part["properties"]:
            part["properties"][id_field]["items"] = {"type": "integer", "enum": list(ids)}
        for field in part["properties"].values():
            if field.get("type") == "string" and "enum" not in field:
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


def checked_text(raw: str) -> str:
    """Texte libre du modèle, ou refus. Le garde-fou passe avant les autres contrôles.

    À la borne du motif, la grammaire impose la ponctuation finale, même au milieu d'un mot :
    un texte de plus de MAX_TEXT_CHARS caractères, ponctuation comprise, est donc tronqué.
    Les numéros d'étape sont retirés : ce ne sont pas des données à vérifier (T21).
    """
    text = _EMPTY_LIST.sub(".", _STEP_NUMBER.sub("", raw.strip()))
    if unsafe_generated_text(text):
        raise refusal("garde_fou")
    if len(raw) > MAX_TEXT_CHARS:
        raise refusal("texte_tronque")
    if not text:
        raise refusal("reponse_vide")
    if _CJK.search(text):
        raise refusal("langue_inattendue")
    if _SOURCE_MARKER.search(text):
        raise refusal("marqueur_interdit")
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


def verified_segments(
    segments: Iterable[tuple[str, list[int]]], context: Mapping[int, str], question: str = "",
) -> tuple[list[tuple[str, list[int]]], int]:
    """Segments vérifiés, textes identiques réunis, et nombre de segments retirés.

    `context` donne le texte de chaque source transmise. Les nombres de `question` sont acceptés.
    Une source inconnue ou un texte arrêté par le garde-fou refuse toute la sortie."""
    checked, kept, removed = [], [], []

    @contextmanager
    def removable():
        try:
            yield
        except OllamaDiagnosticError as exc:
            if exc.reason not in REMOVABLE_REASONS:
                raise
            removed.append(exc.reason)

    for text, sources in segments:
        if not context.keys() >= set(sources):
            raise refusal("source_inconnue")
        with removable():
            checked.append((checked_text(text), sources))
    for text, sources in merge_identical(checked):
        with removable():
            check_numbers(text, [question, *(context[source] for source in sources)])
            kept.append((text, sources))
    record_removed(removed)
    return kept, len(removed)


def removal_notice(removed: int, where: str) -> str:
    if removed == 1:
        return f"Une phrase non vérifiable a été retirée {where}."
    return f"{removed} phrases non vérifiables ont été retirées {where}."
