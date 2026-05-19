from __future__ import annotations

from sqlalchemy import String, Integer, Float, Text
from sqlalchemy.orm import Mapped, mapped_column

from app.database import Base
from app.models.task import _new_id, _utcnow


class File(Base):
    __tablename__ = "file"

    id: Mapped[str] = mapped_column(String(32), primary_key=True, default=_new_id)
    task_id: Mapped[str] = mapped_column(String(32), index=True)
    role: Mapped[str] = mapped_column(String(20))
    file_name: Mapped[str] = mapped_column(String(500))
    file_path: Mapped[str] = mapped_column(String(1000))
    file_hash: Mapped[str] = mapped_column(String(128))
    mime_type: Mapped[str | None] = mapped_column(String(100))
    page_count: Mapped[int | None] = mapped_column(Integer)
    source_type: Mapped[str | None] = mapped_column(String(50))
    uploader: Mapped[str | None] = mapped_column(String(100))
    metadata_json: Mapped[str | None] = mapped_column(Text)
    evidence_reliability_score: Mapped[float | None] = mapped_column(Float)
    evidence_reliability_basis_json: Mapped[str | None] = mapped_column(Text)
    created_at: Mapped[str] = mapped_column(String(50), default=_utcnow)
