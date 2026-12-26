"""Dépendances FastAPI de contrôle d'accès T11.

Le rôle n'est jamais pris dans le jeton : il est rechargé depuis la base à chaque
requête protégée. Un rôle modifié en base est donc effectif immédiatement, sans
attendre l'expiration du jeton.
"""

from typing import Annotated

from fastapi import Depends, HTTPException, status
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer

from backend.auth.accounts import Account
from backend.auth.directory import UserDirectory, get_user_directory
from backend.auth.security import (
    AccessIdentity, InvalidAccessToken, SecurityConfigurationError, decode_access_token,
)

_bearer_scheme = HTTPBearer(auto_error=False, scheme_name="JWT")


def _error(
    status_code: int, code: str, message: str, *, headers: dict[str, str] | None = None,
) -> HTTPException:
    return HTTPException(
        status_code=status_code, detail={"code": code, "message": message}, headers=headers,
    )


def authentication_required() -> HTTPException:
    """Erreur générique pour un jeton absent, invalide ou expiré."""
    return _error(
        status.HTTP_401_UNAUTHORIZED,
        "not_authenticated",
        "Authentification requise.",
        headers={"WWW-Authenticate": "Bearer"},
    )


def get_access_identity(
    credentials: Annotated[HTTPAuthorizationCredentials | None, Depends(_bearer_scheme)],
) -> AccessIdentity:
    """Décode le jeton porteur et renvoie l'identité qu'il certifie."""
    if credentials is None:
        raise authentication_required()
    try:
        return decode_access_token(credentials.credentials)
    except InvalidAccessToken as exc:
        raise authentication_required() from exc
    except SecurityConfigurationError as exc:
        raise _error(
            status.HTTP_503_SERVICE_UNAVAILABLE,
            "authentication_unavailable",
            "Authentification indisponible.",
        ) from exc


def get_current_user(
    identity: Annotated[AccessIdentity, Depends(get_access_identity)],
    directory: Annotated[UserDirectory, Depends(get_user_directory)],
) -> Account:
    """Recharge le compte en base ; le rôle retenu est celui de la base."""
    account = directory.by_id(identity.user_id)
    if account is None:
        raise authentication_required()
    return account


def require_user(
    account: Annotated[Account, Depends(get_current_user)],
) -> Account:
    """Tout compte authentifié, quel que soit son rôle."""
    return account


def require_admin(
    account: Annotated[Account, Depends(get_current_user)],
) -> Account:
    """Compte authentifié disposant du rôle administrateur."""
    if account.role != "admin":
        raise _error(
            status.HTTP_403_FORBIDDEN,
            "forbidden",
            "Rôle administrateur requis.",
        )
    return account
