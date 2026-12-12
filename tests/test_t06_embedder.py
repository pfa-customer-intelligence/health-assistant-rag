"""T06 : erreurs de OllamaEmbedder, sans Ollama (httpx.MockTransport)."""

import json

import httpx
import pytest

from ai_service.indexing.embedder import BATCH_SIZE, EmbeddingError, OllamaEmbedder


def embedder(handler) -> OllamaEmbedder:
    return OllamaEmbedder("http://ollama.test", transport=httpx.MockTransport(handler))


def vectors_for(request: httpx.Request) -> httpx.Response:
    texts = json.loads(request.content)["input"]
    return httpx.Response(200, json={"embeddings": [[float(i), 1.0] for i in range(len(texts))]})


def test_returns_one_vector_per_text():
    assert embedder(vectors_for).embed(["a", "b"]) == [[0.0, 1.0], [1.0, 1.0]]


def test_texts_are_sent_in_batches():
    calls = []

    def handler(request):
        calls.append(request)
        return vectors_for(request)

    assert len(embedder(handler).embed([f"t{i}" for i in range(20)])) == 20
    assert len(calls) == 2
    assert [len(json.loads(c.content)["input"]) for c in calls] == [BATCH_SIZE, 20 - BATCH_SIZE]


def raise_(exc):
    def handler(request):
        raise exc(f"essai {exc.__name__}", request=request)
    return handler


@pytest.mark.parametrize("handler, code", [
    (lambda r: httpx.Response(404, json={"error": "model not found"}), "embedding_model_missing"),
    (lambda r: httpx.Response(500, json={"error": "panne"}), "embedding_invalid_response"),
    (raise_(httpx.ConnectError), "embedding_unavailable"),
    (raise_(httpx.ReadTimeout), "embedding_timeout"),
    (lambda r: httpx.Response(200, json={"model": "bge-m3"}), "embedding_invalid_response"),
    (lambda r: httpx.Response(200, json={"embeddings": [[0.1, 0.2]]}), "embedding_invalid_response"),
], ids=["404", "500", "connexion", "delai", "sans-embeddings", "un-vecteur-pour-deux"])
def test_errors_have_stable_codes(handler, code):
    with pytest.raises(EmbeddingError) as error:
        embedder(handler).embed(["a", "b"])
    assert error.value.code == code
