
from datetime import datetime
from uuid import uuid4

from sqlalchemy import CHAR, String, Integer, DateTime, func, Enum
from sqlalchemy.orm import Mapped, mapped_column

from app.database import Base


class User(Base):
    __tablename__ = "users"

    id: Mapped[str] = mapped_column(
        CHAR(36), primary_key=True, default=lambda: str(uuid4())
    )

    email: Mapped[str] = mapped_column(
        String(255), unique=True, nullable=False
    )

    password_hash: Mapped[str] = mapped_column(
        String(255), nullable=False
    )

    role: Mapped[str] = mapped_column(
        Enum("admin", "reviewer"), nullable=False
    )

    full_name: Mapped[str | None] = mapped_column(
        String(255), nullable=True
    )

    organization: Mapped[str | None] = mapped_column(
        String(255), nullable=True
    )

    plan: Mapped[str] = mapped_column(
        String(50), default="Team Pro", server_default="Team Pro", nullable=False
    )

    monthly_rewrite_credits_used: Mapped[int] = mapped_column(
        Integer, default=0, server_default="0", nullable=False
    )

    created_at: Mapped[datetime] = mapped_column(
        DateTime, server_default=func.now()
    )
