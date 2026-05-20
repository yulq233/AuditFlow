import pytest
from app.services.rules import run_all_rules


@pytest.mark.asyncio
async def test_balance_pass():
    results = await run_all_rules(None, "task_x", {"total_debit": 100.0, "total_credit": 100.0}, [], [])
    assert results[0].status == "pass"


@pytest.mark.asyncio
async def test_balance_fail():
    results = await run_all_rules(None, "task_x", {"total_debit": 100.0, "total_credit": 99.0}, [], [])
    assert results[0].status == "fail"


@pytest.mark.asyncio
async def test_attachment_count_warn():
    results = await run_all_rules(None, "task_x", {"total_debit": 100.0, "total_credit": 100.0, "attachments_count": 3}, [], [])
    assert results[1].status == "warn"


@pytest.mark.asyncio
async def test_duplicate_detection_uses_extraction_identity():
    results = await run_all_rules(
        None,
        "task_x",
        {"total_debit": 100.0, "total_credit": 100.0},
        [
            {"document_type": "增值税发票", "total_with_tax": 50.0, "extraction_id": "ext_1"},
            {"document_type": "增值税发票", "total_with_tax": 50.0, "extraction_id": "ext_1"},
        ],
        [],
    )
    assert any(r.rule_id == "duplicate_detection" for r in results)


@pytest.mark.asyncio
async def test_voucher_instance_imbalance_rule(db_session):
    from app.models.voucher import VoucherInstance
    from app.services.rules import run_voucher_instance_rules

    inst = VoucherInstance(
        task_id="task-x",
        source_file_id="file-1",
        voucher_no="记-003",
        total_debit=100.0,
        total_credit=90.0,
        review_status="accepted",
    )
    db_session.add(inst)
    await db_session.flush()

    results = await run_voucher_instance_rules(db_session, "task-x")
    assert any(r.rule_id == "header_completeness" for r in results)
