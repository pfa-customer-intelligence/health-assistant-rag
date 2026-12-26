"""Crée les comptes de démonstration, lecteur et administrateur (T21).

    DEMO_LECTEUR_EMAIL, DEMO_ADMIN_EMAIL et DEMO_MOT_DE_PASSE dans .env ou l'environnement
    python scripts/comptes_demo.py

Pour une base locale seulement. Un compte déjà présent n'est pas modifié. Aucun mot de passe
n'est écrit dans le code ni affiché.
"""

import os
import sys
from pathlib import Path

from dotenv import load_dotenv

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from backend.auth.create_user import AccountAlreadyExists, create_account  # noqa: E402
from backend.models.session import database_url, make_session_factory  # noqa: E402


def main() -> int:
    load_dotenv(ROOT / ".env")
    password = os.getenv("DEMO_MOT_DE_PASSE") or ""
    accounts = [(os.getenv(name) or "", role) for name, role in
                (("DEMO_LECTEUR_EMAIL", "user"), ("DEMO_ADMIN_EMAIL", "admin"))]
    if not password or not all(email for email, _ in accounts):
        print("Aucun compte de démonstration demandé.")
        return 0
    if database_url().host not in ("localhost", "127.0.0.1", "::1"):
        print("Refusé : les comptes de démonstration sont réservés à une base locale.", file=sys.stderr)
        return 1
    with make_session_factory()() as session:
        for email, role in accounts:
            try:
                account = create_account(session=session, email=email, role=role, password=password)
            except AccountAlreadyExists:
                print(f"{email} : déjà présent.")
            except ValueError as exc:
                print(f"Erreur pour {email} : {exc}", file=sys.stderr)
                return 1
            else:
                print(f"{account.email} : créé ({account.role}).")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
