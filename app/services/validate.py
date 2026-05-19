from __future__ import annotations

import json
import logging

from pydantic import ValidationError
from sqlalchemy.ext.asyncio import AsyncSession

from app.ai.schemas import DOCUMENT_SCHEMAS
from app.models.extraction import Extraction

logger = logging.getLogger("auditflow.validate")


async def validate_extraction(
    db: AsyncSession,
    extraction: Extraction,
) -> tuple[bool, list[str]]:
    """
    Validate extracted JSON against the Pydantic schema.
    Returns (is_valid, list_of_errors).
    On failure, marks extraction for review.
    """
    pydantic_model = DOCUMENT_SCHEMAS.get(extraction.document_type)
    if pydantic_model is None:
        extraction.validation_status = "skipped"
        extraction.validation_errors_json = json.dumps(["未知文档类型，跳过校验"])
        await db.flush()
        return True, []

    try:
        data = json.loads(extraction.extracted_json or "{}")
        pydantic_model.model_validate(data)
        extraction.validation_status = "passed"
        extraction.validation_errors_json = None
        await db.flush()
        return True, []
    except ValidationError as e:
        errors = [str(err) for err in e.errors()]
        extraction.validation_status = "failed"
        extraction.validation_errors_json = json.dumps(errors, ensure_ascii=False)
        extraction.needs_review = 1
        await db.flush()
        logger.warning(f"Validation failed for {extraction.id}: {len(errors)} errors")
        return False, errors
    except json.JSONDecodeError as e:
        extraction.validation_status = "failed"
        extraction.validation_errors_json = json.dumps([f"JSON解析失败: {e}"])
        extraction.needs_review = 1
        await db.flush()
        return False, [str(e)]
