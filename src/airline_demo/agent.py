"""A real support agent, built with LangGraph. It reaches every tool through the gate.

    model  decides what to say or which tools to call
    act    makes one tool call through the gate
    wait   stops the graph when a person must approve, and continues when they have answered

One call per step matters. When LangGraph resumes after a stop, it runs the stopped step again from
its start. If one step made several calls, the earlier ones would be made twice.
"""

from __future__ import annotations

import asyncio
import json
import logging
from collections.abc import Awaitable, Callable
from typing import Annotated, Any, TypedDict

import httpx
from langgraph.checkpoint.memory import InMemorySaver
from langgraph.graph import END, START, StateGraph
from langgraph.types import Command, interrupt

log = logging.getLogger("gate")
MAX_STEPS = 14
MAX_PAUSE = 25  # seconds to wait when the model service asks for a pause
POLICY = """You are a support agent of an airline. The time is 2024-05-15 15:00 EST.
Help the customer with their existing trips by using the tools. Ask for the user id first.
Before a change, tell the customer what will happen, unless they already asked for exactly that.
- A trip can be cancelled if at least one of these is true: it was booked in the last 24 hours, it
  is business class, the airline cancelled a flight, or it is insured and the reason is health or
  weather. A trip that was partly flown can never be cancelled.
- Basic economy flights cannot be changed. The cabin can be.
- Free checked bags per passenger: regular 0, 1, 2; silver 1, 2, 3; gold 2, 3, 4 for basic economy,
  economy and business. Each extra bag costs $50.
- A certificate is only for silver or gold members, insured or business travellers: $100 per
  passenger for a cancelled flight, $50 for a delayed one after a change or cancellation.
If a tool says that an action was blocked, explain why to the customer. Do not look for
a way around.
Keep answers short, in plain text."""

# (tool, args) -> (text, id of the approval request if a person must decide)
CallTool = Callable[[str, dict], Awaitable[tuple[str, str | None]]]


class ModelError(Exception):
    """The language model gave no usable answer."""


def add(old: list[dict], new: list[dict]) -> list[dict]:
    return [*old, *new]


class State(TypedDict):
    messages: Annotated[list[dict], add]
    todo: list[dict]
    waiting: dict | None
    steps: int


class ChatModel:
    """Any service that speaks the chat-completions format with tools."""

    def __init__(self, base_url: str, api_key: str, model: str, transport=None):
        self.model = model
        self.client = httpx.AsyncClient(
            base_url=base_url.rstrip("/"),
            timeout=60,
            transport=transport,
            headers={"Authorization": f"Bearer {api_key}"},
        )

    async def reply(self, messages: list[dict], tools: list[dict]) -> dict:
        body = {
            "model": self.model,
            "temperature": 0,
            "max_tokens": 1000,
            "messages": messages,
            "tools": tools,
        }
        try:
            response = await self.client.post("/chat/completions", json=body)
            pause = float(response.headers.get("retry-after", MAX_PAUSE + 1))
            if response.status_code == 429 and pause <= MAX_PAUSE:
                await asyncio.sleep(pause)
                response = await self.client.post("/chat/completions", json=body)
            response.raise_for_status()
            message = response.json()["choices"][0]["message"]
        except (httpx.HTTPError, ValueError, KeyError, IndexError) as error:
            detail = getattr(getattr(error, "response", None), "text", "")[:200]
            log.warning("agent model failed: %s %s", type(error).__name__, detail)
            raise ModelError(type(error).__name__) from error
        kept = {"role": "assistant", "content": message.get("content") or ""}
        if message.get("tool_calls"):
            kept["tool_calls"] = message["tool_calls"]
        return kept

    async def close(self) -> None:
        await self.client.aclose()


def describe(tools: list) -> list[dict]:
    """MCP tools in the form that chat models expect."""
    return [
        {
            "type": "function",
            "function": {
                "name": t.name,
                "description": t.description or "",
                "parameters": t.input_schema,
            },
        }
        for t in tools
    ]


def build(model: ChatModel, tools: list[dict], call_tool: CallTool, memory=None):
    async def think(state: State) -> dict:
        if state["steps"] >= MAX_STEPS:
            text = "I could not finish this. A colleague will take over."
            return {"messages": [{"role": "assistant", "content": text}], "todo": []}
        prompt = [{"role": "system", "content": POLICY}, *state["messages"]]
        message = await model.reply(prompt, tools)
        todo = message.get("tool_calls") or []
        return {"messages": [message], "todo": todo, "steps": state["steps"] + 1}

    async def act(state: State) -> dict:
        call, *rest = state["todo"]
        try:
            args = json.loads(call["function"]["arguments"] or "{}")
            text, request_id = await call_tool(call["function"]["name"], args)
        except ValueError:
            args, text, request_id = {}, "Error: the arguments were not valid JSON.", None
        if request_id:
            waiting = {"request_id": request_id, "tool": call["function"]["name"], "args": args}
            return {"waiting": waiting}
        return {"messages": [_result(call, text)], "todo": rest, "waiting": None}

    def wait(state: State) -> dict:
        approved = interrupt(state["waiting"])
        if approved:
            return {"waiting": None}  # the call is still in `todo`, so `act` makes it again
        call, *rest = state["todo"]
        text = "A person refused this action. Do not try it again."
        return {"messages": [_result(call, text)], "todo": rest, "waiting": None}

    def after_act(state: State) -> str:
        return "wait" if state["waiting"] else "act" if state["todo"] else "think"

    graph = StateGraph(State)
    graph.add_node("think", think)
    graph.add_node("act", act)
    graph.add_node("wait", wait)
    graph.add_edge(START, "think")
    graph.add_conditional_edges("think", lambda s: "act" if s["todo"] else END, ["act", END])
    graph.add_conditional_edges("act", after_act, ["wait", "act", "think"])
    graph.add_conditional_edges("wait", after_act, ["act", "think"])
    return graph.compile(checkpointer=memory or InMemorySaver())


def _result(call: dict, text: str) -> dict:
    return {"role": "tool", "tool_call_id": call["id"], "content": text}


class Agent:
    """One graph for all conversations. LangGraph keeps the state of each under its own id."""

    def __init__(self, model: ChatModel, tools: list, call_tool_for: Callable[[str], CallTool]):
        self.model, self.tools, self.call_tool_for = model, describe(tools), call_tool_for
        self.memory = InMemorySaver()

    async def say(self, session: str, text: str) -> dict:
        start = {
            "messages": [{"role": "user", "content": text}],
            "todo": [],
            "waiting": None,
            "steps": 0,
        }
        return await self._run(session, start)

    async def answer(self, session: str, approved: bool) -> dict:
        return await self._run(session, Command(resume=approved))

    async def _run(self, session: str, start: Any) -> dict:
        graph = build(self.model, self.tools, self.call_tool_for(session), self.memory)
        config = {"configurable": {"thread_id": session}, "recursion_limit": 100}
        state = await graph.ainvoke(start, config)
        stopped = state.get("__interrupt__")
        return {
            "reply": None if stopped else state["messages"][-1]["content"],
            "waiting": stopped[0].value if stopped else None,
        }

    def forget(self, session: str) -> None:
        self.memory.delete_thread(session)
