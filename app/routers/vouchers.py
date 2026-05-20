from __future__ import annotations

import json

from fastapi import APIRouter, Depends
from sqlalchemy.ext.asyncio import AsyncSession

from app.database import get_db
from app.schemas.common import ApiResponse
from app.schemas.voucher import VoucherInstanceResponse, VoucherLineResponse, VoucherListResponse
from app.services import task as task_service
from app.services import voucher as voucher_service

router = APIRouter()


@router.get("/tasks/{task_id}/vouchers")
async def list_task_vouchers(task_id: str, db: AsyncSession = Depends(get_db)):
    await task_service.get_task(db, task_id)
    rows = await voucher_service.list_task_voucher_instances(db, task_id)
    items = []
    for inst, lines in rows:
        items.append(VoucherInstanceResponse(
            id=inst.id,
            task_id=inst.task_id,
            source_file_id=inst.source_file_id,
            voucher_no=inst.voucher_no,
            voucher_date=inst.voucher_date,
            accounting_period=inst.accounting_period,
            summary=inst.summary,
            total_debit=inst.total_debit,
            total_credit=inst.total_credit,
            currency=inst.currency,
            page_start=inst.page_start,
            page_end=inst.page_end,
            region=json.loads(inst.region_json) if inst.region_json else None,
            confidence=inst.confidence,
            review_status=inst.review_status,
            raw_text=inst.raw_text,
            model_version=inst.model_version,
            prompt_version=inst.prompt_version,
            schema_version=inst.schema_version,
            lines=[
                VoucherLineResponse(
                    id=line.id,
                    voucher_instance_id=line.voucher_instance_id,
                    line_no=line.line_no,
                    summary=line.summary,
                    account_code=line.account_code,
                    account_name=line.account_name,
                    debit_amount=line.debit_amount,
                    credit_amount=line.credit_amount,
                    counterparty=line.counterparty,
                    department=line.department,
                    project=line.project,
                    confidence=line.confidence,
                    review_status=line.review_status,
                    evidence_refs=json.loads(line.evidence_refs_json) if line.evidence_refs_json else [],
                )
                for line in lines
            ],
        ))
    return ApiResponse.ok(VoucherListResponse(items=items, total=len(items)))
