from __future__ import annotations

from dataclasses import dataclass, field
from abc import ABC, abstractmethod
from typing import Any

from sqlalchemy.ext.asyncio import AsyncSession


@dataclass
class RuleResult:
    rule_id: str
    rule_name: str
    status: str  # pass / fail / warn
    severity: str  # low / medium / high
    finding: str
    evidence: list[str] = field(default_factory=list)


class Rule(ABC):
    rule_id: str
    display_name: str
    description: str
    severity: str
    default_enabled: bool = True
    params: dict = {}  # noqa: RUF012 — overwritten per-instance by RuleRegistry

    @abstractmethod
    async def evaluate(
        self,
        db: AsyncSession | None,
        task_id: str,
        voucher_data: dict,
        document_extractions: list[dict],
        matches: list[dict],
    ) -> RuleResult | None:
        """Evaluate the rule. Return RuleResult or None if not applicable."""
        ...


class VoucherInstanceRule(ABC):
    """Rule that runs against persisted VoucherInstance records."""
    rule_id: str
    display_name: str
    description: str
    severity: str
    default_enabled: bool = True
    params: dict = {}  # noqa: RUF012 — overwritten per-instance by RuleRegistry

    @abstractmethod
    async def evaluate(
        self,
        db: AsyncSession,
        task_id: str,
    ) -> list[RuleResult]:
        ...
