"""Shared pytest fixtures providing a completely isolated temp SQLite DB per test.

IMPORTANT: Environment overrides below run BEFORE importing ``app.*`` so that
``app.database.engine`` never points at (or connects to) any configured MySQL/TiDB
database — even when ``DATABASE_URL`` is unset and a ``.env`` file exists.
"""

from __future__ import annotations

import atexit
import os
import tempfile
from pathlib import Path

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker

# Bootstrap an isolated temp SQLite URL BEFORE importing app.config / app.database.
_BOOTSTRAP_FD, _BOOTSTRAP_DB_PATH = tempfile.mkstemp(prefix="policypilot_bootstrap_", suffix=".db")
os.close(_BOOTSTRAP_FD)
os.environ["DATABASE_URL"] = f"sqlite:///{_BOOTSTRAP_DB_PATH}"
os.environ["DB_SSL_ENABLED"] = "false"
os.environ["DB_SSL_CA"] = ""
os.environ["DB_HOST"] = "localhost"
os.environ["DB_PORT"] = "3306"

import app.database as app_database  # noqa: E402
import app.main as app_main  # noqa: E402
from app import models as _models  # noqa: E402, F401 - register all ORM models
from app.config import settings  # noqa: E402
from app.database import Base, get_db  # noqa: E402
from app.migrations import ensure_schema_columns  # noqa: E402


def _cleanup_bootstrap_db() -> None:
    try:
        app_database.engine.dispose()
    except Exception:
        pass
    Path(_BOOTSTRAP_DB_PATH).unlink(missing_ok=True)


atexit.register(_cleanup_bootstrap_db)

# Also ensure a deterministic test-safe secret >= 32 bytes if the env secret is short.
if len(settings.jwt_secret_key) < 32:
    settings.jwt_secret_key = "test-only-isolated-jwt-secret-key-0123456789"


@pytest.fixture(autouse=True)
def isolated_db(monkeypatch):
    """Create a fresh temp SQLite database for every test and patch all DB hooks.

    - Calls ``Base.metadata.create_all`` + ``ensure_schema_columns``.
    - Overrides FastAPI ``get_db`` dependency.
    - Patches ``app.database.engine``, ``app.database.SessionLocal``, and
      ``app.main.engine`` so direct callers also hit the isolated SQLite DB.
    - Yields the SQLAlchemy ``sessionmaker`` factory for direct DB setup/assertions.
    """
    fd, db_path = tempfile.mkstemp(prefix="policypilot_test_", suffix=".db")
    os.close(fd)

    engine = create_engine(
        f"sqlite:///{db_path}",
        connect_args={"check_same_thread": False},
    )
    TestingSession = sessionmaker(bind=engine, autoflush=False, autocommit=False)
    Base.metadata.create_all(bind=engine)
    ensure_schema_columns(engine)

    def override_get_db():
        db = TestingSession()
        try:
            yield db
        finally:
            db.close()

    monkeypatch.setattr(app_database, "engine", engine)
    monkeypatch.setattr(app_database, "SessionLocal", TestingSession)
    monkeypatch.setattr(app_main, "engine", engine)
    app_main.app.dependency_overrides[get_db] = override_get_db

    try:
        yield TestingSession
    finally:
        app_main.app.dependency_overrides.clear()
        engine.dispose()
        Path(db_path).unlink(missing_ok=True)


@pytest.fixture
def SessionLocal(isolated_db):
    """Convenience alias returning the isolated per-test sessionmaker."""
    return isolated_db


@pytest.fixture
def db_session(isolated_db):
    """Provide an open SQLAlchemy session bound to the isolated per-test DB."""
    db = isolated_db()
    try:
        yield db
    finally:
        db.close()


@pytest.fixture
def client(isolated_db):
    """Return a FastAPI TestClient wired to the isolated per-test SQLite DB."""
    return TestClient(app_main.app)
