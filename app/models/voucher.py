from __future__ import annotations

from sqlalchemy import Float, Integer, String, Text
from sqlalchemy.orm import Mapped, mapped_column

from app.database import Base
from app.models.task import _new_id, _utcnow


class VoucherInstance(Base):
    __tablename__ = "voucher_instance"

    id: Mapped[str] = mapped_column(String(32), primary_key=True, default=_new_id)
    task_id: Mapped[str] = mapped_column(String(32), index=True)
    source_file_id: Mapped[str] = mapped_column(String(32), index=True)
    voucher_no: Mapped[str | None] = mapped_column(String(100))
    voucher_date: Mapped[str | None] = mapped_column(String(50))
    accounting_period: Mapped[str | None] = mapped_column(String(50))
    summary: Mapped[str | None] = mapped_column(Text)
    total_debit: Mapped[float | None] = mapped_column(Float)
    total_credit: Mapped[float | None] = mapped_column(Float)
    currency: Mapped[str | None] = mapped_column(String(20))
    page_start: Mapped[int | None] = mapped_column(Integer)
    page_end: Mapped[int | None] = mapped_column(Integer)
    region_json: Mapped[str | None] = mapped_column(Text)
    confidence: Mapped[float | None] = mapped_column(Float)
    review_status: Mapped[str] = mapped_column(String(30), default="pending")
    raw_text: Mapped[str | None] = mapped_column(Text)
    model_version: Mapped[str | None] = mapped_column(String(100))
    prompt_version: Mapped[str | None] = mapped_column(String(50))
    schema_version: Mapped[str | None] = mapped_column(String(50))
    created_at: Mapped[str] = mapped_column(String(50), default=_utcnow)
    updated_at: Mapped[str] = mapped_column(String(50), default=_utcnow)


class VoucherLine(Base):
    __tablename__ = "voucher_line"

    id: Mapped[str] = mapped_column(String(32), primary_key=True, default=_new_id)
    task_id: Mapped[str] = mapped_column(String(32), index=True)
    voucher_instance_id: Mapped[str] = mapped_column(String(32), index=True)
    line_no: Mapped[int] = mapped_column(Integer)
    summary: Mapped[str | None] = mapped_column(Text)
    account_code: Mapped[str | None] = mapped_column(String(100))
    account_name: Mapped[str | None] = mapped_column(String(200))
    debit_amount: Mapped[float | None] = mapped_column(Float)
    credit_amount: Mapped[float | None] = mapped_column(Float)
    counterparty: Mapped[str | None] = mapped_column(String(300))
    department: Mapped[str | None] = mapped_column(String(200))
    project: Mapped[str | None] = mapped_column(String(200))
    confidence: Mapped[float | None] = mapped_column(Float)
    review_status: Mapped[str] = mapped_column(String(30), default="pending")
    evidence_refs_json: Mapped[str | None] = mapped_column(Text)
    created_at: Mapped[str] = mapped_column(String(50), default=_utcnow)
