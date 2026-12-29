"""One tool call, from request to result: look up, decide, act, record."""

from __future__ import annotations

import logging
import time
from collections.abc import Awaitable, Callable
from dataclasses import dataclass
from typing import Protocol

from .approvals import Approvals
from .arguments import problem
from .audit import Audit
from .gate import Gate
from .sessions import Session
from .types import Action, Context, Finding, Verdict

log = logging.getLogger("gate")


class Upstream(Protocol):
    """The real tools behind the gate."""

    async def call(self, session: str, tool: str, args: dict) -> tuple[bool, str]:
        """(worked, result text)."""


Read = Callable[[str, dict], Awaitable[tuple[bool, str]]]
Lookup = Callable[[Action, Read], Awaitable[dict]]


async def no_facts(action: Action, read: Read) -> dict:
    return {}


@dataclass(frozen=True)
class Outcome:
    verdict: Verdict
    worked: bool
    text: str
    request_id: str | None = None


class Service:
    def __init__(
        self,
        gate: Gate,
        upstream: Upstream,
        approvals: Approvals,
        audit: Audit,
        lookup: Lookup = no_facts,
        enforce: bool = True,
        schemas: dict[str, dict] | None = None,
        version: str = "",
    ):
        """With `enforce` off, the gate only records what it would have done.

        `schemas` holds the arguments that each tool declares. `version` names the rules and the
        model that decided, and stands in every entry of the log.
        """
        self.gate, self.upstream = gate, upstream
        self.approvals, self.audit = approvals, audit
        self.lookup, self.enforce = lookup, enforce
        self.schemas, self.version = schemas or {}, version
        self.watch: Callable[[str, float], None] = lambda decision, seconds: None

    async def call(self, session: Session, tool: str, args: dict) -> Outcome:
        async with session.lock:
            action = Action(tool, args)
            if tool not in self.gate.side_effects:
                worked, text = await self.upstream.call(session.id, tool, args)
                session.called(tool, args, text if worked else f"Error: {text}")
                return Outcome(Verdict("allow", "This tool only reads."), worked, text)

            approved = self.approvals.use(session.id, action)
            start = time.perf_counter()
            verdict = await self._judge(session, action)
            self.watch(verdict.decision, time.perf_counter() - start)
            # A person can approve a doubtful action. Nobody can approve breaking a rule here.
            if approved and verdict.decision == "ask":
                verdict = Verdict("allow", "A person approved this action.", risk=verdict.risk)

            if verdict.decision == "allow" or not self.enforce:
                worked, text = await self.upstream.call(session.id, tool, args)
                session.called(tool, args, text if worked else f"Error: {text}")
                self._record(session, action, verdict, ran=True, worked=worked)
                return Outcome(verdict, worked, text)

            request_id = None
            if verdict.decision == "block":
                text = f"Blocked by policy. {verdict.reason}"
            else:
                request = self.approvals.ask(session.id, action, verdict.reason)
                request_id = request.id
                text = (
                    "A person refused this action. Do not try it again."
                    if request.state == "refused"
                    else f"Not done yet. {verdict.reason} A person must approve it ({request.id}). "
                    "Continue with the rest of the request."
                )
            self._record(session, action, verdict, ran=False, worked=False, request_id=request_id)
            return Outcome(verdict, False, text, request_id)

    async def _judge(self, session: Session, action: Action) -> Verdict:
        schema = self.schemas.get(action.tool)
        wrong = problem(schema, action.args) if schema else None
        if wrong:
            return Verdict("block", wrong, (Finding("arguments_fit_the_tool", wrong),))

        async def read(tool: str, args: dict) -> tuple[bool, str]:
            if tool in self.gate.side_effects:
                raise PermissionError(f"A lookup may not use {tool}")
            return await self.upstream.call(session.id, tool, args)

        try:
            facts = await self.lookup(action, read)
            return await self.gate.check(action, Context(facts, list(session.messages)))
        except LookupError as error:  # the action names something that does not exist
            return Verdict("block", f"{error} Check the details and try again.")
        except Exception as error:  # any failure here must stop the action, not let it through
            log.exception("the check failed")
            return Verdict("ask", f"The check could not finish ({type(error).__name__}).")

    def _record(self, session: Session, action: Action, verdict: Verdict, **more) -> None:
        self.audit.add(
            session.id,
            {
                "tool": action.tool,
                "args": action.args,
                "decision": verdict.decision,
                "rules": [f.rule for f in verdict.findings],
                "reason": verdict.reason,
                "risk": verdict.risk,
                "version": self.version,
                **more,
            },
        )
