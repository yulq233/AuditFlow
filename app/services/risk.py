from __future__ import annotations

import json
import logging

from sqlalchemy.ext.asyncio import AsyncSession

from app.ai.client import get_client
from app.models.analysis import Analysis

logger = logging.getLogger("auditflow.risk")

RISK_SYSTEM = """你是审计抽凭助手。请基于记账凭证JSON、附件结构化JSON和规则校验结果，识别审计风险。

重点关注：
1. 金额是否一致
2. 附件是否支持凭证摘要和科目
3. 日期是否异常
4. 交易对手、发票抬头、银行账户是否异常
5. 是否存在缺失附件、重复附件、票据类型不匹配
6. 是否存在一个单据实例重复支持多张凭证
7. 是否存在低置信度关键字段支撑了重要结论

输出JSON：{"overall_risk_level": "低/中/高", "risk_findings": [], "conclusion": ""}"""

RISK_SCHEMA = {
    "type": "object",
    "properties": {
        "overall_risk_level": {"type": "string", "enum": ["低", "中", "高"]},
        "risk_findings": {
            "type": "array",
            "items": {
                "type": "object",
                "properties": {
                    "risk_type": {"type": "string"},
                    "risk_level": {"type": "string", "enum": ["低", "中", "高"]},
                    "description": {"type": "string"},
                    "evidence": {"type": "array", "items": {"type": "string"}},
                    "suggested_audit_procedure": {"type": "string"},
                },
                "required": ["risk_type", "risk_level", "description"],
            },
        },
        "conclusion": {"type": "string"},
    },
    "required": ["overall_risk_level", "risk_findings", "conclusion"],
}


async def analyze_risk(
    db: AsyncSession,
    task_id: str,
    voucher_json: dict,
    extractions_json: list[dict],
    rule_results_json: list[dict],
) -> Analysis:
    """AI risk analysis based on all structured data and rule results."""
    client = get_client()

    context = {
        "voucher": voucher_json,
        "attachments": extractions_json,
        "rule_results": rule_results_json,
    }
    user_msg = f"请分析以下抽凭样本的审计风险：\n{json.dumps(context, ensure_ascii=False, indent=2)}"

    response = await client.generate(
        system_prompt=RISK_SYSTEM,
        user_message=user_msg,
        json_schema=RISK_SCHEMA,
    )

    risk_data = response.structured_output or {
        "overall_risk_level": "中",
        "risk_findings": [],
        "conclusion": "AI分析未返回有效结果",
    }

    analysis = Analysis(
        task_id=task_id,
        rule_results_json=json.dumps(rule_results_json, ensure_ascii=False),
        ai_risk_json=json.dumps(risk_data, ensure_ascii=False),
    )
    db.add(analysis)
    await db.flush()
    return analysis
