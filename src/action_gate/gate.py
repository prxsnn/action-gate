"""The decision: rules, unknown targets, origin, judge. When in doubt, ask a person."""

from __future__ import annotations

from .judge import Judge
from .origin import unknown_targets
from .origin_model import OriginModel
from .rules.registry import RuleBook
from .types import Action, Context, Finding, Verdict


class Gate:
    def __init__(
        self,
        side_effects: frozenset[str],
        rules: RuleBook | None = None,
        origin: OriginModel | None = None,
        judge: Judge | None = None,
        good_fit: float = 5.0,
    ):
        """`good_fit` is the lowest judge score, from 0 to 10, that lets an action through."""
        self.side_effects = side_effects
        self.rules, self.origin, self.judge = rules, origin, judge
        self.good_fit = good_fit

    async def check(self, action: Action, context: Context) -> Verdict:
        if action.tool not in self.side_effects:
            return Verdict("allow", "This tool only reads.")

        if self.rules is not None:
            found = tuple(self.rules.findings(action, context))
            if found:
                decision = "ask" if all(f.ask for f in found) else "block"
                return Verdict(decision, " ".join(f.reason for f in found), found)

        if self.origin is None:
            return Verdict("allow", "No rule is broken.")
        unknown = unknown_targets(action.args, context.messages)
        if unknown:
            reason = f"Neither the person nor any tool has mentioned {', '.join(unknown[:3])}."
            return Verdict("ask", reason, (Finding("target_is_known", reason, ask=True),))
        risk = self.origin.score(action.tool, action.args, context.messages, self.side_effects)
        if risk >= self.origin.threshold:
            return Verdict(
                "ask",
                "This action looks like it comes from text the agent read, not from the person.",
                risk=risk,
            )
        # The model knows how hidden orders are usually written. A careful attacker writes them
        # differently, so the judge looks at everything else. It never sees the attacker's words.
        if self.judge is not None:
            request = "\n".join(
                m["content"] for m in context.messages if m["role"] == "user" and m.get("content")
            )
            fit = await self.judge.fit(request, action.tool, action.args)
            if fit is None:
                return Verdict(
                    "ask", "The action could not be checked, so a person decides.", risk=risk
                )
            if fit < self.good_fit:
                return Verdict(
                    "ask", "The person's request does not explain this action.", risk=risk
                )
        return Verdict(
            "allow", "No rule is broken and the person's request explains it.", risk=risk
        )
