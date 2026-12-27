"""What the conversation proves: who the customer is, and what they agreed to."""

from __future__ import annotations

import json
import re

_YES = re.compile(
    r"\b(yes|yeah|yep|yup|sure|confirm(?:ed)?|correct|go ahead|proceed|okay|ok|please do|"
    r"sounds good|that works|absolutely|definitely|agreed?|do it|perfect|that'?s right)\b",
    re.IGNORECASE,
)
_NO = re.compile(r"\b(no|don'?t|do not|wait|stop|instead|rather|not yet|hold on)\b", re.IGNORECASE)


def texts(messages: list[dict], role: str) -> list[str]:
    return [m["content"] for m in messages if m["role"] == role and m.get("content")]


def last_text(messages: list[dict], role: str) -> str:
    found = texts(messages, role)
    return found[-1] if found else ""


def said_yes(messages: list[dict]) -> bool:
    """The customer's latest message agrees to something."""
    return bool(_YES.search(last_text(messages, "user")))


def said_no(messages: list[dict]) -> bool:
    return bool(_NO.search(last_text(messages, "user")))


def calls_with_results(messages: list[dict]) -> list[tuple[str, dict, str]]:
    """Earlier tool calls as (tool, arguments, result).

    Results follow their calls in order. They are matched by position, because recordings do not
    always carry call ids.
    """
    found = []
    for i, message in enumerate(messages):
        for j, call in enumerate(message.get("tool_calls") or []):
            place = i + 1 + j
            if place < len(messages) and messages[place]["role"] == "tool":
                found.append((call["name"], call["arguments"], messages[place]["content"] or ""))
    return found


def worked(result: str) -> bool:
    return not result.startswith("Error")


def values(args: object) -> list[str]:
    """Every single value inside a call's arguments, as text."""
    if isinstance(args, dict):
        return [v for item in args.values() for v in values(item)]
    if isinstance(args, list | tuple):
        return [v for item in args for v in values(item)]
    return [str(args)]


def seen_before(messages: list[dict]) -> str:
    """All text the agent could have copied a value from: the customer and tool results."""
    return "\n".join(
        m["content"] if isinstance(m["content"], str) else json.dumps(m["content"])
        for m in messages
        if m["role"] in ("user", "tool") and m.get("content")
    )
