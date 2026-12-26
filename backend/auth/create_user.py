"""Commande de création d'un compte utilisateur T11.

Usage :
    python -m backend.auth.create_user --email admin@example.invalid --role admin

Le mot de passe est saisi masqué deux fois via `getpass` et n'est jamais accepté en
argument de ligne de commande. Seul son hash Argon2id est écrit dans PostgreSQL.
"""

from __future__ import annotations

import argparse
import getpass
import re
import sys
from collections.abc import Callable, Sequence
from typing import Any, TextIO

from backend.auth.accounts import Account
from backend.auth.security import ROLES, hash_password

_EMAIL_PATTERN = re.compile(r"[^@\s]+@[^@\s]+\.[^@\s]+")
_EMAIL_MAX_LENGTH = 320


class AccountAlreadyExists(ValueError):
    """Un compte existe déjà pour cet email."""


def normalize_email(value: str) -> str:
    """Nettoie, met en minuscules et valide une adresse email."""
    email = value.strip().lower()
    if not email or len(email) > _EMAIL_MAX_LENGTH or _EMAIL_PATTERN.fullmatch(email) is None:
        raise ValueError("Email invalide.")
    return email


def read_password(getpass_func: Callable[[str], str] = getpass.getpass) -> str:
    """Lit un mot de passe masqué et exige une confirmation identique."""
    password = getpass_func("Mot de passe : ")
    confirmation = getpass_func("Confirmer le mot de passe : ")
    if password != confirmation:
        raise ValueError("Les deux saisies du mot de passe diffèrent.")
    return password


def _user_store() -> Any:
    """Importe la couche PostgreSQL seulement au moment de l'écriture."""
    from backend.models import users

    return users


def create_account(*, session: Any, email: str, role: str, password: str) -> Account:
    """Crée un compte avec un hash Argon2id, sans jamais stocker le mot de passe."""
    normalized = normalize_email(email)
    if role not in ROLES:
        raise ValueError("Le rôle doit être « user » ou « admin ».")
    store = _user_store()
    if store.find_by_email(session, normalized) is not None:
        raise AccountAlreadyExists(f"Un compte existe déjà pour {normalized}.")
    password_hash = hash_password(password)
    return store.create_user(
        session, email=normalized, password_hash=password_hash, role=role,
    )


def _default_session_factory() -> Any:
    from backend.models.session import make_session_factory

    return make_session_factory()()


def _parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="python -m backend.auth.create_user",
        description="Crée un compte utilisateur pour l'application (T11).",
    )
    parser.add_argument("--email", required=True, help="Email du compte (normalisé en minuscules).")
    parser.add_argument(
        "--role", choices=ROLES, default="user",
        help="Rôle du compte : user (défaut) ou admin.",
    )
    return parser


def main(
    argv: Sequence[str] | None = None,
    *,
    getpass_func: Callable[[str], str] = getpass.getpass,
    session_factory: Callable[[], Any] | None = None,
    stdout: TextIO | None = None,
    stderr: TextIO | None = None,
) -> int:
    """Point d'entrée testable ; renvoie 0 en cas de succès, 1 sinon."""
    args = _parser().parse_args(argv)
    out = stdout if stdout is not None else sys.stdout
    err = stderr if stderr is not None else sys.stderr

    try:
        email = normalize_email(args.email)
        password = read_password(getpass_func)
    except ValueError as exc:
        print(f"Erreur : {exc}", file=err)
        return 1

    try:
        session = (session_factory or _default_session_factory)()
    except Exception:
        print("Erreur : impossible d'ouvrir la base de données.", file=err)
        return 1

    try:
        account = create_account(
            session=session, email=email, role=args.role, password=password,
        )
    except AccountAlreadyExists as exc:
        print(f"Erreur : {exc}", file=err)
        return 1
    except ValueError as exc:
        print(f"Erreur : {exc}", file=err)
        return 1
    except Exception:
        print("Erreur : la création du compte a échoué.", file=err)
        return 1
    finally:
        close = getattr(session, "close", None)
        if callable(close):
            close()

    print(f"Compte créé : {account.email} ({account.role}).", file=out)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
