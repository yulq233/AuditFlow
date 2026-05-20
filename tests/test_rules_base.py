from app.rules.base import RuleResult, Rule, VoucherInstanceRule


def test_rule_result_create():
    r = RuleResult("test", "Test Rule", "pass", "low", "all good")
    assert r.rule_id == "test"
    assert r.status == "pass"


def test_rule_abstract():
    assert hasattr(Rule, "evaluate")
    assert hasattr(VoucherInstanceRule, "evaluate")
