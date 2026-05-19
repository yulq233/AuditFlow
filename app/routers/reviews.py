from __future__ import annotations

from fastapi import APIRouter, Depends
from pydantic import BaseModel
from sqlalchemy.ext.asyncio import AsyncSession

from app.database import get_db
from app.schemas.common import ApiResponse
from app.services.review import generate_review_queue, submit_review

router = APIRouter(tags=["reviews"])


class ReviewSubmitRequest(BaseModel):
    target_type: str
    target_id: str
    field_path: str | None = None
    old_value: str | None = None
    new_value: str
    review_status: str
    reviewer: str
    review_comment: str | None = None


@router.get("/tasks/{task_id}/review-items")
async def get_review_items(task_id: str, db: AsyncSession = Depends(get_db)):
    items = await generate_review_queue(db, task_id)
    return ApiResponse.ok({"items": items, "total": len(items)})


@router.post("/tasks/{task_id}/reviews", status_code=201)
async def submit_task_review(
    task_id: str,
    req: ReviewSubmitRequest,
    db: AsyncSession = Depends(get_db),
):
    record = await submit_review(
        db, task_id, req.target_type, req.target_id,
        req.field_path, req.old_value, req.new_value,
        req.review_status, req.reviewer, req.review_comment,
    )
    return ApiResponse.ok({
        "review_id": record.id,
        "task_id": task_id,
        "review_status": record.review_status,
    })
