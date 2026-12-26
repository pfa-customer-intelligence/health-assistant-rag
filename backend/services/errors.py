"""Erreurs des services, sans dépendance au web : les contrôleurs les traduisent en HTTP."""

from typing import Literal

ErrorKind = Literal[
    "invalid", "unauthenticated", "not_found", "conflict", "unavailable", "bad_response", "timeout",
]


class ServiceError(Exception):
    """Échec prévu : une nature, un code stable et un message affichable."""

    def __init__(self, kind: ErrorKind, code: str, message: str) -> None:
        super().__init__(code)
        self.kind = kind
        self.code = code
        self.message = message
