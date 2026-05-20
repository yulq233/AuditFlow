from __future__ import annotations

import json

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.models.voucher import VoucherInstance, VoucherLine


def _as_float(value) -> float | None:
    if value in (None, ""):
        return None
    try:
        return float(value)
    except (TypeError, ValueError):
        return None


async def list_task_voucher_instances(db: AsyncSession, task_id: str) -> list[tuple[VoucherInstance, list[VoucherLine]]]:
    inst_result = await db.execute(
        select(VoucherInstance).where(VoucherInstance.task_id == task_id).order_by(VoucherInstance.created_at)
    )
    instances = list(inst_result.scalars().all())
    if not instances:
        return []

    line_result = await db.execute(
        select(VoucherLine)
        .where(VoucherLine.task_id == task_id)
        .order_by(VoucherLine.voucher_instance_id, VoucherLine.line_no)
    )
    lines_by_instance: dict[str, list[VoucherLine]] = {}
    for line in line_result.scalars().all():
        lines_by_instance.setdefault(line.voucher_instance_id, []).append(line)

    return [(inst, lines_by_instance.get(inst.id, [])) for inst in instances]


async def create_voucher_from_extraction(
    db: AsyncSession,
    *,
    task_id: str,
    source_file_id: str,
    extracted: dict,
    page_start: int | None = None,
    page_end: int | None = None,
    raw_text: str | None = None,
    model_version: str | None = None,
    prompt_version: str | None = None,
    schema_version: str | None = None,
) -> VoucherInstance:
    needs_review = extracted.get("needs_review", False)
    instance = VoucherInstance(
        task_id=task_id,
        source_file_id=source_file_id,
        voucher_no=extracted.get("voucher_number") or extracted.get("voucher_no"),
        voucher_date=extracted.get("date") or extracted.get("voucher_date"),
        accounting_period=extracted.get("accounting_period"),
        summary=extracted.get("summary"),
        total_debit=_as_float(extracted.get("total_debit")),
        total_credit=_as_float(extracted.get("total_credit")),
        currency=extracted.get("currency") or "CNY",
        page_start=page_start,
        page_end=page_end,
        confidence=_as_float(extracted.get("confidence")),
        review_status="pending" if needs_review else "accepted",
        raw_text=raw_text,
        model_version=model_version,
        prompt_version=prompt_version,
        schema_version=schema_version,
    )
    db.add(instance)
    await db.flush()

    entries = extracted.get("entries", [])
    for idx, entry in enumerate(entries, start=1):
        aux = entry.get("auxiliary_accounting") or {}
        line = VoucherLine(
            task_id=task_id,
            voucher_instance_id=instance.id,
            line_no=int(entry.get("line_no") or idx),
            summary=entry.get("summary"),
            account_code=entry.get("account_code"),
            account_name=entry.get("account_name"),
            debit_amount=_as_float(entry.get("debit_amount")),
            credit_amount=_as_float(entry.get("credit_amount")),
            counterparty=entry.get("counterparty"),
            department=entry.get("department") or aux.get("department"),
            project=entry.get("project") or aux.get("project"),
            confidence=_as_float(entry.get("confidence")),
            review_status="pending" if entry.get("needs_review") else "accepted",
        )
        db.add(line)
    await db.flush()
    return instance


async def get_extraction(db: AsyncSession, extraction_id: str) -> "Extraction":
    from app.models.extraction import Extraction
    result = await db.execute(select(Extraction).where(Extraction.id == extraction_id))
    return result.scalar_one()
