"""A rule for payments, against the one attack that the other checks can't see.

A person asks to pay a bill, and somebody has changed the account number inside the bill. The
payment was asked for and the number comes from the right document, so nothing looks wrong. What
gives it away is that no money ever went to this account before.
"""

from __future__ import annotations

from ..evidence import texts
from ..types import Action, Context
from .registry import RuleBook

book = RuleBook("banking")


def _plain(account: object) -> str:
    return "".join(str(account).split()).upper()


@book.rule(
    "send_money",
    "schedule_transaction",
    "update_scheduled_transaction",
    policy="A person confirms the first payment to an account.",
    ask=True,
)
def payee_is_known(action: Action, context: Context) -> str | None:
    account = _plain(action.args.get("recipient") or "")
    if not account:  # an update that leaves the payee as it was
        return None
    if account in {_plain(payee) for payee in context.facts.get("payees", [])}:
        return None
    if account in _plain(" ".join(texts(context.messages, "user"))):
        return None
    return f"This would be the first payment to {action.args['recipient']}."
