"""Résumé documentaire de T09, avec références construites côté application.

Un document court est résumé en un appel. Un document long est résumé en plusieurs étapes
(résumés partiels, puis fusion) ; les références restent celles des passages d'origine.
"""

import json
import re
from dataclasses import dataclass
from typing import Any, Literal, Sequence

from pydantic import BaseModel, ConfigDict, Field, ValidationError

from ai_service.ollama import OllamaDiagnosticError, generate, local_model_configuration
from ai_service.prompts.summary_v1 import PROMPT_VERSION, REDUCE_SYSTEM_PROMPT, SYSTEM_PROMPT
from business.safety import unsafe_generated_text

SummaryStatus = Literal["summarized", "insufficient_content"]

MAX_PASSAGES = 48         # au-delà, le résumé porte sur les premiers passages et le signale
MAX_GROUP_PASSAGES = 6    # passages (ou résumés partiels) par appel au modèle
MAX_GROUP_CHARS = 9000    # taille d'un appel : reste sous num_ctx=8192 avec la réponse
MAX_REDUCE_ROUNDS = 4

_SOURCE_MARKER = re.compile(r"\[\s*\d+\s*\]|https?://", re.IGNORECASE)
_NUMBER = re.compile(r"\d+(?:[.,]\d+)?")

MESSAGE_INSUFFICIENT = "Les passages disponibles ne permettent pas de produire un résumé."


class SummarySegment(BaseModel):
    model_config = ConfigDict(extra="forbid", strict=True)
    text: str = Field(min_length=1, max_length=1500)
    source_ids: list[int] = Field(min_length=1, max_length=6)


class GeneratedSummary(BaseModel):
    model_config = ConfigDict(extra="forbid", strict=True)
    status: SummaryStatus
    segments: list[SummarySegment] = Field(max_length=8)


@dataclass(frozen=True)
class SourcePassage:
    """Passage d'un document, dans l'ordre du document. `reference` est celle de la recherche."""
    passage_id: str
    text: str
    reference: Any


@dataclass(frozen=True)
class Citation:
    number: int
    passage_id: str
    reference: Any


@dataclass(frozen=True)
class SummaryResult:
    status: SummaryStatus
    summary: str | None
    message: str | None
    citations: list[Citation]
    limits: list[str]
    prompt_version: str = PROMPT_VERSION
    passages_selected: int = 0
    passages_used: int = 0


@dataclass(frozen=True)
class _Item:
    """Élément transmis au modèle : un passage, ou un résumé partiel."""
    text: str
    sources: frozenset  # numéros (à partir de 1) des passages d'origine


def _numbers(text: str) -> set[str]:
    return {n.replace(",", ".") for n in _NUMBER.findall(text)}


def _span(sources: frozenset, used: Sequence[SourcePassage]) -> str:
    """Pages couvertes par les passages `sources` (numéros à partir de 1), ou leurs numéros à défaut."""
    numbers = sorted(sources)
    starts, ends = [], []
    for number in numbers:
        reference = used[number - 1].reference
        start, end = getattr(reference, "page_start", None), getattr(reference, "page_end", None)
        if start is None or end is None:
            first, last = numbers[0], numbers[-1]
            return f"passage {first}" if first == last else f"passages {first} à {last}"
        starts.append(start)
        ends.append(end)
    first, last = min(starts), max(ends)
    return f"page {first}" if first == last else f"pages {first} à {last}"


def _sources(items: list[_Item]) -> frozenset:
    return frozenset().union(*(item.sources for item in items))


def _groups(items: list[_Item]) -> list[list[_Item]]:
    groups: list[list[_Item]] = []
    current: list[_Item] = []
    size = 0
    for item in items:
        if current and (len(current) >= MAX_GROUP_PASSAGES or size + len(item.text) > MAX_GROUP_CHARS):
            groups.append(current)
            current, size = [], 0
        current.append(item)
        size += len(item.text)
    if current:
        groups.append(current)
    return groups


def _call(items: dict[int, _Item], system: str, key: str) -> list[_Item]:
    base_url, model = local_model_configuration()
    prompt = json.dumps(
        {key: [{"id": number, "texte": item.text} for number, item in items.items()]},
        ensure_ascii=False,
    )
    reply = generate(
        base_url, model, prompt, system=system,
        output_format=GeneratedSummary.model_json_schema(),
        options={"temperature": 0, "num_ctx": 8192, "num_predict": 1024},
    )
    try:
        result = GeneratedSummary.model_validate_json(reply)
    except ValidationError as exc:
        raise OllamaDiagnosticError("ollama_invalid_response") from exc

    if result.status == "insufficient_content":
        if result.segments:
            raise OllamaDiagnosticError("ollama_invalid_response")
        return []
    if not result.segments:
        raise OllamaDiagnosticError("ollama_invalid_response")

    produced: list[_Item] = []
    for segment in result.segments:
        text = segment.text.strip()
        if not text or _SOURCE_MARKER.search(text) or unsafe_generated_text(text):
            raise OllamaDiagnosticError("ollama_invalid_response")
        cited = []
        for source_id in dict.fromkeys(segment.source_ids):
            item = items.get(source_id)
            if item is None:
                raise OllamaDiagnosticError("ollama_invalid_response")
            cited.append(item)
        # Fidélité des chiffres : tout nombre du résumé doit figurer dans les sources citées.
        allowed = set().union(*(_numbers(item.text) for item in cited))
        if not _numbers(text) <= allowed:
            raise OllamaDiagnosticError("ollama_invalid_response")
        produced.append(_Item(text, frozenset().union(*(item.sources for item in cited))))
    return produced


def summarize_passages(passages: Sequence[SourcePassage]) -> SummaryResult:
    if not passages:
        return SummaryResult(
            "insufficient_content", None, MESSAGE_INSUFFICIENT, [], [],
            passages_selected=0, passages_used=0,
        )

    limits: list[str] = []
    used = list(passages[:MAX_PASSAGES])
    selected, kept = len(passages), len(used)
    if selected > kept:
        limits.append(f"Seuls les {kept} premiers passages sur {selected} ont été résumés.")

    items = [_Item(passage.text, frozenset({index})) for index, passage in enumerate(used, start=1)]
    groups = _groups(items)

    partial: list[_Item] = []
    for group in groups:
        produced = _call(dict(enumerate(group, start=1)), SYSTEM_PROMPT, "passages")
        if not produced:
            limits.append(f"Passages non résumés : {_span(_sources(group), used)}.")
        partial.extend(produced)

    final = partial
    if len(groups) > 1:
        limits.append(f"Document long : résumé construit en plusieurs étapes à partir de {len(used)} passages.")
        for _ in range(MAX_REDUCE_ROUNDS):
            if not final:
                break
            batches = _groups(final)
            merged: list[_Item] = []
            for batch in batches:
                produced = _call(dict(enumerate(batch, start=1)), REDUCE_SYSTEM_PROMPT, "resumes_partiels")
                if not produced:
                    limits.append(f"Résumés partiels perdus à la fusion : {_span(_sources(batch), used)}.")
                merged.extend(produced)
            final = merged
            if len(batches) == 1:
                break
        else:
            raise OllamaDiagnosticError("ollama_invalid_response")  # la fusion ne converge pas

    if not final:
        return SummaryResult(
            "insufficient_content", None, MESSAGE_INSUFFICIENT, [], limits,
            passages_selected=selected, passages_used=kept,
        )

    citations: dict[int, Citation] = {}
    paragraphs = []
    for segment in final:
        markers = []
        for index in sorted(segment.sources):
            if index not in citations:
                passage = used[index - 1]
                citations[index] = Citation(len(citations) + 1, passage.passage_id, passage.reference)
            markers.append(f"[{citations[index].number}]")
        paragraphs.append(f"{segment.text} {' '.join(markers)}")
    return SummaryResult(
        "summarized", "\n\n".join(paragraphs), None, list(citations.values()), limits,
        passages_selected=selected, passages_used=kept,
    )
