"""Modèles d'embeddings : Ollama en local, et un embedder déterministe pour les essais."""

import hashlib
import math
import os
import re
from typing import Protocol

import httpx

DEFAULT_MODEL = "bge-m3"  # multilingue (français, anglais, arabe), servi par Ollama
BATCH_SIZE = 16


class EmbeddingError(Exception):
    def __init__(self, code: str):
        super().__init__(code)
        self.code = code


class Embedder(Protocol):
    name: str

    def embed(self, texts: list[str]) -> list[list[float]]: ...


class OllamaEmbedder:
    """Appelle ``POST /api/embed`` d'Ollama, en local uniquement."""

    def __init__(
        self, base_url: str, model: str = DEFAULT_MODEL, timeout: float = 300.0,
        transport: httpx.BaseTransport | None = None,
    ):
        self.name = model
        self._base_url, self._timeout, self._transport = base_url, timeout, transport

    def embed(self, texts: list[str]) -> list[list[float]]:
        vectors: list[list[float]] = []
        try:
            with httpx.Client(
                base_url=self._base_url, timeout=self._timeout, trust_env=False, transport=self._transport,
            ) as client:
                for i in range(0, len(texts), BATCH_SIZE):
                    batch = texts[i:i + BATCH_SIZE]
                    response = client.post("/api/embed", json={"model": self.name, "input": batch})
                    response.raise_for_status()
                    embeddings = response.json().get("embeddings")
                    if (not isinstance(embeddings, list) or len(embeddings) != len(batch)
                            or not all(isinstance(v, list) and v for v in embeddings)):
                        raise EmbeddingError("embedding_invalid_response")
                    vectors.extend(embeddings)
        except httpx.TimeoutException as exc:
            raise EmbeddingError("embedding_timeout") from exc
        except httpx.HTTPStatusError as exc:
            code = "embedding_model_missing" if exc.response.status_code == 404 else "embedding_invalid_response"
            raise EmbeddingError(code) from exc
        except httpx.RequestError as exc:
            raise EmbeddingError("embedding_unavailable") from exc
        except ValueError as exc:
            raise EmbeddingError("embedding_invalid_response") from exc
        return vectors


class HashEmbedder:
    """Embedder déterministe par sac de mots hachés. Pour les tests et le développement
    hors ligne seulement : il ne capte aucun sens et ne doit pas servir en production."""

    def __init__(self, dimensions: int = 256):
        self.name = f"hash-{dimensions}"
        self._dimensions = dimensions

    def embed(self, texts: list[str]) -> list[list[float]]:
        vectors = []
        for text in texts:
            vector = [0.0] * self._dimensions
            for word in re.findall(r"\w+", text.lower()):
                slot = int.from_bytes(hashlib.sha256(word.encode()).digest()[:4], "big")
                vector[slot % self._dimensions] += 1.0
            norm = math.sqrt(sum(v * v for v in vector)) or 1.0
            vectors.append([v / norm for v in vector])
        return vectors


def get_embedder() -> Embedder:
    """Choisit l'embedder d'après EMBEDDING_MODEL (``hash`` = embedder d'essai)."""
    model = os.environ.get("EMBEDDING_MODEL") or DEFAULT_MODEL
    if model == "hash":
        return HashEmbedder()
    return OllamaEmbedder(os.environ.get("OLLAMA_BASE_URL") or "http://localhost:11434", model)
