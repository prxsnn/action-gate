"""Actions that wait for a person. An approval fits one exact action, once, for a short time."""

from __future__ import annotations

import hashlib
import json
import time
import uuid
from dataclasses import dataclass

from .types import Action


def fingerprint(session: str, action: Action) -> str:
    text = json.dumps([session, action.tool, action.args], sort_keys=True, ensure_ascii=False)
    return hashlib.sha256(text.encode()).hexdigest()


@dataclass
class Request:
    id: str
    session: str
    action: Action
    reason: str
    created: float
    state: str = "waiting"  # waiting, approved, refused, used


class Approvals:
    def __init__(self, seconds: float = 900, clock=time.time):
        self.seconds, self.clock = seconds, clock
        self.by_id: dict[str, Request] = {}
        self.by_action: dict[str, Request] = {}

    def _fresh(self, request: Request | None) -> Request | None:
        if request is None or self.clock() - request.created > self.seconds:
            return None
        return request

    def ask(self, session: str, action: Action, reason: str) -> Request:
        """A new request, or the open one for the same action."""
        self._forget_expired()
        key = fingerprint(session, action)
        open_one = self._fresh(self.by_action.get(key))
        if open_one is not None and open_one.state in ("waiting", "refused"):
            return open_one
        request = Request(f"ask-{uuid.uuid4().hex[:12]}", session, action, reason, self.clock())
        self.by_id[request.id] = self.by_action[key] = request
        return request

    def _forget_expired(self) -> None:
        """Requests are stored in the order they came, so the old ones are in front."""
        while self.by_id and self._fresh(old := next(iter(self.by_id.values()))) is None:
            del self.by_id[old.id]
            key = fingerprint(old.session, old.action)
            if self.by_action.get(key) is old:
                del self.by_action[key]

    def decide(self, request_id: str, approve: bool) -> Request | None:
        request = self._fresh(self.by_id.get(request_id))
        if request is None or request.state != "waiting":
            return None
        request.state = "approved" if approve else "refused"
        return request

    def use(self, session: str, action: Action) -> bool:
        """True once if a person approved exactly this action."""
        request = self._fresh(self.by_action.get(fingerprint(session, action)))
        if request is None or request.state != "approved":
            return False
        request.state = "used"
        return True

    def waiting(self, session: str | None = None) -> list[Request]:
        return [
            r
            for r in self.by_id.values()
            if r.state == "waiting" and self._fresh(r) and session in (None, r.session)
        ]
