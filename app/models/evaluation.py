
from datetime import datetime
from uuid import uuid4

from sqlalchemy import (
    Boolean, CHAR, String, Integer, Text, DateTime,
    ForeignKey, Enum, JSON, func
)
from sqlalchemy.orm import Mapped, mapped_column

from app.database import Base


class Evaluation(Base):
    __tablename__ = "evaluations"

    id: Mapped[str] = mapped_column(
        CHAR(36), primary_key=True, default=lambda: str(uuid4())
    )

    proposal_id: Mapped[str] = mapped_column(
        CHAR(36), ForeignKey("proposals.id"), nullable=False
    )

    parent_evaluation_id: Mapped[str | None] = mapped_column(
        CHAR(36), nullable=True
    )

    status: Mapped[str] = mapped_column(
        Enum("pending", "running", "completed", "failed"),
        default="pending",
        nullable=False
    )

    result: Mapped[str | None] = mapped_column(
        String(20),
        nullable=True
    )

    original_result: Mapped[str | None] = mapped_column(
        String(20),
        nullable=True
    )

    compliance_score: Mapped[int | None] = mapped_column(
        Integer, nullable=True
    )

    original_score: Mapped[int | None] = mapped_column(
        Integer, nullable=True
    )

    review_complete: Mapped[bool] = mapped_column(
        Boolean, default=False, server_default="0", nullable=False
    )

    reviewed_at: Mapped[datetime | None] = mapped_column(
        DateTime, nullable=True
    )

    reviewed_by: Mapped[str | None] = mapped_column(
        CHAR(36), nullable=True
    )

    verification_hash: Mapped[str | None] = mapped_column(
        String(64), nullable=True
    )

    summary: Mapped[str | None] = mapped_column(
        Text, nullable=True
    )

    agent_messages: Mapped[list | None] = mapped_column(
        JSON, nullable=True
    )

    model_name: Mapped[str | None] = mapped_column(
        String(100), nullable=True
    )

    duration_ms: Mapped[int | None] = mapped_column(
        Integer, nullable=True
    )

    error_message: Mapped[str | None] = mapped_column(
        Text, nullable=True
    )

    created_at: Mapped[datetime] = mapped_column(
        DateTime, server_default=func.now()
    )

    completed_at: Mapped[datetime | None] = mapped_column(
        DateTime, nullable=True
    )
