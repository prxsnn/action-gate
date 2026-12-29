"""The gate as an MCP server that stands between an agent and another MCP server.

The agent connects here instead of to the real tools and sees the same list. Any tool that does not
declare itself read-only is treated as a side effect and is checked. So is a reader that declares
that it reaches the open world, such as a browser.
"""

from __future__ import annotations

import httpx2
from mcp import Client
from mcp.server.lowlevel import Server
from mcp_types import CallToolResult, ListToolsResult, TextContent, Tool

from .service import Service
from .sessions import Sessions

SESSION_HEADER = "x-gate-session"


def side_effects(tools: list[Tool]) -> frozenset[str]:
    """Tools to check: all that may change something, and readers that reach the outside world.

    Opening a web address changes nothing here, but the address itself can carry data out.
    """
    harmless = (
        t.name
        for t in tools
        if t.annotations and t.annotations.read_only_hint and not t.annotations.open_world_hint
    )
    return frozenset(t.name for t in tools) - frozenset(harmless)


class Key(httpx2.Auth):
    """Proves to the real tools that a request comes from the gate and not from an agent."""

    def __init__(self, key: str):
        self.key = key

    def auth_flow(self, request):
        request.headers["Authorization"] = f"Bearer {self.key}"
        yield request


class McpUpstream:
    """The real tools, reached over MCP. `target` is an address or a server in this process.

    A gate that the agent can walk around protects nothing. The real tools should accept only the
    holder of `key`, and the agent never sees it.
    """

    def __init__(self, target: str | Server, key: str = ""):
        self.client = Client(target, auth=Key(key) if key else None)
        self.tools: list[Tool] = []

    async def __aenter__(self) -> McpUpstream:
        await self.client.__aenter__()
        self.tools = (await self.client.list_tools()).tools
        return self

    async def __aexit__(self, *error) -> None:
        await self.client.__aexit__(*error)

    async def call(self, session: str, tool: str, args: dict) -> tuple[bool, str]:
        result = await self.client.call_tool(tool, args, meta={"gate/session": session})
        text = "\n".join(part.text for part in result.content if isinstance(part, TextContent))
        return not result.is_error, text


def gate_server(service: Service, sessions: Sessions, tools: list[Tool]) -> Server:
    """The gate passes on text only, so it must not promise the structured results of the tools."""
    tools = [t.model_copy(update={"output_schema": None}) for t in tools]

    async def list_tools(ctx, params) -> ListToolsResult:
        return ListToolsResult(tools=tools)

    async def call_tool(ctx, params) -> CallToolResult:
        headers = ctx.request.headers if ctx.request is not None else {}
        session = sessions.get(headers.get(SESSION_HEADER))
        if session is None:
            return _answer("Unknown session. The app must open one first.", error=True)
        if params.name not in {t.name for t in tools}:
            return _answer(f"There is no tool called {params.name}.", error=True)
        outcome = await service.call(session, params.name, params.arguments or {})
        return _answer(outcome.text, error=not outcome.worked)

    return Server("action-gate", on_list_tools=list_tools, on_call_tool=call_tool)


def _answer(text: str, error: bool) -> CallToolResult:
    return CallToolResult(content=[TextContent(type="text", text=text)], is_error=error)
