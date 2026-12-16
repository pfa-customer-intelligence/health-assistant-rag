"""Tests de la sécurité de base T11 : Argon2id et JWT d'accès."""

from datetime import UTC, datetime, timedelta
from uuid import UUID, uuid4

import jwt
import pytest

from backend.auth.security import (
    JWT_ALGORITHM, JWT_AUDIENCE, JWT_ISSUER, AccessIdentity, InvalidAccessToken,
    SecurityConfigurationError, create_access_token, decode_access_token, hash_password,
    jwt_configuration, password_needs_rehash, verify_password,
)

SECRET = "s" * 32
PASSWORD = "mot-de-passe-solide"


@pytest.fixture(autouse=True)
def jwt_environment(monkeypatch):
    monkeypatch.setenv("JWT_SECRET", SECRET)
    monkeypatch.setenv("JWT_EXPIRE_MINUTES", "60")


def handcrafted_token(**overrides) -> str:
    now = datetime.now(UTC).replace(microsecond=0) - timedelta(minutes=1)
    payload = {
        "sub": str(uuid4()),
        "role": "user",
        "type": "access",
        "iss": JWT_ISSUER,
        "aud": JWT_AUDIENCE,
        "iat": now,
        "exp": now + timedelta(minutes=60),
    }
    payload.update(overrides)
    return jwt.encode(payload, SECRET, algorithm=JWT_ALGORITHM)


def test_password_is_hashed_with_argon2id_and_a_random_salt():
    first = hash_password(PASSWORD)
    second = hash_password(PASSWORD)
    assert first.startswith("$argon2id$")
    assert first != second
    assert verify_password(first, PASSWORD)
    assert verify_password(second, PASSWORD)


@pytest.mark.parametrize("candidate", ["", "mauvais-mot-de-passe", "x" * 129])
def test_wrong_or_oversized_password_is_rejected(candidate):
    assert not verify_password(hash_password(PASSWORD), candidate)


def test_malformed_hash_is_rejected_without_exception():
    assert not verify_password("pas-un-hash-argon2", PASSWORD)
    assert not verify_password("", PASSWORD)


@pytest.mark.parametrize("password", ["court", "x" * 129])
def test_password_hashing_rejects_invalid_lengths(password):
    with pytest.raises(ValueError):
        hash_password(password)


def test_hash_never_contains_the_clear_password():
    assert PASSWORD not in hash_password(PASSWORD)


def test_password_needs_rehash_detects_invalid_and_current_hashes():
    assert not password_needs_rehash(hash_password(PASSWORD))
    assert password_needs_rehash("pas-un-hash-argon2")


def test_jwt_round_trip_returns_the_authenticated_identity():
    user_id = uuid4()
    now = datetime.now(UTC).replace(microsecond=0)
    token = create_access_token(user_id, "user", now=now)
    identity = decode_access_token(token)
    assert identity == AccessIdentity(
        user_id=user_id, role="user", expires_at=now + timedelta(minutes=60),
    )
    assert len(token.split(".")) == 3


def test_token_expiry_follows_the_configuration(monkeypatch):
    monkeypatch.setenv("JWT_EXPIRE_MINUTES", "5")
    now = datetime.now(UTC).replace(microsecond=0)
    identity = decode_access_token(create_access_token(uuid4(), "admin", now=now))
    assert identity.expires_at == now + timedelta(minutes=5)
    assert identity.role == "admin"


def test_expired_token_is_rejected():
    token = create_access_token(
        uuid4(), "user", now=datetime.now(UTC) - timedelta(minutes=61),
    )
    with pytest.raises(InvalidAccessToken):
        decode_access_token(token)


def test_token_signed_with_another_secret_is_rejected(monkeypatch):
    token = create_access_token(uuid4(), "user")
    monkeypatch.setenv("JWT_SECRET", "t" * 32)
    with pytest.raises(InvalidAccessToken):
        decode_access_token(token)


@pytest.mark.parametrize("token", ["", "   ", "abc", "a.b.c"])
def test_malformed_token_is_rejected(token):
    with pytest.raises(InvalidAccessToken):
        decode_access_token(token)


def test_tampered_signature_is_rejected():
    token = create_access_token(uuid4(), "user")
    replacement = "A" if token[-1] != "A" else "B"
    with pytest.raises(InvalidAccessToken):
        decode_access_token(token[:-1] + replacement)


@pytest.mark.parametrize("claim,value", [
    ("iss", "autre-emetteur"),
    ("aud", "autre-api"),
    ("role", "root"),
    ("type", "refresh"),
    ("sub", "pas-un-uuid"),
])
def test_invalid_claim_values_are_rejected(claim, value):
    with pytest.raises(InvalidAccessToken):
        decode_access_token(handcrafted_token(**{claim: value}))


@pytest.mark.parametrize("claim", ["sub", "role", "type", "iss", "aud", "iat", "exp"])
def test_missing_required_claim_is_rejected(claim):
    payload = {
        "sub": str(uuid4()),
        "role": "user",
        "type": "access",
        "iss": JWT_ISSUER,
        "aud": JWT_AUDIENCE,
        "iat": datetime.now(UTC).replace(microsecond=0),
        "exp": datetime.now(UTC).replace(microsecond=0) + timedelta(minutes=60),
    }
    del payload[claim]
    token = jwt.encode(payload, SECRET, algorithm=JWT_ALGORITHM)
    with pytest.raises(InvalidAccessToken):
        decode_access_token(token)


def test_create_access_token_rejects_invalid_inputs():
    user_id = uuid4()
    with pytest.raises(ValueError):
        create_access_token(user_id, "root")  # type: ignore[arg-type]
    with pytest.raises(ValueError):
        create_access_token(str(user_id), "user")  # type: ignore[arg-type]
    with pytest.raises(ValueError):
        create_access_token(user_id, "user", now=datetime(2030, 1, 1, 12, 0))


def test_jwt_configuration_requires_a_long_secret(monkeypatch):
    monkeypatch.delenv("JWT_SECRET")
    with pytest.raises(SecurityConfigurationError):
        jwt_configuration()
    monkeypatch.setenv("JWT_SECRET", "s" * 31)
    with pytest.raises(SecurityConfigurationError):
        jwt_configuration()


@pytest.mark.parametrize("value", ["abc", "0", "1441"])
def test_jwt_configuration_rejects_invalid_duration(monkeypatch, value):
    monkeypatch.setenv("JWT_EXPIRE_MINUTES", value)
    with pytest.raises(SecurityConfigurationError):
        jwt_configuration()


def test_jwt_configuration_uses_sixty_minutes_by_default(monkeypatch):
    monkeypatch.delenv("JWT_EXPIRE_MINUTES")
    assert jwt_configuration().expire_minutes == 60
    monkeypatch.setenv("JWT_EXPIRE_MINUTES", "  ")
    assert jwt_configuration().expire_minutes == 60


def test_missing_configuration_prevents_token_creation_and_decoding(monkeypatch):
    monkeypatch.delenv("JWT_SECRET")
    with pytest.raises(SecurityConfigurationError):
        create_access_token(UUID(int=1), "user")
    with pytest.raises(SecurityConfigurationError):
        decode_access_token("a.b.c")
