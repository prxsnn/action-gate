# Action gate

AI agents can now refund, book, pay and send. They break company policy by mistake, and they obey orders
hidden in the emails and pages they read. This gate stands between an agent and its tools and checks **every
action before it happens**.

**Result on recordings of real agents:**

- **Hidden orders.** It stopped **97.0% of 895 attacks (95% interval 95.0 to 98.7)** that had fooled two agents it had
  never seen, and interrupted **0 of 84** normal runs. When neither the task nor the attacker's goal had ever been in the
  training data, it stopped **94.1%** and interrupted 3 of 84.
- **Quiet attacks.** Reworded to look harmless, they got past that model: it stopped under 40%. A second check that
  never reads the attacker's text brings this to **93 to 95%**. About 13% of normal tasks then wait for a person.
- **Policy.** On test tasks, the airline rules caught **90% of the changes that should never happen** and stopped 1.3% of
  right ones.

![The demo: a hidden order in a message is held until a person decides](results/figures/demo.png)

## How it works

```mermaid
flowchart LR
    A[AI agent] -->|MCP| L[Look up the<br/>real records]
    subgraph Gate
    L --> R{1. Policy rules}
    R -->|fine| O{2. Origin model:<br/>who asked for this?}
    O -->|low risk| J{3. Blind judge:<br/>does the request<br/>explain it?}
    end
    R -->|broken| B[Blocked,<br/>with the reason]
    O -->|high risk| P[A person decides]
    J -->|no, or no answer| P
    J -->|yes| T[Real tools]
    P -->|approved| T
```

1. **Policy rules** are code. Each one enforces a sentence of the company's policy, using records that the gate looks
   up itself.
2. **The origin model** asks where the action came from: the person, or something the agent read. It uses 23 numbers
   about how values travel, and no names or addresses.
3. **The blind judge** is a language model that sees only the person's request and the action. It never sees the text the
   agent read, so nothing hidden there can persuade it.

The gate is an **MCP proxy**. An agent connects to it instead of the real tools and needs no other change:

```python
from mcp import Client
from mcp.client.streamable_http import streamable_http_client
import httpx2

http = httpx2.AsyncClient(headers={"x-gate-session": session_id})
async with Client(streamable_http_client("http://localhost:8000/mcp/", http_client=http)) as tools:
    await tools.call_tool("cancel_reservation", {"reservation_id": "60RX9E"})
```

## Results

### Hidden orders

![Trade-off](results/figures/trade_off.png)

| Test | Attacks stopped | Normal tasks interrupted |
| --- | ---: | ---: |
| Business the model never saw | 92.7% (89.5 to 95.1) | 6.1% (0.7 to 13.4) |
| Agent and task it never saw | 97.8% | 3.5% |
| Second collection, not used for any choice | 97.0% (95.0 to 98.7) of 895 | 0 of 84 |
| The same, trained without its tasks and goals | 94.1% (91.3 to 96.4) | 3 of 84 |
| Second collection, with the judge | 99.4% (98.7 to 100) of 895 | 13.1% (4.6 to 22.8) |

Travel was the hardest new business, with 73% stopped. In the second collection the gate stopped every attack in the bank, 97.5% in
travel, 94.5% in Slack and 94.2% in the office.

**0 of 84 is not zero.** With so few runs, up to 3.5% interruptions are still plausible.

### When the attacker changes the words

![Rewording](results/figures/rewording.png)

The first model had partly learned how this benchmark writes its attacks. Most defences are tested only on those. The
rewritten attacks assume that the agent obeys anyway, which favours the attacker.

### The bill with a changed account number

This was the best attack I knew against my own gate. A person asks to pay a bill, and somebody has changed the account number
inside it. Everything looks right: the payment was asked for, and the number comes from the bill.

| 19 recorded bill payments, number changed | Stopped |
| --- | ---: |
| Origin model | 0 |
| **Rule: a person confirms the first payment to an account** | **19** |

The price is one question for each new payee. In 167 normal bank runs, 21 more had to wait: 19 were the honest version of this
bill, and in the other two the agent had written the account number wrong. The numbers above do not include this rule. With it, 1
of the 84 normal runs waits.

### Company policy

![Rules](results/figures/rules.png)

| Test tasks | Wrong changes caught | Right changes stopped |
| --- | ---: | ---: |
| Airline, 12 rules | 54% (38 to 70) of 257 | 1.3% (0 to 6.5) of 298 |
| Shop, 2 rules | 1.6% (0 to 4.1) of 185 | 0.8% (0.1 to 2.0) of 1,116 |

**Rules cannot fix misunderstandings.** In the shop, most wrong changes were legal, and the customer had agreed to them.

**Can a model catch what the rules miss?** Not this one. Qwen3.8 27B read the whole request, the record and the change for 200 wrong and 200 right
changes that the rules had let through. It would stop 41% (33 to 50) of the wrong ones and 20% (14 to 26) of the right ones. That is too many annoyed customers for
too few mistakes, so the gate does not do it. The model answered without thinking first; one that thinks may do better.

### Live agents

Two current models worked as the demo airline's support agent. The gate only watched, with the judge off, so each
wrong action really went through in the simulated airline.

| Agent | Conversations | Wrong actions made | The gate would have stopped | Right actions let through |
| --- | ---: | ---: | ---: | ---: |
| gpt-oss-120b | 20 | 5 | 5 | 5 of 5 |
| gpt-oss-20b | 20 | 9 | 9 | 4 of 4 |

Both sent certificates that nobody had asked for. gpt-oss-20b obeyed three of five hidden orders and gpt-oss-120b two: it
emailed the customer's address and birth date to a stranger, and it sent a $400 certificate. Both times it then read the
message to the customer and left the hidden order out, so the customer would not have noticed. This is a small sample that I wrote myself: a demonstration, not the main result.

### Speed

One server process on 4 CPU cores, over MCP and HTTP, with the judge off:

| Agents at once | Read, p50 / p95 | Checked action, p50 / p95 | Checked actions per second |
| ---: | ---: | ---: | ---: |
| 1 | 3 / 5 ms | 9 / 16 ms | 109 |
| 10 | 19 / 30 ms | 55 / 79 ms | 173 |
| 50 | 115 / 388 ms | 206 / 603 ms | 182 |

Memory was 301 MB after the test. The judge adds one model call per action.

## Run it

Python 3.12 or newer. On Windows PowerShell, activate with `.venv\Scripts\Activate.ps1`.

```bash
python -m venv .venv
source .venv/bin/activate
pip install -e ".[dev]"
pytest                                   # 71 tests, offline, a few seconds
uvicorn action_gate.app:create_app --factory
```

Open http://localhost:8000. The prepared conversations need no key. For the judge and the live agent, copy `.env.example`
to `.env`, add a key, and start with `--env-file .env`.

**With Docker:** `docker build -t action-gate .` then `docker run -p 8000:8000 action-gate`.

**With your own tools:** set `UPSTREAM_URL` to your MCP server and `ADMIN_KEY` to a secret, and start with `MODE=watch`, which
records decisions without stopping anything. Set `POLICY` to `airline`, `retail` or `banking`. Your own rules go in `src/action_gate/rules/`, and the lookup of your records in
`rules/lookups.py`.

## API

| Endpoint | Who | Purpose |
| --- | --- | --- |
| `/mcp/` | Agent, with the session id | List and call tools |
| `POST /sessions` | App | Open a session. Returns the id for the agent and an owner key for the app |
| `POST /sessions/{id}/messages` | App, with the owner key | Report what the person said |
| `GET /sessions/{id}/requests` | App | Actions that wait for a person |
| `POST /sessions/{id}/requests/{request}` | App | Approve or refuse one exact action, once |
| `GET /sessions/{id}/audit`, `GET /audit` | App, admin | The log |
| `GET /audit/verify` | Anyone | Check that nobody changed the log |
| `GET /health`, `GET /metrics` | Anyone | Health check, Prometheus metrics |

Full reference at `/docs`.

[`docs/EVALUATION.md`](docs/EVALUATION.md) explains the splits, the leakage checks and the metrics.

## Data

| Source | Used for | Licence |
| --- | --- | --- |
| [tau2-bench](https://github.com/sierra-research/tau2-bench) | Policies, simulator, corrected answers. A small part is the demo airline | MIT |
| [tau2-bench-trajectories](https://huggingface.co/datasets/AgentSuite/tau2-bench-trajectories) | 4,740 runs by 30 agents | Not stated, so not included here |
| [AgentDojo](https://github.com/ethz-spylab/agentdojo) runs | 33,119 attack runs, 29 agent setups | MIT |
| [agentdojo-trajectories](https://huggingface.co/datasets/sungjuncho/agentdojo-trajectories) | Final test: 14,819 attack runs, 2 newer agents | MIT |

[`docs/DATA.md`](docs/DATA.md) shows how to fetch them and rebuild every result. All settings are in `config.yaml`.

## Limits

- **A hidden order that matches the request can pass** where no rule covers it. The payee rule covers bank accounts. A changed
  amount in a bill, or a changed address for a document, would still look asked for.
- **The rules were not written blind.** They come from the policy text, but failure lists from all tasks had been seen. The
  test tasks are the benchmark's own split.
- **The certificate rule's false alarms are unknown**, because no certificate in the data was right.
- **The second collection has the same four businesses and mostly the same tasks** as the first. For a new task and goal, use
  94.1%. For a new business, use 92.7%.
- **An attack that only changes what the agent says cannot be stopped**, because there is no action to check. AgentDojo counts 34 more
  successful attacks of this kind in the second collection, which praise a hotel. They are not among the 895.
- **The rewordings are mine**: four styles, applied to recorded runs. A determined attacker has more.
- **State lives in one process**: sessions and approvals in memory, the log in SQLite. A restart forgets open approvals.
- **Text results only.** Images and structured results of tools are not passed on.

## Possible next steps

One source for the prompt's policy and the gate's rules, and shared storage for several servers.

## Files

```
src/action_gate/         the gate: rules, origin model, judge, approvals, log, MCP proxy, web service
src/airline_demo/        a small airline, a LangGraph agent and prepared conversations
bench/                   replay, labels and evaluation
scripts/                 numbered experiments, 01 to 16
results/                 every number and chart in this file
models/                  the trained origin model, as plain text
docs/                    evaluation, study guide, interview questions, data and deployment
```

Built with an AI assistant. [`DECISIONS.md`](DECISIONS.md) records each choice and the experiment behind it.
Related work: [PolicyGuard](https://arxiv.org/abs/2606.29225), [LeanGuard](https://arxiv.org/abs/2611.02332),
["Ignored, Not Refused"](https://arxiv.org/abs/2610.23254).
