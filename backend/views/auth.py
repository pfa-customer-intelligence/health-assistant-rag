"""Vue T11 : données échangées pour la connexion."""

from typing import Annotated
from uuid import UUID

from pydantic import BaseModel, StringConstraints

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
