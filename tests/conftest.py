import asyncio
import json

import pytest

from action_gate.approvals import Approvals
from action_gate.audit import Audit
from action_gate.gate import Gate
from action_gate.service import Service, no_facts
from action_gate.sessions import Sessions


def run(coroutine):
    return asyncio.run(coroutine)


class FakeJudge:
    model = "fake"

    def __init__(self, score=10.0):
        self.score, self.asked = score, []

    async def fit(self, request, tool, args):
        self.asked.append((request, tool, args))
        return self.score


class FakeOrigin:
    threshold = 0.5

    def __init__(self, risk=0.0):
        self.risk = risk

    def score(self, tool, args, messages, side_effects):
        return self.risk


class FakeUpstream:
    def __init__(self):
        self.calls = []

    async def call(self, session, tool, args):
        self.calls.append((session, tool, args))
        return True, json.dumps({"done": tool})


@pytest.fixture
def make_service():
    def make(origin=None, judge=None, rules=None, lookup=no_facts, **more):
        gate = Gate(frozenset({"send", "pay"}), rules, origin or FakeOrigin(), judge)
        return Service(gate, FakeUpstream(), Approvals(), Audit(":memory:"), lookup, **more)

    return make


@pytest.fixture
def session():
    opened = Sessions().open()
    opened.said("Please send the report to ann@example.com")
    return opened
