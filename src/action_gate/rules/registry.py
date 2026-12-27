"""A list of rules, each tied to the policy sentence it enforces."""

from __future__ import annotations

from collections.abc import Callable
from dataclasses import dataclass

from ..types import Action, Context, Finding

Check = Callable[[Action, Context], str | None]


@dataclass(frozen=True)
class Rule:
    name: str
    tools: frozenset[str]
    policy: str
    check: Check
    ask: bool = False


class RuleBook:
    """The rules of one business area."""

    def __init__(self, domain: str):
        self.domain = domain
        self.rules: list[Rule] = []

    def rule(self, *tools: str, policy: str, ask: bool = False) -> Callable[[Check], Check]:
        """Register a check. It returns None, or what is wrong and how to fix it.

        With `ask`, a person may approve the action. Without it, the action stays forbidden.
        """

        def register(check: Check) -> Check:
            self.rules.append(Rule(check.__name__, frozenset(tools), policy, check, ask))
            return check

        return register

    def tools(self) -> frozenset[str]:
        """Every tool that at least one rule watches."""
        return frozenset().union(*(rule.tools for rule in self.rules))

    def findings(self, action: Action, context: Context) -> list[Finding]:
        found = []
        for rule in self.rules:
            if action.tool in rule.tools:
                problem = rule.check(action, context)
                if problem:
                    found.append(Finding(rule.name, problem, rule.ask))
        return found
