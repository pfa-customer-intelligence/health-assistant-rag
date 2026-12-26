"""Contrôleur T11 : connexion et identité courante."""

from typing import Annotated

from fastapi import APIRouter, Depends

from backend.auth.accounts import Account
from backend.auth.directory import UserDirectory, get_user_directory
from backend.controllers.access import require_user
from backend.services.authentication import open_session
from backend.views.auth import IdentityResponse, LoginRequest, TokenResponse

router = APIRouter(prefix="/api/v1/auth", tags=["authentification"])


@router.post("/login", response_model=TokenResponse)
def login(
    request: LoginRequest,
    directory: Annotated[UserDirectory, Depends(get_user_directory)],
) -> TokenResponse:
    """Vérifie les identifiants puis émet un jeton d'accès signé."""
    opened = open_session(directory, email=request.email, password=request.password)
    return TokenResponse(
        access_token=opened.access_token, expires_in=opened.expires_in, role=opened.role,
    )


@router.get("/me", response_model=IdentityResponse)
def me(account: Annotated[Account, Depends(require_user)]) -> IdentityResponse:
    """Renvoie l'identité issue du jeton, vérifiée en base."""
    return IdentityResponse(id=account.id, email=account.email, role=account.role)
