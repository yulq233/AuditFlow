from __future__ import annotations

import json
import logging

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.errors import AppError, ErrorCode
from app.models.extraction import Extraction
from app.models.evidence import FieldEvidence
from app.models.review import ReviewRecord
from app.models.match import VoucherDocumentMatch

logger = logging.getLogger("auditflow.review")


async def generate_review_queue(
    db: AsyncSession,
    task_id: str,
) -> list[dict]:
    """Generate all items needing human review. Returns summary list."""
    items: list[dict] = []

    # 1. Low-confidence fields
    evidence_q = select(FieldEvidence).where(
        FieldEvidence.task_id == task_id,
        FieldEvidence.confidence < 0.85,
    )
    result = await db.execute(evidence_q)
    for ev in result.scalars():
        items.append({
            "target_type": "field",
            "target_id": ev.id,
            "field_path": ev.field_path,
            "current_value": ev.field_value,
            "confidence": ev.confidence,
            "reason": f"低置信度字段 (置信度={ev.confidence})",
        })

    # 2. Low-confidence extractions
    ext_q = select(Extraction).where(
        Extraction.task_id == task_id,
        Extraction.needs_review == 1,
    )
    result = await db.execute(ext_q)
    for ext in result.scalars():
        items.append({
            "target_type": "extraction",
            "target_id": ext.id,
            "document_type": ext.document_type,
            "reason": "提取结果需要复核",
        })

    # 3. Unmatched entries
    match_q = select(VoucherDocumentMatch).where(
        VoucherDocumentMatch.task_id == task_id,
        VoucherDocumentMatch.match_type == "unmatched",
    )
    result = await db.execute(match_q)
    for m in result.scalars():
        items.append({
            "target_type": "match",
            "target_id": m.id,
            "voucher_entry_index": m.voucher_entry_index,
            "reason": "凭证行未匹配到单据实例",
            "amount": m.allocation_amount,
        })

    # 4. Voucher instances needing review
    from app.models.voucher import VoucherInstance, VoucherLine

    vi_q = select(VoucherInstance).where(
        VoucherInstance.task_id == task_id,
        VoucherInstance.review_status == "pending",
    )
    result = await db.execute(vi_q)
    for vi in result.scalars():
        items.append({
            "target_type": "voucher_instance",
            "target_id": vi.id,
            "field_path": "voucher_no",
            "current_value": vi.voucher_no or "",
            "reason": "凭证实例待复核",
        })

    # 5. Voucher lines needing review
    vl_q = select(VoucherLine).where(
        VoucherLine.task_id == task_id,
        VoucherLine.review_status == "pending",
    )
    result = await db.execute(vl_q)
    for vl in result.scalars():
        items.append({
            "target_type": "voucher_line",
            "target_id": vl.id,
            "field_path": "debit_amount",
            "current_value": str(vl.debit_amount),
            "reason": f"凭证分录行待复核 (行号 {vl.line_no})",
        })

    return items


async def submit_review(
    db: AsyncSession,
    task_id: str,
    target_type: str,
    target_id: str,
    field_path: str | None,
    old_value: str | None,
    new_value: str,
    review_status: str,
    reviewer: str,
    review_comment: str | None,
) -> ReviewRecord:
    """Submit a human review record."""
    allowed_targets = {"field", "extraction", "match", "voucher_instance", "voucher_line"}
    allowed_statuses = {"approved", "rejected", "corrected", "reviewed"}
    if target_type not in allowed_targets:
        raise AppError(
            ErrorCode.VALIDATION_ERROR,
            "复核目标类型无效",
            400,
            {"target_type": target_type},
        )
    if review_status not in allowed_statuses:
        raise AppError(
            ErrorCode.VALIDATION_ERROR,
            "复核状态无效",
            400,
            {"review_status": review_status},
        )

    from app.models.voucher import VoucherInstance, VoucherLine

    model_by_target = {
        "field": FieldEvidence,
        "extraction": Extraction,
        "match": VoucherDocumentMatch,
        "voucher_instance": VoucherInstance,
        "voucher_line": VoucherLine,
    }
    model = model_by_target[target_type]
    target = (
        await db.execute(select(model).where(model.id == target_id, model.task_id == task_id))
    ).scalar_one_or_none()
    if target is None:
        raise AppError(
            ErrorCode.RESOURCE_NOT_FOUND,
            "复核目标不存在",
            404,
            {"task_id": task_id, "target_type": target_type, "target_id": target_id},
        )

    record = ReviewRecord(
        task_id=task_id,
        target_type=target_type,
        target_id=target_id,
        field_path=field_path,
        old_value=old_value,
        new_value=new_value,
        review_status=review_status,
        reviewer=reviewer,
        review_comment=review_comment,
    )
    db.add(record)
    await db.flush()
    return record
