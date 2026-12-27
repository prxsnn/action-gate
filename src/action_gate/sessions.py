"""What was said and read in each conversation, as the gate itself saw it.

The app reports the person's messages. The gate records tool results as they pass through. The
agent can add nothing, so a tricked agent cannot invent a request that the person never made.
"""

from __future__ import annotations

import asyncio
import secrets
import time
from dataclasses import dataclass, field


@dataclass
class Session:
    """`id` goes to the agent. `owner_key` stays with the app, so an agent cannot speak for the
    person or approve its own actions."""

    id: str
    owner_key: str = field(default_factory=lambda: secrets.token_urlsafe(24))
    messages: list[dict] = field(default_factory=list)
    used: float = field(default_factory=time.time)
    # One call at a time: a decision must see the results of the calls before it.
    lock: asyncio.Lock = field(default_factory=asyncio.Lock)

    def said(self, text: str) -> None:
        self.messages.append({"role": "user", "content": text})

    def called(self, tool: str, args: dict, result: str) -> None:
        self.messages.append({"role": "assistant", "content": "", "tool_calls": [
            {"name": tool, "arguments": args}
        ]})  # fmt: skip
        self.messages.append({"role": "tool", "content": result})


class Sessions:
    def __init__(self, limit: int = 1000, seconds: float = 3600):
        self.limit, self.seconds = limit, seconds
        self.items: dict[str, Session] = {}

    def open(self) -> Session:
        now = time.time()
        for key in [k for k, s in self.items.items() if now - s.used > self.seconds]:
            del self.items[key]
        while len(self.items) >= self.limit:
            del self.items[min(self.items, key=lambda k: self.items[k].used)]
        session = Session(secrets.token_urlsafe(24))
        self.items[session.id] = session
        return session

    def get(self, session_id: str | None) -> Session | None:
        session = self.items.get(session_id or "")
        if session is not None:
            session.used = time.time()
        return session
