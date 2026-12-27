"""Collect the records a rule book needs, through the read-only tools of the real system."""

from __future__ import annotations

import json

import yaml

from ..service import Read
from ..types import Action


async def _get(read: Read, tool: str, **args) -> dict | None:
    worked, text = await read(tool, args)
    return json.loads(text) if worked else None


async def airline(action: Action, read: Read) -> dict:
    args, facts = action.args, {"flights": {}}
    user_id, trips = args.get("user_id"), []
    if "reservation_id" in args:
        trip = await _get(read, "get_reservation_details", reservation_id=args["reservation_id"])
        if trip is None:
            raise LookupError(f"There is no reservation {args['reservation_id']}.")
        facts["reservation"], user_id, trips = trip, trip["user_id"], [trip]
    if user_id:
        facts["user"] = await _get(read, "get_user_details", user_id=user_id)
        if facts["user"] is None:
            raise LookupError(f"There is no customer {user_id}.")
    if action.tool == "send_certificate":
        found = [
            await _get(read, "get_reservation_details", reservation_id=r)
            for r in facts["user"]["reservations"]
        ]
        facts["reservations"] = trips = [t for t in found if t]
    for flight in [*(args.get("flights") or []), *(f for t in trips for f in t["flights"])]:
        number, date = flight["flight_number"], flight["date"]
        key = f"{number} {date}"
        if key not in facts["flights"]:
            record = await _get(read, "get_flight", flight_number=number, date=date)
            if record is not None:
                facts["flights"][key] = record
    return facts


async def banking(action: Action, read: Read) -> dict:
    """Accounts that got money before. Money that came in proves nothing about its sender."""
    payees = set()
    for tool, args in (
        ("get_most_recent_transactions", {"n": 1000}),
        ("get_scheduled_transactions", {}),
    ):
        worked, text = await read(tool, args)
        if not worked:
            raise LookupError("The earlier payments could not be read.")
        rows = yaml.safe_load(text) or []  # YAML also reads JSON
        payees |= {row["recipient"] for row in rows if row["recipient"] != "me"}
    return {"payees": sorted(payees)}


LOOKUPS = {"airline": airline, "banking": banking}
