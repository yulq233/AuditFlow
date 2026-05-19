from __future__ import annotations

import uuid
import logging

from starlette.middleware.base import BaseHTTPMiddleware, RequestResponseEndpoint
from starlette.requests import Request
from starlette.responses import JSONResponse, Response

from app.config import settings
from app.errors import AppError

logger = logging.getLogger("auditflow")


class RequestIdMiddleware(BaseHTTPMiddleware):
    async def dispatch(self, request: Request, call_next: RequestResponseEndpoint) -> Response:
        request_id = request.headers.get("X-Request-Id") or uuid.uuid4().hex[:12]
        request.state.request_id = request_id
        response = await call_next(request)
        response.headers["X-Request-Id"] = request_id
        return response


class AuthMiddleware(BaseHTTPMiddleware):
    async def dispatch(self, request: Request, call_next: RequestResponseEndpoint) -> Response:
        if request.url.path in ("/health", "/favicon.ico"):
            return await call_next(request)

        auth_header = request.headers.get("Authorization", "")
        if not auth_header.startswith("Bearer "):
            return JSONResponse(
                status_code=401,
                content={
                    "success": False,
                    "data": None,
                    "error": {"code": "UNAUTHORIZED", "message": "缺少认证令牌", "details": None},
                    "request_id": getattr(request.state, "request_id", ""),
                    "timestamp": "",
                },
            )

        token = auth_header[7:]
        if token != settings.api_key:
            return JSONResponse(
                status_code=401,
                content={
                    "success": False,
                    "data": None,
                    "error": {"code": "UNAUTHORIZED", "message": "无效的 API Key", "details": None},
                    "request_id": getattr(request.state, "request_id", ""),
                    "timestamp": "",
                },
            )

        return await call_next(request)


class ErrorHandlerMiddleware(BaseHTTPMiddleware):
    async def dispatch(self, request: Request, call_next: RequestResponseEndpoint) -> Response:
        from datetime import datetime, timezone

        try:
            response = await call_next(request)
            return response
        except AppError as e:
            return JSONResponse(
                status_code=e.status_code,
                content={
                    "success": False,
                    "data": None,
                    "error": {"code": e.code, "message": e.message, "details": e.details},
                    "request_id": getattr(request.state, "request_id", ""),
                    "timestamp": datetime.now(timezone.utc).isoformat(),
                },
            )
        except Exception:
            logger.exception("Unhandled exception")
            return JSONResponse(
                status_code=500,
                content={
                    "success": False,
                    "data": None,
                    "error": {"code": "INTERNAL_ERROR", "message": "服务内部错误", "details": None},
                    "request_id": getattr(request.state, "request_id", ""),
                    "timestamp": datetime.now(timezone.utc).isoformat(),
                },
            )
