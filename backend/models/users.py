"""Accès PostgreSQL aux comptes utilisateurs pour T11.

Les fonctions renvoient des `Account` (sans dépendance SQLAlchemy) afin que la couche
HTTP et les tests puissent travailler avec un annuaire factice.
"""

from uuid import UUID

from sqlalchemy import select
from sqlalchemy.orm import Session

from backend.auth.accounts import Account
from backend.models.tables import User


def _account(user: User) -> Account:
    return Account(
        id=user.id,
        email=user.email,
        password_hash=user.password_hash,
        role=user.role,  # type: ignore[arg-type]
    )


def find_by_email(session: Session, email: str) -> Account | None:
    """Retourne le compte d'un email normalisé (minuscules), sinon `None`."""
    user = session.scalar(select(User).where(User.email == email))
    return _account(user) if user is not None else None


def find_by_id(session: Session, user_id: UUID) -> Account | None:
    """Retourne le compte d'un identifiant, sinon `None`."""
    user = session.get(User, user_id)
    return _account(user) if user is not None else None


def update_password_hash(session: Session, user_id: UUID, password_hash: str) -> bool:
    """Remplace le hash d'un compte existant et valide la transaction."""
    user = session.get(User, user_id)
    if user is None:
        return False
    user.password_hash = password_hash
    session.commit()
    return True


def create_user(
    session: Session, *, email: str, password_hash: str, role: str,
) -> Account:
    """Crée un compte normalisé en minuscules et valide la transaction."""
    user = User(email=email.strip().lower(), password_hash=password_hash, role=role)
    session.add(user)
    session.commit()
    return _account(user)
