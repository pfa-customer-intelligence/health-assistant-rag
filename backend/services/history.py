"""Service d'historique T11 : le propriétaire vient uniquement de l'authentification.

Les routes de T13 appelleront ces fonctions avec le compte issu de `require_user`.
Aucune fonction n'accepte d'identifiant utilisateur fourni par le client : il est donc
impossible de lire ou d'écrire l'historique d'un autre compte en modifiant le corps ou
la requête. L'accès à `backend/models/history.py` est différé pour rester testable sans base.
"""

from typing import TYPE_CHECKING, Any, Protocol
from uuid import UUID

from backend.auth.accounts import Account

if TYPE_CHECKING:
    from backend.models.tables import Citation, Interaction


class HistoryStore(Protocol):
    """Opérations d'historique attendues du stockage."""

    def save_interaction(
        self, session: Any, *, user_id: UUID, question: str, answer: str,
        citations: tuple[Any, ...] = (),
    ) -> "Interaction":
        ...

    def list_history(self, session: Any, *, user_id: UUID) -> list["Interaction"]:
        ...

    def list_citations(
        self, session: Any, *, user_id: UUID, interaction_id: UUID,
    ) -> list["Citation"]:
        ...


def _history_store() -> HistoryStore:
    """Importe le stockage SQLAlchemy au moment de l'appel, pas au chargement."""
    from backend.models import history

    return history


def record_interaction(
    session: Any, *, account: Account, question: str, answer: str,
    citations: tuple[Any, ...] = (),
) -> "Interaction":
    """Enregistre une interaction pour le compte authentifié uniquement."""
    return _history_store().save_interaction(
        session,
        user_id=account.id,
        question=question,
        answer=answer,
        citations=citations,
    )


def read_history(session: Any, *, account: Account) -> list["Interaction"]:
    """Liste l'historique du seul compte authentifié."""
    return _history_store().list_history(session, user_id=account.id)


def read_citations(
    session: Any, *, account: Account, interaction_id: UUID,
) -> list["Citation"]:
    """Lit les citations d'une interaction seulement si elle appartient au compte."""
    return _history_store().list_citations(
        session, user_id=account.id, interaction_id=interaction_id,
    )
