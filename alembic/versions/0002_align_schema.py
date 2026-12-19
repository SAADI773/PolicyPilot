"""Align legacy tables with additive columns and widen evaluations.result.

Replaces the legacy runtime ensure_schema_columns() helper with a tracked,
data-preserving Alembic revision safe for both MySQL/TiDB and SQLite.

Revision ID: 0002_align_schema
Revises: 0001_initial_schema
Create Date: 2026-12-19
"""

from __future__ import annotations

from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa

revision: str = "0002_align_schema"
down_revision: Union[str, None] = "0001_initial_schema"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def _build_columns() -> dict[str, list[sa.Column]]:
    return {
        "users": [
            sa.Column("full_name", sa.String(255), nullable=True),
            sa.Column("organization", sa.String(255), nullable=True),
            sa.Column("plan", sa.String(50), nullable=False, server_default="Team Pro"),
            sa.Column("monthly_rewrite_credits_used", sa.Integer(), nullable=False, server_default="0"),
        ],
        "policies": [
            sa.Column("code", sa.String(100), nullable=True),
            sa.Column("tags", sa.JSON(), nullable=True),
            sa.Column("updated_at", sa.DateTime(), nullable=True),
        ],
        "policy_chunks": [
            sa.Column("title", sa.String(255), nullable=True),
            sa.Column("keywords", sa.JSON(), nullable=True),
            sa.Column("compliant_template", sa.Text(), nullable=True),
            sa.Column("rationale", sa.Text(), nullable=True),
            sa.Column("severity", sa.String(20), nullable=True),
        ],
        "proposals": [
            sa.Column("counterparty", sa.String(255), nullable=True),
            sa.Column("author", sa.String(100), nullable=True),
            sa.Column("regulations", sa.JSON(), nullable=True),
        ],
        "evaluations": [
            sa.Column("compliance_score", sa.Integer(), nullable=True),
            sa.Column("verification_hash", sa.String(64), nullable=True),
            sa.Column("agent_messages", sa.JSON(), nullable=True),
            sa.Column("parent_evaluation_id", sa.CHAR(36), nullable=True),
            sa.Column("original_result", sa.String(20), nullable=True),
            sa.Column("original_score", sa.Integer(), nullable=True),
            sa.Column("review_complete", sa.Boolean(), nullable=False, server_default="0"),
            sa.Column("reviewed_at", sa.DateTime(), nullable=True),
            sa.Column("reviewed_by", sa.CHAR(36), nullable=True),
        ],
        "violations": [
            sa.Column("clause_id", sa.String(64), nullable=True),
            sa.Column("section", sa.String(100), nullable=True),
            sa.Column("title", sa.String(255), nullable=True),
            sa.Column("original_text", sa.Text(), nullable=True),
            sa.Column("suggested_fix", sa.Text(), nullable=True),
            sa.Column("confidence", sa.Float(), nullable=True),
            sa.Column("score_impact", sa.Integer(), nullable=True),
            sa.Column("review_status", sa.String(20), nullable=False, server_default="open"),
            sa.Column("edited_text", sa.Text(), nullable=True),
            sa.Column("decision_note", sa.Text(), nullable=True),
            sa.Column("reviewed_by", sa.CHAR(36), nullable=True),
            sa.Column("reviewed_by_email", sa.String(255), nullable=True),
            sa.Column("reviewed_at", sa.DateTime(), nullable=True),
        ],
        "reasoning_steps": [
            sa.Column("clause_id", sa.String(64), nullable=True),
            sa.Column("violation_id", sa.String(64), nullable=True),
            sa.Column("section", sa.String(100), nullable=True),
            sa.Column("retrieved_doc", sa.String(255), nullable=True),
            sa.Column("verdict", sa.String(32), nullable=True),
            sa.Column("confidence", sa.Float(), nullable=True),
            sa.Column("latency_ms", sa.Integer(), nullable=True),
            sa.Column("rag_passage", sa.Text(), nullable=True),
        ],
    }


def upgrade() -> None:
    bind = op.get_bind()
    dialect_name = bind.dialect.name
    inspector = sa.inspect(bind)
    existing_tables = set(inspector.get_table_names())

    for table_name, columns in _build_columns().items():
        if table_name not in existing_tables:
            continue
        existing_cols = {col["name"] for col in inspector.get_columns(table_name)}
        for col in columns:
            if col.name in existing_cols:
                continue
            if table_name == "policies" and col.name == "updated_at" and dialect_name != "sqlite":
                op.execute(
                    sa.text(
                        "ALTER TABLE policies ADD COLUMN updated_at "
                        "DATETIME NULL DEFAULT CURRENT_TIMESTAMP ON UPDATE CURRENT_TIMESTAMP"
                    )
                )
            else:
                op.add_column(table_name, col)

    # Widen evaluations.result from ENUM to VARCHAR(20) NULL on MySQL/TiDB so
    # values such as 'out_of_scope' persist safely without dropping rows.
    if dialect_name != "sqlite" and "evaluations" in existing_tables:
        eval_cols = {col["name"]: col for col in inspector.get_columns("evaluations")}
        result_col = eval_cols.get("result")
        if result_col is not None:
            col_type_str = str(result_col.get("type", "")).upper()
            col_length = getattr(result_col.get("type"), "length", 0) or 0
            is_wide_varchar = "VARCHAR" in col_type_str and col_length >= 20
            if not is_wide_varchar:
                op.execute(
                    sa.text("ALTER TABLE evaluations MODIFY COLUMN result VARCHAR(20) NULL")
                )


def downgrade() -> None:
    # Intentionally non-destructive to preserve existing data across rollbacks.
    pass
