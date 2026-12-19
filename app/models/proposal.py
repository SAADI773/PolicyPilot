
from datetime import datetime
from uuid import uuid4

from sqlalchemy import CHAR, String, Text, DateTime, ForeignKey, JSON, func
from sqlalchemy.orm import Mapped, mapped_column

from app.database import Base


class Proposal(Base):
    __tablename__ = "proposals"

    id: Mapped[str] = mapped_column(
        CHAR(36), primary_key=True, default=lambda: str(uuid4())
    )

    user_id: Mapped[str] = mapped_column(
        CHAR(36), ForeignKey("users.id"), nullable=False
    )

    title: Mapped[str] = mapped_column(
        String(255), nullable=False
    )

    counterparty: Mapped[str | None] = mapped_column(
        String(255), nullable=True
    )

    author: Mapped[str | None] = mapped_column(
        String(100), nullable=True
    )

    regulations: Mapped[list | None] = mapped_column(
        JSON, nullable=True
    )

    raw_text: Mapped[str | None] = mapped_column(
        Text, nullable=True
    )

    source_filename: Mapped[str | None] = mapped_column(
        String(255), nullable=True
    )

    structured_data: Mapped[dict | None] = mapped_column(
        JSON, nullable=True
    )

    created_at: Mapped[datetime] = mapped_column(
        DateTime, server_default=func.now()
    )
