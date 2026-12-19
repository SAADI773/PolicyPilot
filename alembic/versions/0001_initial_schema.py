"""Initial schema baseline (preserves existing tables and data).

Revision ID: 0001_initial_schema
Revises:
Create Date: 2026-12-19
"""

from __future__ import annotations

from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa

revision: str = "0001_initial_schema"
down_revision: Union[str, None] = None
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    bind = op.get_bind()
    existing_tables = set(sa.inspect(bind).get_table_names())

    if "users" not in existing_tables:
        op.create_table(
            "users",
            sa.Column("id", sa.CHAR(36), primary_key=True, nullable=False),
            sa.Column("email", sa.String(255), nullable=False, unique=True),
            sa.Column("password_hash", sa.String(255), nullable=False),
            sa.Column("role", sa.Enum("admin", "reviewer", name="user_role"), nullable=False),
            sa.Column("full_name", sa.String(255), nullable=True),
            sa.Column("organization", sa.String(255), nullable=True),
            sa.Column("plan", sa.String(50), nullable=False, server_default="Team Pro"),
            sa.Column("monthly_rewrite_credits_used", sa.Integer(), nullable=False, server_default="0"),
            sa.Column("created_at", sa.DateTime(), server_default=sa.func.now(), nullable=True),
        )

    if "policies" not in existing_tables:
        op.create_table(
            "policies",
            sa.Column("id", sa.CHAR(36), primary_key=True, nullable=False),
            sa.Column("code", sa.String(100), nullable=True),
            sa.Column("name", sa.String(255), nullable=False),
            sa.Column("category", sa.String(100), nullable=True),
            sa.Column("version", sa.String(20), nullable=False, server_default="1.0"),
            sa.Column("tags", sa.JSON(), nullable=True),
            sa.Column("effective_date", sa.Date(), nullable=True),
            sa.Column("is_active", sa.Boolean(), nullable=False, server_default=sa.text("1")),
            sa.Column("created_at", sa.DateTime(), server_default=sa.func.now(), nullable=True),
            sa.Column("updated_at", sa.DateTime(), server_default=sa.func.now(), nullable=True),
        )

    if "policy_chunks" not in existing_tables:
        op.create_table(
            "policy_chunks",
            sa.Column("id", sa.CHAR(36), primary_key=True, nullable=False),
            sa.Column(
                "policy_id",
                sa.CHAR(36),
                sa.ForeignKey("policies.id", ondelete="CASCADE"),
                nullable=False,
            ),
            sa.Column("section_ref", sa.String(100), nullable=True),
            sa.Column("title", sa.String(255), nullable=True),
            sa.Column("content", sa.Text(), nullable=False),
            sa.Column("keywords", sa.JSON(), nullable=True),
            sa.Column("compliant_template", sa.Text(), nullable=True),
            sa.Column("rationale", sa.Text(), nullable=True),
            sa.Column("severity", sa.String(20), nullable=True),
            sa.Column("embedding", sa.JSON(), nullable=True),
            sa.Column("chunk_index", sa.Integer(), nullable=False),
        )

    if "proposals" not in existing_tables:
        op.create_table(
            "proposals",
            sa.Column("id", sa.CHAR(36), primary_key=True, nullable=False),
            sa.Column("user_id", sa.CHAR(36), sa.ForeignKey("users.id"), nullable=False),
            sa.Column("title", sa.String(255), nullable=False),
            sa.Column("counterparty", sa.String(255), nullable=True),
            sa.Column("author", sa.String(100), nullable=True),
            sa.Column("regulations", sa.JSON(), nullable=True),
            sa.Column("raw_text", sa.Text(), nullable=True),
            sa.Column("source_filename", sa.String(255), nullable=True),
            sa.Column("structured_data", sa.JSON(), nullable=True),
            sa.Column("created_at", sa.DateTime(), server_default=sa.func.now(), nullable=True),
        )

    if "evaluations" not in existing_tables:
        op.create_table(
            "evaluations",
            sa.Column("id", sa.CHAR(36), primary_key=True, nullable=False),
            sa.Column("proposal_id", sa.CHAR(36), sa.ForeignKey("proposals.id"), nullable=False),
            sa.Column("parent_evaluation_id", sa.CHAR(36), nullable=True),
            sa.Column(
                "status",
                sa.Enum("pending", "running", "completed", "failed", name="evaluation_status"),
                nullable=False,
                server_default="pending",
            ),
            sa.Column("result", sa.String(20), nullable=True),
            sa.Column("original_result", sa.String(20), nullable=True),
            sa.Column("compliance_score", sa.Integer(), nullable=True),
            sa.Column("original_score", sa.Integer(), nullable=True),
            sa.Column("review_complete", sa.Boolean(), nullable=False, server_default="0"),
            sa.Column("reviewed_at", sa.DateTime(), nullable=True),
            sa.Column("reviewed_by", sa.CHAR(36), nullable=True),
            sa.Column("verification_hash", sa.String(64), nullable=True),
            sa.Column("summary", sa.Text(), nullable=True),
            sa.Column("agent_messages", sa.JSON(), nullable=True),
            sa.Column("model_name", sa.String(100), nullable=True),
            sa.Column("duration_ms", sa.Integer(), nullable=True),
            sa.Column("error_message", sa.Text(), nullable=True),
            sa.Column("created_at", sa.DateTime(), server_default=sa.func.now(), nullable=True),
            sa.Column("completed_at", sa.DateTime(), nullable=True),
        )

    if "violations" not in existing_tables:
        op.create_table(
            "violations",
            sa.Column("id", sa.CHAR(36), primary_key=True, nullable=False),
            sa.Column(
                "evaluation_id",
                sa.CHAR(36),
                sa.ForeignKey("evaluations.id", ondelete="CASCADE"),
                nullable=False,
            ),
            sa.Column(
                "policy_chunk_id",
                sa.CHAR(36),
                sa.ForeignKey("policy_chunks.id"),
                nullable=False,
            ),
            sa.Column(
                "severity",
                sa.Enum("low", "medium", "high", "critical", name="violation_severity"),
                nullable=False,
            ),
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
            sa.Column("description", sa.Text(), nullable=False),
            sa.Column("recommendation", sa.Text(), nullable=True),
        )

    if "reasoning_steps" not in existing_tables:
        op.create_table(
            "reasoning_steps",
            sa.Column("id", sa.CHAR(36), primary_key=True, nullable=False),
            sa.Column(
                "evaluation_id",
                sa.CHAR(36),
                sa.ForeignKey("evaluations.id", ondelete="CASCADE"),
                nullable=False,
            ),
            sa.Column("step_order", sa.Integer(), nullable=False),
            sa.Column("step_type", sa.String(50), nullable=False),
            sa.Column("clause_id", sa.String(64), nullable=True),
            sa.Column("violation_id", sa.String(64), nullable=True),
            sa.Column("section", sa.String(100), nullable=True),
            sa.Column("retrieved_doc", sa.String(255), nullable=True),
            sa.Column("verdict", sa.String(32), nullable=True),
            sa.Column("confidence", sa.Float(), nullable=True),
            sa.Column("latency_ms", sa.Integer(), nullable=True),
            sa.Column("rag_passage", sa.Text(), nullable=True),
            sa.Column("content", sa.Text(), nullable=False),
            sa.Column("created_at", sa.DateTime(), server_default=sa.func.now(), nullable=True),
        )

    if "violation_decisions" not in existing_tables:
        op.create_table(
            "violation_decisions",
            sa.Column("id", sa.CHAR(36), primary_key=True, nullable=False),
            sa.Column(
                "evaluation_id",
                sa.CHAR(36),
                sa.ForeignKey("evaluations.id", ondelete="CASCADE"),
                nullable=False,
            ),
            sa.Column(
                "violation_id",
                sa.CHAR(36),
                sa.ForeignKey("violations.id", ondelete="CASCADE"),
                nullable=False,
            ),
            sa.Column("action", sa.String(20), nullable=False),
            sa.Column("previous_status", sa.String(20), nullable=True),
            sa.Column("new_status", sa.String(20), nullable=False),
            sa.Column("edited_text", sa.Text(), nullable=True),
            sa.Column("decision_note", sa.Text(), nullable=True),
            sa.Column("reviewer_id", sa.CHAR(36), nullable=False),
            sa.Column("reviewer_email", sa.String(255), nullable=False),
            sa.Column("reviewer_name", sa.String(255), nullable=True),
            sa.Column("score_after", sa.Integer(), nullable=True),
            sa.Column("created_at", sa.DateTime(), server_default=sa.func.now(), nullable=True),
        )

    if "studio_agents" not in existing_tables:
        op.create_table(
            "studio_agents",
            sa.Column("id", sa.CHAR(36), primary_key=True, nullable=False),
            sa.Column(
                "user_id",
                sa.CHAR(36),
                sa.ForeignKey("users.id", ondelete="CASCADE"),
                nullable=True,
            ),
            sa.Column("name", sa.String(255), nullable=False),
            sa.Column("source_doc_name", sa.String(255), nullable=False),
            sa.Column("description", sa.Text(), nullable=False),
            sa.Column("created_at", sa.DateTime(), server_default=sa.func.now(), nullable=True),
        )

    if "studio_rules" not in existing_tables:
        op.create_table(
            "studio_rules",
            sa.Column("id", sa.CHAR(36), primary_key=True, nullable=False),
            sa.Column(
                "user_id",
                sa.CHAR(36),
                sa.ForeignKey("users.id", ondelete="CASCADE"),
                nullable=True,
            ),
            sa.Column(
                "agent_id",
                sa.CHAR(36),
                sa.ForeignKey("studio_agents.id", ondelete="SET NULL"),
                nullable=True,
            ),
            sa.Column("agent_name", sa.String(255), nullable=True),
            sa.Column("title", sa.String(255), nullable=False),
            sa.Column("citation", sa.String(120), nullable=False),
            sa.Column("severity", sa.String(20), nullable=False, server_default="violation"),
            sa.Column("enabled", sa.Boolean(), nullable=False, server_default=sa.text("1")),
            sa.Column("triggers", sa.JSON(), nullable=False),
            sa.Column("suggested_fix", sa.Text(), nullable=False),
            sa.Column("rationale", sa.Text(), nullable=False),
            sa.Column("created_at", sa.DateTime(), server_default=sa.func.now(), nullable=True),
        )

    if "studio_documents" not in existing_tables:
        op.create_table(
            "studio_documents",
            sa.Column("id", sa.CHAR(36), primary_key=True, nullable=False),
            sa.Column(
                "user_id",
                sa.CHAR(36),
                sa.ForeignKey("users.id", ondelete="CASCADE"),
                nullable=True,
            ),
            sa.Column("name", sa.String(255), nullable=False),
            sa.Column("tag", sa.String(120), nullable=False, server_default="Custom Document"),
            sa.Column("content", sa.Text(), nullable=False),
            sa.Column("created_at", sa.DateTime(), server_default=sa.func.now(), nullable=True),
        )

    if "studio_audit_logs" not in existing_tables:
        op.create_table(
            "studio_audit_logs",
            sa.Column("id", sa.CHAR(36), primary_key=True, nullable=False),
            sa.Column(
                "user_id",
                sa.CHAR(36),
                sa.ForeignKey("users.id", ondelete="CASCADE"),
                nullable=True,
            ),
            sa.Column("actor", sa.String(120), nullable=False, server_default="PolicyPilot"),
            sa.Column("text", sa.Text(), nullable=False),
            sa.Column("created_at", sa.DateTime(), server_default=sa.func.now(), nullable=True),
        )


def downgrade() -> None:
    bind = op.get_bind()
    existing_tables = set(sa.inspect(bind).get_table_names())
    # Reverse foreign-key order
    for table_name in (
        "studio_audit_logs",
        "studio_documents",
        "studio_rules",
        "studio_agents",
        "violation_decisions",
        "reasoning_steps",
        "violations",
        "evaluations",
        "proposals",
        "policy_chunks",
        "policies",
        "users",
    ):
        if table_name in existing_tables:
            op.drop_table(table_name)
