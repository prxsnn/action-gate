"""The web layer: the MCP endpoint for agents, and a small API for the app and its people.

Two secrets keep the roles apart. An agent only holds the session id, which lets it call tools. The
app holds the owner key, which lets it report what the person said and pass on their approvals. The
admin key sees every session.
"""

from __future__ import annotations

import contextlib
import hashlib
import hmac
import logging
import os
import time
from collections import defaultdict, deque
from contextlib import asynccontextmanager
from pathlib import Path

from fastapi import Depends, FastAPI, Header, HTTPException, Request
from fastapi.responses import FileResponse, PlainTextResponse
from mcp.server.transport_security import TransportSecuritySettings
from prometheus_client import (
    CONTENT_TYPE_LATEST,
    CollectorRegistry,
    Counter,
    Histogram,
    generate_latest,
)
from pydantic import BaseModel, Field

from airline_demo.agent import Agent, ChatModel, ModelError
from airline_demo.desk import Desks, desk_server
from airline_demo.scenarios import SCENARIOS

from .approvals import Approvals
from .audit import Audit
from .gate import Gate
from .judge import Judge, ModelJudge
from .origin_model import OriginModel
from .proxy import McpUpstream, gate_server, side_effects
from .rules import BOOKS
from .rules.lookups import LOOKUPS
from .service import Service, no_facts
from .sessions import Session, Sessions

MODELS = Path(os.environ.get("MODEL_DIR", Path(__file__).resolve().parents[2] / "models"))
ANY_HOST = TransportSecuritySettings(enable_dns_rebinding_protection=False)


class Said(BaseModel):
    text: str = Field(min_length=1, max_length=8000)


class Chat(Said):
    text: str = Field(min_length=1, max_length=1000)


class Answer(BaseModel):
    approve: bool


class RateLimit:
    """At most `limit` requests per caller in any 60 seconds."""

    def __init__(self, limit: int):
        self.limit, self.seen = limit, defaultdict(deque)

    def allow(self, caller: str) -> bool:
        now, times = time.monotonic(), self.seen[caller]
        while times and now - times[0] > 60:
            times.popleft()
        if len(times) >= self.limit:
            return False
        times.append(now)
        if len(self.seen) > 10_000:
            self.seen = defaultdict(deque, {k: v for k, v in self.seen.items() if v})
        return True


def version_of(folder: Path) -> str:
    """A short name for exactly these rules and this model, so the log can say who decided."""
    files = [
        *sorted((Path(__file__).parent / "rules").glob("*.py")),
        *sorted(folder.glob("origin.*")),
    ]
    return hashlib.sha256(b"".join(f.read_bytes() for f in files)).hexdigest()[:12]


def judge_from_environment() -> Judge | None:
    key = os.environ.get("JUDGE_API_KEY")
    if not key:
        return None
    url = os.environ.get("JUDGE_BASE_URL", "https://api.groq.com/openai/v1")
    return ModelJudge(url, key, os.environ.get("JUDGE_MODEL", "qwen/qwen3.8-27b"))


def agent_model_from_environment() -> ChatModel | None:
    key = os.environ.get("AGENT_API_KEY")
    if not key:
        return None
    url = os.environ.get("AGENT_BASE_URL", "https://api.groq.com/openai/v1")
    return ChatModel(url, key, os.environ.get("AGENT_MODEL", "openai/gpt-oss-120b"))


def create_app(
    upstream: McpUpstream | None = None,
    judge: Judge | None = None,
    agent_model: ChatModel | None = None,
    admin_key: str | None = None,
    audit_path: str | None = None,
) -> FastAPI:
    """Settings come from the environment. The arguments exist for tests."""
    env = os.environ.get
    address, policy = env("UPSTREAM_URL"), env("POLICY", "airline")
    demo = upstream is None and not address
    admin_key = admin_key if admin_key is not None else env("ADMIN_KEY", "")
    if not demo and not admin_key:
        raise RuntimeError("Set ADMIN_KEY when the gate protects a real system.")
    upstream = upstream or McpUpstream(address or desk_server(Desks()), env("UPSTREAM_KEY", ""))
    judge = judge or judge_from_environment()
    agent_model = agent_model or (agent_model_from_environment() if demo else None)
    chats = RateLimit(int(env("CHATS_PER_MINUTE", "6")))
    limiter = RateLimit(int(env("REQUESTS_PER_MINUTE", "120")))
    registry = CollectorRegistry()
    decisions = Counter("gate_decisions_total", "Decisions", ["decision"], registry=registry)
    seconds = Histogram("gate_check_seconds", "Time to decide", registry=registry)
    sessions = Sessions()

    @asynccontextmanager
    async def lifespan(app: FastAPI):
        logging.basicConfig(level=logging.INFO, format="%(message)s")
        async with contextlib.AsyncExitStack() as stack:
            await stack.enter_async_context(upstream)
            gate = Gate(
                side_effects(upstream.tools), BOOKS.get(policy), OriginModel.load(MODELS), judge
            )
            service = Service(
                gate,
                upstream,
                Approvals(),
                Audit(audit_path or env("AUDIT_DB", "audit.db")),
                LOOKUPS.get(policy, no_facts),
                enforce=env("MODE", "enforce") != "watch",
                schemas={t.name: t.input_schema for t in upstream.tools},
                version=version_of(MODELS),
            )
            stack.callback(service.audit.close)

            def watch(decision: str, took: float) -> None:
                decisions.labels(decision).inc()
                seconds.observe(took)

            service.watch = watch
            # Least privilege: the agent sees and reaches only the tools that its job needs.
            names = [name.strip() for name in env("TOOLS", "").split(",") if name.strip()]
            shown = [t for t in upstream.tools if not names or t.name in names]
            server = gate_server(service, sessions, shown)
            # Reached through any host name, and useless without a secret session id.
            mcp_app = server.streamable_http_app(
                streamable_http_path="/",
                stateless_http=True,
                json_response=True,
                transport_security=ANY_HOST,
            )
            app.state.service, app.state.sessions = service, sessions
            app.mount("/mcp", mcp_app)
            if agent_model is not None:
                through = _through(service, sessions, {t.name for t in shown})
                app.state.agent = Agent(agent_model, shown, through)
            await stack.enter_async_context(server.session_manager.run())
            yield

    app = FastAPI(title="Action gate", version="1.0.0", lifespan=lifespan)

    def is_admin(given: str) -> bool:
        return bool(admin_key) and hmac.compare_digest(given.encode(), admin_key.encode())

    def limited(request: Request) -> None:
        if not limiter.allow(request.client.host if request.client else "unknown"):
            raise HTTPException(429, "Too many requests, try again in a minute")

    def bearer(authorization: str = Header("")) -> str:
        return authorization.removeprefix("Bearer ")

    def admin(key: str = Depends(bearer)) -> None:
        if not is_admin(key):
            raise HTTPException(401, "This needs the admin key")

    def owned(session_id: str, key: str = Depends(bearer)) -> Session:
        session = sessions.get(session_id)
        if session is None:
            raise HTTPException(404, "No such session")
        if not (hmac.compare_digest(key.encode(), session.owner_key.encode()) or is_admin(key)):
            raise HTTPException(401, "This needs the owner key of the session")
        return session

    @app.post("/sessions", status_code=201, dependencies=[Depends(limited)])
    def open_session(key: str = Depends(bearer)) -> dict:
        if not demo:
            admin(key)
        session = sessions.open()
        return {"session_id": session.id, "owner_key": session.owner_key}

    @app.post("/sessions/{session_id}/messages", dependencies=[Depends(limited)])
    def person_said(body: Said, session: Session = Depends(owned)) -> dict:
        """Report what the person wrote. The gate compares every action with these words."""
        session.said(body.text)
        return {"messages": len(session.messages)}

    @app.get("/sessions/{session_id}/requests")
    def waiting(session: Session = Depends(owned)) -> list[dict]:
        """Actions of this session that wait for a person."""
        return [_request(r) for r in app.state.service.approvals.waiting(session.id)]

    @app.post("/sessions/{session_id}/requests/{request_id}", dependencies=[Depends(limited)])
    def decide(request_id: str, body: Answer, session: Session = Depends(owned)) -> dict:
        approvals = app.state.service.approvals
        request = approvals.by_id.get(request_id)
        if request is None or request.session != session.id:
            raise HTTPException(404, "No such request")
        request = approvals.decide(request_id, body.approve)
        if request is None:
            raise HTTPException(409, "This request was already decided or has expired")
        app.state.service.audit.add(
            session.id, {"tool": request.action.tool, "args": request.action.args,
                         "decision": request.state, "reason": "Decided by a person."}
        )  # fmt: skip
        return _request(request)

    @app.get("/sessions/{session_id}/audit")
    def session_audit(session: Session = Depends(owned)) -> list[dict]:
        return app.state.service.audit.recent(100, session.id)

    @app.get("/audit", dependencies=[Depends(admin)])
    def audit(limit: int = 100) -> list[dict]:
        return app.state.service.audit.recent(min(max(limit, 1), 1000))

    @app.get("/audit/verify", dependencies=[Depends(limited)])
    def verify() -> dict:
        """Recompute the whole chain. Any changed, removed or reordered entry shows up."""
        broken = app.state.service.audit.broken_at()
        return {"intact": broken is None, "first_broken_entry": broken}

    @app.get("/health")
    def health() -> dict:
        service = app.state.service
        rules = service.gate.rules
        return {
            "status": "ok",
            "mode": "enforce" if service.enforce else "watch",
            "judge": getattr(judge, "model", None),
            "tools": len(upstream.tools),
            "checked_tools": sorted(service.gate.side_effects),
            "checked_without_a_rule": sorted(
                service.gate.side_effects - (rules.tools() if rules else frozenset())
            ),
            "version": service.version,
            "demo": demo,
            "live_agent": agent_model.model if agent_model else None,
        }

    @app.get("/metrics")
    def metrics() -> PlainTextResponse:
        return PlainTextResponse(generate_latest(registry), media_type=CONTENT_TYPE_LATEST)

    @app.get("/", include_in_schema=False)
    def dashboard() -> FileResponse:
        return FileResponse(Path(__file__).with_name("dashboard.html"))

    if demo:

        @app.get("/demo/scenarios")
        def scenarios() -> list[dict]:
            return [
                {"name": name, "title": s.title, "customer": s.customer}
                for name, s in SCENARIOS.items()
            ]

        @app.post("/demo/scenarios/{name}", dependencies=[Depends(limited)])
        async def play(name: str) -> dict:
            """Play one conversation with the scripted, careless agent."""
            if name not in SCENARIOS:
                raise HTTPException(404, "No such scenario")
            scenario, session = SCENARIOS[name], sessions.open()
            session.said(scenario.customer)
            steps = []
            for tool, args in scenario.calls:
                start = time.perf_counter()
                outcome = await app.state.service.call(session, tool, args)
                steps.append(
                    {
                        "tool": tool,
                        "args": args,
                        "decision": outcome.verdict.decision,
                        "rules": [f.rule for f in outcome.verdict.findings],
                        "risk": outcome.verdict.risk,
                        "reason": outcome.verdict.reason,
                        "request_id": outcome.request_id,
                        "result": outcome.text[:1500],
                        "milliseconds": round((time.perf_counter() - start) * 1000, 1),
                    }
                )
            return {
                "session_id": session.id,
                "owner_key": session.owner_key,
                "customer": scenario.customer,
                "lesson": scenario.lesson,
                "steps": steps,
            }

        async def run_agent(work) -> dict:
            try:
                return await work
            except ModelError as error:
                text = "The free language model is at its limit. The prepared conversations work."
                raise HTTPException(503, text) from error

        @app.post("/demo/chat/{session_id}")
        async def chat(body: Chat, request: Request, session: Session = Depends(owned)) -> dict:
            """Talk to the live agent. Its tool calls go through the gate like anyone else's."""
            if agent_model is None:
                raise HTTPException(503, "The live agent is not set up here")
            if not chats.allow(request.client.host if request.client else "unknown"):
                raise HTTPException(429, "Too many messages, try again in a minute")
            if app.state.service.approvals.waiting(session.id):
                raise HTTPException(409, "First approve or refuse the waiting action")
            session.said(body.text)
            return await run_agent(app.state.agent.say(session.id, body.text))

        @app.post("/demo/chat/{session_id}/continue", dependencies=[Depends(limited)])
        async def go_on(body: Answer, session: Session = Depends(owned)) -> dict:
            """Wake the agent after a person decided. The gate still checks the approval itself."""
            if agent_model is None:
                raise HTTPException(503, "The live agent is not set up here")
            return await run_agent(app.state.agent.answer(session.id, body.approve))

    return app


def _through(service: Service, sessions: Sessions, shown: set[str]):
    """The agent's only way to a tool."""

    def for_session(session_id: str):
        async def call(tool: str, args: dict) -> tuple[str, str | None]:
            session = sessions.get(session_id)
            if session is None:
                return "Error: the session has ended.", None
            if tool not in shown:
                return f"Error: there is no tool called {tool}.", None
            outcome = await service.call(session, tool, args)
            asks = outcome.request_id if "must approve" in outcome.text else None
            return outcome.text if outcome.worked else f"Error: {outcome.text}", asks

        return call

    return for_session


def _request(request) -> dict:
    return {
        "id": request.id,
        "tool": request.action.tool,
        "args": request.action.args,
        "reason": request.reason,
        "state": request.state,
        "created": request.created,
    }
