
from datetime import datetime
from uuid import uuid4

from sqlalchemy import CHAR, String, Float, Text, Integer, DateTime, ForeignKey, func
from sqlalchemy.orm import Mapped, mapped_column

from app.database import Base


class ReasoningStep(Base):
    __tablename__ = "reasoning_steps"

    id: Mapped[str] = mapped_column(
        CHAR(36), primary_key=True, default=lambda: str(uuid4())
    )

    evaluation_id: Mapped[str] = mapped_column(
        CHAR(36),
        ForeignKey("evaluations.id", ondelete="CASCADE"),
        nullable=False
    )

    step_order: Mapped[int] = mapped_column(
        Integer, nullable=False
    )

    step_type: Mapped[str] = mapped_column(
        String(50), nullable=False
    )

    clause_id: Mapped[str | None] = mapped_column(
        String(64), nullable=True
    )

    violation_id: Mapped[str | None] = mapped_column(
        String(64), nullable=True
    )

    section: Mapped[str | None] = mapped_column(
        String(100), nullable=True
    )

    retrieved_doc: Mapped[str | None] = mapped_column(
        String(255), nullable=True
    )

    verdict: Mapped[str | None] = mapped_column(
        String(32), nullable=True
    )

    confidence: Mapped[float | None] = mapped_column(
        Float, nullable=True
    )

    latency_ms: Mapped[int | None] = mapped_column(
        Integer, nullable=True
    )

    rag_passage: Mapped[str | None] = mapped_column(
        Text, nullable=True
    )

    content: Mapped[str] = mapped_column(
        Text, nullable=False
    )

    created_at: Mapped[datetime] = mapped_column(
        DateTime, server_default=func.now()
    )
