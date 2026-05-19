from __future__ import annotations

from fastapi import APIRouter, Depends
from sqlalchemy.ext.asyncio import AsyncSession

from app.database import get_db
from app.schemas.common import ApiResponse
from app.schemas.run import RunCreateRequest, RunStatusResponse, RunListItemResponse
from app.services import run as run_service
from app.services import task as task_service

router = APIRouter()


@router.get("/tasks/{task_id}/runs")
async def list_runs(task_id: str, db: AsyncSession = Depends(get_db)):
    await task_service.get_task(db, task_id)
    runs = await run_service.list_task_runs(db, task_id)
    return ApiResponse.ok({
        "items": [
            RunListItemResponse(
                task_id=r.task_id,
                run_id=r.id,
                status=r.status,
                progress=r.progress,
                current_step=r.current_step,
                started_at=r.started_at,
                finished_at=r.finished_at,
                error=r.error,
            )
            for r in runs
        ],
        "total": len(runs),
    })


@router.post("/tasks/{task_id}/runs", status_code=201)
async def create_run(
    task_id: str,
    req: RunCreateRequest,
    db: AsyncSession = Depends(get_db),
):
    await task_service.get_task(db, task_id)

    state = await run_service.create_run(db, task_id, req.run_mode, req.options)
    return ApiResponse.ok({
        "task_id": task_id,
        "run_id": state.id,
        "status": state.status,
    })


@router.get("/tasks/{task_id}/runs/{run_id}")
async def get_run_status(
    task_id: str,
    run_id: str,
    db: AsyncSession = Depends(get_db),
):
    await task_service.get_task(db, task_id)
    state = await run_service.get_task_run(db, task_id, run_id)
    return ApiResponse.ok(RunStatusResponse(
        task_id=state.task_id,
        run_id=state.id,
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
    state = await run_service.cancel_run(db, task_id, run_id)
    return ApiResponse.ok({
        "task_id": task_id,
        "run_id": state.id,
        "status": state.status,
    })
