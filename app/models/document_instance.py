from __future__ import annotations

from sqlalchemy import String, Integer, Float, Text
from sqlalchemy.orm import Mapped, mapped_column

from app.database import Base
from app.models.task import _new_id, _utcnow


class DocumentInstance(Base):
    __tablename__ = "document_instance"

    id: Mapped[str] = mapped_column(String(32), primary_key=True, default=_new_id)
    task_id: Mapped[str] = mapped_column(String(32), index=True)
    file_id: Mapped[str] = mapped_column(String(32))
    document_type: Mapped[str] = mapped_column(String(100))
    instance_index: Mapped[int] = mapped_column(Integer)
    page_start: Mapped[int | None] = mapped_column(Integer)
    page_end: Mapped[int | None] = mapped_column(Integer)
    region_json: Mapped[str | None] = mapped_column(Text)
    split_basis: Mapped[str | None] = mapped_column(Text)
    split_confidence: Mapped[float | None] = mapped_column(Float)
    created_at: Mapped[str] = mapped_column(String(50), default=_utcnow)
