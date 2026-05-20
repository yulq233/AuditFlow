from __future__ import annotations

from pydantic import BaseModel, Field


class VoucherLineResponse(BaseModel):
    id: str
    voucher_instance_id: str
    line_no: int
    summary: str | None
    account_code: str | None
    account_name: str | None
    debit_amount: float | None
    credit_amount: float | None
    counterparty: str | None
    department: str | None = None
    project: str | None = None
    confidence: float | None
    review_status: str
    evidence_refs: list[dict] = Field(default_factory=list)


class VoucherInstanceResponse(BaseModel):
    id: str
    task_id: str
    source_file_id: str
    voucher_no: str | None
    voucher_date: str | None
    accounting_period: str | None = None
    summary: str | None
    total_debit: float | None
    total_credit: float | None
    currency: str | None
    page_start: int | None
    page_end: int | None
    region: dict | None = None
    confidence: float | None
    review_status: str
    raw_text: str | None = None
    model_version: str | None = None
    prompt_version: str | None = None
    schema_version: str | None = None
    lines: list[VoucherLineResponse] = Field(default_factory=list)


class VoucherListResponse(BaseModel):
    items: list[VoucherInstanceResponse]
    total: int
