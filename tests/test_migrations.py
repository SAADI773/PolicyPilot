"""Tests for B3 Alembic migrations and FastAPI lifespan startup."""

from __future__ import annotations

import os
from pathlib import Path
import tempfile

from fastapi.testclient import TestClient
from sqlalchemy import create_engine, inspect, text

import app.main as app_main
from app import models as _models  # noqa: F401 - register all ORM models
from app.database import Base
from app.migrations import run_migrations


def _temp_sqlite_engine():
    fd, db_path = tempfile.mkstemp(prefix="policypilot_mig_", suffix=".db")
    os.close(fd)
    engine = create_engine(
        f"sqlite:///{db_path}",
        connect_args={"check_same_thread": False},
    )
    return engine, Path(db_path)


def test_fresh_db_upgrade_matches_orm_models():
    engine, db_path = _temp_sqlite_engine()
    try:
        run_migrations(engine)

        inspector = inspect(engine)
        tables = set(inspector.get_table_names())
        expected_tables = set(Base.metadata.tables.keys())
        assert expected_tables.issubset(tables)
        assert "alembic_version" in tables

        for table_name, table in Base.metadata.tables.items():
            db_cols = {c["name"] for c in inspector.get_columns(table_name)}
            model_cols = {c.name for c in table.columns}
            assert model_cols.issubset(db_cols), f"Missing columns in {table_name}: {model_cols - db_cols}"

        with engine.connect() as conn:
            version = conn.execute(text("SELECT version_num FROM alembic_version")).scalar_one()
        assert version == "0002_align_schema"
    finally:
        engine.dispose()
        db_path.unlink(missing_ok=True)


def test_legacy_db_upgrade_preserves_existing_data_and_is_idempotent():
    engine, db_path = _temp_sqlite_engine()
    try:
        # Simulate pre-Alembic schema missing additive columns and newer tables
        with engine.begin() as conn:
            conn.execute(text("""
                CREATE TABLE users (
                    id CHAR(36) PRIMARY KEY NOT NULL,
                    email VARCHAR(255) NOT NULL UNIQUE,
                    password_hash VARCHAR(255) NOT NULL,
                    role VARCHAR(20) NOT NULL,
                    created_at DATETIME DEFAULT CURRENT_TIMESTAMP
                )
            """))
            conn.execute(text("""
                CREATE TABLE policies (
                    id CHAR(36) PRIMARY KEY NOT NULL,
                    name VARCHAR(255) NOT NULL,
                    category VARCHAR(100),
                    version VARCHAR(20) NOT NULL DEFAULT '1.0',
                    effective_date DATE,
                    is_active BOOLEAN NOT NULL DEFAULT 1,
                    created_at DATETIME DEFAULT CURRENT_TIMESTAMP
                )
            """))
            conn.execute(text("""
                CREATE TABLE policy_chunks (
                    id CHAR(36) PRIMARY KEY NOT NULL,
                    policy_id CHAR(36) NOT NULL,
                    section_ref VARCHAR(100),
                    content TEXT NOT NULL,
                    embedding JSON,
                    chunk_index INTEGER NOT NULL
                )
            """))
            conn.execute(text("""
                CREATE TABLE proposals (
                    id CHAR(36) PRIMARY KEY NOT NULL,
                    user_id CHAR(36) NOT NULL,
                    title VARCHAR(255) NOT NULL,
                    raw_text TEXT,
                    source_filename VARCHAR(255),
                    structured_data JSON,
                    created_at DATETIME DEFAULT CURRENT_TIMESTAMP
                )
            """))
            conn.execute(text("""
                CREATE TABLE evaluations (
                    id CHAR(36) PRIMARY KEY NOT NULL,
                    proposal_id CHAR(36) NOT NULL,
                    status VARCHAR(20) NOT NULL DEFAULT 'pending',
                    result VARCHAR(20),
                    summary TEXT,
                    model_name VARCHAR(100),
                    duration_ms INTEGER,
                    error_message TEXT,
                    created_at DATETIME DEFAULT CURRENT_TIMESTAMP,
                    completed_at DATETIME
                )
            """))
            conn.execute(text("""
                CREATE TABLE violations (
                    id CHAR(36) PRIMARY KEY NOT NULL,
                    evaluation_id CHAR(36) NOT NULL,
                    policy_chunk_id CHAR(36) NOT NULL,
                    severity VARCHAR(20) NOT NULL,
                    description TEXT NOT NULL,
                    recommendation TEXT
                )
            """))
            conn.execute(text("""
                CREATE TABLE reasoning_steps (
                    id CHAR(36) PRIMARY KEY NOT NULL,
                    evaluation_id CHAR(36) NOT NULL,
                    step_order INTEGER NOT NULL,
                    step_type VARCHAR(50) NOT NULL,
                    content TEXT NOT NULL,
                    created_at DATETIME DEFAULT CURRENT_TIMESTAMP
                )
            """))

            # Seed real legacy rows
            conn.execute(
                text(
                    "INSERT INTO users (id, email, password_hash, role) "
                    "VALUES ('u-1', 'legacy@example.com', 'hash1', 'admin')"
                )
            )
            conn.execute(
                text(
                    "INSERT INTO policies (id, name, category) "
                    "VALUES ('p-1', 'Legacy Policy', 'procurement')"
                )
            )
            conn.execute(
                text(
                    "INSERT INTO policy_chunks (id, policy_id, section_ref, content, chunk_index) "
                    "VALUES ('c-1', 'p-1', '1.1', 'Legacy rule text.', 0)"
                )
            )
            conn.execute(
                text(
                    "INSERT INTO proposals (id, user_id, title, raw_text) "
                    "VALUES ('pr-1', 'u-1', 'Legacy Proposal', 'Legacy text')"
                )
            )
            conn.execute(
                text(
                    "INSERT INTO evaluations (id, proposal_id, status, result) "
                    "VALUES ('ev-1', 'pr-1', 'completed', 'non_compliant')"
                )
            )
            conn.execute(
                text(
                    "INSERT INTO violations (id, evaluation_id, policy_chunk_id, severity, description) "
                    "VALUES ('v-1', 'ev-1', 'c-1', 'high', 'Legacy violation')"
                )
            )

        # Upgrade twice to prove idempotency
        run_migrations(engine)
        run_migrations(engine)

        inspector = inspect(engine)
        tables = set(inspector.get_table_names())
        assert "violation_decisions" in tables
        assert "studio_agents" in tables
        assert "studio_rules" in tables
        assert "studio_documents" in tables
        assert "studio_audit_logs" in tables

        assert "full_name" in {c["name"] for c in inspector.get_columns("users")}
        assert "plan" in {c["name"] for c in inspector.get_columns("users")}
        assert "severity" in {c["name"] for c in inspector.get_columns("policy_chunks")}
        assert "review_complete" in {c["name"] for c in inspector.get_columns("evaluations")}
        assert "review_status" in {c["name"] for c in inspector.get_columns("violations")}
        assert "rag_passage" in {c["name"] for c in inspector.get_columns("reasoning_steps")}

        with engine.connect() as conn:
            email, plan, credits = conn.execute(
                text("SELECT email, plan, monthly_rewrite_credits_used FROM users WHERE id = 'u-1'")
            ).one()
            assert email == "legacy@example.com"
            assert plan == "Team Pro"
            assert credits == 0

            chunk_text = conn.execute(
                text("SELECT content FROM policy_chunks WHERE id = 'c-1'")
            ).scalar_one()
            assert chunk_text == "Legacy rule text."

            review_status = conn.execute(
                text("SELECT review_status FROM violations WHERE id = 'v-1'")
            ).scalar_one()
            assert review_status == "open"

            version = conn.execute(text("SELECT version_num FROM alembic_version")).scalar_one()
            assert version == "0002_align_schema"
    finally:
        engine.dispose()
        db_path.unlink(missing_ok=True)


def test_lifespan_startup_runs_migrations_and_serves_health(monkeypatch):
    engine, db_path = _temp_sqlite_engine()
    try:
        monkeypatch.setattr(app_main, "engine", engine)

        # Entering TestClient context triggers FastAPI lifespan startup
        with TestClient(app_main.app) as lifespan_client:
            res = lifespan_client.get("/health")
            assert res.status_code == 200
            assert res.json() == {"status": "ok", "database": "connected"}

        inspector = inspect(engine)
        assert "users" in inspector.get_table_names()
        assert "alembic_version" in inspector.get_table_names()
        with engine.connect() as conn:
            version = conn.execute(text("SELECT version_num FROM alembic_version")).scalar_one()
        assert version == "0002_align_schema"

        # Confirm deprecated on_event startup handlers are gone
        assert app_main.app.router.on_startup == []
        assert app_main.app.router.on_shutdown == []
    finally:
        engine.dispose()
        db_path.unlink(missing_ok=True)
