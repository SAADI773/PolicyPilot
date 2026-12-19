"""Alembic migration runner used at application startup, CLI seeding, and tests."""

from __future__ import annotations

from pathlib import Path

from alembic import command
from alembic.config import Config
from sqlalchemy import Engine

PROJECT_ROOT = Path(__file__).resolve().parent.parent
ALEMBIC_INI_PATH = PROJECT_ROOT / "alembic.ini"


def build_alembic_config(engine: Engine | None = None) -> Config:
    """Create an Alembic Config pointing at the repository's alembic.ini."""
    cfg = Config(str(ALEMBIC_INI_PATH))
    cfg.set_main_option("script_location", str(PROJECT_ROOT / "alembic").replace("%", "%%"))
    cfg.attributes["configure_logger"] = False
    if engine is not None:
        safe_url = str(engine.url).replace("%", "%%")
        cfg.set_main_option("sqlalchemy.url", safe_url)
    return cfg


def run_migrations(engine: Engine, revision: str = "head") -> None:
    """Run Alembic migrations to the target revision using the supplied engine."""
    cfg = build_alembic_config(engine)
    with engine.begin() as connection:
        cfg.attributes["connection"] = connection
        command.upgrade(cfg, revision)
