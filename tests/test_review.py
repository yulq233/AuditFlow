import pytest
from app.models.evidence import FieldEvidence
from app.services.review import submit_review


@pytest.mark.asyncio
async def test_submit_review(db_session):
    evidence = FieldEvidence(
        task_id="task_x",
        extraction_id="ext_1",
        file_id="file_1",
        instance_id="inst_1",
        field_path="amount",
        field_value="5000",
        confidence=0.5,
    )
    db_session.add(evidence)
    await db_session.flush()

    record = await submit_review(
        db_session, "task_x", "field", evidence.id,
        "amount", "5000", "50000", "reviewed", "auditor_a", "已核对",
    )
    assert record.review_status == "reviewed"
    assert record.old_value == "5000"
    assert record.new_value == "50000"


@pytest.mark.asyncio
async def test_voucher_review_items_appear(db_session):
    from app.models.voucher import VoucherInstance, VoucherLine
    from app.services.review import generate_review_queue

    inst = VoucherInstance(
        task_id="task-x",
        source_file_id="file-1",
        voucher_no=None,
        voucher_date=None,
        review_status="pending",
    )
    db_session.add(inst)
    await db_session.flush()
    line = VoucherLine(
        task_id="task-x",
        voucher_instance_id=inst.id,
        line_no=1,
        debit_amount=100.0,
        credit_amount=0.0,
        review_status="pending",
    )
    db_session.add(line)
    await db_session.flush()

    items = await generate_review_queue(db_session, "task-x")
    assert any(item["target_type"] == "voucher_instance" for item in items)
    assert any(item["target_type"] == "voucher_line" for item in items)
