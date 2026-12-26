"""Annuaire des comptes pour l'authentification T11.

La couche HTTP ne parle qu'au protocole `UserDirectory`. L'implémentation PostgreSQL
n'est importée qu'à l'exécution d'une requête protégée, ce qui garde le reste du code
testable sans base et découple les routes du moteur SQL.
"""

from collections.abc import Iterator
from functools import lru_cache
from typing import Any, Protocol
from uuid import UUID

from backend.auth.accounts import Account


class UserDirectory(Protocol):
    """Opérations minimales attendues d'un annuaire de comptes."""

    def by_email(self, email: str) -> Account | None:
        """Retourne le compte correspondant à l'email normalisé, sinon `None`."""

    def by_id(self, user_id: UUID) -> Account | None:
        """Retourne le compte correspondant à l'identifiant, sinon `None`."""

    def update_password_hash(self, user_id: UUID, password_hash: str) -> None:
        """Remplace le hash d'un compte existant, sans exposer le mot de passe."""


class DatabaseUserDirectory:
    """Annuaire adossé à PostgreSQL via `backend/models/users.py`."""

    def __init__(self, session: Any) -> None:
        self._session = session

    def by_email(self, email: str) -> Account | None:
        from backend.models.users import find_by_email

        return find_by_email(self._session, email)

    def by_id(self, user_id: UUID) -> Account | None:
        from backend.models.users import find_by_id

        return find_by_id(self._session, user_id)

    def update_password_hash(self, user_id: UUID, password_hash: str) -> None:
        from backend.models.users import update_password_hash

        update_password_hash(self._session, user_id, password_hash)


@lru_cache(maxsize=1)
def _session_factory() -> Any:
    """Crée la fabrique de sessions (et son moteur) une seule fois par processus."""
    from backend.models.session import make_session_factory

    return make_session_factory()


def get_user_directory() -> Iterator[UserDirectory]:
    """Ouvre une session courte par requête et la referme systématiquement."""
    session = _session_factory()()
    try:
        yield DatabaseUserDirectory(session)
    finally:
        session.close()
