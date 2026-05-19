from __future__ import annotations

from fastapi import APIRouter, Depends
from sqlalchemy.ext.asyncio import AsyncSession

from app.database import get_db
from app.schemas.common import ApiResponse
from app.schemas.run import RunCreateRequest, RunStatusResponse
from app.services import run as run_service
from app.services import task as task_service

router = APIRouter()


@router.post("/tasks/{task_id}/runs", status_code=201)
async def create_run(
    task_id: str,
    req: RunCreateRequest,
    db: AsyncSession = Depends(get_db),
):
    await task_service.get_task(db, task_id)
    await task_service.update_task_status(db, task_id, "running")

    state = await run_service.create_run(task_id, req.run_mode, req.options)
    return ApiResponse.ok({
        "task_id": task_id,
        "run_id": state.run_id,
        "status": state.status,
    })


@router.get("/tasks/{task_id}/runs/{run_id}")
async def get_run_status(
    task_id: str,
    run_id: str,
    db: AsyncSession = Depends(get_db),
):
    await task_service.get_task(db, task_id)
    state = await run_service.get_run(run_id)
    return ApiResponse.ok(RunStatusResponse(
        task_id=state.task_id,
        run_id=state.run_id,
        status=state.status,
        progress=state.progress,
        current_step=state.current_step,
        started_at=state.started_at,
        finished_at=state.finished_at,
        error=state.error,
    ))


@router.post("/tasks/{task_id}/runs/{run_id}/cancel")
async def cancel_run(
    task_id: str,
    run_id: str,
    db: AsyncSession = Depends(get_db),
):
    await task_service.get_task(db, task_id)
    state = await run_service.cancel_run(run_id)
    return ApiResponse.ok({
        "task_id": task_id,
        "run_id": state.run_id,
        "status": state.status,
    })
