from __future__ import annotations

import json

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.models.task import Task
from app.models.extraction import Extraction
from app.models.match import VoucherDocumentMatch
from app.models.analysis import Analysis
from app.models.review import ReviewRecord

WORKPAPER_TEMPLATE = """# 抽凭工作底稿

## 一、抽凭基本信息

| 项目 | 内容 |
|------|------|
| 抽凭编号 | {sample_no} |
| 被审计单位 | {entity_name} |
| 期间 | {period} |
| 项目名称 | {project_name} |
| 生成时间 | {generated_at} |

## 二、记账凭证信息

{voucher_section}

## 三、附件识别明细

{attachments_section}

## 四、凭证与单据匹配关系

{match_section}

## 五、自动核对结果

{rules_section}

## 六、AI风险分析

{risk_section}

## 七、人工复核记录

{review_section}

## 八、未解决事项

{unresolved_section}
"""


async def generate_markdown_workpaper(
    db: AsyncSession,
    task_id: str,
) -> str:
    """Generate Markdown workpaper for a task."""
    from datetime import datetime, timezone

    task = (await db.execute(select(Task).where(Task.id == task_id))).scalar_one()

    # Voucher data
    voucher_ext = (await db.execute(
        select(Extraction).where(Extraction.task_id == task_id, Extraction.document_type == "记账凭证")
    )).scalar_one_or_none()

    voucher_text = ""
    if voucher_ext:
        v = json.loads(voucher_ext.extracted_json or "{}")
        voucher_text = f"```json\n{json.dumps(v, ensure_ascii=False, indent=2)}\n```"

    # Attachments
    att_exts = (await db.execute(
        select(Extraction).where(Extraction.task_id == task_id, Extraction.document_type != "记账凭证")
    )).scalars().all()

    att_lines = []
    for ext in att_exts:
        data = json.loads(ext.extracted_json or "{}")
        conf = json.loads(ext.confidence_json or "{}")
        att_lines.append(f"- **{ext.document_type}** (ID: {ext.instance_id})")
        att_lines.append(f"  - 校验状态: {ext.validation_status or 'pending'}")
        att_lines.append(f"  - 置信度: {json.dumps(conf, ensure_ascii=False)}")
        att_lines.append("")

    # Matches
    matches = (await db.execute(
        select(VoucherDocumentMatch).where(VoucherDocumentMatch.task_id == task_id)
    )).scalars().all()

    match_lines = []
    for m in matches:
        match_lines.append(
            f"| {m.voucher_entry_index} | {m.document_instance_id} | {m.match_type} | "
            f"{m.allocation_amount} | {m.match_score} | {m.status} |"
        )
    match_table = "| 凭证行 | 单据实例 | 匹配类型 | 金额 | 匹配分 | 状态 |\n|---|---|---|---|---|---|\n" + "\n".join(match_lines)

    # Rules + Risk
    analysis = (await db.execute(
        select(Analysis).where(Analysis.task_id == task_id)
    )).scalar_one_or_none()

    rules_text = ""
    risk_text = ""
    if analysis:
        rules = json.loads(analysis.rule_results_json or "[]")
        rules_text = "\n".join(
            f"- [{r['status']}] [{r['severity']}] {r['rule_name']}: {r['finding']}"
            for r in rules
        )
        risk = json.loads(analysis.ai_risk_json or "{}")
        risk_text = f"**风险等级:** {risk.get('overall_risk_level', 'N/A')}\n\n"
        for f in risk.get("risk_findings", []):
            risk_text += f"- [{f['risk_level']}] {f['risk_type']}: {f['description']}\n"

    # Reviews
    reviews = (await db.execute(
        select(ReviewRecord).where(ReviewRecord.task_id == task_id)
    )).scalars().all()

    review_text = "\n".join(
        f"- [{r.review_status}] {r.target_type}/{r.target_id}: "
        f"{r.old_value} → {r.new_value} ({r.reviewer}: {r.review_comment or ''})"
        for r in reviews
    )

    return WORKPAPER_TEMPLATE.format(
        sample_no=task.sample_no or "-",
        entity_name=task.entity_name or "-",
        period=task.period or "-",
        project_name=task.project_name or "-",
        generated_at=datetime.now(timezone.utc).isoformat(),
        voucher_section=voucher_text or "无",
        attachments_section="\n".join(att_lines) or "无",
        match_section=match_table or "无",
        rules_section=rules_text or "无",
        risk_section=risk_text or "无",
        review_section=review_text or "无",
        unresolved_section="无",
    )
