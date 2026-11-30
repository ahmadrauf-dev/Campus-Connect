"""Database engine, session factory, and initialization helpers."""

from __future__ import annotations

from contextlib import contextmanager
from typing import Iterator

from sqlalchemy import create_engine, event
from sqlalchemy.engine import Engine
from sqlalchemy.orm import Session, sessionmaker

from config import get_database_url
from database.models import Base

_ENGINE_CACHE: dict[str, Engine] = {}


def create_app_engine(database_url: str | None = None) -> Engine:
    """Create or retrieve a configured SQLAlchemy engine."""
    url = database_url or get_database_url()
    if url in _ENGINE_CACHE:
        return _ENGINE_CACHE[url]

    connect_args = {"check_same_thread": False} if url.startswith("sqlite") else {}
    engine = create_engine(url, echo=False, future=True, pool_pre_ping=True, connect_args=connect_args)

    if url.startswith("sqlite"):

        @event.listens_for(engine, "connect")
        def _set_sqlite_pragma(dbapi_connection, _connection_record) -> None:
            cursor = dbapi_connection.cursor()
            cursor.execute("PRAGMA foreign_keys=ON")
            cursor.close()

    _ENGINE_CACHE[url] = engine
    return engine


def get_session_factory(database_url: str | None = None) -> sessionmaker[Session]:
    """Return a sessionmaker bound to the target database engine."""
    engine = create_app_engine(database_url)
    return sessionmaker(bind=engine, autoflush=False, autocommit=False, expire_on_commit=False)


@contextmanager
def session_scope(database_url: str | None = None) -> Iterator[Session]:
    """Provide a transactional database session scope."""
    factory = get_session_factory(database_url)
    session = factory()
    try:
        yield session
        session.commit()
    except Exception:
        session.rollback()
        raise
    finally:
        session.close()


def init_db(database_url: str | None = None) -> Engine:
    """Create all database tables if they do not exist."""
    engine = create_app_engine(database_url)
    Base.metadata.create_all(bind=engine)
    return engine
