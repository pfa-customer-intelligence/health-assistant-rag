"""Résumé documentaire de T09, avec références construites côté application.

Un document court est résumé en un appel. Un document long est résumé en plusieurs étapes
(résumés partiels, puis fusion) à partir de passages répartis sur tout le document ; les
références restent celles des passages d'origine.
"""

import json
from dataclasses import dataclass
from typing import Any, Literal, Sequence

from pydantic import BaseModel, ConfigDict, Field

from ai_service.ollama import GENERATION_OPTIONS, generate, local_model_configuration, model_call, refusal
from ai_service.output_checks import (
    merge_identical, output_schema, parse_output, removal_notice, verified_segments,
)
from ai_service.prompts.summary_v3 import (
    INSTRUCTION, PARTIAL_SYSTEM_PROMPT, PROMPT_VERSION, REDUCE_SYSTEM_PROMPT, SYSTEM_PROMPT,
)
from ai_service.sampling import representative_indices

SummaryStatus = Literal["summarized", "insufficient_content"]

MAX_PASSAGES = 12         # au-delà, le résumé porte sur des passages représentatifs et le signale
MAX_GROUP_PASSAGES = 6    # passages par appel au modèle
MAX_GROUP_PARTIALS = 12   # segments partiels par fusion : ceux des 6 groupes d'un document long
MAX_GROUP_CHARS = 9000    # taille d'un appel : reste sous num_ctx=8192 avec la réponse
MAX_REDUCE_ROUNDS = 4
MAX_SEGMENTS = 6
MAX_PARTIAL_SEGMENTS = 2

MESSAGE_INSUFFICIENT = "Les passages disponibles ne permettent pas de produire un résumé."


class SummarySegment(BaseModel):
    model_config = ConfigDict(extra="forbid", strict=True)
    text: str = Field(min_length=1)
    source_ids: list[int] = Field(min_length=1, max_length=6)


class GeneratedSummary(BaseModel):
    model_config = ConfigDict(extra="forbid", strict=True)
    status: SummaryStatus
    segments: list[SummarySegment] = Field(max_length=MAX_SEGMENTS)


class GeneratedPartialSummary(GeneratedSummary):
    segments: list[SummarySegment] = Field(max_length=MAX_PARTIAL_SEGMENTS)


# Un résumé a au moins un segment ; un contenu insuffisant n'en a aucun.
FORMS = (
    {"status": {"enum": ["summarized"]}, "segments": {"minItems": 1}},
    {"status": {"enum": ["insufficient_content"]}, "segments": {"maxItems": 0}},
)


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


def select_passages(passages: Sequence[SourcePassage]) -> list[SourcePassage]:
    """Passages réellement transmis au modèle, premier et dernier du document compris."""
    return [passages[index] for index in representative_indices(len(passages), MAX_PASSAGES)]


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


def _groups(items: list[_Item], max_items: int) -> list[list[_Item]]:
    groups: list[list[_Item]] = []
    current: list[_Item] = []
    size = 0
    for item in items:
        if current and (len(current) >= max_items or size + len(item.text) > MAX_GROUP_CHARS):
            groups.append(current)
            current, size = [], 0
        current.append(item)
        size += len(item.text)
    if current:
        groups.append(current)
    return groups


def _distinct(items: list[_Item]) -> list[_Item]:
    return [_Item(text, frozenset(sources)) for text, sources in merge_identical((i.text, i.sources) for i in items)]


def _call(
    group: list[_Item], function: str, key: str, system: str, schema: type[GeneratedSummary],
) -> tuple[list[_Item], int]:
    """Segments produits à partir d'un groupe, et nombre de segments retirés."""
    base_url, model = local_model_configuration()
    with model_call(function, model):
        return _generate_items(base_url, model, dict(enumerate(group, start=1)), key, system, schema)


def _generate_items(
    base_url: str, model: str, items: dict[int, _Item], key: str, system: str, schema: type[GeneratedSummary],
) -> tuple[list[_Item], int]:
    prompt = json.dumps(
        {key: [{"id": number, "texte": item.text} for number, item in items.items()], "consigne": INSTRUCTION},
        ensure_ascii=False,
    )
    reply = generate(
        base_url, model, prompt, system=system,
        output_format=output_schema(schema, "source_ids", items, FORMS),
        options={**GENERATION_OPTIONS, "num_predict": 1024},
    )
    result = parse_output(schema, reply)

    if result.status == "insufficient_content":
        if result.segments:
            raise refusal("statut_incoherent")
        return [], 0
    if not result.segments:
        raise refusal("statut_incoherent")

    segments, removed = verified_segments(
        ((segment.text, segment.source_ids) for segment in result.segments),
        {number: item.text for number, item in items.items()},
    )
    return [_Item(text, _sources([items[number] for number in numbers])) for text, numbers in segments], removed


def summarize_passages(passages: Sequence[SourcePassage]) -> SummaryResult:
    if not passages:
        return SummaryResult(
            "insufficient_content", None, MESSAGE_INSUFFICIENT, [], [],
            passages_selected=0, passages_used=0,
        )

    limits: list[str] = []
    used = select_passages(passages)
    selected, kept = len(passages), len(used)
    if selected > kept:
        limits.append(f"Résumé appuyé sur {kept} passages représentatifs sur {selected}.")

    items = [_Item(passage.text, frozenset({index})) for index, passage in enumerate(used, start=1)]
    groups = _groups(items, MAX_GROUP_PASSAGES)
    # Un seul groupe : son résumé est déjà le résumé final.
    system, schema = (
        (SYSTEM_PROMPT, GeneratedSummary) if len(groups) == 1 else (PARTIAL_SYSTEM_PROMPT, GeneratedPartialSummary)
    )

    partial: list[_Item] = []
    removed = 0
    for group in groups:
        produced, dropped = _call(group, "resume", "passages", system, schema)
        removed += dropped
        if not produced:
            limits.append(f"Passages non résumés : {_span(_sources(group), used)}.")
        partial.extend(produced)

    final = _distinct(partial)
    if len(groups) > 1:
        limits.append(f"Document long : résumé construit en plusieurs étapes à partir de {len(used)} passages.")
        for _ in range(MAX_REDUCE_ROUNDS):
            if not final:
                break
            batches = _groups(final, MAX_GROUP_PARTIALS)
            merged: list[_Item] = []
            for batch in batches:
                produced, dropped = _call(batch, "fusion", "resumes_partiels", REDUCE_SYSTEM_PROMPT, GeneratedSummary)
                removed += dropped
                if not produced:
                    limits.append(f"Résumés partiels perdus à la fusion : {_span(_sources(batch), used)}.")
                merged.extend(produced)
            final = _distinct(merged)
            if len(batches) == 1:
                break
        else:
            raise refusal("fusion_non_convergente")  # la fusion ne converge pas

    if removed:
        limits.append(removal_notice(removed, "pendant la rédaction de ce résumé"))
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
