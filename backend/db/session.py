import os
from pathlib import Path

from dotenv import load_dotenv
from sqlalchemy import create_engine
from sqlalchemy.engine import URL, make_url
from sqlalchemy.orm import sessionmaker


def database_url(variable: str = "DATABASE_URL") -> URL:
    load_dotenv()
    value = os.getenv(variable)
    if not value:
        raise ValueError(f"{variable} doit être renseignée")
    url = make_url(value)
    if url.drivername != "postgresql+psycopg":
        raise ValueError(f"{variable} doit utiliser postgresql+psycopg")
    return url


def make_session_factory():
    engine = create_engine(database_url(), hide_parameters=True)
    return sessionmaker(engine, expire_on_commit=False)


def storage_root() -> Path:
    load_dotenv()
    return Path(os.environ.get("DOCUMENT_STORAGE_DIR", "./data/storage"))
