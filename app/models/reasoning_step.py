
from datetime import datetime
from uuid import uuid4

from sqlalchemy import CHAR, String, Text, Integer, DateTime, ForeignKey, func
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

    content: Mapped[str] = mapped_column(
        Text, nullable=False
    )

    created_at: Mapped[datetime] = mapped_column(
        DateTime, server_default=func.now()
    )
