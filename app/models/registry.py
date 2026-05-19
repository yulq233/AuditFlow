from __future__ import annotations

from sqlalchemy import String, Text
from sqlalchemy.orm import Mapped, mapped_column

from app.database import Base
from app.models.task import _new_id, _utcnow


class SchemaRegistry(Base):
    __tablename__ = "schema_registry"

    id: Mapped[str] = mapped_column(String(32), primary_key=True, default=_new_id)
    schema_name: Mapped[str] = mapped_column(String(100))
    schema_version: Mapped[str] = mapped_column(String(50))
    schema_hash: Mapped[str] = mapped_column(String(128))
    schema_json: Mapped[str] = mapped_column(Text)
    created_at: Mapped[str] = mapped_column(String(50), default=_utcnow)


class PromptRegistry(Base):
    __tablename__ = "prompt_registry"

    id: Mapped[str] = mapped_column(String(32), primary_key=True, default=_new_id)
    prompt_name: Mapped[str] = mapped_column(String(100))
    prompt_version: Mapped[str] = mapped_column(String(50))
    prompt_text: Mapped[str] = mapped_column(Text)
    model_version: Mapped[str | None] = mapped_column(String(100))
    created_at: Mapped[str] = mapped_column(String(50), default=_utcnow)
