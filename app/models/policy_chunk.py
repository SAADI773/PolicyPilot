
from uuid import uuid4

from sqlalchemy import CHAR, String, Text, Integer, ForeignKey, JSON
from sqlalchemy.orm import Mapped, mapped_column

from app.database import Base


class PolicyChunk(Base):
    __tablename__ = "policy_chunks"

    id: Mapped[str] = mapped_column(
        CHAR(36), primary_key=True, default=lambda: str(uuid4())
    )

    policy_id: Mapped[str] = mapped_column(
        CHAR(36),
        ForeignKey("policies.id", ondelete="CASCADE"),
        nullable=False
    )

    section_ref: Mapped[str | None] = mapped_column(
        String(100), nullable=True
    )

    title: Mapped[str | None] = mapped_column(
        String(255), nullable=True
    )

    content: Mapped[str] = mapped_column(
        Text, nullable=False
    )

    keywords: Mapped[list | None] = mapped_column(
        JSON, nullable=True
    )

    compliant_template: Mapped[str | None] = mapped_column(
        Text, nullable=True
    )

    rationale: Mapped[str | None] = mapped_column(
        Text, nullable=True
    )

    severity: Mapped[str | None] = mapped_column(
        String(20), nullable=True
    )

    embedding: Mapped[dict | list | None] = mapped_column(
        JSON, nullable=True
    )

    chunk_index: Mapped[int] = mapped_column(
        Integer, nullable=False
    )
