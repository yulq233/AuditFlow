from __future__ import annotations

import json

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.errors import AppError, ErrorCode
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


def _loads_json(value: str | None, default):
    if not value:
        return default
    try:
        return json.loads(value)
    except json.JSONDecodeError:
        return default


async def generate_markdown_workpaper(
    db: AsyncSession,
    task_id: str,
) -> str:
    """Generate Markdown workpaper for a task."""
    from datetime import datetime, timezone

    task = (await db.execute(select(Task).where(Task.id == task_id))).scalar_one_or_none()
    if task is None:
        raise AppError(ErrorCode.TASK_NOT_FOUND, f"任务 {task_id} 不存在", 404, {"task_id": task_id})

    # Voucher data
    voucher_ext = (await db.execute(
        select(Extraction).where(Extraction.task_id == task_id, Extraction.document_type == "记账凭证")
    )).scalar_one_or_none()

    # Voucher data - prefer VoucherInstance/VoucherLine tables, fallback to raw extraction
    from app.models.voucher import VoucherInstance, VoucherLine
    vi_list = (await db.execute(
        select(VoucherInstance).where(VoucherInstance.task_id == task_id)
    )).scalars().all()

    vl_list = (await db.execute(
        select(VoucherLine).where(VoucherLine.task_id == task_id)
    )).scalars().all()

    voucher_text = ""
    if vi_list:
        for vi in vi_list:
            voucher_text += f"### 凭证实例 {vi.voucher_no or vi.id}\n"
            voucher_text += f"- 来源文件 ID: {vi.source_file_id}\n"
            voucher_text += f"- 凭证实例 ID: {vi.id}\n"
            voucher_text += f"- 页码范围: {vi.page_start or '无'} - {vi.page_end or '无'}\n"
            voucher_text += f"- 模型版本: {vi.model_version or '无'}\n"
            voucher_text += f"- 提示词版本: {vi.prompt_version or '无'}\n"
            voucher_text += f"- Schema 版本: {vi.schema_version or '无'}\n"
            voucher_text += f"- 凭证日期: {vi.voucher_date or '无'}\n"
            voucher_text += f"- 借方合计: {vi.total_debit or 0}\n"
            voucher_text += f"- 贷方合计: {vi.total_credit or 0}\n"
            voucher_text += f"- 复核状态: {vi.review_status}\n\n"

            vi_lines = [vl for vl in vl_list if vl.voucher_instance_id == vi.id]
            if vi_lines:
                voucher_text += "| 行号 | 摘要 | 科目编码 | 科目名称 | 借方金额 | 贷方金额 | 交易对方 |\n"
                voucher_text += "| --- | --- | --- | --- | --- | --- | --- |\n"
                for vl in vi_lines:
                    voucher_text += (
                        f"| {vl.line_no} | {vl.summary or ''} | {vl.account_code or ''} | "
                        f"{vl.account_name or ''} | {vl.debit_amount or 0} | {vl.credit_amount or 0} | "
                        f"{vl.counterparty or ''} |\n"
                    )
                voucher_text += "\n"
    elif voucher_ext:
        v = _loads_json(voucher_ext.extracted_json, {})
        voucher_text = f"```json\n{json.dumps(v, ensure_ascii=False, indent=2)}\n```"

    # Attachments
    att_exts = (await db.execute(
        select(Extraction).where(Extraction.task_id == task_id, Extraction.document_type != "记账凭证")
    )).scalars().all()

    att_lines = []
    for ext in att_exts:
        conf = _loads_json(ext.confidence_json, {})
        att_lines.append(f"- **{ext.document_type}** (ID: {ext.instance_id})")
        att_lines.append(f"  - 校验状态: {ext.validation_status or '待校验'}")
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
        rules = _loads_json(analysis.rule_results_json, [])
        rules_text = "\n".join(
            f"- [{r.get('status', '无')}] [{r.get('severity', '无')}] {r.get('rule_name', '无')}: {r.get('finding', '无')}"
            for r in rules
        )
        risk = _loads_json(analysis.ai_risk_json, {})
        risk_text = f"**风险等级:** {risk.get('overall_risk_level', '未知')}\n\n"
        for f in risk.get("risk_findings", []):
            risk_text += f"- [{f.get('risk_level', '无')}] {f.get('risk_type', '无')}: {f.get('description', '无')}\n"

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
        sample_no=task.sample_no or "无",
        entity_name=task.entity_name or "无",
        period=task.period or "无",
        project_name=task.project_name or "无",
        generated_at=datetime.now(timezone.utc).isoformat(),
        voucher_section=voucher_text or "无",
        attachments_section="\n".join(att_lines) or "无",
        match_section=match_table or "无",
        rules_section=rules_text or "无",
        risk_section=risk_text or "无",
        review_section=review_text or "无",
        unresolved_section="无",
    )
