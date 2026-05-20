from __future__ import annotations

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.models.voucher import VoucherInstance, VoucherLine


async def list_task_voucher_instances(db: AsyncSession, task_id: str) -> list[tuple[VoucherInstance, list[VoucherLine]]]:
    inst_result = await db.execute(
        select(VoucherInstance).where(VoucherInstance.task_id == task_id).order_by(VoucherInstance.created_at)
    )
    instances = list(inst_result.scalars().all())
    if not instances:
        return []

    line_result = await db.execute(
        select(VoucherLine)
        .where(VoucherLine.task_id == task_id)
        .order_by(VoucherLine.voucher_instance_id, VoucherLine.line_no)
    )
    lines_by_instance: dict[str, list[VoucherLine]] = {}
    for line in line_result.scalars().all():
        lines_by_instance.setdefault(line.voucher_instance_id, []).append(line)

    return [(inst, lines_by_instance.get(inst.id, [])) for inst in instances]
