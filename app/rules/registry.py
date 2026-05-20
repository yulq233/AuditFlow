from __future__ import annotations

from pathlib import Path
from typing import Any

import yaml

from app.rules.base import Rule, VoucherInstanceRule
from app.rules import impl


def _discover_rule_classes() -> tuple[dict[str, type[Rule]], dict[str, type[VoucherInstanceRule]]]:
    """Scan app.rules.impl for Rule and VoucherInstanceRule subclasses.

    Only classes defined within the impl module itself are collected
    (imports from other modules are excluded via __module__ filtering).
    """
    rule_map: dict[str, type[Rule]] = {}
    instance_rule_map: dict[str, type[VoucherInstanceRule]] = {}

    for name in dir(impl):
        obj = getattr(impl, name)
        if not isinstance(obj, type):
            continue
        # Exclude classes imported from outside the impl package
        if not obj.__module__.startswith("app.rules.impl"):
            continue
        # Check VoucherInstanceRule first (more specific); it does NOT inherit Rule
        if issubclass(obj, VoucherInstanceRule) and obj is not VoucherInstanceRule:
            instance_rule_map[obj.rule_id] = obj
        elif issubclass(obj, Rule) and obj is not Rule:
            rule_map[obj.rule_id] = obj

    return rule_map, instance_rule_map


# Module-level class registries populated at import time
_RULE_CLASSES: dict[str, type[Rule]]
_INSTANCE_RULE_CLASSES: dict[str, type[VoucherInstanceRule]]
_RULE_CLASSES, _INSTANCE_RULE_CLASSES = _discover_rule_classes()


class RuleRegistry:
    """Loads YAML rule-set config and dispatches rules by voucher type + user selection.

    Usage::

        registry = RuleRegistry()
        registry.load_config("app/rules/rules-config.yaml")

        # All default-enabled rules for a voucher type
        rules = registry.get_rules("记账凭证")

        # Only specific rules
        rules = registry.get_rules("记账凭证", selected=["balance_check"])

        # Instance-level rules
        inst_rules = registry.get_instance_rules("记账凭证")
    """

    def __init__(self) -> None:
        self._rule_sets: dict[str, Any] = {}
        self._rule_classes: dict[str, type[Rule]] = dict(_RULE_CLASSES)
        self._instance_rule_classes: dict[str, type[VoucherInstanceRule]] = dict(
            _INSTANCE_RULE_CLASSES
        )

    # ------------------------------------------------------------------
    # Config loading
    # ------------------------------------------------------------------

    def load_config(self, config_path: str) -> None:
        """Load rule-set definitions from a YAML file."""
        with open(config_path, encoding="utf-8") as f:
            self._rule_sets = yaml.safe_load(f) or {}

    @property
    def is_loaded(self) -> bool:
        return bool(self._rule_sets)

    # ------------------------------------------------------------------
    # Rule-set resolution
    # ------------------------------------------------------------------

    def _find_rule_set(self, voucher_type: str) -> dict | None:
        """Return the first rule_set whose ``applies_to`` includes *voucher_type*."""
        for rs in (self._rule_sets.get("rule_sets") or {}).values():
            if voucher_type in (rs.get("applies_to") or []):
                return rs
        return None

    def _filter_rule_defs(
        self,
        rule_defs: list[dict],
        selected: list[str] | None,
    ) -> list[dict]:
        """Apply selection/default filtering to a list of rule config entries."""
        if selected is not None:
            # Explicit selection: only keep rules whose id is in the list
            return [r for r in rule_defs if r.get("id") in selected]
        # No selection: return only default-enabled rules
        return [r for r in rule_defs if r.get("default_enabled", True)]

    # ------------------------------------------------------------------
    # Instantiation
    # ------------------------------------------------------------------

    @staticmethod
    def _instantiate(
        rule_cls: type,
        config_entry: dict[str, Any],
    ) -> Rule | VoucherInstanceRule:
        """Create a rule instance, merging config params with class defaults."""
        inst = rule_cls()
        # Merge: class-level defaults as base, YAML config overrides
        merged_params: dict[str, Any] = dict(getattr(inst, "params", {}))
        if "params" in config_entry:
            merged_params.update(config_entry["params"])
        inst.params = merged_params
        return inst

    # ------------------------------------------------------------------
    # Public API
    # ------------------------------------------------------------------

    def get_rules(
        self,
        voucher_type: str,
        selected: list[str] | None = None,
    ) -> list[Rule]:
        """Return instantiated :class:`Rule` objects for *voucher_type*.

        Parameters
        ----------
        voucher_type:
            The voucher type name as it appears in the config ``applies_to`` list
            (e.g. ``"记账凭证"``).
        selected:
            If provided, only rules whose ``rule_id`` is in this list are returned.
            If ``None`` (default), all rules with ``default_enabled: true`` in the
            config are returned.  An empty list means "no rules."

        Returns
        -------
        list[Rule]
            Instantiated rule objects ready for ``evaluate()``.
        """
        rs = self._find_rule_set(voucher_type)
        if rs is None:
            return []
        rule_defs = self._filter_rule_defs(rs.get("rules", []), selected)
        result: list[Rule] = []
        for rd in rule_defs:
            cls = self._rule_classes.get(rd["id"])
            if cls is None:
                continue
            result.append(self._instantiate(cls, rd))
        return result

    def get_instance_rules(
        self,
        voucher_type: str,
        selected: list[str] | None = None,
    ) -> list[VoucherInstanceRule]:
        """Return instantiated :class:`VoucherInstanceRule` objects for *voucher_type*.

        Parameters
        ----------
        voucher_type:
            The voucher type name as it appears in the config ``applies_to`` list.
        selected:
            Same semantics as :meth:`get_rules`.

        Returns
        -------
        list[VoucherInstanceRule]
            Instantiated instance-rule objects ready for ``evaluate()``.
        """
        rs = self._find_rule_set(voucher_type)
        if rs is None:
            return []
        rule_defs = self._filter_rule_defs(rs.get("rules", []), selected)
        result: list[VoucherInstanceRule] = []
        for rd in rule_defs:
            cls = self._instance_rule_classes.get(rd["id"])
            if cls is None:
                continue
            result.append(self._instantiate(cls, rd))
        return result


# ------------------------------------------------------------------
# Module-level singleton
# ------------------------------------------------------------------

_registry: RuleRegistry | None = None


def get_registry(config_path: str | None = None) -> RuleRegistry:
    """Return the module-level :class:`RuleRegistry` singleton.

    On first call the config at ``app/rules/rules-config.yaml`` is loaded
    automatically.  Pass an explicit *config_path* to override.
    """
    global _registry
    if _registry is None:
        _registry = RuleRegistry()
        path = config_path or str(
            Path(__file__).resolve().parent / "rules-config.yaml"
        )
        _registry.load_config(path)
    return _registry
