from __future__ import annotations

import json
import logging

from sqlalchemy.ext.asyncio import AsyncSession

from app.ai.client import get_client
from app.ai.prompts import EXTRACT_SYSTEM
from app.ai.schemas import DOCUMENT_SCHEMAS
from app.models.extraction import Extraction
from app.models.document_instance import DocumentInstance

logger = logging.getLogger("auditflow.extract")


def _normalize_confidence(confidence: dict) -> dict[str, float]:
    """Normalize confidence values to floats. AI may return nested dicts like {'score': 0.9}."""
    result: dict[str, float] = {}
    for k, v in confidence.items():
        if isinstance(v, (int, float)):
            result[k] = float(v)
        elif isinstance(v, dict):
            result[k] = float(v.get("score", v.get("confidence", v.get("overall", 0.5))))
        else:
            result[k] = 0.5
    return result


async def extract_document_instance(
    db: AsyncSession,
    task_id: str,
    file_id: str,
    instance: DocumentInstance,
    page_images: list[bytes],
    document_type: str,
) -> Extraction:
    """
    Extract structured data from a single document instance using AI.
    """
    pydantic_model = DOCUMENT_SCHEMAS.get(document_type)
    if pydantic_model is None:
        json_schema = {"type": "object", "properties": {}, "additionalProperties": True}
    else:
        json_schema = pydantic_model.model_json_schema()

    pages_range = f"第 {instance.page_start}-{instance.page_end} 页" if instance.page_start else ""
    user_msg = f"请提取 {document_type} 的结构化信息。{pages_range}"

    start = max(0, (instance.page_start or 1) - 1)
    end = min(len(page_images), instance.page_end or len(page_images))
    relevant_images = page_images[start:end] if page_images else []

    client = get_client()
    response = await client.generate(
        system_prompt=EXTRACT_SYSTEM,
        user_message=user_msg,
        json_schema=json_schema,
        images=relevant_images[:5],
    )

    extracted_data = response.structured_output or {}
    confidence = {}
    evidence_refs = []

    if "extracted_data" in extracted_data:
        confidence = extracted_data.get("confidence", {})
        evidence_refs = extracted_data.get("evidence_refs", [])
        extracted_data = extracted_data["extracted_data"]

    # Normalize confidence values to floats (AI may return nested dicts)
    confidence = _normalize_confidence(confidence)

    if not confidence and pydantic_model:
        field_names = list(pydantic_model.model_fields.keys())
        confidence = {
            f: 0.9 if f in extracted_data else 0.0
            for f in field_names
        }

    needs_review = any(
        v < 0.7 for v in confidence.values()
    ) if confidence else False

    extraction = Extraction(
        task_id=task_id,
        file_id=file_id,
        instance_id=instance.id,
        document_type=document_type,
        schema_name=pydantic_model.__name__ if pydantic_model else None,
        extracted_json=json.dumps(extracted_data, ensure_ascii=False),
        confidence_json=json.dumps(confidence, ensure_ascii=False),
        needs_review=1 if needs_review else 0,
        validation_status="pending",
    )
    db.add(extraction)
    await db.flush()

    avg_conf = sum(confidence.values()) / len(confidence) if confidence else 0
    logger.info(
        f"Extracted {document_type} instance {instance.id}: "
        f"{len(extracted_data)} fields, confidence avg={avg_conf:.2f}"
    )
    return extraction
