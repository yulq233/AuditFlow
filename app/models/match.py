from __future__ import annotations

from sqlalchemy import String, Integer, Float, Text
from sqlalchemy.orm import Mapped, mapped_column

from app.database import Base
from app.models.task import _new_id, _utcnow


class VoucherDocumentMatch(Base):
    __tablename__ = "voucher_document_match"

    id: Mapped[str] = mapped_column(String(32), primary_key=True, default=_new_id)
    task_id: Mapped[str] = mapped_column(String(32), index=True)
    voucher_extraction_id: Mapped[str | None] = mapped_column(String(32), nullable=True)
    voucher_instance_id: Mapped[str | None] = mapped_column(String(32), index=True, nullable=True)
    voucher_line_id: Mapped[str | None] = mapped_column(String(32), index=True, nullable=True)
    voucher_entry_index: Mapped[int | None] = mapped_column(Integer, nullable=True)
    document_instance_id: Mapped[str | None] = mapped_column(String(32), nullable=True)
    match_type: Mapped[str] = mapped_column(String(30))
    allocation_amount: Mapped[float | None] = mapped_column(Float)
    currency: Mapped[str | None] = mapped_column(String(10))
    match_score: Mapped[float | None] = mapped_column(Float)
    match_basis_json: Mapped[str | None] = mapped_column(Text)
    status: Mapped[str] = mapped_column(String(30), default="auto")
    created_at: Mapped[str] = mapped_column(String(50), default=_utcnow)
