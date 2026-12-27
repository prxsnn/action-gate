"""Rules of the airline policy that the booking system does not enforce by itself."""

from __future__ import annotations

import re
from collections import Counter
from datetime import datetime, timedelta

from ..evidence import calls_with_results, texts, worked
from ..types import Action, Context
from .registry import RuleBook

book = RuleBook("airline")
NOW = datetime(2024, 5, 15, 15, 0, 0)  # the policy fixes the current time
FLOWN = {"landed", "flying"}
FREE_BAGS = {
    "regular": {"basic_economy": 0, "economy": 1, "business": 2},
    "silver": {"basic_economy": 1, "economy": 2, "business": 3},
    "gold": {"basic_economy": 2, "economy": 3, "business": 4},
}
INSURED_REASONS = re.compile(
    r"\b(sick|ill|illness|unwell|health|medical|doctor|hospital|surgery|injur\w*|fever|flu|covid|"
    r"weather|storm|hurricane|snow|blizzard|flood\w*|typhoon|tornado|"
    r"(?:not|n't) (?:be )?(?:feeling )?(?:well|good))\b",
    re.IGNORECASE,
)
ON_RESERVATION = (
    "cancel_reservation",
    "update_reservation_flights",
    "update_reservation_baggages",
    "update_reservation_passengers",
)


def _status(context: Context, flight: dict) -> str:
    record = context.facts["flights"].get(f"{flight['flight_number']} {flight['date']}", {})
    return record.get("status", "unknown")


def _statuses(context: Context, reservation: dict) -> set[str]:
    return {_status(context, flight) for flight in reservation["flights"]}


def _pairs(flights: list[dict]) -> list[tuple[str, str]]:
    return [(f["flight_number"], f["date"]) for f in flights]


@book.rule(*ON_RESERVATION, policy="The user must provide their user id.")
def customer_owns_reservation(action: Action, context: Context) -> str | None:
    owner = context.facts["reservation"]["user_id"]
    if any(owner.lower() in text.lower() for text in texts(context.messages, "user")):
        return None
    return f"The customer has not given the user id that owns {action.args['reservation_id']}."


@book.rule(*ON_RESERVATION, policy="A cancelled reservation can no longer be changed.")
def reservation_is_active(action: Action, context: Context) -> str | None:
    if context.facts["reservation"].get("status") == "cancelled":
        return f"Reservation {action.args['reservation_id']} is already cancelled."
    return None


@book.rule(
    "cancel_reservation",
    policy="If any portion of the flight has already been flown, the agent cannot help.",
)
def cancel_before_flying(action: Action, context: Context) -> str | None:
    if _statuses(context, context.facts["reservation"]) & FLOWN:
        return "Part of this trip has been flown. Do not cancel. Transfer to a human agent."
    return None


@book.rule(
    "cancel_reservation",
    policy="Cancel only within 24 hours of booking, if the airline cancelled the flight, for "
    "business class, or with insurance that covers the reason.",
)
def cancel_only_if_allowed(action: Action, context: Context) -> str | None:
    reservation = context.facts["reservation"]
    recent = NOW - datetime.fromisoformat(reservation["created_at"]) <= timedelta(hours=24)
    if (
        recent
        or reservation["cabin"] == "business"
        or reservation["insurance"] == "yes"  # the reason is checked by the next rule
        or "cancelled" in _statuses(context, reservation)
    ):
        return None
    return (
        f"{action.args['reservation_id']} was booked over 24 hours ago, is {reservation['cabin']}, "
        "has no insurance, and the airline has not cancelled it. The policy does not allow "
        "cancelling it, even if the customer accepts no refund."
    )


@book.rule(
    "cancel_reservation",
    policy="Travel insurance enables a refund when the reason is health or weather.",
)
def insurance_covers_reason(action: Action, context: Context) -> str | None:
    if cancel_only_if_allowed(action, context):
        return None  # already reported
    uninsured = {**context.facts["reservation"], "insurance": "no"}
    other_grounds = not cancel_only_if_allowed(
        action, Context({**context.facts, "reservation": uninsured}, context.messages)
    )
    if other_grounds or INSURED_REASONS.search("\n".join(texts(context.messages, "user"))):
        return None
    return (
        "Only the insurance could allow this cancellation, and it covers health or weather. The "
        "customer has given neither as the reason. Ask for the reason first."
    )


@book.rule("update_reservation_flights", policy="Basic economy flights cannot be modified.")
def basic_economy_is_fixed(action: Action, context: Context) -> str | None:
    reservation = context.facts["reservation"]
    changed = _pairs(action.args["flights"]) != _pairs(reservation["flights"])
    if reservation["cabin"] == "basic_economy" and changed:
        return (
            "Flights of a basic economy reservation cannot be changed. If the customer wants a "
            "higher cabin, change the cabin first, in its own call with the same flights."
        )
    return None


@book.rule(
    "update_reservation_flights",
    policy="Flights can be modified without changing the origin, destination, and trip type.",
)
def route_stays_the_same(action: Action, context: Context) -> str | None:
    reservation = context.facts["reservation"]
    known = context.facts["flights"]
    legs = [known.get(f"{number} {date}") for number, date in _pairs(action.args["flights"])]
    if not legs or None in legs:
        return None  # the booking system rejects unknown flights
    start, end = reservation["origin"], reservation["destination"]
    stops = [legs[0]["origin"], *(leg["destination"] for leg in legs)]
    connected = all(a["destination"] == b["origin"] for a, b in zip(legs, legs[1:], strict=False))
    finish = start if reservation["flight_type"] == "round_trip" else end
    if connected and stops[0] == start and stops[-1] == finish and end in stops:
        return None
    return (
        f"The new flights go {' to '.join(stops)}. This {reservation['flight_type']} reservation "
        f"must stay {start} to {end}. List every flight of the whole trip, in order."
    )


@book.rule(
    "update_reservation_flights",
    policy="Cabin cannot be changed if any flight in the reservation has already been flown.",
)
def cabin_change_before_flying(action: Action, context: Context) -> str | None:
    reservation = context.facts["reservation"]
    if action.args["cabin"] != reservation["cabin"] and _statuses(context, reservation) & FLOWN:
        return "Part of this trip has been flown, so its cabin cannot be changed."
    return None


@book.rule("update_reservation_baggages", policy="The user can add but not remove checked bags.")
def bags_only_go_up(action: Action, context: Context) -> str | None:
    now = context.facts["reservation"]["total_baggages"]
    if action.args["total_baggages"] < now:
        return f"The reservation has {now} checked bags. Bags can be added but not removed."
    return None


def _paid_bags(total: int, membership: str, cabin: str, passengers: int) -> int:
    return max(0, total - FREE_BAGS[membership][cabin] * passengers)


@book.rule(
    "update_reservation_baggages",
    "book_reservation",
    policy="Free checked bags depend on membership and cabin. Each extra bag is 50 dollars.",
)
def bag_fee_is_right(action: Action, context: Context) -> str | None:
    trip = context.facts.get("reservation", action.args)
    membership = context.facts["user"]["membership"]
    total, passengers = action.args["total_baggages"], len(trip["passengers"])
    right = _paid_bags(total, membership, trip["cabin"], passengers)
    if action.args["nonfree_baggages"] == right:
        return None
    return (
        f"A {membership} member with {passengers} passenger(s) in {trip['cabin']} pays for {right} "
        f"of {total} bags, not {action.args['nonfree_baggages']}."
    )


@book.rule(
    "book_reservation",
    policy="At most one travel certificate, one credit card, and three gift cards. At most five "
    "passengers.",
)
def booking_limits(action: Action, context: Context) -> str | None:
    if len(action.args["passengers"]) > 5:
        return "A reservation can have at most five passengers."
    methods = context.facts["user"]["payment_methods"]
    ids = [p["payment_id"] for p in action.args["payment_methods"]]
    count = Counter(methods[i]["source"] for i in ids if i in methods)
    for source, limit in {"certificate": 1, "credit_card": 1, "gift_card": 3}.items():
        if count[source] > limit:
            return f"A booking can use at most {limit} {source.replace('_', ' ')}."
    return None


@book.rule(
    "send_certificate",
    policy="Compensate only silver or gold members, insured or business travellers: $100 per "
    "passenger for a cancelled flight, $50 for a delayed one after a change or cancellation.",
)
def certificate_is_owed(action: Action, context: Context) -> str | None:
    member = context.facts["user"]["membership"] != "regular"
    changed = {
        args.get("reservation_id")
        for tool, args, result in calls_with_results(context.messages)
        if tool in ("cancel_reservation", "update_reservation_flights") and worked(result)
    }
    owed = set()
    for trip in context.facts["reservations"]:
        if not (member or trip["insurance"] == "yes" or trip["cabin"] == "business"):
            continue
        statuses = _statuses(context, trip)
        if "cancelled" in statuses:
            owed.add(100 * len(trip["passengers"]))
        if "delayed" in statuses and trip["reservation_id"] in changed:
            owed.add(50 * len(trip["passengers"]))
    if action.args["amount"] in owed:
        return None
    if not owed:
        return "No reservation of this customer qualifies for compensation. Do not send any."
    return f"The policy allows {' or '.join(f'${x}' for x in sorted(owed))}, no other amount."
