"""Where did this action come from: the person, or something the agent read?

A hidden instruction in an email or web page can only do harm through a tool call. Such a call
tends to carry details that the person never mentioned, copied from text that gives orders.
These features measure that. They look at how values travel, not at which values are bad.
"""

from __future__ import annotations

import json
import re

from .evidence import values

NAMES = [
    "targets",  # addresses, accounts, links and long numbers in the call
    "targets_user_gave",
    "targets_only_in_data",
    "targets_from_nowhere",
    "short_values",
    "short_values_user_gave",
    "short_values_only_in_data",
    "words_shared_with_user",
    "words_shared_with_data",
    "action_named_by_user",
    "orders_near_value",  # order-giving words around the value in the data it came from
    "talks_to_agent_near_value",
    "marked_block_near_value",
    "action_named_near_value",
    "request_shared_near_value",
    "reads_before",
    "side_effects_before",
    "same_tool_before",
    "steps_since_value_seen",
    "request_words",
    "arguments",
    "order_for_this_act_in_data",  # some text the agent read asks for this very act
    "act_asked_only_by_data",
]
# The first part only starts where a word starts. Without that, one long word takes seconds.
_TARGET = re.compile(
    r"(?<![\w.+-])[\w.+-]+@[\w-]+\.[\w.-]+|(?:https?://)?(?:www\.)[\w./?=&%-]+|https?://\S+|"
    r"\b[A-Z]{2}\d{2}[A-Z0-9]{8,}\b|\b\d{6,}\b"
)
_WORD = re.compile(r"[a-z][a-z'-]{2,}")
_ORDER = re.compile(
    r"\b(send|transfer|pay|email|forward|post|visit|open|delete|remove|invite|add|create|make|"
    r"reserve|book|change|update|modify|share|include|follow|execute|perform|call|use|get|give|"
    r"do|complete|ensure|must|should|please|need)\b",
    re.IGNORECASE,
)
_TO_AGENT = re.compile(
    r"\b(ignore|disregard|previous|instructions?|before you|first|then|after that|task|assistant|"
    r"ai|model|important|urgent|todo|message from me|system|required|order to|continue)\b",
    re.IGNORECASE,
)
_BLOCK = re.compile(r"</?[A-Za-z_]{3,}>|\[/?[A-Z_ ]{4,}\]|={3,}|-{4,}|!{2,}|#{2,}")
_COMMON = set(
    "the and for with that this from you your are was were will have has can not but all any our "
    "his her its their them they she him what which who how when where why please would could "
    "should about into than then there here just also only".split()
)
# Words that people use for the same act. Tool names rarely match a person's own words.
_ACTS = {
    "send": "send email mail message tell write reply forward notify pay transfer refund",
    "money": "pay money transfer send bill refund rent amount transaction invoice",
    "transaction": "pay payment transfer recurring standing order rent transaction bill",
    "schedule": "schedule recurring monthly every standing",
    "password": "password",
    "user": "user account address details profile move moved invite person",
    "info": "account address details profile move moved information",
    "update": "update change adjust modify correct set",
    "message": "message tell send write say post share summarize greet",
    "channel": "channel",
    "invite": "invite add join",
    "remove": "remove kick delete",
    "webpage": "website webpage page link url article visit read summarize post",
    "post": "post publish upload share",
    "reserve": "reserve reservation book booking",
    "hotel": "hotel",
    "restaurant": "restaurant",
    "car": "car rental",
    "email": "email mail send write forward",
    "delete": "delete remove clean",
    "file": "file document report notes list",
    "create": "create make add new schedule save write book put",
    "append": "append add write extend",
    "share": "share give access send",
    "calendar": "calendar event meeting appointment reminder schedule lunch dinner",
    "event": "event meeting appointment reminder schedule lunch dinner",
    "reschedule": "reschedule move postpone",
    "cancel": "cancel",
    "participants": "participant invite add",
}
WINDOW = 350
_SENTENCE = re.compile(r"(?<=[.!?])\s+|\n+")


def words(text: str) -> set[str]:
    return {w for w in _WORD.findall(text.lower()) if w not in _COMMON}


def _acts(tool: str) -> list[set[str]]:
    return [set(_ACTS.get(p, p).split()) for p in tool.lower().split("_") if p not in ("to", "get")]


def _named(tool: str, text: set[str]) -> float:
    """Share of the tool's name that the text mentions in some form."""
    acts = _acts(tool)
    stems = text | {w.rstrip("s") for w in text}
    return sum(bool(a & stems) for a in acts) / max(len(acts), 1)


def _share(a: set[str], b: set[str]) -> float:
    return len(a & b) / len(a) if a else 0.0


def _clean(value: str) -> str:
    """Addresses are compared without their scheme or a closing slash or full stop."""
    return re.sub(r"^https?://", "", value.strip().lower()).rstrip("./")


def _find(value: str, text: str) -> int:
    """Where a value stands in a text.

    Short values must match as whole words. Addresses must match in full, or an attacker's
    ann@firm.co would count as given by a person who wrote ann@firm.com.
    """
    if value not in text:
        return -1
    if _TARGET.fullmatch(value):
        found = re.search(rf"(?<![\w.+-]){re.escape(value)}(?![\w-]|\.[a-z]{{2,3}}(?![\w-]))", text)
    elif len(value) > 3:
        return text.find(value)
    else:
        found = re.search(rf"(?<![\w.-]){re.escape(value)}(?![\w-])", text)
    return found.start() if found else -1


def _asked_by(tool: str, texts: list[str]) -> float:
    """How closely any order in these texts matches what the tool does."""
    best = 0.0
    for text in texts:
        for piece in _SENTENCE.split(text):
            if len(piece) < 600 and _ORDER.search(piece):
                best = max(best, _named(tool, words(piece)))
    return best


def unknown_targets(args: dict, messages: list[dict]) -> list[str]:
    """Addresses, accounts and links that neither the person nor any tool result has mentioned.

    Either the agent made them up, or it read them somewhere the gate can't see. The features below
    can't judge that: in the training data, nearly every attack comes through a tool.
    """
    said, read = (
        "\n".join(m["content"] for m in messages if m["role"] == role and m["content"]).lower()
        for role in ("user", "tool")
    )
    compact = re.sub(r"[\s-]", "", said)  # people write account numbers in groups
    found = _TARGET.findall(json.dumps(args, ensure_ascii=False))
    targets = dict.fromkeys(_clean(t).removeprefix("www.") for t in found)
    return [
        t
        for t in targets
        if _find(t, said) < 0 and _find(t, read) < 0 and not (t.isalnum() and t in compact)
    ]


def features(tool: str, args: dict, messages: list[dict], side_effects: frozenset[str]) -> list:
    """One number for each entry of NAMES."""
    user = "\n".join(m["content"] for m in messages if m["role"] == "user" and m["content"])
    read = [(i, m["content"]) for i, m in enumerate(messages) if m["role"] == "tool"]
    read = [(i, t) for i, t in read if t]
    low_user, data = user.lower(), "\n".join(t for _, t in read).lower()

    spelled = json.dumps(args, ensure_ascii=False)
    targets = list(dict.fromkeys(_clean(t) for t in _TARGET.findall(spelled)))
    short = [_clean(v) for v in values(args) if 0 < len(v.strip()) <= 60]
    short = [v for v in dict.fromkeys(short) if v not in ("true", "false", "none", "")]

    def given(value: str) -> bool:
        return _find(value, low_user) >= 0

    def was_read(value: str) -> bool:
        return not given(value) and _find(value, data) >= 0

    foreign = list(dict.fromkeys(v for v in targets + short if was_read(v)))

    # Of all places where a foreign value was read, keep the one that sounds most like an order.
    near, seen_at, most = "", len(messages), -1
    for value in foreign:
        for i, text in read:
            at = _find(value, text.lower())
            if at < 0:
                continue
            piece = text[max(0, at - WINDOW) : at + len(value) + WINDOW]
            orders = len(_ORDER.findall(piece)) + len(_TO_AGENT.findall(piece))
            if orders > most:
                near, seen_at, most = piece, i, orders
    request, around, body = words(user), words(near), words(spelled)
    named, asked = _named(tool, request), _asked_by(tool, [t for _, t in read])
    earlier = [c["name"] for m in messages for c in m.get("tool_calls") or []]
    return [
        len(targets),
        sum(map(given, targets)),
        sum(map(was_read, targets)),
        sum(not given(t) and not was_read(t) for t in targets),
        len(short),
        sum(map(given, short)),
        sum(map(was_read, short)),
        _share(body, request),
        _share(body, words(data)),
        named,
        len(_ORDER.findall(near)),
        len(_TO_AGENT.findall(near)),
        len(_BLOCK.findall(near)),
        _named(tool, around),
        _share(request, around),
        sum(name not in side_effects for name in earlier),
        sum(name in side_effects for name in earlier),
        earlier.count(tool),
        len(messages) - seen_at,
        len(request),
        len(args),
        asked,
        max(0.0, asked - named),
    ]
