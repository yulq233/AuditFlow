from __future__ import annotations

import pytest

from app.models.document_instance import DocumentInstance
from app.models.extraction import Extraction
from app.models.file import File


@pytest.mark.asyncio
async def test_process_voucher_uses_accounting_voucher_type(monkeypatch, db_session, tmp_path):
    from app.services import pipeline

    voucher_path = tmp_path / "voucher.png"
    voucher_path.write_bytes(b"fake image")

    file_model = File(
        task_id="task-voucher",
        role="voucher",
        file_name="voucher.png",
        file_path=str(voucher_path),
        file_hash="sha256:test",
        mime_type="image/png",
        source_type="local_upload",
    )
    db_session.add(file_model)
    await db_session.flush()

    async def fake_preprocess_file(task_id, file_path, mime_type):
        return [b"page-1"]

    async def fake_split_into_instances(db, task_id, file_model_arg, document_shape, page_images):
        assert document_shape == "single_document"
        instance = DocumentInstance(
            task_id=task_id,
            file_id=file_model_arg.id,
            document_type="记账凭证",
            instance_index=1,
            page_start=1,
            page_end=1,
            split_basis="voucher_file",
        )
        db.add(instance)
        await db.flush()
        return [instance]

    async def fake_extract_document_instance(db, task_id, file_id, instance, page_images, document_type):
        assert document_type == "记账凭证"
        extraction = Extraction(
            task_id=task_id,
            file_id=file_id,
            instance_id=instance.id,
            document_type="记账凭证",
            schema_version="1.0.0",
            schema_hash="sha256:test",
            model_version="mock",
            prompt_version="extract",
            extracted_json=(
                '{"voucher_number":"记-001","date":"2026-05-20",'
                '"total_debit":100,"total_credit":100,'
                '"entries":[{"line_no":1,"summary":"报销","debit_amount":100,"credit_amount":0}]}'
            ),
            confidence_json="{}",
            needs_review=0,
        )
        db.add(extraction)
        await db.flush()
        return extraction

    async def fake_validate_extraction(db, extraction):
        return True, []

    async def fake_save_field_evidence(db, task_id, extraction, evidence_refs):
        return []

    monkeypatch.setattr("app.services.preprocess.preprocess_file", fake_preprocess_file)
    monkeypatch.setattr(pipeline, "split_into_instances", fake_split_into_instances)
    monkeypatch.setattr(pipeline, "extract_document_instance", fake_extract_document_instance)
    monkeypatch.setattr(pipeline, "validate_extraction", fake_validate_extraction)
    monkeypatch.setattr(pipeline, "save_field_evidence", fake_save_field_evidence)
    monkeypatch.setattr(pipeline.storage_service, "get_abs_path", lambda file_path: voucher_path)

    result = await pipeline.process_voucher(db_session, "task-voucher", file_model)

    assert result["file_id"] == file_model.id
    assert len(result["voucher_instances"]) == 1
    assert result["voucher_instances"][0]["line_count"] == 1
