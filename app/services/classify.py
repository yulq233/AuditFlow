from __future__ import annotations

import logging

from sqlalchemy.ext.asyncio import AsyncSession

from app.ai.client import get_client
from app.ai.prompts import CLASSIFY_SYSTEM, CLASSIFY_SCHEMA
from app.models.file import File

logger = logging.getLogger("auditflow.classify")


async def classify_attachment(
    db: AsyncSession,
    file_model: File,
    page_images: list[bytes],
) -> dict:
    """
    Classify an attachment file's document type and shape.
    Returns: {"document_type": str, "document_shape": str, "confidence": float, "reason": str}
    """
    client = get_client()

    user_msg = f"请判断文件 {file_model.file_name} 的附件类型和单据形态。"
    if len(page_images) > 1:
        user_msg += f" 该文件有 {len(page_images)} 页。"

    response = await client.generate(
        system_prompt=CLASSIFY_SYSTEM,
        user_message=user_msg,
        json_schema=CLASSIFY_SCHEMA,
        images=page_images[:3],
    )

    if response.structured_output:
        result = response.structured_output
    else:
        result = {"document_type": "其他", "document_shape": "single_document", "confidence": 0.0}

    result.setdefault("reason", "")
    logger.info(
        f"Classified {file_model.file_name}: {result['document_type']} "
        f"({result['document_shape']}), confidence={result.get('confidence', 0)}"
    )
    return result
