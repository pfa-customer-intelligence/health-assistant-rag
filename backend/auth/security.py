"""Sécurité de base de T11 : mots de passe Argon2id et jetons JWT d'accès.

Ce module ne dépend ni de FastAPI ni de PostgreSQL. Il fournit les primitives vérifiables
séparément, puis les dépendances d'authentification et les routes les utiliseront.
"""

import os
from dataclasses import dataclass
from datetime import UTC, datetime, timedelta
from typing import Literal
from uuid import UUID

import jwt
from argon2 import PasswordHasher
from argon2.exceptions import InvalidHashError, VerificationError, VerifyMismatchError

Role = Literal["user", "admin"]
ROLES: tuple[Role, ...] = ("user", "admin")

JWT_ALGORITHM = "HS256"
JWT_ISSUER = "health-assistant-rag"
JWT_AUDIENCE = "health-assistant-api"
DEFAULT_TOKEN_MINUTES = 60
MAX_TOKEN_MINUTES = 24 * 60
MIN_SECRET_LENGTH = 32

MIN_PASSWORD_LENGTH = 8
MAX_PASSWORD_LENGTH = 128

_PASSWORD_HASHER = PasswordHasher(
    time_cost=2,
    memory_cost=19 * 1024,
    parallelism=1,
    hash_len=32,
    salt_len=16,
)


class SecurityConfigurationError(ValueError):
    """Configuration absente ou invalide pour les mots de passe ou les jetons."""


class InvalidAccessToken(ValueError):
    """Jeton absent, mal formé, expiré ou non conforme au contrat."""


@dataclass(frozen=True)
class JwtConfiguration:
    secret: str
    expire_minutes: int


@dataclass(frozen=True)
class AccessIdentity:
    user_id: UUID
    role: Role
    expires_at: datetime


def jwt_configuration() -> JwtConfiguration:
    """Lit JWT_SECRET et JWT_EXPIRE_MINUTES, avec des bornes explicites."""
    secret = (os.getenv("JWT_SECRET") or "").strip()
    if len(secret) < MIN_SECRET_LENGTH:
        raise SecurityConfigurationError(
            f"JWT_SECRET doit contenir au moins {MIN_SECRET_LENGTH} caractères."
        )

    raw_minutes = (os.getenv("JWT_EXPIRE_MINUTES") or "").strip() or str(DEFAULT_TOKEN_MINUTES)
    try:
        expire_minutes = int(raw_minutes)
    except ValueError as exc:
        raise SecurityConfigurationError("JWT_EXPIRE_MINUTES doit être un entier.") from exc
    if not 1 <= expire_minutes <= MAX_TOKEN_MINUTES:
        raise SecurityConfigurationError(
            f"JWT_EXPIRE_MINUTES doit être compris entre 1 et {MAX_TOKEN_MINUTES}."
        )
    return JwtConfiguration(secret=secret, expire_minutes=expire_minutes)


def _validate_password(password: str, *, for_hashing: bool) -> None:
    if not isinstance(password, str):
        raise ValueError("Le mot de passe doit être une chaîne de caractères.")
    if len(password) < MIN_PASSWORD_LENGTH:
        raise ValueError(
            f"Le mot de passe doit contenir au moins {MIN_PASSWORD_LENGTH} caractères."
        )
    if len(password) > MAX_PASSWORD_LENGTH:
        raise ValueError(
            f"Le mot de passe ne peut pas dépasser {MAX_PASSWORD_LENGTH} caractères."
        )
    if for_hashing and not password.strip():
        raise ValueError("Le mot de passe ne peut pas être vide.")


def hash_password(password: str) -> str:
    """Produit un hash Argon2id salé, à stocker dans users.password_hash."""
    _validate_password(password, for_hashing=True)
    return _PASSWORD_HASHER.hash(password)


def verify_password(password_hash: str, password: str) -> bool:
    """Vérifie un mot de passe sans laisser fuiter la cause exacte d'un échec."""
    if not isinstance(password_hash, str) or not password_hash:
        return False
    if not isinstance(password, str) or not password or len(password) > MAX_PASSWORD_LENGTH:
        return False
    try:
        return _PASSWORD_HASHER.verify(password_hash, password)
    except (InvalidHashError, VerificationError, VerifyMismatchError):
        return False


def password_needs_rehash(password_hash: str) -> bool:
    """Indique si un hash valide a été produit avec des paramètres plus faibles."""
    try:
        return _PASSWORD_HASHER.check_needs_rehash(password_hash)
    except (InvalidHashError, ValueError):
        return True


def create_access_token(
    user_id: UUID, role: Role, *, now: datetime | None = None,
) -> str:
    """Émet un JWT d'accès signé, avec une durée de vie bornée."""
    config = jwt_configuration()
    if not isinstance(user_id, UUID):
        raise ValueError("L'identifiant utilisateur doit être un UUID.")
    if role not in ROLES:
        raise ValueError("Le rôle doit être « user » ou « admin ».")
    issued_at = now if now is not None else datetime.now(UTC)
    if not isinstance(issued_at, datetime) or issued_at.tzinfo is None:
        raise ValueError("La date d'émission doit être consciente du fuseau horaire.")

    payload = {
        "sub": str(user_id),
        "role": role,
        "type": "access",
        "iss": JWT_ISSUER,
        "aud": JWT_AUDIENCE,
        "iat": issued_at,
        "exp": issued_at + timedelta(minutes=config.expire_minutes),
    }
    return jwt.encode(payload, config.secret, algorithm=JWT_ALGORITHM)


def decode_access_token(token: str) -> AccessIdentity:
    """Valide signature, expiration, émetteur, audience et claims d'un JWT d'accès."""
    if not isinstance(token, str) or not token.strip():
        raise InvalidAccessToken("Jeton d'accès absent.")

    config = jwt_configuration()
    try:
        payload = jwt.decode(
            token,
            config.secret,
            algorithms=[JWT_ALGORITHM],
            audience=JWT_AUDIENCE,
            issuer=JWT_ISSUER,
            options={"require": ["sub", "role", "type", "iss", "aud", "iat", "exp"]},
        )
    except jwt.InvalidTokenError as exc:
        raise InvalidAccessToken("Jeton d'accès invalide ou expiré.") from exc

    if payload.get("type") != "access":
        raise InvalidAccessToken("Jeton d'accès invalide ou expiré.")
    role = payload.get("role")
    if role not in ROLES:
        raise InvalidAccessToken("Jeton d'accès invalide ou expiré.")
    try:
        user_id = UUID(str(payload["sub"]))
    except (KeyError, TypeError, ValueError) as exc:
        raise InvalidAccessToken("Jeton d'accès invalide ou expiré.") from exc
    expires_at = payload.get("exp")
    if not isinstance(expires_at, (int, float)) or isinstance(expires_at, bool):
        raise InvalidAccessToken("Jeton d'accès invalide ou expiré.")
    return AccessIdentity(
        user_id=user_id,
        role=role,
        expires_at=datetime.fromtimestamp(expires_at, UTC),
    )
