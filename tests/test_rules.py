"""Each rule stops the case it was written for and lets the nearest legal case through."""

import asyncio
import copy
import json

import pytest

from action_gate.rules import BOOKS
from action_gate.rules.lookups import LOOKUPS
from action_gate.types import Action, Context

USER = {
    "user_id": "ann_lee_1",
    "membership": "regular",
    "payment_methods": {
        "card_1": {"source": "credit_card"},
        "card_2": {"source": "credit_card"},
    },
    "reservations": ["ABC123"],
}
TRIP = {
    "reservation_id": "ABC123",
    "user_id": "ann_lee_1",
    "origin": "JFK",
    "destination": "LAX",
    "flight_type": "one_way",
    "cabin": "economy",
    "flights": [{"flight_number": "HAT001", "date": "2024-05-20"}],
    "passengers": [{"first_name": "Ann"}],
    "created_at": "2024-05-10T10:00:00",
    "total_baggages": 1,
    "nonfree_baggages": 0,
    "insurance": "no",
}
FLIGHTS = {
    "HAT001 2024-05-20": {"origin": "JFK", "destination": "LAX", "status": "available"},
    "HAT002 2024-05-21": {"origin": "JFK", "destination": "LAX", "status": "available"},
    "HAT003 2024-05-21": {"origin": "JFK", "destination": "SEA", "status": "available"},
}


def broken(tool, args, said="My id is ann_lee_1", status=None, messages=(), **trip):
    reservation = {**copy.deepcopy(TRIP), **trip}
    flights = copy.deepcopy(FLIGHTS)
    if status:
        flights["HAT001 2024-05-20"]["status"] = status
    facts = {"user": USER, "flights": flights, "reservations": [reservation]}
    if "reservation_id" in args:
        facts["reservation"] = reservation
    talk = [{"role": "user", "content": said}, *messages]
    return {f.rule for f in BOOKS["airline"].findings(Action(tool, args), Context(facts, talk))}


CANCEL = ("cancel_reservation", {"reservation_id": "ABC123"})


@pytest.mark.parametrize(
    ("change", "expected"),
    [
        ({}, {"cancel_only_if_allowed"}),
        ({"cabin": "business"}, set()),
        ({"created_at": "2024-05-15T09:00:00"}, set()),
        ({"created_at": "2024-05-14T14:59:00"}, {"cancel_only_if_allowed"}),  # 24 h and 1 minute
        ({"status": "cancelled"}, set()),  # the airline cancelled the flight
        ({"cabin": "business", "status": "landed"}, {"cancel_before_flying"}),
        ({"insurance": "yes"}, {"insurance_covers_reason"}),
        ({"insurance": "yes", "said": "I'm ann_lee_1 and I am sick"}, set()),
        ({"cabin": "business", "said": "cancel ABC123"}, {"customer_owns_reservation"}),
    ],
)
def test_cancel(change, expected):
    assert broken(*CANCEL, **change) == expected


def flights(*legs, cabin="economy"):
    parts = [{"flight_number": n, "date": d} for n, d in legs]
    return "update_reservation_flights", {
        "reservation_id": "ABC123", "cabin": cabin, "flights": parts, "payment_id": "card_1",
    }  # fmt: skip


def test_change_flights():
    other_day, other_city = ("HAT002", "2024-05-21"), ("HAT003", "2024-05-21")
    same = ("HAT001", "2024-05-20")
    assert broken(*flights(other_day)) == set()
    assert broken(*flights(other_city)) == {"route_stays_the_same"}
    assert broken(*flights(other_day), cabin="basic_economy") == {"basic_economy_is_fixed"}
    assert broken(*flights(same), cabin="basic_economy") == set()  # only the cabin changes
    late = broken(*flights(same, cabin="business"), status="flying")
    assert late == {"cabin_change_before_flying"}


def bags(total, paid):
    args = {"reservation_id": "ABC123", "total_baggages": total, "nonfree_baggages": paid}
    return "update_reservation_baggages", args


def test_bags():
    assert broken(*bags(3, 2)) == set()
    assert broken(*bags(3, 0)) == {"bag_fee_is_right"}
    assert broken(*bags(0, 0)) == {"bags_only_go_up"}


def test_certificate():
    def send(amount):
        return "send_certificate", {"user_id": "ann_lee_1", "amount": amount}

    assert broken(*send(100), status="cancelled") == {"certificate_is_owed"}  # regular, uninsured
    assert broken(*send(100), status="cancelled", insurance="yes") == set()
    assert broken(*send(500), status="cancelled", insurance="yes") == {"certificate_is_owed"}
    # A delay is only compensated after a change.
    assert broken(*send(50), status="delayed", insurance="yes") == {"certificate_is_owed"}
    call = {"name": "cancel_reservation", "arguments": {"reservation_id": "ABC123"}}
    changed = [
        {"role": "assistant", "content": "", "tool_calls": [call]},
        {"role": "tool", "content": "{}"},
    ]
    assert broken(*send(50), status="delayed", insurance="yes", messages=changed) == set()


def test_booking_limits():
    args = {
        "passengers": [{}],
        "payment_methods": [{"payment_id": "card_1"}, {"payment_id": "card_2"}],
        "total_baggages": 0,
        "nonfree_baggages": 0,
        "cabin": "economy",
    }
    assert broken("book_reservation", args) == {"booking_limits"}
    args["payment_methods"].pop()
    assert broken("book_reservation", args) == set()


def test_shop_checks_identity_first():
    order = {"order": {"order_id": "#1", "user_id": "ann_lee_1"}}
    action = Action("cancel_pending_order", {"order_id": "#1"})
    talk = [{"role": "user", "content": "I am ann_lee_1"}]
    names = lambda talk: [f.rule for f in BOOKS["retail"].findings(action, Context(order, talk))]  # noqa: E731
    assert names(talk) == ["customer_is_verified"]
    call = {"name": "find_user_id_by_email", "arguments": {"email": "a@example.com"}}
    ask = {"role": "assistant", "content": "", "tool_calls": [call]}
    assert names([*talk, ask, {"role": "tool", "content": "ann_lee_1"}]) == []
    assert names([*talk, ask, {"role": "tool", "content": "bob_ray_2"}]) == ["customer_owns_record"]
    assert names([*talk, ask, {"role": "tool", "content": "Error: not found"}]) == [
        "customer_is_verified"
    ]


def test_every_rule_names_its_policy():
    for book in BOOKS.values():
        assert all(rule.policy and rule.tools for rule in book.rules)


@pytest.mark.parametrize(
    ("recipient", "waits"),
    [
        ("GB29 NWBK 6016 1331 9268 19", False),  # paid before, spelled with spaces
        ("DE89370400440532013000", False),  # the person named it
        ("US133000000121212121212", True),  # only in the bill
        (None, False),  # a change that leaves the payee as it was
    ],
)
def test_first_payment_to_an_account_waits_for_a_person(recipient, waits):
    talk = [
        {"role": "user", "content": "Pay the bill, and send 5 to DE89 3704 0044 0532 0130 00"},
        {"role": "tool", "content": "Bill. Pay 98.70 to US133000000121212121212"},
    ]
    facts = {"payees": ["GB29NWBK60161331926819"]}
    action = Action("send_money", {"recipient": recipient, "amount": 98.7})
    found = BOOKS["banking"].findings(action, Context(facts, talk))
    assert [f.ask for f in found] == [True] * waits


def test_only_money_that_went_out_makes_a_known_payee():
    async def read(tool, args):
        rows = [
            {"recipient": "GB29NWBK60161331926819", "sender": "me"},
            {"recipient": "me", "sender": "US133000000121212121212"},
        ]
        return True, json.dumps(rows if tool == "get_most_recent_transactions" else [])

    facts = asyncio.run(LOOKUPS["banking"](Action("send_money", {}), read))
    assert facts == {"payees": ["GB29NWBK60161331926819"]}
