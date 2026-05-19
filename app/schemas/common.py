from __future__ import annotations

from datetime import datetime, timezone
from typing import Any, Generic, TypeVar
import uuid

from pydantic import BaseModel, Field


T = TypeVar("T")


class ApiError(BaseModel):
    code: str
    message: str
    details: dict[str, Any] | None = None


class ApiResponse(BaseModel, Generic[T]):
    success: bool
    data: T | None = None
    error: ApiError | None = None
    request_id: str = Field(default_factory=lambda: uuid.uuid4().hex[:12])
    timestamp: str = Field(
        default_factory=lambda: datetime.now(timezone.utc).isoformat()
    )

    @classmethod
    def ok(cls, data: T, request_id: str = "") -> "ApiResponse[T]":
        return cls(success=True, data=data, error=None, request_id=request_id or uuid.uuid4().hex[:12])

    @classmethod
    def fail(cls, code: str, message: str, details: dict | None = None, request_id: str = "") -> "ApiResponse":
        return cls(
            success=False,
            data=None,
            error=ApiError(code=code, message=message, details=details),
            request_id=request_id or uuid.uuid4().hex[:12],
        )


class PaginatedResponse(BaseModel, Generic[T]):
    items: list[T]
    page: int
    page_size: int
    total: int
