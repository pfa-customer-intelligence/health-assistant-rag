"""Sessions PostgreSQL ouvertes par requête, remplaçables dans les tests."""

from collections.abc import Iterator

from sqlalchemy.orm import Session

from backend.models.session import make_session_factory


def _short_session() -> Iterator[Session]:
    session = make_session_factory()()
    try:
        yield session
    finally:
        session.close()


def get_session() -> Iterator[Session]:
    """Session des routes documentaires ; T04 garde ses propres transactions."""
    yield from _short_session()


def get_search_session() -> Iterator[Session]:
    """Session des questions, de la recherche et de l'historique."""
    yield from _short_session()
