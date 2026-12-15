"""Service T10 : classification d'un document validé indexé.

Le résultat est une proposition documentaire ; le service ne modifie ni la catégorie en base,
ni le statut de validation de la version, et n'attribue jamais de validation médicale.
"""

from dataclasses import dataclass
from uuid import UUID

from ai_service.classify import (
    PROMPT_VERSION, CategoryCode, ClassificationEvidence, ClassificationStatus, classify_passages,
)
from ai_service.document_passages import passages_of_version, version_reference
from ai_service.indexing.store import PassageStore
from ai_service.search import Reference


@dataclass(frozen=True)
class DocumentClassification:
    status: ClassificationStatus
    version_id: UUID
    document_id: UUID | None
    reference: str
    title: str
    source: str
    source_url: str
    primary_category: CategoryCode | None
    secondary_categories: list[CategoryCode]
    justification: str | None
    message: str | None
    evidence: list[ClassificationEvidence]
    limits: list[str]
    prompt_version: str = PROMPT_VERSION
    passages_selected: int = 0
    passages_used: int = 0


def classify_document(store: PassageStore, version_id: UUID) -> DocumentClassification:
    """Classe une version validée indexée, ou signale l'incertitude / l'absence de contenu."""
    passages = passages_of_version(store, version_id)
    result = classify_passages(passages)
    identity: Reference | None = (
        passages[0].reference if passages else version_reference(store, version_id)
    )
    return DocumentClassification(
        status=result.status,
        version_id=version_id,
        document_id=identity.document_id if identity else None,
        reference=identity.reference if identity else "",
        title=identity.title if identity else "",
        source=identity.source if identity else "",
        source_url=identity.source_url if identity else "",
        primary_category=result.primary_category,
        secondary_categories=result.secondary_categories,
        justification=result.justification,
        message=result.message,
        evidence=result.evidence,
        limits=result.limits,
        prompt_version=result.prompt_version,
        passages_selected=result.passages_selected,
        passages_used=result.passages_used,
    )
