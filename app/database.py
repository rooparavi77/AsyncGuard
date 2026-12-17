"""SQLAlchemy database configuration and initialization for TempAuth."""

from collections.abc import Generator

from sqlalchemy import create_engine, event
from sqlalchemy.engine import Engine
from sqlalchemy.orm import DeclarativeBase, Session, sessionmaker
from sqlalchemy.pool import NullPool

from app.config import settings


def _is_sqlite(database_url: str) -> bool:
    """Return True when the configured database URL targets SQLite."""
    return database_url.startswith("sqlite")


def _build_connect_args(database_url: str) -> dict[str, object]:
    """Return SQLAlchemy connection arguments appropriate for the database URL."""
    if _is_sqlite(database_url):
        return {"check_same_thread": False, "timeout": 30}
    return {}


def create_db_engine(database_url: str) -> Engine:
    """Create a SQLAlchemy engine safe for multi-process FastAPI + Celery usage."""
    kwargs: dict[str, object] = {
        "connect_args": _build_connect_args(database_url),
    }
    if _is_sqlite(database_url):
        # NullPool avoids holding/sharing SQLite connections across processes or workers.
        kwargs["poolclass"] = NullPool

    db_engine = create_engine(database_url, **kwargs)

    if _is_sqlite(database_url):
        @event.listens_for(db_engine, "connect")
        def _configure_sqlite_connection(dbapi_conn: object, _connection_record: object) -> None:
            cursor = dbapi_conn.cursor()  # type: ignore[attr-defined]
            cursor.execute("PRAGMA foreign_keys=ON")
            if ":memory:" not in database_url:
                cursor.execute("PRAGMA journal_mode=WAL")
            cursor.close()

    return db_engine


engine = create_db_engine(settings.DATABASE_URL)

SessionLocal = sessionmaker(autocommit=False, autoflush=False, bind=engine)


class Base(DeclarativeBase):
    """Base class for SQLAlchemy ORM models."""


def get_db() -> Generator[Session, None, None]:
    """Yield a database session and ensure it is closed after use."""
    db = SessionLocal()
    try:
        yield db
    finally:
        db.close()


def init_db() -> None:
    """Initialize the database and create any registered tables."""
    import app.models  # noqa: F401 - ensures models are registered on Base.metadata

    Base.metadata.create_all(bind=engine)
