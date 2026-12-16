"""Routes d'authentification T11 : connexion et identité courante."""

from functools import lru_cache
from typing import Annotated
from uuid import UUID

from fastapi import APIRouter, Depends, HTTPException, status
from pydantic import BaseModel, StringConstraints

from backend.auth.accounts import Account
from backend.auth.dependencies import require_user
from backend.auth.directory import UserDirectory, get_user_directory
from backend.auth.security import (
    SecurityConfigurationError, create_access_token, hash_password, jwt_configuration,
    password_needs_rehash, verify_password,
)

router = APIRouter(prefix="/api/v1/auth", tags=["authentification"])

Email = Annotated[
    str, StringConstraints(strip_whitespace=True, to_lower=True, min_length=3, max_length=320)
]
Password = Annotated[str, StringConstraints(min_length=1, max_length=128)]


class LoginRequest(BaseModel):
    email: Email
    password: Password


class TokenResponse(BaseModel):
    access_token: str
    token_type: str = "bearer"
    expires_in: int
    role: str


class IdentityResponse(BaseModel):
    id: UUID
    email: str
    role: str


@lru_cache(maxsize=1)
def _dummy_password_hash() -> str:
    """Hash jetable pour égaliser le coût d'un email inconnu et éviter l'énumération."""
    return hash_password("mot-de-passe-jetable-pour-le-temps-de-reponse")


def _invalid_credentials() -> HTTPException:
    return HTTPException(
        status_code=status.HTTP_401_UNAUTHORIZED,
        detail={"code": "invalid_credentials", "message": "Identifiants invalides."},
        headers={"WWW-Authenticate": "Bearer"},
    )


@router.post("/login", response_model=TokenResponse)
def login(
    request: LoginRequest,
    directory: Annotated[UserDirectory, Depends(get_user_directory)],
) -> TokenResponse:
    """Vérifie les identifiants puis émet un jeton d'accès signé."""
    account = directory.by_email(request.email)
    stored_hash = account.password_hash if account is not None else _dummy_password_hash()
    password_matches = verify_password(stored_hash, request.password)
    if account is None or not password_matches:
        raise _invalid_credentials()

    if password_needs_rehash(account.password_hash):
        directory.update_password_hash(account.id, hash_password(request.password))

    try:
        token = create_access_token(account.id, account.role)
        expires_in = jwt_configuration().expire_minutes * 60
    except SecurityConfigurationError as exc:
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail={
                "code": "authentication_unavailable",
                "message": "Authentification indisponible.",
            },
        ) from exc

    return TokenResponse(access_token=token, expires_in=expires_in, role=account.role)


@router.get("/me", response_model=IdentityResponse)
def me(account: Annotated[Account, Depends(require_user)]) -> IdentityResponse:
    """Renvoie l'identité issue du jeton, vérifiée en base."""
    return IdentityResponse(id=account.id, email=account.email, role=account.role)
