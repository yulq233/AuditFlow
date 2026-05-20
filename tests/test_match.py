import json
import pytest

from app.services.match import _extract_amount, _extract_date


def test_extract_amount_vat_invoice():
    assert _extract_amount({"total_with_tax": 113.0}, "增值税发票") == 113.0


def test_extract_amount_bank_receipt():
    assert _extract_amount({"amount": 50000.0}, "银行电子回单") == 50000.0


def test_extract_date_vat_invoice():
    assert _extract_date({"issue_date": "2026-05-18"}, "增值税发票") == "2026-05-18"


def test_extract_date_bank_receipt():
    assert _extract_date({"transaction_date": "2026-05-18 10:23:45"}, "银行电子回单") == "2026-05-18"


@pytest.mark.asyncio
async def test_match_voucher_lines_to_documents(db_session):
    from app.models.document_instance import DocumentInstance
    from app.models.extraction import Extraction
    from app.models.voucher import VoucherInstance, VoucherLine
    from app.services.match import match_voucher_lines_to_documents

    voucher = VoucherInstance(
        task_id="task-match-lines",
        source_file_id="voucher-file",
        voucher_no="记-001",
        voucher_date="2026-05-20",
        total_debit=100.0,
        total_credit=100.0,
        review_status="accepted",
    )
    db_session.add(voucher)
    await db_session.flush()

    line = VoucherLine(
        task_id="task-match-lines",
        voucher_instance_id=voucher.id,
        line_no=1,
        summary="报销住宿费",
        debit_amount=100.0,
        credit_amount=0.0,
        review_status="accepted",
    )
    db_session.add(line)

    doc = DocumentInstance(
        task_id="task-match-lines",
        file_id="attachment-file",
        document_type="住宿费发票",
        instance_index=1,
        page_start=1,
        page_end=1,
        split_basis="single",
    )
    db_session.add(doc)
    await db_session.flush()

    extraction = Extraction(
        task_id="task-match-lines",
        file_id="attachment-file",
        instance_id=doc.id,
        document_type="住宿费发票",
        schema_version="1.0.0",
        schema_hash="sha256:test",
        model_version="mock",
        prompt_version="extract",
        extracted_json='{"total_with_tax":100,"issue_date":"2026-05-20","document_type":"住宿费发票"}',
        confidence_json="{}",
        needs_review=0,
    )
    db_session.add(extraction)
    await db_session.flush()

    matches = await match_voucher_lines_to_documents(db_session, "task-match-lines", [(doc, extraction)])

    assert len(matches) == 1
    assert matches[0].voucher_line_id == line.id
    assert matches[0].voucher_instance_id == voucher.id
    assert matches[0].document_instance_id == doc.id
    assert matches[0].match_type == "full"
