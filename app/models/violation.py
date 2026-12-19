
from datetime import datetime
from uuid import uuid4

from sqlalchemy import CHAR, DateTime, String, Integer, Float, Text, ForeignKey, Enum
from sqlalchemy.orm import Mapped, mapped_column

from app.database import Base


class Violation(Base):
    __tablename__ = "violations"

    id: Mapped[str] = mapped_column(
        CHAR(36), primary_key=True, default=lambda: str(uuid4())
    )

    evaluation_id: Mapped[str] = mapped_column(
        CHAR(36),
        ForeignKey("evaluations.id", ondelete="CASCADE"),
        nullable=False
    )

    policy_chunk_id: Mapped[str] = mapped_column(
        CHAR(36),
        ForeignKey("policy_chunks.id"),
        nullable=False
    )

    severity: Mapped[str] = mapped_column(
        Enum("low", "medium", "high", "critical"),
        nullable=False
    )

    clause_id: Mapped[str | None] = mapped_column(
        String(64), nullable=True
    )

    section: Mapped[str | None] = mapped_column(
        String(100), nullable=True
    )

    title: Mapped[str | None] = mapped_column(
        String(255), nullable=True
    )

    original_text: Mapped[str | None] = mapped_column(
        Text, nullable=True
    )

    suggested_fix: Mapped[str | None] = mapped_column(
        Text, nullable=True
    )

    confidence: Mapped[float | None] = mapped_column(
        Float, nullable=True
    )

    score_impact: Mapped[int | None] = mapped_column(
        Integer, nullable=True
    )

    review_status: Mapped[str] = mapped_column(
        String(20), default="open", server_default="open", nullable=False
    )

    edited_text: Mapped[str | None] = mapped_column(
        Text, nullable=True
    )

    decision_note: Mapped[str | None] = mapped_column(
        Text, nullable=True
    )

    reviewed_by: Mapped[str | None] = mapped_column(
        CHAR(36), nullable=True
    )

    reviewed_by_email: Mapped[str | None] = mapped_column(
        String(255), nullable=True
    )

    reviewed_at: Mapped[datetime | None] = mapped_column(
        DateTime, nullable=True
    )

    description: Mapped[str] = mapped_column(
        Text, nullable=False
    )

    recommendation: Mapped[str | None] = mapped_column(
        Text, nullable=True
    )
