from __future__ import annotations

from fastapi import APIRouter, Depends, Query
from sqlalchemy.ext.asyncio import AsyncSession

from app.database import get_db
from app.schemas.common import ApiResponse
from app.schemas.task import TaskCreateRequest, TaskResponse, TaskListResponse
from app.services import task as task_service

router = APIRouter(prefix="/tasks", tags=["tasks"])


@router.post("", status_code=201)
async def create_task(req: TaskCreateRequest, db: AsyncSession = Depends(get_db)):
    task = await task_service.create_task(
        db, req.project_name, req.entity_name, req.period,
        req.sample_no, req.callback_url, req.metadata,
    )
    return ApiResponse.ok(
        {"task_id": task.id, "status": task.status}
    )


@router.get("/{task_id}")
async def get_task(task_id: str, db: AsyncSession = Depends(get_db)):
    task = await task_service.get_task(db, task_id)
    return ApiResponse.ok(TaskResponse(
        id=task.id,
        project_name=task.project_name,
        entity_name=task.entity_name,
        period=task.period,
        sample_no=task.sample_no,
        status=task.status,
        callback_url=task.callback_url,
        metadata_json=task.metadata_json,
        created_at=task.created_at,
        updated_at=task.updated_at,
    ))


@router.get("")
async def list_tasks(
    page: int = Query(1, ge=1),
    page_size: int = Query(20, ge=1, le=100),
    db: AsyncSession = Depends(get_db),
):
    items, total = await task_service.list_tasks(db, page, page_size)
    return ApiResponse.ok(TaskListResponse(
        items=[
            TaskResponse(
                id=t.id, project_name=t.project_name, entity_name=t.entity_name,
                period=t.period, sample_no=t.sample_no, status=t.status,
                callback_url=t.callback_url, metadata_json=t.metadata_json,
                created_at=t.created_at, updated_at=t.updated_at,
            )
            for t in items
        ],
        page=page, page_size=page_size, total=total,
    ))


@router.delete("/{task_id}")
async def delete_task(task_id: str, db: AsyncSession = Depends(get_db)):
    task = await task_service.delete_task(db, task_id)
    return ApiResponse.ok({"task_id": task.id, "deleted_at": task.deleted_at})
