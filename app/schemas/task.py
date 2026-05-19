from __future__ import annotations

from pydantic import BaseModel


class TaskCreateRequest(BaseModel):
    project_name: str | None = None
    entity_name: str | None = None
    period: str | None = None
    sample_no: str | None = None
    callback_url: str | None = None
    metadata: dict | None = None


class TaskResponse(BaseModel):
    id: str
    project_name: str | None
    entity_name: str | None
    period: str | None
    sample_no: str | None
    status: str
    callback_url: str | None
    metadata_json: str | None
    created_at: str
    updated_at: str


class TaskListResponse(BaseModel):
    items: list[TaskResponse]
    page: int
    page_size: int
    total: int
