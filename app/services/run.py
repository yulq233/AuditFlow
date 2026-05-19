from __future__ import annotations

import asyncio
import uuid
from dataclasses import dataclass, field
from datetime import datetime, timezone

from app.errors import AppError, ErrorCode


@dataclass
class RunState:
    run_id: str
    task_id: str
    status: str
    progress: int = 0
    current_step: str | None = None
    started_at: str | None = None
    finished_at: str | None = None
    error: str | None = None
    _cancel_event: asyncio.Event = field(default_factory=asyncio.Event)


_runs: dict[str, RunState] = {}
_run_queue: asyncio.Queue[RunState] = asyncio.Queue()


def _utcnow() -> str:
    return datetime.now(timezone.utc).isoformat()


async def create_run(task_id: str, run_mode: str, options: dict | None) -> RunState:
    run_id = uuid.uuid4().hex[:16]
    state = RunState(
        run_id=run_id,
        task_id=task_id,
        status="queued",
        current_step="等待处理",
    )
    _runs[run_id] = state
    await _run_queue.put(state)
    return state


async def get_run(run_id: str) -> RunState:
    state = _runs.get(run_id)
    if state is None:
        raise AppError(ErrorCode.RUN_NOT_FOUND, f"运行 {run_id} 不存在", 404, {"run_id": run_id})
    return state


async def cancel_run(run_id: str) -> RunState:
    state = await get_run(run_id)
    if state.status in ("completed", "failed", "cancelled"):
        raise AppError(
            ErrorCode.TASK_STATUS_INVALID,
            f"运行 {run_id} 当前状态 {state.status}，无法取消",
            409, {"run_id": run_id, "current_status": state.status},
        )
    state._cancel_event.set()
    state.status = "cancelled"
    state.finished_at = _utcnow()
    return state


async def update_run_status(run_id: str, status: str, progress: int = 0, current_step: str | None = None):
    state = await get_run(run_id)
    state.status = status
    state.progress = progress
    if current_step:
        state.current_step = current_step
    if status in ("completed", "failed"):
        state.finished_at = _utcnow()
    if status == "preprocessing" and state.started_at is None:
        state.started_at = _utcnow()


async def is_cancelled(run_id: str) -> bool:
    state = _runs.get(run_id)
    return state._cancel_event.is_set() if state else False


async def run_worker() -> None:
    """
    Background worker consuming the run queue.
    MVP: simulates pipeline steps. Real AI logic will be wired in Plan B/C.
    """
    while True:
        run_state = await _run_queue.get()
        try:
            run_state.status = "preprocessing"
            run_state.started_at = _utcnow()
            run_state.current_step = "文件预处理"

            steps = [
                ("preprocessing", 10, "文件预处理"),
                ("extracting", 30, "凭证和附件识别"),
                ("matching", 50, "凭证与单据匹配"),
                ("validating", 65, "规则校验"),
                ("analyzing", 80, "AI风险分析"),
                ("generating_workpaper", 95, "底稿生成"),
            ]

            for status, progress, step_name in steps:
                if run_state._cancel_event.is_set():
                    break
                await asyncio.sleep(0.5)
                run_state.status = status
                run_state.progress = progress
                run_state.current_step = step_name

            if not run_state._cancel_event.is_set():
                run_state.status = "completed"
                run_state.progress = 100
                run_state.current_step = "完成"
                run_state.finished_at = _utcnow()

        except Exception as e:
            run_state.status = "failed"
            run_state.error = str(e)
            run_state.finished_at = _utcnow()
        finally:
            _run_queue.task_done()
