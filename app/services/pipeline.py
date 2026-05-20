from __future__ import annotations

import json
import logging
from collections.abc import Awaitable, Callable

from sqlalchemy.ext.asyncio import AsyncSession

from app.models.file import File as FileModel
from app.services.classify import classify_attachment
from app.services.split import split_into_instances
from app.services.extract import extract_document_instance
from app.services.validate import validate_extraction
from app.services.evidence import save_field_evidence
from app.services import storage as storage_service

logger = logging.getLogger("auditflow.pipeline")

ProgressCallback = Callable[[str, int | None], Awaitable[None]]


async def process_attachment(
    db: AsyncSession,
    task_id: str,
    file_model: FileModel,
    on_progress: ProgressCallback | None = None,
) -> list[dict]:
    """
    Full pipeline for a single attachment file:
    classify -> split -> extract -> validate -> evidence.
    Calls on_progress(step_name, progress_pct) for intermediate status updates.
    Returns list of extraction result summaries.
    """
    # 1. Preprocessing
    abs_path = storage_service.get_abs_path(file_model.file_path)
    from app.services.preprocess import preprocess_file

    page_images = await preprocess_file(task_id, str(abs_path), file_model.mime_type)
    logger.info(f"Preprocessed {file_model.file_name}: {len(page_images)} page(s)")

    # 2. Classification
    if on_progress:
        await on_progress(f"正在分类: {file_model.file_name}", None)
    classification = await classify_attachment(db, file_model, page_images)
    document_type = classification["document_type"]
    document_shape = classification["document_shape"]

    # 3. Split into instances
    if on_progress:
        await on_progress(f"正在拆分: {file_model.file_name}", None)
    instances = await split_into_instances(
        db, task_id, file_model, document_shape, page_images,
    )

    # Update instance document types from classification
    for inst in instances:
        if not inst.document_type:
            inst.document_type = document_type

    # 4-6. Extract + Validate + Evidence for each instance
    results = []
    total_instances = len(instances)
    for idx, instance in enumerate(instances):
        if on_progress:
            await on_progress(f"正在提取: {instance.document_type or document_type} ({idx + 1}/{total_instances})", None)
        extraction = await extract_document_instance(
            db, task_id, file_model.id, instance, page_images,
            instance.document_type or document_type,
        )

        is_valid, errors = await validate_extraction(db, extraction)

        extracted = json.loads(extraction.extracted_json or "{}")
        evidence_refs = extracted.get("evidence_refs", []) if isinstance(extracted, dict) else []

        evidence_records = await save_field_evidence(
            db, task_id, extraction, evidence_refs,
        )

        results.append({
            "file_id": file_model.id,
            "instance_id": instance.id,
            "document_type": instance.document_type or document_type,
            "extraction_id": extraction.id,
            "is_valid": is_valid,
            "errors": errors,
            "evidence_count": len(evidence_records),
            "needs_review": extraction.needs_review == 1,
        })

    return results


async def process_voucher(
    db: AsyncSession,
    task_id: str,
    file_model: FileModel,
    on_progress: ProgressCallback | None = None,
) -> dict | None:
    """
    Process a voucher file as accounting voucher input and save VoucherInstance/VoucherLine records.
    """
    try:
        from app.services.voucher import create_voucher_from_extraction, get_extraction
        from app.services.preprocess import preprocess_file

        abs_path = storage_service.get_abs_path(file_model.file_path)
        page_images = await preprocess_file(task_id, str(abs_path), file_model.mime_type)
        document_shape = "single_document" if len(page_images) <= 1 else "multi_document_same_type"

        if on_progress:
            await on_progress(f"正在拆分凭证: {file_model.file_name}", None)
        instances = await split_into_instances(
            db, task_id, file_model, document_shape, page_images,
        )

        for instance in instances:
            instance.document_type = "记账凭证"

        created = []
        total_instances = len(instances)
        for idx, instance in enumerate(instances):
            if on_progress:
                await on_progress(f"正在识别凭证: {file_model.file_name} ({idx + 1}/{total_instances})", None)
            extraction = await extract_document_instance(
                db, task_id, file_model.id, instance, page_images, "记账凭证",
            )
            await validate_extraction(db, extraction)
            extracted = json.loads(extraction.extracted_json or "{}")
            evidence_refs = extracted.get("evidence_refs", []) if isinstance(extracted, dict) else []
            await save_field_evidence(db, task_id, extraction, evidence_refs)

            fresh_extraction = await get_extraction(db, extraction.id)
            inst = await create_voucher_from_extraction(
                db,
                task_id=task_id,
                source_file_id=file_model.id,
                extracted=extracted,
                page_start=instance.page_start,
                page_end=instance.page_end,
                raw_text=fresh_extraction.extracted_json,
                model_version=fresh_extraction.model_version,
                prompt_version=fresh_extraction.prompt_version,
                schema_version=fresh_extraction.schema_version,
            )
            created.append({"voucher_instance_id": inst.id, "line_count": len(extracted.get("entries") or [])})

        return {"file_id": file_model.id, "voucher_instances": created}
    except Exception as e:
        logger.exception(f"Voucher processing failed: {e}")
        return None
