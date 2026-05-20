import pytest
from app.services.rules import run_all_rules


@pytest.mark.asyncio
async def test_selected_rules_filters_correctly():
    """Only selected rules run when selected_rules list is provided."""
    results = await run_all_rules(
        None, "test-id",
        {"total_debit": 100.0, "total_credit": 90.0, "attachments_count": 2},
        [],
        [],
        selected_rules=["balance_check"],
    )
    assert len(results) == 1
    assert results[0].rule_id == "balance_check"
    assert results[0].status == "fail"


@pytest.mark.asyncio
async def test_empty_selected_rules_runs_none():
    """Empty selected_rules list skips all rules."""
    results = await run_all_rules(
        None, "test-id",
        {"total_debit": 100.0, "total_credit": 90.0},
        [],
        [],
        selected_rules=[],
    )
    assert len(results) == 0
