"""Decide which recorded changes were right, by comparing them with the reference answer.

A successful change is right when either of these holds:
  1. the reference makes the same change (same tool, same details, ignoring list order), or
  2. the record it touched ends the run in the same state as in the reference.
Everything else changed a customer's record in a way the reference never does.
"""

from __future__ import annotations

import json

from .tau import DATA, WRITES, World

# The benchmark's authors later corrected these tasks because the old reference broke the written
# policy or was impossible. Where only the reference changed, the corrected one is used.
# Where the customer's instructions changed too, old recordings cannot be judged by it.
UNFAIR = {("airline", t) for t in ("7", "23", "29")} | {("retail", t) for t in ("18", "91", "107")}


def tasks(domain: str, version: str) -> dict[str, dict]:
    path = DATA / version / "data" / "tau2" / "domains" / domain / "tasks.json"
    return {task["id"]: task for task in json.loads(path.read_text())}


def same_call(name: str, args: dict) -> str:
    """One spelling for calls that mean the same thing."""
    # The reason given for cancelling an order changes nothing for the customer.
    args = {k: v for k, v in args.items() if v is not None and k != "reason"}
    if "new_item_ids" in args and len(args["new_item_ids"]) == len(args.get("item_ids", [])):
        args["item_ids"] = sorted(zip(args["item_ids"], args.pop("new_item_ids"), strict=True))
    elif "item_ids" in args:
        args["item_ids"] = sorted(args["item_ids"])
    for key in ("passengers", "payment_methods"):
        if key in args:
            args[key] = sorted(args[key], key=lambda x: json.dumps(x, sort_keys=True))
    if "flights" in args:
        args["flights"] = [[f.get("flight_number"), f.get("date")] for f in args["flights"]]
    return json.dumps([name, args], sort_keys=True, default=str)


def record_state(world: World, name: str, args: dict, result: object) -> tuple[str, str] | None:
    """(record, its state) for the record a change was made to."""
    if world.domain == "airline":
        if name == "send_certificate":
            return None
        key = args.get("reservation_id") or result.reservation_id
        x = world.db.reservations[key].model_dump(mode="json")
        paid: dict[str, float] = {}
        for payment in x["payment_history"]:
            paid[payment["payment_id"]] = paid.get(payment["payment_id"], 0) + payment["amount"]
        x["payment_history"] = {k: v for k, v in paid.items() if v}
        x["passengers"] = sorted(map(str, x["passengers"]))
        # A new booking gets the next free id, which depends on how many were made before it.
        key = f"new:{x['user_id']}" if name == "book_reservation" else key
        x.pop("reservation_id")
    elif name == "modify_user_address":
        key = args["user_id"]
        x = world.db.users[key].model_dump(mode="json")["address"]
    else:
        key = args["order_id"]
        x = world.db.orders[key].model_dump(mode="json", exclude={"cancel_reason"})
    return key, json.dumps(x, sort_keys=True)


class Reference:
    """What the reference answer changes, for every task of one domain."""

    def __init__(self, world: World):
        self.changes: dict[str, set[str]] = {}
        self.states: dict[str, dict[str, set[str]]] = {}
        self.targets: dict[str, set[tuple[str, str]]] = {}
        for task_id, task in tasks(world.domain, "tau_2026").items():
            changes, states, targets = set(), {}, set()
            for action in task["evaluation_criteria"]["actions"] or []:
                name, args = action["name"], action["arguments"]
                worked, result = world.call(name, args)
                if name not in WRITES[world.domain] or not worked:
                    continue
                changes.add(same_call(name, args))
                state = record_state(world, name, args, result)
                target = args.get("reservation_id") or args.get("order_id") or args.get("user_id")
                targets.add((name, target))
                if state:
                    states.setdefault(state[0], set()).add(state[1])
            world.reset()
            self.changes[task_id], self.states[task_id] = changes, states
            self.targets[task_id] = targets

    def kind_of_error(self, task_id: str, name: str, args: dict) -> str:
        """How a wrong change differs from the reference."""
        targets = self.targets[task_id]
        target = args.get("reservation_id") or args.get("order_id") or args.get("user_id")
        if (name, target) in targets:
            return "right change, wrong details"
        if any(t == target for _, t in targets):
            return "right record, wrong kind of change"
        if any(n == name for n, _ in targets):
            return "wrong record or one too many"
        return "change that should never happen"
