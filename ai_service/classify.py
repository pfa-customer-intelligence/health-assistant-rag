"""Classification documentaire T10 à partir des passages indexés T06.

Le modèle Qwen2.5 local propose une catégorie principale, des catégories secondaires pour un
document multithématique, ou signale son incertitude. L'application valide strictement la réponse,
rattache les preuves aux passages d'origine et ne modifie jamais le statut de validation du document.
"""

import json
import re
from dataclasses import dataclass, replace
from typing import Any, Literal, Sequence

from pydantic import BaseModel, ConfigDict, Field, ValidationError

from ai_service.ollama import OllamaDiagnosticError, generate, local_model_configuration
from ai_service.prompts.classification_v1 import PROMPT_VERSION, SYSTEM_PROMPT
from ai_service.summarize import SourcePassage
from business.safety import unsafe_generated_text

ClassificationStatus = Literal["classified", "uncertain", "insufficient_content"]
CategoryCode = Literal[
    "definition_mesure", "facteurs_risque", "hygiene_vie",
    "traitements", "complications", "suivi",
]

CATEGORIES: tuple[str, ...] = (
    "definition_mesure", "facteurs_risque", "hygiene_vie",
    "traitements", "complications", "suivi",
)

MAX_PASSAGES = 12       # passages représentatifs transmis au modèle
MAX_CHARS = 9000        # taille du contexte : reste sous num_ctx=8192 avec la réponse
MAX_SECONDARY = 3
MAX_EVIDENCE = 6

_SOURCE_MARKER = re.compile(r"\[\s*\d+\s*\]|https?://", re.IGNORECASE)

MESSAGE_INSUFFICIENT = "Les passages disponibles ne permettent pas de classer le document."
MESSAGE_UNCERTAIN = (
    "Les passages ne permettent pas de retenir une catégorie avec assez de certitude ; "
    "une revue humaine est requise."
)


class GeneratedClassification(BaseModel):
    model_config = ConfigDict(extra="forbid", strict=True)
    status: Literal["classified", "uncertain"]
    primary_category: CategoryCode | None
    secondary_categories: list[CategoryCode] = Field(max_length=MAX_SECONDARY)
    evidence_ids: list[int] = Field(max_length=MAX_EVIDENCE)
    justification: str = Field(min_length=1, max_length=1000)


@dataclass(frozen=True)
class ClassificationEvidence:
    passage_id: str
    reference: Any


@dataclass(frozen=True)
class ClassificationResult:
    status: ClassificationStatus
    primary_category: CategoryCode | None
    secondary_categories: list[CategoryCode]
    justification: str | None
    message: str | None
    evidence: list[ClassificationEvidence]
    limits: list[str]
    prompt_version: str = PROMPT_VERSION
    passages_selected: int = 0
    passages_used: int = 0


def _candidate_indices(total: int) -> list[int]:
    """Indices répartis sur tout le document, extrémités comprises, sans doublon."""
    if total <= MAX_PASSAGES:
        return list(range(total))
    return sorted({i * (total - 1) // (MAX_PASSAGES - 1) for i in range(MAX_PASSAGES)})


def _excerpt(text: str, limit: int) -> str:
    """Début de `text` d'au plus `limit` caractères, coupé à la fin d'un mot quand c'est possible."""
    cut = text[:limit]
    space = cut.rfind(" ")
    return (cut[:space] if space > 0 else cut).strip()


def _select_passages(passages: Sequence[SourcePassage]) -> tuple[list[SourcePassage], bool]:
    """Passages répartis sur le document, chacun réduit à une part égale de MAX_CHARS.

    Renvoie les passages (même passage_id et même référence) et indique si un extrait a été coupé.
    """
    indices = _candidate_indices(len(passages))
    share = MAX_CHARS // len(indices)
    used: list[SourcePassage] = []
    truncated = False
    for index in indices:
        passage = passages[index]
        if len(passage.text) > share:
            truncated = True
            passage = replace(passage, text=_excerpt(passage.text, share))
        used.append(passage)
    return used, truncated


def _evidence(ids: list[int], context: dict[int, SourcePassage]) -> list[ClassificationEvidence]:
    evidence: list[ClassificationEvidence] = []
    for source_id in dict.fromkeys(ids):
        hit = context.get(source_id)
        if hit is None:
            raise OllamaDiagnosticError("ollama_invalid_response")
        evidence.append(ClassificationEvidence(hit.passage_id, hit.reference))
    return evidence


def _call(passages: dict[int, SourcePassage]) -> ClassificationResult:
    base_url, model = local_model_configuration()
    prompt = json.dumps(
        {"passages": [{"id": number, "texte": passage.text} for number, passage in passages.items()]},
        ensure_ascii=False,
    )
    reply = generate(
        base_url, model, prompt, system=SYSTEM_PROMPT,
        output_format=GeneratedClassification.model_json_schema(),
        options={"temperature": 0, "num_ctx": 8192, "num_predict": 512},
    )
    try:
        result = GeneratedClassification.model_validate_json(reply)
    except ValidationError as exc:
        raise OllamaDiagnosticError("ollama_invalid_response") from exc

    justification = result.justification.strip()
    if not justification or _SOURCE_MARKER.search(justification) or unsafe_generated_text(justification):
        raise OllamaDiagnosticError("ollama_invalid_response")

    if result.status == "uncertain":
        if result.primary_category is not None or result.secondary_categories:
            raise OllamaDiagnosticError("ollama_invalid_response")
        return ClassificationResult(
            "uncertain", None, [], justification, MESSAGE_UNCERTAIN,
            _evidence(result.evidence_ids, passages), [],
        )

    if result.primary_category is None or not result.evidence_ids:
        raise OllamaDiagnosticError("ollama_invalid_response")
    if len(set(result.secondary_categories)) != len(result.secondary_categories):
        raise OllamaDiagnosticError("ollama_invalid_response")
    if result.primary_category in result.secondary_categories:
        raise OllamaDiagnosticError("ollama_invalid_response")
    return ClassificationResult(
        "classified", result.primary_category, list(result.secondary_categories),
        justification, None, _evidence(result.evidence_ids, passages), [],
    )


def classify_passages(passages: Sequence[SourcePassage]) -> ClassificationResult:
    if not passages:
        return ClassificationResult(
            "insufficient_content", None, [], None, MESSAGE_INSUFFICIENT, [], [],
            passages_selected=0, passages_used=0,
        )

    used, truncated = _select_passages(passages)
    limits: list[str] = []
    if truncated:
        limits.append(
            f"Classification appuyée sur des extraits de {len(used)} passages représentatifs sur {len(passages)}."
        )
    elif len(used) < len(passages):
        limits.append(
            f"Classification appuyée sur {len(used)} passages représentatifs sur {len(passages)}."
        )
    result = _call(dict(enumerate(used, start=1)))
    return replace(
        result, limits=limits,
        passages_selected=len(passages), passages_used=len(used),
    )
