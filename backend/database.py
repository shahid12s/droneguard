"""SQLite + SQLAlchemy database configuration for DroneGuard AI (Phase 4)."""

import os
from pathlib import Path
from typing import Generator

from sqlalchemy import create_engine, event
from sqlalchemy.engine import Engine
from sqlalchemy.orm import DeclarativeBase, Session, sessionmaker

DEFAULT_DB_PATH = Path(__file__).resolve().parent / "data" / "droneguard.db"


def _ensure_sqlite_parent_dir(database_url: str) -> None:
    """Ensure the parent directory for a file-based SQLite URL exists."""
    if not database_url.startswith("sqlite:///"):
        return
    raw_path = database_url[len("sqlite:///"):]
    if not raw_path or raw_path == ":memory:":
        return
    # Strip query string if present (e.g. sqlite:///path.db?mode=rwc)
    db_path_str = raw_path.split("?", 1)[0]
    Path(db_path_str).expanduser().resolve().parent.mkdir(parents=True, exist_ok=True)


def get_database_url() -> str:
    """Resolve DATABASE_URL from the environment or default to local SQLite."""
    env_url = os.getenv("DATABASE_URL", "").strip()
    if env_url:
        _ensure_sqlite_parent_dir(env_url)
        return env_url
    DEFAULT_DB_PATH.parent.mkdir(parents=True, exist_ok=True)
    return f"sqlite:///{DEFAULT_DB_PATH.as_posix()}"


DATABASE_URL = get_database_url()
_connect_args = {"check_same_thread": False} if DATABASE_URL.startswith("sqlite") else {}

engine = create_engine(
    DATABASE_URL,
    connect_args=_connect_args,
    future=True,
)


@event.listens_for(Engine, "connect")
def _enable_sqlite_foreign_keys(dbapi_connection, _connection_record) -> None:
    """Enforce foreign-key constraints on SQLite connections."""
    if DATABASE_URL.startswith("sqlite"):
        cursor = dbapi_connection.cursor()
        cursor.execute("PRAGMA foreign_keys=ON")
        cursor.close()


SessionLocal = sessionmaker(
    autocommit=False,
    autoflush=False,
    bind=engine,
    future=True,
)


class Base(DeclarativeBase):
    """Base class for all SQLAlchemy ORM models."""


def init_db() -> None:
    """Create database tables if they do not already exist."""
    # Import models so SQLAlchemy registers them on Base.metadata before create_all.
    import models  # noqa: F401

    Base.metadata.create_all(bind=engine)


def get_db() -> Generator[Session, None, None]:
    """FastAPI dependency yielding a managed database session per request."""
    db = SessionLocal()
    try:
        yield db
    finally:
        db.close()
