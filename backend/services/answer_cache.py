"""Cache en mémoire des résultats du modèle : réponses, résumés et classements (T21).

La clé est une empreinte : aucun texte de question n'est conservé. Elle contient l'état du corpus
(versions validées et taille de l'index), donc un document validé ou retiré rend les anciens
résultats inaccessibles. Le cache disparaît à l'arrêt de l'API. Les erreurs n'y entrent jamais.
"""

import hashlib
import os
import re
from collections import OrderedDict
from collections.abc import Callable
from threading import Lock
from typing import Any, TypeVar

from sqlalchemy import select
from sqlalchemy.orm import Session

from ai_service.indexing.embedder import get_embedder
from ai_service.indexing.store import PassageStore
from backend.models.tables import DocumentVersion
from business.safety import normalized

MAX_ENTRIES = 200
_WORD = re.compile(r"[^\W_]+(?:[.,/]\d+)*")
_entries: OrderedDict[str, Any] = OrderedDict()
_lock = Lock()

Result = TypeVar("Result")


def question_key(question: str) -> str:
    """Même clé malgré les majuscules, les accents, les espaces et la ponctuation."""
    return " ".join(_WORD.findall(normalized(question)))


def corpus_state(session: Session) -> str | None:
    """Versions validées et nombre de passages indexés, ou None si l'état est illisible."""
    try:
        versions = sorted(map(str, session.scalars(
            select(DocumentVersion.id).where(DocumentVersion.status == "validated")
        )))
        directory = os.getenv("CHROMA_PERSIST_DIRECTORY") or "./data/chroma"
        passages = PassageStore(directory, get_embedder().name).count()
    except Exception:
        # Sans état fiable, le calcul normal suit son cours et signale lui-même l'erreur.
        session.rollback()
        return None
    return f"{passages}:{','.join(versions)}"


def cached(session: Session, parts: tuple[object, ...], compute: Callable[[], Result]) -> Result:
    """Résultat déjà calculé pour `parts` et le corpus actuel, sinon `compute()`."""
    state = corpus_state(session)
    if state is None:
        return compute()
    models = (os.getenv("OLLAMA_MODEL") or "", os.getenv("EMBEDDING_MODEL") or "")
    key = hashlib.sha256(repr((state, models, parts)).encode()).hexdigest()
    with _lock:
        if key in _entries:
            _entries.move_to_end(key)
            return _entries[key]
    result = compute()
    # Un document validé ou retiré pendant le calcul : le résultat n'est pas gardé.
    if corpus_state(session) == state:
        with _lock:
            _entries[key] = result
            while len(_entries) > MAX_ENTRIES:
                _entries.popitem(last=False)
    return result


def clear() -> None:
    with _lock:
        _entries.clear()
