"""Service de connexion T11 : vérifie les identifiants et émet le jeton."""

from dataclasses import dataclass
from functools import lru_cache

from backend.auth.directory import UserDirectory
from backend.auth.security import (
    SecurityConfigurationError, create_access_token, hash_password, jwt_configuration,
    password_needs_rehash, verify_password,
)
from backend.services.errors import ServiceError


@dataclass(frozen=True)
class OpenedSession:
    access_token: str
    expires_in: int
    role: str


@lru_cache(maxsize=1)
def _dummy_password_hash() -> str:
    """Hash jetable pour égaliser le coût d'un email inconnu et éviter l'énumération."""
    return hash_password("mot-de-passe-jetable-pour-le-temps-de-reponse")


def open_session(directory: UserDirectory, *, email: str, password: str) -> OpenedSession:
    account = directory.by_email(email)
    stored_hash = account.password_hash if account is not None else _dummy_password_hash()
    password_matches = verify_password(stored_hash, password)
    if account is None or not password_matches:
        raise ServiceError("unauthenticated", "invalid_credentials", "Identifiants invalides.")

    if password_needs_rehash(account.password_hash):
        directory.update_password_hash(account.id, hash_password(password))

    try:
        return OpenedSession(
            access_token=create_access_token(account.id, account.role),
            expires_in=jwt_configuration().expire_minutes * 60, role=account.role,
        )
    except SecurityConfigurationError as exc:
        raise ServiceError(
            "unavailable", "authentication_unavailable", "Authentification indisponible.",
        ) from exc
