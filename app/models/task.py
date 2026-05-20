from __future__ import annotations

import uuid
from datetime import datetime, timezone

from sqlalchemy import String, Text
from sqlalchemy.orm import Mapped, mapped_column

from app.database import Base


def _new_id() -> str:
    return uuid.uuid4().hex[:16]


def _utcnow() -> str:
    return datetime.now(timezone.utc).isoformat()


class Task(Base):
    __tablename__ = "task"

    id: Mapped[str] = mapped_column(String(32), primary_key=True, default=_new_id)
    project_name: Mapped[str | None] = mapped_column(String(200))
    entity_name: Mapped[str | None] = mapped_column(String(200))
    period: Mapped[str | None] = mapped_column(String(50))
    sample_no: Mapped[str | None] = mapped_column(String(100))
    status: Mapped[str] = mapped_column(String(30), default="created")
    callback_url: Mapped[str | None] = mapped_column(String(500))
    metadata_json: Mapped[str | None] = mapped_column(Text)
    created_at: Mapped[str] = mapped_column(String(50), default=_utcnow)
    updated_at: Mapped[str] = mapped_column(String(50), default=_utcnow, onupdate=_utcnow)
    deleted_at: Mapped[str | None] = mapped_column(String(50), nullable=True, default=None)
