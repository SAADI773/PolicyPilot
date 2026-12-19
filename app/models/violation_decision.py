from datetime import datetime
from uuid import uuid4

from sqlalchemy import CHAR, DateTime, ForeignKey, Integer, String, Text, func
from sqlalchemy.orm import Mapped, mapped_column

from app.database import Base


class ViolationDecisionLog(Base):
    """Append-only audit log of every human reviewer decision on a violation."""

    __tablename__ = "violation_decisions"

    id: Mapped[str] = mapped_column(
        CHAR(36), primary_key=True, default=lambda: str(uuid4())
    )

    evaluation_id: Mapped[str] = mapped_column(
        CHAR(36),
        ForeignKey("evaluations.id", ondelete="CASCADE"),
        nullable=False,
    )

    violation_id: Mapped[str] = mapped_column(
        CHAR(36),
        ForeignKey("violations.id", ondelete="CASCADE"),
        nullable=False,
    )

    action: Mapped[str] = mapped_column(
        String(20), nullable=False
    )

    previous_status: Mapped[str | None] = mapped_column(
        String(20), nullable=True
    )

    new_status: Mapped[str] = mapped_column(
        String(20), nullable=False
    )

    edited_text: Mapped[str | None] = mapped_column(
        Text, nullable=True
    )

    decision_note: Mapped[str | None] = mapped_column(
        Text, nullable=True
    )

    reviewer_id: Mapped[str] = mapped_column(
        CHAR(36), nullable=False
    )

    reviewer_email: Mapped[str] = mapped_column(
        String(255), nullable=False
    )

    reviewer_name: Mapped[str | None] = mapped_column(
        String(255), nullable=True
    )

    score_after: Mapped[int | None] = mapped_column(
        Integer, nullable=True
    )

    created_at: Mapped[datetime] = mapped_column(
        DateTime, server_default=func.now()
    )
