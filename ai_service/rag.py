"""Réponse documentaire de T08, avec citations construites côté application."""

import json
import math
from dataclasses import dataclass
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field

from ai_service.ollama import GENERATION_OPTIONS, generate, local_model_configuration, model_call, refusal
from ai_service.output_checks import check_numbers, checked_text, merge_identical, output_schema, parse_output
from ai_service.prompts.rag_v2 import PROMPT_VERSION, SYSTEM_PROMPT
from ai_service.search import Reference, SearchHit, SearchResult
from business.clarity import needs_clarification

AnswerStatus = Literal["answered", "clarification_required", "insufficient_evidence"]
MAX_SEGMENTS = 5
MAX_SEGMENT_CHARS = 500
# Au-delà, le meilleur passage est trop loin de la question pour y répondre (réglage A3, docs/t08.md).
# La recherche garde son propre seuil, plus large : ai_service.search.MAX_DISTANCE.
MAX_ANSWER_DISTANCE = 0.53

MESSAGES = {
    "clarification_required": "Pouvez-vous préciser votre question documentaire ?",
    "insufficient_evidence": "Les passages disponibles ne permettent pas de répondre à cette question.",
}


class GeneratedSegment(BaseModel):
    model_config = ConfigDict(extra="forbid", strict=True)
    text: str = Field(min_length=1, max_length=MAX_SEGMENT_CHARS)
    source_ids: list[int] = Field(min_length=1, max_length=4)


class GeneratedAnswer(BaseModel):
    model_config = ConfigDict(extra="forbid", strict=True)
    status: AnswerStatus
    segments: list[GeneratedSegment] = Field(max_length=MAX_SEGMENTS)


# Une réponse a au moins un segment ; une abstention ou une demande de précision n'en a aucun.
FORMS = (
    {"status": {"enum": ["answered"]}, "segments": {"minItems": 1}},
    {"status": {"enum": ["insufficient_evidence", "clarification_required"]}, "segments": {"maxItems": 0}},
)


@dataclass(frozen=True)
class Citation:
    number: int
    passage_id: str
    reference: Reference


@dataclass(frozen=True)
class AnswerResult:
    status: AnswerStatus
    answer: str | None
    message: str | None
    citations: list[Citation]
    prompt_version: str = PROMPT_VERSION


def _without_answer(status: AnswerStatus) -> AnswerResult:
    return AnswerResult(status, None, MESSAGES[status], [])


def answer_question(question: str, search: SearchResult) -> AnswerResult:
    """Répond à partir des passages trouvés.

    Une question trop vague ou sans passage assez proche est traitée sans appel au modèle."""
    if needs_clarification(question):
        return _without_answer("clarification_required")
    if min((hit.distance for hit in search.passages), default=math.inf) > MAX_ANSWER_DISTANCE:
        return _without_answer("insufficient_evidence")

    base_url, model = local_model_configuration()
    with model_call("reponse", model):
        return _generate_answer(base_url, model, question, dict(enumerate(search.passages, start=1)))


def _generate_answer(base_url: str, model: str, question: str, context: dict[int, SearchHit]) -> AnswerResult:
    prompt = json.dumps({
        "question": question,
        "passages": [{"id": index, "texte": hit.text} for index, hit in context.items()],
    }, ensure_ascii=False)
    reply = generate(
        base_url, model, prompt, system=SYSTEM_PROMPT,
        output_format=output_schema(GeneratedAnswer, "source_ids", context, FORMS),
        options={**GENERATION_OPTIONS, "num_predict": 1024},
    )
    result = parse_output(GeneratedAnswer, reply)

    if result.status != "answered":
        if result.segments:
            raise refusal("statut_incoherent")
        return _without_answer(result.status)
    if not result.segments:
        raise refusal("statut_incoherent")

    citations: dict[int, Citation] = {}
    paragraphs = []
    for text, source_ids in merge_identical(
        (checked_text(segment.text, MAX_SEGMENT_CHARS), segment.source_ids) for segment in result.segments
    ):
        if not context.keys() >= set(source_ids):
            raise refusal("source_inconnue")
        check_numbers(text, [question, *(context[source_id].text for source_id in source_ids)])
        markers = []
        for source_id in source_ids:
            hit = context[source_id]
            if source_id not in citations:
                citations[source_id] = Citation(len(citations) + 1, hit.passage_id, hit.reference)
            markers.append(f"[{citations[source_id].number}]")
        paragraphs.append(f"{text} {' '.join(markers)}")
    return AnswerResult("answered", "\n\n".join(paragraphs), None, list(citations.values()))
