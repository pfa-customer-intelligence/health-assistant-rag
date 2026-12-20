"""Réponse documentaire de T08, avec citations construites côté application."""

import json
import re
from dataclasses import dataclass
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field, ValidationError

from ai_service.ollama import OllamaDiagnosticError, generate, local_model_configuration
from ai_service.prompts.rag_v1 import SYSTEM_PROMPT
from ai_service.search import Reference, SearchResult
from business.safety import unsafe_generated_text

AnswerStatus = Literal["answered", "clarification_required", "insufficient_evidence"]
PROMPT_VERSION = "rag-v1"
_SOURCE_MARKER = re.compile(r"\[\s*\d+\s*\]|https?://", re.IGNORECASE)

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
    reply = generate(
        base_url, model, prompt, system=SYSTEM_PROMPT,
        output_format=GeneratedAnswer.model_json_schema(),
        options={"temperature": 0, "num_ctx": 8192, "num_predict": 1024},
    )
    try:
        result = GeneratedAnswer.model_validate_json(reply)
    except ValidationError as exc:
        raise OllamaDiagnosticError("ollama_invalid_response") from exc

    if result.status != "answered":
        if result.segments:
            raise OllamaDiagnosticError("ollama_invalid_response")
        return AnswerResult(result.status, None, MESSAGES[result.status], [])
    if not result.segments:
        raise OllamaDiagnosticError("ollama_invalid_response")

    citations: dict[int, Citation] = {}
    paragraphs = []
    for segment in result.segments:
        text = segment.text.strip()
        if not text or _SOURCE_MARKER.search(text) or unsafe_generated_text(text):
            raise OllamaDiagnosticError("ollama_invalid_response")
        markers = []
        for source_id in dict.fromkeys(segment.source_ids):
            hit = context.get(source_id)
            if hit is None:
                raise OllamaDiagnosticError("ollama_invalid_response")
            if source_id not in citations:
                citations[source_id] = Citation(len(citations) + 1, hit.passage_id, hit.reference)
            markers.append(f"[{citations[source_id].number}]")
        paragraphs.append(f"{text} {' '.join(markers)}")
    return AnswerResult("answered", "\n\n".join(paragraphs), None, list(citations.values()))
