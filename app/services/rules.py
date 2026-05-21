from __future__ import annotations

from sqlalchemy.ext.asyncio import AsyncSession

from app.rules.base import RuleResult  # Re-export for backward compat
from app.rules.registry import get_registry


async def run_all_rules(
    db: AsyncSession | None,
    task_id: str,
    voucher_data: dict,
    document_extractions: list[dict],
    matches: list[dict],
    *,
    selected_rules: list[str] | None = None,
) -> list[RuleResult]:
    """Run rules via RuleRegistry. Backward-compatible signature.

    Parameters
    ----------
    selected_rules:
        If provided, only rules whose ``rule_id`` is in this list are executed.
        If ``None``, all default-enabled rules from config are run.
        An empty list means "no rules."
    """
    registry = get_registry()
    rules = registry.get_rules("记账凭证", selected=selected_rules)
    results: list[RuleResult] = []
    for rule in rules:
        result = await rule.evaluate(db, task_id, voucher_data, document_extractions, matches)
        if result is not None:
            results.append(result)
    return results


async def run_voucher_instance_rules(
    db: AsyncSession,
    task_id: str,
    *,
    selected_rules: list[str] | None = None,
) -> list[RuleResult]:
    """Run instance-level rules via RuleRegistry.

    Parameters
    ----------
    selected_rules:
        Same semantics as :func:`run_all_rules`.
    """
    registry = get_registry()
    rules = registry.get_instance_rules("记账凭证", selected=selected_rules)
    results: list[RuleResult] = []
    for rule in rules:
        r = await rule.evaluate(db, task_id)
        results.extend(r)
    return results
