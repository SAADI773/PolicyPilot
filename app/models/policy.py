
from datetime import date, datetime
from uuid import uuid4

from sqlalchemy import CHAR, String, Date, Boolean, DateTime, func
from sqlalchemy.orm import Mapped, mapped_column

from app.database import Base


class Policy(Base):
    __tablename__ = "policies"

    id: Mapped[str] = mapped_column(
        CHAR(36), primary_key=True, default=lambda: str(uuid4())
    )

    name: Mapped[str] = mapped_column(
        String(255), nullable=False
    )

    category: Mapped[str | None] = mapped_column(
        String(100), nullable=True
    )

    version: Mapped[str] = mapped_column(
        String(20), default="1.0", nullable=False
    )

    effective_date: Mapped[date | None] = mapped_column(
        Date, nullable=True
    )

    is_active: Mapped[bool] = mapped_column(
        Boolean, default=True, nullable=False
    )

    created_at: Mapped[datetime] = mapped_column(
        DateTime, server_default=func.now()
    )
