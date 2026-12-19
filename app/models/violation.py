
from uuid import uuid4

from sqlalchemy import CHAR, String, Text, ForeignKey, Enum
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

    description: Mapped[str] = mapped_column(
        Text, nullable=False
    )

    recommendation: Mapped[str | None] = mapped_column(
        Text, nullable=True
    )
