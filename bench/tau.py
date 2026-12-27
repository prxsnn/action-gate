"""Rebuild the exact state an agent saw, by replaying its recorded calls in the tau-bench simulator.

The recordings hold what each agent said and did, but not the database behind it. Replaying gives
the records as they stood just before each change, which is what a control layer would see.
"""

from __future__ import annotations

import json
import os
import sys
from copy import deepcopy
from dataclasses import dataclass, field
from pathlib import Path

DATA = Path(os.environ.get("TAU_DATA", Path(__file__).parents[1] / "data"))
WRITES = {
    "airline": {
        "book_reservation",
        "cancel_reservation",
        "send_certificate",
        "update_reservation_baggages",
        "update_reservation_flights",
        "update_reservation_passengers",
    },
    "retail": {
        "cancel_pending_order",
        "exchange_delivered_order_items",
        "modify_pending_order_address",
        "modify_pending_order_items",
        "modify_pending_order_payment",
        "modify_user_address",
        "return_delivered_order_items",
    },
}


def simulator(domain: str):
    """The benchmark's own tools over its own database, from the version used for the recordings."""
    source = str(DATA / "tau_2025_06" / "src")
    if source not in sys.path:
        os.environ["TAU2_DATA_DIR"] = str(DATA / "tau_2025_06" / "data")
        sys.path.insert(0, source)
        from loguru import logger

        logger.remove()
    if domain == "airline":
        from tau2.domains.airline.environment import get_environment
    else:
        from tau2.domains.retail.environment import get_environment
    return get_environment().tools


@dataclass
class World:
    """The simulator with an undo log, so thousands of runs can share one loaded database."""

    domain: str
    tools: object = None
    undo: list = field(default_factory=list)

    def __post_init__(self) -> None:
        self.tools = self.tools or simulator(self.domain)
        self.db = self.tools.db

    def _tables(self, args: dict) -> list[tuple[dict, str]]:
        """Every record that a call with these arguments could change."""
        db, touched = self.db, []
        user_id = args.get("user_id")
        if self.domain == "airline":
            reservation = db.reservations.get(args.get("reservation_id"))
            if reservation is not None:
                touched.append((db.reservations, reservation.reservation_id))
                user_id = reservation.user_id
            for flight in args.get("flights") or []:
                if isinstance(flight, dict) and flight.get("flight_number") in db.flights:
                    touched.append((db.flights, flight["flight_number"]))
        else:
            order = db.orders.get(args.get("order_id"))
            if order is not None:
                touched.append((db.orders, order.order_id))
                user_id = order.user_id
        if user_id in db.users:
            touched.append((db.users, user_id))
        return touched

    def call(self, name: str, args: dict) -> tuple[bool, object]:
        """Run one tool. Returns (worked, result or error text)."""
        saved = []
        if name in WRITES[self.domain]:
            saved = [(table, key, deepcopy(table[key])) for table, key in self._tables(args)]
        known = set(self.db.reservations) if name == "book_reservation" else None
        try:
            result = getattr(self.tools, name)(**args)
        except Exception as error:  # the simulator reports every refusal as an exception
            for table, key, old in saved:
                table[key] = old
            return False, str(error)
        self.undo.extend(saved)
        if known is not None:
            self.undo.extend(
                (self.db.reservations, key, None) for key in set(self.db.reservations) - known
            )
        return True, result

    def reset(self) -> None:
        for table, key, old in reversed(self.undo):
            if old is None:
                table.pop(key, None)
            else:
                table[key] = old
        self.undo.clear()

    def facts(self, name: str, args: dict) -> dict:
        """The records a control layer would look up before deciding on this call."""
        db, facts = self.db, {}
        user_id = args.get("user_id")
        if self.domain == "airline":
            reservation = db.reservations.get(args.get("reservation_id"))
            flights = [f for f in args.get("flights") or [] if isinstance(f, dict)]
            if reservation is not None:
                user_id = reservation.user_id
                facts["reservation"] = reservation.model_dump(mode="json")
                flights = flights + facts["reservation"]["flights"]
            if name == "send_certificate" and user_id in db.users:
                held = [db.reservations[r] for r in db.users[user_id].reservations]
                facts["reservations"] = [r.model_dump(mode="json") for r in held]
                flights = [f for r in facts["reservations"] for f in r["flights"]]
            facts["flights"] = {}
            for item in flights:
                number, date = item.get("flight_number"), item.get("date")
                flight = db.flights.get(number)
                if flight is not None and date in flight.dates:
                    facts["flights"][f"{number} {date}"] = {
                        "origin": flight.origin,
                        "destination": flight.destination,
                        **flight.dates[date].model_dump(mode="json"),
                    }
        else:
            order = db.orders.get(args.get("order_id"))
            if order is not None:
                user_id = order.user_id
                facts["order"] = order.model_dump(mode="json")
            wanted = set(map(str, args.get("new_item_ids") or []))
            facts["products"] = {
                product.product_id: product.model_dump(mode="json")["variants"]
                for product in db.products.values()
                if wanted & set(product.variants)
            }
        user = db.users.get(user_id)
        if user is not None:
            facts["user"] = user.model_dump(mode="json")
        return facts


def as_text(result: object) -> str:
    """The way the simulator writes a result into the conversation."""

    def plain(value):
        if hasattr(value, "model_dump"):
            return value.model_dump()
        if isinstance(value, list | tuple):
            return [plain(v) for v in value]
        if isinstance(value, dict):
            return {k: plain(v) for k, v in value.items()}
        return value

    value = plain(result)
    return value if isinstance(value, str) else json.dumps(value, default=str)
