from __future__ import annotations

from pydantic import BaseModel


class RunCreateRequest(BaseModel):
    run_mode: str = "full"
    options: dict | None = None


class RunStatusResponse(BaseModel):
    task_id: str
    run_id: str
    status: str
    progress: int = 0
    current_step: str | None = None
    started_at: str | None = None
    finished_at: str | None = None
    error: str | None = None


class RunListItemResponse(BaseModel):
    task_id: str
    run_id: str
    status: str
    progress: int = 0
    current_step: str | None = None
    started_at: str | None = None
    finished_at: str | None = None
    error: str | None = None
