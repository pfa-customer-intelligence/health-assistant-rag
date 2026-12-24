"""Réponse documentaire de T08, avec citations construites côté application."""

import json
from dataclasses import dataclass
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field

from ai_service.ollama import generate, local_model_configuration, model_call, refusal
from ai_service.output_checks import checked_text, parse_output
from ai_service.prompts.rag_v1 import SYSTEM_PROMPT
from ai_service.search import Reference, SearchHit, SearchResult

AnswerStatus = Literal["answered", "clarification_required", "insufficient_evidence"]
PROMPT_VERSION = "rag-v1"

MESSAGES = {
    "clarification_required": "Pouvez-vous préciser votre question documentaire ?",
    "insufficient_evidence": "Les passages disponibles ne permettent pas de répondre à cette question.",
}


class GeneratedSegment(BaseModel):
    model_config = ConfigDict(extra="forbid", strict=True)
    text: str = Field(min_length=1, max_length=3000)
    source_ids: list[int] = Field(min_length=1, max_length=4)


class GeneratedAnswer(BaseModel):
    model_config = ConfigDict(extra="forbid", strict=True)
    status: AnswerStatus
    segments: list[GeneratedSegment] = Field(max_length=8)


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


def answer_question(question: str, search: SearchResult) -> AnswerResult:
    if not search.passages:
        return AnswerResult("insufficient_evidence", None, MESSAGES["insufficient_evidence"], [])

    base_url, model = local_model_configuration()
    context = dict(enumerate(search.passages, start=1))
    prompt = json.dumps({
        "question": question,
        "passages": [{"id": index, "texte": hit.text} for index, hit in context.items()],
    }, ensure_ascii=False)
    with model_call("reponse", model):
        return _generate_answer(base_url, model, prompt, context)


def _generate_answer(base_url: str, model: str, prompt: str, context: dict[int, SearchHit]) -> AnswerResult:
    reply = generate(
        base_url, model, prompt, system=SYSTEM_PROMPT,
        output_format=GeneratedAnswer.model_json_schema(),
        options={"temperature": 0, "num_ctx": 8192, "num_predict": 1024},
    )
    result = parse_output(GeneratedAnswer, reply)

    if result.status != "answered":
        if result.segments:
            raise refusal("statut_incoherent")
        return AnswerResult(result.status, None, MESSAGES[result.status], [])
    if not result.segments:
        raise refusal("statut_incoherent")

    citations: dict[int, Citation] = {}
    paragraphs = []
    for segment in result.segments:
        text = checked_text(segment.text)
        markers = []
        for source_id in dict.fromkeys(segment.source_ids):
            hit = context.get(source_id)
            if hit is None:
                raise refusal("source_inconnue")
            if source_id not in citations:
                citations[source_id] = Citation(len(citations) + 1, hit.passage_id, hit.reference)
            markers.append(f"[{citations[source_id].number}]")
        paragraphs.append(f"{text} {' '.join(markers)}")
    return AnswerResult("answered", "\n\n".join(paragraphs), None, list(citations.values()))
