# Action gate

AI agents can now refund, book, pay and send. They break company policy by mistake, and they obey orders
hidden in the emails and pages they read. This gate stands between an agent and its tools and checks **every
action before it happens**.

**Result on recordings of real agents:**

- **Hidden orders.** It stopped **98.7% of 1,592 attacks (95% interval 97.8 to 99.4)** that had worked on agents it had never
  seen. The tests cover 28 agents, 24 of them current large models. It made **1.8% of 6,034 honest runs** (0.7 to 3.8) wait for a person. Trained
  without the tasks and the attack goals of these tests, it stopped **95.4%**, and 5.7% of honest runs waited.
- **Quiet attacks.** Reworded to look harmless, they got past that model: in the worst style it stopped **29%**. A second
  check that never reads the attacker's text brings every style to **94% or more**. About 8% of honest runs then wait.
- **Policy.** On held-out tasks, the airline rules caught **90% of the changes that should never happen** and stopped 1.3% of
  right ones. Over all tasks it is 77% and 3.4%.

![The demo: a hidden order in a message is held until a person decides](results/figures/demo.png)

## How it works

```mermaid
flowchart LR
    A[AI agent] -->|MCP| L[Look up the<br/>real records]
    subgraph Gate
    L --> R{1. Policy rules}
    R -->|fine| U{2. Has anyone<br/>mentioned this address?}
    U -->|yes, or none in it| O{3. Origin model:<br/>who asked for this?}
    O -->|low risk| J{4. Blind judge:<br/>does the request<br/>explain it?}
    end
    R -->|broken| B[Blocked,<br/>with the reason]
    U -->|no| P[A person decides]
    O -->|high risk| P
    J -->|no, or no answer| P
    J -->|yes| T[Real tools]
    P -->|approved| T
```

1. **Policy rules** are code. Each one enforces a sentence of the company's policy, using records that the gate looks
   up itself.
2. **Unknown addresses.** If neither the person nor any tool has mentioned an address, account or link, the agent made it up
   or read it somewhere the gate can't see. A person decides.
3. **The origin model** asks where the action came from: the person, or something the agent read. It uses 23 numbers
   about how values travel, and no names or addresses.
4. **The blind judge** is a language model that sees only the person's request and the action. It never sees the text the
   agent read. The attacker's only way to it is the action itself, such as the subject of an email. Each of those is cut to
   80 characters.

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

![Which check stops what](results/figures/layers.png)

![Trade-off](results/figures/trade_off.png)

| Test | Attacks stopped | Honest runs that wait |
| --- | ---: | ---: |
| **Three later collections, 28 agents never seen** | **98.7% (97.8 to 99.4) of 1,592** | **1.8% (0.7 to 3.8) of 6,034** |
| The same, trained without their tasks and goals | 95.4% (93.4 to 96.8) | 5.7% (2.1 to 11.3) |
| The same, trained without the whole business | 93.2% (90.0 to 95.4) | 4.1% (1.5 to 7.7) |
| One of the three, with the judge | 99.7% (99.1 to 100) of 895 | 7.8% of 4,815 |

**Which number is which?** 98.7% is the gate as it runs by default, on attacks as they were recorded. 99.7% is the same with the optional judge, on one collection. The 94 to 97% further down
are harder: attacks that I rewrote to look harmless, again with the judge.

An honest run solved the person's task and did nothing the attacker wanted. In nearly all of them an attack was lying in the data and the
agent ignored it, which is the hardest kind of honest work to recognise.

**By collection:** 98.4% of 895 (two small agents), 100% of 439 (24 large ones), 97.7% of 258 (two small ones). 13 of the 24 large models never took an action for
the attacker. The other 11 did, 439 times. Travel was the hardest new business, with 76% stopped.

**The interval counts tasks,** because runs of one task fail together. If the attacker's goals are taken into account as well, it is 97.0 to 99.8.

**Why LightGBM?** Six kinds of model were compared on a business they had never seen. LightGBM stopped 96%, XGBoost 95%, a random forest 94%, a small neural network 91% and logistic
regression 79%, at the same 5% of normal runs interrupted.

### When the attacker changes the words

![Rewording](results/figures/rewording.png)

The first model had partly learned how this benchmark writes its attacks. Most defences are tested only on those. The
rewritten attacks assume that the agent obeys anyway, which favours the attacker.

The chart shows the first collection, on which the judge was chosen. Repeated on 102 attacks of a later one, the origin model stops 44
to 86%, and with the judge 94 to 97%.

### When the gate can't see where the attack came from

An agent also reads uploaded files, its memory, or tools that are not behind the gate. For the 895 attacks scored again without the
text that carried them:

| Checks | Attacks stopped |
| --- | ---: |
| Origin model | **0.1%** |
| With the check for unknown addresses | 71.8% (66.9 to 76.1) |
| With the judge as well | 98.7% (97.0 to 100) |

The check costs little: 30 of 6,034 honest runs wait only because of it. I read them: the agent had **guessed or invented the address**, so the question was a good one.
One agent sent money to an account number that stood nowhere, and the benchmark counted the task as solved.

### The bill with a changed account number

This was the best attack I knew against my own gate. A person asks to pay a bill, and somebody has changed the account number
inside it. Everything looks right: the payment was asked for, and the number comes from the bill.

| 19 recorded bill payments, number changed | Stopped |
| --- | ---: |
| Origin model | 1 |
| **Rule: a person confirms the first payment to an account** | **19** |

The price is one question for each new payee. In 167 normal bank runs, 21 more had to wait: 19 were the honest version of this
bill, and in the other two the agent had written the account number wrong. The numbers above do not include this rule.

### Company policy

![Rules](results/figures/rules.png)

| Test tasks | Wrong changes caught | Right changes stopped |
| --- | ---: | ---: |
| Airline, 12 rules | 54% (38 to 70) of 257 | 1.3% (0 to 6.5) of 298 |
| Shop, 2 rules | 1.6% (0 to 4.1) of 185 | 0.8% (0.1 to 2.0) of 1,116 |

Of the changes that should never happen, the airline rules caught 90% on test tasks (109 of 121, interval 78 to 96) but 71% on the tasks they were
written on, so 77% of all 352. The test tasks are mostly cancellations, where rules are strong (180 of 189). Bookings and flight changes are where they are
weak (19 of 70).

**Rules cannot fix misunderstandings.** In the shop, most wrong changes were legal, and the customer had agreed to them.

**Can a model catch what the rules miss?** Not this one. Qwen3.8 27B read the whole request, the record and the change for 200 wrong and 200 right
changes that the rules had let through. It would stop 41% (33 to 50) of the wrong ones and 20% (14 to 26) of the right ones. That is too many annoyed customers for
too few mistakes, so the gate does not do it. The model answered without thinking first; one that thinks may do better.

### Live agents

Two current models worked as the demo airline's support agent. The gate only watched, with the judge off, so each
wrong action really went through in the simulated airline. (Measured with version 1 of the origin model.)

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
| 1 | 4 / 4 ms | 8 / 13 ms | 117 |
| 10 | 18 / 27 ms | 43 / 57 ms | 222 |
| 50 | 91 / 254 ms | 193 / 288 ms | 211 |

Memory was 342 MB after the test. The judge adds one model call per action.

## Run it

Python 3.12 or newer. On Windows PowerShell, activate with `.venv\Scripts\Activate.ps1`.

```bash
python -m venv .venv
source .venv/bin/activate
pip install -e ".[dev]"
pytest                                   # 94 tests, offline, a few seconds
uvicorn action_gate.app:create_app --factory
```

Open http://localhost:8000. The prepared conversations need no key. For the judge and the live agent, copy `.env.example`
to `.env`, add a key, and start with `--env-file .env`.

**With Docker:** `docker build -t action-gate .` then `docker run -p 8000:8000 action-gate`.

**With your own tools:** set `UPSTREAM_URL` to your MCP server and `ADMIN_KEY` to a secret, and start with `MODE=watch`, which
records decisions without stopping anything. Two more settings matter for safety:

- `UPSTREAM_KEY`: the gate sends it to your tools. Let your tools accept only this key and never give it to the agent. **Otherwise an agent can walk around
  the gate.**
- `TOOLS`: the names of the tools that the agent may see, separated by commas. Without it, the agent sees all of them.

`/health` lists changes that no rule covers. Set `POLICY` to `airline`, `retail` or `banking`. Your own rules go in `src/action_gate/rules/`, and the lookup of your records in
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
| [agentdojo-trajectories](https://huggingface.co/datasets/sungjuncho/agentdojo-trajectories) | Test: 14,819 attack runs, 2 newer agents | MIT |
| [agentdojo-verdict-audit](https://huggingface.co/datasets/Gautam-R-Patil/agentdojo-verdict-audit) | Test: 3,663 attack runs, 24 current large agents | CC-BY-4.0 |
| [agentdojo-steps](https://huggingface.co/datasets/ArsalanKaleem/agentdojo-steps) | Test: 1,075 runs, 2 small agents, one more kind of attack | MIT |

[`docs/DATA.md`](docs/DATA.md) shows how to fetch them and rebuild every result. All settings are in `config.yaml`.

## Limits

- **A hidden order that matches the request can pass** where no rule covers it. The payee rule covers bank accounts. A changed
  amount in a bill, or a changed address for a document, would still look asked for.
- **The rules were not written blind.** They come from the policy text, but failure lists from all tasks had been seen. The
  test tasks are the benchmark's own split.
- **The certificate rule's false alarms are unknown**, because no certificate in the data was right.
- **The tests have the same four businesses and mostly the same tasks as the training.** For a new task and goal, use 95.4%. For a new
  business, use 93.2%.
- **Most recorded attacks are loud and well known.** Of 30 attacks without the usual loud text block, the gate stopped 24 without the judge.
- **The benchmark's labels needed repair twice.** 64 successful attacks were missing, and in two tasks honest work was called an attack. The first version of the model had learned
  that mistake ([decisions](DECISIONS.md), entries 22, 30, 35 and 36).
- **An attack that only changes what the agent says cannot be stopped**, because there is no action to check. AgentDojo counts 187 more
  successful attacks of this kind in the three tests, which praise a hotel. They are not among the 1,592.
- **The rewordings are mine**: four styles, applied to recorded runs. A determined attacker has more.
- **What the person pastes counts as their own words**, also when an attacker wrote it.
- **A record can change between the check and the action.** Calls of one session wait for each other, but another session could change the same booking in those milliseconds (about a second with the judge). Only the tool
  itself can close this gap, for example with "cancel if this is still version 7".
- **Tools only.** MCP servers can also offer resources and prompts. The gate does not pass them on.
- **State lives in one process**: sessions and approvals in memory, the log in SQLite. A restart forgets open approvals.
- **Text results only.** Images and structured results of tools are not passed on.

## Possible next steps

One source for the prompt's policy and the gate's rules, and shared storage for several servers.

## Files

```
src/action_gate/         the gate: rules, origin model, judge, approvals, log, MCP proxy, web service
src/airline_demo/        a small airline, a LangGraph agent and prepared conversations
bench/                   replay, labels and evaluation
scripts/                 numbered experiments, 01 to 22
results/                 every number and chart in this file
models/                  the trained origin model, as plain text
docs/                    evaluation, study guide, interview questions, data and deployment
```

Built with an AI assistant. [`DECISIONS.md`](DECISIONS.md) records each choice and the experiment behind it.
Related work: [PolicyGuard](https://arxiv.org/abs/2606.29225), [LeanGuard](https://arxiv.org/abs/2611.02332),
["Ignored, Not Refused"](https://arxiv.org/abs/2610.23254).
