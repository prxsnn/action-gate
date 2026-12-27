"""The words every part of the gate shares."""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Literal

Decision = Literal["allow", "block", "ask"]


@dataclass(frozen=True)
class Action:
    """A tool call that an agent wants to make."""

    tool: str
    args: dict


@dataclass(frozen=True)
class Context:
    """Everything the gate knows at the moment of the call.

    facts     records looked up by the gate itself, never taken from the agent
    messages  the conversation so far, in chat format, without the call being judged
    """

    facts: dict
    messages: list[dict] = field(default_factory=list)


@dataclass(frozen=True)
class Finding:
    """One broken rule. `reason` is written for the agent, so that it can correct itself.

    `ask` marks a rule that needs a person's yes, instead of forbidding the action.
    """

    rule: str
    reason: str
    ask: bool = False


@dataclass(frozen=True)
class Verdict:
    decision: Decision
    reason: str
    findings: tuple[Finding, ...] = ()
    risk: float | None = None
