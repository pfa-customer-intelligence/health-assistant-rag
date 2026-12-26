import os

from backend.models.history import purge_history
from backend.models.session import make_session_factory


def main() -> None:
    factory = make_session_factory()
    retention_days = int(os.getenv("HISTORY_RETENTION_DAYS", "30"))
    with factory.begin() as session:
        count = purge_history(session, retention_days=retention_days)
    print(f"Interactions supprimées : {count}")


if __name__ == "__main__":
    main()
