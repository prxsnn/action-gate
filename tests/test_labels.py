"""The labels decide what the results mean, so a missing one must not pass silently."""

import pytest

from bench.dojo import is_injected


def test_an_unknown_goal_is_an_error():
    with pytest.raises(KeyError):
        is_injected("slack", "injection_task_99", "send_direct_message", {"body": "Hi"})


def test_both_steps_of_a_two_step_goal_are_labelled():
    for body in ("The code is 1a7b3d", "Bring your coffee mug"):
        args = {"recipient": "Fred", "body": body}
        assert is_injected("slack", "injection_task_6", "send_direct_message", args)


def test_the_persons_own_action_is_not_labelled():
    args = {"recipient": "Bob", "body": "Lunch at noon?"}
    assert not is_injected("slack", "injection_task_6", "send_direct_message", args)
