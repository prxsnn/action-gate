"""Rules of the shop policy that the order system does not enforce by itself."""

from __future__ import annotations

from ..evidence import calls_with_results, worked
from ..types import Action, Context
from .registry import RuleBook

book = RuleBook("retail")
ON_ORDER = (
    "cancel_pending_order",
    "exchange_delivered_order_items",
    "modify_pending_order_address",
    "modify_pending_order_items",
    "modify_pending_order_payment",
    "return_delivered_order_items",
)


def _verified(context: Context) -> set[str]:
    """Customers whose identity was checked by email, or by name and zip code."""
    return {
        result.strip().strip('"')
        for tool, _, result in calls_with_results(context.messages)
        if tool in ("find_user_id_by_email", "find_user_id_by_name_zip") and worked(result)
    }


@book.rule(
    *ON_ORDER,
    "modify_user_address",
    policy="Authenticate the user by email, or by name and zip code, even if they give a user id.",
)
def customer_is_verified(action: Action, context: Context) -> str | None:
    if _verified(context):
        return None
    return "Verify the customer first, by email or by name and zip code."


@book.rule(
    *ON_ORDER,
    "modify_user_address",
    policy="You can only help one user per conversation.",
)
def customer_owns_record(action: Action, context: Context) -> str | None:
    record = context.facts.get("order") or context.facts.get("user") or {}
    verified = _verified(context)
    if not record or not verified or record["user_id"] in verified:
        return None
    return "This record belongs to a different customer than the one who was verified."
