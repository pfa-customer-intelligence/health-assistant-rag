"""Tests d'isolation de l'historique (T11, partie 4)."""

import inspect
from uuid import uuid4

import pytest

from backend.services import history
from backend.auth.accounts import Account
from backend.services.history import read_citations, read_history, record_interaction

ACCOUNT = Account(
    id=uuid4(), email="lecteur@example.invalid", password_hash="hash", role="user",
)
OTHER_ID = uuid4()
OTHER_ACCOUNT = Account(
    id=OTHER_ID, email="autre@example.invalid", password_hash="hash", role="user",
)


class FakeStore:
    """Stockage en mémoire où chaque entrée appartient à un utilisateur."""

    def __init__(self) -> None:
        self.calls: list[tuple] = []
        self.entries: list[dict] = []

    def add(self, user_id, interaction_id) -> None:
        self.entries.append({"user_id": user_id, "interaction_id": interaction_id})

    def save_interaction(self, session, *, user_id, question, answer, citations=()):
        self.calls.append(("save", user_id, question, answer, citations))
        return {"user_id": user_id, "question": question, "answer": answer}

    def list_history(self, session, *, user_id):
        self.calls.append(("history", user_id))
        return [entry for entry in self.entries if entry["user_id"] == user_id]

    def list_citations(self, session, *, user_id, interaction_id):
        self.calls.append(("citations", user_id, interaction_id))
        return [
            entry for entry in self.entries
            if entry["user_id"] == user_id and entry["interaction_id"] == interaction_id
        ]


@pytest.fixture
def store(monkeypatch):
    fake = FakeStore()
    monkeypatch.setattr(history, "_history_store", lambda: fake)
    return fake


def test_record_interaction_uses_the_authenticated_account(store):
    record_interaction(object(), account=ACCOUNT, question="Question", answer="Réponse")
    assert store.calls == [("save", ACCOUNT.id, "Question", "Réponse", ())]


def test_read_history_is_scoped_to_the_authenticated_account(store):
    store.add(OTHER_ID, uuid4())
    store.add(ACCOUNT.id, uuid4())
    entries = read_history(object(), account=ACCOUNT)
    assert [entry["user_id"] for entry in entries] == [ACCOUNT.id]
    assert store.calls == [("history", ACCOUNT.id)]


def test_read_citations_cannot_reach_another_users_interaction(store):
    foreign_interaction = uuid4()
    store.add(OTHER_ID, foreign_interaction)
    assert read_citations(object(), account=ACCOUNT, interaction_id=foreign_interaction) == []
    assert store.calls == [("citations", ACCOUNT.id, foreign_interaction)]


def test_read_citations_returns_an_owned_interaction(store):
    own_interaction = uuid4()
    store.add(ACCOUNT.id, own_interaction)
    citations = read_citations(object(), account=ACCOUNT, interaction_id=own_interaction)
    assert citations == [{"user_id": ACCOUNT.id, "interaction_id": own_interaction}]


@pytest.mark.parametrize("function", [record_interaction, read_history, read_citations])
def test_no_service_accepts_a_client_supplied_user_id(function):
    assert "user_id" not in inspect.signature(function).parameters


def test_owner_cannot_be_overridden_with_a_keyword(store):
    with pytest.raises(TypeError):
        read_history(object(), account=ACCOUNT, user_id=OTHER_ID)
    with pytest.raises(TypeError):
        read_citations(object(), account=ACCOUNT, interaction_id=uuid4(), user_id=OTHER_ID)
    with pytest.raises(TypeError):
        record_interaction(
            object(), account=ACCOUNT, question="Q", answer="R", user_id=OTHER_ID,
        )
    assert store.calls == []
