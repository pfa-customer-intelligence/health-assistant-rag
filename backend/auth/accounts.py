"""Représentation d'un compte utilisateur, indépendante du stockage.

Ce module ne dépend ni de FastAPI ni de SQLAlchemy. La couche d'accès aux données
(`backend/models/users.py`) et la couche HTTP partagent ce même type.
"""

from dataclasses import dataclass
from uuid import UUID

from backend.auth.security import Role


@dataclass(frozen=True)
class Account:
    """Compte authentifiable : identité, secret haché et rôle autoritaire."""

    id: UUID
    email: str
    password_hash: str
    role: Role
