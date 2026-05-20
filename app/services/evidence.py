from __future__ import annotations

import json
import logging

from sqlalchemy.ext.asyncio import AsyncSession

from app.models.evidence import FieldEvidence
from app.models.extraction import Extraction

logger = logging.getLogger("auditflow.evidence")


def _to_float_confidence(value) -> float | None:
    """Normalize a confidence value to float. AI may return nested dicts."""
    if value is None:
        return None
    if isinstance(value, (int, float)):
        return float(value)
    if isinstance(value, dict):
        return float(value.get("score", value.get("confidence", value.get("overall", 0.5))))
    return None


async def save_field_evidence(
    db: AsyncSession,
    task_id: str,
    extraction: Extraction,
    evidence_refs: list[dict],
) -> list[FieldEvidence]:
    """
    Save field-level evidence from extraction's evidence_refs.
    Also auto-generates evidence for all extracted fields without explicit refs.
    """
    records: list[FieldEvidence] = []

    extracted = json.loads(extraction.extracted_json or "{}")
    confidence = json.loads(extraction.confidence_json or "{}")

    # Save explicit evidence_refs from AI response
    for ref in evidence_refs:
        field_name = ref.get("field", "")
        field_val = extracted.get(field_name)
        record = FieldEvidence(
            task_id=task_id,
            extraction_id=extraction.id,
            file_id=extraction.file_id,
            instance_id=extraction.instance_id,
            field_path=field_name,
            field_value=json.dumps(field_val, ensure_ascii=False) if not isinstance(field_val, str) else field_val,
            confidence=_to_float_confidence(confidence.get(field_name)),
            page_no=ref.get("page"),
            region_json=json.dumps(ref.get("region")) if ref.get("region") else None,
            source_text=ref.get("source_text"),
            model_version=extraction.model_version,
            prompt_version=extraction.prompt_version,
            schema_version=extraction.schema_version,
        )
        db.add(record)
        records.append(record)

    # Also generate evidence for fields without explicit refs
    existing_fields = {r.field_path for r in records}
    for field_name, value in extracted.items():
        if field_name not in existing_fields and field_name in confidence:
            record = FieldEvidence(
                task_id=task_id,
                extraction_id=extraction.id,
                file_id=extraction.file_id,
                instance_id=extraction.instance_id,
                field_path=field_name,
                field_value=json.dumps(value, ensure_ascii=False) if not isinstance(value, str) else value,
                confidence=_to_float_confidence(confidence.get(field_name)),
                page_no=None,
                source_text=None,
                model_version=extraction.model_version,
                prompt_version=extraction.prompt_version,
                schema_version=extraction.schema_version,
            )
            db.add(record)
            records.append(record)

    await db.flush()
    logger.info(f"Saved {len(records)} field evidence records for extraction {extraction.id}")
    return records
