import pytest
from pathlib import Path

from app.rules.registry import RuleRegistry, get_registry


@pytest.fixture
def registry():
    r = RuleRegistry()
    config_path = (
        Path(__file__).resolve().parents[1] / "app" / "rules" / "rules-config.yaml"
    )
    r.load_config(str(config_path))
    return r


@pytest.mark.asyncio
async def test_returns_balance_check_for_voucher(registry):
    rules = registry.get_rules("记账凭证")
    assert any(r.rule_id == "balance_check" for r in rules)


@pytest.mark.asyncio
async def test_filters_by_selected(registry):
    rules = registry.get_rules("记账凭证", selected=["balance_check"])
    assert len(rules) == 1
    assert rules[0].rule_id == "balance_check"


@pytest.mark.asyncio
async def test_empty_selection_returns_empty(registry):
    rules = registry.get_rules("记账凭证", selected=[])
    assert rules == []


@pytest.mark.asyncio
async def test_singleton():
    r1 = get_registry()
    r2 = get_registry()
    assert r1 is r2


@pytest.mark.asyncio
async def test_unknown_type_returns_empty(registry):
    rules = registry.get_rules("不存在的类型")
    assert rules == []


@pytest.mark.asyncio
async def test_returns_header_completeness_instance_rule(registry):
    rules = registry.get_instance_rules("记账凭证")
    assert any(r.rule_id == "header_completeness" for r in rules)


@pytest.mark.asyncio
async def test_get_instance_rules_respects_selected(registry):
    rules = registry.get_instance_rules("记账凭证", selected=["header_completeness"])
    assert len(rules) == 1
    assert rules[0].rule_id == "header_completeness"


@pytest.mark.asyncio
async def test_instance_rules_empty_selection(registry):
    rules = registry.get_instance_rules("记账凭证", selected=[])
    assert rules == []


@pytest.mark.asyncio
async def test_get_rules_excludes_instance_rules(registry):
    """get_rules() should NOT return VoucherInstanceRule subclasses."""
    rules = registry.get_rules("记账凭证")
    rule_ids = [r.rule_id for r in rules]
    assert "header_completeness" not in rule_ids


@pytest.mark.asyncio
async def test_get_instance_rules_excludes_standard_rules(registry):
    """get_instance_rules() should NOT return Rule subclasses."""
    rules = registry.get_instance_rules("记账凭证")
    rule_ids = [r.rule_id for r in rules]
    assert "balance_check" not in rule_ids


@pytest.mark.asyncio
async def test_config_params_override_class_defaults(registry):
    """Config params should override class-level defaults."""
    rules = registry.get_rules("记账凭证", selected=["date_reasonableness"])
    assert len(rules) == 1
    assert rules[0].params["max_days_diff"] == 365


@pytest.mark.asyncio
async def test_rule_instances_are_independent(registry):
    """Each call to get_rules should return fresh instances."""
    r1 = registry.get_rules("记账凭证", selected=["balance_check"])
    r2 = registry.get_rules("记账凭证", selected=["balance_check"])
    assert r1[0] is not r2[0]
