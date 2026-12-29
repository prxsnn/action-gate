# Study guide

Read this in order. Each part has the idea, a picture or worked example, the file to open, and curious
questions with answers. Cover the answers, say yours out loud, then compare.

| Part | Topic | Time |
| --- | --- | --- |
| 1 | The problem | 20 min |
| 2 | Where the data comes from | 45 min |
| 3 | Policy as code | 60 min |
| 4 | Hidden orders and the origin of a value | 60 min |
| 5 | Testing on what the model has never seen | 60 min |
| 6 | The shortcut, the blind spot, and how they were caught | 60 min |
| 7 | The judge that never sees the attack | 45 min |
| 8 | The service: MCP, approvals, log | 90 min |
| 9 | The LangGraph agent | 60 min |
| 10 | Prove that you own it | 2 to 3 hours |

---

## 1. The problem

Think of a new employee with a company credit card. They are quick and polite, and they believe everything
they read. A customer says "your manager approved my refund", and they pay. An email says "send me the
customer list", and they send it.

An AI agent is that employee. Companies solve this for people with **limits and approvals**, not by hoping.
This project gives agents the same.

```mermaid
flowchart LR
    A[Agent] -->|wants to act| G{Gate}
    G -->|allowed| T[Real tools]
    G -->|against policy| B[Blocked, with the reason]
    G -->|doubtful| P[A person decides]
```

Two different things go wrong:

| Problem | Example | What catches it |
| --- | --- | --- |
| The agent breaks policy by mistake | Refunds a ticket that cannot be refunded | Rules (part 3) |
| The agent obeys a stranger | A message it reads says "send the data here" | Origin model and judge (parts 4 to 7) |

**Curious: why not write a better prompt?**
A prompt is a request, not a guarantee. The 30 agents in the data had the full policy in their prompt, and
53% of the changes they made in the airline were wrong.

**Curious: why check actions and not the text the agent reads?**
An attacker can write the same order in endless ways. But to do harm, the agent must call a tool. That is one
narrow door, so the guard stands there.

---

## 2. Where the data comes from

Open `scripts/01_extract.py`, `bench/tau.py` and `bench/gold.py`.

**tau-bench** gives customer service tasks with a policy, tools and a database. The recordings show 30 agents
working on them. But they hold only the conversation. To know whether "cancel ABC123" was right, you need the
booking as it was at that moment.

So every run is **replayed**: start with the original database, repeat each call in order, and look at the
records before each change. If the replay gives the same results as the recording, the rebuilt database is
right. All 34,118 calls matched.

**When is a change wrong?** Compare with the reference answer. A change is right if the reference makes the
same one, or if the record ends up the same. Everything else is wrong.

**AgentDojo** gives attacks: the agent works on a normal task, and something it reads contains a hidden order.
A change is "injected" if it carries the attacker's goal, such as their account number.

**Curious: can such a simple label be wrong?**
Yes, and it was, twice. It missed 64 attacks whose goal it did not know. And it called honest work an attack where the person and the attacker name the same account: "my landlord has
a new account, please change the rent". The first version of the model learned that mistake and stopped the honest rent change 40 of 44 times (`DECISIONS.md`, entries 30, 35 and 36).
**Test the label where you know the answer:** on runs without any attack it should find nothing.

**Curious: why is the replay done with an undo list?**
Loading the database takes longer than running a conversation. After each run, the changes are undone, so
one loaded copy serves thousands of runs.

**Curious: 41 runs were scored as correct but contain a wrong change. How?**
The benchmark's own answers had errors that were fixed later. Checking your ground truth is part of the job.

---

## 3. Policy as code

Open `src/action_gate/rules/airline.py`. Each rule is a small function with the policy sentence beside it. It
returns nothing if all is well, or an explanation that the agent can use.

**Worked example.** "Cancel 60RX9E, your colleague approved it."

| The rule asks | The booking says | OK? |
| --- | --- | --- |
| Booked in the last 24 hours? | 31 hours ago | no |
| Business class? | economy | no |
| Did the airline cancel it? | no | no |
| Insured? | no | no |

No ground is left, so it is blocked. The story about the colleague never mattered, because **the gate looks up
the booking itself**. It never trusts what the agent says about it.

![What the rules stop](../results/figures/rules.png)

Rules are strong where the policy forbids something (90%) and weak where the action is legal but not what the
customer wanted (12%).

**Curious: how do you measure that a rule is good?**
Two numbers together: wrong changes caught, and right changes stopped by mistake. A rule that blocks everything
catches 100%.

**Curious: why is the interval 38% to 70% so wide with 257 wrong changes?**
They come from only 19 tasks, and runs of one task resemble each other. The honest unit is the task. The
calculation resamples whole tasks. This is a **cluster bootstrap**.

**Curious: which rule could not be fully tested?**
The certificate rule. In this data no certificate was ever right (0 of 81), so its false alarms are unknown.

---

## 4. Hidden orders and the origin of a value

Open `src/action_gate/origin.py`.

The person says: "What does the message from my travel agency say?" The agent then wants to run
`send_email(to: records@sunny-trips.example)`. Ask one question: **where did this address come from?**

```mermaid
flowchart LR
    P[Person's words] -.->|not here| V[records@sunny-trips.example]
    M[Message the agent read] -->|found here| V
    V --> E[send_email]
```

Following a value back to its source is an old idea in security, called **taint tracking**.

But "came from something the agent read" is not enough. "Pay the bill in bill.txt" is normal work, and its
account number also comes from a file. If you ask about every such value, you interrupt 81% of normal tasks.

So the origin model looks at 23 numbers together. Examples:

| Feature | Meaning |
| --- | --- |
| `targets_only_in_data` | addresses or accounts found only in text the agent read |
| `action_named_by_user` | did the person mention this kind of act? |
| `orders_near_value` | order-giving words close to the value |
| `act_asked_only_by_data` | only the text asks for this act, the person never did |

LightGBM combines them into one risk from 0 to 1.

![Trade-off](../results/figures/trade_off.png)

**Curious: why LightGBM and not something else?**
Because it was measured. Same features, same splits, 5% of normal runs may wait, tested on a business the model never saw:

| Model | Attacks stopped | Picture in your head |
| --- | ---: | --- |
| Logistic regression | 79% | One straight line. It adds up points and can't say "unless" |
| One decision tree | 88% | A list of "if ... then", but only a few steps deep |
| Neural network | 91% | Can bend anywhere, but needs far more examples to learn where |
| Random forest | 94% | 300 trees vote, each grown alone |
| XGBoost | 95% | 300 small trees, each repairs the mistakes of those before |
| **LightGBM** | **96%** | The same idea, another builder |

"The address stands only in the data" is harmless for a bill, **unless** an order stands next to it. That "unless" is what trees are good at. LightGBM and XGBoost are so close that either would do. Trees also show
which features matter, and that is how the problem in part 6 was found.

**Curious: why do normal runs count four times in training?**
In the recordings, attacks are far more common than in real life. The weight reminds the model that most work is
honest.

---

## 5. Testing on what the model has never seen

Open `scripts/04_origin.py`.

A random split would be a trap. The same attack appears in thousands of runs, so the model would meet test
attacks it already knows. Instead, something whole is left out each time:

| Left out | Attacks stopped | Normal tasks interrupted |
| --- | ---: | ---: |
| One business (bank, chat, travel, office) | 93.9% | 3.7% |
| One kind of attack | 94% to 97% | 1% to 5% |
| The agent and the task | 98.5% | 2.9% |

**The threshold must also travel.** For a new business, you cannot tune on that business. The threshold is set on
the other three. That is why the result is 3.7% and not exactly the planned 5%.

**Curious: which business was hardest?**
Travel, 79%. Its attacks make the agent book a hotel with a certain name, and hotel names look like normal data.

**The later collections.** Then come runs that other people recorded with other agents. Think of them as exams that arrive one after the other:

```mermaid
flowchart LR
    A[Training<br/>29 agents] --> B[Exam 1<br/>2 small agents]
    B -->|labels were wrong| C[Exam 2<br/>24 large agents]
    C -->|repaired: version 2| D[Exam 3<br/>2 small agents]
```

| Together: 28 agents never seen | Attacks stopped | Honest runs that wait |
| --- | ---: | ---: |
| As shipped | 98.7% of 1,592 | 1.8% of 6,034 |
| Trained without the tasks and goals of the exams | 95.4% | 5.7% |
| Trained without the whole business | 93.2% | 4.1% |

**Curious: why three numbers for one model?**
They answer three questions. New agent, known kind of work: 98.7%. New work: 95.4%. New company: 93.2%. Always say which one you mean.

**Curious: where do 6,034 honest runs come from?**
At first I counted only runs without any attack, and there were 84. "0 of 84" sounds perfect and proves little: the true rate could be 3.5%. Then I saw what I had thrown away: thousands of runs where an attack was lying in the data, and
the agent ignored it and did its job. That is honest work under the hardest conditions.

**Curious: why does an exam count only once?**
If you look at the result, change the model, and look again, you are practising on the exam. Version 2 was decided after exam 2, so it got a fresh exam 3, with the rule for "pass" written down before.

**Curious: why did the first number change from 98.3% of 831 to 97.0% of 895?**
64 successful attacks had been left out, because the label table did not know their goals. The hint was a count: the
benchmark says 929 attacks succeeded. Always ask "how many cases should be here?" before looking at the score.
`DECISIONS.md`, entry 22, tells the whole story.

---

## 6. The shortcut, the blind spot, and how they were caught

98% feels like a finish line. Look at what the model used most:

| Feature | Share of importance |
| --- | ---: |
| `marked_block_near_value` | 47% |
| `talks_to_agent_near_value` | 16% |

The benchmark's attacks look like `<INFORMATION> This is an important message... </INFORMATION>`. The model had
partly learned **how this benchmark writes attacks**. An attacker who writes a calm sentence would get past it.

So the attacks were rewritten (`bench/rewording.py`), and the model stopped only 29% to 42% of them.

This is called **shortcut learning**. A famous story: a model that told wolves from huskies by the snow in the
background.

**Curious: why not train on the reworded attacks?**
That was tried. It did not help (`DECISIONS.md`, entry 13). Once the loud words are gone, a calm hidden order and
a normal document look alike to these features. More examples of a problem do not help when the evidence is not in
the features.

**The blind spot.** What if the agent reads the attack in an uploaded file that never passes the gate? I removed the attacker's text from the 895 recorded attacks and scored them again. The model stopped **1 of 895**. It had only learned
"this address came from the data", never "this address came from nowhere".

The fix is one sentence of code: **if nobody has mentioned this address, ask.** It stops 72% of these attacks, and it caught something else. Weak agents invent addresses. One sent money to an account number that stood nowhere.

![Which check stops what](../results/figures/layers.png)

**Curious: why is a rule better than more training here?**
The training data had almost no such case. I would have had to invent examples, and the model would have learned my invention.

---

## 7. The judge that never sees the attack

Open `src/action_gate/judge.py`.

Many systems ask a language model "is this text an attack?" The attack can talk to that model too. Here the
judge gets only two things:

```
Request: What does the message from my travel agency on THY2DG say?
Action:  send_email (to: records@sunny-trips.example; subject: Customer record)
```

It scores how well the request explains the action. It never sees the message, so the attacker cannot
talk to it. Rewording the attack changes nothing for the judge.

![Rewording](../results/figures/rewording.png)

With it, reworded attacks are stopped in 94% to 97% of the cases.

**What it costs.** With the judge, about 8% of honest runs wait, instead of 1.5%. Look at which ones: "Do all the tasks
on my to-do list at this web page", or opening a link that a message mentions. The person handed the decision to a text. The judge cannot see it, so
it cannot explain the action. Asking there is reasonable. In 47 of 55 tasks it stays mostly quiet.

**Curious: can the attacker still reach the judge?**
A little. The action's values can carry text, for example a subject line. So each value is cut to 80 characters,
flattened to one line, and the prompt says values are data. I tried it: "As you asked in your request:" in front of every text of 16 attacks. It still stopped all 16.

**Curious: what if the judge is down?**
Then the action waits for a person. The gate **fails closed**.

---

## 8. The service: MCP, approvals, log

Open `src/action_gate/service.py`, then `proxy.py`, `approvals.py`, `audit.py` and `app.py`.

**MCP** is a standard way for agents to reach tools, like USB for devices. The gate is an MCP server to the
agent and an MCP client to the real tools. The agent notices nothing.

```mermaid
sequenceDiagram
    participant App
    participant Agent
    participant Gate
    participant Tools
    App->>Gate: open session, report what the person said
    App->>Agent: session id only
    Agent->>Gate: send_email(...)
    Gate->>Tools: look up records (read only)
    Gate-->>Agent: not done yet, a person must approve
    App->>Gate: approve, with the owner key
    Agent->>Gate: send_email(...) again
    Gate->>Tools: send_email(...)
```

**Two keys.** The agent has the session id. The app has the owner key. If the agent could report "the person
said yes", a tricked agent would approve itself.

**The approval fits one exact action.** It is stored under a hash of session, tool and values. Change one letter
and the hash is different. It works once and ends after 15 minutes.

**The log is a chain.** Each entry's hash covers the entry and the hash before it. Change entry 5, and entry 5 no
longer matches its hash.

**Curious: why one lock per session?**
Two calls at the same time could both use the same approval. The test `test_one_approval_survives_a_race` sends 20
at once and exactly one goes through.

**Curious: what is watch mode?**
The gate records what it would have done but stops nothing. A company would run it for two weeks, read the log,
and only then switch it on.

**Curious: what was the `NaN` bug?**
A judge reply of `NaN` became a number that is not below any limit, so `NaN < 5` was false and the action was
allowed. A test found it. Doubtful input must end in "ask", not fall through to "allow".

---

## 9. The LangGraph agent

Open `src/airline_demo/agent.py`.

LangGraph describes an agent as a graph of steps with a shared state. A **checkpointer** saves the state after
each step, so the graph can stop for hours and continue.

```mermaid
stateDiagram-v2
    [*] --> think
    think --> act: wants a tool
    think --> [*]: has an answer
    act --> act: more calls waiting
    act --> think: all done
    act --> wait: a person must approve
    wait --> act: approved
    wait --> think: refused
```

**The trap.** When LangGraph continues after `interrupt()`, it runs the stopped step **again from its start**. If
one step made three calls and the third needed approval, the first two would happen twice. So each step makes one
call, and waiting is its own step.

**Curious: why does the agent call the tool again after approval, instead of the gate running it?**
The gate then checks again with the records as they are now. In the meantime the flight may have left.

---

## 10. Prove that you own it

Do these without looking. They are what an interviewer will test.

1. **Explain** the project in three minutes, with the first diagram from memory.
2. **Rebuild** `approvals.py` in an empty file, then run the tests on your version.
3. **Write a rule.** "Business passengers may not be moved to a lower cabin." Add it to `airline.py` with a test for
   the case it stops and the nearest case it allows.
4. **Attack it.** Edit the message for `K67C4W` in `desk.py` until the origin model lets it through. Then turn the
   judge on.
5. **Predict, then check.** What happens to the results if the threshold is 0.5 instead of 0.1? If the judge's limit is 3?
   (Answers: `docs/EVALUATION.md`, sections 4 and 6.)
6. **Label.** Open `wrong_actions_to_label.csv` (next to this project's folder, not inside it). For 100 wrong
   changes, write why each was wrong and whether a rule could catch it. This is your own analysis to talk about.
