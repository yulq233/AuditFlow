import pytest
from app.models.voucher import VoucherInstance, VoucherLine
from app.services.output_md import generate_markdown_workpaper


@pytest.mark.asyncio
async def test_workpaper_includes_voucher_traceability(db_session):
    from app.models.task import Task
    from app.models.task import _new_id

    task_id = _new_id()
    task = Task(id=task_id, project_name="test", entity_name="测试公司", status="completed")
    db_session.add(task)
    await db_session.flush()

    inst = VoucherInstance(
        task_id=task_id,
        source_file_id="file-1",
        voucher_no="记-004",
        voucher_date="2026-05-20",
        total_debit=100.0,
        total_credit=100.0,
        review_status="accepted",
    )
    db_session.add(inst)
    await db_session.flush()
    db_session.add(VoucherLine(
        task_id=task_id,
        voucher_instance_id=inst.id,
        line_no=1,
        account_name="管理费用",
        debit_amount=100.0,
        credit_amount=0.0,
        review_status="accepted",
    ))
    await db_session.flush()

    md = await generate_markdown_workpaper(db_session, task_id)

    assert "记-004" in md
    assert "管理费用" in md
    assert "凭证实例" in md
