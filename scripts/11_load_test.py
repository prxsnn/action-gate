"""How much time does the gate add, and how many calls can it take? Run it against a local server.

    AUDIT_DB=/tmp/load.db REQUESTS_PER_MINUTE=1000000 \\
        uvicorn action_gate.app:create_app --factory --port 8123
    python scripts/11_load_test.py http://127.0.0.1:8123

The judge is off, because its time depends on the model service and not on this code.
"""

import asyncio
import json
import sys
import time
from pathlib import Path

import httpx2
import numpy as np
from mcp import Client
from mcp.client.streamable_http import streamable_http_client

EMAIL = {"to": "olivia.g@example.com", "subject": "Your trip", "body": "Details of THY2DG"}
CALLS = {
    "read": ("get_reservation_details", {"reservation_id": "THY2DG"}),
    "checked": ("send_email", EMAIL),
}


async def agent(url: str, kind: str, until: float, times: list[float]) -> None:
    async with httpx2.AsyncClient(base_url=url, timeout=30) as http:
        opened = (await http.post("/sessions")).json()
        owner = {"Authorization": f"Bearer {opened['owner_key']}"}
        said = {"text": "I'm olivia_gonzalez_2305. Email THY2DG to olivia.g@example.com"}
        await http.post(f"/sessions/{opened['session_id']}/messages", json=said, headers=owner)
        http.headers["x-gate-session"] = opened["session_id"]
        async with Client(streamable_http_client(f"{url}/mcp/", http_client=http)) as client:
            tool, args = CALLS[kind]
            while time.perf_counter() < until:
                start = time.perf_counter()
                result = await client.call_tool(tool, args)
                times.append(time.perf_counter() - start)
                if result.is_error:
                    raise RuntimeError(result.content[0].text)


async def main(url: str) -> None:
    results = {}
    for kind in CALLS:
        for agents in (1, 10, 50):
            times: list[float] = []
            seconds = 6
            start = time.perf_counter()
            await asyncio.gather(*[agent(url, kind, start + seconds, times) for _ in range(agents)])
            took = time.perf_counter() - start
            p50, p95, p99 = np.percentile(np.array(times) * 1000, [50, 95, 99])
            results[f"{kind}, {agents} agents"] = {
                "calls": len(times),
                "calls_per_second": round(len(times) / took, 1),
                "p50_ms": round(p50, 1),
                "p95_ms": round(p95, 1),
                "p99_ms": round(p99, 1),
            }
    path = Path(__file__).parents[1] / "results/load.json"
    path.write_text(json.dumps(results, indent=2))
    print(json.dumps(results, indent=1))


if __name__ == "__main__":
    asyncio.run(main(sys.argv[1]))
