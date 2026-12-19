"""Tests de la commande de création de compte (T11, partie 6)."""

import io
from uuid import uuid4

import pytest

from backend.auth import create_user as command
from backend.auth.accounts import Account
from backend.auth.create_user import (
    AccountAlreadyExists, create_account, normalize_email, read_password,
)
from backend.auth.security import verify_password

PASSWORD = "mot-de-passe-solide"


class FakeStore:
    def __init__(self, existing=None):
        self.accounts = dict(existing or {})
        self.created: list[Account] = []

    def find_by_email(self, session, email):
        return self.accounts.get(email)

    def create_user(self, session, *, email, password_hash, role):
        account = Account(
            id=uuid4(), email=email, password_hash=password_hash, role=role,  # type: ignore[arg-type]
        )
        self.accounts[email] = account
        self.created.append(account)
        return account


class FakeSession:
    def __init__(self):
        self.closed = False

    def close(self):
        self.closed = True


def existing_account(email="deja@example.invalid"):
    return Account(
        id=uuid4(), email=email, password_hash="hash-existant", role="user",  # type: ignore[arg-type]
    )


@pytest.fixture
def store(monkeypatch):
    fake = FakeStore()
    monkeypatch.setattr(command, "_user_store", lambda: fake)
    return fake


def test_normalize_email_strips_and_lowercases():
    assert normalize_email("  Admin@Example.INVALID ") == "admin@example.invalid"


@pytest.mark.parametrize("email", [
    "", "   ", "sans-arobase", "a@b", "a@.fr", "a b@c.fr", "a@b .fr",
    "a" * 320 + "@example.invalid",
])
def test_invalid_emails_are_rejected(email):
    with pytest.raises(ValueError):
        normalize_email(email)


def test_read_password_requires_an_identical_confirmation():
    answers = iter([PASSWORD, PASSWORD])
    assert read_password(lambda prompt: next(answers)) == PASSWORD
    answers = iter([PASSWORD, "autre-mot-de-passe"])
    with pytest.raises(ValueError):
        read_password(lambda prompt: next(answers))


def test_create_account_hashes_the_password_with_argon2id(store):
    account = create_account(
        session=object(), email="  Admin@Example.INVALID ", role="admin", password=PASSWORD,
    )
    assert account.email == "admin@example.invalid"
    assert account.role == "admin"
    assert account.password_hash.startswith("$argon2id$")
    assert PASSWORD not in account.password_hash
    assert verify_password(account.password_hash, PASSWORD)
    assert store.created == [account]


def test_create_account_rejects_an_existing_email(store):
    store.accounts["deja@example.invalid"] = existing_account()
    with pytest.raises(AccountAlreadyExists):
        create_account(
            session=object(), email="deja@example.invalid", role="user", password=PASSWORD,
        )
    assert store.created == []


def test_create_account_rejects_an_unknown_role(store, monkeypatch):
    calls = []
    monkeypatch.setattr(command, "hash_password", lambda value: calls.append(value) or "h")
    with pytest.raises(ValueError):
        create_account(session=object(), email="a@example.invalid", role="root", password=PASSWORD)
    assert store.created == []
    assert calls == []


def test_create_account_rejects_a_short_password(store):
    with pytest.raises(ValueError):
        create_account(
            session=object(), email="a@example.invalid", role="user", password="court",
        )
    assert store.created == []


def test_main_creates_an_account_without_printing_the_password(store):
    out, err = io.StringIO(), io.StringIO()
    session = FakeSession()
    code = command.main(
        ["--email", " Admin@Example.INVALID ", "--role", "admin"],
        getpass_func=lambda prompt: PASSWORD,
        session_factory=lambda: session,
        stdout=out, stderr=err,
    )
    assert code == 0
    assert err.getvalue() == ""
    account, = store.created
    assert account.email == "admin@example.invalid"
    assert account.role == "admin"
    assert verify_password(account.password_hash, PASSWORD)
    assert "admin@example.invalid" in out.getvalue()
    assert PASSWORD not in out.getvalue()
    assert PASSWORD not in err.getvalue()
    assert account.password_hash not in out.getvalue()
    assert session.closed


def test_main_defaults_to_the_user_role(store):
    out = io.StringIO()
    code = command.main(
        ["--email", "lecteur@example.invalid"],
        getpass_func=lambda prompt: PASSWORD,
        session_factory=FakeSession,
        stdout=out, stderr=io.StringIO(),
    )
    assert code == 0
    account, = store.created
    assert account.role == "user"


def test_main_reports_a_password_mismatch_before_opening_the_database(store):
    out, err = io.StringIO(), io.StringIO()
    answers = iter([PASSWORD, "autre-mot-de-passe"])
    opened = []
    code = command.main(
        ["--email", "a@example.invalid"],
        getpass_func=lambda prompt: next(answers),
        session_factory=lambda: opened.append(True) or FakeSession(),
        stdout=out, stderr=err,
    )
    assert code == 1
    assert "diffèrent" in err.getvalue()
    assert store.created == []
    assert opened == []
    assert PASSWORD not in err.getvalue()


def test_main_reports_a_duplicate_account_and_closes_the_session(store):
    store.accounts["deja@example.invalid"] = existing_account()
    out, err = io.StringIO(), io.StringIO()
    session = FakeSession()
    code = command.main(
        ["--email", "deja@example.invalid"],
        getpass_func=lambda prompt: PASSWORD,
        session_factory=lambda: session,
        stdout=out, stderr=err,
    )
    assert code == 1
    assert "existe déjà" in err.getvalue()
    assert store.created == []
    assert session.closed


def test_main_reports_an_invalid_email(store):
    out, err = io.StringIO(), io.StringIO()
    opened = []
    code = command.main(
        ["--email", "pas-un-email"],
        getpass_func=lambda prompt: PASSWORD,
        session_factory=lambda: opened.append(True) or FakeSession(),
        stdout=out, stderr=err,
    )
    assert code == 1
    assert "Email invalide" in err.getvalue()
    assert opened == []


def test_main_reports_a_password_that_is_too_short(store):
    out, err = io.StringIO(), io.StringIO()
    session = FakeSession()
    code = command.main(
        ["--email", "a@example.invalid"],
        getpass_func=lambda prompt: "court",
        session_factory=lambda: session,
        stdout=out, stderr=err,
    )
    assert code == 1
    assert "au moins 8 caractères" in err.getvalue()
    assert store.created == []
    assert session.closed


def test_main_reports_an_unavailable_database(store):
    out, err = io.StringIO(), io.StringIO()

    def failing_factory():
        raise RuntimeError("DATABASE_URL absente")

    code = command.main(
        ["--email", "a@example.invalid"],
        getpass_func=lambda prompt: PASSWORD,
        session_factory=failing_factory,
        stdout=out, stderr=err,
    )
    assert code == 1
    assert "impossible d'ouvrir la base" in err.getvalue()
    assert "DATABASE_URL" not in err.getvalue()


def test_main_rejects_an_unknown_role_in_arguments(store):
    with pytest.raises(SystemExit) as raised:
        command.main(
            ["--email", "a@example.invalid", "--role", "root"],
            getpass_func=lambda prompt: PASSWORD,
            session_factory=FakeSession,
            stdout=io.StringIO(), stderr=io.StringIO(),
        )
    assert raised.value.code == 2
    assert store.created == []
