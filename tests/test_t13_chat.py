"""Tests T13 : orchestration, citations avec extraits, abstention et erreurs."""

from uuid import uuid4

import pytest
from fastapi import HTTPException

from ai_service.ollama import OllamaDiagnosticError
from ai_service.search import Reference, SearchHit, SearchResult
from backend.auth.accounts import Account
from backend.chat import ChatAnswer, ask
from backend.search import retrieve_eligible


class FakeSession:
    def scalars(self, statement):
        return []


def account(role="user"):
    return Account(uuid4(), "lecteur@example.invalid", "hash", role)


def search_result():
    version_id = uuid4()
    return SearchResult("ok", [
        SearchHit(
            passage_id=f"{version_id}:0", text="Le sel est un facteur de risque.",
            distance=0.1,
            reference=Reference(
                document_id=uuid4(), version_id=version_id, reference="DOC_TEST",
                title="Hypertension fictive", source="Organisme fictif",
                source_url="https://example.invalid/doc", page_start=3, page_end=4,
            ),
        )
    ])


def test_answered_question_carries_excerpt_by_passage_id(monkeypatch):
    result = search_result()
    monkeypatch.setattr("backend.chat.retrieve_eligible", lambda *a, **k: result)
    monkeypatch.setattr(
        "backend.chat.answer_question",
        lambda question, passages: __import__("ai_service.rag", fromlist=["AnswerResult"]).AnswerResult(
            "answered", "Réponse [1]", None,
            [__import__("ai_service.rag", fromlist=["Citation"]).Citation(
                1, passages.passages[0].passage_id, passages.passages[0].reference,
            )],
        ),
    )
    answer = ask("Question", account=account(), search_session=FakeSession())
    assert answer.status == "answered"
    citation = answer.citations[0]
    assert citation.passage_id == result.passages[0].passage_id
    assert citation.reference.page_start == 3
    assert answer.disclaimer


def test_abstention_and_clarification_are_explicit(monkeypatch):
    for status in ("clarification_required", "insufficient_evidence"):
        monkeypatch.setattr(
            "backend.chat.retrieve_eligible", lambda *a, **k: search_result(),
        )
        monkeypatch.setattr(
            "backend.chat.answer_question",
            lambda question, passages, status=status: __import__(
                "ai_service.rag", fromlist=["AnswerResult"]
            ).AnswerResult(status, None, "Message", []),
        )
        answer = ask("Question", account=account(), search_session=FakeSession())
        assert answer.status == status
        assert answer.answer is None
        assert answer.citations == []


def test_upstream_failure_is_not_masked(monkeypatch):
    monkeypatch.setattr(
        "backend.chat.retrieve_eligible",
        lambda *a, **k: (_ for _ in ()).throw(
            HTTPException(503, detail={"code": "search_index_unavailable"})
        ),
    )
    with pytest.raises(HTTPException) as raised:
        ask("Question", account=account(), search_session=FakeSession())
    assert raised.value.status_code == 503


def test_empty_search_produces_insufficient_evidence(monkeypatch):
    monkeypatch.setattr(
        "backend.chat.retrieve_eligible",
        lambda *a, **k: SearchResult("no_results", []),
    )
    answer = ask("Question", account=account(), search_session=FakeSession())
    assert answer.status == "insufficient_evidence"
