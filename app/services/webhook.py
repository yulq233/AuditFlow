from __future__ import annotations

import hashlib
import hmac
import json
import logging

import httpx
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.models.task import Task

logger = logging.getLogger("auditflow.webhook")


async def send_webhook(
    db: AsyncSession,
    task_id: str,
    event: str,
    status: str,
    run_id: str | None = None,
) -> None:
    """Send webhook callback to task's callback_url."""
    task = (await db.execute(
        select(Task).where(Task.id == task_id)
    )).scalar_one_or_none()

    if not task or not task.callback_url:
        return

    from datetime import datetime, timezone
    from app.config import settings

    payload = {
        "event": event,
        "task_id": task_id,
        "run_id": run_id,
        "status": status,
        "result_url": f"/api/v1/tasks/{task_id}/result",
        "occurred_at": datetime.now(timezone.utc).isoformat(),
    }

    body = json.dumps(payload, ensure_ascii=False)
    signature = hmac.new(
        settings.api_key.encode(), body.encode(), hashlib.sha256
    ).hexdigest()

    max_retries = 3
    for attempt in range(max_retries):
        try:
            async with httpx.AsyncClient(timeout=30) as client:
                resp = await client.post(
                    task.callback_url,
                    content=body,
                    headers={
                        "Content-Type": "application/json",
                        "X-AuditFlow-Signature": signature,
                    },
                )
                if resp.status_code < 500:
                    logger.info(f"Webhook sent: {event} -> {task.callback_url}")
                    return
        except Exception as e:
            logger.warning(f"Webhook attempt {attempt+1}/{max_retries} failed: {e}")
            if attempt < max_retries - 1:
                import asyncio
                await asyncio.sleep(2 ** attempt)

    logger.error(f"Webhook failed after {max_retries} attempts: {event}")
