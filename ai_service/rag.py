"""Réponse documentaire de T08, avec citations construites côté application."""

import json
import math
from collections.abc import Iterable
from dataclasses import dataclass
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field

from ai_service.ollama import GENERATION_OPTIONS, generate, local_model_configuration, model_call, refusal
from ai_service.output_checks import output_schema, parse_output, removal_notice, verified_segments
from ai_service.prompts.rag_v3 import INSTRUCTION_EN, INSTRUCTION_FR, PROMPT_VERSION, SYSTEM_PROMPT
from ai_service.search import MAX_LIMIT, Reference, SearchHit, SearchResult
from business.clarity import needs_clarification
from business.domain import mentions_domain
from business.language import is_english

AnswerStatus = Literal["answered", "clarification_required", "insufficient_evidence"]
MAX_SEGMENTS = 5
# Au-delà, le meilleur passage est trop loin de la question pour y répondre (réglage A3, docs/t08.md).
# La recherche garde son propre seuil, plus large : ai_service.search.MAX_DISTANCE.
MAX_ANSWER_DISTANCE = 0.53
# Entre ces deux seuils, une question sur une autre maladie peut être aussi proche qu'une question du
# corpus : elle doit nommer un mot du domaine (business.domain).
MAX_SURE_DISTANCE = 0.45
# Passages demandés à la recherche, puis transmis au modèle.
ANSWER_CANDIDATES = MAX_LIMIT
MAX_CONTEXT = 4
# Une question en français lit d'abord les passages en français, s'ils sont presque aussi
# proches que le meilleur : réponse en français et texte à lire plus court (T21).
MAX_FRENCH_CONTEXT = 2
FRENCH_MARGIN = 0.05

MESSAGES = {
    "clarification_required": "Pouvez-vous préciser votre question documentaire ?",
    "insufficient_evidence": "Les passages disponibles ne permettent pas de répondre à cette question.",
}
CLOSEST_PASSAGES_MESSAGE = (
    "Je n'ai pas pu rédiger une réponse vérifiable. "
    "Voici les passages des documents les plus proches de votre question."
)


class GeneratedSegment(BaseModel):
    model_config = ConfigDict(extra="forbid", strict=True)
    text: str = Field(min_length=1)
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


def _closest_passages(question: str, hits: Iterable[SearchHit]) -> AnswerResult:
    """Abstention. Une question du domaine reçoit les passages les plus proches, sans texte rédigé (T21)."""
    citations = [
        Citation(number, hit.passage_id, hit.reference) for number, hit in enumerate(hits, start=1)
    ] if mentions_domain(question) else []
    if not citations:
        return _without_answer("insufficient_evidence")
    return AnswerResult("insufficient_evidence", None, CLOSEST_PASSAGES_MESSAGE, citations)


def _too_far(question: str, distance: float) -> bool:
    """Indique si le meilleur passage est trop loin de la question pour y répondre."""
    return distance > MAX_ANSWER_DISTANCE or (distance > MAX_SURE_DISTANCE and not mentions_domain(question))


def _context(question: str, hits: list[SearchHit]) -> list[SearchHit]:
    """Passages transmis au modèle, du plus proche au plus éloigné."""
    if hits and not is_english(question):
        limit = min(MAX_ANSWER_DISTANCE, hits[0].distance + FRENCH_MARGIN)
        french = [hit for hit in hits if hit.language == "fr" and hit.distance <= limit]
        if french:
            return french[:MAX_FRENCH_CONTEXT]
    return hits[:MAX_CONTEXT]


def answer_question(question: str, search: SearchResult) -> AnswerResult:
    """Répond à partir des passages trouvés.

    Une question trop vague ou sans passage assez proche est traitée sans appel au modèle."""
    if needs_clarification(question):
        return _without_answer("clarification_required")
    if _too_far(question, min((hit.distance for hit in search.passages), default=math.inf)):
        return _closest_passages(question, search.passages[:MAX_CONTEXT])

    base_url, model = local_model_configuration()
    with model_call("reponse", model):
        return _generate_answer(base_url, model, question, dict(enumerate(_context(question, search.passages), start=1)))


def _generate_answer(base_url: str, model: str, question: str, context: dict[int, SearchHit]) -> AnswerResult:
    prompt = json.dumps({
        "passages": [{"id": index, "texte": hit.text} for index, hit in context.items()],
        "question": question,
        "consigne": INSTRUCTION_EN if is_english(question) else INSTRUCTION_FR,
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
        if result.status == "insufficient_evidence":
            return _closest_passages(question, context.values())
        return _without_answer(result.status)
    if not result.segments:
        raise refusal("statut_incoherent")

    segments, removed = verified_segments(
        ((segment.text, segment.source_ids) for segment in result.segments),
        {index: hit.text for index, hit in context.items()}, question,
    )
    if not segments:
        return _closest_passages(question, context.values())

    citations: dict[int, Citation] = {}
    paragraphs = []
    for text, source_ids in segments:
        markers = []
        for source_id in source_ids:
            hit = context[source_id]
            if source_id not in citations:
                citations[source_id] = Citation(len(citations) + 1, hit.passage_id, hit.reference)
            markers.append(f"[{citations[source_id].number}]")
        paragraphs.append(f"{text} {' '.join(markers)}")
    message = removal_notice(removed, "de cette réponse") if removed else None
    return AnswerResult("answered", "\n\n".join(paragraphs), message, list(citations.values()))

