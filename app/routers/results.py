from __future__ import annotations

from fastapi import APIRouter, Depends, Query
from sqlalchemy.ext.asyncio import AsyncSession

from app.database import get_db
from app.schemas.common import ApiResponse
from app.services.task import get_task

router = APIRouter(tags=["results"])


@router.get("/tasks/{task_id}/result")
async def get_task_result(task_id: str, db: AsyncSession = Depends(get_db)):
    """Get full structured result for a task."""
    task = await get_task(db, task_id)
    return ApiResponse.ok({
        "task_id": task.id,
        "status": task.status,
        "message": "请使用子端点获取详细结果: /document-instances, /matches, /rule-results, /risk-analysis, /field-evidence",
    })


@router.get("/tasks/{task_id}/document-instances")
async def get_document_instances(
    task_id: str,
    file_id: str | None = None,
    document_type: str | None = None,
    db: AsyncSession = Depends(get_db),
):
    await get_task(db, task_id)
    from sqlalchemy import select
    from app.models.document_instance import DocumentInstance

    q = select(DocumentInstance).where(DocumentInstance.task_id == task_id)
    if file_id:
        q = q.where(DocumentInstance.file_id == file_id)
    if document_type:
        q = q.where(DocumentInstance.document_type == document_type)

    result = await db.execute(q)
    items = [{"id": i.id, "file_id": i.file_id, "document_type": i.document_type, "page_start": i.page_start, "page_end": i.page_end, "split_basis": i.split_basis} for i in result.scalars()]
    return ApiResponse.ok({"items": items, "total": len(items)})


@router.get("/tasks/{task_id}/matches")
async def get_matches(task_id: str, db: AsyncSession = Depends(get_db)):
    await get_task(db, task_id)
    from sqlalchemy import select
    from app.models.match import VoucherDocumentMatch

    result = await db.execute(select(VoucherDocumentMatch).where(VoucherDocumentMatch.task_id == task_id))
    items = [{"id": m.id, "voucher_entry_index": m.voucher_entry_index, "document_instance_id": m.document_instance_id, "match_type": m.match_type, "allocation_amount": m.allocation_amount, "match_score": m.match_score} for m in result.scalars()]
    return ApiResponse.ok({"items": items, "total": len(items)})


@router.get("/tasks/{task_id}/rule-results")
async def get_rule_results(task_id: str, db: AsyncSession = Depends(get_db)):
    await get_task(db, task_id)
    from sqlalchemy import select
    from app.models.analysis import Analysis
    import json

    result = await db.execute(select(Analysis).where(Analysis.task_id == task_id))
    analysis = result.scalar_one_or_none()
    rules = json.loads(analysis.rule_results_json) if analysis and analysis.rule_results_json else []
    return ApiResponse.ok({"items": rules, "total": len(rules)})


@router.get("/tasks/{task_id}/risk-analysis")
async def get_risk_analysis(task_id: str, db: AsyncSession = Depends(get_db)):
    await get_task(db, task_id)
    from sqlalchemy import select
    from app.models.analysis import Analysis
    import json

    result = await db.execute(select(Analysis).where(Analysis.task_id == task_id))
    analysis = result.scalar_one_or_none()
    risk = json.loads(analysis.ai_risk_json) if analysis and analysis.ai_risk_json else {}
    return ApiResponse.ok(risk)


@router.get("/tasks/{task_id}/field-evidence")
async def get_field_evidence(
    task_id: str,
    file_id: str | None = None,
    instance_id: str | None = None,
    confidence_lt: float | None = None,
    db: AsyncSession = Depends(get_db),
):
    await get_task(db, task_id)
    from sqlalchemy import select
    from app.models.evidence import FieldEvidence

    q = select(FieldEvidence).where(FieldEvidence.task_id == task_id)
    if file_id:
        q = q.where(FieldEvidence.file_id == file_id)
    if instance_id:
        q = q.where(FieldEvidence.instance_id == instance_id)
    if confidence_lt is not None:
        q = q.where(FieldEvidence.confidence < confidence_lt)

    result = await db.execute(q)
    items = [{"id": e.id, "field_path": e.field_path, "field_value": e.field_value, "confidence": e.confidence, "page_no": e.page_no, "source_text": e.source_text} for e in result.scalars()]
    return ApiResponse.ok({"items": items, "total": len(items)})
