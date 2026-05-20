from __future__ import annotations

import json

from sqlalchemy import select, func
from sqlalchemy.ext.asyncio import AsyncSession

from app.errors import AppError, ErrorCode
from app.models.task import Task


async def create_task(
    db: AsyncSession,
    project_name: str | None,
    entity_name: str | None,
    period: str | None,
    sample_no: str | None,
    callback_url: str | None,
    metadata: dict | None,
) -> Task:
    task = Task(
        project_name=project_name,
        entity_name=entity_name,
        period=period,
        sample_no=sample_no,
        callback_url=callback_url,
        metadata_json=json.dumps(metadata, ensure_ascii=False) if metadata else None,
    )
    db.add(task)
    await db.flush()
    return task


async def get_task(db: AsyncSession, task_id: str) -> Task:
    stmt = select(Task).where(Task.id == task_id)
    result = await db.execute(stmt)
    task = result.scalar_one_or_none()
    if task is None:
        raise AppError(ErrorCode.TASK_NOT_FOUND, f"任务 {task_id} 不存在", 404, {"task_id": task_id})
    return task


async def list_tasks(
    db: AsyncSession, page: int = 1, page_size: int = 20
) -> tuple[list[Task], int]:
    count_q = select(func.count(Task.id)).where(Task.deleted_at.is_(None))
    total = (await db.execute(count_q)).scalar() or 0

    stmt = (
        select(Task)
        .where(Task.deleted_at.is_(None))
        .order_by(Task.created_at.desc())
        .offset((page - 1) * page_size)
        .limit(page_size)
    )
    result = await db.execute(stmt)
    items = list(result.scalars().all())

    return items, total


async def delete_task(db: AsyncSession, task_id: str) -> Task:
    task = await get_task(db, task_id)
    if task.deleted_at is not None:
        raise AppError(ErrorCode.TASK_NOT_FOUND, f"任务 {task_id} 已删除", 404, {"task_id": task_id})
    from datetime import datetime, timezone
    task.deleted_at = datetime.now(timezone.utc).isoformat()
    await db.flush()
    return task


async def update_task_status(db: AsyncSession, task_id: str, status: str) -> Task:
    task = await get_task(db, task_id)
    task.status = status
    await db.flush()
    return task
